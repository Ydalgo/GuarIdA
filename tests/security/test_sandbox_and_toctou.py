# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas de seguridad de dominio: SANDBOX, PROCESS y PATH/TOCTOU."""

import os
import platform
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from guarida_manager.evaluacion.benchmarks.coding.project_runner import _ejecutar_tests_aislados
from guarida_manager.execution import PoliticaSandbox, SandboxEjecucion, validar_worktree_sin_symlinks


class TestSecuritySandboxAndToctou(unittest.TestCase):
    def test_toctou_symlink_concurrente_detectado(self):
        """Verifica que la aparicion concurrente de un symlink durante el ciclo es detectada."""
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work_toctou"
            work.mkdir()
            objetivo = work / "sub" / "link.py"
            objetivo.parent.mkdir(parents=True)
            objetivo.write_text("x = 1\n", encoding="utf-8")

            activar_symlink = threading.Event()

            def _simular_is_symlink(p: Path) -> bool:
                return activar_symlink.is_set() and p.name == "link.py"

            with patch.object(Path, "is_symlink", autospec=True, side_effect=_simular_is_symlink):
                validar_worktree_sin_symlinks(work)
                activar_symlink.set()
                with self.assertRaises(ValueError):
                    validar_worktree_sin_symlinks(work)

    def test_sandbox_reporta_backend_y_politica_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work_pol"
            work.mkdir()
            res = SandboxEjecucion.ejecutar(
                [sys.executable, "-c", "import os; assert os.environ.get('GUARIDA_MODO_OFFLINE') == '1'"],
                raiz_worktree=work,
                politica=PoliticaSandbox(timeout_s=10.0, permitir_red=False),
            )
            self.assertTrue(res.exito, msg=res.stderr)
            backend, os_completo = SandboxEjecucion.detectar_backend_disponible()
            self.assertTrue(bool(backend))
            self.assertIsInstance(os_completo, bool)

    def test_project_runner_b4_ejecuta_en_sandbox_aislado(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "b4_work"
            (work / "tests").mkdir(parents=True)
            (work / "tests" / "__init__.py").write_text("", encoding="utf-8")
            (work / "tests" / "test_b4_env.py").write_text(
                "import os, unittest\n"
                "class T(unittest.TestCase):\n"
                "    def test_aislado(self):\n"
                "        self.assertEqual(os.environ.get('GUARIDA_SANDBOX'), '1')\n"
                "        self.assertEqual(os.environ.get('GUARIDA_MODO_OFFLINE'), '1')\n"
                "        self.assertIsNone(os.environ.get('GUARIDA_B4_SECRET'))\n",
                encoding="utf-8",
            )
            os.environ["GUARIDA_B4_SECRET"] = "secret_b4_must_not_leak"
            try:
                ok, salida = _ejecutar_tests_aislados(work, timeout_s=15.0)
                self.assertTrue(ok, msg=salida)
            finally:
                os.environ.pop("GUARIDA_B4_SECRET", None)

    @unittest.skipUnless(platform.system() == "Windows", "Prueba especifica de Windows Job Memory")
    def test_windows_job_memory_limit_bloquea_exceso_ram(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work_mem"
            work.mkdir()
            res = SandboxEjecucion.ejecutar(
                [sys.executable, "-c", "b = bytearray(256 * 1024 * 1024); print(len(b))"],
                raiz_worktree=work,
                politica=PoliticaSandbox(timeout_s=15.0, max_memoria_mb=128),
            )
            self.assertFalse(res.exito)
            self.assertIn("MemoryError", res.stderr)

    def test_generar_configuracion_wsb_deshabilita_red(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "wsb_work"
            work.mkdir()
            xml = SandboxEjecucion.generar_configuracion_wsb(work, solo_lectura=True)
            self.assertIn("<Networking>Disable</Networking>", xml)
            self.assertIn("<ReadOnly>true</ReadOnly>", xml)
            self.assertIn(str(work.resolve()), xml)

    def test_api_loopback_mutacion_bloqueada_durante_sandbox_sin_red(self):
        import http.client
        import json
        from unittest.mock import MagicMock
        from guarida_manager.cache import GestorCache
        from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "dom_sbx.db")
            cli = MagicMock()
            cli.esta_disponible.return_value = False
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli)
            srv = crear_servidor_web("127.0.0.1", 0, controlador=ctrl)
            puerto = srv.server_address[1]
            hilo = threading.Thread(target=srv.serve_forever, daemon=True)
            hilo.start()
            try:
                with patch.object(SandboxEjecucion, "hay_sandbox_sin_red_activo", return_value=True):
                    conn = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
                    conn.request(
                        "POST",
                        "/api/bunker/mode",
                        body=json.dumps({"cerrado": True}),
                        headers={"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{puerto}"},
                    )
                    resp = conn.getresponse()
                    resp.read()
                    conn.close()
                    self.assertEqual(resp.status, 401)

                    tok_admin = ctrl.emitir_token_sesion("admin")
                    conn2 = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
                    conn2.request(
                        "POST",
                        "/api/bunker/mode",
                        body=json.dumps({"cerrado": True}),
                        headers={
                            "Content-Type": "application/json",
                            "Origin": f"http://127.0.0.1:{puerto}",
                            "Authorization": f"Bearer {tok_admin}",
                        },
                    )
                    resp2 = conn2.getresponse()
                    resp2.read()
                    conn2.close()
                    self.assertEqual(resp2.status, 200)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_descarga_modelo_fail_closed_sin_sha256(self):
        from dataclasses import replace
        from unittest.mock import patch
        from guarida_manager.downloader.models import CatalogoModelos, DescargadorModelos

        with tempfile.TemporaryDirectory() as tmp:
            dm = DescargadorModelos(directorio_modelos=Path(tmp))
            base = CatalogoModelos.obtener_modelo("qwen2.5-3b-chat-q4")
            self.assertIsNotNone(base)
            modelo_sin_hash = replace(
                base,
                id="dummy-no-sha",
                repo_hf="local-test/nonexistent-repo-fail-closed",
                filename="dummy.gguf",
                sha256_esperado=None,
            )
            with (
                patch.object(dm, "_resolver_sha256_remoto_hf", return_value=None),
                patch.object(dm, "_resolver_url_hf_fallback", return_value=None),
            ):
                with self.assertRaises(ValueError):
                    dm.descargar_modelo(modelo_sin_hash)

    def test_snapshot_proyecto_sin_pickle_y_rechaza_pkl_manipulado(self):
        from guarida_manager.arbol_nodos import ArbolNodosCodigo, NodoAST, TipoNodoAST
        from guarida_manager.cache import GestorCache
        from guarida_manager.proyectos import ChunkDocumento, GestorProyectos

        with tempfile.TemporaryDirectory() as tmp:
            gp = GestorProyectos(gestor_cache=GestorCache(Path(tmp) / "p.db"))
            pkl_falso = Path(tmp) / "malicioso.pkl"
            pkl_falso.write_bytes(b"cos\nsystem\n(S'echo PWN'\ntR.")
            self.assertIsNone(gp._cargar_snapshot_seguro(pkl_falso))

            arbol = ArbolNodosCodigo(ruta_raiz=tmp)
            arbol.agregar_nodo(
                NodoAST(
                    id_nodo="n1",
                    tipo=TipoNodoAST.FUNCION,
                    nombre="f",
                    ruta_archivo="a.py",
                    linea_inicio=1,
                    linea_fin=2,
                    codigo="def f(): return 1",
                    simbolos={"f"},
                )
            )
            chunks = [ChunkDocumento(id_chunk="c1", ruta_archivo="r.md", seccion="s", linea_inicio=1, linea_fin=2, texto="hola")]
            blob = gp._serializar_snapshot_seguro("h1", "abc123", "estandar", arbol, chunks, {"ok": True})
            snap_ok = Path(tmp) / "snap.json.zlib"
            snap_ok.write_bytes(blob)
            cargado = gp._cargar_snapshot_seguro(snap_ok)
            self.assertIsNotNone(cargado)
            self.assertEqual(cargado["firma_hash"], "h1")
            self.assertIn("n1", cargado["arbol"].nodos)
            self.assertEqual(len(cargado["chunks_docs"]), 1)


if __name__ == "__main__":
    unittest.main()
