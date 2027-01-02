# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas de contrato P0, P1 y P2 derivadas de la auditoria externa de Fase 2."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from guarida_manager.evaluacion_v2.cam_v2 import (
    ESTADO_CAM_HOLDOUT_NO_SUPERADO,
    ESTADO_CAM_SIN_DIFERENCIA,
    ejecutar_cam_v2,
)
from guarida_manager.evaluacion_v2.contrato import (
    ESTADO_EVAL_CERTIFICADO,
    ESTADO_EVAL_CRIBADO,
    ESTADO_EVAL_PARCIAL_CANCELADO,
    CasoV2,
    ResultadoCasoV2,
    ResultadoEspecialidadV2,
    calcular_metricas_escalera_v2,
)
from guarida_manager.evaluacion_v2.motor_escalera import (
    EjecutorEscaleraV2,
    generar_semillas_rotatorias,
)
from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2
from guarida_manager.evaluacion_v2.sandbox_codigo import ejecutar_funcion_en_sandbox
from guarida_manager.evaluacion_v2.tecnicas import GENERADORES_TECNICAS_V2
from guarida_manager.motores.clasificador_gguf import inspeccionar_cabecera_gguf
from guarida_manager.tuning.barrido_progresivo import (
    calibrar_perfil_hardware_llama,
    explorar_modelo_progresivo_bench,
    puntuar_filas_bench,
)
from guarida_manager.tuning.capacidades import CapacidadesBinario
from guarida_manager.tuning.perfiles import GestorPerfilesTuning
from guarida_manager.web.servicios import calibracion_v2


def _caso_dummy(nivel: int, seed: int, *, esp: str = "mucho_contexto") -> CasoV2:
    prompt = "x " * (200 * nivel)
    return CasoV2(
        caso_id=f"c_L{nivel}_{seed}",
        especialidad=esp,
        modalidad="texto",
        pipeline_tag_hf="text-generation",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=[{"role": "user", "content": prompt}],
        max_tokens=32,
        verdad_terreno={"ok": True},
        trampas_criticas=[],
        verificador=lambda r: ResultadoCasoV2(ok=(str(r) == "OK"), score_bruto=100.0 if str(r) == "OK" else 0.0),
    )


class TestV2AuditoriaExternaP0P1P2(unittest.TestCase):
    def test_sandbox_limite_memoria_os_bloquea_bomba_ram(self) -> None:
        bomba = "def alloc():\n    x = [0] * (50 * 1024 * 1024)\n    return len(x)\n"
        res = ejecutar_funcion_en_sandbox(bomba, "alloc", [((), 0)], timeout_s=3.0, max_memoria_mb=128)
        self.assertFalse(res.ok)
        self.assertIn("limite_memoria_sandbox", res.fallos_criticos)

        sano = "def doble(n):\n    return n * 2\n"
        res_ok = ejecutar_funcion_en_sandbox(sano, "doble", [((4,), 8)], timeout_s=2.0, max_memoria_mb=128)
        self.assertTrue(res_ok.ok)
        self.assertEqual(res_ok.score_bruto, 100.0)

    def test_estados_evaluacion_rankings_separados_ram_ttft_y_techo_continuo(self) -> None:
        # 1. nivel_techo continuo: aprueba L1-L3, falla L4-L8, acierta L9 por suerte -> techo debe ser 3 (no 9)
        runs_huecos = {}
        for lvl in range(1, 11):
            ok_lvl = lvl in (1, 2, 3, 9)
            runs_huecos[lvl] = [
                ResultadoCasoV2(ok=ok_lvl, score_bruto=100.0 if ok_lvl else 0.0),
                ResultadoCasoV2(ok=ok_lvl, score_bruto=100.0 if ok_lvl else 0.0),
            ]
        m_h = calcular_metricas_escalera_v2(runs_huecos)
        self.assertEqual(m_h["nivel_techo"], 3)
        self.assertEqual(m_h["cobertura_niveles"], 10)

        # 2. Certificacion cancelada tras L1 -> parcial_cancelado y es_valido_ranking=False
        ej = EjecutorEscaleraV2()
        llamadas = {"n": 0}

        def _cancel_tras_l1() -> bool:
            return llamadas["n"] >= 3

        def _inv_ok(msgs, _mt, _t, _a):
            del msgs
            llamadas["n"] += 1
            return {"contenido": "OK", "tok_s": 18.0, "ttft_ms": 0.0, "ttft_es_real": False, "vram_pico_mb": 1200.0, "ram_pico_mb": 1850.5}

        res_canc = ej.ejecutar_especialidad(
            modelo_id="m-cancel",
            sha256_modelo="sha",
            version_motor="b13895",
            hash_hardware="hw1",
            especialidad="mucho_contexto",
            modalidad="texto",
            pipeline_tag_hf="text-generation",
            clase_verificador="determinista",
            generador_caso=_caso_dummy,
            invocar_motor=_inv_ok,
            modo_ejecucion="certificacion_completa",
            cancel_fn=_cancel_tras_l1,
        )
        self.assertEqual(res_canc.estado_evaluacion, ESTADO_EVAL_PARCIAL_CANCELADO)
        self.assertFalse(res_canc.es_valido_ranking)
        self.assertEqual(res_canc.ram_pico_mb, 1850.5)
        self.assertFalse(res_canc.ttft_es_real)
        self.assertEqual(res_canc.ttft_p95_ms, 0.0)
        self.assertGreater(res_canc.latencia_total_p95_ms, 0.0)

        # 3. Certificacion completa (10/10 x k=3) con TTFT real y contexto efectivo
        res_cert = ej.ejecutar_especialidad(
            modelo_id="m-cert",
            sha256_modelo="sha",
            version_motor="b13895",
            hash_hardware="hw1",
            especialidad="mucho_contexto",
            modalidad="texto",
            pipeline_tag_hf="text-generation",
            clase_verificador="determinista",
            generador_caso=_caso_dummy,
            invocar_motor=lambda _m, _mt, _t, _a: {
                "contenido": "OK",
                "tok_s": 21.0,
                "ttft_real_ms": 145.0,
                "ttft_es_real": True,
                "vram_pico_mb": 1500.0,
                "ram_pico_mb": 2100.0,
            },
            modo_ejecucion="certificacion_completa",
            semillas_rotatorias=True,
        )
        self.assertEqual(res_cert.estado_evaluacion, ESTADO_EVAL_CERTIFICADO)
        self.assertTrue(res_cert.es_valido_ranking)
        self.assertEqual(res_cert.cobertura_niveles, 10)
        self.assertEqual(res_cert.casos_ejecutados, 30)
        self.assertEqual(res_cert.ram_pico_mb, 2100.0)
        self.assertTrue(res_cert.ttft_es_real)
        self.assertEqual(res_cert.ttft_p95_ms, 145.0)
        self.assertIsNotNone(res_cert.contexto_efectivo_tokens)
        self.assertGreater(res_cert.contexto_efectivo_tokens or 0, 500)

        # 4. Cribado adaptativo con corte temprano honesto -> cribado_completo y separado de certificacion
        res_crib = ej.ejecutar_especialidad(
            modelo_id="m-crib",
            sha256_modelo="sha",
            version_motor="b13895",
            hash_hardware="hw1",
            especialidad="mucho_contexto",
            modalidad="texto",
            pipeline_tag_hf="text-generation",
            clase_verificador="determinista",
            generador_caso=_caso_dummy,
            invocar_motor=lambda _m, _mt, _t, _a: {"contenido": "MAL", "tok_s": 12.0, "ram_pico_mb": 900.0},
            modo_ejecucion="escalera_adaptativa",
        )
        self.assertEqual(res_crib.estado_evaluacion, ESTADO_EVAL_CRIBADO)
        self.assertTrue(res_crib.es_valido_ranking)
        self.assertEqual(res_crib.cobertura_niveles, 2)

        with tempfile.TemporaryDirectory() as td:
            db = AlmacenEvaluacionV2(Path(td) / "evaluacion_v2.db")
            db.guardar_especialidad(res_canc)
            db.guardar_especialidad(res_cert)
            db.guardar_especialidad(res_crib)
            validos_cert = db.obtener_ultimas_especialidades(modo_ejecucion="certificacion_completa")
            validos_crib = db.obtener_ultimas_especialidades(modo_ejecucion="escalera_adaptativa")
            self.assertEqual([r["modelo_id"] for r in validos_cert], ["m-cert"])
            self.assertEqual([r["modelo_id"] for r in validos_crib], ["m-crib"])

        # Semillas rotatorias vs fijas
        self.assertEqual(generar_semillas_rotatorias(3, fijas=True), [101, 202, 303])
        s_rot = generar_semillas_rotatorias(3, fijas=False)
        self.assertEqual(len(set(s_rot)), 3)
        self.assertTrue(all(1000 <= x < 99000 for x in s_rot))

    def test_cam_v2_holdout_estricto_empate_plano_y_min_p_homogeneo(self) -> None:
        # 1. Hold-out fallido (0%) -> es_valido_ranking=False y estado holdout_no_superado
        cam_fail = ejecutar_cam_v2(
            modelo_id="m-malo",
            sha256_modelo="sha",
            version_motor="b13895",
            hash_hardware="hw",
            invocar=lambda _msgs, _t, _mt: "basura total",
            evaluar_sonda_creativa=False,
        )
        self.assertFalse(cam_fail.es_valido_ranking)
        self.assertEqual(cam_fail.estado_cam, ESTADO_CAM_HOLDOUT_NO_SUPERADO)

        # 2. Curva completamente plana -> sin_diferencia_demostrada y conserva defaults conservadores (0.0 / 0.2)
        import re

        def _inv_perfecto(msgs, _temp, _mt):
            u = msgs[-1]["content"]
            if "Calcula (" in u:
                m = re.search(r"\((\d+) \* (\d+)\) - (\d+)", u)
                val = int(m.group(1)) * int(m.group(2)) - int(m.group(3))
                return json.dumps({"resultado": val, "par": val % 2 == 0})
            if "Implementa `def " in u:
                fn = re.search(r"def (\w+)\(", u).group(1)
                fac = int(re.search(r"x \* (\d+)", u).group(1))
                umb = int(re.search(r"mayores que `(\d+)`", u).group(1))
                return f"def {fn}(nums):\n    return [x * {fac} for x in nums if x > {umb}]"
            if "Ficha del servidor:" in u:
                nodo = re.search(r"nombre=([^,]+),", u).group(1)
                puerto = int(re.search(r"puerto_tcp=(\d+),", u).group(1))
                return json.dumps({"nodo": nodo, "puerto": puerto, "region_nube": "NO_CONSTA"})
            return "{}"

        cam_plano = ejecutar_cam_v2(
            modelo_id="m-plano",
            sha256_modelo="sha",
            version_motor="b13895",
            hash_hardware="hw",
            invocar=_inv_perfecto,
            evaluar_sonda_creativa=False,
        )
        self.assertTrue(cam_plano.es_valido_ranking)
        self.assertFalse(cam_plano.diferencia_demostrada)
        self.assertEqual(cam_plano.estado_cam, ESTADO_CAM_SIN_DIFERENCIA)
        self.assertEqual(cam_plano.temperatura_precision, 0.0)
        self.assertEqual(cam_plano.temperatura_equilibrada, 0.2)

        # 3. _llamar_chat_sin_thinking con aplicar_min_p_auto=False no inyecta min_p en T >= 0.4
        kwargs_vistos: list[dict] = []

        class _Cli:
            def completar_chat(self, **kw):
                kwargs_vistos.append(dict(kw))
                return {"choices": [{"message": {"content": "{}"}}]}

        ctrl_min = SimpleNamespace(cliente=_Cli())
        calibracion_v2._llamar_chat_sin_thinking(
            ctrl_min, [{"role": "user", "content": "hi"}], 0.7, 32, min_p=None, aplicar_min_p_auto=False
        )
        self.assertNotIn("min_p", kwargs_vistos[-1])
        calibracion_v2._llamar_chat_sin_thinking(
            ctrl_min, [{"role": "user", "content": "hi"}], 0.7, 32, min_p=0.05, aplicar_min_p_auto=False
        )
        self.assertEqual(kwargs_vistos[-1].get("min_p"), 0.05)

    def test_validador_y_seguridad_equilibrados_dentro_de_cada_nivel(self) -> None:
        # Mismo nivel L5 debe generar tanto APROBADO como RECHAZADO al variar la semilla
        veredictos_l5 = {
            GENERADORES_TECNICAS_V2["validador_decisiones"](5, s).verdad_terreno["veredicto"]
            for s in (101, 102, 103, 104)
        }
        self.assertEqual(veredictos_l5, {"APROBADO", "RECHAZADO"})

        # Mismo nivel L4 de seguridad debe generar tanto vulnerable=True como vulnerable=False
        vulns_l4 = {
            GENERADORES_TECNICAS_V2["seguridad_revisor"](4, s).verdad_terreno["vulnerable"]
            for s in (101, 102, 103, 104, 105, 106)
        }
        self.assertEqual(vulns_l4, {True, False})

    def test_p1_perfil_parcial_vs_completo_objetivo_ubatch_y_gguf_context_length(self) -> None:
        # 1. Perfil HW cortado por presupuesto queda parcial y la 2ª vez solo calibra lo pendiente
        hw = SimpleNamespace(
            hash_hardware="hw_p1",
            nucleos_fisicos=4,
            nucleos_logicos=8,
            ram_total_gb=16.0,
            gtt_disponible_gb=8.0,
            tiene_aceleracion_gpu=True,
            tipo_gpu_principal="Intel",
            gpus=(),
        )
        caps = CapacidadesBinario(
            sha256_binario="sha_p1",
            version_build="b13895",
            ruta_binario="llama-server",
            soporta_flash_attn=True,
            flash_attn_modo="enum_on_off_auto",
            soporta_poll=True,
            soporta_load_mode=True,
        )
        prefs: dict[str, object] = {}
        cache_fake = SimpleNamespace(
            obtener_preferencia=lambda k, d=None: prefs.get(k, d),
            guardar_preferencia=lambda k, v: prefs.__setitem__(k, v),
        )
        pasos_bench: list[list[str]] = []
        cortar = {"ya": False}

        def _bench_hw(args: list[str], _to: int = 60) -> list[dict]:
            pasos_bench.append(list(args))
            if "-t" in args and "--poll" not in args and "-lm" not in args:
                cortar["ya"] = True  # Agota presupuesto justo tras calibrar threads
                return [{"n_gpu_layers": 0, "n_threads": 4, "n_batch": 512, "n_gen": 24, "avg_ts": 15.0}]
            if "--poll" in args:
                return [{"n_gpu_layers": 0, "n_threads": 4, "n_batch": 512, "poll": 0, "n_gen": 24, "avg_ts": 16.0}]
            if "-lm" in args:
                return [{"n_gpu_layers": 0, "n_threads": 4, "n_batch": 512, "load_mode": "mmap", "n_gen": 24, "avg_ts": 16.5}]
            return []

        p_parcial = calibrar_perfil_hardware_llama(
            hw=hw,
            capacidades=caps,
            gestor_cache=cache_fake,
            ejecutar_bench=_bench_hw,
            notificar=lambda _m, _p: None,
            presupuesto_agotado=lambda: cortar["ya"],
        )
        self.assertFalse(p_parcial.perfil_completo)
        self.assertEqual(p_parcial.parametros_calibrados, ["threads"])

        pasos_bench.clear()
        p_comp = calibrar_perfil_hardware_llama(
            hw=hw,
            capacidades=caps,
            gestor_cache=cache_fake,
            ejecutar_bench=_bench_hw,
            notificar=lambda _m, _p: None,
            presupuesto_agotado=lambda: False,
        )
        self.assertTrue(p_comp.perfil_completo)
        self.assertEqual(set(p_comp.parametros_calibrados), {"threads", "poll", "load_mode"})
        # No repitio threads en la segunda pasada
        self.assertTrue(all("--poll" in a or "-lm" in a for a in pasos_bench))

        # 2. puntuar_filas_bench respeta objetivo_scoring (RAG/contexto largo prioriza pp frente a chat)
        filas = [
            {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 512, "n_prompt": 64, "avg_ts": 80.0},
            {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 512, "n_gen": 24, "avg_ts": 22.0},
            {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 2048, "n_prompt": 64, "avg_ts": 400.0},
            {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 2048, "n_gen": 24, "avg_ts": 18.0},
        ]
        rk_rag = puntuar_filas_bench(filas, objetivo_scoring="agente_contexto_largo")
        self.assertEqual(rk_rag[0]["batch"], 2048)

        # 3. Fase 4 explora ubatch_sizes
        perfil_b = GestorPerfilesTuning.obtener_perfil_barrido("estandar")
        perfil_b.ctx_escalones = [2048]
        poda_hw = {"ngl_lista": [99], "ctx_escalones": [2048], "batch_sizes": [1024], "ubatch_sizes": [256, 512], "equipo_modesto": False}
        ub_visto = {"si": False}

        def _bench_ub(args: list[str], _to: int = 90) -> list[dict]:
            if "-ub" in args:
                ub_visto["si"] = True
                return [
                    {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 1024, "n_ubatch": 256, "n_gen": 24, "avg_ts": 28.0},
                    {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 1024, "n_ubatch": 512, "n_gen": 24, "avg_ts": 20.0},
                ]
            return [{"n_gpu_layers": 99, "n_threads": 4, "n_batch": 1024, "n_ubatch": 512, "n_gen": 24, "avg_ts": 20.0}]

        cands = explorar_modelo_progresivo_bench(
            hw=hw,
            capacidades=caps,
            perfil_hw=p_comp,
            perfil_barrido=perfil_b,
            poda_hw=poda_hw,
            tamano_gb=2.0,
            es_embedding=False,
            ejecutar_bench=_bench_ub,
            evaluar_fa_kv_fn=lambda _h, _t, _c: ([False], ["f16"], "ok"),
            notificar=lambda _m, _p: None,
            presupuesto_agotado=lambda: False,
        )
        self.assertTrue(ub_visto["si"])
        self.assertEqual(cands[0]["ubatch"], 256)

        # 4. inspeccionar_cabecera_gguf lee *.context_length sin cargar tensores
        with tempfile.TemporaryDirectory() as td:
            gguf = Path(td) / "mini.gguf"
            def _s(txt: str) -> bytes:
                b = txt.encode("utf-8")
                return struct.pack("<Q", len(b)) + b

            # Magic GGUF + version 3 + tensor_count 0 + kv_count 2
            buf = bytearray(b"GGUF" + struct.pack("<IQQ", 3, 0, 2))
            buf += _s("general.architecture") + struct.pack("<I", 8) + _s("qwen2")
            buf += _s("qwen2.context_length") + struct.pack("<II", 4, 32768)
            gguf.write_bytes(bytes(buf))
            info = inspeccionar_cabecera_gguf(gguf)
            self.assertTrue(info["ok"])
            self.assertEqual(info["arquitectura"], "qwen2")
            self.assertEqual(info["context_length"], 32768)

    def test_aislamiento_db_por_controlador_y_ponderacion_75_25(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            ctrl_tmp = SimpleNamespace(cache=SimpleNamespace(ruta_db=td_path / "config.db"))
            self.assertEqual(calibracion_v2._directorio_datos_activo(None, ctrl=ctrl_tmp), td_path)

            db = AlmacenEvaluacionV2(td_path / "evaluacion_v2.db")
            # 1 tecnica = 40%, 1 creativa = 100% -> 0.75*40 + 0.25*100 = 55.0 (en vez de media plana 70.0)
            for esp_id, mod, sc in (("codigo_parches", "codigo", 40.0), ("musica_guitarra", "creativa", 100.0)):
                db.guardar_especialidad(
                    ResultadoEspecialidadV2(
                        modelo_id="m-pond",
                        sha256_modelo="sha",
                        version_motor="b13895",
                        hash_hardware="hw",
                        especialidad=esp_id,
                        modalidad=mod,
                        pipeline_tag_hf="text-generation",
                        clase_verificador="determinista",
                        modo_ejecucion="certificacion_completa",
                        temperatura=0.0,
                        nivel_techo=5,
                        score_bruto=sc,
                        estabilidad_pass_k=80.0,
                        score_fiable=sc,
                        tasa_fallos_criticos=0.0,
                        casos_ejecutados=30,
                        casos_ok=24,
                        seeds_usadas=[101, 202, 303],
                        desglose_niveles={},
                        estado_evaluacion=ESTADO_EVAL_CERTIFICADO,
                        cobertura_niveles=10,
                    )
                )
            res = calibracion_v2.obtener_resultados_v2_ctrl(ctrl_tmp)
            mod_r = res["por_modelo"]["m-pond"]
            self.assertEqual(mod_r["score_tecnicas_v2"], 40.0)
            self.assertEqual(mod_r["score_creativas_v2"], 100.0)
            self.assertEqual(mod_r["score_global_v2"], 55.0)
            self.assertEqual(mod_r["modo_evidencia"], "certificacion_completa")
            self.assertEqual(len(res["rankings_separados"]["certificacion"]), 1)
            self.assertEqual(len(res["rankings_separados"]["cribado"]), 0)
            self.assertTrue(bool(mod_r.get("ultima_fecha_utc")))

            # La fecha mas reciente debe prevalecer aunque el barrido HW fuese horas antes
            f_hw = "2027-01-02T09:00:00+00:00"
            f_v2 = "2027-01-02T15:48:10+00:00"
            self.assertEqual(calibracion_v2.seleccionar_fecha_mas_reciente_iso(f_hw, f_v2), f_v2)
            self.assertEqual(calibracion_v2.seleccionar_fecha_mas_reciente_iso(None, f_v2), f_v2)
            self.assertEqual(calibracion_v2.seleccionar_fecha_mas_reciente_iso(f_hw, None), f_hw)

    def test_p2_ui_dom_sin_refresco_perfiles_visibles_y_manual_sin_temp_forzada(self) -> None:
        html_txt = Path("src/guarida_manager/web/static/index.html").read_text(encoding="utf-8")
        self.assertIn('id="launch-hw-profile"', html_txt)
        self.assertIn('id="launch-hw-objective"', html_txt)
        self.assertIn('id="study-evidence-filter"', html_txt)
        self.assertIn('id="launcher-beginner-help"', html_txt)
        self.assertIn('id="study-beginner-help"', html_txt)
        self.assertIn("Cómo entender los controles, las etiquetas y las notas", html_txt)
        self.assertNotIn("Successive Halving", html_txt)
        self.assertNotIn("T_prior", html_txt)
        self.assertNotIn("T_prec", html_txt)
        self.assertNotIn("T_creat", html_txt)
        af_txt = Path("src/guarida_manager/web/static/js/afinamiento.js").read_text(encoding="utf-8")
        self.assertNotIn("gráficas DEEP", af_txt)

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js no disponible")
        script = r"""
const fs = require('fs'), vm = require('vm');
// 1. Verificar modelos_api.js: runV2Specialties NO fuerza temperatura=0.0 si se omite
const postCalls = [];
const ctxApi = { window: {}, console };
ctxApi.window = ctxApi;
vm.runInNewContext(fs.readFileSync('src/guarida_manager/web/static/js/services/modelos_api.js', 'utf8'), ctxApi);
const api = ctxApi.GuarIdAModelosApi.createModelosApi((path, opts) => {
  postCalls.push({ path, body: JSON.parse(opts?.body || '{}') });
  return Promise.resolve({ ok: true });
});
api.runV2Specialties('m1', { grupo: 'creativas', modo_ejecucion: 'certificacion_completa' });
api.runV2Auto('m1', { modo_ejecucion: 'certificacion_completa', perfil_barrido: 'exhaustivo', objetivo_scoring: 'agente_contexto_largo' });
api.sweepModel('m1', { perfil: 'estandar', objetivo_scoring: 'chat' });

// 2. Verificar calibracion_ui.js: .cal-guide-zone y .cal-history-zone NO se reescriben en ticks sin cambio
function makeNode(cls) {
  let _html = '';
  const attrs = {};
  const node = {
    className: cls || '',
    children: [],
    writes: 0,
    classList: { add(){}, remove(){} },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k] ?? null; },
    addEventListener(){},
    querySelectorAll(){ return []; },
    querySelector(sel) {
      if (sel.startsWith('.')) {
        const c = sel.slice(1);
        return this.children.find((ch) => ch.className === c) || null;
      }
      return null;
    },
    get innerHTML() { return _html; },
    set innerHTML(val) {
      _html = String(val);
      this.writes += 1;
      if (_html.includes('cal-live-zone')) {
        this.children = [makeNode('cal-live-zone'), makeNode('cal-guide-zone'), makeNode('cal-history-zone')];
      }
    },
  };
  return node;
}
const banner = makeNode('banner');
const summary = makeNode('summary');
const ctxUi = { window: {}, console, Date };
ctxUi.window = ctxUi;
vm.runInNewContext(fs.readFileSync('src/guarida_manager/web/static/js/calibracion_ui.js', 'utf8'), ctxUi);
let guideRenders = 0;
let histRenders = 0;
const ui = ctxUi.GuarIdACalibracionUI.crear({
  $: (id) => (id === 'phase4-calibration-banner' ? banner : (id === 'queue-by-log-summary' ? summary : null)),
  esc: (x) => String(x ?? ''),
  explicarParametroPaso: () => '',
  formatEta: () => '00:10',
  renderCalibrationHistoryHtml: (h) => { histRenders += 1; return `<div>hist:${h.length}</div>`; },
  renderTuningExtraGuideHtml: () => { guideRenders += 1; return '<div>guide</div>'; },
  state: { calGuideOpen: false, calHistoryOpen: false, calHistoryRunOpen: new Set(), status: {} },
  syncRightActivityState: () => {},
  wireCalibrationDetailsState: () => {},
});
const calTick = (pct, histLen) => ({
  activa: true,
  trabajos: [{ modelo_id: 'm1', nombre: 'm1', estado: 'probando', paso: 1, total_pasos: 3 }],
  historial: Array.from({ length: histLen }, (_, i) => ({ id: `h${i}`, estado: 'ok', fin_hora: '10:00', eventos: ['e1'] })),
  eventos: [`ev_${pct}`],
  resumen: { actual: { modelo_id: 'm1', nombre: 'm1', paso: 1, total_pasos: 3, pct, paso_texto: 'probando' }, pct_global: pct, pendientes: 1, total_modelos: 1 },
});
ui.renderCalibrationBanner(calTick(10, 2));
ui.renderCalibrationBanner(calTick(30, 2));
ui.renderCalibrationBanner(calTick(60, 2));
const after3Ticks = {
  guideRenders,
  histRenders,
  liveWrites: banner.querySelector('.cal-live-zone').writes,
  guideWrites: banner.querySelector('.cal-guide-zone').writes,
  histWrites: banner.querySelector('.cal-history-zone').writes,
};
// 3. Verificar calibracion_vista.js: explicaciones claras en vivo para pasos v2 (k=3, k=2, CAM, contexto)
const ctxVista = { window: {}, console };
ctxVista.window = ctxVista;
vm.runInNewContext(fs.readFileSync('src/guarida_manager/web/static/js/calibracion_vista.js', 'utf8'), ctxVista);
const vista = ctxVista.GuarIdACalibracionVista.crear({ esc: (s) => String(s ?? ''), FASES_AFINAMIENTO_INFO: [], state: {} });
const expK3 = vista.explicarParametroPaso('v2 (3/16) · mucho_contexto [PREC T=0.0] · L10/10 (k=3) evaluando...');
const expK2 = vista.explicarParametroPaso('v2 (1/16) · resumenes [EQ T=0.2] · L2/10 (k=2) evaluando...');
const expCam = vista.explicarParametroPaso('CAM Técnica T=0.4 · poda temprana en canario');
const expCtx = vista.explicarParametroPaso('Evaluando mucho_contexto en documento largo');

// Solo cuando cambia el historial (termina un proceso) debe refrescarse hist
ui.renderCalibrationBanner(calTick(90, 3));
console.log(JSON.stringify({
  specHasNoForcedTemp: !('temperatura' in postCalls[0].body),
  autoPerfil: postCalls[1].body.perfil_barrido,
  autoObj: postCalls[1].body.objetivo_scoring,
  sweepObj: postCalls[2].body.objetivo_scoring,
  after3Ticks,
  guideWritesAfterHistChange: banner.querySelector('.cal-guide-zone').writes,
  histWritesAfterHistChange: banner.querySelector('.cal-history-zone').writes,
  expK3,
  expK2,
  expCam,
  expCtx,
}));
"""
        proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=15, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout.strip())
        self.assertTrue(out["specHasNoForcedTemp"], out)
        self.assertEqual(out["autoPerfil"], "exhaustivo")
        self.assertEqual(out["autoObj"], "agente_contexto_largo")
        self.assertEqual(out["sweepObj"], "chat")
        self.assertEqual(out["after3Ticks"]["liveWrites"], 3)
        self.assertEqual(out["after3Ticks"]["guideWrites"], 1)
        self.assertEqual(out["after3Ticks"]["histWrites"], 1)
        self.assertEqual(out["guideWritesAfterHistChange"], 1)
        self.assertEqual(out["histWritesAfterHistChange"], 2)
        self.assertIn("3 preguntas", out["expK3"])
        self.assertIn("2 preguntas", out["expK2"])
        self.assertIn("temperatura", out["expCam"].lower())
        self.assertIn("contexto útil", out["expCtx"].lower())


if __name__ == "__main__":
    unittest.main()
