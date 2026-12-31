# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import io
import json
import socket
import subprocess
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import urllib.error

from guarida_manager.engine.client import ClienteLlamaOffline, ErrorInferenciaOffline
from guarida_manager.engine.server import (
    GestorLlamaServer,
    LlamaServerConfig,
    asegurar_puerto_disponible,
    puerto_esta_disponible,
)


class TestLlamaServer(unittest.TestCase):
    def test_construir_comando_basico(self):
        config = LlamaServerConfig(
            modelo_path=Path("C:/models/qwen.gguf"),
            binario_path=Path("C:/bin/llama-server.exe"),
            host="127.0.0.1",
            port=8083,
            n_gpu_layers=33,
            ctx_size=16384,
            batch_size=512,
            threads=8,
            kv_cache_type="q4_0",
            alias="qwen2.5",
            embedding=False,
            no_webui=True,
        )

        cmd = config.construir_comando()

        self.assertIn("-m", cmd)
        self.assertIn(str(Path("C:/models/qwen.gguf")), cmd)
        self.assertIn("--host", cmd)
        self.assertIn("127.0.0.1", cmd)
        self.assertIn("--port", cmd)
        self.assertIn("8083", cmd)
        self.assertIn("-ngl", cmd)
        self.assertIn("33", cmd)
        self.assertIn("-c", cmd)
        self.assertIn("16384", cmd)
        self.assertIn("-b", cmd)
        self.assertIn("512", cmd)
        self.assertIn("-t", cmd)
        self.assertIn("8", cmd)
        self.assertIn("--cache-type-k", cmd)
        self.assertIn("q4_0", cmd)
        self.assertIn("-a", cmd)
        self.assertIn("qwen2.5", cmd)
        self.assertIn("--no-webui", cmd)

    @patch("guarida_manager.engine.server.obtener_ayuda_binario", return_value="")
    def test_construir_comando_optimizaciones_avanzadas(self, _):
        config = LlamaServerConfig(
            modelo_path=Path("coder.gguf"),
            threads_batch=8,
            ctx_shift=True,
            cache_reuse=256,
            lookup_cache=5,
            model_draft_path=Path("draft.gguf"),
            draft_max=16,
            mlock=True,
            no_mmap=True,
        )
        cmd = config.construir_comando()
        self.assertIn("-tb", cmd)
        self.assertIn("8", cmd)
        self.assertIn("--ctx-shift", cmd)
        self.assertIn("--cache-reuse", cmd)
        self.assertIn("256", cmd)
        self.assertIn("--lookup-cache", cmd)
        self.assertIn("5", cmd)
        self.assertIn("-md", cmd)
        self.assertIn("draft.gguf", cmd)
        self.assertIn("--draft-max", cmd)
        self.assertIn("16", cmd)
        self.assertIn("--mlock", cmd)
        self.assertIn("--no-mmap", cmd)

    def test_desde_afinamiento_con_cache_optima(self):
        mock_cache = MagicMock()
        mock_cache.obtener_configuracion_optima.return_value = {
            "n_gpu_layers": 28,
            "ctx_size": 8192,
            "batch_size": 256,
            "kv_cache_tipo": "q8_0",
        }

        with patch("guarida_manager.engine.server.obtener_informacion_hardware") as mock_info_fn:
            mock_perfil = MagicMock()
            mock_perfil.hash_hardware = "dummy_hash"
            mock_perfil.nucleos_fisicos = 4
            mock_perfil.nucleos_logicos = 8
            mock_perfil.ram_libre_gb = 16.0
            mock_perfil.gtt_disponible_gb = 15.8
            mock_perfil.tiene_aceleracion_gpu = True
            mock_info_fn.return_value = mock_perfil

            config = LlamaServerConfig.desde_afinamiento(
                modelo_path=Path("modelo.gguf"),
                modelo_id="qwen2.5-coder-7b",
                gestor_cache=mock_cache,
            )

            self.assertEqual(config.n_gpu_layers, 28)
            self.assertEqual(config.ctx_size, 8192)
            self.assertEqual(config.batch_size, 256)
            self.assertEqual(config.kv_cache_type, "q8_0")
            self.assertEqual(config.threads, 4)

    @patch("guarida_manager.engine.server.obtener_ayuda_binario", return_value="-fa, --flash-attn\n")
    def test_desde_afinamiento_respeta_flash_attn_en_igpu_si_kv_cuantizada(self, _):
        mock_cache = MagicMock()
        mock_cache.obtener_configuracion_optima.return_value = {
            "n_gpu_layers": 33,
            "ctx_size": 4096,
            "batch_size": 512,
            "kv_cache_tipo": "q8_0",
            "flash_attn": 0,
        }
        with patch("guarida_manager.engine.server.obtener_informacion_hardware") as mock_info_fn:
            mock_perfil = MagicMock()
            mock_perfil.hash_hardware = "igpu_hash"
            mock_perfil.nucleos_fisicos = 4
            mock_perfil.nucleos_logicos = 8
            mock_perfil.tiene_aceleracion_gpu = True
            mock_perfil.tipo_gpu_principal = "Intel"
            mock_perfil.gtt_disponible_gb = 15.8
            mock_perfil.gpus = ()
            mock_info_fn.return_value = mock_perfil

            config = LlamaServerConfig.desde_afinamiento(
                modelo_path=Path("modelo.gguf"),
                modelo_id="qwen3-4b",
                gestor_cache=mock_cache,
            )
            self.assertTrue(config.flash_attn)

    @patch("guarida_manager.engine.server.subprocess.Popen")
    def test_gestor_servidor_ciclo_de_vida(self, mock_popen):
        mock_proc = MagicMock()
        mock_proc.pid = 12345
        mock_proc.poll.return_value = None  # Indica proceso vivo
        mock_popen.return_value = mock_proc

        mock_cache = MagicMock()
        gestor = GestorLlamaServer(gestor_cache=mock_cache)
        config = LlamaServerConfig(modelo_path=Path("dummy.gguf"))

        self.assertFalse(gestor.esta_activo())
        self.assertEqual(gestor.host, "127.0.0.1")
        self.assertEqual(gestor.port, 8083)
        res = gestor.iniciar_servidor(config)

        self.assertEqual(res["pid"], 12345)
        self.assertTrue(gestor.esta_activo())
        info = gestor.obtener_estado()
        self.assertEqual(info["pid"], 12345)
        self.assertTrue(info["activo"])

        # Intentar iniciar de nuevo debe lanzar RuntimeError
        with self.assertRaises(RuntimeError):
            gestor.iniciar_servidor(config)

        # Detener servidor
        detenido = gestor.detener_servidor()
        self.assertTrue(detenido)
        mock_proc.terminate.assert_called_once()
        self.assertFalse(gestor.esta_activo())

    def test_puerto_disponible_y_reasignacion(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s_ocupado:
            s_ocupado.bind(("127.0.0.1", 0))
            s_ocupado.listen(1)
            puerto_ocupado = s_ocupado.getsockname()[1]

            self.assertFalse(puerto_esta_disponible("127.0.0.1", puerto_ocupado))
            nuevo_puerto = asegurar_puerto_disponible("127.0.0.1", puerto_ocupado)
            self.assertNotEqual(nuevo_puerto, puerto_ocupado)
            self.assertTrue(puerto_esta_disponible("127.0.0.1", nuevo_puerto))


class TestClienteLlamaOffline(unittest.TestCase):
    def setUp(self):
        self.cliente = ClienteLlamaOffline(host="127.0.0.1", port=8083)

    @patch("urllib.request.urlopen")
    def test_salud_y_disponibilidad(self, mock_urlopen):
        # Mock respuesta 200 con status ok
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.read.return_value = json.dumps({"status": "ok"}).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        self.assertTrue(self.cliente.esta_disponible())
        salud = self.cliente.obtener_salud()
        self.assertEqual(salud.get("status"), "ok")

    @patch("urllib.request.urlopen")
    def test_completar_chat(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        payload_salida = {
            "choices": [
                {"message": {"role": "assistant", "content": "print('Hola desde búnker')"}}
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 8},
        }
        mock_resp.read.return_value = json.dumps(payload_salida).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        res = self.cliente.completar_chat([{"role": "user", "content": "Hola"}])
        self.assertIn("choices", res)
        self.assertEqual(
            res["choices"][0]["message"]["content"],
            "print('Hola desde búnker')",
        )

    @patch("urllib.request.urlopen")
    def test_tokenizar_y_detokenizar(self, mock_urlopen):
        # 1. Tokenizar
        mock_resp_tok = MagicMock()
        mock_resp_tok.getcode.return_value = 200
        mock_resp_tok.read.return_value = json.dumps({"tokens": [15, 230, 999]}).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp_tok

        tokens = self.cliente.tokenizar("hola mundo")
        self.assertEqual(tokens, [15, 230, 999])

        # 2. Detokenizar
        mock_resp_detok = MagicMock()
        mock_resp_detok.getcode.return_value = 200
        mock_resp_detok.read.return_value = json.dumps({"content": "hola mundo"}).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp_detok

        texto = self.cliente.detokenizar([15, 230, 999])
        self.assertEqual(texto, "hola mundo")

    @patch("urllib.request.urlopen")
    def test_error_conexion(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.URLError("Conexion rechazada")
        self.assertFalse(self.cliente.esta_disponible())

        with self.assertRaises(ErrorInferenciaOffline):
            self.cliente.obtener_salud()

    def test_calcular_embedding_formatos(self):
        # 1. Formato lista de diccionarios (llama-server estándar)
        with patch.object(self.cliente, "_solicitud_http", return_value=[{"embedding": [0.1, 0.2, 0.3]}]) as m:
            vec = self.cliente.calcular_embedding("test")
            self.assertEqual(vec, [0.1, 0.2, 0.3])

        # 2. Formato diccionario nativo
        with patch.object(self.cliente, "_solicitud_http", return_value={"embedding": [0.4, 0.5]}):
            vec = self.cliente.calcular_embedding("test")
            self.assertEqual(vec, [0.4, 0.5])

        # 3. Formato OpenAI data
        with patch.object(self.cliente, "_solicitud_http", return_value={"data": [{"embedding": [0.6, 0.7]}]}):
            vec = self.cliente.calcular_embedding("test")
            self.assertEqual(vec, [0.6, 0.7])

        # 4. Formato lista plana
        with patch.object(self.cliente, "_solicitud_http", return_value=[0.8, 0.9]):
            vec = self.cliente.calcular_embedding("test")
            self.assertEqual(vec, [0.8, 0.9])

        # 5. Formato 2D anidado de llama-server reciente ([{"index": 0, "embedding": [[...]]}])
        with patch.object(self.cliente, "_solicitud_http", return_value=[{"index": 0, "embedding": [[0.11, 0.22, 0.33]]}]):
            vec = self.cliente.calcular_embedding("test")
            self.assertEqual(vec, [0.11, 0.22, 0.33])


class TestOptimizacionesSeguras(unittest.TestCase):
    AYUDA = "--cache-reuse N   min chunk\n-tb, --threads-batch N   hilos batch\n"
    AYUDA_B12823 = (
        "--cache-reuse N   min chunk\n"
        "-tb, --threads-batch N   hilos batch\n"
        "--spec-type none,ngram-mod\n"
        "--spec-draft-n-max N\n"
        "-lm, --load-mode MODE\n"
        "--ui, --webui, --no-ui, --no-webui\n"
        "--slot-save-path PATH\n"
    )

    @patch("guarida_manager.engine.server.obtener_ayuda_binario")
    def test_activa_flags_anunciados_por_el_binario(self, mock_ayuda):
        mock_ayuda.return_value = self.AYUDA
        cfg = LlamaServerConfig(modelo_path=Path("m.gguf"), binario_path=Path("llama-server")).aplicar_optimizaciones_seguras(8)
        self.assertEqual(cfg.cache_reuse, 256)
        self.assertEqual(cfg.threads_batch, 8)
        cmd = cfg.construir_comando()
        self.assertIn("--cache-reuse", cmd)
        self.assertIn("-tb", cmd)

    @patch("guarida_manager.engine.server.platform.system", return_value="Windows")
    @patch("guarida_manager.engine.server.obtener_ayuda_binario")
    def test_flags_modernos_b12823_ngram_y_load_mode(self, mock_ayuda, _):
        mock_ayuda.return_value = self.AYUDA_B12823
        cfg = LlamaServerConfig(
            modelo_path=Path("m.gguf"),
            binario_path=Path("llama-server"),
            n_gpu_layers=33,
            kv_cache_type="q8_0",
            kv_cache_type_v="q4_0",
            slot_save_path=Path("slots_dir"),
            model_draft_path=Path("draft.gguf"),
            draft_max=8,
            extra_args=["-cmoe", "--moe-cache-mib=512"],
        )
        # Simular modo_codigo sin borrador para activar ngram-mod
        cfg_code = LlamaServerConfig(
            modelo_path=Path("m.gguf"),
            binario_path=Path("llama-server"),
            n_gpu_layers=33,
        ).aplicar_optimizaciones_seguras(8)
        cmd_code = cfg_code.construir_comando()
        self.assertIn("--spec-type", cmd_code)
        self.assertIn("ngram-mod", cmd_code)
        self.assertIn("-lm", cmd_code)
        self.assertIn("none", cmd_code)
        self.assertIn("--no-ui", cmd_code)

        cmd = cfg.construir_comando()
        self.assertIn("--spec-draft-n-max", cmd)
        self.assertIn("--slot-save-path", cmd)
        self.assertIn("--cache-type-k", cmd)
        self.assertIn("q8_0", cmd)
        self.assertIn("--cache-type-v", cmd)
        self.assertIn("q4_0", cmd)
        self.assertIn("-cmoe", cmd)

    @patch("guarida_manager.engine.server.obtener_ayuda_binario")
    def test_no_activa_flags_si_binario_no_los_soporta(self, mock_ayuda):
        mock_ayuda.return_value = "--port N\n"
        cfg = LlamaServerConfig(modelo_path=Path("m.gguf"), binario_path=Path("llama-server")).aplicar_optimizaciones_seguras(8)
        self.assertIsNone(cfg.cache_reuse)
        self.assertIsNone(cfg.threads_batch)

    @patch("guarida_manager.engine.server.obtener_ayuda_binario", return_value="")
    def test_no_activa_nada_si_no_hay_ayuda(self, _):
        cfg = LlamaServerConfig(modelo_path=Path("m.gguf")).aplicar_optimizaciones_seguras(8)
        self.assertIsNone(cfg.cache_reuse)

    @patch("guarida_manager.engine.server.obtener_ayuda_binario")
    def test_embeddings_no_reciben_optimizaciones(self, mock_ayuda):
        mock_ayuda.return_value = self.AYUDA
        cfg = LlamaServerConfig(modelo_path=Path("e.gguf"), embedding=True).aplicar_optimizaciones_seguras(8)
        self.assertIsNone(cfg.cache_reuse)


class TestSlotsYTimingsCliente(unittest.TestCase):
    def setUp(self):
        self.cliente = ClienteLlamaOffline(host="127.0.0.1", port=8083)

    def test_completar_chat_incluye_id_slot_y_cache_prompt(self):
        with patch.object(self.cliente, "_solicitud_http", return_value={"choices": []}) as mock_http:
            self.cliente.completar_chat(
                [{"role": "user", "content": "hola"}],
                id_slot=0,
                cache_prompt=True,
            )
            datos = mock_http.call_args.kwargs["datos"]
            self.assertEqual(datos["id_slot"], 0)
            self.assertIs(datos["cache_prompt"], True)

    def test_slots_save_restore_erase_y_props(self):
        with patch.object(self.cliente, "_solicitud_http", return_value={"ok": True}) as mock_http:
            self.cliente.obtener_props()
            self.assertEqual(mock_http.call_args.args[0], "/props")
            self.cliente.guardar_slot(0, "ses.bin")
            self.assertEqual(mock_http.call_args.args[0], "/slots/0?action=save")
            self.assertEqual(mock_http.call_args.kwargs["datos"], {"filename": "ses.bin"})
            self.cliente.restaurar_slot(0, "ses.bin")
            self.assertEqual(mock_http.call_args.args[0], "/slots/0?action=restore")
            self.cliente.borrar_slot(0)
            self.assertEqual(mock_http.call_args.args[0], "/slots/0?action=erase")

    def test_extraer_timings_normaliza_cache_n(self):
        norm = ClienteLlamaOffline.extraer_timings(
            {"timings": {"cache_n": 1024, "prompt_n": 12, "predicted_per_second": 14.5}}
        )
        self.assertEqual(norm["cache_n"], 1024)
        self.assertEqual(norm["prompt_n"], 12)
        self.assertAlmostEqual(norm["predicted_per_second"], 14.5)


class TestMotorInferenciaT16(unittest.TestCase):
    def test_adaptador_cumple_protocolo_y_timings_normalizados(self):
        from guarida_manager.engine import AdaptadorLlamaServer, MotorInferencia, TimingsNormalizados

        mock_gestor = MagicMock()
        mock_gestor.host = "127.0.0.1"
        mock_gestor.port = 8083
        mock_gestor.esta_activo.return_value = True
        mock_gestor.iniciar_servidor.return_value = {"pid": 77}
        mock_gestor.detener_servidor.return_value = True

        mock_cliente = MagicMock()
        mock_cliente.obtener_salud.return_value = {"status": "ok"}
        mock_cliente.completar_chat.return_value = {
            "choices": [{"message": {"role": "assistant", "content": "ok"}}],
            "timings": {"cache_n": 300, "prompt_n": 100, "predicted_n": 20, "predicted_per_second": 15.0},
        }
        mock_cliente.guardar_slot.return_value = {"ok": True}
        mock_cliente.restaurar_slot.return_value = {"ok": True}
        mock_cliente.borrar_slot.return_value = {"ok": True}
        mock_cliente.obtener_props.return_value = {"total_slots": 1}

        adaptador = AdaptadorLlamaServer(gestor=mock_gestor, cliente=mock_cliente)
        self.assertIsInstance(adaptador, MotorInferencia)

        cfg = LlamaServerConfig(modelo_path=Path("m.gguf"))
        self.assertEqual(adaptador.arrancar(cfg)["pid"], 77)
        self.assertTrue(adaptador.esta_activo())
        self.assertEqual(adaptador.salud()["status"], "ok")

        resp = adaptador.completar_chat([{"role": "user", "content": "hola"}], id_slot=0, cache_prompt=True)
        timings = TimingsNormalizados.desde_respuesta(resp)
        self.assertEqual(timings.cache_n, 300)
        self.assertAlmostEqual(timings.cache_hit_ratio, 0.75)

        adaptador.guardar_slot(0, "s.bin")
        adaptador.restaurar_slot(0, "s.bin")
        adaptador.borrar_slot(0)
        self.assertEqual(adaptador.props()["total_slots"], 1)
        self.assertTrue(adaptador.detener())

    @patch("guarida_manager.engine.server.obtener_ayuda_binario", return_value="")
    def test_flags_moe_t10_en_construir_comando(self, _):
        cfg = LlamaServerConfig(
            modelo_path=Path("qwen3-30b-a3b.gguf"),
            cpu_moe=True,
            n_cpu_moe=12,
            moe_cache_mib=1024,
            moe_cache_cpu_share=0.25,
        )
        cmd = cfg.construir_comando()
        self.assertIn("-cmoe", cmd)
        self.assertIn("--n-cpu-moe", cmd)
        self.assertIn("12", cmd)
        self.assertIn("--moe-cache-mib", cmd)
        self.assertIn("1024", cmd)
        self.assertIn("--moe-cache-cpu-share", cmd)
        self.assertIn("0.25", cmd)

    def test_cliente_bypass_proxy_en_loopback(self):
        cli = ClienteLlamaOffline(host="127.0.0.1", port=18089)
        mock_opener = MagicMock()
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.read.return_value = json.dumps({"status": "ok"}).encode("utf-8")
        mock_opener.open.return_value.__enter__.return_value = mock_resp

        with patch("urllib.request.build_opener", return_value=mock_opener) as mock_build:
            salud = cli.obtener_salud()
            self.assertEqual(salud["status"], "ok")
            mock_build.assert_called_once()
            mock_opener.open.assert_called_once()

    @patch("guarida_manager.engine.server.obtener_ayuda_binario")
    def test_lanzamiento_b12823_np1_fa_explicito_y_fit_reasoning(self, mock_ayuda):
        mock_ayuda.return_value = (
            "-np, --parallel N\n"
            "-fa, --flash-attn [on|off|auto]\n"
            "-fit, --fit [on|off]\n"
            "--fit-target MiB\n"
            "--fit-ctx N\n"
            "--reasoning [on|off|auto]\n"
            "--reasoning-budget N\n"
            "--poll <0...100>\n"
        )
        cfg_off = LlamaServerConfig(
            modelo_path=Path("m.gguf"),
            binario_path=Path("llama-server"),
            flash_attn=False,
        ).aplicar_optimizaciones_seguras(8)
        cmd_off = cfg_off.construir_comando()
        self.assertIn("-np", cmd_off)
        self.assertIn("1", cmd_off)
        idx_fa = cmd_off.index("-fa")
        self.assertEqual(cmd_off[idx_fa + 1], "off")

        cfg_on = LlamaServerConfig(
            modelo_path=Path("m.gguf"),
            binario_path=Path("llama-server"),
            flash_attn=True,
            device="Vulkan0",
            fit_mode="on",
            fit_target_mib=1024,
            fit_ctx=4096,
            reasoning_mode="off",
            reasoning_budget=0,
            poll=0,
        )
        cmd_on = cfg_on.construir_comando()
        self.assertEqual(cmd_on[cmd_on.index("-fa") + 1], "on")
        self.assertEqual(cmd_on[cmd_on.index("--device") + 1], "Vulkan0")
        self.assertEqual(cmd_on[cmd_on.index("-fit") + 1], "on")
        self.assertEqual(cmd_on[cmd_on.index("--fit-target") + 1], "1024")
        self.assertEqual(cmd_on[cmd_on.index("--fit-ctx") + 1], "4096")
        self.assertEqual(cmd_on[cmd_on.index("--reasoning") + 1], "off")
        self.assertEqual(cmd_on[cmd_on.index("--reasoning-budget") + 1], "0")
        self.assertEqual(cmd_on[cmd_on.index("--poll") + 1], "0")


class TestChecksumsBinarios(unittest.TestCase):
    def test_build_predeterminado_es_b13132(self):
        from guarida_manager.downloader.binaries import GestorBinariosLlama

        self.assertEqual(GestorBinariosLlama.BUILD_PREDETERMINADO, "b13132")

    def test_construir_entorno_binario_llama_linux_y_filtro_n9(self):
        from guarida_manager.engine.server import construir_entorno_binario_llama

        bin_path = Path("binarios/gpu/llama-server").resolve()
        with patch("guarida_manager.engine.server.platform.system", return_value="Linux"):
            env = construir_entorno_binario_llama(
                bin_path,
                env_base={"LLAMA_ARG_HOST": "0.0.0.0", "LD_LIBRARY_PATH": "/usr/lib"},
            )
        self.assertNotIn("LLAMA_ARG_HOST", env)
        self.assertIn("LD_LIBRARY_PATH", env)
        self.assertTrue(env["LD_LIBRARY_PATH"].startswith(str(bin_path.parent)))
        self.assertIn("/usr/lib", env["LD_LIBRARY_PATH"])
    def test_todos_los_perfiles_tienen_checksum_real(self):
        from guarida_manager.downloader.binaries import GestorBinariosLlama

        for sistema in ("Windows", "Linux", "Darwin"):
            for vulkan in (True, False):
                with patch("platform.system", return_value=sistema), patch(
                    "guarida_manager.downloader.binaries.detectar_soporte_vulkan", return_value=vulkan
                ):
                    if sistema == "Darwin" and vulkan:
                        continue
                    perfil = GestorBinariosLlama.resolver_perfil_sistema()
                    self.assertIn(perfil.nombre_archivo, GestorBinariosLlama.CHECKSUMS_CONOCIDOS)
                    self.assertNotIn("avx2", perfil.nombre_archivo)
                    self.assertRegex(perfil.sha256_esperado, r"^[0-9a-f]{64}$")

    def test_no_hay_checksums_duplicados(self):
        from guarida_manager.downloader.binaries import GestorBinariosLlama

        valores = list(GestorBinariosLlama.CHECKSUMS_CONOCIDOS.values())
        self.assertEqual(len(valores), len(set(valores)))


class TestBaseUniversalYPrecedenciaAfinador(unittest.TestCase):
    def test_base_universal_activa_ngram_simple_cache_ram_y_poll0(self):
        ayuda_b12823 = (
            "--cache-reuse N\n"
            "-cram, --cache-ram N\n"
            "--poll N\n"
            "-tb, --threads-batch N\n"
            "-np, --parallel N\n"
            "--spec-type none,ngram-simple,ngram-map-k4v,ngram-mod\n"
            "-rea, --reasoning [on|off|auto]\n"
            "-lm, --load-mode MODE\n"
        )
        cfg = LlamaServerConfig(
            modelo_path=Path("Qwen3-4B-Q4_K_M.gguf"),
            binario_path=Path("llama-server.exe"),
            n_gpu_layers=33,
        )
        with patch("guarida_manager.engine.server.obtener_ayuda_binario", return_value=ayuda_b12823), patch(
            "guarida_manager.engine.server.platform.system", return_value="Windows"
        ):
            cfg.aplicar_optimizaciones_seguras(
                hilos_logicos=8,
                modo_codigo=True,
                ram_libre_gb=16.0,
                desactivar_razonamiento_rapido=True,
            )
            cmd = cfg.construir_comando()

        self.assertEqual(cfg.spec_type, "ngram-simple")
        self.assertEqual(cfg.cache_ram_mib, 2048)
        self.assertEqual(cfg.poll, 0)
        self.assertEqual(cfg.reasoning_mode, "off")
        self.assertIn("--cache-ram", cmd)
        self.assertEqual(cmd[cmd.index("--cache-ram") + 1], "2048")
        self.assertEqual(cmd[cmd.index("--spec-type") + 1], "ngram-simple")

    def test_desde_afinamiento_prevalece_sobre_base_universal(self):
        import tempfile
        from guarida_manager.cache import ConfiguracionOptimaRegistro, GestorCache
        from guarida_manager.hardware import obtener_informacion_hardware

        with tempfile.TemporaryDirectory() as td:
            cache = GestorCache(Path(td) / "prec.db")
            with cache.sesion() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, ?, ?);",
                    ("qwen3-4b-test", "local", "qwen3-4b.gguf", "qwen3-4b.gguf", "disponible"),
                )
            hw = obtener_informacion_hardware()
            extra = {
                "kv_cache_type_v": "q4_0",
                "spec_type": "none",
                "poll": 50,
                "cache_ram_mib": 0,
                "reasoning_mode": "auto",
            }
            from guarida_manager.cache import ConfiguracionOptimaRegistro

            cache.guardar_configuracion_optima(
                ConfiguracionOptimaRegistro(
                    modelo_id="qwen3-4b-test",
                    hash_hardware=hw.hash_hardware,
                    n_gpu_layers=20,
                    ctx_size=8192,
                    batch_size=1024,
                    kv_cache_tipo="q8_0",
                    tok_s_medido=12.5,
                    gtt_pico_mb=3500.0,
                    fecha_afinamiento="2026-11-29T00:00:00Z",
                    threads=4,
                    ubatch_size=512,
                    flash_attn=1,
                    extra_args_json=__import__("json").dumps(extra),
                )
            )
            ayuda = (
                "--cache-reuse N\n--cache-ram N\n--poll N\n"
                "--spec-type none,ngram-simple,ngram-mod\n--reasoning [on|off|auto]\n-fa [on|off|auto]\n"
            )
            with patch("guarida_manager.engine.server.obtener_ayuda_binario", return_value=ayuda):
                cfg = LlamaServerConfig.desde_afinamiento(
                    modelo_path=Path("qwen3-4b.gguf"),
                    modelo_id="qwen3-4b-test",
                    gestor_cache=cache,
                )
                cmd = cfg.construir_comando()

            self.assertEqual(cfg.kv_cache_type, "q8_0")
            self.assertEqual(cfg.kv_cache_type_v, "q4_0")
            self.assertEqual(cfg.spec_type, "none")
            self.assertEqual(cfg.poll, 50)
            self.assertEqual(cfg.cache_ram_mib, 0)
            self.assertEqual(cfg.reasoning_mode, "auto")
            self.assertNotIn("--spec-type", cmd)
            self.assertEqual(cmd[cmd.index("--poll") + 1], "50")
            self.assertEqual(cmd[cmd.index("--cache-ram") + 1], "0")

    def test_completar_chat_stream_y_slot_save_path_automatico(self):
        import io
        import tempfile
        from guarida_manager.engine.client import ClienteLlamaOffline

        sse_body = (
            b'data: {"choices":[{"delta":{"content":"Hola "}}]}\n\n'
            b'data: {"choices":[{"delta":{"content":"mundo"}}],"usage":{"prompt_tokens":12,"completion_tokens":2},"timings":{"cache_n":4,"prompt_n":8,"predicted_per_second":20.0}}\n\n'
            b"data: [DONE]\n\n"
        )

        class _FakeResp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        cli = ClienteLlamaOffline(host="127.0.0.1", port=8083)
        with patch.object(cli, "_abrir_peticion", return_value=_FakeResp(sse_body)):
            eventos = list(cli.completar_chat_stream([{"role": "user", "content": "di hola"}], id_slot=0, cache_prompt=True))

        self.assertEqual([e["texto"] for e in eventos if e["tipo"] == "delta"], ["Hola ", "mundo"])
        fin = eventos[-1]
        self.assertEqual(fin["tipo"], "fin")
        self.assertEqual(fin["contenido"], "Hola mundo")
        self.assertEqual(fin["respuesta"]["timings"]["cache_n"], 4)

        with tempfile.TemporaryDirectory() as td:
            from guarida_manager.cache import GestorCache

            cache = GestorCache(Path(td) / "slot.db")
            with patch("guarida_manager.engine.server.obtener_ayuda_binario", return_value="--slot-save-path PATH\n"):
                cfg = LlamaServerConfig.desde_afinamiento(
                    modelo_path=Path("m.gguf"),
                    modelo_id="m_sin_registro",
                    gestor_cache=cache,
                )
            self.assertIsNotNone(cfg.slot_save_path)
            self.assertIn("--slot-save-path", cfg.construir_comando())

    def test_optimizaciones_cpu_pura_adr017(self):
        import tempfile

        ayuda_cpu = "--poll N\n--threads-batch N\n--mlock\n--cache-reuse N\n"
        with tempfile.TemporaryDirectory() as td:
            modelo_tmp = Path(td) / "tiny.gguf"
            modelo_tmp.write_bytes(b"GGUF" + b"\x00" * 1024)

            with patch("guarida_manager.engine.server.obtener_ayuda_binario", return_value=ayuda_cpu):
                # Con holgura de RAM (> modelo_gb + 4.0 GB): activa poll=50, threads=nucleos_fisicos y mlock=True
                cfg_holgada = LlamaServerConfig(
                    modelo_path=modelo_tmp,
                    n_gpu_layers=0,
                ).aplicar_optimizaciones_seguras(
                    hilos_logicos=8,
                    ram_libre_gb=12.0,
                    nucleos_fisicos=4,
                )
                import os as _os

                self.assertEqual(cfg_holgada.poll, 50)
                self.assertEqual(cfg_holgada.threads, 4)
                self.assertEqual(cfg_holgada.threads_batch, 8)
                self.assertEqual(cfg_holgada.mlock, _os.name != "nt")

                # Con RAM ajustada (< 4.0 GB libres): mantiene mlock=False pero conserva poll=50 y threads=4
                cfg_justa = LlamaServerConfig(
                    modelo_path=modelo_tmp,
                    n_gpu_layers=0,
                ).aplicar_optimizaciones_seguras(
                    hilos_logicos=8,
                    ram_libre_gb=3.0,
                    nucleos_fisicos=4,
                )
                self.assertEqual(cfg_justa.poll, 50)
                self.assertEqual(cfg_justa.threads, 4)
                self.assertFalse(cfg_justa.mlock)

                # Con GPU activa (n_gpu_layers > 0): poll=0 y sin mlock automático
                cfg_gpu = LlamaServerConfig(
                    modelo_path=modelo_tmp,
                    n_gpu_layers=33,
                ).aplicar_optimizaciones_seguras(
                    hilos_logicos=8,
                    ram_libre_gb=16.0,
                    nucleos_fisicos=4,
                )
                self.assertEqual(cfg_gpu.poll, 0)
                self.assertFalse(cfg_gpu.mlock)

    def test_deteccion_y_modo_seguro_cpu_vulkan_device_lost(self):
        from guarida_manager.engine import es_error_vulkan_device_lost

        self.assertTrue(
            es_error_vulkan_device_lost(
                'Error HTTP 500 en /v1/chat/completions: {"error":{"code":500,"message":"decode() failed: vk::Queue::submit: ErrorDeviceLost","type":"server_error"}}'
            )
        )
        self.assertTrue(es_error_vulkan_device_lost("vk::Device::getFenceStatus: ErrorDeviceLost"))
        self.assertTrue(es_error_vulkan_device_lost("ggml_vulkan: device lost on Vulkan0"))
        self.assertFalse(es_error_vulkan_device_lost("unknown model architecture: minicpm5"))

        cfg = LlamaServerConfig(
            modelo_path=Path("/tmp/minicpm5.gguf"),
            n_gpu_layers=33,
            ctx_size=8192,
            batch_size=512,
            ubatch_size=512,
            flash_attn=True,
            device="Vulkan0",
            load_mode="none",
        )
        self.assertFalse(cfg.esta_en_modo_seguro_cpu())
        cfg.aplicar_modo_seguro_cpu()
        self.assertTrue(cfg.esta_en_modo_seguro_cpu())
        self.assertEqual(cfg.n_gpu_layers, 0)
        self.assertIsNone(cfg.device)
        self.assertIsNone(cfg.load_mode)
        self.assertFalse(cfg.flash_attn)
        self.assertEqual(cfg.ctx_size, 2048)
        self.assertIn("-dev", cfg.extra_args)
        self.assertIn("none", cfg.extra_args)
        self.assertIn("--no-repack", cfg.extra_args)
        self.assertIn("-nkvo", cfg.extra_args)


if __name__ == "__main__":
    unittest.main()
