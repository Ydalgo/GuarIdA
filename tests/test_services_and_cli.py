# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias para la capa comun de servicios (P1-C), CLI (P2-5) y UX/Doctor (P2-4)."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from guarida_manager.cache import GestorCache
from guarida_manager.cli import main as cli_main
from guarida_manager.downloader.models import CatalogoModelos, DescargadorModelos
from guarida_manager.services import (
    DiagnosticService,
    ModelService,
    ProjectService,
    formatear_error_humano,
)


class TestServicesAndCli(unittest.TestCase):
    def test_formatear_error_humano_estructura_4_bloques(self):
        err = formatear_error_humano("Descarga insegura: falta SHA-256 (fail-closed)", contexto="Modelos")
        self.assertIn("Modelos", err.que_paso)
        self.assertTrue(bool(err.por_que))
        self.assertTrue(bool(err.que_hacer))
        self.assertIn("SHA-256", err.detalles_tecnicos)

    def test_model_project_y_diagnostic_services(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            cache = GestorCache(tmp_p / "svc.db")
            m_svc = ModelService(gestor_cache=cache, directorio_modelos=tmp_p / "modelos")
            cat = m_svc.listar_catalogo(categoria="chat")
            self.assertGreater(len(cat), 0)

            base = CatalogoModelos.obtener_modelo("qwen2.5-3b-chat-q4")
            self.assertIsNotNone(base)
            sin_sha = replace(
                base,
                id="svc-no-sha",
                repo_hf="local-test/nonexistent-repo-fail-closed",
                filename="x.gguf",
                sha256_esperado=None,
            )
            with (
                patch.object(CatalogoModelos, "obtener_modelo", return_value=sin_sha),
                patch.object(DescargadorModelos, "_resolver_sha256_remoto_hf", return_value=None),
                patch.object(DescargadorModelos, "_resolver_url_hf_fallback", return_value=None),
            ):
                with self.assertRaises(ValueError):
                    m_svc.descargar_modelo("svc-no-sha")

            proj_dir = tmp_p / "mi_repo"
            proj_dir.mkdir()
            (proj_dir / "app.py").write_text("def saludar():\n    return 'hola guarida'\n", encoding="utf-8")
            p_svc = ProjectService(gestor_cache=cache)
            idx = p_svc.indexar_directorio(proj_dir, nombre="MiRepo")
            self.assertEqual(idx["proyecto"]["nombre"], "MiRepo")
            self.assertGreaterEqual(idx["resumen"]["total_archivos"], 1)
            self.assertTrue(any(p["nombre"] == "MiRepo" for p in p_svc.listar_proyectos()))

            d_svc = DiagnosticService(gestor_cache=cache)
            diag = d_svc.ejecutar_diagnostico()
            self.assertIn("hardware", diag)
            self.assertIn("binarios", diag)
            self.assertIn("sandbox", diag)

    def test_cli_subcomandos_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "cli.db")
            with patch("guarida_manager.cli.GestorCache", return_value=cache):
                buf_models = io.StringIO()
                with redirect_stdout(buf_models):
                    rc_m = cli_main(["models", "--categoria", "chat", "--json"])
                self.assertEqual(rc_m, 0)
                datos_m = json.loads(buf_models.getvalue())
                self.assertIsInstance(datos_m, list)
                self.assertGreater(len(datos_m), 0)

                buf_doc = io.StringIO()
                with redirect_stdout(buf_doc):
                    rc_d = cli_main(["doctor", "--json"])
                self.assertIn(rc_d, (0, 1))
                datos_d = json.loads(buf_doc.getvalue())
                self.assertIn("sandbox", datos_d)

    def test_web_doctor_y_elementos_ux_simple_en_html(self):
        import http.client
        import threading
        from unittest.mock import MagicMock
        from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "web_p3.db")
            cli = MagicMock()
            cli.esta_disponible.return_value = False
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli)
            srv = crear_servidor_web("127.0.0.1", 0, controlador=ctrl)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                c1 = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c1.request("GET", "/api/doctor")
                r1 = c1.getresponse()
                body1 = json.loads(r1.read().decode("utf-8"))
                c1.close()
                self.assertEqual(r1.status, 200)
                self.assertIn("sandbox", body1)

                c2 = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c2.request("GET", "/")
                r2 = c2.getresponse()
                html = r2.read().decode("utf-8")
                c2.close()
                self.assertEqual(r2.status, 200)
                self.assertIn("simple-nav-bar", html)
                self.assertIn("btn-toggle-ux-mode", html)
                self.assertIn("btn-bunker-toggle", html)
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
