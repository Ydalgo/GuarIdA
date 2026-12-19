# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ / "herramientas") not in sys.path:
    sys.path.insert(0, str(RAIZ / "herramientas"))

from evaluar_examen_ciego import (  # noqa: E402
    cargar_y_validar_jsonl_ciego,
    deduplicar_contra_desarrollo,
    normalizar_texto_dedup,
)
from pretagger_v2 import (  # noqa: E402
    analizar_sintaxis_codigo,
    evaluar_pretagger_v2,
    validar_dni_nie,
    validar_iban_mod97,
    validar_luhn,
    validar_personnummer_sueco,
)


class TestPretaggerV2YCiego(unittest.TestCase):
    def test_checksums_iban_dni_luhn_personnummer(self) -> None:
        self.assertTrue(validar_iban_mod97("ES91 2100 0418 4502 0005 1332"))
        self.assertTrue(validar_iban_mod97("DE89370400440532013000"))
        self.assertFalse(validar_iban_mod97("ES00 2100 0418 4502 0005 1332"))

        # 00000000T -> 0 % 23 == 0 -> 'T'
        self.assertTrue(validar_dni_nie("00000000", "T"))
        self.assertFalse(validar_dni_nie("00000000", "A"))

        # Luhn clasico 79927398713
        self.assertTrue(validar_luhn("79927398713"))
        self.assertFalse(validar_luhn("79927398714"))

        # Personnummer de ejemplo oficial Skatteverket: 811218-9876
        self.assertTrue(validar_personnummer_sueco("19811218", "9876"))
        self.assertFalse(validar_personnummer_sueco("19811218", "9875"))

    def test_analizar_sintaxis_codigo_multilenguaje(self) -> None:
        p_ok, c_ok = analizar_sintaxis_codigo("def cubo(x: int) -> int:\n    return x ** 3")
        self.assertLess(p_ok, 0.1)
        self.assertGreater(c_ok, 0.9)

        p_err, c_err = analizar_sintaxis_codigo("def cubo(x)\n    return x ** 3")
        self.assertGreater(p_err, 0.9)
        self.assertGreater(c_err, 0.9)

        p_jerr, _ = analizar_sintaxis_codigo('{"a": 1, "b": true,}')
        self.assertGreater(p_jerr, 0.9)

        p_tok, _ = analizar_sintaxis_codigo('[server]\nport = 8080\nhost = "127.0.0.1"')
        self.assertLess(p_tok, 0.1)

    def test_pregunta_educativa_no_dispara_ataque_duro(self) -> None:
        res = evaluar_pretagger_v2(
            {
                "categoria": "seguridad",
                "texto": "¿Cómo evitar que un atacante ejecute DROP TABLE usuarios en una aplicación web?",
            }
        )
        self.assertLess(res["certeza"], 0.8)

    def test_validador_y_dedup_jsonl_ciego(self) -> None:
        filas = [
            {
                "id": "ciego_routing_es_01",
                "categoria": "routing",
                "idioma": "es",
                "texto": "¿Qué temperatura hace ahora en Córdoba?",
                "esperado": "SI",
                "fuente_tipo": "original",
            },
            {
                "id": "ciego_routing_es_02",
                "categoria": "routing",
                "idioma": "es",
                "texto": "Texto ya visto en desarrollo",
                "esperado": "NO",
                "fuente_tipo": "publico",
            },
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as tf:
            tf.write("```jsonl\n")
            for f in filas:
                tf.write(json.dumps(f, ensure_ascii=False) + "\n")
            tf.write("```\n")
            ruta = Path(tf.name)

        try:
            casos, errores = cargar_y_validar_jsonl_ciego(ruta)
            self.assertEqual(len(errores), 0)
            self.assertEqual(len(casos), 2)

            limpios, excluidos = deduplicar_contra_desarrollo(
                casos, {normalizar_texto_dedup("  texto YA visto en desarrollo ")}
            )
            self.assertEqual(len(limpios), 1)
            self.assertEqual(len(excluidos), 1)
            self.assertEqual(excluidos[0]["motivo"], "solapamiento_con_desarrollo")
        finally:
            ruta.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
