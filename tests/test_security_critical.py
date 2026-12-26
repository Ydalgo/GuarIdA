# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import io
import json
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from guarida_manager.cache import GestorCache
from guarida_manager.downloader.binaries import (
    GestorBinariosLlama,
    PerfilBinarioLlama,
    extraer_tar_seguro,
    extraer_zip_seguro,
)
from guarida_manager.downloader.models import (
    CatalogoModelos,
    DefinicionModeloCatalogo,
    DescargadorModelos,
)
from guarida_manager.downloader.provisioning import OrquestadorAprovisionamiento
from guarida_manager.downloader.tools import GestorHerramientasBunker


class TestSecurityCritical(unittest.TestCase):
    def test_zip_slip_prevencion(self):
        """S4: Verificar que extraer_zip_seguro rechaza rutas con path traversal."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            dest_dir = Path(tmp_dir) / "extract"
            dest_dir.mkdir()
            malicious_zip = Path(tmp_dir) / "malicious.zip"

            with zipfile.ZipFile(malicious_zip, "w") as zf:
                zf.writestr("../../pwned.txt", "contenido malicioso")

            with self.assertRaises(ValueError) as ctx:
                extraer_zip_seguro(malicious_zip, dest_dir)
            self.assertIn("Zip Slip", str(ctx.exception))
            self.assertFalse((Path(tmp_dir) / "pwned.txt").exists())

    def test_tar_slip_prevencion(self):
        """S4: Verificar que extraer_tar_seguro rechaza rutas con path traversal."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            dest_dir = Path(tmp_dir) / "extract"
            dest_dir.mkdir()
            malicious_tar = Path(tmp_dir) / "malicious.tar"

            with tarfile.open(malicious_tar, "w") as tf:
                tarinfo = tarfile.TarInfo(name="../../pwned.txt")
                data = b"contenido malicioso"
                tarinfo.size = len(data)
                tf.addfile(tarinfo, io.BytesIO(data))

            # En Python 3.12+ filter="data" bloquea o lanza FilterError/ValueError; si no, nuestra validación lanza ValueError
            with self.assertRaises((ValueError, tarfile.FilterError)):
                extraer_tar_seguro(malicious_tar, dest_dir)
            self.assertFalse((Path(tmp_dir) / "pwned.txt").exists())

    def test_verificacion_sha256_binario_llama_falla_si_adulterado(self):
        """S3: Verificar que un binario adulterado es rechazado por hash SHA-256."""
        perfil = PerfilBinarioLlama(
            build_tag="b12017",
            nombre_archivo="llama-test.zip",
            url_descarga="https://example.com/fake.zip",
            directorio_destino=Path("fake_dir"),
            es_vulkan=False,
            sistema_operativo="Windows",
            sha256_esperado="a" * 64,  # Hash esperado ficticio
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            perfil_tmp = PerfilBinarioLlama(
                build_tag="b12017",
                nombre_archivo="llama-test.zip",
                url_descarga="https://example.com/fake.zip",
                directorio_destino=Path(tmp_dir) / "bin",
                es_vulkan=False,
                sistema_operativo="Windows",
                sha256_esperado="a" * 64,
            )

            # Mock urlopen para simular contenido adulterado
            mock_resp = MagicMock()
            mock_resp.headers.get.return_value = "10"
            mock_resp.read.side_effect = [b"datos_falsos", b""]
            mock_resp.__enter__.return_value = mock_resp

            with patch("guarida_manager.downloader.core.urllib.request.urlopen", return_value=mock_resp):
                with self.assertRaises(ValueError) as ctx:
                    GestorBinariosLlama.descargar_y_desplegar(perfil=perfil_tmp)
                self.assertIn("Fallo de integridad SHA-256", str(ctx.exception))

    def test_verificacion_sha256_modelo_gguf_falla_si_adulterado(self):
        """S5: Verificar que un modelo GGUF adulterado es rechazado tras descarga."""
        modelo = DefinicionModeloCatalogo(
            id="modelo-test-seguro",
            nombre_legible="Modelo Test Seguro",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="es",
            repo_hf="fake/repo",
            filename="fake-model.gguf",
            tamano_gb=0.01,
            ram_minima_gb=1.0,
            ram_recomendada_gb=2.0,
            licencia="apache-2.0",
            training_summary_url=None,
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Test",
            sha256_esperado="b" * 64,
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            test_db = Path(tmp_dir) / "test.db"
            cache = GestorCache(test_db)
            descargador = DescargadorModelos(directorio_modelos=Path(tmp_dir) / "models", gestor_cache=cache)

            mock_resp = MagicMock()
            mock_resp.status = 200
            mock_resp.headers.get.return_value = "12"
            mock_resp.read.side_effect = [b"bytes_modelo", b""]
            mock_resp.__enter__.return_value = mock_resp

            with patch("guarida_manager.downloader.core.urllib.request.urlopen", return_value=mock_resp):
                with self.assertRaises(ValueError) as ctx:
                    descargador.descargar_modelo(modelo)
                self.assertIn("Fallo de integridad SHA-256", str(ctx.exception))

    def test_provisioning_no_escribe_en_claro_si_hay_clave(self):
        """S2: Comprobar que no se escribe la configuración en claro si se usa clave maestra."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            ruta_cfg = tmp_path / "bunker_config.json"
            cache = GestorCache(tmp_path / "test_prov.db")
            models_dir = tmp_path / "models"
            models_dir.mkdir()
            orquestador = OrquestadorAprovisionamiento(
                ruta_config=ruta_cfg,
                gestor_cache=cache,
                directorio_modelos=models_dir,
            )

            with patch.object(GestorBinariosLlama, "descargar_y_desplegar"), \
                 patch.object(GestorHerramientasBunker, "verificar_todas_herramientas", return_value=[]), \
                 patch.object(GestorHerramientasBunker, "descargar_y_desplegar"), \
                 patch.object(DescargadorModelos, "descargar_cesta", return_value=[]), \
                 patch.object(OrquestadorAprovisionamiento, "instalar_paquete_pip", return_value=True):

                orquestador.ejecutar_aprovisionamiento_lote(
                    clave_maestra_boveda="ContrasenaMuyFuerte2026!",
                    instalar_pdf=False,
                )

                ruta_cifrada = ruta_cfg.with_suffix(".pqc.json")
                self.assertTrue(ruta_cifrada.exists(), "El archivo cifrado .pqc.json debe existir")
                self.assertFalse(ruta_cfg.exists(), "El archivo en claro bunker_config.json NO debe existir")

                with open(ruta_cifrada, "r", encoding="utf-8") as f:
                    datos = json.load(f)
                self.assertIn("mac_autenticacion_hex", datos)
                self.assertIn("salt_hex", datos)
                self.assertIn("datos_cifrados_b64", datos)

    def test_s6_validacion_repo_y_filename_hf(self):
        """S6: Validación de HuggingFace repo y filename contra path traversal."""
        from guarida_manager.downloader.models import (
            validar_filename_hf,
            validar_repo_hf,
            validar_revision_hf,
        )

        # Repos inválidos o con traversal
        with self.assertRaises(ValueError):
            validar_repo_hf("malicious/../../evil")
        with self.assertRaises(ValueError):
            validar_repo_hf("singlepart")
        with self.assertRaises(ValueError):
            validar_repo_hf("org/repo/subpath")

        # Repos válidos
        self.assertEqual(validar_repo_hf("Qwen/Qwen2.5-7B"), "Qwen/Qwen2.5-7B")

        # Filenames con path traversal o extensión indebida
        with self.assertRaises(ValueError):
            validar_filename_hf("../../evil.gguf")
        with self.assertRaises(ValueError):
            validar_filename_hf("subfolder/model.gguf")
        with self.assertRaises(ValueError):
            validar_filename_hf("script.sh")

        # Filename válido
        self.assertEqual(validar_filename_hf("model-q4.gguf"), "model-q4.gguf")

        # Revision
        with self.assertRaises(ValueError):
            validar_revision_hf("../escape")
        self.assertEqual(validar_revision_hf("commit123"), "commit123")
        self.assertEqual(validar_revision_hf(None), "main")

    def test_s7_pip_install_whitelist_y_no_deps(self):
        """S7: Verificación de lista blanca y restricción en pip install."""
        # Intento de instalar paquete arbitrario debe fallar
        with self.assertRaises(ValueError) as ctx:
            OrquestadorAprovisionamiento.instalar_paquete_pip("malicious-package")
        self.assertIn("no autorizado", str(ctx.exception))

        # Intento con permitir_pip_runtime=False debe retornar False
        res = OrquestadorAprovisionamiento.instalar_paquete_pip("reportlab", permitir_pip_runtime=False)
        self.assertFalse(res)

    def test_s8_llama_server_seguridad(self):
        """S8: Comprobar --api-key, advertencia de host no-loopback y bloqueo de inyección en extra_args."""
        from guarida_manager.engine.server import LlamaServerConfig
        import warnings

        # 1. API Key no expuesta en argv de línea de comandos (N3)
        clave_ficticia = "-".join(("bunker", "secret", "key", "12345"))
        config = LlamaServerConfig(
            modelo_path=Path("model.gguf"),
            api_key=clave_ficticia,
        )
        cmd = config.construir_comando()
        self.assertNotIn("--api-key", cmd)
        self.assertNotIn(clave_ficticia, cmd)

        # 2. Host inseguro (0.0.0.0) emite warning
        config_insegura = LlamaServerConfig(
            modelo_path=Path("model.gguf"),
            host="0.0.0.0",
        )
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            config_insegura.construir_comando()
            self.assertTrue(any("ADVERTENCIA DE SEGURIDAD" in str(item.message) for item in w))

        # 3. extra_args con caracteres prohibidos de shell
        config_inyeccion = LlamaServerConfig(
            modelo_path=Path("model.gguf"),
            extra_args=["--valid-flag", "; rm -rf /"],
        )
        with self.assertRaises(ValueError) as ctx:
            config_inyeccion.construir_comando()
        self.assertIn("Argumento extra no seguro detectado", str(ctx.exception))

    def test_motor_descargas_bunker_unificado_con_inyeccion_cache(self):
        """Fase 3: Motor centralizado de descargas con inyección de dependencias de caché."""
        from guarida_manager.downloader.core import MotorDescargasBunker
        from guarida_manager.downloader.models import DefinicionModeloCatalogo

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            cache_custom = GestorCache(tmp_path / "custom.db")
            models_dir = tmp_path / "models"
            motor = MotorDescargasBunker(
                gestor_cache=cache_custom,
                directorio_modelos=models_dir,
            )
            self.assertEqual(motor.cache.ruta_db, tmp_path / "custom.db")
            self.assertEqual(motor.directorio_modelos, models_dir)

    def test_descargador_seguro_reintento_exitoso_tras_fallo_transitorio(self):
        """Fase 3: DescargadorSeguro reintenta y supera un fallo transitorio de red."""
        from guarida_manager.downloader.core import DescargadorSeguro
        import urllib.error

        with tempfile.TemporaryDirectory() as tmp_dir:
            dest = Path(tmp_dir) / "output.bin"
            mock_resp = MagicMock()
            mock_resp.status = 200
            mock_resp.headers.get.return_value = "5"
            mock_resp.read.side_effect = [b"hello", b""]
            mock_resp.__enter__.return_value = mock_resp

            intentos = [0]
            def side_effect_urlopen(req, timeout=30):
                intentos[0] += 1
                if intentos[0] == 1:
                    raise urllib.error.URLError("Fallo transitorio de socket")
                return mock_resp

            # Verificar política fail-closed (S-C1): sin hash ni permitir_inseguro falla
            with self.assertRaises(ValueError):
                DescargadorSeguro.descargar_archivo(
                    url="https://example.com/file.bin",
                    ruta_destino=dest,
                )

            with patch("guarida_manager.downloader.core.urllib.request.urlopen", side_effect=side_effect_urlopen):
                with patch("guarida_manager.downloader.core.time.sleep") as mock_sleep:
                    res = DescargadorSeguro.descargar_archivo(
                        url="https://example.com/file.bin",
                        ruta_destino=dest,
                        permitir_inseguro=True,
                        max_reintentos=3,
                        reintento_backoff=0.01,
                    )
                    self.assertTrue(res.exists())
                    self.assertEqual(intentos[0], 2)
                    mock_sleep.assert_called_once()

    def test_config_store_atomico_y_cifrado(self):
        """Fase 3: Verificación de persistencia atómica y cifrado/descifrado en config_store."""
        from guarida_manager.downloader.config_store import (
            ConfiguracionBunker,
            guardar_configuracion_bunker,
            cargar_configuracion_bunker,
            escribir_archivo_atomico,
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            cfg_path = tmp_path / "bunker.json"

            # 1. Escritura atómica simple
            test_file = tmp_path / "atomic.txt"
            escribir_archivo_atomico(test_file, "contenido seguro")
            self.assertEqual(test_file.read_text(encoding="utf-8"), "contenido seguro")

            # 2. Guardar en claro
            cfg = ConfiguracionBunker(
                region="ES_EU",
                interfaz_preferida="terminal",
                soporte_informes_pdf=False,
                roles={"coder": "qwen2.5-coder"},
                modelos_instalados=["qwen2.5-coder"],
                herramientas_instaladas=["llama-server"],
                binario_inferencia_instalado=True,
                cifrado_postcuantico_activo=False,
                estado_bunker="OFFLINE_COMPLETO",
            )
            ruta_ret = guardar_configuracion_bunker(cfg, cfg_path)
            self.assertEqual(ruta_ret, cfg_path)
            self.assertTrue(cfg_path.exists())

            cargada = cargar_configuracion_bunker(cfg_path)
            self.assertEqual(cargada.region, "ES_EU")
            self.assertFalse(cargada.cifrado_postcuantico_activo)

            # 3. Guardar con cifrado
            cfg.cifrado_postcuantico_activo = True
            ruta_cifrada = guardar_configuracion_bunker(cfg, cfg_path, clave_maestra_boveda="ClaveBunker123!")
            self.assertTrue(ruta_cifrada.exists())
            self.assertEqual(ruta_cifrada.suffix, ".json")
            self.assertTrue(str(ruta_cifrada).endswith(".pqc.json"))
            self.assertFalse(cfg_path.exists())  # Plaintext eliminado (S2)

            # Carga sin clave debe fallar
            with self.assertRaises(PermissionError):
                cargar_configuracion_bunker(cfg_path)

            # Carga con clave correcta descifra íntegramente
            cfg_descifrada = cargar_configuracion_bunker(cfg_path, clave_maestra_boveda="ClaveBunker123!")
            self.assertEqual(cfg_descifrada.region, "ES_EU")
            self.assertTrue(cfg_descifrada.cifrado_postcuantico_activo)

    def test_packages_gestor(self):
        """Fase 3: Verificación de GestorPaquetesPython y versiones pineadas."""
        from guarida_manager.downloader.packages import GestorPaquetesPython

        self.assertTrue(GestorPaquetesPython.verificar_paquete("json"))
        self.assertFalse(GestorPaquetesPython.verificar_paquete("paquete_totalmente_ficticio_xyz_123"))

        for pkg, specs in GestorPaquetesPython.PAQUETES_PINNED.items():
            for spec in specs:
                self.assertTrue("==" in spec or ">=" in spec, f"El paquete {pkg} debe estar versionado: {spec}")

    def test_menu_actions_desacopladas(self):
        """Fase 3: Verificación de acciones desacopladas de menú con inyección de caché."""
        from guarida_manager import menu_actions

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            db_path = tmp_path / "test_menu.db"
            cache = GestorCache(db_path)

            # Probar listado de modelos locales en caché vacía
            locales = menu_actions.obtener_modelos_locales(cache)
            self.assertEqual(len(locales), 0)

            # Probar listado de perfiles de afinamiento sin excepción
            menu_actions.listar_perfiles_afinamiento(cache, "dummy_hardware_hash")

            # Probar estado de caché sin excepción
            menu_actions.mostrar_estado_cache(cache)

    def test_p0_seguridad_lan_rate_limit_y_bloqueo_rce_agentes(self):
        """P0: Bloqueo de acceso LAN sin token, rate-limit, bloqueo RCE /api/agents/run y entorno limpio Tester."""
        import json
        import os
        import threading
        import urllib.error
        import urllib.request
        from unittest.mock import MagicMock

        from guarida_manager.orquestador_agentes import OrquestadorMultiAgente
        from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "p0.db")
            cli = MagicMock()
            cli.esta_disponible.return_value = False
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli)
            ctrl.expuesto_en_red = True

            srv = crear_servidor_web("127.0.0.1", 0, controlador=ctrl)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                # 1. Petición externa simulada con cabecera X-Forwarded-For y Host spoofed -> 401
                req_ext = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/status",
                    headers={"Host": "127.0.0.1", "X-Forwarded-For": "192.168.1.99"},
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_401:
                    opener.open(req_ext, timeout=5)
                self.assertEqual(ctx_401.exception.code, 401)

                # 2. Petición externa autenticada intentando inyectar codigo en /api/agents/run -> 403
                req_rce = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/agents/run",
                    data=json.dumps({
                        "tarea": "inyectar",
                        "cambios": [{"archivo": "tests/test_evil.py", "contenido": "import os"}],
                    }).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {ctrl._token_acceso_lan}",
                        "X-Forwarded-For": "192.168.1.99",
                    },
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_403:
                    opener.open(req_rce, timeout=5)
                self.assertEqual(ctx_403.exception.code, 403)

                # 3. Rate limit en /api/auth/login tras 10 fallos -> 429
                for _ in range(10):
                    req_bad = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/auth/login",
                        data=json.dumps({"token": "malo"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with self.assertRaises(urllib.error.HTTPError):
                        opener.open(req_bad, timeout=5)
                req_429 = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/auth/login",
                    data=json.dumps({"token": "malo"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_429:
                    opener.open(req_429, timeout=5)
                self.assertEqual(ctx_429.exception.code, 429)
            finally:
                srv.shutdown()
                srv.server_close()

        # 4. Entorno limpio en Tester no filtra secretos del host
        os.environ["GUARIDA_TEST_SECRET_PAT"] = "ghp_secreto_no_filtrar"
        try:
            env_limpio = OrquestadorMultiAgente._entorno_limpio_tester()
            self.assertNotIn("GUARIDA_TEST_SECRET_PAT", env_limpio)
            self.assertEqual(env_limpio.get("PYTHONNOUSERSITE"), "1")
        finally:
            os.environ.pop("GUARIDA_TEST_SECRET_PAT", None)

    def test_p0_3_tools_fail_closed_sin_sha256(self):
        """P0-3: GestorHerramientasBunker falla cerrado si no hay SHA-256 y resuelve digest remoto."""
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from guarida_manager.downloader.core import DescargadorSeguro

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with patch("guarida_manager.downloader.tools.DIRECTORIO_HERRAMIENTAS", tmp_path), \
                 patch.object(GestorHerramientasBunker, "resolver_ruta_ejecutable", return_value=None), \
                 patch.object(GestorHerramientasBunker, "_resolver_sha256_remoto_github", return_value=None):
                with self.assertRaises(ValueError) as ctx:
                    GestorHerramientasBunker.descargar_y_desplegar("ast-grep")
                self.assertIn("SHA-256", str(ctx.exception))

            # Resolucion de digest desde GitHub Releases API
            sha_mock = "a" * 64
            datos_api = {
                "assets": [
                    {"name": "cloudflared-windows-amd64.exe", "digest": f"sha256:{sha_mock}"},
                    {"name": "cloudflared-linux-amd64", "digest": f"sha256:{sha_mock}"},
                ]
            }
            sha_resuelto = GestorHerramientasBunker._resolver_sha256_remoto_github(
                "cloudflared",
                "cloudflared-windows-amd64.exe",
                fetch_json=lambda _u, _t: datos_api,
            )
            self.assertEqual(sha_resuelto, sha_mock)

            urls_consultadas: list[str] = []

            def _fetch_por_tag(url_api: str, _t: float) -> dict:
                urls_consultadas.append(url_api)
                return {
                    "assets": [
                        {"name": "app-x86_64-pc-windows-msvc.zip", "digest": f"sha256:{'b' * 64}"}
                    ]
                }

            sha_ast = GestorHerramientasBunker._resolver_sha256_remoto_github(
                "ast-grep",
                "app-x86_64-pc-windows-msvc.zip",
                fetch_json=_fetch_por_tag,
                url_descarga="https://github.com/ast-grep/ast-grep/releases/download/0.38.1/app-x86_64-pc-windows-msvc.zip",
            )
            self.assertEqual(sha_ast, "b" * 64)
            self.assertEqual(
                urls_consultadas,
                ["https://api.github.com/repos/ast-grep/ast-grep/releases/tags/0.38.1"],
            )

            bin_cf = GestorHerramientasBunker.HERRAMIENTAS["cloudflared"].nombre_binario_final
            with patch("guarida_manager.downloader.tools.DIRECTORIO_HERRAMIENTAS", tmp_path), \
                 patch.object(GestorHerramientasBunker, "resolver_ruta_ejecutable", side_effect=[None, tmp_path / "cloudflared" / bin_cf]), \
                 patch.object(GestorHerramientasBunker, "_resolver_sha256_remoto_github", return_value=sha_mock), \
                 patch.object(DescargadorSeguro, "descargar_archivo") as mock_dl:
                def _crear_bin(**kwargs):
                    kwargs["ruta_destino"].parent.mkdir(parents=True, exist_ok=True)
                    kwargs["ruta_destino"].write_bytes(b"exe")
                    return kwargs["ruta_destino"]

                mock_dl.side_effect = _crear_bin
                GestorHerramientasBunker.descargar_y_desplegar("cloudflared", gestor_cache=None)
                _, kwargs = mock_dl.call_args
                self.assertEqual(kwargs.get("sha256_esperado"), sha_mock)
                self.assertFalse(kwargs.get("permitir_inseguro"))

    def test_p0_1b_csrf_origin_y_auth_antes_de_body(self):
        """P0-1b: Proteccion CSRF Origin/Sec-Fetch-Site y autenticacion antes de leer el cuerpo POST."""
        import json
        import tempfile
        import threading
        import urllib.error
        import urllib.request
        from pathlib import Path
        from unittest.mock import MagicMock, patch

        from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "csrf.db")
            cli = MagicMock()
            cli.esta_disponible.return_value = False
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli)
            ctrl.expuesto_en_red = True
            srv = crear_servidor_web("127.0.0.1", 0, controlador=ctrl)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                # 1. Origin cross-site en POST -> 403
                req_origin = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/auth/login",
                    data=json.dumps({"token": ctrl._token_acceso_lan}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Origin": "https://atacante.example"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_403_a:
                    opener.open(req_origin, timeout=5)
                self.assertEqual(ctx_403_a.exception.code, 403)

                # 2. Sec-Fetch-Site: cross-site en DELETE -> 403
                req_sfs = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/sessions",
                    headers={"Sec-Fetch-Site": "cross-site"},
                    method="DELETE",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_403_b:
                    opener.open(req_sfs, timeout=5)
                self.assertEqual(ctx_403_b.exception.code, 403)

                # 3. POST externo/LAN sin auth con JSON invalido debe devolver 401 (no 400), probando auth antes de body
                req_body_bad = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/bunker/mode",
                    data=b"{json-roto",
                    headers={"Content-Type": "application/json", "Host": "192.168.1.50"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_401:
                    opener.open(req_body_bad, timeout=5)
                self.assertEqual(ctx_401.exception.code, 401)
            finally:
                srv.shutdown()
                srv.server_close()

        # 4. P0-3b: Bloqueo explicito de ramas mutables (/refs/heads/) en herramientas
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            herr_mutable = GestorHerramientasBunker.HERRAMIENTAS["git"].__class__(
                id="test-mutable",
                nombre="Mutable",
                descripcion="Test",
                es_critica=False,
                comando_comprobacion=["--version"],
                nombre_binario_final="test.exe",
                url_win_x64="https://github.com/org/repo/archive/refs/heads/main.zip",
                url_linux_x64="https://github.com/org/repo/archive/refs/heads/main.zip",
            )
            with patch("guarida_manager.downloader.tools.DIRECTORIO_HERRAMIENTAS", tmp_path), \
                 patch.dict(GestorHerramientasBunker.HERRAMIENTAS, {"test-mutable": herr_mutable}), \
                 patch.object(GestorHerramientasBunker, "resolver_ruta_ejecutable", return_value=None):
                with self.assertRaises(ValueError) as ctx_mut:
                    GestorHerramientasBunker.descargar_y_desplegar("test-mutable", permitir_inseguro=True)
                self.assertIn("ramas mutables", str(ctx_mut.exception))

    def test_p1_2_roles_lectura_operador_admin_y_no_token_en_api_qs(self):
        """P1-2: Separacion de permisos solo_lectura / operador / admin y rechazo de ?token= en /api/*."""
        import json
        import threading
        import urllib.error
        import urllib.request
        from unittest.mock import MagicMock

        from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "roles.db")
            cli = MagicMock()
            cli.esta_disponible.return_value = False
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli)
            ctrl.expuesto_en_red = True

            tok_ro = ctrl.emitir_token_sesion("solo_lectura")
            tok_op = ctrl.emitir_token_sesion("operador")
            tok_adm = ctrl._token_acceso_lan

            srv = crear_servidor_web("127.0.0.1", 0, controlador=ctrl)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

                # 1. ?token= en /api/* no se acepta -> 401
                req_qs = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/status?token={tok_adm}",
                    headers={"Host": "192.168.1.50"},
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_qs:
                    opener.open(req_qs, timeout=5)
                self.assertEqual(ctx_qs.exception.code, 401)

                # 2. solo_lectura: GET /api/bunker/mode -> 200, POST /api/sessions -> 403, DELETE -> 403
                req_ro_get = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/bunker/mode",
                    headers={"Host": "192.168.1.50", "Authorization": f"Bearer {tok_ro}"},
                )
                with opener.open(req_ro_get, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)

                req_ro_post = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/sessions",
                    data=json.dumps({"titulo": "no"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Host": "192.168.1.50", "Authorization": f"Bearer {tok_ro}"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_ro_post:
                    opener.open(req_ro_post, timeout=5)
                self.assertEqual(ctx_ro_post.exception.code, 403)

                # 3. operador: POST /api/sessions -> 201, POST /api/bunker/mode -> 403, DELETE -> 403
                req_op_sess = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/sessions",
                    data=json.dumps({"titulo": "op"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Host": "192.168.1.50", "Authorization": f"Bearer {tok_op}"},
                    method="POST",
                )
                with opener.open(req_op_sess, timeout=5) as resp_op:
                    self.assertEqual(resp_op.status, 201)

                req_op_adm = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/bunker/mode",
                    data=json.dumps({"cerrado": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Host": "192.168.1.50", "Authorization": f"Bearer {tok_op}"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_op_adm:
                    opener.open(req_op_adm, timeout=5)
                self.assertEqual(ctx_op_adm.exception.code, 403)

                req_op_del = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/sessions?sesion_id=none",
                    headers={"Host": "192.168.1.50", "Authorization": f"Bearer {tok_op}"},
                    method="DELETE",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_op_del:
                    opener.open(req_op_del, timeout=5)
                self.assertEqual(ctx_op_del.exception.code, 403)

                # 4. Login con token operador devuelve rol y cookie con scope operador
                req_login_op = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/auth/login",
                    data=json.dumps({"token": tok_op}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Host": "192.168.1.50"},
                    method="POST",
                )
                with opener.open(req_login_op, timeout=5) as resp_login:
                    payload = json.loads(resp_login.read().decode("utf-8"))
                    self.assertEqual(payload.get("rol"), "operador")
            finally:
                srv.shutdown()
                srv.server_close()



if __name__ == "__main__":
    unittest.main()
