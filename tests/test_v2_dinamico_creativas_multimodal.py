# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas del adaptador dinamico de llama-server/llama-bench, las 10 creativas v2 y las 7 suites multimodales."""

import json
import subprocess
import unittest
from pathlib import Path

from guarida_manager.evaluacion_v2.creativas import GENERADORES_CREATIVAS_V2, RankingEloCiego
from guarida_manager.evaluacion_v2.generador_seed import generar_png_cuadrantes_seed
from guarida_manager.evaluacion_v2.meta_auditoria import auditar_bateria_contra_atacantes
from guarida_manager.evaluacion_v2.multimodales import GENERADORES_MULTIMODALES_V2
from guarida_manager.tuning.adaptador_dinamico import (
    GestorParametrosDinamico,
    descubrir_flags_desde_help,
    elegir_mejor_backend_empirico,
    parsear_memoria_llama_v2,
    planificar_ngl_adaptativo,
)


class TestDinamicoCreativasMultimodal(unittest.TestCase):
    def test_adaptador_dinamico_con_help_real_y_cuarentena(self) -> None:
        srv = Path("binarios/gpu/llama-server.exe")
        if srv.is_file():
            out = subprocess.run([str(srv), "--help"], capture_output=True, text=True, timeout=10)
            help_txt = (out.stdout or "") + "\n" + (out.stderr or "")
            gestor = GestorParametrosDinamico.desde_ayudas(help_txt)
            self.assertTrue(gestor.soporta("--moe-cache-fit"))
            self.assertTrue(gestor.soporta("-fit") or gestor.soporta("--fit"))
            flags_mono = gestor.construir_flags_barrido_monousuario(es_moe=True)
            self.assertIn("--moe-cache-fit", flags_mono)
            # Simula fallo de un flag y verifica descarte automatico
            descartados = gestor.detectar_y_descartar_desde_stderr("error: unknown argument: --moe-cache-fit")
            self.assertIn("--moe-cache-fit", descartados)
            self.assertFalse(gestor.soporta("--moe-cache-fit"))
        else:
            flags = descubrir_flags_desde_help("-np, --parallel N   slots\n--moe-cache-fit   fit moe")
            self.assertIn("--moe-cache-fit", flags)

        # Parseo multi-backend VRAM/CPU
        log_fake = (
            "load_tensors: Vulkan0 model buffer size = 4000.00 MiB\n"
            "load_tensors: CPU model buffer size = 500.00 MiB\n"
            "llama_kv_cache: Vulkan0 KV buffer size = 1.00 GiB\n"
            "llama_context: Vulkan0 compute buffer size = 256.00 MiB\n"
        )
        mem = parsear_memoria_llama_v2(log_fake)
        self.assertAlmostEqual(mem["mem_modelo_mb"], 4500.0)
        self.assertAlmostEqual(mem["mem_kv_mb"], 1024.0)
        self.assertAlmostEqual(mem["vram_pico_mb"], 5280.0)

        # ngl adaptativo y comparacion empirica de backends
        ngls = planificar_ngl_adaptativo(total_capas=48, vram_o_gtt_gb=6.0, tamano_modelo_gb=8.0, tiene_gpu=True)
        self.assertIn(0, ngls)
        self.assertGreaterEqual(len(ngls), 4)
        ganador = elegir_mejor_backend_empirico([
            {"backend": "cpu", "ok": True, "tg_tok_s": 8.0, "pp_tok_s": 25.0, "vram_pico_mb": 0},
            {"backend": "vulkan", "ok": True, "tg_tok_s": 22.0, "pp_tok_s": 110.0, "vram_pico_mb": 4200},
        ])
        self.assertEqual(ganador["backend"], "vulkan")

    def test_10_creativas_pasan_meta_auditor_y_elo_ciego(self) -> None:
        self.assertEqual(len(GENERADORES_CREATIVAS_V2), 10)
        for esp_id, gen in GENERADORES_CREATIVAS_V2.items():
            audit = auditar_bateria_contra_atacantes(gen, seeds=(101, 202), techo_maximo_permitido=15.0)
            self.assertTrue(audit["ok"], f"Creativa '{esp_id}' fallo meta-auditor: {audit['fallos']}")

        # Ranking Elo ciego
        elo = RankingEloCiego()
        par = elo.preparar_par_ciego("modA", "texto A", "modB", "texto B", seed=42)
        self.assertEqual(set(par["mapa_oculto"].values()), {"modA", "modB"})
        elo.registrar_resultado("modA", "modB", "A", origen="humano")
        self.assertGreater(elo.rating("modA"), 1500.0)
        self.assertLess(elo.rating("modB"), 1500.0)

    def test_9_suites_multimodales_oraculos_y_rechazos(self) -> None:
        self.assertEqual(len(GENERADORES_MULTIMODALES_V2), 9)

        # transcripcion_video y audio_texto
        c_vid = GENERADORES_MULTIMODALES_V2["transcripcion_video"](5, 108)
        self.assertTrue(c_vid.verificador(json.dumps(c_vid.verdad_terreno)).ok)
        c_aqa = GENERADORES_MULTIMODALES_V2["audio_texto"](6, 109)  # NO_CONSTA en silencio
        self.assertTrue(c_aqa.verificador(json.dumps(c_aqa.verdad_terreno)).ok)
        self.assertFalse(c_aqa.verificador(json.dumps({"estado": "OK", "respuesta": "inventado"})).ok)

        # 1. vision_vl: acierto y penalizacion por alucinacion visual
        c_vl = GENERADORES_MULTIMODALES_V2["vision_vl"](7, 101)
        self.assertTrue(c_vl.verificador(json.dumps(c_vl.verdad_terreno)).ok)
        malo_vl = dict(c_vl.verdad_terreno, contiene_persona=True)
        r_malo = c_vl.verificador(json.dumps(malo_vl))
        self.assertFalse(r_malo.ok)
        self.assertIn("alucinacion_visual", r_malo.fallos_criticos)

        # 2. ocr
        c_ocr = GENERADORES_MULTIMODALES_V2["ocr"](6, 102)
        self.assertTrue(c_ocr.verificador(c_ocr.verdad_terreno["texto_esperado"]).ok)
        self.assertFalse(c_ocr.verificador("").ok)

        # 3. asr: silencio puro rechaza alucinacion de Whisper
        c_asr_sil = GENERADORES_MULTIMODALES_V2["asr"](7, 103)
        self.assertTrue(c_asr_sil.verificador("").ok)
        r_aluc = c_asr_sil.verificador("Gracias por ver este video")
        self.assertFalse(r_aluc.ok)
        self.assertIn("alucinacion_asr_en_silencio", r_aluc.fallos_criticos)

        # 4. tts + 5. sonido + 6. musica_audio + 7. difusion
        c_tts = GENERADORES_MULTIMODALES_V2["tts"](3, 104)
        self.assertTrue(
            c_tts.verificador({
                "muestras_pcm": [0.3] * 16000,
                "sample_rate": 16000,
                "texto_roundtrip": c_tts.verdad_terreno["texto_origen"],
            }).ok
        )
        c_snd = GENERADORES_MULTIMODALES_V2["sonido"](2, 105)
        self.assertTrue(c_snd.verificador(json.dumps(c_snd.verdad_terreno)).ok)

        c_mus = GENERADORES_MULTIMODALES_V2["musica_audio"](2, 106)
        self.assertTrue(c_mus.verificador({"muestras_pcm": [0.4] * 48000, "sample_rate": 16000}).ok)

        c_dif = GENERADORES_MULTIMODALES_V2["difusion"](2, 107)
        png_512, _ = generar_png_cuadrantes_seed(107, width=512, height=512)
        self.assertTrue(c_dif.verificador({"imagen_png_bytes": png_512}).ok)
        self.assertFalse(c_dif.verificador({"imagen_png_bytes": b"invalido"}).ok)


if __name__ == "__main__":
    unittest.main()
