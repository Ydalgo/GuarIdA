# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas de seguridad contra RCE y bypass de lista blanca en el rol Tester (AUD-01)."""

import sys
import unittest

from guarida_manager.orquestador_agentes import OrquestadorMultiAgente


class TestSecurityRceAndTester(unittest.TestCase):
    def test_rechaza_python_c_y_flags_previos_a_m(self):
        casos_maliciosos = [
            [sys.executable, "-c", "import os; print('pwn')", "-m", "unittest"],
            ["python", "-c", "print(1)", "-m", "unittest"],
            ["python3", "-I", "-m", "unittest"],
            [sys.executable, "-m", "http.server", "8000"],
            [sys.executable, "-m", "pip", "install", "evil"],
            [sys.executable, "script_arbitrario.py"],
            [sys.executable, "-m", "unittest", "-c", "print(1)"],
            [sys.executable, "-m", "unittest", "--eval=1"],
            ["pytest", "-c", "evil.ini"],
            ["pytest", "--pyargs", "os"],
            [sys.executable, "-m", "unittest", "discover", "-s", "/etc"],
            [sys.executable, "-m", "unittest", "discover", "-s", "../fuera"],
        ]
        for cmd in casos_maliciosos:
            with self.subTest(cmd=cmd):
                with self.assertRaises(ValueError):
                    OrquestadorMultiAgente.validar_comando_test_seguro(cmd)

    def test_acepta_comandos_tester_legitimos(self):
        casos_validos = [
            [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"],
            [sys.executable, "-m", "pytest", "-q", "-k", "auth"],
            ["pytest", "-v", "tests/test_ok.py"],
        ]
        for cmd in casos_validos:
            with self.subTest(cmd=cmd):
                res = OrquestadorMultiAgente.validar_comando_test_seguro(cmd)
                self.assertEqual(res, cmd)


if __name__ == "__main__":
    unittest.main()
