# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias del registro multimotor y planificador de barrido/tests."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from guarida_manager.evaluacion_v2.generador_seed import generar_png_cuadrantes_seed
from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2
from guarida_manager.motores import (
    CATALOGO_MOTORES,
    definir_bateria_tests_motor,
    ejecutar_barrido_motor,
    ejecutar_test_multimodal_motor,
    generar_plan_barrido_hardware,
    listar_motores_con_estado,
    resolver_motor_para_modelo,
    seleccionar_asset_release,
)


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
        estados = {m["id"]: m for m in listar_motores_con_estado()}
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


if __name__ == "__main__":
    unittest.main()
