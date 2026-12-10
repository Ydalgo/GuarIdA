# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from guarida_manager.execution import (
    PoliticaSandbox,
    SandboxEjecucion,
    validar_worktree_sin_symlinks,
)
from guarida_manager.orquestador_agentes import OrquestadorMultiAgente


class TestExecutionSandbox(unittest.TestCase):
    def test_sandbox_entorno_aislado_y_sin_secretos_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            work.mkdir()
            (work / "test_ok.py").write_text(
                "import os, unittest\n"
                "class T(unittest.TestCase):\n"
                "    def test_env(self):\n"
                "        self.assertEqual(os.environ.get('GUARIDA_SANDBOX'), '1')\n"
                "        self.assertEqual(os.environ.get('GUARIDA_MODO_OFFLINE'), '1')\n"
                "        self.assertIsNone(os.environ.get('GUARIDA_TEST_SECRET_PAT'))\n"
                "        self.assertIn('guarida_sbx_', os.environ.get('HOME', ''))\n"
                "        self.assertIn('guarida_sbx_', os.environ.get('USERPROFILE', ''))\n",
                encoding="utf-8",
            )
            os.environ["GUARIDA_TEST_SECRET_PAT"] = "ghp_secret_no_debe_pasar"
            try:
                res = SandboxEjecucion.ejecutar(
                    [sys.executable, "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
                    raiz_worktree=work,
                    politica=PoliticaSandbox(timeout_s=15.0, permitir_red=False),
                )
                self.assertTrue(res.exito, msg=res.stderr)
                self.assertTrue(bool(res.backend_aislamiento))
            finally:
                os.environ.pop("GUARIDA_TEST_SECRET_PAT", None)

    def test_sandbox_mata_arbol_procesos_en_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work_timeout"
            work.mkdir()
            script = (
                "import subprocess, sys, time\n"
                "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                "time.sleep(30)\n"
            )
            res = SandboxEjecucion.ejecutar(
                [sys.executable, "-c", script],
                raiz_worktree=work,
                politica=PoliticaSandbox(timeout_s=0.6),
            )
            self.assertFalse(res.exito)
            self.assertTrue(res.expirado_timeout)
            self.assertTrue(res.arbol_terminado)
            self.assertLess(res.duracion_s, 8.0)

    def test_sandbox_rechaza_symlinks_en_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work_sym"
            work.mkdir()
            archivo = work / "evil.py"
            archivo.write_text("print(1)\n", encoding="utf-8")
            with patch.object(Path, "is_symlink", autospec=True, side_effect=lambda p: p.name == "evil.py"):
                with self.assertRaises(ValueError):
                    validar_worktree_sin_symlinks(work)

    def test_orquestador_tester_usa_sandbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "tests_dir"
            (work / "tests").mkdir(parents=True)
            (work / "tests" / "test_demo.py").write_text(
                "import unittest\nclass D(unittest.TestCase):\n    def test_x(self): self.assertEqual(1, 1)\n",
                encoding="utf-8",
            )
            orq = OrquestadorMultiAgente()
            res = orq.ejecutar_tester(work, timeout=15.0)
            self.assertTrue(res.exito, msg=res.salida)
            self.assertTrue(bool(res.sandbox_backend))


if __name__ == "__main__":
    unittest.main()
