# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from guarida_manager.cache import GestorCache
from guarida_manager.engine.server import LlamaServerConfig
from guarida_manager.tuning.bateria import (
    calcular_estadisticas_serie,
    calcular_intervalo_confianza_bootstrap,
)
from guarida_manager.tuning.capacidades import (
    CapacidadesBinario,
    DescubridorCapacidades,
    InfoFlag,
)
from guarida_manager.tuning.ejecutor import EjecutorIntentoLlama
from guarida_manager.tuning.perfiles import (
    GestorPerfilesTuning,
    PerfilBarrido,
    PerfilBateria,
    calcular_hash_canonico_dict,
)
from guarida_manager.tuning.scoring import EvaluadorScoring

MOCK_HELP_ANTIGUO = """
usage: llama-server [options]

options:
  -h, --help            show this help message and exit
  -m, --model FNAME     model path
  -c, --ctx-size N      size of the prompt context (default: 4096)
  -b, --batch-size N    batch size for prompt processing (default: 512)
  -ub, --ubatch-size N  physical batch size for prompt processing (default: 512)
  -ngl, --n-gpu-layers N  number of layers to store in VRAM
  -t, --threads N       number of threads to use during generation (default: 4)
  -fa, --flash-attn     enable Flash Attention
  --cache-type-k TYPE   KV cache data type for K (default: f16)
  --cache-type-v TYPE   KV cache data type for V (default: f16)
  --mlock               force system to keep model in RAM
  --no-mmap             do not memory-map model
"""

MOCK_HELP_NUEVO = """
usage: llama-server [options]

options:
  -fa, --flash-attn {on,off,auto}  set Flash Attention mode
  -ub, --ubatch-size N             physical batch size (default: 512)
  -tb, --threads-batch N           threads for batch processing
  --list-devices                   list available compute devices
"""


class TestTuningCapacidades(unittest.TestCase):
    def test_parsear_ayuda_antiguo(self):
        flags = DescubridorCapacidades.parsear_ayuda(MOCK_HELP_ANTIGUO)
        self.assertIn("-fa", flags)
        self.assertIn("--flash-attn", flags)
        self.assertIn("-ngl", flags)
        self.assertIn("-ub", flags)
        self.assertIn("--cache-type-k", flags)

    def test_parsear_ayuda_nuevo_flash_attn_enum(self):
        flags = DescubridorCapacidades.parsear_ayuda(MOCK_HELP_NUEVO)
        self.assertIn("--flash-attn", flags)
        self.assertIn("-tb", flags)

    def test_reglas_compatibilidad(self):
        caps = CapacidadesBinario(
            sha256_binario="dummy_sha",
            version_build="b12017",
            ruta_binario="/fake/bin",
            soporta_flash_attn=True,
            soporta_ubatch=True,
        )

        # 1. ubatch > batch debe ser inválido
        valido, err = DescubridorCapacidades.validar_compatibilidad_config(
            {"batch_size": 256, "ubatch_size": 512}, caps
        )
        self.assertFalse(valido)
        self.assertIn("ubatch", err)

        # 2. KV q4_0 sin flash-attn debe ser inválido
        valido, err = DescubridorCapacidades.validar_compatibilidad_config(
            {"batch_size": 512, "ubatch_size": 512, "kv_cache_tipo_v": "q4_0", "flash_attn": False}, caps
        )
        self.assertFalse(valido)
        self.assertIn("requiere flash attention", err)

        # 3. Configuración válida
        valido, err = DescubridorCapacidades.validar_compatibilidad_config(
            {"batch_size": 512, "ubatch_size": 256, "kv_cache_tipo_v": "q4_0", "flash_attn": True}, caps
        )
        self.assertTrue(valido)


class TestTuningEstadisticaYScoring(unittest.TestCase):
    def test_bootstrap_e_intervalos(self):
        valores = [20.0, 21.0, 19.5, 20.5, 20.2]
        inf, sup = calcular_intervalo_confianza_bootstrap(valores, n_bootstrap=500)
        self.assertGreaterEqual(sup, inf)
        self.assertGreater(inf, 18.0)
        self.assertLess(sup, 23.0)

    def test_estadisticas_serie(self):
        valores = [10.0, 10.0, 10.0, 10.0]
        stats = calcular_estadisticas_serie(valores)
        self.assertEqual(stats["mediana"], 10.0)
        self.assertEqual(stats["cv_pct"], 0.0)

    def test_scoring_objetivos(self):
        ejecs = [
            {"es_calentamiento": False, "exito": 1, "tg_tok_s": 25.0, "pp_tok_s": 150.0, "ttft_ms": 200.0, "calidad_pct": 100.0},
            {"es_calentamiento": False, "exito": 1, "tg_tok_s": 24.5, "pp_tok_s": 145.0, "ttft_ms": 210.0, "calidad_pct": 100.0},
        ]
        score_chat = EvaluadorScoring.calcular_score(ejecs, memoria_mb=2048, ctx_size=4096, objetivo="chat")
        score_batch = EvaluadorScoring.calcular_score(ejecs, memoria_mb=2048, ctx_size=4096, objetivo="batch")
        self.assertGreater(score_chat, 0.0)
        self.assertGreater(score_batch, 0.0)

    def test_frente_pareto(self):
        c1 = {"estado": "ok", "metricas": {"tg_mediana": 30.0}, "mem_total_mb": 4000}
        c2 = {"estado": "ok", "metricas": {"tg_mediana": 20.0}, "mem_total_mb": 5000}  # dominada por c1
        c3 = {"estado": "ok", "metricas": {"tg_mediana": 15.0}, "mem_total_mb": 2000}  # pareto óptima en memoria
        pareto = EvaluadorScoring.calcular_frente_pareto([c1, c2, c3])
        self.assertIn(c1, pareto)
        self.assertIn(c3, pareto)
        self.assertNotIn(c2, pareto)


class TestTuningPersistenciaYPerfiles(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_tuning.db"
        self.cache = GestorCache(ruta_base_datos=self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_migracion_idempotente_tablas_tuning(self):
        with self.cache.sesion() as conn:
            # Comprobar que las nuevas tablas existen
            tables = [
                r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table';"
                ).fetchall()
            ]
            self.assertIn("capacidades_binario", tables)
            self.assertIn("bench_sesiones", tables)
            self.assertIn("bench_configs", tables)
            self.assertIn("bench_ejecuciones", tables)

            # Comprobar columnas añadidas a configuraciones_optimas
            cols = [r[1] for r in conn.execute("PRAGMA table_info(configuraciones_optimas);").fetchall()]
            self.assertIn("threads", cols)
            self.assertIn("ubatch_size", cols)
            self.assertIn("flash_attn", cols)

    def test_perfiles_hash_canonico(self):
        p1 = GestorPerfilesTuning.obtener_perfil_barrido("estandar")
        h1 = p1.hash_sha256
        self.assertTrue(len(h1) == 64)

        # Mismo contenido debe dar el mismo hash
        p2 = GestorPerfilesTuning.obtener_perfil_barrido("estandar")
        self.assertEqual(h1, p2.hash_sha256)

        # Modificación debe variar el hash
        p2.presupuesto_minutos = 999.0
        self.assertNotEqual(h1, p2.hash_sha256)


class TestTuningSeguridadArgs(unittest.TestCase):
    def test_llama_server_config_seguridad(self):
        cfg = LlamaServerConfig(
            modelo_path=Path("dummy.gguf"),
            extra_args=["--flash-attn", "-ub=256", "-tb=4"],
        )
        cmd = cfg.construir_comando()
        self.assertTrue("-fa" in cmd or "--flash-attn" in cmd)

        # Flag peligroso / no autorizado debe disparar ValueError
        cfg_insegura = LlamaServerConfig(
            modelo_path=Path("dummy.gguf"),
            extra_args=["--unauthorized-flag"],
        )
        with self.assertRaises(ValueError):
            cfg_insegura.construir_comando()


class TestLogger(unittest.TestCase):
    def test_logger_escritura_y_lectura(self):
        from guarida_manager.logger import inicializar_logging, obtener_ultimas_lineas_log
        with tempfile.TemporaryDirectory() as td:
            ruta_log = Path(td) / "test.log"
            log = inicializar_logging(
                ruta_log=ruta_log,
                capturar_excepciones_globales=False,
                forzar_reconfiguracion=True,
            )
            log.info("Mensaje de prueba para logger de GuarIdA")
            for h in log.handlers:
                h.flush()
            lineas = obtener_ultimas_lineas_log(n_lineas=5, ruta_log=ruta_log)
            self.assertTrue(any("Mensaje de prueba" in l for l in lineas))
            for h in list(log.handlers):
                h.close()
            log.handlers.clear()


class TestTelemetria(unittest.TestCase):
    def test_captura_telemetria_y_formato(self):
        from guarida_manager.telemetry import MonitorTelemetriaHardware
        metricas = MonitorTelemetriaHardware.capturar_metricas()
        self.assertGreaterEqual(metricas.cpu_pct, 0.0)
        self.assertGreater(metricas.ram_total_gb, 0.0)
        cadena = MonitorTelemetriaHardware.formatear_linea_telemetria()
        self.assertIn("[TELEMETRÍA]", cadena)
        self.assertIn("CPU:", cadena)
        self.assertIn("RAM:", cadena)


class TestTuningLote2ADR0014(unittest.TestCase):
    def test_deteccion_isa_cpu_no_altera_hash_hardware(self):
        from guarida_manager.hardware import calcular_hash_hardware, obtener_informacion_hardware
        from guarida_manager.hardware_detectors import detectar_extensiones_isa_cpu

        exts = detectar_extensiones_isa_cpu()
        self.assertIsInstance(exts, tuple)
        hw = obtener_informacion_hardware()
        self.assertEqual(
            hw.hash_hardware,
            calcular_hash_hardware(hw.modelo_cpu, hw.ram_total_bytes, hw.nombre_gpu_principal),
        )

    def test_capacidades_b12823_y_desde_dict_retrocompatible(self):
        ayuda_b12823 = (
            "-fa, --flash-attn {on,off,auto}  set Flash Attention\n"
            "--spec-type none,ngram-mod       speculative type\n"
            "--slot-save-path PATH             path to save slot\n"
            "-lm, --load-mode MODE             load mode\n"
            "-cmoe, --cpu-moe                  keep MoE in CPU\n"
        )
        with tempfile.TemporaryDirectory() as td:
            ruta_bin = Path(td) / "llama-server.exe"
            ruta_bin.write_bytes(b"fake_bin_b12823")
            cache = GestorCache(Path(td) / "caps.db")
            proc_ver = MagicMock(stdout="version: 12823 (3ab385146)", stderr="")
            proc_help = MagicMock(stdout=ayuda_b12823, stderr="")
            proc_dev = MagicMock(stdout="Available devices:\n  Vulkan0: Intel Iris Xe\n", stderr="")
            with patch("guarida_manager.tuning.capacidades.subprocess.run", side_effect=[proc_ver, proc_help, proc_dev]):
                caps = DescubridorCapacidades.descubrir(ruta_bin, gestor_cache=cache, forzar_redescubrimiento=True)

            self.assertTrue(caps.soporta_spec_ngram)
            self.assertTrue(caps.soporta_slot_save)
            self.assertTrue(caps.soporta_load_mode)
            self.assertTrue(caps.soporta_moe_offload)

            caps_legacy = CapacidadesBinario.desde_dict(
                {"sha256_binario": "abc", "version_build": "b12017", "ruta_binario": "x"}
            )
            self.assertFalse(caps_legacy.soporta_spec_ngram)

    def test_auditoria_think_t20_y_puerta_calidad_t13(self):
        from guarida_manager.tuning.bateria import BateriaEstresLlama, analizar_razonamiento_think

        info_cerrado = analizar_razonamiento_think("<think>razonamiento largo</think>\n{\"estado\": \"ok\"}")
        self.assertTrue(info_cerrado["tiene_think"])
        self.assertFalse(info_cerrado["think_sin_cerrar"])
        self.assertIn("estado", info_cerrado["texto_limpio"])

        info_abierto = analizar_razonamiento_think("<think>bucle infinito sin cierre")
        self.assertTrue(info_abierto["think_sin_cerrar"])

        # Puerta T13 debe devolver 0.0 si calidad falla aunque TG sea alto
        score_roto = EvaluadorScoring.calcular_score(
            [
                {"es_calentamiento": False, "exito": 1, "tg_tok_s": 80.0, "pp_tok_s": 200.0, "ttft_ms": 100.0},
                {"es_calentamiento": False, "escenario": "calidad_json", "exito": 0, "puerta_calidad_ok": False},
            ],
            memoria_mb=2048,
            ctx_size=4096,
        )
        self.assertEqual(score_roto, 0.0)

        # Penalización T20 por inflación <think>
        base_ok = [{"es_calentamiento": False, "exito": 1, "tg_tok_s": 20.0, "pp_tok_s": 100.0, "ttft_ms": 300.0, "ratio_think": 0.1}]
        inflado = [{"es_calentamiento": False, "exito": 1, "tg_tok_s": 20.0, "pp_tok_s": 100.0, "ttft_ms": 300.0, "ratio_think": 0.85}]
        self.assertGreater(
            EvaluadorScoring.calcular_score(base_ok, 2048, 4096),
            EvaluadorScoring.calcular_score(inflado, 2048, 4096),
        )

        # Escenarios G (edicion_codigo) y F (agente_multiturno)
        mock_cli = MagicMock()
        mock_cli.completar_texto.return_value = {
            "content": "```python\ndef dividir(a: float, b: float) -> float:\n    if b == 0:\n        raise ZeroDivisionError('b=0')\n    return a / b\n```",
            "timings": {"predicted_per_second": 42.0, "prompt_per_second": 120.0, "prompt_ms": 150.0, "predicted_n": 30},
        }
        mock_cli.completar_chat.return_value = {
            "choices": [{"message": {"role": "assistant", "content": "Un adaptador envuelve una interfaz."}}],
            "timings": {"cache_n": 64, "prompt_n": 16, "predicted_n": 12, "predicted_per_second": 15.0, "prompt_ms": 80.0},
        }
        perfil = GestorPerfilesTuning.obtener_perfil_bateria("rapida")
        bat = BateriaEstresLlama(mock_cli, perfil=perfil)
        res_g = bat.ejecutar_escenario_edicion_codigo()
        self.assertTrue(res_g[0]["puerta_calidad_ok"])
        self.assertEqual(res_g[0]["escenario"], "edicion_codigo")
        res_f = bat.ejecutar_escenario_multiturno()
        self.assertEqual(res_f[0]["escenario"], "agente_multiturno")
        self.assertGreater(res_f[0]["cache_hit_ratio"], 0.7)

    def test_buscador_estrategia_fa_kv_igpu_holgura_vs_justa(self):
        from guarida_manager.tuning.buscador import BuscadorAfinamientoEtapas

        caps = CapacidadesBinario(
            sha256_binario="x", version_build="b12823", ruta_binario="llama-server", soporta_flash_attn=True
        )
        with tempfile.TemporaryDirectory() as td:
            cache = GestorCache(Path(td) / "b.db")
            buscador = BuscadorAfinamientoEtapas(Path("m.gguf"), "qwen3-4b", caps, gestor_cache=cache)

            hw_igpu = MagicMock(tipo_gpu_principal="Intel", tiene_aceleracion_gpu=True, gtt_disponible_gb=15.8, gpus=())
            fa_holgura, kv_holgura, _ = buscador.evaluar_estrategia_fa_kv(hw_igpu, tamano_modelo_gb=2.4, ctx_objetivo=4096)
            self.assertEqual(fa_holgura, [False, True])
            self.assertEqual(kv_holgura, ["f16", "q8_0"])

            fa_justa, kv_justa, _ = buscador.evaluar_estrategia_fa_kv(hw_igpu, tamano_modelo_gb=12.5, ctx_objetivo=4096)
            self.assertEqual(fa_justa, [True, False])
            self.assertEqual(kv_justa, ["f16", "q8_0"])

            hw_ded = MagicMock(
                tipo_gpu_principal="NVIDIA",
                tiene_aceleracion_gpu=True,
                gtt_disponible_gb=12.0,
                gpus=(MagicMock(vram_dedicada_gb=12.0),),
            )
            fa_ded, kv_ded, _ = buscador.evaluar_estrategia_fa_kv(hw_ded, tamano_modelo_gb=4.0, ctx_objetivo=4096)
            self.assertEqual(fa_ded, [True, False])
            self.assertIn("q4_0", kv_ded)

    def test_moe_t10_y_borrador_t7_opt_in(self):
        from guarida_manager.tuning.buscador import BuscadorAfinamientoEtapas, es_modelo_moe

        self.assertTrue(es_modelo_moe("Qwen3-30B-A3B-Q4_K_M"))
        self.assertFalse(es_modelo_moe("Qwen3-4B-Q4_K_M"))

        caps = CapacidadesBinario(
            sha256_binario="x",
            version_build="b12823",
            ruta_binario="llama-server",
            soporta_moe_offload=True,
            flags_soportados={"--moe-cache-mib": {"flag": "--moe-cache-mib"}},
        )
        with tempfile.TemporaryDirectory() as td:
            cache = GestorCache(Path(td) / "moe.db")
            buscador = BuscadorAfinamientoEtapas(Path("qwen3-30b-a3b.gguf"), "qwen3-30b-a3b", caps, gestor_cache=cache)
            hw_igpu = MagicMock(tipo_gpu_principal="Intel", tiene_aceleracion_gpu=True, gtt_disponible_gb=15.8, gpus=())

            moe = buscador.evaluar_estrategia_moe(hw_igpu, tamano_modelo_gb=17.7)
            self.assertTrue(moe["usar_moe_offload"])
            self.assertTrue(moe["cpu_moe"])
            self.assertGreater(moe["moe_cache_mib"], 0)

            ok_igpu, _ = BuscadorAfinamientoEtapas.evaluar_viabilidad_borrador(hw_igpu, 2.4, 0.5)
            self.assertFalse(ok_igpu)

            hw_ded_12 = MagicMock(
                tipo_gpu_principal="NVIDIA",
                tiene_aceleracion_gpu=True,
                gpus=(MagicMock(vram_dedicada_gb=12.0),),
            )
            ok_ded, _ = BuscadorAfinamientoEtapas.evaluar_viabilidad_borrador(hw_ded_12, 4.5, 0.6)
            self.assertTrue(ok_ded)
            ok_sin_holgura, _ = BuscadorAfinamientoEtapas.evaluar_viabilidad_borrador(hw_ded_12, 10.5, 0.6)
            self.assertFalse(ok_sin_holgura)


class TestAfinamientoUniversalYExplicacionUsuario(unittest.TestCase):
    def test_capacidades_detecta_poll_cache_ram_reasoning_y_variantes_ngram(self):
        from guarida_manager.tuning.capacidades import DescubridorCapacidades

        ayuda = (
            "-cram, --cache-ram N\n"
            "--poll N\n"
            "-rea, --reasoning [on|off|auto]\n"
            "--spec-type none,ngram-simple,ngram-map-k4v,ngram-mod\n"
        )
        with tempfile.TemporaryDirectory() as td:
            bin_fake = Path(td) / "llama-server.exe"
            bin_fake.write_bytes(b"fake")
            cache = GestorCache(Path(td) / "caps.db")
            with patch("subprocess.run") as mock_run:
                mock_run.return_value = MagicMock(stdout=ayuda, stderr="")
                caps = DescubridorCapacidades.descubrir(bin_fake, gestor_cache=cache, forzar_redescubrimiento=True)
            self.assertTrue(caps.soporta_poll)
            self.assertTrue(caps.soporta_cache_ram)
            self.assertTrue(caps.soporta_reasoning)
            self.assertIn("ngram-simple", caps.variantes_spec_ngram)
            self.assertIn("ngram-map-k4v", caps.variantes_spec_ngram)

    def test_explicacion_sencilla_usuario_no_avanzado_y_export_markdown(self):
        import json
        from guarida_manager.tuning.informes import GeneradorInformesTuning

        with tempfile.TemporaryDirectory() as td:
            cache = GestorCache(Path(td) / "inf.db")
            with cache.sesion() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, ?, ?);",
                    ("qwen3-4b", "local", "qwen3-4b.gguf", "qwen3-4b.gguf", "disponible"),
                )
                conn.execute(
                    """
                    INSERT INTO bench_sesiones (
                        id, modelo_id, sha256_modelo, hash_hardware, sha256_binario,
                        version_build, hash_perfil_barrido, hash_perfil_bateria,
                        objetivo, estado, inicio
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    ("ses_demo_1", "qwen3-4b", "sha_m", "hw_1234", "sha_b", "b12823", "hb", "hbat", "equilibrado", "completada", "2026-11-29"),
                )
                args_base = {"n_gpu_layers": 0, "ctx_size": 2048, "batch_size": 512, "ubatch_size": 512, "kv_cache_tipo": "f16", "spec_type": "none", "poll": 50}
                args_win = {"n_gpu_layers": 33, "ctx_size": 4096, "batch_size": 2048, "ubatch_size": 512, "kv_cache_tipo": "q8_0", "kv_cache_tipo_v": "q8_0", "flash_attn": True, "spec_type": "ngram-simple", "poll": 0, "cache_ram_mib": 1024, "reasoning_mode": "off"}
                conn.execute(
                    "INSERT INTO bench_configs (id, sesion_id, hash_config, args_json, etapa, estado, ram_pico_mb, vram_pico_mb, score) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    ("cfg_base", "ses_demo_1", "h1", json.dumps(args_base), "etapa_0_baseline", "ok", 3500.0, 0.0, 40.0),
                )
                conn.execute(
                    "INSERT INTO bench_configs (id, sesion_id, hash_config, args_json, etapa, estado, ram_pico_mb, vram_pico_mb, score) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    ("cfg_win", "ses_demo_1", "h2", json.dumps(args_win), "etapa_6_ctx", "ok", 3800.0, 0.0, 92.5),
                )
                conn.execute(
                    "INSERT INTO bench_ejecuciones (config_id, escenario, rep, es_calentamiento, prompt_n, predicted_n, pp_tok_s, tg_tok_s, ttft_ms, latencia_total_ms, exito, calidad_pct) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    ("cfg_base", "pp", 1, 0, 512, 64, 45.0, 5.5, 4000.0, 15000.0, 1, 100.0),
                )
                conn.execute(
                    "INSERT INTO bench_ejecuciones (config_id, escenario, rep, es_calentamiento, prompt_n, predicted_n, pp_tok_s, tg_tok_s, ttft_ms, latencia_total_ms, exito, calidad_pct) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    ("cfg_win", "pp", 1, 0, 512, 64, 115.0, 14.0, 1200.0, 5500.0, 1, 100.0),
                )

            gen = GeneradorInformesTuning(gestor_cache=cache, dir_salida=Path(td))
            hw = MagicMock(modelo_cpu="Intel <Core> i5", ram_total_gb=32.0, nombre_gpu_principal="Iris Xe")
            texto = gen.formatear_explicacion_sencilla("ses_demo_1", hw=hw)
            self.assertIn("TU CONFIGURACIÓN IDEAL EN ESTE ORDENADOR", texto)
            self.assertIn("palabras/s", texto)
            self.assertIn("Acelerador inteligente de código (ngram-simple)", texto)
            self.assertIn("Memoria rápida entre proyectos (1024 MB)", texto)
            ruta_md = gen.exportar_explicacion_markdown("ses_demo_1", hw=hw)
            self.assertTrue(ruta_md.is_file())
            ruta_html = gen.exportar_explicacion_html("ses_demo_1", hw=hw)
            self.assertTrue(ruta_html.is_file())
            contenido_html = ruta_html.read_text(encoding="utf-8")
            self.assertIn("Tu configuración ideal en este ordenador", contenido_html)
            self.assertIn("Imprimir / Guardar PDF", contenido_html)
            self.assertIn("Intel &lt;Core&gt; i5", contenido_html)

    def test_obtener_perfil_bateria_normaliza_masculino_rapido_y_exhaustivo(self):
        from guarida_manager.tuning.perfiles import GestorPerfilesTuning

        self.assertEqual(GestorPerfilesTuning.obtener_perfil_bateria("rapido").nombre, "rapida")
        self.assertEqual(GestorPerfilesTuning.obtener_perfil_bateria("exhaustivo").nombre, "exhaustiva")

    def test_precision_graduada_factual_y_scoring_sin_dilucion(self):
        from guarida_manager.tuning.bateria import BateriaEstresLlama
        from guarida_manager.tuning.perfiles import PerfilBateria

        perfil = PerfilBateria(
            nombre="test_prec",
            descripcion="Test precisión",
            repeticiones_min=1,
            repeticiones_max=1,
            calentamientos_descartados=0,
            enfriamiento_segundos=0.0,
        )
        cli = MagicMock()
        # 1. JSON parcial (solo {"estado": "ok"} -> 55%)
        cli.completar_chat.return_value = {
            "choices": [{"message": {"role": "assistant", "content": '{"estado": "ok"}'}}],
            "timings": {"prompt_n": 20, "predicted_n": 8, "prompt_per_second": 40.0, "predicted_per_second": 10.0},
        }
        bat = BateriaEstresLlama(cli, perfil)
        res_json = bat.ejecutar_escenario_calidad()
        self.assertEqual(res_json[0]["calidad_pct"], 55.0)
        self.assertTrue(res_json[0]["puerta_calidad_ok"])

        # 2. Edición de código segura con tipos y ZeroDivisionError -> 100%
        cli.completar_texto.return_value = {
            "content": "```python\ndef dividir(a: float, b: float) -> float:\n    if b == 0:\n        raise ZeroDivisionError('b=0')\n    return a / b\n```",
            "timings": {"prompt_n": 30, "predicted_n": 25, "prompt_per_second": 50.0, "predicted_per_second": 12.0},
        }
        res_cod = bat.ejecutar_escenario_edicion_codigo()
        self.assertEqual(res_cod[0]["calidad_pct"], 100.0)
        self.assertTrue(res_cod[0]["puerta_calidad_ok"])

        # 3. Factual: acierto total (100%) vs alucinación (75%)
        cli.completar_chat.return_value = {
            "choices": [{"message": {"role": "assistant", "content": '{"puerto": 8443, "algoritmo": "BLAKE3", "reintentos": 5, "region_nube": "NO_CONSTA"}'}}],
            "timings": {"prompt_n": 64, "predicted_n": 24, "prompt_per_second": 50.0, "predicted_per_second": 12.0},
        }
        res_fact_ok = bat.ejecutar_escenario_precision_factual()
        self.assertEqual(res_fact_ok[0]["calidad_pct"], 100.0)

        cli.completar_chat.return_value = {
            "choices": [{"message": {"role": "assistant", "content": '{"puerto": 8443, "algoritmo": "BLAKE3", "reintentos": 5, "region_nube": "us-east-1"}'}}],
            "timings": {"prompt_n": 64, "predicted_n": 24, "prompt_per_second": 50.0, "predicted_per_second": 12.0},
        }
        res_fact_aluc = bat.ejecutar_escenario_precision_factual()
        self.assertEqual(res_fact_aluc[0]["calidad_pct"], 75.0)
        self.assertFalse(res_fact_aluc[0]["criterios_precision"]["sin_alucinacion"])

        # 4. Scoring sin diluir con escenarios pp/tg (100%)
        res_fact_ok[0]["ttft_ms"] = 200.0
        res_fact_aluc[0]["ttft_ms"] = 200.0
        ejecs_alta = [
            {"escenario": "pp_512", "es_calentamiento": False, "exito": 1, "pp_tok_s": 50.0, "tg_tok_s": 0.0, "ttft_ms": 500.0, "calidad_pct": 100.0},
            {"escenario": "tg_64", "es_calentamiento": False, "exito": 1, "pp_tok_s": 0.0, "tg_tok_s": 10.0, "ttft_ms": 200.0, "calidad_pct": 100.0},
            res_fact_ok[0],
        ]
        ejecs_baja = [
            {"escenario": "pp_512", "es_calentamiento": False, "exito": 1, "pp_tok_s": 50.0, "tg_tok_s": 0.0, "ttft_ms": 500.0, "calidad_pct": 100.0},
            {"escenario": "tg_64", "es_calentamiento": False, "exito": 1, "pp_tok_s": 0.0, "tg_tok_s": 10.0, "ttft_ms": 200.0, "calidad_pct": 100.0},
            res_fact_aluc[0],
        ]
        m_alta = EvaluadorScoring.extraer_metricas_resumen(ejecs_alta)
        m_baja = EvaluadorScoring.extraer_metricas_resumen(ejecs_baja)
        self.assertEqual(m_alta["precision_pct"], 100.0)
        self.assertEqual(m_baja["precision_pct"], 75.0)
        self.assertGreater(
            EvaluadorScoring.calcular_score(ejecs_alta, 2048, 4096, "precision"),
            EvaluadorScoring.calcular_score(ejecs_baja, 2048, 4096, "precision"),
        )

    def test_pareto_generico_y_analitica_global_con_svg(self):
        from guarida_manager.tuning.informes import GeneradorInformesTuning

        items = [
            {"id": "a", "estado": "ok", "precision_pct": 98.0, "tg_mediana": 12.0},
            {"id": "b", "estado": "ok", "precision_pct": 90.0, "tg_mediana": 10.0},  # dominada
            {"id": "c", "estado": "ok", "precision_pct": 85.0, "tg_mediana": 16.0},
        ]
        frente = EvaluadorScoring.calcular_frente_pareto_generico(
            items, "precision_pct", "tg_mediana", minimizar_x=False, maximizar_y=True
        )
        ids = {x["id"] for x in frente}
        self.assertEqual(ids, {"a", "c"})

        with tempfile.TemporaryDirectory() as td:
            cache = GestorCache(Path(td) / "analitica.db")
            with cache.sesion() as conn:
                conn.execute(
                    "INSERT INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, ?, ?);",
                    ("qwen3-4b", "local", "qwen3.gguf", "qwen3.gguf", "disponible"),
                )
                conn.execute(
                    """
                    INSERT INTO bench_sesiones (
                        id, modelo_id, sha256_modelo, hash_hardware, sha256_binario,
                        version_build, hash_perfil_barrido, hash_perfil_bateria,
                        objetivo, estado, inicio
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    ("ses_ana_1", "qwen3-4b", "sm", "hw", "sb", "b12823", "hb", "hbat", "equilibrado", "completada", "2026-11-29"),
                )
                conn.execute(
                    "INSERT INTO bench_configs (id, sesion_id, hash_config, args_json, etapa, estado, ram_pico_mb, vram_pico_mb, score, precision_pct) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    ("cfg_ana_1", "ses_ana_1", "h1", json.dumps({"n_gpu_layers": 99, "ctx_size": 4096, "kv_cache_tipo": "f16"}), "etapa_5_spec", "ok", 3200.0, 0.0, 7.25, 96.0),
                )
                conn.execute(
                    "INSERT INTO bench_ejecuciones (config_id, escenario, rep, es_calentamiento, prompt_n, predicted_n, pp_tok_s, tg_tok_s, ttft_ms, latencia_total_ms, exito, calidad_pct) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    ("cfg_ana_1", "precision_factual", 1, 0, 64, 32, 43.0, 9.9, 2850.0, 4500.0, 1, 96.0),
                )
            gen = GeneradorInformesTuning(gestor_cache=cache, dir_salida=Path(td))
            global_data = gen.obtener_analitica_global()
            self.assertEqual(len(global_data["configs"]), 1)
            self.assertEqual(global_data["configs"][0]["precision_pct"], 96.0)
            html_doc = gen.generar_html_informe_visual("ses_ana_1")
            self.assertIn("<svg", html_doc)
            self.assertIn("96.0%", html_doc)

    def test_pre_filtro_llama_bench_fast_path(self):
        from guarida_manager.tuning.buscador import BuscadorAfinamientoEtapas
        from guarida_manager.tuning.capacidades import CapacidadesBinario
        from guarida_manager.tuning.ejecutor import ResultadoIntentoConfig
        from guarida_manager.tuning.perfiles import GestorPerfilesTuning

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            modelo = base / "llama-3.2-3b-q4.gguf"
            modelo.write_bytes(b"GGUF" + b"\x00" * 1024)
            fake_bench = base / "llama-bench.exe"
            fake_bench.write_bytes(b"MZ")
            cache = GestorCache(base / "bench_fast.db")
            caps = CapacidadesBinario(
                sha256_binario="abc",
                version_build="b12823",
                ruta_binario="llama-server",
                soporta_llama_bench=True,
                ruta_llama_bench=str(fake_bench),
            )
            buscador = BuscadorAfinamientoEtapas(
                modelo_path=modelo,
                modelo_id="llama-3.2-3b-chat-q4",
                capacidades=caps,
                perfil_barrido=GestorPerfilesTuning.obtener_perfil_barrido("rapido"),
                gestor_cache=cache,
            )

            def fake_bench_json(args_extra, timeout_s=120):
                if "-ngl" in args_extra and "," in args_extra[args_extra.index("-ngl") + 1]:
                    return [
                        {"n_gpu_layers": 0, "n_threads": 4, "n_batch": 512, "type_k": "f16", "flash_attn": 0, "n_prompt": 64, "n_gen": 0, "avg_ts": 20.0},
                        {"n_gpu_layers": 0, "n_threads": 4, "n_batch": 512, "type_k": "f16", "flash_attn": 0, "n_prompt": 0, "n_gen": 24, "avg_ts": 14.0},
                        {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 512, "type_k": "f16", "flash_attn": 0, "n_prompt": 64, "n_gen": 0, "avg_ts": 180.0},
                        {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 512, "type_k": "f16", "flash_attn": 0, "n_prompt": 0, "n_gen": 24, "avg_ts": 14.2},
                    ]
                return [
                    {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 512, "type_k": "f16", "flash_attn": 0, "n_prompt": 64, "n_gen": 0, "avg_ts": 180.0},
                    {"n_gpu_layers": 99, "n_threads": 4, "n_batch": 512, "type_k": "f16", "flash_attn": 0, "n_prompt": 0, "n_gen": 24, "avg_ts": 14.2},
                ]

            llamadas = []

            def fake_probar(etapa, n_gpu_layers, threads, batch_size, ubatch_size, kv_cache_tipo, flash_attn, ctx_size, sesion_id, **_kw):
                llamadas.append((etapa, n_gpu_layers))
                sc = 15.0 if n_gpu_layers == 99 else 10.0
                res = ResultadoIntentoConfig(
                    hash_config=f"h_{etapa}",
                    etapa=etapa,
                    args={
                        "n_gpu_layers": n_gpu_layers,
                        "threads": threads,
                        "batch_size": batch_size,
                        "ubatch_size": ubatch_size,
                        "kv_cache_tipo": kv_cache_tipo,
                        "flash_attn": flash_attn,
                        "ctx_size": ctx_size,
                    },
                    estado="ok",
                    score=sc,
                    ejecuciones_crudo=[{"tg_tok_s": 14.2 if n_gpu_layers == 99 else 10.0, "pp_tok_s": 180.0, "ttft_ms": 200.0}],
                )
                if buscador.mejor_resultado is None or sc > buscador.mejor_score_global:
                    buscador.mejor_resultado = res
                    buscador.mejor_score_global = sc
                return res

            buscador._ejecutar_llama_bench_json = fake_bench_json
            buscador.probar_configuracion = fake_probar
            ganador = buscador.ejecutar_barrido_completo()
            self.assertIsNotNone(ganador)
            self.assertEqual(ganador.args["n_gpu_layers"], 99)
            self.assertLessEqual(len(llamadas), 4)

            # Verificar fast-path para modelo de embedding (-embd 1)
            mod_emb = base / "bge-m3-q4.gguf"
            mod_emb.write_bytes(b"GGUF" + b"\x00" * 512)
            busc_emb = BuscadorAfinamientoEtapas(
                modelo_path=mod_emb,
                modelo_id="bge-m3-q4",
                capacidades=caps,
                perfil_barrido=GestorPerfilesTuning.obtener_perfil_barrido("rapido"),
                gestor_cache=cache,
            )
            self.assertTrue(busc_emb.es_modelo_embedding)
            busc_emb._ejecutar_llama_bench_json = lambda args, timeout_s=120: [
                {"n_gpu_layers": 0, "n_threads": 2, "n_batch": 1024, "avg_ts": 420.0},
                {"n_gpu_layers": 0, "n_threads": 1, "n_batch": 512, "avg_ts": 250.0},
            ] if "-embd" in args else []
            llamadas_emb = []
            def fake_probar_emb(etapa, n_gpu_layers, threads, batch_size, ubatch_size, kv_cache_tipo, flash_attn, ctx_size, sesion_id, **_kw):
                llamadas_emb.append((etapa, n_gpu_layers, threads, batch_size))
                r = ResultadoIntentoConfig(
                    hash_config=f"he_{etapa}",
                    etapa=etapa,
                    args={"n_gpu_layers": n_gpu_layers, "threads": threads, "batch_size": batch_size, "ubatch_size": ubatch_size, "kv_cache_tipo": kv_cache_tipo, "flash_attn": flash_attn, "ctx_size": ctx_size},
                    estado="ok",
                    score=18.0 if batch_size == 1024 else 12.0,
                    ejecuciones_crudo=[{"tg_tok_s": 0.0, "pp_tok_s": 420.0, "ttft_ms": 40.0, "embeddings_por_s": 120.0}],
                )
                if busc_emb.mejor_resultado is None or r.score > busc_emb.mejor_score_global:
                    busc_emb.mejor_resultado = r
                    busc_emb.mejor_score_global = r.score
                return r
            busc_emb.probar_configuracion = fake_probar_emb
            gan_emb = busc_emb.ejecutar_barrido_completo()
            self.assertIsNotNone(gan_emb)
            self.assertEqual(gan_emb.args["n_gpu_layers"], 0)
            self.assertEqual(gan_emb.args["batch_size"], 1024)
            self.assertEqual(gan_emb.args["threads"], 2)
            self.assertLessEqual(len(llamadas_emb), 2)

    def test_subetapa_ab_flags_avanzados_idea002(self):
        from types import SimpleNamespace
        from guarida_manager.tuning.buscador import BuscadorAfinamientoEtapas
        from guarida_manager.tuning.capacidades import CapacidadesBinario
        from guarida_manager.tuning.ejecutor import ResultadoIntentoConfig
        from guarida_manager.tuning.perfiles import GestorPerfilesTuning

        p_ext = GestorPerfilesTuning.obtener_perfil_barrido("exhaustivo")
        p_std = GestorPerfilesTuning.obtener_perfil_barrido("estandar")
        self.assertTrue(p_ext.probar_ab_flags_avanzados)
        self.assertFalse(p_std.probar_ab_flags_avanzados)

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            modelo_main = base / "qwen2.5-coder-7b-q4.gguf"
            modelo_main.write_bytes(b"GGUF" + b"\x00" * 1024)
            modelo_draft = base / "qwen2.5-0.5b-q8.gguf"
            modelo_draft.write_bytes(b"GGUF" + b"\x00" * 128)

            cache = GestorCache(base / "tuning_ab.db")
            caps = CapacidadesBinario(
                sha256_binario="abc",
                version_build="b12823",
                ruta_binario="llama-server",
                soporta_ctx_shift=True,
                soporta_lookup_cache=True,
            )
            buscador = BuscadorAfinamientoEtapas(
                modelo_path=modelo_main,
                modelo_id="qwen2.5-coder-7b-q4",
                capacidades=caps,
                perfil_barrido=p_ext,
                gestor_cache=cache,
                modelo_borrador_path=modelo_draft,
            )
            buscador.tiempo_inicio = 1e12  # Evita presupuesto agotado
            buscador.mejor_score_global = 80.0
            buscador.mejor_resultado = ResultadoIntentoConfig(
                hash_config="base", etapa="etapa_5", args={}, estado="ok", score=80.0
            )

            def fake_probar(**kwargs):
                etapa = kwargs["etapa"]
                score = 85.0 if etapa == "etapa_5b_ab_ctx_shift" else (78.0 if etapa == "etapa_5b_ab_lookup_cache" else 90.0)
                res = ResultadoIntentoConfig(
                    hash_config=f"h_{etapa}",
                    etapa=etapa,
                    args=kwargs,
                    estado="ok",
                    score=score,
                )
                if score > buscador.mejor_score_global:
                    buscador.mejor_score_global = score
                    buscador.mejor_resultado = res
                return res

            hw_gpu = SimpleNamespace(
                tipo_gpu_principal="NVIDIA",
                tiene_aceleracion_gpu=True,
                gpus=(SimpleNamespace(vram_dedicada_gb=16.0),),
            )
            with patch.object(buscador, "probar_configuracion", side_effect=fake_probar):
                res_ab = buscador.evaluar_ab_flags_avanzados(
                    hw=hw_gpu,
                    sesion_id="ses_ab",
                    n_gpu_layers=99,
                    threads=4,
                    batch_size=512,
                    ubatch_size=512,
                    kv_cache_tipo="q8_0",
                    kv_cache_tipo_v="q8_0",
                    flash_attn=True,
                    poll=0,
                    spec_type="ngram-simple",
                    cache_ram_mib=1024,
                    reasoning_mode=None,
                )

            self.assertTrue(res_ab["ctx_shift"])
            self.assertIsNone(res_ab["lookup_cache"])
            self.assertEqual(Path(res_ab["model_draft_path"]).name, "qwen2.5-0.5b-q8.gguf")
            self.assertEqual(res_ab["draft_max"], 8)
            self.assertNotEqual(
                buscador._crear_hash_config({"ctx_shift": False}),
                buscador._crear_hash_config({"ctx_shift": True}),
            )

    def test_oleada1_benchmark_multidimensional_y_corpus_ampliado(self):
        from guarida_manager.tuning.bateria import BateriaEstresLlama
        from guarida_manager.tuning.scoring import EvaluadorScoring

        corpus_q = BateriaEstresLlama._obtener_corpus_embedding_rag("es", nivel="quick")
        self.assertGreaterEqual(len(corpus_q["docs"]), 30)
        self.assertGreaterEqual(len(corpus_q["queries"]), 20)

        corpus_std = BateriaEstresLlama._obtener_corpus_embedding_rag("es", nivel="standard")
        self.assertGreater(len(corpus_std["docs"]), len(corpus_q["docs"]))

        # Curva suave sin empate 30 vs 60 tok/s y umbral minimo de calidad
        d30 = EvaluadorScoring.calcular_dimensiones_generativas(85.0, 30.0, 250.0, tamano_gb=4.0)
        d60 = EvaluadorScoring.calcular_dimensiones_generativas(85.0, 60.0, 250.0, tamano_gb=4.0)
        self.assertGreater(d60["rendimiento_pct"], d30["rendimiento_pct"])

        mala_calidad = EvaluadorScoring.calcular_dimensiones_generativas(35.0, 120.0, 50.0, tamano_gb=1.0)
        self.assertFalse(mala_calidad["umbral_calidad_ok"])
        self.assertEqual(mala_calidad["score_general"], 35.0)

    def test_oleada2_codigo_funcional_instrucciones_y_herramientas(self):
        from unittest.mock import MagicMock
        from guarida_manager.tuning.bateria import BateriaEstresLlama
        from guarida_manager.tuning.perfiles import PerfilBateria
        from guarida_manager.tuning.scoring import EvaluadorScoring

        cli = MagicMock()
        perfil = PerfilBateria(nombre="oleada2", descripcion="test", repeticiones_min=1, repeticiones_max=1, calentamientos_descartados=0, enfriamiento_segundos=0.0)
        bat = BateriaEstresLlama(cliente=cli, perfil=perfil)

        # 1. Codigo sintacticamente valido pero funcionalmente roto (no lanza ZeroDivisionError) -> falla puerta
        cli.completar_texto.return_value = {
            "content": "```python\ndef dividir(a: float, b: float) -> float:\n    return a + b\n```",
            "timings": {"predicted_per_second": 20.0, "prompt_per_second": 100.0, "prompt_ms": 150.0},
        }
        res_buggy = bat.ejecutar_escenario_edicion_codigo()
        self.assertFalse(res_buggy[0]["puerta_calidad_ok"])

        # 2. Instrucciones + razonamiento matematico
        cli.completar_texto.return_value = {
            "content": '{"unidades": 36, "total_eur": 136, "contradiccion_detectada": false}',
            "timings": {"predicted_per_second": 22.0, "prompt_per_second": 100.0, "prompt_ms": 120.0},
        }
        res_inst = bat.ejecutar_escenario_instrucciones_razonamiento()
        self.assertTrue(res_inst[0]["puerta_calidad_ok"])
        self.assertEqual(res_inst[0]["calidad_pct"], 100.0)

        # 3. Uso de herramientas (<tool_call>)
        cli.completar_texto.return_value = {
            "content": '<tool_call>{"name": "calcular_expresion", "arguments": {"expresion": "(48 * 7) + 15"}}</tool_call>',
            "timings": {"predicted_per_second": 24.0, "prompt_per_second": 100.0, "prompt_ms": 110.0},
        }
        res_tools = bat.ejecutar_escenario_herramientas()
        self.assertTrue(res_tools[0]["puerta_calidad_ok"])
        self.assertEqual(res_tools[0]["calidad_pct"], 100.0)

        resumen = EvaluadorScoring.extraer_metricas_resumen(res_inst + res_tools)
        self.assertEqual(resumen["precision_desglose"]["instrucciones_pct"], 100.0)
        self.assertEqual(resumen["precision_desglose"]["herramientas_pct"], 100.0)

    def test_oleada3_perfil_capacidades_selector_tarea_y_registro_extensible(self):
        from guarida_manager.tuning.escenarios import listar_escenarios_registrados, registrar_escenario
        from guarida_manager.tuning.scoring import EvaluadorScoring

        registrar_escenario("escenario_custom_seg", "seguridad", "coder")
        regs = listar_escenarios_registrados("coder")
        self.assertTrue(any(r["nombre"] == "escenario_custom_seg" for r in regs))

        cand_coder = {
            "id": "modelo-coder",
            "afinamiento": {
                "score_general": 82.0,
                "precision_pct": 85.0,
                "tok_s_medido": 28.0,
                "precision_desglose": {
                    "calidad_pct": 85.0,
                    "codigo_pct": 95.0,
                    "herramientas_pct": 88.0,
                    "instrucciones_pct": 80.0,
                    "factual_pct": 78.0,
                },
            },
        }
        cand_agente_rapido_malo = {
            "id": "modelo-rapido-malo",
            "afinamiento": {
                "score_general": 40.0,
                "precision_pct": 40.0,
                "tok_s_medido": 90.0,
                "precision_desglose": {
                    "calidad_pct": 40.0,
                    "codigo_pct": 99.0,
                    "herramientas_pct": 99.0,
                    "factual_pct": 30.0,
                },
            },
        }
        cand_analitico = {
            "id": "modelo-analitico",
            "afinamiento": {
                "score_general": 84.0,
                "precision_pct": 88.0,
                "tok_s_medido": 20.0,
                "precision_desglose": {
                    "calidad_pct": 88.0,
                    "codigo_pct": 60.0,
                    "herramientas_pct": 70.0,
                    "instrucciones_pct": 94.0,
                    "factual_pct": 92.0,
                },
            },
        }

        elegido_cod = EvaluadorScoring.seleccionar_modelo_por_tarea(
            [cand_agente_rapido_malo, cand_analitico, cand_coder],
            tarea="codigo",
        )
        self.assertEqual(elegido_cod["id"], "modelo-coder")

        elegido_ana = EvaluadorScoring.seleccionar_modelo_por_tarea(
            [cand_agente_rapido_malo, cand_coder, cand_analitico],
            tarea="analisis",
        )
        self.assertEqual(elegido_ana["id"], "modelo-analitico")

    def test_clasificar_fallo_pretokenizer_no_soportado(self):
        from guarida_manager.tuning.ejecutor import EjecutorIntentoLlama

        tipo, msg = EjecutorIntentoLlama.clasificar_fallo(
            "0.00.322 E llama_model_load: error loading model: error loading model vocabulary: unknown pre-tokenizer type: 'qwen4'",
            1,
        )
        self.assertEqual(tipo, "crash")
        self.assertIn("no soportado", msg.lower())
        self.assertIn("qwen4", msg.lower())

        tipo_rep, msg_rep = EjecutorIntentoLlama.clasificar_fallo(
            "0.00.993 E llama_model_load: error loading model: unable to allocate CPU_REPACK buffer",
            1,
        )
        self.assertEqual(tipo_rep, "oom")
        self.assertIn("cpu_repack", msg_rep.lower())

    def test_bateria_respeta_timeout_por_peticion_y_deadline(self):
        import time
        from unittest.mock import MagicMock
        from guarida_manager.tuning.bateria import BateriaEstresLlama
        from guarida_manager.tuning.perfiles import PerfilBateria

        cli = MagicMock()
        cli.tokenizar.return_value = [1] * 256
        cli.detokenizar.return_value = "hola " * 256
        cli.completar_texto.return_value = {
            "content": '{"estado": "ok", "operacion": "suma", "resultado": 42}',
            "timings": {"prompt_n": 256, "predicted_n": 64, "prompt_per_second": 12.0, "predicted_per_second": 4.0},
        }
        cli.completar_chat.return_value = {
            "choices": [{"message": {"content": '{"estado": "ok", "operacion": "suma", "resultado": 42}'}}],
            "timings": {"prompt_n": 30, "predicted_n": 20, "prompt_per_second": 10.0, "predicted_per_second": 4.0},
        }

        perfil = PerfilBateria(
            nombre="rapida_test",
            descripcion="test",
            repeticiones_min=1,
            repeticiones_max=1,
            calentamientos_descartados=0,
            enfriamiento_segundos=0.0,
            timeout_por_peticion_s=45.0,
            escenarios_activos=["pp", "tg", "calidad", "precision_factual"],
            pp_tokens_lista=[256],
            tg_predict_lista=[64],
        )
        bat = BateriaEstresLlama(cli, perfil, deadline_ts=time.time() + 120.0)
        res = bat.ejecutar_bateria_completa(ctx_size=2048)
        self.assertEqual(len(res), 4)
        self.assertLessEqual(cli.completar_texto.call_args_list[0].kwargs["timeout"], 45.0)
        self.assertLessEqual(cli.completar_chat.call_args_list[0].kwargs["timeout"], 45.0)

        # Con deadline ya vencido, la batería se detiene sin ejecutar escenarios adicionales
        cli_vencido = MagicMock()
        bat_vencido = BateriaEstresLlama(cli_vencido, perfil, deadline_ts=time.time() - 1.0)
        res_vencido = bat_vencido.ejecutar_bateria_completa(ctx_size=2048)
        self.assertEqual(res_vencido, [])
        cli_vencido.completar_texto.assert_not_called()

    def test_analitica_global_incluye_configuraciones_optimas_sin_bench_sesiones(self):
        import json
        from guarida_manager.cache import ConfiguracionOptimaRegistro, GestorCache
        from guarida_manager.tuning.informes import GeneradorInformesTuning

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "inf.db")
            with cache.sesion() as conn:
                conn.execute(
                    "INSERT INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, ?, ?);",
                    ("qwen3-4b-q4", "Qwen/Qwen3-4B-GGUF", "qwen3.gguf", "qwen3.gguf", "disponible"),
                )
            cache.guardar_configuracion_optima(
                ConfiguracionOptimaRegistro(
                    modelo_id="qwen3-4b-q4",
                    hash_hardware="hw-inf",
                    n_gpu_layers=32,
                    ctx_size=4096,
                    batch_size=512,
                    kv_cache_tipo="q8_0",
                    tok_s_medido=28.5,
                    gtt_pico_mb=3200.0,
                    fecha_afinamiento="2026-12-15T12:00:00Z",
                    precision_pct=90.0,
                )
            )
            with cache.sesion() as conn:
                conn.execute(
                    "UPDATE configuraciones_optimas SET score_general = ?, precision_desglose_json = ? WHERE modelo_id = ?;",
                    (84.2, json.dumps({"json_pct": 100.0, "codigo_pct": 85.0, "ttft_p95_ms": 950.0}), "qwen3-4b-q4"),
                )
            gen = GeneradorInformesTuning(gestor_cache=cache)
            hw_stub = type("HW", (), {"hash_hardware": "hw-inf"})()
            analitica = gen.obtener_analitica_global(hw=hw_stub)
            self.assertEqual(len(analitica["configs"]), 1)
            cfg = analitica["configs"][0]
            self.assertEqual(cfg["modelo_id"], "qwen3-4b-q4")
            self.assertEqual(cfg["tg_mediana"], 28.5)
            self.assertEqual(cfg["precision_pct"], 90.0)
            self.assertEqual(cfg["score"], 84.2)


if __name__ == "__main__":
    unittest.main()
