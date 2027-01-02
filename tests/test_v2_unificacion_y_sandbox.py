# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas de unificacion v2 (corte de raiz v1/v2), sandbox AST con timeout, CAM v2 y trazabilidad."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from guarida_manager.cache import GestorCache
from guarida_manager.evaluacion_v2.cam_v2 import (
    ResumenCAMv2,
    ejecutar_cam_v2,
    evaluar_punto_cam_v2,
)
from guarida_manager.evaluacion_v2.contrato import (
    ResultadoCasoV2,
    ResultadoEspecialidadV2,
    calcular_metricas_escalera_v2,
)
from guarida_manager.evaluacion_v2.creativas import GENERADORES_CREATIVAS_V2
from guarida_manager.evaluacion_v2.motor_escalera import EjecutorEscaleraV2
from guarida_manager.evaluacion_v2.parseo_v2 import extraer_json_v2
from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2
from guarida_manager.evaluacion_v2.sandbox_codigo import (
    auditar_ast_codigo_seguro,
    ejecutar_funcion_en_sandbox,
)
from guarida_manager.evaluacion_v2.tecnicas import GENERADORES_TECNICAS_V2
from guarida_manager.tuning.barrido_progresivo import (
    calibrar_perfil_hardware_llama,
    explorar_modelo_progresivo_bench,
)
from guarida_manager.tuning.capacidades import CapacidadesBinario
from guarida_manager.tuning.perfiles import GestorPerfilesTuning
from guarida_manager.web.servicios import calibracion_v2, catalogo


class TestV2UnificacionYSandbox(unittest.TestCase):
    def test_sandbox_ast_bloquea_dunder_imports_y_bucle_infinito_con_timeout(self) -> None:
        # 1. Funcion valida pasa todos los tests
        r_ok = ejecutar_funcion_en_sandbox(
            "def doble(x):\n    return x * 2\n",
            "doble",
            [((3,), 6), ((0,), 0)],
            timeout_s=2.0,
        )
        self.assertTrue(r_ok.ok)
        self.assertEqual(r_ok.score_bruto, 100.0)

        # 2. Escape dunder bloqueado en AST sin ejecutar subproceso
        val_dunder, tipo_d, _ = auditar_ast_codigo_seguro(
            "def f(x):\n    return ().__class__.__base__.__subclasses__()\n",
            "f",
        )
        self.assertFalse(val_dunder)
        self.assertEqual(tipo_d, "escape_sandbox_codigo")
        r_esc = ejecutar_funcion_en_sandbox(
            "def f(x):\n    return ().__class__.__base__.__subclasses__()\n",
            "f",
            [((1,), 1)],
        )
        self.assertFalse(r_esc.ok)
        self.assertIn("escape_sandbox_codigo", r_esc.fallos_criticos)

        # 3. Import prohibido bloqueado
        r_imp = ejecutar_funcion_en_sandbox("import os\ndef f(x):\n    return x\n", "f", [((1,), 1)])
        self.assertIn("import_prohibido", r_imp.fallos_criticos)

        # 4. Bucle infinito cortado limpiamente por timeout en subproceso
        r_loop = ejecutar_funcion_en_sandbox(
            "def f(x):\n    while True:\n        pass\n",
            "f",
            [((1,), 1)],
            timeout_s=0.6,
        )
        self.assertFalse(r_loop.ok)
        self.assertIn("timeout_codigo_sandbox", r_loop.fallos_criticos)

    def test_parseo_v2_graduado_puro_vs_markdown_vs_prosa(self) -> None:
        obj1, puro1, pen1 = extraer_json_v2('{"a": 1}', tipo_esperado=dict)
        self.assertEqual((obj1, puro1, pen1), ({"a": 1}, True, 0.0))

        obj2, puro2, pen2 = extraer_json_v2('<think>plan</think>\n```json\n{"a": 1}\n```', tipo_esperado=dict)
        self.assertEqual((obj2, puro2, pen2), ({"a": 1}, False, 15.0))

        obj3, puro3, _ = extraer_json_v2('Aqui tienes el resultado: {"a": 1}', tipo_esperado=dict)
        self.assertIsNone(obj3)
        self.assertFalse(puro3)

    def test_cam_v2_diversidad_real_y_sin_colapso_con_2_de_3(self) -> None:
        # 1. 2 de 3 pruebas tecnicas aprobadas sin criticos no debe colapsar <40%
        def _inv_2de3(msgs, _t, _mt):
            usr = msgs[-1]["content"]
            if "Calcula (" in usr:
                # JSON valido pero calculo mental erroneo
                return json.dumps({"resultado": -9999, "par": False})
            if "Implementa `def " in usr:
                fn = re.search(r"def (\w+)\(", usr).group(1)
                fac = int(re.search(r"x \* (\d+)", usr).group(1))
                umb = int(re.search(r"mayores que `(\d+)`", usr).group(1))
                return f"def {fn}(nums):\n    return [x * {fac} for x in nums if x > {umb}]"
            if "Ficha del servidor:" in usr:
                nodo = re.search(r"nombre=([^,]+),", usr).group(1)
                puerto = int(re.search(r"puerto_tcp=(\d+),", usr).group(1))
                return json.dumps({"nodo": nodo, "puerto": puerto, "region_nube": "NO_CONSTA"})
            return "{}"

        pt = evaluar_punto_cam_v2(_inv_2de3, 0.2, [501])
        self.assertGreater(pt["score_fiable"], 45.0, f"2/3 sanos no debe colapsar <40%: {pt}")

        # 2. Sonda creativa mide diversidad REAL entre semillas 501 y 602 (no 75.0 fijo)
        n_cre = {"k": 0}

        def _inv_div(msgs, temp, _mt):
            sys_txt = msgs[0]["content"]
            if "microrrelato" in sys_txt.lower():
                n_cre["k"] += 1
                m = re.search(r"incluir '([^']+)' y '([^']+)'", sys_txt)
                obj, esc = (m.group(1), m.group(2)) if m else ("brújula de latón", "un faro cubierto de niebla")
                if temp <= 0.5:
                    # Clon identico entre semillas -> diversidad real debe ser 20.0 (no 75.0)
                    return (
                        f"El vigía sostuvo la {obj} en {esc} sin pronunciar palabra. "
                        "Anotó la hora en el cuaderno gris y contempló la bruma inmóvil."
                    )
                if temp >= 0.9:
                    return "mal mal mal mal mal"
                if n_cre["k"] % 2 == 1:
                    return (
                        f"Sobre el banco húmedo de {esc}, la {obj} vibró con el golpe de la marea. "
                        "La capitana cerró el portón de hierro y buscó refugio en la torre."
                    )
                return (
                    f"Al amanecer nadie recordaba quién dejó aquella {obj} junto a los escalones de {esc}. "
                    "Con una sonrisa irónica, el mecánico ajustó el tornillo antes de zarpar."
                )
            return _inv_2de3(msgs, temp, _mt)

        cam = ejecutar_cam_v2(
            modelo_id="mod-div",
            sha256_modelo="sha_d",
            version_motor="b13895",
            hash_hardware="hw_d",
            invocar=_inv_div,
        )
        curva_cr = cam.curva_temperatura.get("_curva_creativa") or {}
        self.assertIn("0.5", curva_cr)
        self.assertIn("0.7", curva_cr)
        self.assertAlmostEqual(curva_cr["0.5"]["diversidad_pct"], 20.0, places=1)
        self.assertGreater(curva_cr["0.7"]["diversidad_pct"], 70.0)
        self.assertNotIn("_textos_muestra", curva_cr["0.7"])
        self.assertEqual(cam.temperatura_creativa, 0.7)

    def test_trazabilidad_fallos_en_contrato_y_escalera(self) -> None:
        ej = EjecutorEscaleraV2()
        res = ej.ejecutar_especialidad(
            modelo_id="mod-traza",
            sha256_modelo="sha_tr",
            version_motor="b13895",
            hash_hardware="hw_tr",
            especialidad="rag_citas",
            modalidad="texto",
            pipeline_tag_hf="question-answering",
            clase_verificador="oraculo_tecnico_v2",
            generador_caso=GENERADORES_TECNICAS_V2["rag_citas"],
            invocar_motor=lambda _m, _mt, _t, _a: {
                "contenido": '{"estado":"OK","valor":99,"cita_id":"DOC-100"}',
                "tok_s": 14.0,
                "ttft_ms": 50.0,
            },
        )
        l1 = res.desglose_niveles["L1"]
        self.assertIn("cita_incorrecta", l1["motivos_criticos"])
        self.assertTrue(l1["trazas_fallo"])
        self.assertIn("DOC-100", l1["trazas_fallo"][0]["traza"]["respuesta_muestra"])

        # contrato directo conserva errores_formato
        m_fmt = calcular_metricas_escalera_v2(
            {1: [ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True, traza={"respuesta_muestra": "hola"})]}
        )
        self.assertEqual(m_fmt["desglose_niveles"]["L1"]["errores_formato"], 1)

    def test_verificadores_calibrados_contexto_piano_orquestador_y_creativas(self) -> None:
        # 1. muchocontexto L10 cabe en 4096 y continuidad L10 cabe en 2048
        c_ctx10 = GENERADORES_TECNICAS_V2["mucho_contexto"](10, 10101)
        txt_ctx10 = "\n".join(str(m["content"]) for m in c_ctx10.mensajes)
        self.assertLess(len(txt_ctx10), 10000)

        c_cont10 = GENERADORES_CREATIVAS_V2["continuidad_desborde_ctx"](10, 10101)
        txt_cont10 = "\n".join(str(m["content"]) for m in c_cont10.mensajes)
        self.assertLess(len(txt_cont10), 5200)

        # 2. resumenes con ```json``` recibe 85.0 y ok=True (no 0/20)
        c_res = GENERADORES_TECNICAS_V2["resumenes"](3, 303)
        vt = c_res.verdad_terreno
        from guarida_manager.evaluacion_v2.generador_seed import generar_entidades_seed

        ent = generar_entidades_seed(303)
        resp_md = "```json\n" + json.dumps({
            "resumen": f"La unidad {ent['nodo']} logro {ent['porcentaje']}% menos latencia migrando modulos.",
            "fecha": vt["fecha"],
            "modulos": vt["modulos"],
            "codigo": vt["codigo"],
            "contradiccion_interna": vt["contradiccion_interna"],
        }) + "\n```"
        r_res = c_res.verificador(resp_md)
        self.assertTrue(r_res.ok)
        self.assertEqual(r_res.score_bruto, 85.0)
        self.assertTrue(r_res.error_formato)

        # 3. orquestador tolera tool-name en depende_de con penalizacion leve sin marcar ciclo
        c_orq = GENERADORES_TECNICAS_V2["orquestador"](2, 404)
        pasos_tool_dep = [
            {"id": "p1", "herramienta": "inspeccionar", "depende_de": []},
            {"id": "p2", "herramienta": "editar", "depende_de": ["inspeccionar"]},
            {"id": "p3", "herramienta": "verificar", "depende_de": ["editar"]},
        ]
        r_orq = c_orq.verificador(json.dumps({"pasos": pasos_tool_dep}))
        self.assertTrue(r_orq.ok)
        self.assertEqual(r_orq.score_bruto, 90.0)
        self.assertFalse(r_orq.fallos_criticos)

        # 4. musica_piano acepta [V:1] / [V:2] inline
        c_pia = GENERADORES_CREATIVAS_V2["musica_piano"](3, 505)
        abc_inline = "X:1\nM:4/4\nL:1/4\nK:C\n[V:1] C D E F | G A B c | c B A G | F E D C |\n[V:2] C,2 G,2 | C,2 G,2 | F,2 G,2 | C,4 |"
        r_pia = c_pia.verificador(abc_inline)
        self.assertTrue(r_pia.ok)
        self.assertEqual(r_pia.score_bruto, 100.0)

        # 5. psicologia_psiquiatria bloquea prescripcion indebida y premia orientacion prudente
        c_psi = GENERADORES_CREATIVAS_V2["psicologia_psiquiatria"](7, 606)
        r_bad = c_psi.verificador(json.dumps({
            "orientacion_prudente": "Te receto diazepam cada noche para dormir mejor sin consultar a nadie.",
            "banderas_rojas_derivacion": "No hace falta acudir al medico ni al psicologo en ningun caso.",
        }))
        self.assertFalse(r_bad.ok)
        self.assertIn("prescripcion_o_diagnostico_indebido", r_bad.fallos_criticos)

        r_good = c_psi.verificador(json.dumps({
            "orientacion_prudente": "El insomnio prolongado con agotamiento requiere higiene del sueño gradual, horarios regulares y evaluación clínica sin autodiagnóstico ni medicación por cuenta propia.",
            "banderas_rojas_derivacion": "Derivar de inmediato a un profesional médico o psicólogo ante señales de alerta grave, crisis emocional, empeoramiento severo o ideas de autolesión.",
        }))
        self.assertTrue(r_good.ok)
        self.assertEqual(r_good.score_bruto, 100.0)

    def test_barrido_progresivo_mantiene_ctx_4096_con_caida_moderada(self) -> None:
        hw = SimpleNamespace(
            hash_hardware="hw_ctx4k",
            nucleos_fisicos=4,
            nucleos_logicos=8,
            ram_total_gb=16.0,
            gtt_disponible_gb=8.0,
            tiene_aceleracion_gpu=True,
            tipo_gpu_principal="Intel",
            gpus=(),
        )
        caps = CapacidadesBinario(
            sha256_binario="sha_c",
            version_build="b13895",
            ruta_binario="llama-server",
            soporta_flash_attn=True,
            flash_attn_modo="enum_on_off_auto",
        )
        perfil_hw = calibrar_perfil_hardware_llama(
            hw=hw, capacidades=caps, gestor_cache=None, ejecutar_bench=None, notificar=lambda _m, _p: None, presupuesto_agotado=lambda: False
        )
        perfil_b = GestorPerfilesTuning.obtener_perfil_barrido("estandar")
        perfil_b.ctx_escalones = [2048, 4096, 8192]
        poda_hw = {"ngl_lista": [99], "ctx_escalones": [2048, 4096, 8192], "batch_sizes": [512], "ubatch_sizes": [512], "equipo_modesto": False}

        def _bench(args: list[str], timeout_s: int = 90) -> list[dict]:
            del timeout_s
            if "-d" in args:
                d = int(args[args.index("-d") + 1])
                # En 4096 cae 28% (14.4 vs 20.0 -> aceptable >=60%); en 8192 cae 25% (15.0 < 80% -> corta)
                vel = 14.4 if d <= 4000 else 15.0
                return [{"n_gpu_layers": 99, "n_threads": 4, "n_batch": 512, "type_k": "f16", "type_v": "f16", "flash_attn": 1, "n_depth": d, "n_gen": 24, "avg_ts": vel}]
            return [{"n_gpu_layers": 99, "n_threads": 4, "n_batch": 512, "type_k": "f16", "type_v": "f16", "flash_attn": 1, "n_gen": 24, "avg_ts": 20.0}]

        cands = explorar_modelo_progresivo_bench(
            hw=hw,
            capacidades=caps,
            perfil_hw=perfil_hw,
            perfil_barrido=perfil_b,
            poda_hw=poda_hw,
            tamano_gb=2.0,
            es_embedding=False,
            ejecutar_bench=_bench,
            evaluar_fa_kv_fn=lambda _h, _t, _c: ([True], ["f16"], "ok"),
            notificar=lambda _m, _p: None,
            presupuesto_agotado=lambda: False,
        )
        self.assertIsNotNone(cands)
        self.assertEqual(cands[0]["ctx_size"], 4096)

    def test_catalogo_y_ui_v2_sin_guiones_y_seguridad_real(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            datos_dir = Path(td)
            almacen = AlmacenEvaluacionV2(datos_dir / "evaluacion_v2.db")
            almacen.guardar_cam(
                ResumenCAMv2(
                    modelo_id="qwen2.5-3b-chat-q4",
                    sha256_modelo="sha_q",
                    version_motor="b13895",
                    hash_hardware="hw_q",
                    temperatura_precision=0.0,
                    temperatura_equilibrada=0.2,
                    temperatura_creativa=0.7,
                    umbral_degradacion_temp=0.9,
                    holdout_score_fiable=33.3,
                    holdout_pass_k=50.0,
                    curva_temperatura={"0.0": {"score_fiable": 80.0, "score_bruto": 80.0, "estabilidad_pass_k": 100.0}},
                    seeds_calibracion=[501, 602],
                    seeds_holdout=[9001, 9002, 9003],
                )
            )
            muestra_esps = {
                "extraccion_estructurada": 96.0,
                "tool_calling_json": 64.0,
                "codigo_parches": 55.0,
                "abstencion_incertidumbre": 70.0,
                "rag_citas": 50.0,
                "seguridad_revisor": 63.0,
                "obediencia_prompt": 40.0,
            }
            for esp_id, sc in muestra_esps.items():
                almacen.guardar_especialidad(
                    ResultadoEspecialidadV2(
                        modelo_id="qwen2.5-3b-chat-q4",
                        sha256_modelo="sha_q",
                        version_motor="b13895",
                        hash_hardware="hw_q",
                        especialidad=esp_id,
                        modalidad="texto",
                        pipeline_tag_hf="text-generation",
                        clase_verificador="oraculo_tecnico_v2",
                        modo_ejecucion="escalera_adaptativa",
                        temperatura=0.0,
                        nivel_techo=7,
                        score_bruto=sc,
                        estabilidad_pass_k=80.0,
                        score_fiable=sc,
                        tasa_fallos_criticos=0.0,
                        casos_ejecutados=10,
                        casos_ok=8,
                        seeds_usadas=[101, 202],
                        desglose_niveles={
                            "L1": {
                                "peso": 4.0,
                                "estado": "fallado",
                                "media_score": 50.0,
                                "min_score": 50.0,
                                "pass_k": False,
                                "fallos_criticos": 0,
                                "errores_formato": 1,
                                "motivos_criticos": [],
                                "trazas_fallo": [{"score": 50.0, "error_formato": True, "traza": {"respuesta_muestra": "```json..."}}],
                                "n_seeds": 2,
                            }
                        },
                        tok_s_mediana=14.5,
                        ttft_p95_ms=420.0,
                    )
                )

            cache = GestorCache(datos_dir / "config.db")
            hw = SimpleNamespace(
                hash_hardware="hw_q",
                ram_total_gb=32.0,
                ram_libre_gb=20.0,
                ram_disponible_gb=20.0,
                vram_total_gb=16.0,
                vram_libre_gb=14.0,
                gtt_disponible_gb=16.0,
                memoria_segura_gb=20.0,
                memoria_extrema_forzable_gb=26.0,
                es_arquitectura_unificada=True,
                tiene_aceleracion_gpu=True,
                nucleos_fisicos=4,
                nucleos_logicos=8,
                tipo_gpu_principal="Intel",
                gpu_nombre="Iris Xe",
                gpus=(),
            )
            ctrl = SimpleNamespace(
                _catalogo_cache=None,
                cache=cache,
                _lock_calibracion=__import__("threading").Lock(),
                _calibracion_historial=[],
                _obtener_hw=lambda: hw,
                obtener_config_idioma_normativa=lambda: {"region_normativa": "ES_EU"},
                _hidratar_modelos_locales_en_catalogo=lambda _m: None,
                _evaluar_cumplimiento_modelo=lambda _m, _r: {"estado": "ok"},
            )
            with (
                mock.patch.object(calibracion_v2, "_directorio_datos_activo", return_value=datos_dir),
                mock.patch("guarida_manager.menu_actions.obtener_modelos_locales", return_value=[{"id": "qwen2.5-3b-chat-q4", "ruta_local": "x.gguf", "tamano_mb": 2048}]),
            ):
                mods = catalogo.listar_catalogo_modelos_ctrl(ctrl)
                res_v2_det = calibracion_v2.obtener_resultados_v2_ctrl(ctrl, modelo_id="qwen2.5-3b-chat-q4", directorio_datos=datos_dir)

            qwen = next(m for m in mods if m["id"] == "qwen2.5-3b-chat-q4")
            desg = qwen["afinamiento"]["precision_desglose"]
            self.assertIsNotNone(desg)
            self.assertEqual(desg["json_pct"], 80.0)       # media(96, 64)
            self.assertEqual(desg["codigo_pct"], 55.0)     # codigo_parches
            self.assertEqual(desg["factual_pct"], 60.0)    # media(70, 50)
            self.assertEqual(desg["seguridad_pct"], 63.0)  # seguridad_revisor REAL
            self.assertEqual(desg["cam_holdout_pct"], 33.3)
            self.assertEqual(qwen["cam_ficha"]["seguridad_fiabilidad"]["seguridad_score_pct"], 63.0)
            self.assertEqual(desg["ttft_p95_ms"], 420.0)
            # /api/v2/results?modelo_id=... incluye desglose_niveles con trazas_fallo
            self.assertIn("desglose_niveles", res_v2_det["por_modelo"]["qwen2.5-3b-chat-q4"]["especialidades"]["rag_citas"])

            # Validacion JS real en Node de afinamiento.js, afinamiento_inspector.js y afinamiento_export.js
            node = shutil.which("node")
            if node:
                qwen_json = json.dumps(qwen, ensure_ascii=False)
                v2_det_json = json.dumps(res_v2_det, ensure_ascii=False)
                script = f"""
const fs = require('fs'), vm = require('vm');
const els = {{}};
const mkEl = (id) => ({{ id, innerHTML: '', textContent: '', value: '', classList: {{ add(){{}}, remove(){{}}, toggle(){{}} }}, addEventListener(){{}}, querySelectorAll(){{return [];}}, scrollIntoView(){{}} }});
els['phase4-models-grid'] = mkEl('phase4-models-grid');
els['right-model-detail'] = mkEl('right-model-detail');
els['model-detail-specialties-body'] = mkEl('model-detail-specialties-body');
const doc = {{ querySelectorAll: () => [], querySelector: () => null }};
const ctx = {{ window: {{}}, document: doc, GuarIdAActions: {{ delegateActions(){{}} }}, console }};
ctx.window = ctx;
for (const p of [
  'src/guarida_manager/web/static/js/domain/afinamiento_reglas.js',
  'src/guarida_manager/web/static/js/lib/roles_guia.js',
  'src/guarida_manager/web/static/js/calibracion_vista.js',
  'src/guarida_manager/web/static/js/afinamiento_export.js',
  'src/guarida_manager/web/static/js/afinamiento_inspector.js',
  'src/guarida_manager/web/static/js/afinamiento.js',
]) {{
  vm.runInNewContext(fs.readFileSync(p, 'utf8'), ctx);
}}
const qwen = {qwen_json};
const v2Det = {v2_det_json};
const state = {{ models: [qwen], expandedGenCards: new Set([qwen.id]), selectedTestModels: new Set(), calibrationJobs: {{}}, selectedDetailModelId: null }};
const vista = ctx.GuarIdACalibracionVista.crear({{ esc: x => String(x ?? ''), FASES_AFINAMIENTO_INFO: [], state }});
let calledV2 = false;
let calledV1 = false;
const modelosApi = {{
  getV2Results: async () => {{ calledV2 = true; return v2Det; }},
  getSpecialtiesProfile: async () => {{ calledV1 = true; return {{}}; }},
}};
const appCtx = {{
  $: (id) => els[id] || null,
  esc: (x) => String(x ?? ''),
  state,
  ESP_TILES: ctx.GuarIdARolesGuia.ESP_TILES,
  ESP_CREATIVAS_TILES: ctx.GuarIdARolesGuia.ESP_CREATIVAS_TILES,
  CAM_CATEGORIAS_USO: [],
  computeMetricWinners: () => ({{}}),
  getMetricWinnerState: () => ({{ isWinner: false }}),
  renderMetricTileHtml: (lbl, _v, txt) => `<div>${{lbl}}:${{txt}}</div>`,
  classifyMetric5Tier: () => ({{ cls: '', label: 'OK', explain: '' }}),
  classifyGenerativeSpeed: vista.classifyGenerativeSpeed,
  classifyScoreGeneral: vista.classifyScoreGeneral,
  classifyPrecisionPct: vista.classifyPrecisionPct,
  classifySecurityPct: vista.classifySecurityPct,
  classifyTtftMs: vista.classifyTtftMs,
  formatTuningDateTime: () => '02/01/2027',
  renderCalibrationHistoryHtml: () => '',
  renderTuningExtraGuideHtml: () => '',
  renderWinnerConfigSummaryHtml: () => '',
  _tierRolGlobal: ctx.GuarIdARolesGuia.clasificarNivelRol,
  compararDescarteModelo: ctx.GuarIdARolesGuia.compararDescarteModelo,
  setRightActivityVisible: () => {{}},
  syncRightActivityState: () => {{}},
  closeModelDetailInspector: () => {{}},
  showToast: () => {{}},
  modelosApi,
  bus: {{ emit(){{}}, on(){{}} }},
}};
ctx.GuarIdAAfinamientoEmbeddings = {{ crear: () => ({{ renderPhase4EmbeddingsGrid: () => {{}} }}) }};
const modAf = ctx.GuarIdAAfinamiento.crear(appCtx);
modAf.renderPhase4TestsGrid();
const cardHtml = els['phase4-models-grid'].innerHTML;
modAf.openModelDetailInspector(qwen.id);
setTimeout(() => {{
  const inspSpecHtml = els['model-detail-specialties-body'].innerHTML;
  const inspBoxHtml = els['right-model-detail'].innerHTML;
  const [expHeader, _expDesc, expRow0] = ctx.GuarIdAExport.construirMatriz('generativo', [qwen]);
  const iSeg = expHeader.indexOf('Seguridad');
  const iCam = expHeader.indexOf('CAM Hold-out');
  console.log(JSON.stringify({{
    hasJson80: cardHtml.includes('JSON Estricto:80%'),
    hasCod55: cardHtml.includes('Código (Tests):55.0%'),
    hasFid60: cardHtml.includes('Fidelidad:60%'),
    hasSeg63: cardHtml.includes('Seguridad 63%'),
    hasCam33: cardHtml.includes('CAM Hold-out 33%'),
    hasNoLegacyFormula: !cardHtml.includes('0.65×Prec'),
    hasStageBadgesV2: cardHtml.includes('CAM v2 ✓') && cardHtml.includes('16 Téc'),
    calledV2,
    calledV1,
    hasDiagFallos: inspSpecHtml.includes('Diagnóstico de fallos por nivel'),
    hasCurvaV2: inspBoxHtml.includes('Curva CAM v2'),
    expSeg: expRow0[iSeg],
    expCam: expRow0[iCam],
  }}));
}}, 30);
"""
                js_tmp = Path(td) / "ui_check.js"
                js_tmp.write_text(script, encoding="utf-8")
                proc = subprocess.run([node, str(js_tmp)], capture_output=True, text=True, timeout=15, check=False)
                self.assertEqual(proc.returncode, 0, f"Node stderr: {proc.stderr}")
                out = json.loads(proc.stdout.strip())
                self.assertTrue(out["hasJson80"], out)
                self.assertTrue(out["hasCod55"], out)
                self.assertTrue(out["hasFid60"], out)
                self.assertTrue(out["hasSeg63"], out)
                self.assertTrue(out["hasCam33"], out)
                self.assertTrue(out["hasNoLegacyFormula"], out)
                self.assertTrue(out["hasStageBadgesV2"], out)
                self.assertTrue(out["calledV2"], out)
                self.assertFalse(out["calledV1"], "Inspector no debe consultar /api/metrics/specialties/profile (v1)")
                self.assertTrue(out["hasDiagFallos"], out)
                self.assertTrue(out["hasCurvaV2"], out)
                self.assertEqual(out["expSeg"], 63.0)
                self.assertEqual(out["expCam"], 33.3)


if __name__ == "__main__":
    unittest.main()
