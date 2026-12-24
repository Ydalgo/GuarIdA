# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path

from guarida_manager.cache import BenchmarkRegistro, GestorCache, ModeloRegistro
from guarida_manager.downloader.binaries import GestorBinariosLlama
from guarida_manager.downloader.compliance import RegionNormativa
from guarida_manager.downloader.models import (
    CatalogoModelos,
    CestaDescarga,
    DescargadorModelos,
)


class TestDownloader(unittest.TestCase):
    def test_catalogo_modelos_y_cumplimiento(self):
        modelos_eu = CatalogoModelos.listar_modelos(region=RegionNormativa.ES_EU)
        self.assertGreater(len(modelos_eu), 0)

        # Verificar que el modelo qwen2.5-coder-7b-q4 tiene estatus de cumplimiento
        qwen = CatalogoModelos.obtener_modelo("qwen2.5-coder-7b-q4")
        self.assertIsNotNone(qwen)
        self.assertEqual(qwen.categoria, "coder")

        # Verificar modelo de embeddings para bucles y árboles de nodos
        nomic = CatalogoModelos.obtener_modelo("nomic-embed-text-v1.5")
        self.assertIsNotNone(nomic)
        self.assertEqual(nomic.categoria, "embedding")

        # Verificar modelo conversacional para chat en español
        chat_m = CatalogoModelos.obtener_modelo("qwen2.5-3b-chat-q4")
        self.assertIsNotNone(chat_m)
        self.assertEqual(chat_m.categoria, "chat")

        # Verificar modelos margen por abajo (ultraligeros)
        q05 = CatalogoModelos.obtener_modelo("qwen2.5-coder-0.5b-q4")
        self.assertIsNotNone(q05)
        self.assertLess(q05.tamano_gb, 1.0)
        smol = CatalogoModelos.obtener_modelo("smollm2-360m-instruct-q8")
        self.assertIsNotNone(smol)
        self.assertLess(smol.tamano_gb, 0.5)

        # Verificar modelos margen por arriba (alta potencia / workstation)
        q14 = CatalogoModelos.obtener_modelo("qwen2.5-coder-14b-q4")
        self.assertIsNotNone(q14)
        self.assertGreaterEqual(q14.tamano_gb, 8.0)
        q32 = CatalogoModelos.obtener_modelo("qwen2.5-coder-32b-q4")
        self.assertIsNotNone(q32)
        self.assertGreaterEqual(q32.tamano_gb, 18.0)
        deepseek_r1 = CatalogoModelos.obtener_modelo("deepseek-r1-distill-qwen-14b-q4")
        self.assertIsNotNone(deepseek_r1)

    def test_estimacion_y_afinamiento_automatico(self):
        from guarida_manager.hardware import InformacionHardware
        from guarida_manager.menu_actions import estimar_conjunto_modelos_optimo, afinar_modelo_automatico

        # Test HW modesto -> Tier ultraligero
        hw_modesto = InformacionHardware(
            modelo_cpu="Intel Celeron",
            nucleos_fisicos=2,
            nucleos_logicos=2,
            ram_total_bytes=4 * 1024**3,
            ram_total_gb=4.0,
            gpus=(),
            nombre_gpu_principal="None",
            tiene_aceleracion_gpu=False,
            gtt_disponible_gb=0.0,
            hash_hardware="test_modesto_hash",
            memoria_extrema_forzable_gb=3.0,
        )
        est_modesto = estimar_conjunto_modelos_optimo(hw_modesto)
        self.assertEqual(est_modesto["tier"], "ultraligero")
        self.assertIn("qwen2.5-coder-0.5b-q4", est_modesto["modelos"])

        # Test HW potente -> Tier workstation_pro_64gb
        hw_workstation = InformacionHardware(
            modelo_cpu="AMD Ryzen 9",
            nucleos_fisicos=16,
            nucleos_logicos=32,
            ram_total_bytes=64 * 1024**3,
            ram_total_gb=64.0,
            gpus=(),
            nombre_gpu_principal="NVIDIA RTX 4090",
            tiene_aceleracion_gpu=True,
            gtt_disponible_gb=24.0,
            hash_hardware="test_workstation_hash",
            memoria_extrema_forzable_gb=50.0,
        )
        est_workstation = estimar_conjunto_modelos_optimo(hw_workstation)
        self.assertEqual(est_workstation["tier"], "workstation_pro_64gb")
        self.assertIn("qwen2.5-coder-32b-q4", est_workstation["modelos"])

        # Test HW extremo 128 GB VRAM -> Tier ultra_128gb
        hw_128 = InformacionHardware(
            modelo_cpu="Apple M4 Ultra / Dual H100",
            nucleos_fisicos=24,
            nucleos_logicos=24,
            ram_total_bytes=128 * 1024**3,
            ram_total_gb=128.0,
            gpus=(),
            nombre_gpu_principal="NVIDIA H100 80GB HBM3",
            tiene_aceleracion_gpu=True,
            gtt_disponible_gb=120.0,
            hash_hardware="test_128vram_hash",
            memoria_extrema_forzable_gb=120.0,
        )
        est_128 = estimar_conjunto_modelos_optimo(hw_128)
        self.assertEqual(est_128["tier"], "ultra_128gb")
        self.assertIn("qwen2.5-72b-instruct-q4", est_128["modelos"])

        # Test auto-afinamiento en cache
        with tempfile.TemporaryDirectory() as tmp_dir:
            cache = GestorCache(Path(tmp_dir) / "test_tune.db")
            reg = afinar_modelo_automatico(cache, "qwen2.5-coder-0.5b-q4")
            self.assertEqual(reg.modelo_id, "qwen2.5-coder-0.5b-q4")
            self.assertGreater(reg.ctx_size, 0)
            self.assertGreater(reg.batch_size, 0)

    def test_agregar_modelo_personalizado(self):
        custom = CatalogoModelos.agregar_modelo_personalizado(
            id_unico="custom-model-test",
            nombre_legible="Custom Model Test",
            repo_hf="user/test-repo",
            filename="test-model-q4.gguf",
            tamano_gb=3.5,
            categoria="coder",
        )
        self.assertEqual(custom.id, "custom-model-test")
        recuperado = CatalogoModelos.obtener_modelo("custom-model-test")
        self.assertIsNotNone(recuperado)
        self.assertEqual(recuperado.repo_hf, "user/test-repo")

    def test_cesta_descarga(self):
        m1 = CatalogoModelos.obtener_modelo("qwen2.5-coder-1.5b-q4")
        m2 = CatalogoModelos.obtener_modelo("bge-m3-q4")
        self.assertIsNotNone(m1)
        self.assertIsNotNone(m2)

        cesta = CestaDescarga(modelos=[m1, m2])
        self.assertAlmostEqual(cesta.tamano_total_gb, m1.tamano_gb + m2.tamano_gb, places=2)

        with tempfile.TemporaryDirectory() as tmp_dir:
            suficiente, libre = cesta.verificar_espacio_disco(Path(tmp_dir))
            self.assertIsInstance(suficiente, bool)
            self.assertGreater(libre, 0.0)

    def test_resolver_perfil_binario_llama(self):
        perfil = GestorBinariosLlama.resolver_perfil_sistema()
        self.assertIsNotNone(perfil.nombre_archivo)
        self.assertIn("llama-", perfil.nombre_archivo)
        self.assertTrue(perfil.url_descarga.startswith("https://github.com/"))

    def test_preservacion_historico_al_archivar_sin_archivo(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            db_path = tmp_path / "test_guarida.db"
            models_dir = tmp_path / "models"
            models_dir.mkdir()

            fake_gguf = models_dir / "test_model.gguf"
            fake_gguf.write_text("dummy model content", encoding="utf-8")
            self.assertTrue(fake_gguf.exists())

            cache = GestorCache(db_path)
            descargador = DescargadorModelos(directorio_modelos=models_dir, gestor_cache=cache)

            # Guardar registro inicial
            reg = ModeloRegistro(
                id="test_archivable",
                repo_hf="user/test",
                filename="test_model.gguf",
                ruta_local=str(fake_gguf),
                estado="descargado",
                motivo_descarte=None,
                license="apache-2.0",
                training_summary_url="https://example.com/summary",
            )
            cache.guardar_modelo(reg)

            # Registrar un benchmark medido antes de archivar
            hw_hash = "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789"
            b_reg = BenchmarkRegistro(
                modelo_id="test_archivable",
                hash_hardware=hw_hash,
                binario_usado="gpu",
                n_gpu_layers=28,
                ctx_size=16384,
                tok_s=14.5,
                gtt_pico_mb=6200.0,
                exito_tool_calling=True,
            )
            cache.guardar_benchmark(b_reg)

            # Archivar sin archivo
            exito = descargador.archivar_modelo_sin_archivo("test_archivable")
            self.assertTrue(exito)
            self.assertFalse(fake_gguf.exists(), "El archivo físico debe eliminarse para ahorrar espacio")

            # El registro en base de datos DEBE persistir intacto
            recuperado = cache.obtener_modelo("test_archivable")
            self.assertIsNotNone(recuperado)
            self.assertEqual(recuperado["estado"], "archivado_sin_archivo")
            self.assertEqual(recuperado["ruta_local"], "")
            self.assertEqual(recuperado["license"], "apache-2.0")

            # La mejor configuración afinada DEBE estar disponible para reutilización
            afinamiento = descargador.consultar_afinamiento_guardado("test_archivable", hw_hash)
            self.assertIsNotNone(afinamiento)
            self.assertEqual(afinamiento["n_gpu_layers"], 28)
            self.assertEqual(afinamiento["ctx_size"], 16384)
            self.assertEqual(afinamiento["tok_s_medido"], 14.5)

    def test_descargar_modelo_por_id_string(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            cache = GestorCache(tmp_path / "test_str.db")
            descargador = DescargadorModelos(directorio_modelos=tmp_path, gestor_cache=cache)
            # Pre-crear archivo simulado para probar resolución por string ID
            def_nomic = CatalogoModelos.obtener_modelo("nomic-embed-text-v1.5")
            assert def_nomic is not None
            fake_path = tmp_path / def_nomic.filename
            fake_path.write_bytes(b"GGUF_FAKE_DATA")

            ruta_res = descargador.descargar_modelo("nomic-embed-text-v1.5", permitir_inseguro=True)
            self.assertEqual(ruta_res, fake_path)

    def test_rechaza_descarga_incompleta_content_length(self) -> None:
        from unittest.mock import patch
        from guarida_manager.downloader.core import DescargadorSeguro

        class _FakeResp:
            def __init__(self) -> None:
                self.status = 200
                self.headers = {"Content-Length": "1000"}
                self._sent = False

            def read(self, _n: int = -1) -> bytes:
                if self._sent:
                    return b""
                self._sent = True
                return b"12345"

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with tempfile.TemporaryDirectory() as tmpdir:
            dest = Path(tmpdir) / "incompleto.gguf"
            with patch(
                "guarida_manager.downloader.core.urllib.request.urlopen",
                return_value=_FakeResp(),
            ):
                with self.assertRaises((IOError, RuntimeError)):
                    DescargadorSeguro.descargar_archivo(
                        url="https://huggingface.co/test/incompleto.gguf",
                        ruta_destino=dest,
                        permitir_inseguro=True,
                        max_reintentos=2,
                        reintento_backoff=0.01,
                    )
            self.assertFalse(dest.exists())

    def test_validar_integridad_gguf_estricta_y_limpieza_arranque(self) -> None:
        import struct
        from guarida_manager.cache import ConfiguracionOptimaRegistro, ModeloRegistro
        from guarida_manager.downloader.models import (
            limpiar_archivos_modelos_danados,
            validar_integridad_gguf_estricta,
        )

        def _make_gguf(num_floats: int, payload_len: int) -> bytes:
            name = b"w"
            header = b"GGUF" + struct.pack("<IQQ", 3, 1, 0)
            tensor_info = (
                struct.pack("<Q", len(name))
                + name
                + struct.pack("<I", 1)
                + struct.pack("<Q", num_floats)
                + struct.pack("<IQ", 0, 0)
            )
            pos = len(header) + len(tensor_info)
            pad = ((pos + 31) // 32) * 32 - pos
            return header + tensor_info + (b"\x00" * pad) + (b"\x01" * payload_len)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            dir_m = tmp_path / "models"
            dir_m.mkdir()
            cache = GestorCache(tmp_path / "mant.db")

            valido = dir_m / "Qwen3-4B-Q4_K_M.gguf"
            valido.write_bytes(_make_gguf(16, 64))
            ok_v, _ = validar_integridad_gguf_estricta(valido)
            self.assertTrue(ok_v)

            truncado = dir_m / "qwen2.5-coder-14b-instruct-q4_k_m.gguf"
            truncado.write_bytes(_make_gguf(256, 100))

            extra = dir_m / "extra.gguf"
            extra.write_bytes(_make_gguf(16, 64 + (6 * 1024 * 1024)))

            part = dir_m / "pendiente.gguf.part"
            part.write_bytes(b"parcial")

            cache.guardar_modelo(
                ModeloRegistro(
                    id="qwen2.5-coder-14b-q4",
                    repo_hf="Qwen/test",
                    filename=truncado.name,
                    ruta_local=str(truncado),
                    estado="descargado",
                )
            )
            cache.guardar_configuracion_optima(
                ConfiguracionOptimaRegistro(
                    modelo_id="qwen2.5-coder-14b-q4",
                    hash_hardware="hw_test",
                    n_gpu_layers=33,
                    ctx_size=8192,
                    batch_size=512,
                    kv_cache_tipo="f16",
                    tok_s_medido=10.0,
                    gtt_pico_mb=4000.0,
                    fecha_afinamiento="2026-12-02T00:00:00Z",
                    precision_pct=50.0,
                )
            )

            res = limpiar_archivos_modelos_danados(
                directorio_modelos=dir_m, gestor_cache=cache, limpiar_part=True
            )
            self.assertEqual(res["revisados"], 3)
            self.assertEqual(res["validos"], 1)
            self.assertEqual(len(res["eliminados"]), 2)
            self.assertEqual(len(res["part_eliminados"]), 1)
            self.assertTrue(valido.exists())
            self.assertFalse(truncado.exists())
            self.assertFalse(extra.exists())
            self.assertFalse(part.exists())

            mod_db = cache.obtener_modelo("qwen2.5-coder-14b-q4")
            self.assertEqual(mod_db["estado"], "disponible")
            opt_db = cache.obtener_configuracion_optima("qwen2.5-coder-14b-q4", "hw_test")
            self.assertIsNone(opt_db["precision_pct"])

    def test_cancelar_descarga_en_curso_y_en_cola(self) -> None:
        from unittest.mock import patch
        from guarida_manager.downloader.core import DescargaCanceladaError, DescargadorSeguro
        from guarida_manager.web.server import ControladorWebGuarida

        class _FakeRespCancel:
            headers = {"Content-Length": "1024"}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, n: int = -1) -> bytes:
                return b"x" * 64

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            dest = tmp_path / "cancelado.gguf"
            with patch(
                "guarida_manager.downloader.core.urllib.request.urlopen",
                return_value=_FakeRespCancel(),
            ):
                with self.assertRaises(DescargaCanceladaError):
                    DescargadorSeguro.descargar_archivo(
                        url="https://huggingface.co/test/cancelado.gguf",
                        ruta_destino=dest,
                        permitir_inseguro=True,
                        debe_cancelar=lambda: True,
                    )
            self.assertFalse(dest.exists())
            self.assertFalse((tmp_path / "cancelado.gguf.part").exists())

            cache = GestorCache(
                ruta_base_datos=tmp_path / "cfg.db",
                ruta_db_proyectos=tmp_path / "proy.db",
                ruta_db_sesiones=tmp_path / "ses.db",
            )
            ctrl = ControladorWebGuarida(gestor_cache=cache)
            ctrl._registrar_trabajo_descarga(
                job_id="qwen2.5-3b-chat-q4",
                nombre="Qwen 2.5 3B",
                tipo="modelo",
                estado="en_cola",
                pct=0.0,
                mensaje="En cola...",
                reiniciar_si_inactivo=True,
            )
            res_c = ctrl.cancelar_descarga("qwen2.5-3b-chat-q4")
            self.assertTrue(res_c["ok"])
            self.assertEqual(res_c["estado"], "cancelado")
            res_exec = ctrl._ejecutar_descarga_modelo_sync("qwen2.5-3b-chat-q4")
            self.assertTrue(res_exec["cancelado"])

    def test_catalogo_nuevos_modelos_y_validacion_safetensors(self) -> None:
        import json
        import struct
        from guarida_manager.downloader.models import validar_archivo_safetensors

        esperados = [
            "qwen4-35b-a3b-q4",
            "qwen4-9b-a3b-q4",
            "qwen3.8-27b-q4",
            "glm-4.7-flash-q4",
            "gemma-4-26b-a4b-q4",
            "gpt-oss-20b-mxfp4",
            "ministral-3-14b-q4",
            "minicpm5-15b-a2.5b-q4",
            "deepseek-r1-distill-qwen-32b-q4",
            "qwen3-coder-next-80b-a3b-q4",
            "gemma-4-12b-q4",
            "qwen3-1.7b-safetensors",
            "qwen3-embedding-0.6b-q5",
            "nomic-embed-text-v2-moe-q4",
        ]
        for mid in esperados:
            self.assertIsNotNone(
                CatalogoModelos.obtener_modelo(mid),
                f"Falta el modelo '{mid}' en CatalogoModelos",
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_st = Path(tmpdir) / "model.safetensors"
            cabecera = json.dumps({"__metadata__": {"format": "pt"}}).encode("utf-8")
            ruta_st.write_bytes(struct.pack("<Q", len(cabecera)) + cabecera + b"\x00" * 16)
            ok, msg = validar_archivo_safetensors(ruta_st)
            self.assertTrue(ok, msg)

            ruta_html = Path(tmpdir) / "bad.safetensors"
            ruta_html.write_bytes(b"<!doctype html><html>Error 403</html>")
            ok_bad, _ = validar_archivo_safetensors(ruta_html)
            self.assertFalse(ok_bad)

    def test_resolver_sha256_remoto_hf_y_descarga_fail_closed(self) -> None:
        import json
        from unittest.mock import patch
        from guarida_manager.downloader.core import DescargadorSeguro

        sha_api = "a1" * 32
        sha_lfs = "b2" * 32

        # 1. Resolución vía API paths-info
        def _fetch_api(url: str, data, _timeout: int) -> bytes:
            self.assertIn("/paths-info/", url)
            self.assertIsNotNone(data)
            return json.dumps([
                {
                    "type": "file",
                    "path": "qwen2.5-coder-7b-instruct-q4_k_m.gguf",
                    "lfs": {"oid": sha_api, "size": 4680000000},
                }
            ]).encode("utf-8")

        res_api = DescargadorModelos._resolver_sha256_remoto_hf(
            "Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
            "qwen2.5-coder-7b-instruct-q4_k_m.gguf",
            fetch_fn=_fetch_api,
        )
        self.assertEqual(res_api, sha_api)

        # 2. Respaldo vía puntero Git LFS en /raw/
        def _fetch_raw(url: str, data, _timeout: int) -> bytes:
            if "/paths-info/" in url:
                raise RuntimeError("API temporalmente no disponible")
            self.assertIn("/raw/", url)
            return (
                "version https://git-lfs.github.com/spec/v1\n"
                f"oid sha256:{sha_lfs.upper()}\n"
                "size 150000000\n"
            ).encode("utf-8")

        res_raw = DescargadorModelos._resolver_sha256_remoto_hf(
            "nomic-ai/nomic-embed-text-v1.5-GGUF",
            "nomic-embed-text-v1.5.Q4_K_M.gguf",
            fetch_fn=_fetch_raw,
        )
        self.assertEqual(res_raw, sha_lfs)

        # 3. Rechazo de rutas inválidas
        self.assertIsNone(
            DescargadorModelos._resolver_sha256_remoto_hf("Qwen/Repo", "../secreto.gguf", fetch_fn=_fetch_api)
        )

        # 4. Flujo descargar_modelo con permitir_inseguro=False usa SHA-256 resuelto de HF
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            cache = GestorCache(tmp_path / "hf_sha.db")
            dm = DescargadorModelos(directorio_modelos=tmp_path, gestor_cache=cache)
            llamadas: list[dict] = []

            def _fake_dl(**kwargs):
                llamadas.append(kwargs)
                ruta = kwargs["ruta_destino"]
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_bytes(b"GGUF" + b"\x00" * 64)
                return ruta

            with patch.object(DescargadorModelos, "_resolver_sha256_remoto_hf", return_value=sha_api), \
                 patch.object(DescargadorSeguro, "descargar_archivo", side_effect=_fake_dl), \
                 patch("guarida_manager.downloader.models.validar_archivo_gguf", return_value=(True, "ok")):
                ruta_ok = dm.descargar_modelo("qwen2.5-coder-7b-q4", permitir_inseguro=False)

            self.assertTrue(ruta_ok.exists())
            self.assertEqual(len(llamadas), 1)
            self.assertEqual(llamadas[0]["sha256_esperado"], sha_api)
            self.assertFalse(llamadas[0]["permitir_inseguro"])

            # 5. Si HF tampoco devuelve hash, mantiene fail-closed
            with patch.object(DescargadorModelos, "_resolver_sha256_remoto_hf", return_value=None):
                with self.assertRaises(ValueError):
                    dm.descargar_modelo("nomic-embed-text-v1.5", permitir_inseguro=False)

    def test_fallback_hf_resuelve_sha256_antes_de_descargar(self) -> None:
        from unittest.mock import patch
        from guarida_manager.downloader.core import DescargadorSeguro

        sha_fallback = "c3" * 32
        url_fallback = "https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/resolve/main/Qwen3.8-27B-UD-Q4_K_M.gguf"

        mod_qwen38 = CatalogoModelos.obtener_modelo("qwen3.8-27b-q4")
        self.assertIsNotNone(mod_qwen38)
        self.assertEqual(mod_qwen38.repo_hf, "unsloth/Qwen3.8-27B-GGUF")
        self.assertEqual(mod_qwen38.filename, "Qwen3.8-27B-UD-Q4_K_M.gguf")

        mod_qwen4_9b = CatalogoModelos.obtener_modelo("qwen4-9b-a3b-q4")
        self.assertIsNotNone(mod_qwen4_9b)
        self.assertEqual(mod_qwen4_9b.repo_hf, "Theunixroot/Qwen4-9B-A3B")
        self.assertEqual(mod_qwen4_9b.filename, "Qwen4-9B-v3-Q4_K_M.gguf")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            cache = GestorCache(tmp_path / "hf_fb.db")
            dm = DescargadorModelos(directorio_modelos=tmp_path, gestor_cache=cache)
            llamadas: list[dict] = []

            def _fake_sha(repo: str, filename: str, revision: str = "main", **_kw):
                if repo == "unsloth/Qwen3.8-27B-GGUF" and filename == "Qwen3.8-27B-UD-Q4_K_M.gguf":
                    return sha_fallback
                return None

            def _fake_dl(**kwargs):
                llamadas.append(kwargs)
                ruta = kwargs["ruta_destino"]
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_bytes(b"GGUF" + b"\x00" * 64)
                return ruta

            # Simula un modelo cuyo repo primario no resuelve SHA-256, pero el espejo sí
            modelo_roto = CatalogoModelos.obtener_modelo("qwen3.8-27b-q4")
            from dataclasses import replace
            modelo_primario_roto = replace(modelo_roto, repo_hf="Qwen/Inexistente-GGUF", filename="inexistente.gguf")

            with patch.object(DescargadorModelos, "_resolver_sha256_remoto_hf", side_effect=_fake_sha), \
                 patch.object(DescargadorModelos, "_resolver_url_hf_fallback", return_value=url_fallback), \
                 patch.object(DescargadorSeguro, "descargar_archivo", side_effect=_fake_dl), \
                 patch("guarida_manager.downloader.models.validar_archivo_gguf", return_value=(True, "ok")):
                ruta_ok = dm.descargar_modelo(modelo_primario_roto, permitir_inseguro=False)

            self.assertTrue(ruta_ok.exists())
            self.assertEqual(len(llamadas), 1)
            self.assertEqual(llamadas[0]["url"], url_fallback)
            self.assertEqual(llamadas[0]["sha256_esperado"], sha_fallback)
            self.assertFalse(llamadas[0]["permitir_inseguro"])

    def test_proteccion_espacio_disco_y_limpieza_enospc(self) -> None:
        import errno
        from collections import namedtuple
        from unittest.mock import patch
        from guarida_manager.downloader.core import DescargadorSeguro

        UsoDisco = namedtuple("UsoDisco", ["total", "used", "free"])

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            cache = GestorCache(tmp_path / "disk.db")
            dm = DescargadorModelos(directorio_modelos=tmp_path, gestor_cache=cache)

            # 1. Pre-flight en DescargadorModelos rechaza si no hay espacio suficiente
            with patch("guarida_manager.downloader.models.shutil.disk_usage", return_value=UsoDisco(10**10, 9**10, 500 * 1024 * 1024)):
                with self.assertRaises(ValueError) as ctx:
                    dm.descargar_modelo("qwen4-9b-a3b-q4", permitir_inseguro=True)
                self.assertIn("Espacio insuficiente en disco", str(ctx.exception))

            # 2. ENOSPC durante descarga elimina el archivo .part y aborta sin reintentos
            ruta_dest = tmp_path / "modelo_enospc.gguf"
            ruta_part = ruta_dest.with_suffix(".gguf.part")

            class _RespEnospc:
                status = 200
                headers = {"Content-Length": "1024"}

                def __enter__(self):
                    return self

                def __exit__(self, *_a):
                    return False

                def read(self, _n: int) -> bytes:
                    raise OSError(errno.ENOSPC, "No space left on device")

            with patch("guarida_manager.downloader.core.urllib.request.urlopen", return_value=_RespEnospc()):
                with self.assertRaises(RuntimeError) as ctx2:
                    DescargadorSeguro.descargar_archivo(
                        url="https://huggingface.co/test/modelo_enospc.gguf",
                        ruta_destino=ruta_dest,
                        permitir_reanudacion=True,
                        permitir_inseguro=True,
                        max_reintentos=3,
                    )
                self.assertIn("Espacio en disco agotado", str(ctx2.exception))
                self.assertFalse(ruta_part.exists())

    def test_filtro_shards_y_auxiliares_gguf_en_buscador_hf(self) -> None:
        from guarida_manager.downloader.search import BuscadorModelosRemotos

        def _fake_json(_url: str, _to: float):
            return [
                {
                    "id": "SC117/Qwen4-35B-A3B-abliterated-UD-GGUF",
                    "downloads": 8000,
                    "likes": 50,
                    "tags": ["gguf"],
                    "siblings": [
                        {"rfilename": "Qwen4-35B-A3B-abliterated-P3-LoRA-r2.gguf", "size": 69_000_000},
                        {"rfilename": "Qwen4-35B-A3B-DFlash-Q4_K_M.gguf", "size": 240_000_000},
                    ],
                },
                {
                    "id": "org/Qwen4-35B-A3B-GGUF",
                    "downloads": 5000,
                    "likes": 120,
                    "tags": ["gguf"],
                    "siblings": [
                        {"rfilename": "mmproj-Qwen4-35B-A3B-Q8_0.gguf", "size": 500_000_000},
                        {"rfilename": "mtp-Qwen4-35B-A3B-Q4_0.gguf", "size": 10_400_000},
                        {"rfilename": "Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf", "size": 10_400_000},
                        {"rfilename": "Qwen4-35B-A3B-abliterated-P3-LoRA-r2-Q4_K_M.gguf", "size": 69_000_000},
                        {"rfilename": "Qwen4-35B-A3B-DFlash-Q4_K_M.gguf", "size": 240_000_000},
                        {"rfilename": "dspark-NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4.gguf", "size": 1_356_000_000},
                        {"rfilename": "eagle-Qwen4-35B-A3B-Q4_0.gguf", "size": 600_000_000},
                        {"rfilename": "Qwen4-35B-A3B-Q4_K_M.gguf", "size": 21_500_000_000},
                    ],
                },
            ]

        res = BuscadorModelosRemotos.buscar_huggingface("Qwen4", limit=5, timeout_s=2.0, fetch_json=_fake_json)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["filename"], "Qwen4-35B-A3B-Q4_K_M.gguf")

    def test_filtro_y_bloqueo_ollama_incompatibles_llama_cpp(self) -> None:
        from guarida_manager.downloader.search import BuscadorModelosRemotos

        def _fake_text(url: str, _to: float) -> str:
            if "ollama.com/search" in url:
                return (
                    '<a href="/library/snowflake-arctic-embed2"></a>'
                    '<a href="/library/embeddinggemma"></a>'
                    '<a href="/library/all-minilm"></a>'
                )
            return "<span>45 MB</span>"

        res = BuscadorModelosRemotos.buscar_ollama("embed", limit=10, timeout_s=2.0, fetch_text=_fake_text)
        self.assertEqual([r["repo_origen"] for r in res], ["library/all-minilm"])

        with self.assertRaises(ValueError):
            BuscadorModelosRemotos.registrar_modelo_en_catalogo(
                {
                    "id": "ollama-embeddinggemma-q4_k_m",
                    "repositorio": "ollama",
                    "repo_origen": "library/embeddinggemma",
                    "filename": "embeddinggemma-Q4_K_M.gguf",
                }
            )

    def test_ollama_oci_resuelve_sha256_y_blob(self) -> None:
        import json
        from guarida_manager.downloader.models import DescargadorModelos

        sha_esperado = "797b70c4edf85907fe0a49eb85811256f65fa0f7bf52166b147fd16be2be4662"
        manifest = {
            "layers": [
                {
                    "mediaType": "application/vnd.ollama.image.model",
                    "digest": f"sha256:{sha_esperado}",
                    "size": 45949216,
                }
            ]
        }

        res = DescargadorModelos._resolver_ollama_oci(
            "library/all-minilm",
            tag="latest",
            fetch_fn=lambda _u, _t: json.dumps(manifest).encode("utf-8"),
        )
        self.assertIsNotNone(res)
        url_blob, sha, size_b = res
        self.assertEqual(sha, sha_esperado)
        self.assertEqual(size_b, 45949216)
        self.assertEqual(
            url_blob,
            f"https://registry.ollama.ai/v2/library/all-minilm/blobs/sha256:{sha_esperado}",
        )

    def test_descargas_paralelas_misma_ruta_se_serializan_sin_corrupcion(self) -> None:
        import hashlib
        import tempfile
        import threading
        from pathlib import Path
        from unittest.mock import patch
        from guarida_manager.downloader.core import DescargadorSeguro

        contenido = b"GGUF-DATA-SAFE-" * 512
        sha = hashlib.sha256(contenido).hexdigest()

        class _FakeResp:
            def __init__(self) -> None:
                self.status = 200
                self.headers = {"Content-Length": str(len(contenido))}
                self._offset = 0

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def read(self, n: int) -> bytes:
                if self._offset >= len(contenido):
                    return b""
                chunk = contenido[self._offset : self._offset + n]
                self._offset += len(chunk)
                return chunk

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "mismo_archivo.gguf"
            errores: list[Exception] = []

            def _worker():
                try:
                    DescargadorSeguro.descargar_archivo(
                        url="https://example.org/test.gguf",
                        ruta_destino=dest,
                        sha256_esperado=sha,
                        permitir_reanudacion=True,
                    )
                except Exception as exc:
                    errores.append(exc)

            with patch("guarida_manager.downloader.core.urllib.request.urlopen", side_effect=lambda *_a, **_kw: _FakeResp()):
                t1 = threading.Thread(target=_worker)
                t2 = threading.Thread(target=_worker)
                t1.start()
                t2.start()
                t1.join(timeout=5)
                t2.join(timeout=5)

            self.assertEqual(errores, [])
            self.assertEqual(dest.read_bytes(), contenido)

    def test_descargar_modelo_subcarpeta_hf_no_falla_con_partial(self) -> None:
        from unittest.mock import patch
        from guarida_manager.downloader.models import DefinicionModeloCatalogo

        modelo_sub = DefinicionModeloCatalogo(
            id="hf-mixedbread-ai-mxbai-embed-xsmall-v1-q8_0",
            nombre_legible="mxbai-embed-xsmall-v1 Q8_0",
            categoria="embedding",
            cuantizacion="Q8_0",
            idiomas_destacados="en",
            repo_hf="mixedbread-ai/mxbai-embed-xsmall-v1",
            filename="gguf/mxbai-embed-xsmall-v1-q8_0.gguf",
            tamano_gb=0.02,
            ram_minima_gb=0.5,
            ram_recomendada_gb=1.0,
            licencia="Apache-2.0",
            training_summary_url=None,
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Test de ruta con subcarpeta en Hugging Face.",
            sha256_esperado="a" * 64,
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cache = GestorCache(
                ruta_base_datos=tmp_path / "cfg.db",
                ruta_db_proyectos=tmp_path / "proy.db",
                ruta_db_sesiones=tmp_path / "ses.db",
            )
            desc = DescargadorModelos(directorio_modelos=tmp_path / "modelos", gestor_cache=cache)
            ruta_esperada = tmp_path / "modelos" / "gguf" / "mxbai-embed-xsmall-v1-q8_0.gguf"
            ruta_esperada.parent.mkdir(parents=True, exist_ok=True)
            partial_antiguo = ruta_esperada.with_name(f"{ruta_esperada.name}.partial")
            partial_antiguo.write_bytes(b"resto antiguo")

            def _fake_descargar(**kwargs):
                destino = kwargs["ruta_destino"]
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(b"GGUF\x03\x00\x00\x00" + b"\x00" * 64)
                return destino

            with (
                patch(
                    "guarida_manager.downloader.core.DescargadorSeguro.descargar_archivo",
                    side_effect=_fake_descargar,
                ),
                patch(
                    "guarida_manager.downloader.models.validar_archivo_gguf",
                    return_value=(True, "OK"),
                ),
                patch(
                    "guarida_manager.downloader.models.calcular_sha256_archivo",
                    return_value="a" * 64,
                ),
            ):
                resultado = desc.descargar_modelo(modelo_sub)

            self.assertEqual(resultado, ruta_esperada)
            self.assertFalse(partial_antiguo.exists())


if __name__ == "__main__":
    unittest.main()
