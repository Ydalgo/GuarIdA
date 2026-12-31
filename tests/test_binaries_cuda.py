# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from guarida_manager.downloader.binaries import GestorBinariosLlama


class TestBinariosCuda(unittest.TestCase):
    @patch("guarida_manager.downloader.binaries.platform.system", return_value="Windows")
    @patch("guarida_manager.downloader.binaries.detectar_soporte_cuda", return_value=True)
    @patch("guarida_manager.downloader.binaries.detectar_soporte_vulkan", return_value=True)
    def test_resuelve_cuda_y_cudart_en_windows_nvidia(self, _vk: MagicMock, _cu: MagicMock, _sys: MagicMock) -> None:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GUARIDA_BACKEND_PREFERIDO", None)
            perfil = GestorBinariosLlama.resolver_perfil_sistema(build_tag="b13132")
            self.assertTrue(perfil.es_cuda)
            self.assertFalse(perfil.es_vulkan)
            self.assertEqual(perfil.nombre_archivo, "llama-b13132-bin-win-cuda-12.4-x64.zip")
            self.assertEqual(perfil.nombre_archivo_extra, "cudart-llama-bin-win-cuda-12.4-x64.zip")
            self.assertIn("cudart-llama-bin-win-cuda-12.4-x64.zip", perfil.url_descarga_extra or "")

    @patch("guarida_manager.downloader.binaries.platform.system", return_value="Windows")
    @patch("guarida_manager.downloader.binaries.detectar_soporte_cuda", return_value=True)
    @patch("guarida_manager.downloader.binaries.detectar_soporte_vulkan", return_value=True)
    def test_respeta_forzar_vulkan_y_env(self, _vk: MagicMock, _cu: MagicMock, _sys: MagicMock) -> None:
        perfil = GestorBinariosLlama.resolver_perfil_sistema(build_tag="b13132", forzar_vulkan=True)
        self.assertFalse(perfil.es_cuda)
        self.assertTrue(perfil.es_vulkan)
        self.assertEqual(perfil.nombre_archivo, "llama-b13132-bin-win-vulkan-x64.zip")

        with patch.dict(os.environ, {"GUARIDA_BACKEND_PREFERIDO": "vulkan"}):
            perfil_env = GestorBinariosLlama.resolver_perfil_sistema(build_tag="b13132")
            self.assertFalse(perfil_env.es_cuda)
            self.assertTrue(perfil_env.es_vulkan)

    @patch("guarida_manager.downloader.binaries.platform.system", return_value="Windows")
    @patch("guarida_manager.downloader.binaries.detectar_soporte_cuda", return_value=True)
    @patch("guarida_manager.downloader.binaries.detectar_soporte_vulkan", return_value=True)
    def test_descarga_cuda_y_extrae_cudart(self, _vk: MagicMock, _cu: MagicMock, _sys: MagicMock) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "gpu"
            perfil = GestorBinariosLlama.resolver_perfil_sistema(build_tag="b13132")
            perfil = perfil.__class__(
                **{**perfil.__dict__, "directorio_destino": dest}
            )

            def fake_download(url: str, ruta_destino: Path, **_kwargs) -> None:
                ruta_destino.parent.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(ruta_destino, "w") as zf:
                    if "cudart" in url:
                        zf.writestr("cudart64_12.dll", b"cudart")
                        zf.writestr("cublas64_12.dll", b"cublas")
                    else:
                        zf.writestr("llama-server.exe", b"exe")

            cache = MagicMock()
            with patch(
                "guarida_manager.downloader.binaries.DescargadorSeguro.descargar_archivo",
                side_effect=fake_download,
            ):
                exe = GestorBinariosLlama.descargar_y_desplegar(
                    perfil=perfil,
                    callback_progreso=lambda _m, _p: None,
                    gestor_cache=cache,
                )
            self.assertTrue(exe.exists())
            self.assertTrue((dest / "cudart64_12.dll").exists())
            self.assertTrue((dest / "cublas64_12.dll").exists())
            cache.registrar_modulo_instalado.assert_called_once_with("llama-server-cuda")

    @patch("guarida_manager.downloader.binaries.platform.system", return_value="Windows")
    @patch("guarida_manager.downloader.binaries.detectar_soporte_cuda", return_value=True)
    @patch("guarida_manager.downloader.binaries.detectar_soporte_vulkan", return_value=True)
    def test_fallback_a_vulkan_si_cuda_falla(self, _vk: MagicMock, _cu: MagicMock, _sys: MagicMock) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "gpu"
            perfil_cuda = GestorBinariosLlama.resolver_perfil_sistema(build_tag="b13132")
            perfil_cuda = perfil_cuda.__class__(
                **{**perfil_cuda.__dict__, "directorio_destino": dest}
            )

            llamadas: list[str] = []

            def fake_download(url: str, ruta_destino: Path, **_kwargs) -> None:
                llamadas.append(url)
                if "cuda" in url:
                    raise RuntimeError("404 CUDA asset not found")
                ruta_destino.parent.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(ruta_destino, "w") as zf:
                    zf.writestr("llama-server.exe", b"vk-exe")

            cache = MagicMock()
            with patch(
                "guarida_manager.downloader.binaries.DescargadorSeguro.descargar_archivo",
                side_effect=fake_download,
            ), patch.object(
                GestorBinariosLlama,
                "resolver_perfil_sistema",
                wraps=GestorBinariosLlama.resolver_perfil_sistema,
            ):
                with patch("guarida_manager.downloader.binaries.DIRECTORIO_BINARIOS_GPU", dest):
                    exe = GestorBinariosLlama.descargar_y_desplegar(
                        perfil=perfil_cuda,
                        callback_progreso=lambda _m, _p: None,
                        gestor_cache=cache,
                    )
            self.assertTrue(exe.exists())
            self.assertTrue(any("cuda" in u for u in llamadas))
            self.assertTrue(any("vulkan" in u for u in llamadas))
            cache.registrar_modulo_instalado.assert_called_once_with("llama-server-vulkan")

    @patch("guarida_manager.downloader.binaries.platform.system", return_value="Windows")
    @patch("guarida_manager.downloader.binaries.detectar_soporte_cuda", return_value=True)
    @patch("guarida_manager.downloader.binaries.detectar_soporte_vulkan", return_value=True)
    def test_comprobar_actualizacion_detecta_rama_cuda_alternativa_y_cudart(
        self, _vk: MagicMock, _cu: MagicMock, _sys: MagicMock
    ) -> None:
        release = {
            "tag_name": "b14000",
            "html_url": "https://github.com/ggml-org/llama.cpp/releases/tag/b14000",
            "assets": [
                {
                    "name": "llama-b14000-bin-win-cuda-13.1-x64.zip",
                    "browser_download_url": "https://example/llama-cuda-13.1.zip",
                    "digest": "sha256:aaa111",
                },
                {
                    "name": "cudart-llama-bin-win-cuda-13.1-x64.zip",
                    "browser_download_url": "https://example/cudart-13.1.zip",
                    "digest": "sha256:bbb222",
                },
            ],
        }
        with patch.dict(os.environ, {"GUARIDA_MODO_OFFLINE": "0"}, clear=False):
            res = GestorBinariosLlama.comprobar_actualizacion_online(
                version_instalada="b13132",
                fetch_json=lambda _u, _t: release,
            )
        self.assertTrue(res["hay_actualizacion"])
        self.assertEqual(res["backend"], "cuda")
        self.assertEqual(res["nombre_archivo"], "llama-b14000-bin-win-cuda-13.1-x64.zip")
        self.assertEqual(res["nombre_cudart"], "cudart-llama-bin-win-cuda-13.1-x64.zip")
        self.assertEqual(res["sha256_remoto"], "aaa111")
        self.assertEqual(res["sha256_cudart"], "bbb222")


if __name__ == "__main__":
    unittest.main()
