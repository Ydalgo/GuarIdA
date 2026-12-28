# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas de contrato del entrypoint MCP (python -m guarida_manager.mcp)."""

import importlib
import unittest
from unittest.mock import MagicMock, patch


class TestMcpMain(unittest.TestCase):
    def test_modulo_main_importable(self) -> None:
        mod = importlib.import_module("guarida_manager.mcp.__main__")
        self.assertTrue(callable(getattr(mod, "main", None)))

    def test_main_invoca_servir_stdio(self) -> None:
        mod = importlib.import_module("guarida_manager.mcp.__main__")
        servidor_mock = MagicMock()
        with patch.object(mod, "ServidorMCPGuarida", return_value=servidor_mock) as cls_mock:
            mod.main()
        cls_mock.assert_called_once_with()
        servidor_mock.servir_stdio.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
