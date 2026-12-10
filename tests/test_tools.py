# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from guarida_manager.downloader.tools import (
    DefinicionHerramienta,
    EstadoHerramienta,
    GestorHerramientasBunker,
)
from guarida_manager.integracion_gtm import (
    configurar_gtm_automatico,
    ejecutar_comando_gtm,
    obtener_estado_gtm,
)


class TestTools(unittest.TestCase):
    def test_catalogo_herramientas_definidas(self):
        herramientas = GestorHerramientasBunker.HERRAMIENTAS
        self.assertIn("llama-server", herramientas)
        self.assertIn("git", herramientas)
        self.assertIn("ripgrep", herramientas)
        self.assertIn("github-token-manager", herramientas)
        self.assertEqual(
            GestorHerramientasBunker.REPOS_GITHUB_HERRAMIENTAS.get("github-token-manager"),
            "Ydalgo/GitHub-Token-Manager",
        )

        git_def = herramientas["git"]
        self.assertIsInstance(git_def, DefinicionHerramienta)
        self.assertTrue(git_def.es_critica)

    def test_verificar_todas_herramientas(self):
        estados = GestorHerramientasBunker.verificar_todas_herramientas()
        self.assertGreaterEqual(len(estados), 4)

        ids = [e.id for e in estados]
        self.assertIn("git", ids)
        self.assertIn("llama-server", ids)
        self.assertIn("ripgrep", ids)
        self.assertIn("github-token-manager", ids)

        for e in estados:
            self.assertIsInstance(e, EstadoHerramienta)
            self.assertIsInstance(e.instalada, bool)

    def test_integracion_automatica_github_token_manager(self):
        with tempfile.TemporaryDirectory() as tmp:
            lanzador = Path(tmp) / "lanzador.cmd"
            lanzador.write_text("@echo off\n", encoding="utf-8")

            llamadas = []

            def _mock_runner(cmd, cwd=None, timeout_s=10.0):
                llamadas.append(cmd)
                return 0, "ok", ""

            with patch.object(
                GestorHerramientasBunker,
                "resolver_ruta_ejecutable",
                return_value=lanzador,
            ):
                est = obtener_estado_gtm(runner=_mock_runner)
                self.assertTrue(est["instalado"])
                self.assertTrue(est["configurado"])

                cfg = configurar_gtm_automatico(
                    directorio_proyecto=tmp,
                    perfil="personal",
                    runner=_mock_runner,
                )
                self.assertTrue(cfg["ok"])
                self.assertTrue(any("bind" in c for c in llamadas))

                res_exec = ejecutar_comando_gtm(
                    ["git", "status"],
                    directorio_proyecto=tmp,
                    revoke_after=True,
                    runner=_mock_runner,
                )
                self.assertTrue(res_exec["ok"])
                self.assertIn("--revoke-after", llamadas[-1])
                self.assertIn("git", llamadas[-1])

                # Con modo bunker offline activo, git local funciona pero push/gh se bloquean
                with patch.dict("os.environ", {"GUARIDA_MODO_OFFLINE": "1"}):
                    res_local = ejecutar_comando_gtm(
                        ["git", "status"],
                        directorio_proyecto=tmp,
                        runner=_mock_runner,
                    )
                    self.assertTrue(res_local["ok"])
                    with self.assertRaises(ValueError):
                        ejecutar_comando_gtm(
                            ["git", "push", "origin", "main"],
                            directorio_proyecto=tmp,
                            runner=_mock_runner,
                        )
                    with self.assertRaises(ValueError):
                        ejecutar_comando_gtm(
                            ["gh", "repo", "view"],
                            directorio_proyecto=tmp,
                            runner=_mock_runner,
                        )

                with patch.dict("os.environ", {"GUARIDA_MODO_OFFLINE": "0"}):
                    res_push = ejecutar_comando_gtm(
                        ["git", "push", "origin", "main"],
                        directorio_proyecto=tmp,
                        runner=_mock_runner,
                    )
                    self.assertTrue(res_push["ok"])

    def test_manifiesto_herramientas_sin_latest(self):
        from guarida_manager.downloader.manifest import MANIFIESTO_HERRAMIENTAS

        for tid in ("git", "ripgrep", "ast-grep", "cloudflared"):
            self.assertIn(tid, MANIFIESTO_HERRAMIENTAS)
            entrada = MANIFIESTO_HERRAMIENTAS[tid]
            self.assertTrue(bool(entrada.version))
            for url in (entrada.url_win_x64, entrada.url_linux_x64):
                if url:
                    self.assertNotIn("/releases/latest/", url)
        for tid, h in GestorHerramientasBunker.HERRAMIENTAS.items():
            for url in (h.url_win_x64, h.url_linux_x64):
                if url:
                    self.assertNotIn("/releases/latest/", url, msg=f"{tid} usa /releases/latest/")


if __name__ == "__main__":
    unittest.main()
