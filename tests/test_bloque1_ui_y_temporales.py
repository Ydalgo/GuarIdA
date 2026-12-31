# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas para limpieza segura de temporales, filtros Web UI de especialidad y panel Local Worker."""

import os
import tempfile
import time
import unittest
from pathlib import Path

from guarida_manager.limpieza_temporales import (
    escanear_temporales_seguros,
    limpiar_temporales_seguros,
)


class TestLimpiezaTemporalesYUI(unittest.TestCase):
    def test_escaneo_y_limpieza_segura_protege_bd_modelos_y_descargas_activas(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "models").mkdir()
            (base / "tmp").mkdir()
            (base / "logs").mkdir()

            bd = base / "config.db"
            bd.write_bytes(b"sqlite")
            gguf = base / "models" / "modelo.gguf"
            gguf.write_bytes(b"GGUF")
            part_activo = base / "models" / "activa.gguf.part"
            part_activo.write_bytes(b"1234")
            part_huerfano = base / "models" / "vieja.gguf.part"
            part_huerfano.write_bytes(b"123456")
            tmp_viejo = base / "tmp" / "scratch.txt"
            tmp_viejo.write_text("temp", encoding="utf-8")
            log_viejo = base / "logs" / "old.log"
            log_viejo.write_text("log", encoding="utf-8")

            hace_48h = time.time() - 48 * 3600
            hace_10d = time.time() - 10 * 24 * 3600
            os.utime(part_huerfano, (hace_48h, hace_48h))
            os.utime(tmp_viejo, (hace_48h, hace_48h))
            os.utime(log_viejo, (hace_10d, hace_10d))

            preview = limpiar_temporales_seguros(base, edad_minima_horas=24.0, incluir_logs=False, dry_run=True)
            self.assertTrue(preview["dry_run"])
            self.assertEqual(preview["total_archivos"], 2)
            self.assertTrue(part_huerfano.exists())
            self.assertTrue(tmp_viejo.exists())

            res = limpiar_temporales_seguros(base, edad_minima_horas=24.0, incluir_logs=True, dry_run=False)
            self.assertTrue(res["ok"])
            self.assertEqual(res["eliminados"], 3)
            self.assertFalse(part_huerfano.exists())
            self.assertFalse(tmp_viejo.exists())
            self.assertFalse(log_viejo.exists())
            # Protegidos intactos
            self.assertTrue(bd.exists())
            self.assertTrue(gguf.exists())
            self.assertTrue(part_activo.exists())

            scan_post = escanear_temporales_seguros(base, edad_minima_horas=24.0, incluir_logs=True)
            self.assertEqual(scan_post["total_archivos"], 0)

    def test_web_ui_incluye_filtros_especialidad_temporales_y_panel_worker(self):
        raiz = Path(__file__).resolve().parent.parent / "src" / "guarida_manager" / "web" / "static"
        html = (raiz / "index.html").read_text(encoding="utf-8")
        js = "\n".join(
            p.read_text(encoding="utf-8")
            for p in [raiz / "app.js", *sorted((raiz / "js").rglob("*.js"))]
        )

        for elem_id in (
            "phase3-domain-select",
            "chk-filter-tools",
            "chk-filter-vision",
            "chk-filter-ens",
            "chk-filter-eu-ai-act",
            "phase6-temp-cleanup-card",
            "btn-scan-temporales",
            "btn-clean-temporales",
            "phase9-worker-card",
            "worker-health-badge",
            "btn-worker-enqueue",
        ):
            self.assertIn(elem_id, html)

        self.assertIn("/api/models/filter", js)
        self.assertIn("/api/system/temp-cleanup", js)
        self.assertIn("/api/worker/tasks", js)
        self.assertIn("forzar: true", js)
        self.assertIn("/api/updates?comprobar=1", js)
        self.assertIn("feedEl.scrollTop = feedEl.scrollHeight", js)

    def test_descarga_herramienta_forzada_resuelve_ultima_release_github(self):
        from unittest.mock import patch
        from guarida_manager.downloader.tools import GestorHerramientasBunker

        with patch.object(
            GestorHerramientasBunker,
            "_resolver_ultima_url_github",
            return_value=("https://github.com/BurntSushi/ripgrep/releases/download/16.0.0/ripgrep-16.0.0-x86_64-pc-windows-msvc.zip", "a" * 64),
        ) as m_url:
            url, sha = GestorHerramientasBunker._resolver_ultima_url_github("ripgrep", "Windows", "fallback")
            self.assertIn("16.0.0", url)
            self.assertEqual(sha, "a" * 64)
            m_url.assert_called_once()

    def test_buscador_ollama_detecta_mlx_y_tamano_real_105gb(self):
        from guarida_manager.downloader.search import BuscadorModelosRemotos

        def _fake_fetch(url: str, _timeout: float) -> str:
            if "search?q=" in url:
                return '<a href="/library/qwen3.8-flash-next">qwen3.8-flash-next</a>'
            return (
                '<a href="/library/qwen3.8-flash-next:125b-mlx">125b-mlx</a>'
                '<span>MLX</span><span>105GB</span>'
            )

        res = BuscadorModelosRemotos.buscar_modelos(
            "qwen3.8",
            repositorio="ollama",
            solo_compatibles=False,
            hardware={"ram_total_gb": 32.0, "vram_total_gb": 0.12},
            fetch_text=_fake_fetch,
        )
        self.assertEqual(len(res["resultados"]), 1)
        m = res["resultados"][0]
        self.assertEqual(m["formato"], "mlx")
        self.assertEqual(m["cuantizacion"], "MLX")
        self.assertEqual(m["tamano_gb"], 105.0)
        self.assertFalse(m["viable_hardware"])
        self.assertIn("Apple Silicon", m["motivo_inviable"])

    def test_buscador_comodines_y_filtro_embeddings_enriquece_query(self):
        from guarida_manager.downloader.search import BuscadorModelosRemotos

        urls_consultadas: list[str] = []

        def _fake_json(url: str, _timeout: float):
            urls_consultadas.append(url)
            if "huggingface.co" in url and "search=embed" in url:
                return [
                    {
                        "id": "BAAI/bge-m3-GGUF",
                        "tags": ["gguf", "feature-extraction"],
                        "downloads": 50000,
                        "likes": 200,
                        "siblings": [{"rfilename": "bge-m3-Q4_K_M.gguf", "size": 450_000_000}],
                    }
                ]
            return []

        res = BuscadorModelosRemotos.buscar_modelos(
            "*",
            repositorio="huggingface",
            tarea="embedding",
            solo_compatibles=False,
            hardware={"ram_total_gb": 16.0, "vram_total_gb": 0.0},
            fetch_json=_fake_json,
        )
        self.assertTrue(any("search=embed" in u for u in urls_consultadas))
        self.assertEqual(res["total"], 1)
        self.assertEqual(res["resultados"][0]["categoria"], "embedding")

    def test_indice_fiabilidad_y_ordenacion_publicadores(self):
        from guarida_manager.downloader.search import BuscadorModelosRemotos

        def _fake_json(url: str, _timeout: float):
            if "huggingface.co" not in url:
                return []
            return [
                {
                    "id": "synthetic0x/Qwen4-35B-A3B-Heretic-GGUF",
                    "tags": ["gguf"],
                    "downloads": 800,
                    "likes": 5,
                    "siblings": [{"rfilename": "Qwen4-35B-A3B-Heretic-Q4_K_M.gguf", "size": 21_700_000_000}],
                },
                {
                    "id": "strata-engine/Qwen4-35B-A3B-Strata",
                    "tags": ["gguf"],
                    "downloads": 1200,
                    "likes": 8,
                    "siblings": [{"rfilename": "Qwen4-35B-A3B-Strata-Q4_K_M.gguf", "size": 21_700_000_000}],
                },
                {
                    "id": "lmstudio-community/Qwen4-35B-A3B-GGUF",
                    "tags": ["gguf", "base_model:Qwen/Qwen4-35B-A3B"],
                    "downloads": 15000,
                    "likes": 80,
                    "siblings": [{"rfilename": "Qwen4-35B-A3B-Q4_K_M.gguf", "size": 21_700_000_000, "lfs": {"sha256": "abc123"}}],
                },
                {
                    "id": "ggml-org/Qwen4-35B-A3B-GGUF",
                    "tags": ["gguf", "base_model:Qwen/Qwen4-35B-A3B"],
                    "downloads": 25000,
                    "likes": 140,
                    "siblings": [{"rfilename": "Qwen4-35B-A3B-Q4_K_M.gguf", "size": 21_700_000_000, "lfs": {"sha256": "def456"}}],
                },
            ]

        res = BuscadorModelosRemotos.buscar_modelos(
            "Qwen4-35B",
            repositorio="huggingface",
            solo_compatibles=False,
            hardware={"ram_total_gb": 32.0, "vram_total_gb": 16.0},
            fetch_json=_fake_json,
        )
        ids = [r["repo_origen"] for r in res["resultados"]]
        self.assertEqual(ids[0], "ggml-org/Qwen4-35B-A3B-GGUF")
        self.assertEqual(ids[1], "lmstudio-community/Qwen4-35B-A3B-GGUF")
        self.assertEqual(ids[-1], "synthetic0x/Qwen4-35B-A3B-Heretic-GGUF")
        self.assertEqual(res["resultados"][0]["nivel_confianza"], "oficial")
        self.assertEqual(res["resultados"][1]["nivel_confianza"], "verificado")
        self.assertEqual(res["resultados"][-1]["nivel_confianza"], "experimental")

    def test_os_optimizer_sin_admin(self):
        import os
        import platform
        from guarida_manager.os_optimizer import (
            detectar_ram_hogs_usuario,
            diagnosticar_gpu_y_tdr,
            liberar_memoria_previa_carga,
            optimizar_proceso_actual,
            optimizar_proceso_hijo,
        )

        res_act = optimizar_proceso_actual(activar_timer_1ms=True)
        res_mem = liberar_memoria_previa_carga(recortar_otros_procesos=False)
        res_hijo = optimizar_proceso_hijo(os.getpid(), prioridad_alta=False)
        hogs = detectar_ram_hogs_usuario()
        tdr = diagnosticar_gpu_y_tdr()
        self.assertIsInstance(hogs, list)
        self.assertIn("ram_recuperada_mb", res_mem)
        if platform.system() == "Windows":
            self.assertTrue(tdr["soportado"])
            self.assertIn("tdr_delay_s", tdr)
        if platform.system() == "Windows":
            self.assertTrue(res_act["ecoqos_desactivado"])
            # timer_1ms es opt-in por defecto (GUARIDA_TIMER_1MS=1) para evitar consumo base en portatiles
            self.assertFalse(res_act["timer_1ms"])
            self.assertTrue(res_mem["working_set_recortado"])
            self.assertTrue(res_hijo["ecoqos_desactivado"])


if __name__ == "__main__":
    unittest.main()
