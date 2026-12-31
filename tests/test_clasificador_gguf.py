# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias del clasificador preventivo por cabecera GGUF sin carga."""

import struct
import tempfile
import unittest
from pathlib import Path

from guarida_manager.motores.clasificador_gguf import (
    clasificar_modelo_preventivo,
    inspeccionar_cabecera_gguf,
)


def _escribir_gguf_minimo(ruta: Path, arquitectura: str, nombre: str = "modelo-test") -> None:
    def _s(txt: str) -> bytes:
        b = txt.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    kv1 = _s("general.architecture") + struct.pack("<I", 8) + _s(arquitectura)
    kv2 = _s("general.name") + struct.pack("<I", 8) + _s(nombre)
    cab = b"GGUF" + struct.pack("<IQQ", 3, 0, 2)
    ruta.write_bytes(cab + kv1 + kv2)


class TestClasificadorGGUF(unittest.TestCase):
    def test_detecta_arquitectura_asr_no_compatible(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "misterioso.gguf"
            _escribir_gguf_minimo(p, "asr")
            cab = inspeccionar_cabecera_gguf(p)
            self.assertTrue(cab["ok"])
            self.assertEqual(cab["arquitectura"], "asr")

            clas = clasificar_modelo_preventivo("misterioso", ruta_local=p)
            self.assertFalse(clas.compatible_llama_server)
            self.assertEqual(clas.motor_recomendado, "asr-dedicado")
            self.assertIn("asr", clas.secciones)

    def test_detecta_vl_hibrido_por_arquitectura(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "otro.gguf"
            _escribir_gguf_minimo(p, "qwen3vl")
            clas = clasificar_modelo_preventivo("otro", ruta_local=p)
            self.assertTrue(clas.compatible_llama_server)
            self.assertIn("generativo", clas.secciones)
            self.assertIn("vision_vl", clas.secciones)

    def test_detecta_mllama_no_compatible(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "vision.gguf"
            _escribir_gguf_minimo(p, "mllama")
            clas = clasificar_modelo_preventivo("vision", ruta_local=p)
            self.assertFalse(clas.compatible_llama_server)
            self.assertEqual(clas.motor_recomendado, "llama-mllama")

    def test_alerta_preventiva_ram(self) -> None:
        clas = clasificar_modelo_preventivo(
            "modelo-gigante-30b",
            tamano_gb=22.8,
            ram_total_gb=24.0,
        )
        self.assertTrue(any("Riesgo OOM preventivo" in a for a in clas.alertas_preventivas))


if __name__ == "__main__":
    unittest.main()
