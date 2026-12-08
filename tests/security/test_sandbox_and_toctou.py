"""Pruebas de seguridad de dominio: SANDBOX, PROCESS y PATH/TOCTOU."""

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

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


if __name__ == "__main__":
    unittest.main()
