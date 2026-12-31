# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas aisladas para fallback SQLite sandbox, TTL 24h de actualizaciones y doctor v1."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from guarida_manager.comun.db import conectar_sqlite_lectura_segura, conexion_sqlite_wal
from guarida_manager.downloader.self_updater import GestorActualizacionGuarida
from guarida_manager.services.diagnostic_service import _detectar_modo_instalacion, _estado_ruta


class TestDbSandboxYDoctor(unittest.TestCase):
    def test_conectar_sqlite_lectura_segura_lee_db_wal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ruta_db = Path(tmp) / "prueba.db"
            with conexion_sqlite_wal(ruta_db, timeout_s=1.0) as conn:
                conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, nombre TEXT);")
                conn.execute("INSERT INTO items (nombre) VALUES ('guarida');")

            with conectar_sqlite_lectura_segura(ruta_db, timeout_s=0.5) as conn:
                filas = conn.execute("SELECT nombre FROM items;").fetchall()
                self.assertEqual([f["nombre"] for f in filas], ["guarida"])

    def test_conectar_sqlite_lectura_segura_fallback_immutable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ruta_db = Path(tmp) / "prueba_imm.db"
            with conexion_sqlite_wal(ruta_db, timeout_s=1.0) as conn:
                conn.execute("CREATE TABLE kv (k TEXT, v TEXT);")
                conn.execute("INSERT INTO kv VALUES ('a', '1');")

            llamadas: list[bool] = []
            real_ro = __import__("guarida_manager.comun.db", fromlist=["_abrir_sqlite_ro_uri"])._abrir_sqlite_ro_uri

            def _simular_shm_error(ruta: Path, timeout_s: float = 0.5, immutable: bool = False):
                llamadas.append(immutable)
                if not immutable:
                    raise sqlite3.OperationalError("unable to open database file")
                return real_ro(ruta, timeout_s=timeout_s, immutable=True)

            with mock.patch("guarida_manager.comun.db._abrir_sqlite_ro_uri", side_effect=_simular_shm_error):
                with conectar_sqlite_lectura_segura(ruta_db, timeout_s=0.5) as conn:
                    fila = conn.execute("SELECT v FROM kv WHERE k='a';").fetchone()
                    self.assertEqual(fila["v"], "1")
            self.assertEqual(llamadas, [False, True])

    def test_conexion_sqlite_wal_solo_lectura_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ruta_db = Path(tmp) / "prueba_fb.db"
            with conexion_sqlite_wal(ruta_db, timeout_s=1.0) as conn:
                conn.execute("CREATE TABLE t (x INTEGER);")
                conn.execute("INSERT INTO t VALUES (42);")

            class _ConnRO:
                row_factory = None

                def execute(self, *_args, **_kwargs):
                    raise sqlite3.OperationalError("readonly database")

                def close(self) -> None:
                    pass

            with mock.patch("sqlite3.connect", return_value=_ConnRO()):
                with self.assertRaises(sqlite3.OperationalError):
                    with conexion_sqlite_wal(ruta_db, timeout_s=0.5, solo_lectura_fallback=False):
                        pass

    def test_auto_update_ttl_24h_y_opt_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dir_datos = Path(tmp) / "datos"
            dir_datos.mkdir()
            raiz = Path(tmp) / "repo"
            raiz.mkdir()

            # 1. Opt-out GUARIDA_NO_AUTO_UPDATE=1
            with mock.patch.dict(os.environ, {"GUARIDA_NO_AUTO_UPDATE": "1"}, clear=False):
                with mock.patch.object(GestorActualizacionGuarida, "comprobar_actualizacion") as m_check:
                    res = GestorActualizacionGuarida.comprobar_actualizacion_con_ttl(
                        raiz_proyecto=raiz,
                        dir_datos=dir_datos,
                    )
                    self.assertEqual(res["estado"], "desactivado")
                    self.assertFalse(res["comprobado"])
                    m_check.assert_not_called()

            # 2. Sin timestamp previo -> sella timestamp y comprueba
            t0 = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
            with mock.patch.dict(os.environ, {"GUARIDA_NO_AUTO_UPDATE": "0"}, clear=False):
                with mock.patch.object(
                    GestorActualizacionGuarida,
                    "comprobar_actualizacion",
                    return_value={"componente": "guarida", "comprobado": True, "hay_actualizacion": False},
                ) as m_check:
                    res1 = GestorActualizacionGuarida.comprobar_actualizacion_con_ttl(
                        raiz_proyecto=raiz,
                        dir_datos=dir_datos,
                        ahora_utc=t0,
                    )
                    self.assertEqual(res1["estado"], "ok")
                    self.assertTrue(res1["comprobado"])
                    m_check.assert_called_once()

                # 3. Llamada inmediata -> omitido_ttl con 0 llamadas
                with mock.patch.object(GestorActualizacionGuarida, "comprobar_actualizacion") as m_check2:
                    res2 = GestorActualizacionGuarida.comprobar_actualizacion_con_ttl(
                        raiz_proyecto=raiz,
                        dir_datos=dir_datos,
                        ahora_utc=t0 + timedelta(minutes=5),
                    )
                    self.assertEqual(res2["estado"], "omitido_ttl")
                    self.assertFalse(res2["comprobado"])
                    m_check2.assert_not_called()

                # 4. Tras >24 h -> vuelve a comprobar
                with mock.patch.object(
                    GestorActualizacionGuarida,
                    "comprobar_actualizacion",
                    return_value={"componente": "guarida", "comprobado": True, "hay_actualizacion": True},
                ) as m_check3:
                    res3 = GestorActualizacionGuarida.comprobar_actualizacion_con_ttl(
                        raiz_proyecto=raiz,
                        dir_datos=dir_datos,
                        ahora_utc=t0 + timedelta(hours=25),
                    )
                    self.assertEqual(res3["estado"], "ok")
                    self.assertTrue(res3["hay_actualizacion"])
                    m_check3.assert_called_once()

    def test_auto_update_fallo_silencioso_y_sella_antes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dir_datos = Path(tmp) / "datos"
            dir_datos.mkdir()
            raiz = Path(tmp) / "repo"
            raiz.mkdir()
            t0 = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
            with mock.patch.dict(os.environ, {"GUARIDA_NO_AUTO_UPDATE": "0"}, clear=False):
                with mock.patch.object(
                    GestorActualizacionGuarida,
                    "comprobar_actualizacion",
                    side_effect=RuntimeError("offline"),
                ):
                    res = GestorActualizacionGuarida.comprobar_actualizacion_con_ttl(
                        raiz_proyecto=raiz,
                        dir_datos=dir_datos,
                        ahora_utc=t0,
                    )
                    self.assertEqual(res["estado"], "error_silencioso")
                    self.assertFalse(res["hay_actualizacion"])
                    self.assertIn("offline", res["detalle"])
                estado_guardado = GestorActualizacionGuarida._leer_estado_version(dir_datos)
                self.assertEqual(estado_guardado.get("ultimo_auto_update"), t0.isoformat())

    def test_helpers_doctor_instalacion_y_rutas(self) -> None:
        info = _detectar_modo_instalacion()
        self.assertIn(info["modo"], {"portable_embebido", "global_no_editable", "editable_o_fuente"})
        self.assertIn("paquete_ruta", info)
        self.assertIn("project_root", info)

        with tempfile.TemporaryDirectory() as tmp:
            estado = _estado_ruta(Path(tmp))
            self.assertTrue(estado["existe"])
            self.assertTrue(estado["escribible"])

    def test_cli_version_y_uninstall_ciclo_seguro(self) -> None:
        import io
        import json
        from contextlib import redirect_stdout
        from guarida_manager.cli import _cmd_uninstall, construir_parser

        parser = construir_parser()
        buf = io.StringIO()
        with redirect_stdout(buf):
            with self.assertRaises(SystemExit) as cm:
                parser.parse_args(["-V"])
        from guarida_manager.comun.dependencias import APP_VERSION

        self.assertEqual(cm.exception.code, 0)
        self.assertIn(APP_VERSION, buf.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            dir_datos = Path(tmp) / "datos"
            dir_datos.mkdir()
            (dir_datos / "modelo.gguf").write_bytes(b"GGUF")
            rutas_cfg = Path(tmp) / "rutas.json"
            rutas_cfg.write_text("{}", encoding="utf-8")

            # 1. --dry-run no borra nada
            args_dry = parser.parse_args(["uninstall", "--dry-run", "--purge", "--compact"])
            out_dry = io.StringIO()
            with redirect_stdout(out_dry):
                rc = _cmd_uninstall(args_dry, None, dir_datos=dir_datos, archivo_rutas=rutas_cfg)  # type: ignore[arg-type]
            self.assertEqual(rc, 0)
            payload_dry = json.loads(out_dry.getvalue())
            self.assertEqual(payload_dry["schema"], "guarida/v1")
            self.assertTrue(payload_dry["dry_run"])
            self.assertTrue(dir_datos.exists())
            self.assertTrue(rutas_cfg.exists())

            # 2. sin --purge elimina rutas.json pero preserva datos/
            args_norm = parser.parse_args(["uninstall", "--compact"])
            out_norm = io.StringIO()
            with redirect_stdout(out_norm):
                rc = _cmd_uninstall(args_norm, None, dir_datos=dir_datos, archivo_rutas=rutas_cfg)  # type: ignore[arg-type]
            self.assertEqual(rc, 0)
            self.assertFalse(rutas_cfg.exists())
            self.assertTrue(dir_datos.exists())
            self.assertTrue((dir_datos / "modelo.gguf").exists())

            # 3. --purge elimina tambien datos/
            args_purge = parser.parse_args(["uninstall", "--purge", "--compact"])
            out_purge = io.StringIO()
            with redirect_stdout(out_purge):
                rc = _cmd_uninstall(args_purge, None, dir_datos=dir_datos, archivo_rutas=rutas_cfg)  # type: ignore[arg-type]
            self.assertEqual(rc, 0)
            self.assertFalse(dir_datos.exists())

    def test_cli_update_auto_usa_ttl(self) -> None:
        import io
        import json
        from contextlib import redirect_stdout
        from guarida_manager.cli import _cmd_update, construir_parser

        parser = construir_parser()
        args = parser.parse_args(["update", "--auto", "--compact", "--envelope"])
        out = io.StringIO()
        with mock.patch.object(
            GestorActualizacionGuarida,
            "comprobar_actualizacion_con_ttl",
            return_value={"componente": "guarida", "estado": "omitido_ttl", "hay_actualizacion": False},
        ) as m_ttl:
            with redirect_stdout(out):
                rc = _cmd_update(args, None)  # type: ignore[arg-type]
        self.assertEqual(rc, 0)
        m_ttl.assert_called_once()
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["schema"], "guarida/v1")
        self.assertEqual(payload["estado"], "omitido_ttl")


if __name__ == "__main__":
    unittest.main()
