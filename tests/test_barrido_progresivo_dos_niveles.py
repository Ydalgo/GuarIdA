# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias del barrido progresivo en dos niveles (HW permanente + modelo + multimotor + UI)."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from guarida_manager.cache import GestorCache
from guarida_manager.engine.server import LlamaServerConfig
from guarida_manager.evaluacion_v2.generador_seed import generar_png_cuadrantes_seed
from guarida_manager.motores.barrido_multimotor import generar_plan_barrido_hardware
from guarida_manager.motores.ejecutor_multimotor import ejecutar_barrido_motor
from guarida_manager.tuning.barrido_progresivo import (
    calibrar_perfil_hardware_llama,
    explorar_modelo_progresivo_bench,
)
from guarida_manager.tuning.buscador import BuscadorAfinamientoEtapas
from guarida_manager.tuning.capacidades import CapacidadesBinario
from guarida_manager.tuning.ejecutor import ResultadoIntentoConfig
from guarida_manager.tuning.perfil_hardware_motor import (
    extraer_paso_desde_mensaje,
    formatear_mensaje_fase,
)
from guarida_manager.tuning.perfiles import GestorPerfilesTuning


class TestBarridoProgresivoDosNiveles(unittest.TestCase):
    def test_perfil_hardware_permanente_reutiliza_e_invalida_por_sha(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            cache = GestorCache(base / "cfg.db")
            hw = SimpleNamespace(
                hash_hardware="hw_low_spec_01",
                nucleos_fisicos=4,
                nucleos_logicos=8,
                ram_total_gb=8.0,
                gtt_disponible_gb=4.0,
                tiene_aceleracion_gpu=True,
            )
            caps_v1 = CapacidadesBinario(
                sha256_binario="sha_bin_v1",
                version_build="b13895",
                ruta_binario="llama-server",
                soporta_poll=True,
                soporta_load_mode=True,
                soporta_flash_attn=True,
                flash_attn_modo="enum_on_off_auto",
            )
            llamadas_bench: list[list[str]] = []

            def _bench_fake(args: list[str], timeout_s: int = 60) -> list[dict]:
                del timeout_s
                llamadas_bench.append(list(args))
                if "-t" in args and "," in args[args.index("-t") + 1]:
                    return [
                        {"n_gpu_layers": 0, "n_threads": 2, "n_batch": 512, "n_gen": 24, "avg_ts": 11.0},
                        {"n_gpu_layers": 0, "n_threads": 4, "n_batch": 512, "n_gen": 24, "avg_ts": 18.5},
                        {"n_gpu_layers": 0, "n_threads": 8, "n_batch": 512, "n_gen": 24, "avg_ts": 14.0},
                    ]
                if "--poll" in args:
                    return [
                        {"n_gpu_layers": 0, "n_threads": 4, "poll": 0, "n_gen": 24, "avg_ts": 19.8},
                        {"n_gpu_layers": 0, "n_threads": 4, "poll": 50, "n_gen": 24, "avg_ts": 18.1},
                    ]
                if "-lm" in args:
                    return [
                        {"n_gpu_layers": 0, "n_threads": 4, "load_mode": "mmap", "n_gen": 24, "avg_ts": 19.2},
                        {"n_gpu_layers": 0, "n_threads": 4, "load_mode": "none", "n_gen": 24, "avg_ts": 20.1},
                    ]
                if "--repack" in args:
                    return [
                        {"n_gpu_layers": 0, "n_threads": 4, "repack": False, "n_gen": 24, "avg_ts": 20.4},
                        {"n_gpu_layers": 0, "n_threads": 4, "repack": True, "n_gen": 24, "avg_ts": 19.0},
                    ]
                return []

            # Primera pasada: calibra secuencialmente (4 llamadas de 1 dimensión, sin explosión cartesiana)
            with mock.patch("guarida_manager.tuning.perfil_hardware_motor.DIRECTORIO_RAIZ_GUARIDA", base):
                p1 = calibrar_perfil_hardware_llama(
                    hw=hw,
                    capacidades=caps_v1,
                    gestor_cache=cache,
                    ejecutar_bench=_bench_fake,
                    notificar=lambda _m, _p: None,
                    presupuesto_agotado=lambda: False,
                    equipo_modesto=True,
                )
                self.assertEqual(len(llamadas_bench), 4)
                self.assertEqual(p1.threads_optimos, 4)
                self.assertEqual(p1.poll_optimo, 0)
                self.assertEqual(p1.load_mode_optimo, "none")
                self.assertFalse(p1.repack_optimo)

                # Segunda pasada mismo binario: 0 llamadas a llama-bench (reutilización permanente)
                llamadas_bench.clear()
                p2 = calibrar_perfil_hardware_llama(
                    hw=hw,
                    capacidades=caps_v1,
                    gestor_cache=cache,
                    ejecutar_bench=_bench_fake,
                    notificar=lambda _m, _p: None,
                    presupuesto_agotado=lambda: False,
                    equipo_modesto=True,
                )
                self.assertEqual(len(llamadas_bench), 0)
                self.assertEqual(p2.threads_optimos, 4)
                self.assertEqual(p2.poll_optimo, 0)
                self.assertEqual(p2.load_mode_optimo, "none")

                # Al actualizar binario (nuevo sha256): recalibra automáticamente
                caps_v2 = CapacidadesBinario(
                    sha256_binario="sha_bin_v2_nuevo",
                    version_build="b14000",
                    ruta_binario="llama-server",
                    soporta_poll=True,
                    soporta_load_mode=True,
                )
                p3 = calibrar_perfil_hardware_llama(
                    hw=hw,
                    capacidades=caps_v2,
                    gestor_cache=cache,
                    ejecutar_bench=_bench_fake,
                    notificar=lambda _m, _p: None,
                    presupuesto_agotado=lambda: False,
                    equipo_modesto=True,
                )
                self.assertEqual(len(llamadas_bench), 4)
                self.assertEqual(p3.sha256_binario, "sha_bin_v2_nuevo")

    def test_exploracion_progresiva_corte_temprano_ngl_kv_nkvo_y_ctx(self) -> None:
        hw = SimpleNamespace(
            hash_hardware="hw_igpu_modesta",
            nucleos_fisicos=4,
            nucleos_logicos=8,
            ram_total_gb=12.0,
            gtt_disponible_gb=4.0,
            tiene_aceleracion_gpu=True,
            tipo_gpu_principal="Intel",
            gpus=(),
        )
        caps = CapacidadesBinario(
            sha256_binario="sha1",
            version_build="b13895",
            ruta_binario="llama-server",
            soporta_flash_attn=True,
            flash_attn_modo="enum_on_off_auto",
            soporta_poll=True,
            soporta_load_mode=True,
        )
        perfil_hw = calibrar_perfil_hardware_llama(
            hw=hw,
            capacidades=caps,
            gestor_cache=None,
            ejecutar_bench=None,
            notificar=lambda _m, _p: None,
            presupuesto_agotado=lambda: False,
        )
        perfil_barrido = GestorPerfilesTuning.obtener_perfil_barrido("estandar")
        perfil_barrido.ctx_escalones = [2048, 4096, 8192, 16384]
        poda_hw = {
            "ngl_lista": [0, 8, 16, 24],
            "ctx_escalones": [2048, 4096, 8192, 16384],
            "batch_sizes": [512, 1024],
            "ubatch_sizes": [512],
            "equipo_modesto": False,
        }
        calls: list[list[str]] = []

        def _bench_progresivo(args: list[str], timeout_s: int = 90) -> list[dict]:
            del timeout_s
            calls.append(list(args))
            # 1) Lote conjunto de ngl falla por OOM en ngl=24 -> fuerza fallback progresivo paso a paso
            if "-ngl" in args and "," in args[args.index("-ngl") + 1]:
                return []
            if "-d" in args:
                depth = int(args[args.index("-d") + 1])
                if depth <= 4000:
                    return [{"n_gpu_layers": 8, "n_threads": 4, "n_batch": 1024, "type_k": "q8_0", "type_v": "q8_0", "flash_attn": 1, "n_depth": depth, "n_gen": 24, "avg_ts": 19.5}]
                # 8192 cae por OOM -> debe cortar y jamás pedir 16384
                return []
            if "-nkvo" in args:
                return [{"n_gpu_layers": 8, "n_threads": 4, "n_batch": 512, "type_k": "q8_0", "type_v": "q8_0", "flash_attn": 1, "no_kv_offload": True, "n_gen": 24, "avg_ts": 22.0}]
            if "-b" in args and "," in args[args.index("-b") + 1]:
                return [
                    {"n_gpu_layers": 8, "n_threads": 4, "n_batch": 512, "type_k": "q8_0", "type_v": "q8_0", "flash_attn": 1, "n_gen": 24, "avg_ts": 22.0},
                    {"n_gpu_layers": 8, "n_threads": 4, "n_batch": 1024, "type_k": "q8_0", "type_v": "q8_0", "flash_attn": 1, "n_gen": 24, "avg_ts": 23.0, "n_prompt": 64},
                ]
            if "-ctk" in args and args[args.index("-ctk") + 1] == "q8_0":
                # Nunca debe llamarse KV cuantizada con FA=off
                self.assertEqual(args[args.index("-fa") + 1], "on")
                self.assertIn("-ctv", args)
                return [{"n_gpu_layers": 8, "n_threads": 4, "n_batch": 512, "type_k": "q8_0", "type_v": args[args.index("-ctv") + 1], "flash_attn": 1, "n_gen": 24, "avg_ts": 20.5}]
            if "-fa" in args and "," in args[args.index("-fa") + 1]:
                return [
                    {"n_gpu_layers": 8, "n_threads": 4, "n_batch": 512, "type_k": "f16", "type_v": "f16", "flash_attn": 0, "n_gen": 24, "avg_ts": 19.0},
                    {"n_gpu_layers": 8, "n_threads": 4, "n_batch": 512, "type_k": "f16", "type_v": "f16", "flash_attn": 1, "n_gen": 24, "avg_ts": 19.5},
                ]
            # Paso a paso ngl: 0 -> 12 tok/s, 8 -> 20 tok/s, 16 -> 14 tok/s (caída >15% => corta sin probar 24!)
            ngl_v = int(args[args.index("-ngl") + 1])
            vel_map = {0: 12.0, 8: 20.0, 16: 14.0, 24: 5.0}
            return [{"n_gpu_layers": ngl_v, "n_threads": 4, "n_batch": 512, "n_gen": 24, "avg_ts": vel_map[ngl_v]}]

        cands = explorar_modelo_progresivo_bench(
            hw=hw,
            capacidades=caps,
            perfil_hw=perfil_hw,
            perfil_barrido=perfil_barrido,
            poda_hw=poda_hw,
            tamano_gb=3.0,
            es_embedding=False,
            ejecutar_bench=_bench_progresivo,
            evaluar_fa_kv_fn=lambda _h, _t, _c: ([True, False], ["f16", "q8_0"], "iGPU justa"),
            notificar=lambda _m, _p: None,
            presupuesto_agotado=lambda: False,
        )
        self.assertIsNotNone(cands)
        self.assertEqual(cands[0]["ngl"], 8)
        self.assertEqual(cands[0]["kv"], "q8_0")
        self.assertTrue(cands[0]["flash_attn"])
        self.assertTrue(cands[0]["no_kv_offload"])
        self.assertEqual(cands[0]["ctx_size"], 4096)
        # Verificamos corte temprano: nunca llegó a probar ngl=24 ni ctx=16384 (-d 16128)
        self.assertFalse(any("-ngl" in c and c[c.index("-ngl") + 1] == "24" for c in calls))
        self.assertFalse(any("-d" in c and int(c[c.index("-d") + 1]) > 10000 for c in calls))

    def test_fast_path_conserva_spec_sobre_ctx_y_restaura_load_mode(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            modelo = base / "qwen2.5-3b-q4.gguf"
            modelo.write_bytes(b"GGUF" + b"\x00" * 1024)
            fake_bench = base / "llama-bench.exe"
            fake_bench.write_bytes(b"MZ")
            cache = GestorCache(base / "fast_spec.db")
            caps = CapacidadesBinario(
                sha256_binario="sha_fast_spec",
                version_build="b13895",
                ruta_binario="llama-server",
                soporta_llama_bench=True,
                ruta_llama_bench=str(fake_bench),
                soporta_spec_ngram=True,
                variantes_spec_ngram=["ngram-simple"],
                soporta_poll=True,
                soporta_load_mode=True,
            )
            buscador = BuscadorAfinamientoEtapas(
                modelo_path=modelo,
                modelo_id="qwen2.5-3b-chat-q4",
                capacidades=caps,
                perfil_barrido=GestorPerfilesTuning.obtener_perfil_barrido("rapido"),
                gestor_cache=cache,
            )

            def _fake_bench(args: list[str], timeout_s: int = 120) -> list[dict]:
                del timeout_s
                if "--poll" in args:
                    return [{"n_gpu_layers": 0, "n_threads": 4, "poll": 0, "n_gen": 24, "avg_ts": 15.0}]
                if "-lm" in args:
                    return [{"n_gpu_layers": 0, "n_threads": 4, "load_mode": "none", "n_gen": 24, "avg_ts": 15.5}]
                return [
                    {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 512, "type_k": "f16", "type_v": "f16", "flash_attn": 0, "n_prompt": 64, "n_gen": 0, "avg_ts": 160.0},
                    {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 512, "type_k": "f16", "type_v": "f16", "flash_attn": 0, "n_prompt": 0, "n_gen": 24, "avg_ts": 16.0},
                ]

            spec_ctx_visto: list[int] = []

            def _fake_probar(etapa, n_gpu_layers, threads, batch_size, ubatch_size, kv_cache_tipo, flash_attn, ctx_size, sesion_id, **kw):
                del sesion_id
                if etapa == "etapa_bench_spec":
                    spec_ctx_visto.append(ctx_size)
                sc = 22.0 if kw.get("spec_type") == "ngram-simple" else 20.0
                res = ResultadoIntentoConfig(
                    hash_config=f"h_{etapa}_{ctx_size}",
                    etapa=etapa,
                    args={
                        "n_gpu_layers": n_gpu_layers,
                        "threads": threads,
                        "batch_size": batch_size,
                        "ubatch_size": ubatch_size,
                        "kv_cache_tipo": kv_cache_tipo,
                        "kv_cache_type_v": kw.get("kv_cache_tipo_v") or kv_cache_tipo,
                        "flash_attn": flash_attn,
                        "ctx_size": ctx_size,
                        "spec_type": kw.get("spec_type"),
                        "poll": kw.get("poll"),
                        "load_mode": kw.get("load_mode"),
                    },
                    estado="ok",
                    score=sc,
                    ejecuciones_crudo=[{"escenario": "tg_64", "exito": 1, "tg_tok_s": 16.0, "pp_tok_s": 160.0, "ttft_ms": 180.0, "calidad_pct": 100.0}, {"escenario": "calidad_json", "exito": 1, "calidad_pct": 95.0, "puerta_calidad_ok": True}],
                )
                if buscador.mejor_resultado is None or sc > buscador.mejor_score_global:
                    buscador.mejor_resultado = res
                    buscador.mejor_score_global = sc
                return res

            buscador._ejecutar_llama_bench_json = _fake_bench
            buscador.probar_configuracion = _fake_probar
            with mock.patch("guarida_manager.tuning.perfil_hardware_motor.DIRECTORIO_RAIZ_GUARIDA", base):
                gan = buscador.ejecutar_barrido_completo()
            self.assertIsNotNone(gan)
            self.assertEqual(spec_ctx_visto, [4096])
            self.assertEqual(gan.args["ctx_size"], 4096)
            self.assertEqual(gan.args["spec_type"], "ngram-simple")
            self.assertEqual(gan.args["load_mode"], "none")

            # Comprobar persistencia completa en configuraciones_optimas (incluido precision_pct y load_mode)
            with cache.sesion() as conn:
                row = dict(conn.execute("SELECT * FROM configuraciones_optimas WHERE modelo_id = 'qwen2.5-3b-chat-q4'").fetchone())
            self.assertEqual(row["ctx_size"], 4096)
            self.assertEqual(row["precision_pct"], 95.0)
            extra = json.loads(row["extra_args_json"])
            self.assertEqual(extra["spec_type"], "ngram-simple")
            self.assertEqual(extra["load_mode"], "none")
            parsed = LlamaServerConfig._parsear_extra_args_optima(row)
            self.assertEqual(parsed["load_mode"], "none")
            self.assertEqual(parsed["spec_type"], "ngram-simple")

    def test_multimotor_perfil_hw_y_poda_progresiva_tras_fallo(self) -> None:
        # 1. En equipo modesto (8GB) se podan escalones pesados (768px / 1280px) y si perfil HW fija CPU se omite GPU
        plan_modesto = generar_plan_barrido_hardware(
            "stable-diffusion-cpp",
            nucleos_cpu=4,
            ram_total_gb=8.0,
            vram_gb=2.0,
            tamano_gb=1.8,
            tiene_gpu=True,
            perfil_hw={"backend_ganador": "cpu", "threads_optimos": 4},
        )
        self.assertTrue(all(c["backend"] == "cpu" for c in plan_modesto))
        self.assertFalse(any(c.get("width", 0) >= 768 for c in plan_modesto))

        # 2. En ejecutor_multimotor, si gpu_rapida_512 falla, gpu_calidad_768 se omite por poda automáticamente
        with tempfile.TemporaryDirectory() as td:
            raiz = Path(td)
            dir_sd = raiz / "stable-diffusion-cpp"
            dir_sd.mkdir()
            (dir_sd / ("sd-cli.exe" if Path("C:/").exists() else "sd-cli")).write_bytes(b"FAKE")
            modelo = raiz / "sd_demo.gguf"
            modelo.write_bytes(b"GGUF" + b"\x00" * 512)
            datos_dir = raiz / "datos"
            datos_dir.mkdir()
            hw_fake = SimpleNamespace(
                nucleos_fisicos=8,
                ram_total_gb=32.0,
                gtt_disponible_gb=8.0,
                tiene_aceleracion_gpu=True,
                hash_hardware="hw_sd_poda",
            )
            invocaciones: list[list[str]] = []

            def _runner_falla_gpu(cmd: list[str], *, cwd: Path, timeout_s: float = 180.0):
                del cwd, timeout_s
                if "--help" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, "sd-cli 1.5\n -m -p -W -H --steps -o\n", "")
                invocaciones.append(list(cmd))
                # Fallar GPU 512 (primer candidato: threads=4), aprobar CPU 512 (threads=8)
                t_val = int(cmd[cmd.index("-t") + 1])
                if t_val == 4:
                    return subprocess.CompletedProcess(cmd, 1, "", "Vulkan OOM")
                out_path = Path(cmd[cmd.index("-o") + 1])
                png_bytes, _ = generar_png_cuadrantes_seed(101, width=512, height=512)
                out_path.write_bytes(png_bytes)
                return subprocess.CompletedProcess(cmd, 0, "ok", "")

            res = ejecutar_barrido_motor(
                "stable-diffusion-cpp",
                "sd_demo",
                modelo,
                hw=hw_fake,
                directorio_datos=datos_dir,
                ejecutor_cmd=_runner_falla_gpu,
                raices_busqueda=(raiz,),
            )
            self.assertTrue(res.exito)
            self.assertEqual(res.config_optima["backend"], "cpu")
            # gpu_calidad_768 debió quedar podada tras el OOM de gpu_rapida_512 (nunca se lanzó -W 768)
            self.assertFalse(any("768" in c for c in invocaciones))
            meds = res.metricas["mediciones"]
            podada = [m for m in meds if m.get("etapa") == "gpu_calidad_768" and m.get("omitido_por_poda")]
            self.assertEqual(len(podada), 1)

    def test_fases_canonicas_y_explicaciones_ui_coherentes(self) -> None:
        # Paso real extraído desde etiqueta [FASE X/6] incluso cuando el progreso es 0.80 o 0.92
        msg_spec = formatear_mensaje_fase(6, "Probando etapa_bench_spec: ngl=99, hilos=4, kv=q8_0, ctx=4096")
        self.assertEqual(extraer_paso_desde_mensaje(msg_spec, 0.80, total_pasos=6), 6)
        msg_ctx = formatear_mensaje_fase(5, "Probando etapa_6_ctx: ngl=99, ctx=4096")
        self.assertEqual(extraer_paso_desde_mensaje(msg_ctx, 0.92, total_pasos=6), 5)

        # Verificar explicarParametroPaso en JS real via node
        js_code = (
            "const fs=require('fs');const vm=require('vm');"
            "const ctx={window:{}};vm.createContext(ctx);"
            "vm.runInContext(fs.readFileSync('src/guarida_manager/web/static/js/calibracion_vista.js','utf8'),ctx);"
            "const v=ctx.window.GuarIdACalibracionVista.crear({esc:x=>x,FASES_AFINAMIENTO_INFO:[],state:{}});"
            "const outs=["
            "v.explicarParametroPaso('[FASE 1/6 · HW/Motor] Perfil permanente: ngl=0'),"
            "v.explicarParametroPaso('[FASE 2/6 · GPU (ngl)] Probando ngl=99'),"
            "v.explicarParametroPaso('[FASE 3/6 · KV/FA] Probando ngl=99, kv=q8_0, fa=True'),"
            "v.explicarParametroPaso('[FASE 4/6 · Batch] Probando batch=1024, ngl=99'),"
            "v.explicarParametroPaso('[FASE 5/6 · Contexto] Probando etapa_6_ctx: ngl=99, ctx=4096'),"
            "v.explicarParametroPaso('[FASE 6/6 · Flags/Valid.] Probando etapa_bench_spec: ngl=99, ctx=4096')"
            "];"
            "console.log(JSON.stringify(outs));"
        )
        proc = subprocess.run(["node", "-e", js_code], capture_output=True, text=True, timeout=15, check=True)
        outs = json.loads(proc.stdout.strip())
        self.assertIn("perfil permanente", outs[0].lower())
        self.assertIn("capas del modelo", outs[1].lower())
        self.assertIn("flashattention", outs[2].lower())
        self.assertIn("lote", outs[3].lower())
        self.assertIn("contexto", outs[4].lower())
        self.assertIn("validación real", outs[5].lower())
        self.assertNotIn("capas del modelo", outs[5].lower())


if __name__ == "__main__":
    unittest.main()
