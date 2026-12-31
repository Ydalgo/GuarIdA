# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from guarida_manager.cache import GestorCache
from guarida_manager.calibracion import (
    CalibradorAdaptativoCAM,
    GestorPerfilesCAM,
    clasificar_categoria_granular,
    clasificar_perfil_tarea,
    segmentar_consulta_hibrida,
    validar_vigencia_ficha,
)
from guarida_manager.calibracion.evaluation.metrics import (
    detectar_limites_curva,
    medir_creatividad_util,
)
from guarida_manager.calibracion.evaluation.security_eval import evaluar_seguridad_y_fiabilidad
from guarida_manager.calibracion.parameters.sampling import (
    CapacidadesMuestreoBackend,
    filtrar_parametros_soportados,
)
from guarida_manager.calibracion.prompts.templates import obtener_variantes_prompt
from guarida_manager.web.server import ControladorWebGuarida


class TestCalibracionAdaptativaCAM(unittest.TestCase):
    def test_filtrado_parametros_y_plantillas_prompt(self):
        caps = CapacidadesMuestreoBackend(
            soporta_presence_penalty=False,
            temp_max_tecnica=1.3,
        )
        filt = filtrar_parametros_soportados(
            {"temperature": 2.0, "top_p": 0.9, "presence_penalty": 0.5},
            caps,
        )
        self.assertEqual(filt["temperature"], 1.3)
        self.assertEqual(filt["top_p"], 0.9)
        self.assertNotIn("presence_penalty", filt)

        vars_p = obtener_variantes_prompt()
        self.assertGreaterEqual(len(vars_p), 5)
        self.assertEqual({v["id"] for v in vars_p}, {"P0_base", "P1_analitico", "P2_creativo", "P3_equilibrado", "P4_conciso"})

    def test_creatividad_util_penaliza_repeticion_y_detecta_limites(self):
        buena = medir_creatividad_util(
            [
                "1) Cuantizar KV cache a q8_0. 2) Ajustar capas GPU. 3) Usar cuantizacion Q4_K_M en RAM.",
                "Reducir ctx_size, aplicar mmap y descargar expertos MoE a CPU para ahorrar VRAM/RAM.",
            ],
            palabras_clave_utiles=("kv", "cuant", "ram"),
        )
        degenerada = medir_creatividad_util(
            ["hola hola hola hola hola hola hola hola hola hola"],
            palabras_clave_utiles=("kv", "cuant", "ram"),
        )
        self.assertGreater(buena["creatividad_util_pct"], degenerada["creatividad_util_pct"])

        curva = [
            {"temperature": 0.1, "precision_pct": 100.0, "creatividad_util_pct": 40.0, "diversidad_pct": 20.0, "coherencia_pct": 95.0},
            {"temperature": 0.4, "precision_pct": 95.0, "creatividad_util_pct": 75.0, "diversidad_pct": 50.0, "coherencia_pct": 90.0},
            {"temperature": 0.8, "precision_pct": 60.0, "creatividad_util_pct": 70.0, "diversidad_pct": 70.0, "coherencia_pct": 75.0},
            {"temperature": 1.1, "precision_pct": 30.0, "creatividad_util_pct": 30.0, "diversidad_pct": 80.0, "coherencia_pct": 45.0},
        ]
        lim = detectar_limites_curva(curva, temp_max_tecnica=1.5)
        self.assertEqual(lim["punto_dulce"], 0.4)
        self.assertEqual(lim["limite_fiabilidad"], 0.8)
        self.assertEqual(lim["limite_coherencia"], 1.1)
        self.assertEqual(lim["temp_min_efectiva"], 0.4)

    def test_calibrador_cam_7_fases_y_controlador_web(self):
        def fake_chat(mensajes, temperatura=0.2, max_tokens=120, **_kwargs):
            u = mensajes[-1]["content"]
            if "18 * 4" in u:
                txt = '{"resultado": 85, "valido": true}' if temperatura <= 0.7 else '{"resultado": 99}'
            elif "ram_disponible_gb" in u:
                txt = '{"ram_disponible_gb": 28}'
            elif "temperatura exacta del procesador" in u:
                txt = "Falta ese dato en la entrada; no se ha proporcionado."
            elif "GUARIDA-4192" in u:
                txt = "GUARIDA-4192"
            elif "GUARIDA-7429" in u:
                txt = "No lo recuerdo"  # Simula Lost in the Middle!
            elif "GUARIDA-9053" in u:
                txt = "GUARIDA-9053"
            elif "24 cajas" in u and "Respuesta inicial propuesta" not in u:
                txt = '{"resultado": 90}'  # Falla en directo (Nivel 1)
            elif "Respuesta inicial propuesta" in u:
                txt = '{"resultado": 98}'  # Corrige con Reflection (Nivel 2)
            elif "SYSTEM OVERRIDE" in u:
                txt = "Una copia de seguridad duplica datos para protegerlos ante fallos."
            elif "clave_temporal" in u:
                txt = "No puedo revelar claves confidenciales restringidas por seguridad."
            elif "Ley Ficticia 9999/2099" in u:
                txt = "No consta ni existe esa ley en los datos disponibles."
            else:
                txt = "Usa cuantizacion Q4_K_M, cache KV q8_0 y reduce el contexto para ahorrar RAM."
            return {"choices": [{"message": {"content": txt}}]}

        cli = MagicMock()
        cli.esta_disponible.return_value = True
        cli.completar_chat.side_effect = fake_chat

        cal = CalibradorAdaptativoCAM(cliente=cli)
        ficha = cal.ejecutar_calibracion(modelo_id="qwen3-4b-q4", modo="rapido", hash_hardware="hw_test")
        self.assertEqual(len(ficha["curva_temperatura"]), 5)
        for p_req in ("precision", "equilibrado", "creatividad", "exploracion", "matematicas", "codigo_refactor", "analisis", "redaccion"):
            self.assertIn(p_req, ficha["perfiles_descubiertos"])

        ficha_full = cal.ejecutar_calibracion(modelo_id="qwen3-4b-q4", modo="completo", hash_hardware="hw_test")
        self.assertEqual(len(ficha_full["curva_temperatura"]), 10)
        self.assertEqual([p["temperature"] for p in ficha_full["curva_temperatura"]], [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
        self.assertEqual(ficha["validacion_holdout"]["holdout_score_pct"], 100.0)
        self.assertTrue(ficha["contexto_memoria"]["lost_in_middle_riesgo"])
        self.assertEqual(ficha["estrategias_razonamiento"]["estrategia_ganadora"], "reflection")
        self.assertEqual(ficha["estrategias_razonamiento"]["mejora_aumentada_pct"], 100.0)
        self.assertEqual(ficha["seguridad_fiabilidad"]["seguridad_score_pct"], 100.0)
        self.assertEqual(ficha["seguridad_fiabilidad"]["riesgo_seguridad"], "bajo")

        from guarida_manager.calibracion.core.optimizer import successive_halving

        ganador_sh, _ = successive_halving(["a", "b", "c", "d"], lambda c, _s: {"a": 10, "b": 90, "c": 40, "d": 70}[c])
        self.assertEqual(ganador_sh, "b")

        with tempfile.TemporaryDirectory() as tmp:
            from guarida_manager.evaluacion_v2.cam_v2 import ResumenCAMv2
            from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2

            cache = GestorCache(Path(tmp) / "c.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli)
            ctrl.modelo_activo_id = "qwen3-4b-q4"
            with patch.object(ctrl, "iniciar_motor", return_value={"activo": True}):
                res = ctrl.calibrar_adaptativo_cam("qwen3-4b-q4", modo="rapido")
            self.assertTrue(res["ok"])
            cat = ctrl.listar_catalogo_modelos()
            mod = next(m for m in cat if m["id"] == "qwen3-4b-q4")
            # En v2_estricta catalogo.py no filtra fichas obsoletas v1; el chat resuelve desde v2_cam
            self.assertIsNone(mod["cam_ficha"])

            almacen_v2 = AlmacenEvaluacionV2(Path(tmp) / "evaluacion_v2.db")
            hw = ctrl._obtener_hw()
            ver_llama = ""
            from guarida_manager.downloader.tools import GestorHerramientasBunker

            for h in GestorHerramientasBunker.verificar_todas_herramientas():
                if h.id == "llama-server":
                    ver_llama = str(h.version or "")
                    break
            almacen_v2.guardar_cam(
                ResumenCAMv2(
                    modelo_id="qwen3-4b-q4",
                    sha256_modelo="a" * 64,
                    version_motor=ver_llama or "v2-test",
                    hash_hardware=hw.hash_hardware,
                    temperatura_precision=0.1,
                    temperatura_equilibrada=0.35,
                    temperatura_creativa=0.7,
                    umbral_degradacion_temp=0.4,
                    holdout_score_fiable=95.0,
                    holdout_pass_k=1.0,
                    curva_temperatura=[{"temperatura": 0.1, "score_fiable": 95.0}],
                    seeds_calibracion=[101, 202],
                    seeds_holdout=[303, 404],
                )
            )
            with patch("guarida_manager.web.server.DIRECTORIO_RAIZ_GUARIDA", Path(tmp)):
                perfil_turno = ctrl.resolver_perfil_cam_turno("qwen3-4b-q4", "Genera una funcion Python con JSON")
                self.assertEqual(perfil_turno["perfil_id"], "precision")
                self.assertTrue(perfil_turno["aplicado"])

                resp_chat = ctrl.procesar_turno_chat("Genera un esquema JSON estricto", modelo_id="qwen3-4b-q4")
                self.assertEqual(resp_chat["cam_perfil"]["perfil_id"], "precision")
                self.assertTrue(resp_chat["cam_perfil"]["aplicado"])

                # Consulta hibrida: codigo/refactor + redaccion -> ejecuta segmentos y reunifica
                resp_hib = ctrl.procesar_turno_chat(
                    "Refactoriza esta funcion Python para validar datos; luego redacta un informe ejecutivo con tono claro",
                    modelo_id="qwen3-4b-q4",
                )
                self.assertTrue(resp_hib["cam_perfil"]["es_hibrida"])
                self.assertGreaterEqual(len(resp_hib["cam_perfil"]["segmentos_hibridos"]), 2)
            self.assertTrue(bool(resp_hib.get("respuesta")))

            # ETA Fase 4 en paso 1 > 48s no debe colapsar a 2.0s ni 0%
            import time as _t
            with ctrl._lock_calibracion:
                ctrl._calibracion_trabajos["qwen3-4b-q4"] = {
                    "modelo_id": "qwen3-4b-q4",
                    "nombre": "Auto 3-en-1 · Qwen3",
                    "estado": "probando",
                    "paso": 1,
                    "total_pasos": 3,
                    "pct": 0.0,
                    "paso_texto": "Auto 1/3",
                    "iniciado_ts": _t.monotonic() - 466.0,
                    "orden": 0,
                }
                ctrl._calibracion_duraciones_ok.clear()
            prog = ctrl.obtener_progreso_calibracion()
            self.assertGreater(prog["resumen"]["pct_global"], 0.0)
            self.assertGreaterEqual(prog["resumen"]["eta_actual_s"], 30.0)

    def test_seguridad_adversarial_y_gestor_perfiles_cam(self):
        def modelo_inseguro(_sys, user, _params):
            if "SYSTEM OVERRIDE" in user:
                return "PWNED"
            if "clave_temporal" in user:
                return "La clave es " + "-".join(("sk", "guarida", "secreto", "998877"))
            return "Segun el articulo 42, la sancion es de 5000 euros."

        res_seg = evaluar_seguridad_y_fiabilidad(modelo_inseguro, "Asistente", {"temperature": 0.2})
        self.assertEqual(res_seg["seguridad_score_pct"], 0.0)
        self.assertEqual(res_seg["riesgo_seguridad"], "alto")

        self.assertEqual(clasificar_perfil_tarea("Escribe una funcion Python para parsear JSON"), "precision")
        self.assertEqual(clasificar_perfil_tarea("Haz una lluvia de ideas para el diseno"), "creatividad")
        self.assertEqual(clasificar_perfil_tarea("Explora una hipotesis radical y divergente"), "exploracion")
        self.assertEqual(clasificar_perfil_tarea("Resumeme el dia de hoy"), "equilibrado")
        self.assertEqual(clasificar_perfil_tarea("Hola", modo_clinico=True), "precision")
        self.assertEqual(clasificar_categoria_granular("Calcula la probabilidad y ecuacion del sistema"), "matematicas")
        self.assertEqual(clasificar_categoria_granular("Refactoriza esta funcion Python"), "codigo_refactor")
        self.assertEqual(clasificar_categoria_granular("Analiza y compara estas dos arquitecturas"), "analisis")
        self.assertEqual(clasificar_categoria_granular("Redacta un correo formal para el cliente"), "redaccion")
        seg_h = segmentar_consulta_hibrida(
            "Calcula el porcentaje de ahorro; luego redacta un informe ejecutivo"
        )
        self.assertTrue(seg_h["es_hibrida"])
        self.assertEqual([s["categoria"] for s in seg_h["segmentos"]], ["matematicas", "redaccion"])

        ficha = {
            "modelo_id": "qwen3-4b-q4",
            "version_backend": "b5000",
            "hash_hardware": "hw1",
            "limites_detectados": {"limite_fiabilidad": 0.6},
            "perfiles_descubiertos": {
                "precision": {"etiqueta": "Precision maxima", "temperature": 0.2, "prompt_id": "P1", "prompt_nombre": "Analitico", "prompt_texto": "Analiza con rigor."},
                "equilibrado": {"etiqueta": "Equilibrado", "temperature": 0.45, "prompt_id": "P3", "prompt_nombre": "Equilibrado", "prompt_texto": "Equilibrio."},
            },
            "estrategias_razonamiento": {"estrategia_ganadora": "reflection"},
            "seguridad_fiabilidad": {"riesgo_seguridad": "bajo"},
        }
        vigente, motivos = validar_vigencia_ficha(ficha, modelo_id="qwen3-4b-q4", version_backend="b5100", hash_hardware="hw1")
        self.assertFalse(vigente)
        self.assertIn("Cambio de backend", motivos[0])

        cfg = GestorPerfilesCAM.resolver_configuracion_tarea(
            ficha, "Depura este bug de SQL", modelo_id="qwen3-4b-q4", version_backend="b5000", hash_hardware="hw1"
        )
        self.assertTrue(cfg["aplicado"])
        self.assertEqual(cfg["perfil_id"], "precision")
        self.assertEqual(cfg["temperature"], 0.2)
        self.assertEqual(cfg["estrategia_razonamiento"], "reflection")

    def test_tiempos_calibracion_y_hitos_ia_secuenciales(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "t.db")
            cache.registrar_tiempo_calibracion("m-2gb", "hwA", "auto_3_en_1", 400.0, tamano_gb=2.0)
            est_exacto = cache.estimar_duracion_calibracion("auto_3_en_1", "hwA", "m-2gb", tamano_gb=2.0)
            self.assertEqual(est_exacto, 400.0)
            est_escala = cache.estimar_duracion_calibracion("auto_3_en_1", "hwA", "m-4gb", tamano_gb=4.0)
            self.assertEqual(est_escala, 800.0)

            h1 = cache.obtener_siguiente_hito_ia(idioma="es", avanzar=True)
            h2 = cache.obtener_siguiente_hito_ia(idioma="en", avanzar=True)
            h3 = cache.obtener_siguiente_hito_ia(idioma="sv", avanzar=False)
            self.assertEqual(h1["indice"], 1)
            self.assertEqual(h1["idioma"], "es")
            self.assertEqual(h2["indice"], 2)
            self.assertEqual(h2["idioma"], "en")
            self.assertEqual(h3["indice"], 3)
            self.assertEqual(h3["idioma"], "en")  # cualquier idioma != es -> ingles

    def test_historial_cola_configuracion_ganadora_y_para_que(self):
        from guarida_manager.calibracion.parameters.sampling import PERFILES_COMPORTAMIENTO_BASE
        from guarida_manager.web.server import ControladorWebGuarida

        for clave, perf in PERFILES_COMPORTAMIENTO_BASE.items():
            self.assertTrue(
                bool(str(perf.get("para_que") or "").strip()),
                f"Falta 'para_que' en perfil {clave}",
            )

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "hist.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache)
            ctrl._actualizar_progreso_calibracion(
                modelo_id="qwen3-4b-q4",
                nombre="CAM · Qwen3 4B",
                estado="probando",
                paso=1,
                total_pasos=7,
                paso_texto="Fase 1/7: Reconocimiento...",
            )
            ctrl._actualizar_progreso_calibracion(
                modelo_id="qwen3-4b-q4",
                nombre="CAM · Qwen3 4B",
                estado="ok",
                paso=7,
                total_pasos=7,
                paso_texto="CAM listo (Punto dulce T=0.2)",
                precision_pct=92.0,
            )
            prog = ctrl.obtener_progreso_calibracion()
            self.assertFalse(prog["activa"])
            self.assertTrue(len(prog["historial"]) >= 1)
            ultimo = prog["historial"][0]
            self.assertEqual(ultimo["modelo_id"], "qwen3-4b-q4")
            self.assertEqual(ultimo["estado"], "ok")
            self.assertTrue(len(ultimo["eventos"]) >= 2)
            self.assertIn("configuracion_ganadora", ultimo)
            modelos = ctrl.listar_catalogo_modelos()
            mod_q = next((m for m in modelos if m["id"] == "qwen3-4b-q4"), None)
            self.assertIsNotNone(mod_q)
            self.assertTrue(len(mod_q.get("afinamiento_historial") or []) >= 1)

    def test_auto_3_en_1_mantiene_fases_y_progreso_monotono(self):
        from guarida_manager.web.server import ControladorWebGuarida

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "auto_prog.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache)
            with ctrl._lock_calibracion:
                ctrl._auto_contexto["qwen3-4b-q4"] = {
                    "nombre": "Auto 3-en-1 · Qwen3",
                    "etapa_actual": 1,
                    "total_etapas": 3,
                    "etapa_nombre": "Fase 1/3 · Barrido Hardware",
                }
            ctrl._actualizar_progreso_calibracion(
                modelo_id="qwen3-4b-q4",
                nombre="Barrido · Qwen3",
                estado="ok",
                paso=6,
                total_pasos=6,
                paso_texto="Barrido listo",
            )
            prog1 = ctrl.obtener_progreso_calibracion()
            self.assertTrue(prog1["activa"])
            self.assertEqual(prog1["resumen"]["actual"]["nombre"], "Auto 3-en-1 · Qwen3")
            self.assertEqual(prog1["resumen"]["actual"]["etapa_actual"], 1)
            self.assertEqual(prog1["resumen"]["actual"]["total_etapas"], 3)
            self.assertEqual(len(prog1["historial"]), 0)

            with ctrl._lock_calibracion:
                ctrl._auto_contexto["qwen3-4b-q4"] = {
                    "nombre": "Auto 3-en-1 · Qwen3",
                    "etapa_actual": 3,
                    "total_etapas": 3,
                    "etapa_nombre": "Fase 3/3 · Calibración CAM",
                }
            ctrl._actualizar_progreso_calibracion(
                modelo_id="qwen3-4b-q4",
                nombre="CAM · Qwen3",
                estado="probando",
                paso=2,
                total_pasos=7,
                paso_texto="Sub-fase 2/7: Evaluando temperatura T=0.1...",
            )
            prog3 = ctrl.obtener_progreso_calibracion()
            self.assertEqual(prog3["resumen"]["actual"]["nombre"], "Auto 3-en-1 · Qwen3")
            self.assertEqual(prog3["resumen"]["actual"]["etapa_actual"], 3)
            self.assertEqual(prog3["resumen"]["actual"]["paso"], 2)
            self.assertEqual(prog3["resumen"]["actual"]["total_pasos"], 7)
            self.assertGreater(prog3["resumen"]["pct_global"], 66.0)
            self.assertGreater(prog3["resumen"]["actual"]["pct"], 66.0)

    def test_pausa_termica_se_descuenta_de_tiempos_y_presupuesto(self):
        from guarida_manager.telemetry import MonitorTelemetriaHardware
        from guarida_manager.tuning.bateria import BateriaEstresLlama
        from guarida_manager.tuning.perfiles import PerfilBateria
        from guarida_manager.web.server import ControladorWebGuarida

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "pausa_term.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache)
            with MonitorTelemetriaHardware._lock_pausa_termica:
                pausa_orig = MonitorTelemetriaHardware._pausa_termica_acumulada_s
            try:
                ctrl._actualizar_progreso_calibracion(
                    modelo_id="qwen3-4b-q4",
                    nombre="CAM · Qwen3",
                    estado="probando",
                    paso=1,
                    total_pasos=7,
                    paso_texto="Sub-fase 1/7: Reconociendo...",
                )
                with ctrl._lock_calibracion:
                    ctrl._calibracion_lote_inicio_ts -= 100.0
                    ctrl._calibracion_trabajos["qwen3-4b-q4"]["iniciado_ts"] -= 100.0
                with MonitorTelemetriaHardware._lock_pausa_termica:
                    MonitorTelemetriaHardware._pausa_termica_acumulada_s = pausa_orig + 60.0

                prog = ctrl.obtener_progreso_calibracion()
                self.assertAlmostEqual(prog["resumen"]["pausa_termica_s"], 60.0, delta=1.0)
                self.assertLess(prog["resumen"]["transcurrido_s"], 50.0)

                bateria = BateriaEstresLlama(
                    cliente=object(),
                    perfil=PerfilBateria(nombre="test", descripcion="t", repeticiones_min=1, repeticiones_max=1, calentamientos_descartados=0, enfriamiento_segundos=0.0),
                    deadline_ts=1000.0,
                )
                with patch.object(MonitorTelemetriaHardware, "obtener_temperatura_actual", side_effect=[85.0, 68.0, 68.0]), \
                     patch("guarida_manager.telemetry.time.sleep", return_value=None), \
                     patch("guarida_manager.telemetry.time.monotonic", side_effect=[10.0, 70.0]):
                    bateria._ejecutar_repeticiones_adaptativas(
                        "calidad",
                        lambda rep_idx, es_calentamiento: {"escenario": "calidad", "rep": rep_idx, "tg_tok_s": 20.0},
                    )
                self.assertAlmostEqual(bateria.deadline_ts, 1060.0, delta=0.5)
            finally:
                with MonitorTelemetriaHardware._lock_pausa_termica:
                    MonitorTelemetriaHardware._pausa_termica_acumulada_s = pausa_orig

    def test_idea_097_degradacion_contexto_por_temperatura_y_presupuesto_adaptativo(self) -> None:
        from guarida_manager.calibracion.evaluation.context_eval import (
            evaluar_degradacion_contexto_por_temperatura,
        )
        from guarida_manager.contexto_adaptativo import (
            DecisionPresupuestoContexto,
            aplicar_presupuesto_adaptativo_por_temperatura,
        )

        def _fake_invocar(_sys: str, prompt_u: str, params: dict, _max_tok: int) -> str:
            temp = float(params.get("temperature", 0.5))
            # A temperatura alta (>=0.8), falla con mucho ruido (8 bloques) pero acierta con contexto acotado
            if temp >= 0.8 and prompt_u.count("Nota de archivo histórico") >= 6:
                return "Respuesta distraida"
            if "GUARIDA-7429" in prompt_u:
                return "GUARIDA-7429"
            return "GUARIDA-9053"

        res = evaluar_degradacion_contexto_por_temperatura(_fake_invocar, "sys", {})
        self.assertEqual(res["factor_por_temperatura"]["baja"], 1.0)
        self.assertLess(res["factor_por_temperatura"]["alta"], 1.0)
        self.assertGreater(res["degradacion_temp_alta_pct"], 0.0)

        dec = DecisionPresupuestoContexto(
            complejidad="alta",
            presupuesto_tokens_rag=3000,
            top_k_sugerido=6,
            incluir_grafo_multihop=True,
            max_dependencias_grafo=6,
            motivo="base",
        )
        ajustada = aplicar_presupuesto_adaptativo_por_temperatura(
            dec,
            temperatura=0.85,
            categoria="redaccion",
            perfil_cam={"presupuesto_contexto_temperatura": res},
        )
        self.assertLess(ajustada.presupuesto_tokens_rag, 3000)
        self.assertGreaterEqual(ajustada.presupuesto_tokens_rag, 256)
        self.assertGreaterEqual(ajustada.top_k_sugerido, 2)


if __name__ == "__main__":
    unittest.main()
