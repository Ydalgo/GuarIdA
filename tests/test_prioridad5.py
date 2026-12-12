# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from guarida_manager.cache import GestorCache
from guarida_manager.comparator import ComparadorModelosHardware
from guarida_manager.downloader.models import CatalogoModelos, DescargadorModelos
from guarida_manager.downloader.search import BuscadorModelosRemotos
from guarida_manager.tuning.buscador import BuscadorAfinamientoEtapas
from guarida_manager.tuning.capacidades import CapacidadesBinario
from guarida_manager.tuning.perfiles import GestorPerfilesTuning


class TestPrioridad5(unittest.TestCase):
    def test_p5_1_sincronizar_catalogo_online_y_persistencia_sqlite(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "p5.db")
            sha_ok = "c" * 64
            sha_tool = "d" * 64

            def _fake_sha_hf(repo, filename, rev):
                if repo == "Qwen/Qwen3-4B-GGUF" and "alt" in filename:
                    return sha_ok
                return None

            def _fake_fb_hf(mod):
                if mod.id == "qwen3-4b-q4":
                    return "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/qwen3-4b-alt.Q4_K_M.gguf"
                return None

            res = DescargadorModelos.sincronizar_catalogo_online(
                gestor_cache=cache,
                resolver_sha_hf=_fake_sha_hf,
                resolver_fallback_hf=_fake_fb_hf,
                resolver_sha_tool=lambda _h, _f, _u: sha_tool,
            )
            self.assertGreaterEqual(res["modelos_corregidos"], 1)
            self.assertGreaterEqual(res["herramientas_verificadas"], 1)
            verif_m = cache.obtener_verificacion_catalogo("modelo", "qwen3-4b-q4")
            self.assertIsNotNone(verif_m)
            self.assertEqual(verif_m["sha256_verificado"], sha_ok)
            self.assertIn("qwen3-4b-alt.Q4_K_M.gguf", verif_m["url_verificada"])

    def test_p5_2_poda_previa_hardware_modesto(self):
        hw_modesto = SimpleNamespace(
            ram_total_gb=7.8,
            gtt_disponible_gb=3.9,
            nucleos_fisicos=2,
            tiene_aceleracion_gpu=True,
        )
        caps = CapacidadesBinario(ruta_binario="llama-server.exe", version_build="b13145", sha256_binario="x")
        perfil = GestorPerfilesTuning.obtener_perfil_barrido("estandar")
        buscador = BuscadorAfinamientoEtapas(
            modelo_path=Path("qwen3-4b-q4.gguf"),
            modelo_id="qwen3-4b-q4",
            capacidades=caps,
            perfil_barrido=perfil,
        )
        poda = buscador.podar_espacio_por_hardware(hw_modesto, tamano_gb=2.6)
        self.assertNotIn(99, poda["ngl_lista"])
        self.assertTrue(all(c <= 4096 for c in poda["ctx_escalones"]))
        self.assertTrue(all(b <= 1024 for b in poda["batch_sizes"]))
        self.assertEqual(poda["batches_bench"], "512")
        self.assertTrue(poda["equipo_modesto"])

    def test_p5_3_viabilidad_hardware_oculta_modelos_imposibles(self):
        hw_modesto = SimpleNamespace(ram_total_gb=7.8, memoria_extrema_forzable_gb=5.8)
        ok_peq, _ = ComparadorModelosHardware.evaluar_viabilidad_hardware(2.5, hw_modesto)
        ok_gran, motivo = ComparadorModelosHardware.evaluar_viabilidad_hardware(14.0, hw_modesto)
        self.assertTrue(ok_peq)
        self.assertFalse(ok_gran)
        self.assertIn("Requiere", motivo)

        hw_potente = SimpleNamespace(ram_total_gb=32.0, memoria_extrema_forzable_gb=28.0)
        ok_pot, _ = ComparadorModelosHardware.evaluar_viabilidad_hardware(14.0, hw_potente)
        self.assertTrue(ok_pot)

    def test_p5_4_buscador_multirepo_filtros_y_registro(self):
        hw_modesto = SimpleNamespace(ram_total_gb=7.8, memoria_extrema_forzable_gb=5.8)

        def _fake_json(url: str, _t: float):
            if "huggingface.co" in url:
                return [
                    {
                        "id": "bartowski/Qwen3-4B-GGUF",
                        "downloads": 5000,
                        "tags": ["gguf"],
                        "siblings": [{"rfilename": "Qwen3-4B-Q4_K_M.gguf", "size": int(2.6 * (1024**3))}],
                    },
                    {
                        "id": "bartowski/Qwen3-32B-GGUF",
                        "downloads": 9000,
                        "tags": ["gguf"],
                        "siblings": [{"rfilename": "Qwen3-32B-Q4_K_M.gguf", "size": int(19.0 * (1024**3))}],
                    },
                ]
            return {"Data": {"Models": [{"Path": "Qwen", "Name": "Qwen3-1.7B-GGUF", "Downloads": 800}]}}

        def _fake_html(_url: str, _t: float) -> str:
            return '<a href="/library/qwen3:4b">qwen3</a>'

        res = BuscadorModelosRemotos.buscar_modelos(
            query="qwen3",
            repositorio="todos",
            cuantizacion="Q4_K_M",
            solo_compatibles=True,
            hardware=hw_modesto,
            fetch_json=_fake_json,
            fetch_text=_fake_html,
        )
        self.assertEqual(res["ocultados_hardware"], 1)
        self.assertGreaterEqual(res["total"], 2)
        repos_encontrados = {r["repositorio"] for r in res["resultados"]}
        self.assertIn("huggingface", repos_encontrados)
        self.assertIn("modelscope", repos_encontrados)

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "p5_search.db")
            elegido = res["resultados"][0]
            try:
                mod = BuscadorModelosRemotos.registrar_modelo_en_catalogo(elegido, gestor_cache=cache)
                self.assertIn(mod.id, CatalogoModelos.MODELOS)
            finally:
                CatalogoModelos.MODELOS.pop(elegido["id"], None)


if __name__ == "__main__":
    unittest.main()
