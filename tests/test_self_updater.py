# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from guarida_manager.cache import GestorCache
from guarida_manager.downloader.self_updater import GestorActualizacionGuarida
from guarida_manager.web.server import ControladorWebGuarida


def _git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("utf-8") + data).hexdigest()


class TestSelfUpdater(unittest.TestCase):
    def test_modo_git_incremental_check_y_apply(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            raiz = Path(tmpdir)
            (raiz / ".git").mkdir()
            comandos: list[list[str]] = []

            def _fake_git(_bin: str, args: list[str], _cwd: Path, _timeout: float) -> subprocess.CompletedProcess[str]:
                comandos.append(args)
                if args[:3] == ["remote", "get-url", "origin"]:
                    return subprocess.CompletedProcess(args, 0, stdout="https://github.com/Ydalgo/GuarIdA.git\n", stderr="")
                if args[:3] == ["rev-parse", "--abbrev-ref", "HEAD"]:
                    return subprocess.CompletedProcess(args, 0, stdout="main\n", stderr="")
                if args == ["rev-parse", "HEAD"]:
                    return subprocess.CompletedProcess(args, 0, stdout="1111111aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n", stderr="")
                if args[:2] == ["fetch", "--no-tags"]:
                    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
                if args == ["rev-parse", "origin/main"]:
                    return subprocess.CompletedProcess(args, 0, stdout="2222222bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\n", stderr="")
                if args[:2] == ["rev-list", "--count"]:
                    return subprocess.CompletedProcess(args, 0, stdout="2\n", stderr="")
                if args[:2] == ["diff", "--name-only"]:
                    return subprocess.CompletedProcess(args, 0, stdout="src/guarida_manager/cli.py\nREADME.md\n", stderr="")
                if args[:2] == ["status", "--porcelain"]:
                    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
                if args[:2] == ["merge", "--ff-only"]:
                    return subprocess.CompletedProcess(args, 0, stdout="Fast-forward\n", stderr="")
                return subprocess.CompletedProcess(args, 1, stdout="", stderr="unexpected")

            res = GestorActualizacionGuarida.aplicar_actualizacion(
                raiz_proyecto=raiz,
                git_runner=_fake_git,
            )
            self.assertTrue(res["actualizado"])
            self.assertEqual(res["modo"], "git")
            self.assertEqual(res["version_anterior"], "1111111")
            self.assertEqual(res["version_nueva"], "2222222")
            self.assertEqual(res["archivos_actualizados"], ["src/guarida_manager/cli.py", "README.md"])
            self.assertTrue(res["requiere_reinicio"])
            self.assertTrue(any(c[:2] == ["merge", "--ff-only"] for c in comandos))

    def test_modo_git_rechaza_cambios_locales_sucios(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            raiz = Path(tmpdir)
            (raiz / ".git").mkdir()

            def _fake_git(_bin: str, args: list[str], _cwd: Path, _timeout: float) -> subprocess.CompletedProcess[str]:
                if args[:3] == ["remote", "get-url", "origin"]:
                    return subprocess.CompletedProcess(args, 0, stdout="https://github.com/Ydalgo/GuarIdA.git\n", stderr="")
                if args[:3] == ["rev-parse", "--abbrev-ref", "HEAD"]:
                    return subprocess.CompletedProcess(args, 0, stdout="main\n", stderr="")
                if args == ["rev-parse", "HEAD"]:
                    return subprocess.CompletedProcess(args, 0, stdout="1111111aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n", stderr="")
                if args[:2] == ["fetch", "--no-tags"]:
                    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
                if args == ["rev-parse", "origin/main"]:
                    return subprocess.CompletedProcess(args, 0, stdout="2222222bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\n", stderr="")
                if args[:2] == ["rev-list", "--count"]:
                    return subprocess.CompletedProcess(args, 0, stdout="1\n", stderr="")
                if args[:2] == ["diff", "--name-only"]:
                    return subprocess.CompletedProcess(args, 0, stdout="README.md\n", stderr="")
                if args[:2] == ["status", "--porcelain"]:
                    return subprocess.CompletedProcess(args, 0, stdout=" M src/main.py\n", stderr="")
                return subprocess.CompletedProcess(args, 1, stdout="", stderr="unexpected")

            with self.assertRaises(RuntimeError):
                GestorActualizacionGuarida.aplicar_actualizacion(raiz_proyecto=raiz, git_runner=_fake_git)

    def test_modo_github_delta_solo_descarga_archivos_nuevos_y_modificados(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            raiz = Path(tmpdir)
            datos = raiz / "datos"
            datos.mkdir()
            (raiz / "src").mkdir()
            (raiz / "src" / "sin_cambios.py").write_bytes(b"print('igual')\n")
            (raiz / "src" / "viejo.py").write_bytes(b"print('viejo')\n")
            (raiz / "src" / "antiguo.py").write_bytes(b"print('renombrar')\n")
            (datos / "config.db").write_bytes(b"local-db")

            sha_local = "aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111"
            sha_remoto = "bbbb2222bbbb2222bbbb2222bbbb2222bbbb2222"
            GestorActualizacionGuarida._guardar_estado_version(
                {"commit_sha": sha_local, "rama": "main", "repo": "Ydalgo/GuarIdA"},
                dir_datos=datos,
            )

            descargas: list[str] = []

            def _fake_json(url: str, _timeout: float) -> dict:
                if url.endswith("/commits/main"):
                    return {"sha": sha_remoto}
                if f"/compare/{sha_local}...{sha_remoto}" in url:
                    return {
                        "ahead_by": 1,
                        "files": [
                            {"filename": "src/nuevo.py", "status": "added"},
                            {"filename": "src/renombrado.py", "previous_filename": "src/antiguo.py", "status": "renamed"},
                            {"filename": "src/viejo.py", "status": "removed"},
                            {"filename": "datos/config.db", "status": "modified"},
                        ],
                    }
                raise AssertionError(f"URL inesperada: {url}")

            def _fake_bytes(url: str, _timeout: float) -> bytes:
                descargas.append(url)
                if url.endswith("/src/nuevo.py"):
                    return b"print('nuevo')\n"
                if url.endswith("/src/renombrado.py"):
                    return b"print('renombrado')\n"
                raise AssertionError(f"Descarga inesperada: {url}")

            res = GestorActualizacionGuarida.aplicar_actualizacion(
                raiz_proyecto=raiz,
                dir_datos=datos,
                fetch_json=_fake_json,
                fetch_bytes=_fake_bytes,
            )

            self.assertTrue(res["actualizado"])
            self.assertEqual(res["modo"], "github_delta")
            self.assertEqual(len(descargas), 2)
            self.assertEqual((raiz / "src" / "nuevo.py").read_bytes(), b"print('nuevo')\n")
            self.assertEqual((raiz / "src" / "renombrado.py").read_bytes(), b"print('renombrado')\n")
            self.assertFalse((raiz / "src" / "antiguo.py").exists())
            self.assertFalse((raiz / "src" / "viejo.py").exists())
            self.assertEqual((raiz / "src" / "sin_cambios.py").read_bytes(), b"print('igual')\n")
            self.assertEqual((datos / "config.db").read_bytes(), b"local-db")

    def test_modo_github_delta_inicial_por_blob_sha1_omite_iguales(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            raiz = Path(tmpdir)
            datos = raiz / "datos"
            datos.mkdir()
            (raiz / "src").mkdir()
            igual_bytes = b"print('sin cambios')\n"
            (raiz / "src" / "igual.py").write_bytes(igual_bytes)
            sha_remoto = "cccc3333cccc3333cccc3333cccc3333cccc3333"

            descargas: list[str] = []

            def _fake_json(url: str, _timeout: float) -> dict:
                if url.endswith("/commits/main"):
                    return {"sha": sha_remoto}
                if "/git/trees/" in url:
                    return {
                        "tree": [
                            {"type": "blob", "path": "src/igual.py", "sha": _git_blob_sha1(igual_bytes)},
                            {"type": "blob", "path": "src/cambio.py", "sha": "0" * 40},
                        ]
                    }
                raise AssertionError(f"URL inesperada: {url}")

            def _fake_bytes(url: str, _timeout: float) -> bytes:
                descargas.append(url)
                return b"print('actualizado')\n"

            res = GestorActualizacionGuarida.aplicar_actualizacion(
                raiz_proyecto=raiz,
                dir_datos=datos,
                fetch_json=_fake_json,
                fetch_bytes=_fake_bytes,
            )
            self.assertTrue(res["actualizado"])
            self.assertEqual(len(descargas), 1)
            self.assertIn("/src/cambio.py", descargas[0])

    def test_seguridad_rutas_y_bunker_cerrado(self) -> None:
        import os

        with patch.dict(os.environ, {}, clear=False), tempfile.TemporaryDirectory() as tmpdir:
            raiz = Path(tmpdir)
            for malo in ("../fuera.py", "/etc/passwd", "datos/config.db", "runtime/python/python.exe"):
                with self.assertRaises(ValueError):
                    GestorActualizacionGuarida._validar_ruta_relativa_segura(malo, raiz)

            cache = GestorCache(raiz / "cfg.db", raiz / "proy.db", raiz / "ses.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache)
            self.assertTrue(ctrl.modo_bunker_cerrado)
            with self.assertRaises(ValueError):
                ctrl.actualizar_guarida()

            with patch.object(ctrl, "iniciar_sincronizacion_catalogo_asincrona", return_value=False):
                ctrl.configurar_modo_bunker(cerrado=False)
            with patch.object(
                GestorActualizacionGuarida,
                "aplicar_actualizacion",
                return_value={
                    "actualizado": True,
                    "version_nueva": "abc1234",
                    "archivos_actualizados": ["README.md"],
                    "tipo_reinicio": "ninguno",
                },
            ), patch.object(
                ctrl,
                "comprobar_actualizaciones_sistema",
                return_value={"herramientas": [], "guarida": {"hay_actualizacion": False}},
            ):
                res = ctrl.actualizar_guarida()
                self.assertTrue(res["actualizado"])

    def test_clasificacion_tipo_reinicio_y_solicitud_reinicio(self) -> None:
        self.assertEqual(GestorActualizacionGuarida.clasificar_tipo_reinicio([]), "ninguno")
        self.assertEqual(
            GestorActualizacionGuarida.clasificar_tipo_reinicio(["README.md", "docs/ARQUITECTURA.md", "tests/test_web.py"]),
            "ninguno",
        )
        self.assertEqual(
            GestorActualizacionGuarida.clasificar_tipo_reinicio([
                "src/guarida_manager/web/static/styles.css",
                "src/guarida_manager/web/static/app.js",
                "README.md",
            ]),
            "interfaz",
        )
        self.assertEqual(
            GestorActualizacionGuarida.clasificar_tipo_reinicio([
                "src/guarida_manager/web/static/styles.css",
                "src/guarida_manager/web/server.py",
            ]),
            "completo",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            raiz = Path(tmpdir)
            cache = GestorCache(raiz / "cfg.db", raiz / "proy.db", raiz / "ses.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache)

            r_ui = ctrl.solicitar_reinicio_aplicacion("interfaz")
            self.assertTrue(r_ui["ok"])
            self.assertEqual(r_ui["accion"], "recargar_ui")
            self.assertFalse(ctrl.pendiente_reinicio_completo)

            r_full = ctrl.solicitar_reinicio_aplicacion("completo")
            self.assertTrue(r_full["ok"])
            self.assertEqual(r_full["accion"], "reiniciar_app")
            self.assertTrue(ctrl.pendiente_reinicio_completo)
            self.assertTrue(ctrl.evento_cierre_web.is_set())

            with self.assertRaises(ValueError):
                ctrl.solicitar_reinicio_aplicacion("invalido")


if __name__ == "__main__":
    unittest.main()
