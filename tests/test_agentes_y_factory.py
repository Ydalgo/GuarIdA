# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path

from guarida_manager.destilador_memoria import MemoriaMulticapaAgnostica
from guarida_manager.evaluacion.benchmarks.tools.bca_worker import (
    evaluar_sustitucion_ab,
    generar_caso_regresion_desde_fallo,
)
from guarida_manager.hardware_detectors import comparar_benchmark_ab_driver
from guarida_manager.msda import CatalogoDinamicoMSDA, MotorMSDA, PlantillaError
from guarida_manager.msda.templates import renderizar_widget_seguro
from guarida_manager.orquestador_agentes import extraer_hunks_diff_compacto
from guarida_manager.security.browser_guard import BrowserGuard
from guarida_manager.security.recovery_integrity import ErrorIntegridadDatos
from guarida_manager.security.security_core import InspectorDLPSalida
from guarida_manager.worker.adapters import TarjetaAgente, negociar_subtarea
from guarida_manager.worker.capabilities.builder import ConstructorCapacidades
from guarida_manager.worker.capabilities.evaluator import EvaluadorCapacidades
from guarida_manager.worker.capabilities.factory import (
    CandidatoCapacidad,
    GeneradorWrapperCLI,
    evaluar_candidato_multicriterio,
)
from guarida_manager.worker.capabilities.registry import RegistroCapacidades


class TestAgentesYCapabilityFactory(unittest.TestCase):
    def test_adr041_061_selector_multicriterio_y_wrapper_cli(self):
        bueno = CandidatoCapacidad("ripgrep-mcp", "MIT", "a" * 32, ram_requerida_gb=0.5, madurez=0.9)
        res_ok = evaluar_candidato_multicriterio(bueno, ram_disponible_gb=16.0)
        self.assertTrue(res_ok["admitido"])
        self.assertGreater(res_ok["score"], 0.8)

        malo_lic = CandidatoCapacidad("prop-tool", "Proprietary", "a" * 32, ram_requerida_gb=0.5, madurez=0.9)
        self.assertFalse(evaluar_candidato_multicriterio(malo_lic, ram_disponible_gb=16.0)["admitido"])

        with tempfile.TemporaryDirectory() as tmp:
            reg = RegistroCapacidades()
            builder = ConstructorCapacidades(Path(tmp) / "sbx", reg)
            gen = GeneradorWrapperCLI(builder)
            cap = gen.generar_wrapper("mi_cli", "1.0.0", "formatear")
            ev = EvaluadorCapacidades.evaluar(cap, registry=reg)
            self.assertTrue(ev.aprobado, msg=f"Hallazgos: {ev.hallazgos}")
            self.assertEqual(cap.state, "EVALUATED")

    def test_adr042_063_ontologia_y_widgets_anti_xss(self):
        with tempfile.TemporaryDirectory() as tmp:
            motor = MotorMSDA(ruta_db=Path(tmp) / "msda.db")
            motor.inicializar(aplicar_seeds=False)
            cat = CatalogoDinamicoMSDA(motor)
            cat.registrar_termino_ontologia(
                "tok_s", "Tokens generados por segundo", "docs/BENCHMARKS/README.md", estado_certificacion="certificado"
            )
            cons = cat.consultar_ontologia_solo_lectura("tok_s")
            self.assertTrue(cons["solo_lectura"])
            self.assertEqual(cons["estado_certificacion"], "certificado")

        widget = renderizar_widget_seguro(
            "tarjeta_metrica",
            '<div class="metric"><h4>{{ titulo }}</h4><span>{{ valor }}</span></div>',
            {"titulo": "<script>alert(1)</script>", "valor": "46.4 tok/s"},
        )
        self.assertNotIn("<script>", widget)
        self.assertIn("&lt;script&gt;", widget)
        with self.assertRaises(PlantillaError):
            renderizar_widget_seguro("script_libre", "{{ x }}", {"x": "1"})

    def test_adr043_056_057_059_062_037(self):
        # ADR-043: diff chunking compacto
        diff = "diff --git a/src/a.py b/src/a.py\n@@ -1,2 +1,2 @@\n-old\n+new\n"
        hunks = extraer_hunks_diff_compacto(diff)
        self.assertEqual(len(hunks), 1)
        self.assertEqual(hunks[0]["archivo"], "src/a.py")

        # ADR-056: BrowserGuard
        bg_cerrado = BrowserGuard(bunker_cerrado=True)
        with self.assertRaises(PermissionError):
            bg_cerrado.preparar_sesion("https://docs.python.org")
        bg_abierto = BrowserGuard(
            dlp=InspectorDLPSalida(dominios_permitidos={"docs.python.org"}),
            bunker_cerrado=False,
        )
        perfil_dir = bg_abierto.preparar_sesion("https://docs.python.org/3/")
        self.assertTrue(perfil_dir.is_dir())
        san = bg_abierto.sanitizar_dom_extraido("<h1>Doc</h1><script>evil()</script><p>Texto</p>")
        self.assertNotIn("evil", san["contenido_md"])
        bg_abierto.cerrar_sesion()

        # ADR-057: Memoria multicapa con integridad
        mem = MemoriaMulticapaAgnostica()
        mem.registrar("procedimental", "fix_docs", {"pasos": ["validar"]}, modelo_origen="qwen2.5-3b")
        items = mem.consultar("procedimental")
        self.assertEqual(len(items), 1)
        mem._registros["procedimental"][0]["clave"] = "alterado"
        with self.assertRaises(ErrorIntegridadDatos):
            mem.consultar("procedimental")

        # ADR-059: regresion desde fallo y sustitucion A/B
        caso = generar_caso_regresion_desde_fallo({"task_id": "t123", "task_type": "select_tests", "result": {"error": "boom"}})
        self.assertTrue(caso["id"].startswith("REG-"))
        sub = evaluar_sustitucion_ab({"fiabilidad": 0.9, "latencia_ms": 200.0}, {"fiabilidad": 0.95, "latencia_ms": 120.0})
        self.assertTrue(sub["proponer_sustitucion"])
        self.assertTrue(sub["requiere_aprobacion_humana"])

        # ADR-062: negociacion multi-agente sin escalada
        t1 = TarjetaAgente("coder_a", ("ast_patch",), frozenset({"read:repo", "write:worktree"}), latencia_media_ms=50.0, fiabilidad=0.98)
        t2 = TarjetaAgente("admin_b", ("ast_patch",), frozenset({"admin:so"}), latencia_media_ms=10.0, fiabilidad=1.0)
        elegido = negociar_subtarea(
            "ast_patch", [t1, t2], scopes_emisor={"read:repo", "write:worktree"}, permiso_solicitado="write:worktree"
        )
        self.assertEqual(elegido["agent_id"], "coder_a")

        # ADR-037: comparativa A/B driver
        ab_drv = comparar_benchmark_ab_driver({"tok_s": 40.0}, {"tok_s": 30.0})
        self.assertTrue(ab_drv["recomendar_rollback"])


if __name__ == "__main__":
    unittest.main()
