# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias del registro multimotor y planificador de barrido/tests."""

import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from guarida_manager.evaluacion_v2.generador_seed import generar_png_cuadrantes_seed
from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2
from guarida_manager.motores import (
    CATALOGO_MOTORES,
    definir_bateria_tests_motor,
    descargar_y_desplegar_motor,
    ejecutar_barrido_motor,
    ejecutar_test_multimodal_motor,
    generar_plan_barrido_hardware,
    listar_motores_con_estado,
    resolver_motor_para_modelo,
    seleccionar_asset_release,
)
from guarida_manager.motores import descargador as mod_descargador


class TestMotoresMultimotor(unittest.TestCase):
    def test_catalogo_contiene_todos_los_motores(self) -> None:
        for mid in (
            "llama-server",
            "llama-mllama",
            "stable-diffusion-cpp",
            "asr-dedicado",
            "ocr-dedicado",
        ):
            self.assertIn(mid, CATALOGO_MOTORES)

    def test_resolver_motor_por_modelo(self) -> None:
        self.assertEqual(
            resolver_motor_para_modelo("hf-second-state-realistic_vision_v6.0_b1-gguf-q8_0").id,
            "stable-diffusion-cpp",
        )
        self.assertEqual(
            resolver_motor_para_modelo("hf-nvidia-nemotron-3.5-asr-streaming-0.6b-q8_0").id,
            "asr-dedicado",
        )
        self.assertEqual(
            resolver_motor_para_modelo("hf-nvidia-parakeet-tdt-0.6b-v3-q8_0").id,
            "asr-dedicado",
        )
        self.assertEqual(
            resolver_motor_para_modelo("ollama-deepseek-ocr-q4_k_m").id,
            "ocr-dedicado",
        )
        self.assertEqual(
            resolver_motor_para_modelo("ollama-llama3.2-vision-q4_k_m").id,
            "llama-mllama",
        )
        self.assertEqual(
            resolver_motor_para_modelo("ollama-dolphincoder-q4_k_m").id,
            "llama-server",
        )

    def test_listar_motores_estado_real(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            exe_llama = "llama-server.exe" if Path("C:/").exists() else "llama-server"
            (raiz / exe_llama).write_bytes(b"FAKE")
            estados = {m["id"]: m for m in listar_motores_con_estado((raiz,))}
            self.assertTrue(estados["llama-server"]["instalado"])
            self.assertFalse(estados["stable-diffusion-cpp"]["instalado"])
            self.assertFalse(estados["asr-dedicado"]["instalado"])
            self.assertFalse(estados["ocr-dedicado"]["instalado"])

    def test_planes_barrido_y_baterias(self) -> None:
        plan_sd = generar_plan_barrido_hardware(
            "stable-diffusion-cpp",
            nucleos_cpu=8,
            ram_total_gb=32,
            vram_gb=8,
            tamano_gb=1.64,
            tiene_gpu=True,
        )
        self.assertEqual(plan_sd[0]["backend"], "gpu")
        self.assertEqual(plan_sd[0]["steps"], 4)
        self.assertTrue(len(definir_bateria_tests_motor("stable-diffusion-cpp")) >= 3)
        self.assertTrue(len(definir_bateria_tests_motor("llama-mllama")) >= 3)
        self.assertTrue(len(definir_bateria_tests_motor("asr-dedicado")) >= 2)
        self.assertTrue(len(definir_bateria_tests_motor("ocr-dedicado")) >= 2)


    def test_seleccionar_asset_release_vulkan_y_cpu(self) -> None:
        fake_release = {
            "tag_name": "master-test",
            "assets": [
                {
                    "name": "sd-master-bin-win-avx2-x64.zip",
                    "browser_download_url": "https://example.invalid/cpu.zip",
                    "digest": "sha256:" + "a" * 64,
                },
                {
                    "name": "sd-master-bin-win-vulkan-x64.zip",
                    "browser_download_url": "https://example.invalid/vulkan.zip",
                    "digest": "sha256:" + "b" * 64,
                },
            ],
        }
        vk = seleccionar_asset_release(
            "stable-diffusion-cpp",
            fake_release,
            sistema="Windows",
            usar_vulkan=True,
        )
        self.assertIsNotNone(vk)
        self.assertTrue(vk.es_vulkan)
        self.assertEqual(vk.nombre_archivo, "sd-master-bin-win-vulkan-x64.zip")
        self.assertEqual(vk.sha256_esperado, "b" * 64)

        cpu = seleccionar_asset_release(
            "stable-diffusion-cpp",
            fake_release,
            sistema="Windows",
            usar_vulkan=False,
        )
        self.assertIsNotNone(cpu)
        self.assertFalse(cpu.es_vulkan)
        self.assertEqual(cpu.nombre_archivo, "sd-master-bin-win-avx2-x64.zip")
        self.assertEqual(cpu.sha256_esperado, "a" * 64)

    def test_ejecutor_barrido_y_test_multimodal_sd_y_asr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            dir_sd = raiz / "stable-diffusion-cpp"
            dir_sd.mkdir(parents=True)
            bin_sd = dir_sd / ("sd-cli.exe" if Path("C:/").exists() else "sd-cli")
            bin_sd.write_bytes(b"FAKE_SD_BIN")

            modelo_sd = raiz / "realisticVisionV60B1_v51HyperVAE-Q8_0.gguf"
            modelo_sd.write_bytes(b"GGUF" + b"\x00" * 1024)
            datos_dir = raiz / "datos"
            datos_dir.mkdir()
            hw_fake = SimpleNamespace(
                nucleos_fisicos=8,
                ram_total_gb=32.0,
                gtt_disponible_gb=8.0,
                tiene_aceleracion_gpu=True,
                hash_hardware="hw_test_mm",
            )

            def _fake_sd_runner(cmd: list[str], *, cwd: Path, timeout_s: float = 180.0):
                del cwd, timeout_s
                if "--help" in cmd:
                    return subprocess.CompletedProcess(
                        cmd, 0, "sd-cli version 1.5.0\n  -m, --model\n  -p, --prompt\n  --vae-tiling\n  -o, --output\n", ""
                    )
                if "-o" in cmd:
                    out_path = Path(cmd[cmd.index("-o") + 1])
                    png_bytes, _ = generar_png_cuadrantes_seed(123, width=512, height=512)
                    out_path.write_bytes(png_bytes)
                return subprocess.CompletedProcess(cmd, 0, "ok", "")

            res_bar = ejecutar_barrido_motor(
                "stable-diffusion-cpp",
                "realisticVisionV60B1_v51HyperVAE-Q8_0",
                modelo_sd,
                hw=hw_fake,
                directorio_datos=datos_dir,
                ejecutor_cmd=_fake_sd_runner,
                raices_busqueda=(raiz,),
            )
            self.assertTrue(res_bar.exito)
            self.assertIn("backend", res_bar.config_optima)
            self.assertGreaterEqual(res_bar.metricas["total_flags_help"], 3)

            res_test = ejecutar_test_multimodal_motor(
                "stable-diffusion-cpp",
                "realisticVisionV60B1_v51HyperVAE-Q8_0",
                modelo_sd,
                seeds=(101, 202),
                config_hw=res_bar.config_optima,
                hw=hw_fake,
                directorio_datos=datos_dir,
                ejecutor_cmd=_fake_sd_runner,
                raices_busqueda=(raiz,),
            )
            self.assertTrue(res_test["ok"])
            self.assertEqual(res_test["modalidad"], "difusion")
            self.assertEqual(res_test["score_fiable"], 100.0)

            almacen = AlmacenEvaluacionV2(datos_dir / "evaluacion_v2.db")
            filas_mm = almacen.obtener_ultimos_multimodales(modalidad="difusion")
            self.assertEqual(len(filas_mm), 1)
            self.assertEqual(filas_mm[0]["modelo_id"], "realisticVisionV60B1_v51HyperVAE-Q8_0")
            perf = almacen.obtener_ultimo_perfil_global_motor("hw_test_mm", motor_id="stable-diffusion-cpp")
            self.assertIsNotNone(perf)

            # Motor no instalado debe fallar con FileNotFoundError claro
            with self.assertRaises(FileNotFoundError):
                ejecutar_barrido_motor(
                    "ocr-dedicado",
                    "deepseek-ocr-Q4_K_M",
                    modelo_sd,
                    hw=hw_fake,
                    directorio_datos=datos_dir,
                    raices_busqueda=(raiz,),
                )

    def test_asr_tar_bz2_windows_y_ocr_ollama_portable_descargable(self) -> None:
        rel_sherpa = {
            "tag_name": "v2.0.4",
            "assets": [
                {
                    "name": "sherpa-onnx-v2.0.4-win-x64-jni.tar.bz2",
                    "browser_download_url": "https://example.invalid/jni.tar.bz2",
                },
                {
                    "name": "sherpa-onnx-v2.0.4-win-x64-shared-MD-Release-no-tts.tar.bz2",
                    "browser_download_url": "https://example.invalid/shared.tar.bz2",
                    "digest": "sha256:" + "c" * 64,
                },
            ],
        }
        sel = seleccionar_asset_release("asr-dedicado", rel_sherpa, sistema="Windows", usar_vulkan=True)
        self.assertIsNotNone(sel)
        self.assertEqual(sel.nombre_archivo, "sherpa-onnx-v2.0.4-win-x64-shared-MD-Release-no-tts.tar.bz2")
        self.assertEqual(sel.sha256_esperado, "c" * 64)

        self.assertTrue(CATALOGO_MOTORES["ocr-dedicado"].descargable_auto)
        self.assertEqual(CATALOGO_MOTORES["ocr-dedicado"].repo_origen, "ollama/ollama")
        rel_ollama = {
            "tag_name": "v0.14.0",
            "assets": [
                {"name": "OllamaSetup.exe", "browser_download_url": "https://example.invalid/setup.exe"},
                {"name": "ollama-windows-amd64-rocm.zip", "browser_download_url": "https://example.invalid/rocm.zip"},
                {"name": "ollama-windows-arm64.zip", "browser_download_url": "https://example.invalid/arm64.zip"},
                {
                    "name": "ollama-windows-amd64.zip",
                    "browser_download_url": "https://example.invalid/ollama-win.zip",
                    "digest": "sha256:" + "d" * 64,
                },
                {"name": "ollama-linux-amd64-rocm.tgz", "browser_download_url": "https://example.invalid/lin-rocm.tgz"},
                {
                    "name": "ollama-linux-amd64.tgz",
                    "browser_download_url": "https://example.invalid/ollama-lin.tgz",
                    "digest": "sha256:" + "e" * 64,
                },
                {"name": "Ollama-darwin.zip", "browser_download_url": "https://example.invalid/ollama-gui.zip"},
                {
                    "name": "ollama-darwin.tgz",
                    "browser_download_url": "https://example.invalid/ollama-mac.tgz",
                    "digest": "sha256:" + "f" * 64,
                },
            ],
        }
        sel_ocr_win = seleccionar_asset_release("ocr-dedicado", rel_ollama, sistema="Windows", usar_vulkan=True)
        self.assertIsNotNone(sel_ocr_win)
        self.assertEqual(sel_ocr_win.nombre_archivo, "ollama-windows-amd64.zip")
        self.assertEqual(sel_ocr_win.sha256_esperado, "d" * 64)

        sel_ocr_lin = seleccionar_asset_release("ocr-dedicado", rel_ollama, sistema="Linux", usar_vulkan=True)
        self.assertIsNotNone(sel_ocr_lin)
        self.assertEqual(sel_ocr_lin.nombre_archivo, "ollama-linux-amd64.tgz")

        sel_ocr_mac = seleccionar_asset_release("ocr-dedicado", rel_ollama, sistema="Darwin", usar_vulkan=True)
        self.assertIsNotNone(sel_ocr_mac)
        self.assertEqual(sel_ocr_mac.nombre_archivo, "ollama-darwin.tgz")

        with tempfile.TemporaryDirectory() as tmp:
            nested = Path(tmp) / "asr-dedicado" / "sherpa-onnx-v2.0.4" / "bin"
            nested.mkdir(parents=True)
            bin_name = "sherpa-onnx-offline.exe" if Path("C:/").exists() else "sherpa-onnx-offline"
            (nested / bin_name).write_bytes(b"FAKE")

            ocr_dir = Path(tmp) / "ocr-dedicado"
            ocr_dir.mkdir(parents=True)
            ocr_bin = "ollama.exe" if Path("C:/").exists() else "ollama"
            (ocr_dir / ocr_bin).write_bytes(b"FAKE_OLLAMA")

            est = {m["id"]: m for m in listar_motores_con_estado((Path(tmp),))}
            self.assertTrue(est["asr-dedicado"]["instalado"])
            self.assertTrue(est["ocr-dedicado"]["instalado"])
            self.assertTrue(est["ocr-dedicado"]["descargable_auto"])

    def test_ocr_rechaza_paquete_mlx_y_verifica_ejecutable_post_extraccion(self) -> None:
        rel_mlx_y_std = {
            "tag_name": "v0.40.26",
            "assets": [
                {
                    "name": "ollama-windows-amd64-mlx.zip",
                    "browser_download_url": "https://example.invalid/ollama-mlx.zip",
                },
                {
                    "name": "ollama-windows-amd64-cuda.zip",
                    "browser_download_url": "https://example.invalid/ollama-cuda.zip",
                },
                {
                    "name": "ollama-windows-amd64.zip",
                    "browser_download_url": "https://example.invalid/ollama-std.zip",
                    "digest": "sha256:" + "1" * 64,
                },
            ],
        }
        sel = seleccionar_asset_release("ocr-dedicado", rel_mlx_y_std, sistema="Windows", usar_vulkan=True)
        self.assertIsNotNone(sel)
        self.assertEqual(sel.nombre_archivo, "ollama-windows-amd64.zip")

        rel_solo_mlx = {
            "tag_name": "v0.40.26-mlx",
            "assets": [
                {
                    "name": "ollama-windows-amd64-mlx.zip",
                    "browser_download_url": "https://example.invalid/ollama-mlx.zip",
                },
            ],
        }
        self.assertIsNone(
            seleccionar_asset_release("ocr-dedicado", rel_solo_mlx, sistema="Windows", usar_vulkan=True)
        )

        # Si el ZIP descargado no contiene ollama.exe / ollama, debe fallar en lugar de marcarse instalado
        with tempfile.TemporaryDirectory() as tmp:
            dir_cpu = Path(tmp) / "cpu"
            dir_gpu = Path(tmp) / "gpu"

            def _fake_download(*, url, ruta_destino, **_kw):
                del url
                with zipfile.ZipFile(ruta_destino, "w") as zf:
                    zf.writestr("README_MLX.txt", "solo librerias MLX sin ejecutable")

            with (
                mock.patch.object(mod_descargador, "DIRECTORIO_BINARIOS_CPU", dir_cpu),
                mock.patch.object(mod_descargador, "DIRECTORIO_BINARIOS_GPU", dir_gpu),
                mock.patch.object(mod_descargador.DescargadorSeguro, "descargar_archivo", side_effect=_fake_download),
            ):
                with self.assertRaises(RuntimeError) as ctx_err:
                    descargar_y_desplegar_motor(
                        "ocr-dedicado",
                        forzar_cpu=True,
                        fetcher=lambda _repo, _t: rel_mlx_y_std,
                    )
                self.assertIn("no contiene el ejecutable esperado", str(ctx_err.exception))


if __name__ == "__main__":
    unittest.main()
