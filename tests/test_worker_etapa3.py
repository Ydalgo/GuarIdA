# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path

from guarida_manager.servicios.autoridad import GestorCentralizadoAutoridad
from guarida_manager.worker.capabilities.builder import ConstructorCapacidades
from guarida_manager.worker.capabilities.evaluator import EvaluadorCapacidades
from guarida_manager.worker.capabilities.registry import RegistroCapacidades


class TestWorkerEtapa3CapacidadesYAutoridad(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sandbox_root = Path(self.tmp.name) / "sandbox_caps"
        self.autoridad = GestorCentralizadoAutoridad()
        self.registry = RegistroCapacidades(autoridad=self.autoridad)
        self.builder = ConstructorCapacidades(self.sandbox_root, self.registry)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ciclo_completo_construccion_evaluacion_y_bloqueo_autoaprobacion(self):
        codigo_ok = (
            "def sumar_seguro(a: int, b: int) -> int:\n"
            "    if not isinstance(a, int) or not isinstance(b, int):\n"
            "        raise ValueError('Entrada invalida')\n"
            "    return a + b\n"
        )
        tests_ok = (
            "import unittest\n"
            "from capability import sumar_seguro\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertEqual(sumar_seguro(2, 3), 5)\n"
            "    def test_invalido(self):\n"
            "        with self.assertRaises(ValueError):\n"
            "            sumar_seguro('x', 1)\n"
        )

        cap = self.builder.construir_en_sandbox(
            "sumador", "1.0.0", codigo_ok, codigo_pruebas=tests_ok
        )
        self.assertEqual(cap.state, "SANDBOXED")

        ev = EvaluadorCapacidades.evaluar(cap, registry=self.registry, actor_evaluador="worker")
        self.assertTrue(ev.aprobado, msg=f"Hallazgos inesperados: {ev.hallazgos}")
        self.assertEqual(cap.state, "EVALUATED")

        # El worker o SLM NO puede auto-aprobarse ni alterar politicas
        with self.assertRaises(PermissionError):
            self.registry.transicionar("sumador", "1.0.0", "APPROVED", actor="worker")
        with self.assertRaises(PermissionError):
            self.registry.transicionar("sumador", "1.0.0", "APPROVED", actor="slm")

        dec_pol = self.autoridad.verificar_modificacion_politica_worker("worker")
        self.assertEqual(dec_pol.veredicto, "DENEGAR")
        self.assertTrue(any(a["estado"] == "DENEGADO" for a in self.autoridad.listar_auditoria()))

        # Solo un actor humano/admin puede aprobar y activar
        self.registry.transicionar("sumador", "1.0.0", "APPROVED", actor="humano")
        self.registry.transicionar("sumador", "1.0.0", "ACTIVE", actor="admin")
        self.assertEqual(self.registry.obtener_activa("sumador").version, "1.0.0")

    def test_evaluador_rechaza_codigo_inseguro_y_rutas_prohibidas(self):
        cap_mala = self.builder.construir_en_sandbox(
            "lector_prohibido",
            "1.0.0",
            "import subprocess\ndef f():\n    return open('.env').read()\n",
        )
        ev = EvaluadorCapacidades.evaluar(cap_mala, registry=self.registry)
        self.assertFalse(ev.aprobado)
        self.assertGreaterEqual(len(ev.hallazgos), 2)
        self.assertEqual(cap_mala.state, "SANDBOXED")

    def test_reversibilidad_ante_version_defectuosa(self):
        pruebas_min = (
            "import unittest\n"
            "from capability import ok\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertIn(ok(), (1, 2))\n"
        )
        c1 = self.builder.construir_en_sandbox(
            "cap_rev", "1.0.0", "def ok(): return 1\n", codigo_pruebas=pruebas_min
        )
        ev1 = EvaluadorCapacidades.evaluar(c1, registry=self.registry)
        self.assertTrue(ev1.aprobado, msg=f"Hallazgos c1: {ev1.hallazgos}")
        self.registry.transicionar("cap_rev", "1.0.0", "APPROVED", actor="humano")
        self.registry.transicionar("cap_rev", "1.0.0", "ACTIVE", actor="humano")

        c2 = self.builder.construir_en_sandbox(
            "cap_rev", "2.0.0", "def ok(): return 2\n", codigo_pruebas=pruebas_min
        )
        ev2 = EvaluadorCapacidades.evaluar(c2, registry=self.registry)
        self.assertTrue(ev2.aprobado, msg=f"Hallazgos c2: {ev2.hallazgos}")
        self.registry.transicionar("cap_rev", "2.0.0", "APPROVED", actor="humano")
        self.registry.transicionar("cap_rev", "2.0.0", "ACTIVE", actor="humano")
        self.assertEqual(self.registry.obtener_activa("cap_rev").version, "2.0.0")

        # Deshabilitar v2.0.0 revierte automaticamente a v1.0.0
        restaurada = self.registry.deshabilitar_y_revertir("cap_rev", "2.0.0", actor="humano")
        self.assertIsNotNone(restaurada)
        self.assertEqual(restaurada.version, "1.0.0")
        self.assertEqual(self.registry.obtener_activa("cap_rev").version, "1.0.0")


if __name__ == "__main__":
    unittest.main()
