# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from guarida_manager.cache import GestorCache
from guarida_manager.downloader.binaries import GestorBinariosLlama
from guarida_manager.downloader.tools import EstadoHerramienta, GestorHerramientasBunker
from guarida_manager.tuning.capacidades import CapacidadesBinario, DescubridorCapacidades, InfoFlag
from guarida_manager.web.server import ControladorWebGuarida


class TestActualizacionesOnline(unittest.TestCase):
    def test_detecta_nueva_version_llama_y_extrae_sha256(self):
        perfil = GestorBinariosLlama.resolver_perfil_sistema(build_tag="b13500")
        fake_release = {
            "tag_name": "b13500",
            "html_url": "https://github.com/ggml-org/llama.cpp/releases/tag/b13500",
            "assets": [
                {
                    "name": perfil.nombre_archivo,
                    "browser_download_url": f"https://example.invalid/{perfil.nombre_archivo}",
                    "digest": "sha256:abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789",
                }
            ],
        }
        with patch.dict(os.environ, {"GUARIDA_MODO_OFFLINE": "0"}):
            res = GestorBinariosLlama.comprobar_actualizacion_online(
                version_instalada="version: 12823 (abc)",
                fetch_json=lambda _u, _t: fake_release,
            )
        self.assertTrue(res["comprobado"])
        self.assertTrue(res["hay_actualizacion"])
        self.assertEqual(res["version_remota"], "b13500")
        self.assertEqual(
            res["sha256_remoto"],
            "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789",
        )

    def test_fallback_releases_cuando_latest_no_tiene_binario(self):
        perfil = GestorBinariosLlama.resolver_perfil_sistema(build_tag="b13098")
        latest_sin_assets = {
            "tag_name": "v1.1.1",
            "html_url": "https://github.com/ggml-org/llama.cpp/releases/tag/v1.1.1",
            "assets": [],
        }
        lista_releases = [
            {
                "tag_name": "b13098",
                "html_url": "https://github.com/ggml-org/llama.cpp/releases/tag/b13098",
                "assets": [
                    {
                        "name": perfil.nombre_archivo,
                        "browser_download_url": f"https://example.invalid/{perfil.nombre_archivo}",
                        "digest": "sha256:1111111111111111111111111111111111111111111111111111111111111111",
                    }
                ],
            }
        ]

        def _fake_fetch(url: str, _t: float):
            if "releases/latest" in url:
                return latest_sin_assets
            return lista_releases

        with patch.dict(os.environ, {"GUARIDA_MODO_OFFLINE": "0"}):
            res = GestorBinariosLlama.comprobar_actualizacion_online(
                version_instalada="version: 1.1.0-dev (build 12823, commit 3ab385146)",
                fetch_json=_fake_fetch,
            )
        self.assertTrue(res["comprobado"])
        self.assertTrue(res["hay_actualizacion"])
        self.assertEqual(res["version_remota"], "b13098")
        self.assertEqual(
            res["sha256_remoto"],
            "1111111111111111111111111111111111111111111111111111111111111111",
        )

    def test_respeta_modo_offline_estricto(self):
        with patch.dict(os.environ, {"GUARIDA_MODO_OFFLINE": "1"}):
            res = GestorBinariosLlama.comprobar_actualizacion_online(version_instalada="b12823")
        self.assertFalse(res["comprobado"])
        self.assertFalse(res["hay_actualizacion"])
        self.assertEqual(res["motivo"], "modo_offline")

    def test_controlador_web_expone_actualizacion_en_estado(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cache = GestorCache(
                ruta_base_datos=tmp_dir / "config.db",
                ruta_db_proyectos=tmp_dir / "proyectos.db",
                ruta_db_sesiones=tmp_dir / "sesiones.db",
            )
            ctrl = ControladorWebGuarida(gestor_cache=cache)
            perfil = GestorBinariosLlama.resolver_perfil_sistema(build_tag="b13999")
            fake_release = {
                "tag_name": "b13999",
                "html_url": "https://github.com/ggml-org/llama.cpp/releases/tag/b13999",
                "assets": [{"name": perfil.nombre_archivo, "browser_download_url": "https://example.invalid/x.zip"}],
            }
            est_fake = [
                EstadoHerramienta(
                    id="llama-server",
                    nombre="llama-server",
                    instalada=True,
                    es_critica=True,
                    ruta=tmp_dir / "llama-server.exe",
                    version="version: 12823",
                    descripcion="demo",
                )
            ]
            with patch.dict(os.environ, {"GUARIDA_MODO_OFFLINE": "0"}), \
                 patch.object(GestorHerramientasBunker, "verificar_todas_herramientas", return_value=est_fake):
                res = ctrl.comprobar_actualizaciones_sistema(fetch_json=lambda _u, _t: fake_release)

            self.assertTrue(res["hay_actualizaciones"])
            estado = ctrl.obtener_estado_sistema()
            self.assertIsNotNone(estado["actualizaciones"])
            self.assertTrue(estado["actualizaciones"]["hay_actualizaciones"])

    def test_actualizacion_promociona_si_mejora_y_detecta_flags_nuevos(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            dir_bin = tmp_dir / "binarios_gpu"
            dir_bin.mkdir(parents=True, exist_ok=True)
            exe_name = "llama-server.exe" if os.name == "nt" else "llama-server"
            ruta_bin = dir_bin / exe_name
            ruta_bin.write_bytes(b"BIN_V1_12823")

            cache = GestorCache(
                ruta_base_datos=tmp_dir / "config.db",
                ruta_db_proyectos=tmp_dir / "proyectos.db",
                ruta_db_sesiones=tmp_dir / "sesiones.db",
            )

            def _fake_descubrir(ruta, gestor_cache=None):
                contenido = Path(ruta).read_bytes()
                if b"V2_13500" in contenido:
                    return CapacidadesBinario(
                        sha256_binario="sha2",
                        version_build="b13500",
                        ruta_binario=str(ruta),
                        flags_soportados={
                            "--ctx-size": {"flag": "--ctx-size", "acepta_valor": True},
                            "--flash-attn": {"flag": "--flash-attn", "acepta_valor": True},
                        },
                    )
                return CapacidadesBinario(
                    sha256_binario="sha1",
                    version_build="b12823",
                    ruta_binario=str(ruta),
                    flags_soportados={"--ctx-size": {"flag": "--ctx-size", "acepta_valor": True}},
                )

            def _fake_instalar(destino: Path, _tag: str) -> Path:
                p = destino / exe_name
                p.write_bytes(b"BIN_V2_13500")
                return p

            def _fake_bench(_ruta: Path, flags: dict) -> dict:
                if "--flash-attn" in flags:
                    return {"exito": True, "tok_s": 24.0}
                return {"exito": True, "tok_s": 20.0}

            with patch.object(DescubridorCapacidades, "descubrir", side_effect=_fake_descubrir):
                res = GestorBinariosLlama.actualizar_con_validacion_y_rollback(
                    build_tag="b13500",
                    gestor_cache=cache,
                    callback_instalar=_fake_instalar,
                    callback_smoke_test=lambda _p: True,
                    callback_benchmark=_fake_bench,
                    directorio_objetivo=dir_bin,
                )

            self.assertTrue(res["promovida"])
            self.assertFalse(res["rollback_ejecutado"])
            self.assertEqual(res["version_anterior"], "b12823")
            self.assertEqual(res["version_nueva"], "b13500")
            self.assertEqual(res["flags_nuevos"], ["--flash-attn"])
            self.assertTrue(res["requiere_reafinamiento"])
            self.assertEqual(res["mejora_rendimiento_pct"], 20.0)
            self.assertEqual(ruta_bin.read_bytes(), b"BIN_V2_13500")

    def test_actualizacion_hace_rollback_si_empeora_rendimiento_o_falla_smoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            dir_bin = tmp_dir / "binarios_gpu"
            dir_bin.mkdir(parents=True, exist_ok=True)
            exe_name = "llama-server.exe" if os.name == "nt" else "llama-server"
            ruta_bin = dir_bin / exe_name
            ruta_bin.write_bytes(b"BIN_V1_12823")

            cache = GestorCache(
                ruta_base_datos=tmp_dir / "config.db",
                ruta_db_proyectos=tmp_dir / "proyectos.db",
                ruta_db_sesiones=tmp_dir / "sesiones.db",
            )

            def _fake_descubrir(ruta, gestor_cache=None):
                contenido = Path(ruta).read_bytes()
                if b"V2_LENTO" in contenido:
                    return CapacidadesBinario(
                        sha256_binario="sha2",
                        version_build="b13501",
                        ruta_binario=str(ruta),
                        flags_soportados={"--ctx-size": {"flag": "--ctx-size", "acepta_valor": True}},
                    )
                return CapacidadesBinario(
                    sha256_binario="sha1",
                    version_build="b12823",
                    ruta_binario=str(ruta),
                    flags_soportados={"--ctx-size": {"flag": "--ctx-size", "acepta_valor": True}},
                )

            def _fake_instalar(destino: Path, _tag: str) -> Path:
                p = destino / exe_name
                p.write_bytes(b"BIN_V2_LENTO")
                return p

            def _fake_bench(ruta: Path, _flags: dict) -> dict:
                if b"V2_LENTO" in Path(ruta).read_bytes():
                    return {"exito": True, "tok_s": 14.0}
                return {"exito": True, "tok_s": 20.0}

            with patch.object(DescubridorCapacidades, "descubrir", side_effect=_fake_descubrir):
                res = GestorBinariosLlama.actualizar_con_validacion_y_rollback(
                    build_tag="b13501",
                    gestor_cache=cache,
                    callback_instalar=_fake_instalar,
                    callback_smoke_test=lambda _p: True,
                    callback_benchmark=_fake_bench,
                    directorio_objetivo=dir_bin,
                )

            self.assertFalse(res["promovida"])
            self.assertTrue(res["rollback_ejecutado"])
            self.assertIn("Regresion de rendimiento", res["motivo_rollback"])
            self.assertEqual(ruta_bin.read_bytes(), b"BIN_V1_12823")

    def test_comprueba_todas_herramientas_y_radar_tecnologico(self) -> None:
        from guarida_manager.downloader.tools import EstadoHerramienta, GestorHerramientasBunker

        estados_simulados = [
            EstadoHerramienta(
                id="llama-server",
                nombre="llama-server",
                instalada=True,
                es_critica=True,
                ruta=Path("/bin/llama-server"),
                version="version: 12823",
                descripcion="llama",
            ),
            EstadoHerramienta(
                id="ripgrep",
                nombre="ripgrep",
                instalada=True,
                es_critica=False,
                ruta=Path("/bin/rg"),
                version="ripgrep 14.1.1",
                descripcion="rg",
            ),
        ]

        def _fake_fetch(url: str, _timeout: float) -> dict:
            if "llama.cpp" in url:
                return {"tag_name": "b13999", "html_url": "https://github.com/ggml-org/llama.cpp/releases/tag/b13999", "assets": []}
            if "ripgrep" in url:
                return {"tag_name": "14.2.0", "html_url": "https://github.com/BurntSushi/ripgrep/releases/tag/14.2.0"}
            return {"html_url": "https://github.com/test/repo", "pushed_at": "2026-12-08T00:00:00Z", "stargazers_count": 1200}

        with patch.object(GestorHerramientasBunker, "verificar_todas_herramientas", return_value=estados_simulados):
            res = GestorHerramientasBunker.comprobar_actualizaciones_herramientas(
                fetch_json=_fake_fetch,
                incluir_radar=True,
            )

        self.assertTrue(res["comprobado"])
        self.assertTrue(res["hay_actualizaciones"])
        por_id = {h["herramienta"]: h for h in res["herramientas"]}
        self.assertIn("llama-server", por_id)
        self.assertIn("ripgrep", por_id)
        self.assertTrue(por_id["ripgrep"]["hay_actualizacion"])
        self.assertEqual(por_id["ripgrep"]["version_remota"], "14.2.0")
        self.assertGreaterEqual(len(res["novedades_tecnologicas"]), 1)

    def test_actualizar_llama_server_detiene_servidor_antes_de_sobreescribir_dll(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import MagicMock, patch
        from guarida_manager.cache import GestorCache
        from guarida_manager.downloader.binaries import GestorBinariosLlama
        from guarida_manager.web.server import ControladorWebGuarida

        orden_llamadas: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "upd.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache)
            ctrl.modo_bunker_cerrado = False
            ctrl.modelo_activo_id = "qwen3-4b-q4"
            ctrl.gestor_server = MagicMock()
            ctrl.gestor_server.esta_activo.return_value = True
            ctrl.gestor_server.detener_servidor.side_effect = lambda: orden_llamadas.append("detener")

            def _fake_update(**_kwargs):
                orden_llamadas.append("actualizar")
                return {
                    "promovida": True,
                    "version_nueva": "b13335",
                    "flags_nuevos": [],
                    "requiere_reafinamiento": False,
                }

            ctrl.configurar_modo_bunker(modo="abierto")
            try:
                with patch.object(GestorBinariosLlama, "actualizar_con_validacion_y_rollback", side_effect=_fake_update), \
                     patch.object(ctrl, "iniciar_motor", side_effect=lambda mid: orden_llamadas.append(f"iniciar:{mid}")):
                    res = ctrl.actualizar_llama_server(build_tag="b13335")
            finally:
                ctrl.configurar_modo_bunker(modo="cerrado")

        self.assertTrue(res["promovida"])
        self.assertEqual(orden_llamadas, ["detener", "actualizar", "iniciar:qwen3-4b-q4"])

    def test_persiste_actualizaciones_pendientes_entre_reinicios(self):
        import tempfile
        from pathlib import Path
        from guarida_manager.cache import GestorCache
        from guarida_manager.web.server import ControladorWebGuarida

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "persist.db"
            cache1 = GestorCache(db_path)
            ctrl1 = ControladorWebGuarida(gestor_cache=cache1)
            ctrl1.modo_bunker_cerrado = False

            def _fake_fetch(url: str, _timeout: float) -> dict:
                if "llama.cpp" in url:
                    return {"tag_name": "b13335", "html_url": "https://github.com/ggml-org/llama.cpp/releases/tag/b13335", "assets": []}
                return {"tag_name": "16.0.0", "html_url": "https://github.com/test/repo"}

            ctrl1.comprobar_actualizaciones_sistema(fetch_json=_fake_fetch)

            cache2 = GestorCache(db_path)
            ctrl2 = ControladorWebGuarida(gestor_cache=cache2)
            self.assertIsNotNone(ctrl2._ultimas_actualizaciones)
            self.assertTrue(ctrl2._ultimas_actualizaciones.get("comprobado"))

    def test_despliegue_paquete_en_subcarpeta_copia_todas_las_dlls(self):
        import tempfile
        import zipfile
        from pathlib import Path
        from guarida_manager.downloader.binaries import GestorBinariosLlama

        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            dir_dest = raiz / "gpu"
            dir_dest.mkdir(parents=True)
            (dir_dest / "llama-server.exe").write_bytes(b"old-exe")
            (dir_dest / "obsoleta.dll").write_bytes(b"old-dll")

            ruta_zip = raiz / "llama-b13335-win.zip"
            with zipfile.ZipFile(ruta_zip, "w") as zf:
                zf.writestr("build/bin/llama-server.exe", b"new-exe")
                zf.writestr("build/bin/llama-common.dll", b"new-common-dll")
                zf.writestr("build/bin/ggml-vulkan.dll", b"new-vulkan-dll")

            exe = GestorBinariosLlama._desplegar_paquete_comprimido(
                archivo_comprimido=ruta_zip,
                directorio_destino=dir_dest,
                nombre_ejecutable="llama-server.exe",
                sistema_operativo="Windows",
                limpiar_previos=True,
            )

            self.assertEqual(exe, dir_dest / "llama-server.exe")
            self.assertEqual((dir_dest / "llama-server.exe").read_bytes(), b"new-exe")
            self.assertEqual((dir_dest / "llama-common.dll").read_bytes(), b"new-common-dll")
            self.assertEqual((dir_dest / "ggml-vulkan.dll").read_bytes(), b"new-vulkan-dll")
            self.assertFalse((dir_dest / "obsoleta.dll").exists())

    def test_rollback_preserva_dlls_si_archivo_esta_bloqueado(self):
        import tempfile
        import zipfile
        from pathlib import Path
        from unittest.mock import patch
        from guarida_manager.cache import GestorCache
        from guarida_manager.downloader.binaries import GestorBinariosLlama

        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            dir_dest = raiz / "gpu"
            dir_dest.mkdir(parents=True)
            (dir_dest / "llama-server.exe").write_bytes(b"v1-exe")
            (dir_dest / "llama-common.dll").write_bytes(b"v1-common-dll")

            ruta_zip = raiz / "llama-b13335-win.zip"
            with zipfile.ZipFile(ruta_zip, "w") as zf:
                zf.writestr("llama-server.exe", b"v2-exe")
                zf.writestr("llama-common.dll", b"v2-common-dll")

            cache = GestorCache(raiz / "cache.db")

            def _instalar_bloqueado(dest: Path, _tag: str) -> Path:
                with patch.object(
                    GestorBinariosLlama,
                    "_verificar_archivos_desbloqueados",
                    side_effect=PermissionError("Archivo bloqueado en uso"),
                ):
                    return GestorBinariosLlama._desplegar_paquete_comprimido(
                        archivo_comprimido=ruta_zip,
                        directorio_destino=dest,
                        nombre_ejecutable="llama-server.exe",
                        sistema_operativo="Windows",
                        limpiar_previos=True,
                    )

            res = GestorBinariosLlama.actualizar_con_validacion_y_rollback(
                build_tag="b13335",
                gestor_cache=cache,
                callback_instalar=_instalar_bloqueado,
                directorio_objetivo=dir_dest,
            )

            self.assertFalse(res["promovida"])
            self.assertTrue(res["rollback_ejecutado"])
            self.assertIn("bloqueado", res["motivo_rollback"].lower())
            self.assertEqual((dir_dest / "llama-server.exe").read_bytes(), b"v1-exe")
            self.assertEqual((dir_dest / "llama-common.dll").read_bytes(), b"v1-common-dll")

    def test_ejecutar_binario_sin_popups_registra_error_dll_en_log(self):
        import subprocess
        from unittest.mock import patch
        from guarida_manager.engine.server import ejecutar_binario_sin_popups

        fake_proc = subprocess.CompletedProcess(
            args=["llama-server.exe", "--version"],
            returncode=-1073741515,
            stdout="",
            stderr="",
        )
        with patch("guarida_manager.engine.server.subprocess.run", return_value=fake_proc):
            with self.assertLogs("guarida.binarios", level="ERROR") as cm:
                res = ejecutar_binario_sin_popups(["llama-server.exe", "--version"])

        self.assertEqual(res.returncode, -1073741515)
        self.assertTrue(any("0xC0000135" in msg or "STATUS_DLL_NOT_FOUND" in msg for msg in cm.output))


if __name__ == "__main__":
    unittest.main()
