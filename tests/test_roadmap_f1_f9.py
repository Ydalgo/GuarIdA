# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias de los bloques F1, F2, F4, F5, F7, F8 y F9 del roadmap."""

import sqlite3
import struct
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from guarida_manager.downloader.espacio_head import (
    ReservaEspacioCola,
    consultar_tamano_head,
)
from guarida_manager.evaluacion.dedup_metricas import (
    obtener_ultimas_metricas_deduplicadas,
)
from guarida_manager.motores.adaptador_runtime import (
    CATALOGO_RUNTIMES_NO_GGUF,
    listar_runtimes_no_gguf,
)
from guarida_manager.motores.baterias_multimodales import (
    calcular_cer_wer,
    calcular_rtf,
    evaluar_audio_musica_stats,
    evaluar_tts_roundtrip,
    validar_imagen_png_bytes,
)
from guarida_manager.motores.hibridos_persistencia import (
    formatear_codigo_hibrido,
    listar_hibridos_registrados,
    registrar_evaluacion_hibrido,
)
from guarida_manager.projects.subgrafo_mermaid import (
    generar_subgrafo_mermaid,
    paginar_resultados,
)


class _DummyResp:
    def __init__(self, headers: dict[str, str]) -> None:
        self.headers = headers

    def __enter__(self) -> "_DummyResp":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class TestRoadmapF1F9(unittest.TestCase):
    def test_f1_f2_head_y_reserva_espacio(self) -> None:
        tam = consultar_tamano_head(
            "https://example.invalid/modelo.gguf",
            opener=lambda _req, timeout=5.0: _DummyResp({"Content-Length": "2048"}),
        )
        self.assertEqual(tam, 2048)

        cola = ReservaEspacioCola(margen_seguridad_bytes=100)
        res = cola.reservar("t1", 500, Path("."), espacio_libre_fn=lambda _p: 1000)
        self.assertTrue(res["ok"])
        self.assertEqual(cola.bytes_reservados(), 500)
        with self.assertRaises(ValueError):
            cola.reservar("t2", 500, Path("."), espacio_libre_fn=lambda _p: 1000)
        cola.liberar("t1")
        self.assertEqual(cola.bytes_reservados(), 0)

    def test_f4_runtimes_no_gguf(self) -> None:
        for rid in ("kokoro", "chatterbox", "f5-tts", "ace-step", "musicgen", "flux"):
            self.assertIn(rid, CATALOGO_RUNTIMES_NO_GGUF)
        self.assertEqual(len(listar_runtimes_no_gguf()), 6)

    def test_f5_baterias_multimodales(self) -> None:
        errs = calcular_cer_wer("hola mundo cruel", "hola mundo")
        self.assertGreater(errs["wer_pct"], 0)
        self.assertEqual(calcular_rtf(0.5, 2.0), 0.25)
        rt = evaluar_tts_roundtrip(
            "prueba voz",
            "prueba voz",
            tiempo_sintesis_s=1.0,
            duracion_audio_s=2.0,
            similitud_timbre=0.91,
        )
        self.assertEqual(rt["wer_roundtrip_pct"], 0.0)
        self.assertEqual(rt["rtf"], 0.5)
        stats = evaluar_audio_musica_stats([0.0, 0.5, 1.0, 0.0], sample_rate=4)
        self.assertEqual(stats["duracion_s"], 1.0)
        self.assertEqual(stats["ratio_silencio"], 0.5)
        self.assertEqual(stats["clipping_ratio"], 0.25)
        png = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 512, 512)
        info = validar_imagen_png_bytes(png)
        self.assertTrue(info["ok"])
        self.assertEqual(info["width"], 512)

    def test_f7_hibridos_posicionales_sqlite(self) -> None:
        self.assertNotEqual(
            formatear_codigo_hibrido(["A", "B"]),
            formatear_codigo_hibrido(["B", "A"]),
        )
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "hibridos.db"
            reg = registrar_evaluacion_hibrido(
                db,
                ["emb-a", "emb-b"],
                metodo="rrf",
                recall3_pct=92.0,
                mrr_pct=88.0,
                base_recall3_pct=85.0,
                base_mrr_pct=80.0,
                coste_ram_mb=512.0,
                coste_latencia_ms=14.5,
                mejor_individual_id="emb-a",
            )
            self.assertEqual(reg["delta_recall3"], 7.0)
            self.assertEqual(reg["delta_mrr"], 8.0)
            rows = listar_hibridos_registrados(db)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["codigo_hyb"], "HYB2[emb-a>emb-b] (rrf)")

    def test_f8_subgrafo_mermaid_y_paginacion(self) -> None:
        aristas = [("a", "b"), ("b", "c"), ("c", "d")]
        g = generar_subgrafo_mermaid(aristas, "a", max_saltos=2)
        self.assertIn("flowchart LR", g)
        self.assertIn("n_a", g)
        self.assertIn("n_c", g)
        self.assertNotIn("n_d", g)
        pag = paginar_resultados(list(range(10)), offset=3, limit=4)
        self.assertEqual(pag["items"], [3, 4, 5, 6])
        self.assertTrue(pag["has_more"])
        self.assertEqual(pag["next_offset"], 7)

    def test_f9_deduplicacion_metricas_especialidades(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "m.db"
            with closing(sqlite3.connect(str(db))) as conn:
                conn.execute(
                    """
                    CREATE TABLE metricas_especialidades (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        modelo_id TEXT, especialidad TEXT, temperatura REAL, score REAL
                    )
                    """
                )
                conn.executemany(
                    "INSERT INTO metricas_especialidades (modelo_id, especialidad, temperatura, score) VALUES (?, ?, ?, ?)",
                    [
                        ("m1", "internet", 0.1, 40.0),
                        ("m1", "internet", 0.1, 90.0),
                        ("m1", "internet", 0.7, 75.0),
                    ],
                )
                conn.commit()
            rows = obtener_ultimas_metricas_deduplicadas(db, modelo_id="m1")
            self.assertEqual(len(rows), 2)
            por_temp = {r["temperatura"]: r["score"] for r in rows}
            self.assertEqual(por_temp[0.1], 90.0)
            self.assertEqual(por_temp[0.7], 75.0)


if __name__ == "__main__":
    unittest.main()
