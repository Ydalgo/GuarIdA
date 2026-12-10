# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import tempfile
import unittest
from pathlib import Path

from guarida_manager.apoyo_clinico import (
    GestorApoyoClinico,
    analizar_lenguaje_y_emocion,
    extraer_llamada_herramienta_clinica,
)
from guarida_manager.cache import GestorCache
from guarida_manager.downloader.models import CatalogoModelos
from guarida_manager.mcp.server import ServidorMCPGuarida
from guarida_manager.proyectos import GestorProyectos
from guarida_manager.roles import RolAgente
from guarida_manager.web.server import ControladorWebGuarida


class _ClienteChatSimuladoClinico:
    def esta_disponible(self) -> bool:
        return True

    def completar_chat(self, mensajes, **_kwargs):
        return {
            "choices": [
                {
                    "message": {
                        "content": "Sintesis LLM: Se recomienda continuar con Activacion Conductual y registro de pensamientos."
                    }
                }
            ]
        }


class TestApoyoClinico(unittest.TestCase):
    def test_rol_apoyo_clinico_registrado(self):
        self.assertEqual(RolAgente.APOYO_CLINICO.value, "apoyo_clinico")

    def test_analisis_lenguaje_emocion_depresivo_y_ansioso(self):
        texto = (
            "Ultimamente siento mucha tristeza y vacio, nunca tengo ganas de nada y estoy siempre agotado. "
            "Me preocupa todo el tiempo que va a pasar, y si fracaso por mi culpa. "
            "Evito salir y duermo mal por el insomnio."
        )
        res = analizar_lenguaje_y_emocion(texto)
        self.assertGreater(res.total_palabras, 25)
        self.assertLess(res.valencia_afectiva, 0.0)
        self.assertGreater(res.perfil_emocional["tristeza_anhedonia"], 0.25)
        self.assertGreater(res.perfil_emocional["ansiedad_hipervigilancia"], 0.1)
        self.assertGreaterEqual(res.marcadores_cognitivos["pensamiento_dicotomico_absolutismos"], 3)
        self.assertGreaterEqual(res.marcadores_cognitivos["indicadores_rumiacion"], 1)
        self.assertIn(res.nivel_riesgo, ("moderado", "alto"))

    def test_deteccion_riesgo_critico_determinista(self):
        texto = "Ya no aguanto mas, siento que no quiero vivir y he pensado en quitarme la vida."
        res = analizar_lenguaje_y_emocion(texto)
        self.assertEqual(res.nivel_riesgo, "critico")
        self.assertTrue(any(a.startswith("ALERTA_CRITICA") for a in res.alertas_seguridad))

    def test_registro_longitudinal_peticion_profesional_y_prioridad_no_farmacologica(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "clinica_test.db"
            gestor = GestorApoyoClinico(ruta_db=db_path)

            peticion = {
                "foco_diagnostico": "Diferenciar TAG vs Trastorno Adaptativo",
                "preguntas_especificas": ["Explorar estresores laborales recientes"],
                "escalas_solicitadas": ["GAD-7", "PHQ-9"],
                "notas_clinicas_profesional": "Paciente colaboradora, ligero temblor distal.",
                "priorizar_enfoque_no_farmacologico": True,
            }
            inf1 = gestor.registrar_y_analizar_sesion(
                paciente_id="PAC-001",
                texto_sesion=(
                    "Estoy muy nervioso y preocupado, siempre pienso que algo saldra mal, "
                    "no duermo por el insomnio y mi correo es ana@ejemplo.com."
                ),
                peticion_profesional=peticion,
            )
            self.assertEqual(inf1["resumen_sesion"]["numero_sesion"], 1)
            self.assertGreaterEqual(inf1["resumen_sesion"]["redacciones_rgpd"], 1)
            self.assertTrue(inf1["evolucion_longitudinal"]["es_linea_base"])
            self.assertIn("GAD-7", inf1["camino_diagnostico_diferencial"]["escalas_psicometricas_sugeridas"])
            self.assertTrue(
                any(
                    "Diferenciar TAG vs Trastorno Adaptativo" in q
                    for q in inf1["camino_diagnostico_diferencial"]["preguntas_clave_proxima_sesion"]
                )
            )
            plan = inf1["plan_terapeutico_basado_en_evidencia"]
            self.assertFalse(plan["criterio_medicacion"]["valoracion_farmacologica_necesaria"])
            self.assertIn("NO INDICADA EN PRIMERA LINEA", plan["criterio_medicacion"]["estado_recomendacion"])
            self.assertGreaterEqual(len(plan["intervenciones_prioritarias"]), 1)
            self.assertIn("# Informe Clinico de Sesion #1", inf1["informe_markdown"])

            inf2 = gestor.registrar_y_analizar_sesion(
                paciente_id="PAC-001",
                texto_sesion="Hoy me siento mas tranquilo, con calma y alivio, he podido descansar mejor y avanzar.",
            )
            self.assertEqual(inf2["resumen_sesion"]["numero_sesion"], 2)
            self.assertFalse(inf2["evolucion_longitudinal"]["es_linea_base"])
            self.assertEqual(inf2["evolucion_longitudinal"]["tendencia_valencia"], "mejoria_afectiva")
            self.assertGreater(inf2["evolucion_longitudinal"]["delta_valencia_vs_anterior"], 0.0)

            historial = gestor.obtener_historial_paciente("PAC-001")
            self.assertEqual(len(historial), 2)
            pacientes = gestor.listar_pacientes()
            self.assertEqual(len(pacientes), 1)
            self.assertEqual(pacientes[0]["total_sesiones"], 2)

    def test_herramientas_mcp_clinicas(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cache = GestorCache(
                ruta_base_datos=tmp_dir / "config.db",
                ruta_db_proyectos=tmp_dir / "proyectos.db",
                ruta_db_sesiones=tmp_dir / "sesiones.db",
            )
            proy = GestorProyectos(gestor_cache=cache)
            clin = GestorApoyoClinico(ruta_db=tmp_dir / "clinica.db")
            mcp = ServidorMCPGuarida(gestor_cache=cache, gestor_proyectos=proy, gestor_clinico=clin)

            nombres = {t["name"] for t in mcp.definiciones_herramientas()}
            self.assertIn("guarida_analizar_patron_clinico", nombres)
            self.assertIn("guarida_registrar_sesion_clinica", nombres)
            self.assertIn("guarida_obtener_historial_clinico", nombres)

            resp1 = mcp.procesar_mensaje(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "guarida_registrar_sesion_clinica",
                        "arguments": {
                            "paciente_id": "PAC-MCP-1",
                            "texto_sesion": "Siento tristeza y apatia, evito hablar con nadie.",
                            "foco_diagnostico": "Evaluar activacion conductual",
                        },
                    },
                }
            )
            datos1 = json.loads(resp1["result"]["content"][0]["text"])
            self.assertEqual(datos1["informe"]["resumen_sesion"]["paciente_id"], "PAC-MCP-1")

            resp2 = mcp.procesar_mensaje(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "guarida_obtener_historial_clinico",
                        "arguments": {"paciente_id": "PAC-MCP-1"},
                    },
                }
            )
            datos2 = json.loads(resp2["result"]["content"][0]["text"])
            self.assertEqual(len(datos2["sesiones"]), 1)

    def test_web_controlador_clinico_y_comando_chat(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cache = GestorCache(
                ruta_base_datos=tmp_dir / "config.db",
                ruta_db_proyectos=tmp_dir / "proyectos.db",
                ruta_db_sesiones=tmp_dir / "sesiones.db",
            )
            clin = GestorApoyoClinico(ruta_db=tmp_dir / "clinica.db")
            ctrl = ControladorWebGuarida(
                gestor_cache=cache,
                cliente=_ClienteChatSimuladoClinico(),
                gestor_clinico=clin,
            )

            res_rapido = ctrl.analizar_patron_clinico("Me siento muy ansioso y preocupado todo el dia.")
            self.assertIn("analisis", res_rapido)

            inf = ctrl.registrar_sesion_clinica(
                paciente_id="PAC-WEB-1",
                texto_sesion="Siento tristeza constante, culpa e insomnio.",
                usar_modelo=True,
            )
            self.assertIn("Sintesis LLM:", inf["sintesis_modelo_llm"])

            res_cmd = ctrl.procesar_turno_chat("/clinica PAC-WEB-1 | Hoy estoy mas tranquilo y con alivio.")
            self.assertTrue(res_cmd["comando"])
            self.assertIn("# Informe Clinico de Sesion #2", res_cmd["respuesta"])

    def test_catalogo_modelos_clinicos(self):
        clinicos = [m for m, _ in CatalogoModelos.listar_modelos(categoria="clinico")]
        ids = {m.id for m in clinicos}
        self.assertEqual(
            ids,
            {
                "mmed-llama3-8b-q4",
                "biomistral-7b-q4",
                "openbiollm-llama3-8b-q4",
                "mentalhealth-chat-7b-q4",
                "mentallama-chat-7b-q4",
            },
        )

    def test_autodescubrimiento_y_bucle_tool_calling_clinico_en_chat(self):
        class _ClienteToolCallingClinico:
            def __init__(self):
                self.llamadas = []

            def esta_disponible(self) -> bool:
                return True

            def completar_chat(self, mensajes, **_kwargs):
                self.llamadas.append(mensajes)
                if len(self.llamadas) == 1:
                    return {
                        "choices": [
                            {
                                "message": {
                                    "content": (
                                        '<tool_call>{"tool": "guarida_analizar_patron_clinico", '
                                        '"arguments": {"texto": "Siento mucha ansiedad y nunca puedo dormir"}}</tool_call>'
                                    )
                                }
                            }
                        ]
                    }
                return {
                    "choices": [
                        {
                            "message": {
                                "content": "Informe final al profesional basado en la herramienta: priorizar TCC-I y regulacion fisiologica."
                            }
                        }
                    ]
                }

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cache = GestorCache(
                ruta_base_datos=tmp_dir / "config.db",
                ruta_db_proyectos=tmp_dir / "proyectos.db",
                ruta_db_sesiones=tmp_dir / "sesiones.db",
            )
            clin = GestorApoyoClinico(ruta_db=tmp_dir / "clinica.db")
            cli = _ClienteToolCallingClinico()
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli, gestor_clinico=clin)

            cmd_on = ctrl.procesar_turno_chat("/clinica modo on")
            self.assertTrue(cmd_on["comando"])
            self.assertTrue(ctrl.modo_clinico_activo)

            res = ctrl.procesar_turno_chat("Evalua este relato del paciente por favor.")
            self.assertEqual(len(cli.llamadas), 2)
            sys_prompt = cli.llamadas[0][0]["content"]
            self.assertIn("[HERRAMIENTAS CLINICAS DISPONIBLES EN GUARIDA]", sys_prompt)
            self.assertIn("guarida_analizar_patron_clinico", sys_prompt)
            self.assertIn("[RESULTADO HERRAMIENTA guarida_analizar_patron_clinico]", cli.llamadas[1][-1]["content"])
            self.assertIn("TCC-I", res["respuesta"])

            parsed = extraer_llamada_herramienta_clinica('<tool_call>{"tool": "x", "arguments": {"a": 1}}</tool_call>')
            self.assertEqual(parsed, ("x", {"a": 1}))

    def test_observacion_multimodal_efimera_sin_almacenar_multimedia(self):
        with tempfile.TemporaryDirectory() as tmp:
            gestor = GestorApoyoClinico(ruta_db=Path(tmp) / "clinica_mm.db")
            inf = gestor.registrar_y_analizar_sesion(
                paciente_id="PAC-MM-1",
                texto_sesion="Me cuesta concentrarme en clase y me agobia el ruido.",
                observacion_multimodal={
                    "video_base64": "AAAA_DATO_CRUDO_IGNORADO",
                    "audio_prosodia": {
                        "velocidad_habla_ppm": 182.0,
                        "variabilidad_tono_f0_hz": 12.0,
                        "latencia_respuesta_s": 3.5,
                    },
                    "video_conducta": {
                        "contacto_visual_pct": 25.0,
                        "agitacion_motora_score": 0.78,
                        "estereotipias_detectadas_n": 2,
                    },
                    "imagen_clinica": {
                        "resumen_visual_sanitizado": "Dibujo geometrico firmado por juan@correo.es",
                    },
                },
            )
            mm = inf["observacion_multimodal"]
            self.assertTrue(mm["multimedia_descartada"])
            self.assertNotIn("video_base64", mm)
            self.assertNotIn("juan@correo.es", mm["imagen_clinica"]["resumen_visual_sanitizado"])
            escalas = inf["camino_diagnostico_diferencial"]["escalas_psicometricas_sugeridas"]
            self.assertIn("ASRS v1.1 (TDAH)", escalas)
            self.assertIn("AQ (Cociente del Espectro Autista)", escalas)

    def test_bateria_afinamiento_clinico_diferenciado(self):
        from guarida_manager.tuning.bateria import BateriaEstresLlama
        from guarida_manager.tuning.perfiles import PerfilBateria
        from guarida_manager.tuning.scoring import EvaluadorScoring

        class _ClienteClinicoEval:
            def completar_chat(self, **_kwargs):
                return {
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    '{"descarte_organico":"TSH y tiroides",'
                                    '"escala_cribado":"PHQ-9",'
                                    '"intervencion_primera_linea":"Activacion Conductual y TCC-I",'
                                    '"medicacion_primera_linea":false}'
                                )
                            }
                        }
                    ],
                    "timings": {"predicted_n": 32, "predicted_per_second": 18.0, "prompt_per_second": 45.0, "prompt_ms": 120.0},
                }

        perfil = PerfilBateria(
            nombre="test_clinico",
            descripcion="Test clinico",
            repeticiones_min=1,
            repeticiones_max=1,
            calentamientos_descartados=0,
            enfriamiento_segundos=0.0,
        )
        bateria = BateriaEstresLlama(cliente=_ClienteClinicoEval(), perfil=perfil)
        ejecs = bateria.ejecutar_escenario_razonamiento_clinico()
        self.assertEqual(len(ejecs), 1)
        self.assertEqual(ejecs[0]["escenario"], "razonamiento_clinico")
        self.assertEqual(ejecs[0]["calidad_pct"], 100.0)
        resumen = EvaluadorScoring.extraer_metricas_resumen(ejecs)
        self.assertEqual(resumen["precision_desglose"]["clinico_pct"], 100.0)


if __name__ == "__main__":
    unittest.main()
