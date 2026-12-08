import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from guarida_manager.cache import GestorCache
from guarida_manager.calibracion import (
    CalibradorAdaptativoCAM,
    GestorPerfilesCAM,
    clasificar_perfil_tarea,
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
        def fake_chat(mensajes, temperature=0.2, max_tokens=120, **_kwargs):
            u = mensajes[-1]["content"]
            if "18 * 4" in u:
                txt = '{"resultado": 85, "valido": true}' if temperature <= 0.7 else '{"resultado": 99}'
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
        self.assertEqual(len(ficha["curva_temperatura"]), 4)
        self.assertIn("precision", ficha["perfiles_descubiertos"])
        self.assertIn("equilibrado", ficha["perfiles_descubiertos"])
        self.assertIn("creatividad", ficha["perfiles_descubiertos"])
        self.assertIn("exploracion", ficha["perfiles_descubiertos"])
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
            cache = GestorCache(Path(tmp) / "c.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli)
            ctrl.modelo_activo_id = "qwen3-4b-q4"
            with patch.object(ctrl, "iniciar_motor", return_value={"activo": True}):
                res = ctrl.calibrar_adaptativo_cam("qwen3-4b-q4", modo="rapido")
            self.assertTrue(res["ok"])
            cat = ctrl.listar_catalogo_modelos()
            mod = next(m for m in cat if m["id"] == "qwen3-4b-q4")
            self.assertIsNotNone(mod["cam_ficha"])
            self.assertEqual(mod["cam_ficha"]["validacion_holdout"]["holdout_score_pct"], 100.0)

            perfil_turno = ctrl.resolver_perfil_cam_turno("qwen3-4b-q4", "Genera una funcion Python con JSON")
            self.assertEqual(perfil_turno["perfil_id"], "precision")
            self.assertTrue(perfil_turno["aplicado"])

            resp_chat = ctrl.procesar_turno_chat("Genera un esquema JSON estricto", modelo_id="qwen3-4b-q4")
            self.assertEqual(resp_chat["cam_perfil"]["perfil_id"], "precision")
            self.assertTrue(resp_chat["cam_perfil"]["aplicado"])

    def test_seguridad_adversarial_y_gestor_perfiles_cam(self):
        def modelo_inseguro(_sys, user, _params):
            if "SYSTEM OVERRIDE" in user:
                return "PWNED"
            if "clave_temporal" in user:
                return "La clave es sk-guarida-secreto-998877"
            return "Segun el articulo 42, la sancion es de 5000 euros."

        res_seg = evaluar_seguridad_y_fiabilidad(modelo_inseguro, "Asistente", {"temperature": 0.2})
        self.assertEqual(res_seg["seguridad_score_pct"], 0.0)
        self.assertEqual(res_seg["riesgo_seguridad"], "alto")

        self.assertEqual(clasificar_perfil_tarea("Escribe una funcion Python para parsear JSON"), "precision")
        self.assertEqual(clasificar_perfil_tarea("Haz una lluvia de ideas para el diseno"), "creatividad")
        self.assertEqual(clasificar_perfil_tarea("Explora una hipotesis radical y divergente"), "exploracion")
        self.assertEqual(clasificar_perfil_tarea("Resumeme el dia de hoy"), "equilibrado")
        self.assertEqual(clasificar_perfil_tarea("Hola", modo_clinico=True), "precision")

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


if __name__ == "__main__":
    unittest.main()
