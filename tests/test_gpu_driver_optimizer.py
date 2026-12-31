# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias para diagnostico y optimizacion segura de controladores GPU."""

from __future__ import annotations

import json
import tempfile
import unittest
from http import HTTPStatus
from pathlib import Path
from typing import Self
from unittest import mock

from guarida_manager import gpu_driver_optimizer as gdo
from guarida_manager.web.routes import integrations as routes_integrations


class _FakeRegKey:
    def __init__(self, store: dict[str, str]) -> None:
        self.store = store

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> bool:
        return False


class _FakeHandler:
    def __init__(self) -> None:
        self.controlador = None
        self.status = None
        self.payload = None

    def _enviar_json(self, status: HTTPStatus, payload: object) -> None:
        self.status = status
        self.payload = payload


class TestGpuDriverOptimizer(unittest.TestCase):
    def test_clasificacion_fabricantes_y_fechas(self) -> None:
        self.assertEqual(gdo._clasificar_fabricante("Intel Corporation", "Intel(R) Iris(R) Xe Graphics"), "intel")
        self.assertEqual(gdo._clasificar_fabricante("NVIDIA", "NVIDIA GeForce RTX 4070"), "nvidia")
        self.assertEqual(gdo._clasificar_fabricante("Advanced Micro Devices, Inc.", "AMD Radeon RX 7800 XT"), "amd")
        self.assertEqual(gdo._clasificar_fabricante("Microsoft", "Microsoft Basic Display Adapter"), "microsoft_basico")

        iso, dias = gdo._parsear_fecha_driver_windows("1-15-2022")
        self.assertEqual(iso, "2022-01-15")
        self.assertIsNotNone(dias)
        self.assertGreater(dias or 0, 180)
        self.assertEqual(gdo._parsear_fecha_driver_windows("invalida"), (None, None))

    def test_fusion_preferencia_gpu_preserva_otras_banderas(self) -> None:
        self.assertEqual(gdo._fusionar_gpu_preference_alto_rendimiento(None), "GpuPreference=2;")
        self.assertEqual(
            gdo._fusionar_gpu_preference_alto_rendimiento("SwapEffectUpgradeEnable=1;"),
            "SwapEffectUpgradeEnable=1;GpuPreference=2;",
        )
        self.assertEqual(
            gdo._fusionar_gpu_preference_alto_rendimiento("SwapEffectUpgradeEnable=1;GpuPreference=1;"),
            "SwapEffectUpgradeEnable=1;GpuPreference=2;",
        )
        self.assertTrue(gdo._tiene_gpu_preference_2("SwapEffectUpgradeEnable=1;GpuPreference=2;"))
        self.assertFalse(gdo._tiene_gpu_preference_2("GpuPreference=1;"))

    def test_localizar_ejecutables_excluye_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "binarios" / "gpu").mkdir(parents=True)
            (raiz / "binarios" / ".rollback_gpu").mkdir(parents=True)
            (raiz / "binarios" / "sd").mkdir(parents=True)
            (raiz / "binarios" / "gpu" / "llama-server.exe").write_bytes(b"MZ")
            (raiz / "binarios" / "gpu" / "otro.exe").write_bytes(b"MZ")
            (raiz / "binarios" / ".rollback_gpu" / "llama-server.exe").write_bytes(b"MZ")
            (raiz / "binarios" / "sd" / "sd-server.exe").write_bytes(b"MZ")

            hallados = gdo.localizar_ejecutables_motores_gpu(raiz)
            nombres = sorted(p.name for p in hallados)
            self.assertEqual(nombres, ["llama-server.exe", "sd-server.exe"])

    def test_construir_entorno_gpu_por_backend_sin_pisar_usuario(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_vk = gdo.construir_entorno_gpu_motor("vulkan", gpu_index=0, env_base={"PATH": "x"})
            self.assertEqual(env_vk["GGML_VK_VISIBLE_DEVICES"], "0")
            self.assertNotIn("GGML_VK_DISABLE_F16", env_vk)

            env_vk_f16 = gdo.construir_entorno_gpu_motor("vulkan", desactivar_f16=True, env_base={})
            self.assertEqual(env_vk_f16["GGML_VK_DISABLE_F16"], "1")

            env_cuda = gdo.construir_entorno_gpu_motor(
                "cuda",
                gpu_index=1,
                directorio_cache=Path(tmp),
                env_base={"CUDA_VISIBLE_DEVICES": "0"},
            )
            # Respeta el override explicito del usuario
            self.assertEqual(env_cuda["CUDA_VISIBLE_DEVICES"], "0")
            self.assertEqual(env_cuda["CUDA_DEVICE_ORDER"], "PCI_BUS_ID")
            self.assertEqual(env_cuda["CUDA_CACHE_MAXSIZE"], "2147483648")
            self.assertTrue(Path(env_cuda["CUDA_CACHE_PATH"]).is_dir())

            env_rocm = gdo.construir_entorno_gpu_motor("rocm", gpu_index=0, env_base={})
            self.assertEqual(env_rocm["ROCR_VISIBLE_DEVICES"], "0")
            self.assertEqual(env_rocm["GPU_MAX_ALLOC_PERCENT"], "100")

    def test_aplicar_y_revertir_preferencias_gpu_con_winreg_mock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            exe1 = raiz / "binarios" / "gpu" / "llama-server.exe"
            exe2 = raiz / "binarios" / "gpu" / "llama-bench.exe"
            exe1.parent.mkdir(parents=True)
            exe1.write_bytes(b"MZ")
            exe2.write_bytes(b"MZ")

            store: dict[str, str] = {str(exe2.resolve()): "SwapEffectUpgradeEnable=1;GpuPreference=1;"}

            class _FakeWinreg:
                HKEY_CURRENT_USER = 1
                KEY_READ = 1
                REG_SZ = 1

                @staticmethod
                def CreateKey(_root: int, _sub: str) -> _FakeRegKey:
                    return _FakeRegKey(store)

                @staticmethod
                def OpenKey(_root: int, _sub: str, *_args: object) -> _FakeRegKey:
                    return _FakeRegKey(store)

                @staticmethod
                def EnumValue(key: _FakeRegKey, idx: int) -> tuple[str, str, int]:
                    items = list(key.store.items())
                    if idx >= len(items):
                        raise OSError("EOF")
                    return items[idx][0], items[idx][1], 1

                @staticmethod
                def SetValueEx(key: _FakeRegKey, name: str, _res: int, _typ: int, val: str) -> None:
                    key.store[name] = val

                @staticmethod
                def DeleteValue(key: _FakeRegKey, name: str) -> None:
                    if name not in key.store:
                        raise OSError("missing")
                    del key.store[name]

            with (
                mock.patch.object(gdo.platform, "system", return_value="Windows"),
                mock.patch.dict("sys.modules", {"winreg": _FakeWinreg}),
            ):
                res_ap = gdo.aplicar_preferencia_gpu_alto_rendimiento(raiz)
                self.assertTrue(res_ap["ok"])
                self.assertEqual(len(res_ap["aplicados"]), 2)
                self.assertEqual(store[str(exe1.resolve())], "GpuPreference=2;")
                self.assertEqual(store[str(exe2.resolve())], "SwapEffectUpgradeEnable=1;GpuPreference=2;")

                # Idempotencia: segunda aplicacion no reescribe nada
                res_ap2 = gdo.aplicar_preferencia_gpu_alto_rendimiento(raiz)
                self.assertEqual(res_ap2["aplicados"], [])
                self.assertEqual(len(res_ap2["ya_configurados"]), 2)

                # Respaldo existe con los valores previos exactos
                backup = json.loads((raiz / "datos" / "backup_gpu_prefs_usuario.json").read_text(encoding="utf-8"))
                self.assertIsNone(backup["valores_previos"][str(exe1.resolve())])
                self.assertEqual(backup["valores_previos"][str(exe2.resolve())], "SwapEffectUpgradeEnable=1;GpuPreference=1;")

                # Reversion limpia
                res_rev = gdo.aplicar_preferencia_gpu_alto_rendimiento(raiz, revertir=True)
                self.assertTrue(res_rev["ok"])
                self.assertNotIn(str(exe1.resolve()), store)
                self.assertEqual(store[str(exe2.resolve())], "SwapEffectUpgradeEnable=1;GpuPreference=1;")

    def test_diagnostico_emite_recomendaciones_nvidia_y_rutas_http(self) -> None:
        fake_drivers = [
            {
                "indice_registro": "0000",
                "nombre": "NVIDIA GeForce RTX 4070",
                "fabricante": "nvidia",
                "proveedor": "NVIDIA",
                "version": "31.0.15.3623",
                "fecha_raw": "6-10-2023",
                "fecha_iso": "2023-06-10",
                "antiguedad_dias": 900,
                "desactualizado": True,
                "url_oficial": "https://www.nvidia.com/Download/index.aspx",
            }
        ]
        with (
            mock.patch.object(gdo, "listar_controladores_gpu_windows", return_value=fake_drivers),
            mock.patch.object(gdo, "localizar_ejecutables_motores_gpu", return_value=[Path("C:/bin/llama-server.exe")]),
            mock.patch.object(gdo, "leer_preferencias_gpu_usuario", return_value={}),
            mock.patch.object(gdo, "diagnosticar_gpu_y_tdr", return_value={"soportado": True, "tdr_delay_s": 30, "tdr_bajo_para_ia": False}),
        ):
            diag = gdo.diagnosticar_controladores_gpu()
            ids = {r["id"] for r in diag["recomendaciones"]}
            self.assertIn("win_gpu_pref_alto_rendimiento", ids)
            self.assertIn("nvidia_no_sysmem_fallback", ids)
            self.assertIn("driver_antiguo_nvidia_0000", ids)

            h = _FakeHandler()
            self.assertTrue(routes_integrations.manejar_get(h, "/api/system/gpu-drivers", {}))
            self.assertEqual(h.status, HTTPStatus.OK)
            self.assertIn("controladores", h.payload)

        with mock.patch.object(gdo, "aplicar_preferencia_gpu_alto_rendimiento", return_value={"ok": True, "aplicados": ["llama-server.exe"]}):
            h2 = _FakeHandler()
            self.assertTrue(routes_integrations.manejar_post(h2, "/api/system/gpu-drivers/optimize", {"revertir": False}))
            self.assertEqual(h2.status, HTTPStatus.OK)
            self.assertTrue(h2.payload["ok"])


if __name__ == "__main__":
    unittest.main()
