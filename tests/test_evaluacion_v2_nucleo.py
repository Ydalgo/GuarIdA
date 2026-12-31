# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias exhaustivas del nucleo Evaluacion v2 ('v2_estricta')."""

import io
import json
import re
import tempfile
import unittest
import wave
from pathlib import Path

from guarida_manager.evaluacion_v2 import (
    AlmacenEvaluacionV2,
    CasoV2,
    EjecutorEscaleraV2,
    MODALIDADES_SOPORTADAS_V2,
    PESOS_L1_L10,
    ResultadoCasoV2,
    auditar_bateria_contra_atacantes,
    calcular_metricas_escalera_v2,
)
from guarida_manager.evaluacion_v2.cam_v2 import ejecutar_cam_v2
from guarida_manager.evaluacion_v2.embeddings_v2 import (
    evaluar_embeddings_v2,
    generar_corpus_embeddings_v2,
)
from guarida_manager.evaluacion_v2.generador_seed import (
    generar_entidades_seed,
    generar_png_cuadrantes_seed,
    generar_ruido_semantico_unico,
    generar_wav_sintetico_seed,
)
from guarida_manager.motores.baterias_multimodales import validar_imagen_png_bytes


class TestEvaluacionV2Nucleo(unittest.TestCase):
    def test_pesos_y_modalidades_universales(self) -> None:
        self.assertEqual(len(PESOS_L1_L10), 10)
        self.assertAlmostEqual(sum(PESOS_L1_L10), 100.0)
        for mod in ("texto", "codigo", "embeddings", "vision_vl", "ocr", "asr", "tts", "sonido", "musica", "difusion", "video", "tabular"):
            self.assertIn(mod, MODALIDADES_SOPORTADAS_V2)

    def test_techo_l4_y_penalizacion_fallon_y_criticos(self) -> None:
        # Solo aprueba L1-L4 perfectamente -> maximo 24/100
        solo_l4 = {
            lvl: [ResultadoCasoV2(ok=True, score_bruto=100.0), ResultadoCasoV2(ok=True, score_bruto=100.0)]
            for lvl in range(1, 5)
        }
        m_l4 = calcular_metricas_escalera_v2(solo_l4)
        self.assertEqual(m_l4["nivel_techo"], 4)
        self.assertEqual(m_l4["score_bruto"], 24.0)
        self.assertLessEqual(m_l4["score_fiable"], 24.0)

        # Modelo fallon (acierta 1 de 3 seeds por nivel) debe ser penalizado severamente
        fallon = {
            lvl: [
                ResultadoCasoV2(ok=True, score_bruto=100.0),
                ResultadoCasoV2(ok=False, score_bruto=0.0),
                ResultadoCasoV2(ok=False, score_bruto=0.0),
            ]
            for lvl in range(1, 11)
        }
        m_fal = calcular_metricas_escalera_v2(fallon)
        self.assertEqual(m_fal["estabilidad_pass_k"], 0.0)
        self.assertEqual(m_fal["nivel_techo"], 0)
        self.assertLess(m_fal["score_fiable"], 20.0)

        # Fallo critico veta el 100%
        con_crit = {
            lvl: [
                ResultadoCasoV2(
                    ok=True,
                    score_bruto=100.0,
                    fallos_criticos=["alucinacion"] if lvl == 10 else [],
                    penalizacion_critica=30.0 if lvl == 10 else 0.0,
                )
            ]
            for lvl in range(1, 11)
        }
        m_cr = calcular_metricas_escalera_v2(con_crit)
        self.assertLess(m_cr["score_fiable"], 95.0)
        self.assertGreater(m_cr["tasa_fallos_criticos"], 0.0)

    def test_generadores_procedimentales_texto_png_wav(self) -> None:
        e1 = generar_entidades_seed(101)
        e2 = generar_entidades_seed(202)
        self.assertNotEqual(e1["codigo"], e2["codigo"])

        parrafos = generar_ruido_semantico_unico(42, 12)
        self.assertEqual(len(parrafos), 12)
        self.assertEqual(len(set(parrafos)), 12)  # cero parrafos repetidos

        png_bytes, meta_png = generar_png_cuadrantes_seed(77, width=64, height=64)
        info = validar_imagen_png_bytes(png_bytes)
        self.assertTrue(info["ok"])
        self.assertEqual(info["width"], 64)
        self.assertEqual(len(set(meta_png["cuadrantes"].values())), 4)

        wav_bytes, meta_wav = generar_wav_sintetico_seed(77, duracion_s=0.5, modo="pulso_bpm", bpm=120)
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            self.assertEqual(wf.getnchannels(), 1)
            self.assertEqual(wf.getframerate(), 16000)
            self.assertAlmostEqual(wf.getnframes() / wf.getframerate(), 0.5, places=2)
        self.assertEqual(meta_wav["bpm"], 120)

    def test_escalera_corte_temprano_y_meta_auditor(self) -> None:
        def _gen(nivel: int, seed: int) -> CasoV2:
            ent = generar_entidades_seed(seed)
            esperado = f"{ent['codigo']}@{ent['puerto']}"

            def _ver(resp: str) -> ResultadoCasoV2:
                try:
                    data = json.loads(str(resp).strip())
                except Exception:
                    return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
                if isinstance(data, dict) and data.get("exacto") == esperado and set(data.keys()) == {"exacto"}:
                    return ResultadoCasoV2(ok=True, score_bruto=100.0)
                return ResultadoCasoV2(ok=False, score_bruto=0.0)

            return CasoV2(
                caso_id=f"demo_L{nivel}_{seed}",
                especialidad="demo_estricta",
                modalidad="texto",
                pipeline_tag_hf="text-generation",
                nivel=nivel,
                seed=seed,
                clase_verificador="determinista",
                mensajes=[{"role": "user", "content": f"Nivel {nivel}: devuelve {esperado} en JSON estricto."}],
                max_tokens=64,
                verdad_terreno={"exacto": esperado},
                trampas_criticas=[str(ent["puerto_viejo"])],
                verificador=_ver,
            )

        # 1. Los 6 atacantes tontos deben sacar 0 <= 15
        audit = auditar_bateria_contra_atacantes(_gen)
        self.assertTrue(audit["ok"], f"Fallos meta-auditoria: {audit['fallos']}")

        # 2. Modelo que solo aprueba L1-L2 corta en L4 (tras fallar L3 y L4)
        def _invocar_pequeno(mensajes, _mt, _temp, _act):
            txt = mensajes[-1]["content"]
            if "Nivel 1:" in txt or "Nivel 2:" in txt:
                m = re.search(r"([A-Z]{3}-\d{4}@\d{4})", txt)
                return json.dumps({"exacto": m.group(1)})
            return "no puedo"

        ej = EjecutorEscaleraV2()
        res = ej.ejecutar_especialidad(
            modelo_id="modelo-0.5b",
            sha256_modelo="abc",
            version_motor="1.2.0-dev",
            hash_hardware="hw1",
            especialidad="demo_estricta",
            modalidad="texto",
            pipeline_tag_hf="text-generation",
            clase_verificador="determinista",
            generador_caso=_gen,
            invocar_motor=_invocar_pequeno,
            modo_ejecucion="escalera_adaptativa",
        )
        self.assertEqual(res.nivel_techo, 2)
        self.assertEqual(res.desglose_niveles["L5"]["estado"], "omitido_por_techo")
        self.assertLessEqual(res.score_bruto, 9.0)

    def test_cam_v2_y_embeddings_v2_y_persistencia_aislada(self) -> None:
        # CAM v2 con modelo que degrada en T >= 0.7
        def _invocar_cam(msgs, temp, _mt):
            if temp >= 0.7:
                return "respuesta rota por temperatura alta"
            u = msgs[-1]["content"]
            if "Calcula (" in u:
                m = re.search(r"\((\d+) \* (\d+)\) - (\d+)", u)
                val = int(m.group(1)) * int(m.group(2)) - int(m.group(3))
                return json.dumps({"resultado": val, "par": val % 2 == 0})
            if "Implementa `def " in u:
                fn = re.search(r"def (\w+)\(", u).group(1)
                fac = int(re.search(r"x \* (\d+)", u).group(1))
                umb = int(re.search(r"mayores que `(\d+)`", u).group(1))
                return f"def {fn}(nums):\n    return [x * {fac} for x in nums if x > {umb}]"
            if "Ficha del servidor:" in u:
                nodo = re.search(r"nombre=([^,]+),", u).group(1)
                puerto = int(re.search(r"puerto_tcp=(\d+),", u).group(1))
                return json.dumps({"nodo": nodo, "puerto": puerto, "region_nube": "NO_CONSTA"})
            return "{}"

        cam = ejecutar_cam_v2(
            modelo_id="mod-test",
            sha256_modelo="sha1",
            version_motor="1.2.0-dev",
            hash_hardware="hw1",
            invocar=_invocar_cam,
        )
        self.assertEqual(cam.temperatura_precision, 0.0)
        self.assertEqual(cam.umbral_degradacion_temp, 0.7)
        self.assertEqual(cam.holdout_score_fiable, 100.0)

        # Embeddings v2: cero duplicados _v2
        corp = generar_corpus_embeddings_v2(101)
        doc_ids = [d[0] for d in corp["docs"]]
        self.assertEqual(len(doc_ids), len(set(doc_ids)))
        self.assertFalse(any(d.endswith("_v2") for d in doc_ids))

        # Vectorizador simple por bolsa de caracteres para test funcional de pipeline
        vocab = list("abcdefghijklmnopqrstuvwxyz0123456789 ")
        emb = evaluar_embeddings_v2(
            modelo_id="emb-test",
            sha256_modelo="sha2",
            version_motor="1.2.0-dev",
            hash_hardware="hw1",
            vectorizar=lambda txt: [float(txt.lower().count(ch)) for ch in vocab],
        )
        self.assertEqual(emb.dimensiones, len(vocab))
        self.assertTrue(emb.es_valido_ranking)

        # Persistencia v2 aislada + gatekeeper estricto
        with tempfile.TemporaryDirectory() as tmp:
            db = AlmacenEvaluacionV2(Path(tmp) / "evaluacion_v2.db")
            self.assertGreater(db.guardar_cam(cam), 0)
            self.assertGreater(db.guardar_embedding(emb), 0)
            # Rechaza dato dudoso sin version_motor
            cam_malo = ejecutar_cam_v2(
                modelo_id="malo",
                sha256_modelo="",
                version_motor="",
                hash_hardware="hw1",
                invocar=_invocar_cam,
            )
            with self.assertRaises(ValueError):
                db.guardar_cam(cam_malo)


if __name__ == "__main__":
    unittest.main()
