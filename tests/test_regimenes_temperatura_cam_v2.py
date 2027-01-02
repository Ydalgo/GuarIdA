# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias de regimenes de temperatura, CAM v2 direccional, sonda creativa, min_p y rescate."""

from __future__ import annotations

import json
import re
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from guarida_manager import telemetry
from guarida_manager.engine.client import ClienteLlamaOffline
from guarida_manager.evaluacion_v2.cam_v2 import ResumenCAMv2, ejecutar_cam_v2
from guarida_manager.evaluacion_v2.creativas import GENERADORES_CREATIVAS_V2
from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2
from guarida_manager.evaluacion_v2.regimenes_temperatura import (
    ESCALA_REGIMEN_CREATIVO,
    MIN_P_ESTABILIZADOR,
    REGIMEN_CREATIVO,
    REGIMEN_EQUILIBRADO,
    REGIMEN_PRECISION,
    buscar_optimo_direccional_temperatura,
    calcular_temperatura_rescate,
    clasificar_regimen_especialidad,
    resolver_temperatura_y_min_p_especialidad,
)
from guarida_manager.evaluacion_v2.tecnicas import GENERADORES_TECNICAS_V2
from guarida_manager.web.servicios import calibracion_v2


class TestRegimenesTemperaturaCamV2(unittest.TestCase):
    def test_clasificacion_26_especialidades_en_3_regimenes(self) -> None:
        reg_tec = {k: clasificar_regimen_especialidad(k) for k in GENERADORES_TECNICAS_V2}
        n_prec = sum(1 for v in reg_tec.values() if v == REGIMEN_PRECISION)
        n_eq = sum(1 for v in reg_tec.values() if v == REGIMEN_EQUILIBRADO)
        self.assertEqual(n_prec, 11)
        self.assertEqual(n_eq, 5)

        for esp_c in GENERADORES_CREATIVAS_V2:
            self.assertEqual(clasificar_regimen_especialidad(esp_c), REGIMEN_CREATIVO)

        cam_mock = {
            "temperatura_precision": 0.0,
            "temperatura_equilibrada": 0.2,
            "temperatura_creativa": 0.7,
        }
        t_a, mp_a, r_a = resolver_temperatura_y_min_p_especialidad("codigo_parches", cam=cam_mock)
        self.assertEqual((t_a, mp_a, r_a), (0.0, None, REGIMEN_PRECISION))

        t_b, mp_b, r_b = resolver_temperatura_y_min_p_especialidad("resumenes", cam=cam_mock)
        self.assertEqual((t_b, mp_b, r_b), (0.2, None, REGIMEN_EQUILIBRADO))

        esp_creativa = next(iter(GENERADORES_CREATIVAS_V2.keys()))
        t_c, mp_c, r_c = resolver_temperatura_y_min_p_especialidad(esp_creativa, cam=cam_mock)
        self.assertEqual((t_c, mp_c, r_c), (0.7, MIN_P_ESTABILIZADOR, REGIMEN_CREATIVO))

        self.assertEqual(calcular_temperatura_rescate(0.7, REGIMEN_CREATIVO), 0.5)
        self.assertEqual(calcular_temperatura_rescate(0.4, REGIMEN_EQUILIBRADO), 0.2)
        self.assertIsNone(calcular_temperatura_rescate(0.0, REGIMEN_PRECISION))

    def test_busqueda_direccional_poda_acantilado_y_ronda_canario(self) -> None:
        # 1. Modelo debil que colapsa en T >= 0.4 -> poda 0.7 y 1.0 + ahorra semilla 2 en 0.4
        llamadas: list[tuple[float, int]] = []

        def _eval_debil(t: float, seeds: list[int]) -> dict:
            llamadas.append((t, len(seeds)))
            sc = 95.0 if t <= 0.2 else 10.0
            crit = 0 if t <= 0.2 else 2
            return {
                "temperatura": t,
                "score_bruto": sc,
                "estabilidad_pass_k": 100.0 if t <= 0.2 else 0.0,
                "score_fiable": sc,
                "fallos_criticos": crit,
                "n_seeds": len(seeds),
                "casos_por_seed": 3,
            }

        res1 = buscar_optimo_direccional_temperatura(
            escala=(0.0, 0.1, 0.2, 0.4, 0.7, 1.0),
            t_prior=0.2,
            evaluar_fn=_eval_debil,
            seeds=[501, 602],
            preferir_menor_en_empate=True,
        )
        self.assertEqual(res1["mejor"]["temperatura"], 0.0)
        self.assertIn("0.7", res1["podadas"])
        self.assertIn("1.0", res1["podadas"])
        # En T=0.4 solo debe haber corrido la semilla canario (1 llamada de 1 seed)
        self.assertEqual([n for t, n in llamadas if t == 0.4], [1])
        self.assertGreater(res1["ahorro_llamadas_pct"], 25.0)

        # 2. Prior creativo (0.7) ya colapsado -> poda 0.9 y 1.1 inmediatamente y baja a 0.5
        llamadas_cr: list[float] = []

        def _eval_cr_fragil(t: float, seeds: list[int]) -> dict:
            llamadas_cr.append(t)
            mapa = {0.3: 70.0, 0.5: 86.0, 0.7: 20.0, 0.9: 5.0, 1.1: 0.0}
            sc = mapa[t]
            return {
                "temperatura": t,
                "score_bruto": sc,
                "estabilidad_pass_k": 100.0 if sc >= 50 else 0.0,
                "score_fiable": sc,
                "fallos_criticos": 0 if sc >= 50 else 2,
                "n_seeds": len(seeds),
                "casos_por_seed": 1,
            }

        res2 = buscar_optimo_direccional_temperatura(
            escala=ESCALA_REGIMEN_CREATIVO,
            t_prior=0.7,
            evaluar_fn=_eval_cr_fragil,
            seeds=[501, 602],
            preferir_menor_en_empate=False,
        )
        self.assertEqual(res2["mejor"]["temperatura"], 0.5)
        self.assertNotIn(0.9, llamadas_cr)
        self.assertNotIn(1.1, llamadas_cr)
        self.assertIn("0.9", res2["podadas"])
        self.assertIn("1.1", res2["podadas"])

        # 3. Modelo creativo fuerte con pico en 0.9 -> sube +1 (0.9) y +2 (1.1 cae), poda 0.3
        llamadas_fuerte: list[float] = []

        def _eval_cr_fuerte(t: float, seeds: list[int]) -> dict:
            llamadas_fuerte.append(t)
            mapa = {0.3: 55.0, 0.5: 72.0, 0.7: 84.0, 0.9: 94.0, 1.1: 60.0}
            sc = mapa[t]
            return {
                "temperatura": t,
                "score_bruto": sc,
                "estabilidad_pass_k": 100.0 if sc >= 70 else 0.0,
                "score_fiable": sc,
                "fallos_criticos": 0 if sc >= 70 else 1,
                "n_seeds": len(seeds),
                "casos_por_seed": 1,
            }

        res3 = buscar_optimo_direccional_temperatura(
            escala=ESCALA_REGIMEN_CREATIVO,
            t_prior=0.7,
            evaluar_fn=_eval_cr_fuerte,
            seeds=[501, 602],
            preferir_menor_en_empate=False,
        )
        self.assertEqual(res3["mejor"]["temperatura"], 0.9)
        self.assertNotIn(0.3, llamadas_fuerte)
        self.assertIn("0.3", res3["podadas"])

    def test_cam_v2_sonda_creativa_premia_coherencia_y_diversidad(self) -> None:
        cont_creativo = {"n": 0}

        def _invocar_mixto(msgs, temp: float, _mt: int) -> str:
            sys_txt = msgs[0]["content"]
            usr_txt = msgs[-1]["content"]
            if "microrrelato" in sys_txt.lower():
                cont_creativo["n"] += 1
                m_obj = re.search(r"incluir '([^']+)' y '([^']+)'", sys_txt)
                obj, esc = (m_obj.group(1), m_obj.group(2)) if m_obj else ("brújula de latón", "un faro cubierto de niebla")
                if temp >= 0.9:
                    return "roto roto roto roto roto roto roto"
                if temp <= 0.5:
                    # Salida valida pero clonada identica en todas las semillas (baja diversidad)
                    return (
                        f"El marinero sostiene una {obj} dentro de {esc} mientras escucha el viento. "
                        "Anota la hora exacta en su cuaderno y vigila el horizonte con calma serena."
                    )
                # En T=0.7: coherente Y variado entre semillas
                if cont_creativo["n"] % 2 == 1:
                    return (
                        f"Bajo la lluvia salada, la {obj} temblaba sobre la mesa de {esc}. "
                        "El vigía sonrió al descubrir que la aguja señalaba hacia tierra firme tras años de silencio."
                    )
                return (
                    f"Nadie esperaba hallar aquella {obj} escondida en los escalones de {esc}. "
                    "Con un gesto irónico, la capitana la guardó en su abrigo y ordenó zarpar antes del alba."
                )

            if temp >= 0.9:
                return "error"
            if "Calcula (" in usr_txt:
                m = re.search(r"\((\d+) \* (\d+)\) - (\d+)", usr_txt)
                val = int(m.group(1)) * int(m.group(2)) - int(m.group(3))
                return json.dumps({"resultado": val, "par": val % 2 == 0})
            if "Implementa `def " in usr_txt:
                fn = re.search(r"def (\w+)\(", usr_txt).group(1)
                fac = int(re.search(r"x \* (\d+)", usr_txt).group(1))
                umb = int(re.search(r"mayores que `(\d+)`", usr_txt).group(1))
                return f"def {fn}(nums):\n    return [x * {fac} for x in nums if x > {umb}]"
            if "Ficha del servidor:" in usr_txt:
                nodo = re.search(r"nombre=([^,]+),", usr_txt).group(1)
                puerto = int(re.search(r"puerto_tcp=(\d+),", usr_txt).group(1))
                return json.dumps({"nodo": nodo, "puerto": puerto, "region_nube": "NO_CONSTA"})
            return "{}"

        cam = ejecutar_cam_v2(
            modelo_id="modelo-creativo-demo",
            sha256_modelo="sha_demo",
            version_motor="b13895",
            hash_hardware="hw_demo",
            invocar=_invocar_mixto,
        )
        self.assertEqual(cam.temperatura_precision, 0.0)
        self.assertEqual(cam.temperatura_creativa, 0.7)
        self.assertIn("_curva_creativa", cam.curva_temperatura)
        self.assertIn("_meta_busqueda", cam.curva_temperatura)
        self.assertIn("1.1", cam.curva_temperatura["_meta_busqueda"].get("creativa_podadas", {}))

    def test_client_min_p_y_3_regimenes_con_rescate_adaptativo(self) -> None:
        cli = ClienteLlamaOffline(host="127.0.0.1", port=8083)
        capt: dict = {}

        def _fake_http(endpoint, metodo="GET", datos=None, timeout=None):
            del endpoint, metodo, timeout
            capt["datos"] = datos
            return {"choices": [{"message": {"content": "ok"}}]}

        with mock.patch.object(cli, "_solicitud_http", side_effect=_fake_http):
            cli.completar_chat(
                mensajes=[{"role": "user", "content": "hola"}],
                temperatura=0.7,
                max_tokens=64,
                min_p=0.05,
            )
        self.assertEqual(capt["datos"].get("min_p"), 0.05)

        # Verificar en calibracion_v2: 3 regimenes desde CAM guardado + rescate adaptativo en T_eq -> T_rescate
        with tempfile.TemporaryDirectory() as td:
            datos_dir = Path(td)
            almacen = AlmacenEvaluacionV2(datos_dir / "evaluacion_v2.db")
            almacen.guardar_cam(
                ResumenCAMv2(
                    modelo_id="mod-3reg",
                    sha256_modelo="sha3",
                    version_motor="b13895",
                    hash_hardware="hw3",
                    temperatura_precision=0.0,
                    temperatura_equilibrada=0.4,
                    temperatura_creativa=0.7,
                    umbral_degradacion_temp=0.9,
                    holdout_score_fiable=95.0,
                    holdout_pass_k=100.0,
                    curva_temperatura={},
                    seeds_calibracion=[501, 602],
                    seeds_holdout=[9001, 9002, 9003],
                )
            )

            llamadas_chat: list[tuple[float, object]] = []

            class _Cli3Reg:
                def esta_disponible(self) -> bool:
                    return True

                def completar_chat(self, mensajes, temperatura=0.0, max_tokens=256, timeout=60.0, enable_thinking=None, min_p=None):
                    del max_tokens, timeout, enable_thinking
                    llamadas_chat.append((round(float(temperatura), 2), min_p))
                    txt = " ".join(str(m.get("content") or "") for m in mensajes)
                    # En resumenes (T_eq=0.4) falla; en el rescate (T=0.2) responde JSON valido
                    if "Resume el documento" in txt:
                        if float(temperatura) >= 0.35:
                            return {"choices": [{"message": {"content": "texto roto sin json"}}]}
                        m_cod = re.search(r"([A-Z]{3}-\d{4})", txt)
                        m_fec = re.search(r"(\d{4}-\d{2}-\d{2})", txt)
                        cod = m_cod.group(1) if m_cod else "AAA-0000"
                        fec = m_fec.group(1) if m_fec else "2026-01-01"
                        return {
                            "choices": [
                                {
                                    "message": {
                                        "content": json.dumps(
                                            {
                                                "resumen": "Informe sintético de la inspección local con porcentaje y nodo operativo.",
                                                "fecha": fec,
                                                "modulos": 1,
                                                "codigo": cod,
                                                "contradiccion_interna": False,
                                            }
                                        )
                                    }
                                }
                            ]
                        }
                    return {"choices": [{"message": {"content": "NO_CONSTA"}}]}

                @staticmethod
                def extraer_timings(_resp):
                    return {"predicted_per_second": 30.0, "prompt_ms": 10.0}

            ctrl = SimpleNamespace(
                modelo_activo_id="mod-3reg",
                cliente=_Cli3Reg(),
                _lock_ejecucion_calibracion=threading.RLock(),
                _calibracion_cancel_event=threading.Event(),
                _obtener_hw=lambda: SimpleNamespace(hash_hardware="hw3"),
                iniciar_motor=lambda _m: {"ok": True},
                _actualizar_progreso_calibracion=lambda *a, **k: None,
                _consola=lambda *a, **k: None,
                _traducir_error_modelo=lambda e: str(e),
            )
            esp_creativa = next(iter(GENERADORES_CREATIVAS_V2.keys()))
            with mock.patch.object(telemetry.MonitorTelemetriaHardware, "comprobar_y_aplicar_proteccion_termica", return_value=False):
                out = calibracion_v2.ejecutar_especialidades_v2_ctrl(
                    ctrl,
                    "mod-3reg",
                    especialidades=["abstencion_incertidumbre", "resumenes", esp_creativa],
                    temperatura=None,
                    en_segundo_plano=False,
                    directorio_datos=datos_dir,
                )

            self.assertTrue(out["ok"])
            temps_vistas = {t for t, _ in llamadas_chat}
            # 0.0 (Regimen A), 0.4 (Regimen B inicial), 0.2 (rescate -1 en Regimen B), 0.7 (Regimen C)
            self.assertIn(0.0, temps_vistas)
            self.assertIn(0.4, temps_vistas)
            self.assertIn(0.2, temps_vistas)
            self.assertIn(0.7, temps_vistas)
            # Regimen C (0.7) debe haberse invocado con min_p=0.05
            self.assertTrue(any(t == 0.7 and mp == MIN_P_ESTABILIZADOR for t, mp in llamadas_chat))
            # El resultado rescatado de resumenes debe quedar registrado con temperatura 0.2
            self.assertEqual(out["resultados"]["resumenes"]["temperatura"], 0.2)

    def test_lanzador_manual_ejecuta_cam_antes_de_especialidades_y_sin_temp_fija(self) -> None:
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("node no disponible en PATH")
        js_path = Path("src/guarida_manager/web/static/js/afinamiento_lanzador.js").resolve()
        html_path = Path("src/guarida_manager/web/static/index.html").resolve()
        script = (
            "const fs=require('fs'), vm=require('vm');"
            "const ctx={window:{}, console};"
            f"vm.runInNewContext(fs.readFileSync({json.dumps(str(js_path))},'utf8'), ctx);"
            "const calls=[];"
            "const modelosApi={"
            "  sweepModel: async (m,o)=>{calls.push(['sweep',m,o]);},"
            "  runV2Cam: async (m,o)=>{calls.push(['cam',m,o]);},"
            "  runV2Specialties: async (m,o)=>{calls.push(['esp',m,o]);},"
            "  runV2Embedding: async (m,o)=>{calls.push(['emb',m,o]);},"
            "};"
            "const appCtx={$:()=>({value:'escalera_adaptativa'}), state:{models:[{id:'m-chat',categoria:'chat',en_disco:true}]}, showToast:()=>{}};"
            "const bus={emit:()=>{}};"
            "ctx.window.GuarIdALanzador.ejecutarPlanParaModelos(appCtx, modelosApi, bus, ['m-chat'], {"
            "  auto:false, llama:true, score:true, cam:true, creativas:true, especialidades:['rag_citas']"
            "}).then(()=>console.log(JSON.stringify(calls)));"
        )
        proc = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True, timeout=15)
        calls = json.loads(proc.stdout.strip())
        self.assertEqual([c[0] for c in calls], ["sweep", "cam", "esp", "esp", "esp"])
        self.assertEqual(calls[2][2].get("grupo"), "tecnicas")
        self.assertEqual(calls[3][2].get("grupo"), "creativas")
        self.assertNotIn("temperatura", calls[3][2], "10 Creativas no debe fijar temperatura=0.7; debe usar T_creat de CAM v2")

        html_txt = html_path.read_text(encoding="utf-8")
        self.assertLess(
            html_txt.index("Fase 2 · Ajuste automático de temperatura (CAM v2)"),
            html_txt.index("Fase 3 · 16 Pruebas Técnicas"),
        )
        self.assertLess(
            html_txt.index('id="launch-opt-cam"'),
            html_txt.index('id="launch-opt-score"'),
        )

    def test_telemetria_viva_en_cam_v2_escalera_y_filtro_nombre_modelo(self) -> None:
        import shutil
        import subprocess
        from guarida_manager.evaluacion_v2.motor_escalera import EjecutorEscaleraV2
        from guarida_manager.evaluacion_v2.tecnicas import conocimiento

        # 1. CAM v2 emite trazas vivas en cada temperatura, poda y semilla hold-out
        trazas_cam: list[tuple[str, int, int]] = []

        def _inv_cam(msgs, temp, _mt):
            usr = " ".join(m["content"] for m in msgs if m["role"] == "user")
            if "Redacta una variante" in usr:
                if temp >= 0.9:
                    return "mal"
                return (
                    "El faro antiguo del muelle guardaba una brújula dorada en su escritorio. "
                    "Al amanecer, la vigía trazó un rumbo distinto hacia el puerto lejano."
                )
            if temp >= 0.7:
                return "roto"
            if "Calcula (" in usr:
                m = re.search(r"\((\d+) \* (\d+)\) - (\d+)", usr)
                val = int(m.group(1)) * int(m.group(2)) - int(m.group(3))
                return json.dumps({"resultado": val, "par": val % 2 == 0})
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

        ejecutar_cam_v2(
            modelo_id="mod-trazas",
            sha256_modelo="sha_t",
            version_motor="b13895",
            hash_hardware="hw_t",
            invocar=_inv_cam,
            progreso_cb=lambda msg, p, tot: trazas_cam.append((msg, p, tot)),
        )
        textos_cam = [m for m, _, _ in trazas_cam]
        self.assertGreaterEqual(len(textos_cam), 8, f"Pocas trazas vivas en CAM v2: {textos_cam}")
        self.assertTrue(any("CAM Técnica" in t and "T=" in t for t in textos_cam))
        self.assertTrue(any("poda temprana" in t for t in textos_cam))
        self.assertTrue(any("CAM Creativa" in t for t in textos_cam))
        self.assertTrue(any("CAM Hold-out" in t and "semilla 3/3" in t for t in textos_cam))

        # 2. EjecutorEscaleraV2 emite progreso en cada nivel L1..L10
        trazas_lvl: list[tuple[int, int, str]] = []
        ejec = EjecutorEscaleraV2()
        ejec.ejecutar_especialidad(
            modelo_id="mod-trazas",
            sha256_modelo="sha_t",
            version_motor="b13895",
            hash_hardware="hw_t",
            especialidad="resumenes",
            modalidad="texto",
            pipeline_tag_hf="summarization",
            clase_verificador="oraculo_tecnico_v2",
            generador_caso=conocimiento.generar_caso_resumenes,
            invocar_motor=lambda _m, _mt, _t, _a: {"contenido": "invalido", "tok_s": 14.5, "ttft_ms": 20.0},
            modo_ejecucion="escalera_adaptativa",
            progreso_cb=lambda n, tot, det: trazas_lvl.append((n, tot, det)),
        )
        self.assertTrue(any(det.startswith("L1/10") and "evaluando" in det for _, _, det in trazas_lvl))
        self.assertTrue(any("→" in det and "corte temprano" in det for _, _, det in trazas_lvl))

        # 3. Filtro por nombre (= y LIKE/contiene con comodines) en generativos y embeddings + carga diferida
        node = shutil.which("node")
        if node:
            reglas_path = Path("src/guarida_manager/web/static/js/domain/afinamiento_reglas.js").resolve()
            af_path = Path("src/guarida_manager/web/static/js/afinamiento.js").resolve()
            emb_path = Path("src/guarida_manager/web/static/js/afinamiento_embeddings.js").resolve()
            met_path = Path("src/guarida_manager/web/static/js/afinamiento_metricas.js").resolve()
            fases_path = Path("src/guarida_manager/web/static/js/fases_ui.js").resolve()
            script = (
                "const fs=require('fs'), vm=require('vm');"
                "const els={};"
                "const mkEl=(id)=>({id, innerHTML:'', textContent:'', value:'', checked:true, style:{}, classList:{toggle(){},add(){},remove(){},contains(){return false;}}, addEventListener(){}, querySelectorAll(){return [];}, getAttribute(){return '';}});"
                "const doc={querySelectorAll:()=>[], querySelector:()=>null, body:{classList:{toggle(){}}}};"
                "const ctx={window:{}, document:doc, localStorage:{getItem(){return null;}, setItem(){}}, GuarIdAActions:{delegateActions(){}}, console};"
                "ctx.window=ctx;"
                f"vm.runInNewContext(fs.readFileSync({json.dumps(str(reglas_path))},'utf8'), ctx);"
                f"vm.runInNewContext(fs.readFileSync({json.dumps(str(af_path))},'utf8'), ctx);"
                f"vm.runInNewContext(fs.readFileSync({json.dumps(str(emb_path))},'utf8'), ctx);"
                f"vm.runInNewContext(fs.readFileSync({json.dumps(str(met_path))},'utf8'), ctx);"
                f"vm.runInNewContext(fs.readFileSync({json.dumps(str(fases_path))},'utf8'), ctx);"
                "const fnGen=ctx.GuarIdAAfinamiento.filtrarYOrdenarGenerativos;"
                "const fnEmb=ctx.GuarIdAAfinamientoEmbeddings.filtrarYOrdenarEmbeddings;"
                "const lista=["
                "  {id:'qwen2.5-3b-chat-q4', nombre_legible:'Qwen2.5 3B Chat', afinamiento:{score_general:80}},"
                "  {id:'qwen2.5-7b-chat-q4', nombre_legible:'Qwen2.5 7B Chat', afinamiento:{score_general:92}},"
                "  {id:'llama-3.2-3b-q4', nombre_legible:'Llama 3.2 3B', afinamiento:{score_general:80}},"
                "];"
                "const rEqId=fnGen(lista,{genFilters:{estado:'all',metrica:'id',op:'eq',valTexto:'QWEN2.5-3B-CHAT-Q4',sort:'id',dir:'asc'}},[],[]);"
                "const rEqNom=fnGen(lista,{genFilters:{estado:'all',metrica:'id',op:'eq',valTexto:'Llama 3.2 3B',sort:'id',dir:'asc'}},[],[]);"
                "const rLikeSub=fnGen(lista,{genFilters:{estado:'all',metrica:'id',op:'like',valTexto:'qwen2.5',sort:'id',dir:'asc'}},[],[]);"
                "const rLikeWild=fnGen(lista,{genFilters:{estado:'all',metrica:'id',op:'like',valTexto:'qwen%7b%',sort:'id',dir:'asc'}},[],[]);"
                "const rScoreEq=fnGen(lista,{genFilters:{estado:'all',metrica:'score',op:'eq',val:80,sort:'id',dir:'asc'}},[],[]);"
                "const embs=[{id:'bge-m3-q8', nombre_legible:'BGE M3'}, {id:'nomic-embed-v1.5', nombre_legible:'Nomic Embed'}];"
                "const rEmbLike=fnEmb(embs,{embFilters:{estado:'all',metrica:'id',op:'like',valTexto:'%m3%',sort:'id',dir:'asc'}});"
                "const rEmbEq=fnEmb(embs,{embFilters:{estado:'all',metrica:'id',op:'eq',valTexto:'Nomic Embed',sort:'id',dir:'asc'}});"
                "els['phase2-metrics-study-body']=mkEl('phase2-metrics-study-body');"
                "els['phase2-specialized-grid']=mkEl('phase2-specialized-grid');"
                "let apiCalls=0;"
                "const stLazy={models:[{id:'qwen2.5-3b-chat-q4',en_disco:true,categoria:'chat'},{id:'deepseek-ocr',en_disco:true,categoria:'ocr'}]};"
                "const mCtx={$:id=>els[id]||null, esc:x=>String(x||''), ESP_TILES:[], api:()=>{apiCalls++; return Promise.resolve({motores:[]});}, state:stLazy};"
                "ctx.GuarIdAAfinamientoMetricas.renderEstudioMetricas(mCtx);"
                "ctx.GuarIdAAfinamientoMetricas.renderEspecializadosNoLlama(mCtx);"
                "const lazyStudyOk=els['phase2-metrics-study-body'].innerHTML.includes('btn-load-metrics-study');"
                "const lazySpecOk=els['phase2-specialized-grid'].innerHTML.includes('btn-load-specialized-grid') && apiCalls===0;"
                "const rendered=[];"
                "const stF={currentPhase:2, models:[], book:{fases:[{num:1,desbloqueada:true},{num:2,desbloqueada:true},{num:4,desbloqueada:true}]}};"
                "const fApi=ctx.GuarIdAFasesUI.crear({"
                "  $:id=>(els[id]||(els[id]=mkEl(id))), api:async()=>({}), esc:x=>String(x||''),"
                "  modelosApi:{listModels:async()=>({modelos:[{id:'m1',en_disco:true}]})},"
                "  bus:{emit(){}},"
                "  renderPhase3Embeddings:()=>rendered.push('p1_emb'),"
                "  renderPhase3Models:()=>rendered.push('p1_mod'),"
                "  renderPhase4TestsGrid:()=>rendered.push('p2_gen'),"
                "  renderPhase4EmbeddingsGrid:()=>rendered.push('p2_emb'),"
                "  renderPhase6ArchiveTable:()=>rendered.push('p4_arc'),"
                "  setPhasesRailVisible:()=>{}, showToast:()=>{}, state:stF, updateConfigToggleButton:()=>{},"
                "});"
                "fApi.loadCatalog().then(()=>{"
                "  const afterLoad=rendered.slice();"
                "  fApi.openPhase(4,true,true);"
                "  const afterP4=rendered.slice();"
                "  console.log(JSON.stringify({eqId:rEqId.map(x=>x.id), eqNom:rEqNom.map(x=>x.id), likeSub:rLikeSub.map(x=>x.id), likeWild:rLikeWild.map(x=>x.id), scoreEq:rScoreEq.map(x=>x.id), embLike:rEmbLike.map(x=>x.id), embEq:rEmbEq.map(x=>x.id), lazyStudyOk, lazySpecOk, afterLoad, afterP4}));"
                "}).catch(e=>{console.error(e); process.exit(1);});"
            )
            proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, f"Node stderr: {proc.stderr}")
            out_js = json.loads(proc.stdout.strip())
            self.assertEqual(out_js["eqId"], ["qwen2.5-3b-chat-q4"])
            self.assertEqual(out_js["eqNom"], ["llama-3.2-3b-q4"])
            self.assertEqual(out_js["likeSub"], ["qwen2.5-3b-chat-q4", "qwen2.5-7b-chat-q4"])
            self.assertEqual(out_js["likeWild"], ["qwen2.5-7b-chat-q4"])
            self.assertEqual(out_js["scoreEq"], ["llama-3.2-3b-q4", "qwen2.5-3b-chat-q4"])
            self.assertEqual(out_js["embLike"], ["bge-m3-q8"])
            self.assertEqual(out_js["embEq"], ["nomic-embed-v1.5"])
            self.assertTrue(out_js["lazyStudyOk"], "Estudio de metricas debe diferirse hasta peticion")
            self.assertTrue(out_js["lazySpecOk"], "Especializados debe diferirse y no llamar /api/motores al inicio")
            self.assertEqual(out_js["afterLoad"], ["p2_gen", "p2_emb"], "loadCatalog solo debe pintar la fase visible")
            self.assertEqual(out_js["afterP4"], ["p2_gen", "p2_emb", "p4_arc"], "openPhase debe pintar la fase diferida bajo demanda")


if __name__ == "__main__":
    unittest.main()
