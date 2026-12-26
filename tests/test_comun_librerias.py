# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path

from guarida_manager.comun import (
    a_float_o_none,
    a_int_o_none,
    ahora_utc_iso,
    asegurar_columnas,
    asegurar_dir,
    calcular_pilares_globales,
    calcular_sha256,
    calcular_viabilidad_operativa,
    cargar_json_seguro,
    conexion_sqlite_wal,
    ejecutar_comando_seguro,
    escribir_json_atomico,
    extraer_json_llm,
    invocar_modelo_texto,
    leer_json_archivo,
    promedio_disponible,
    resolver_nivel_evaluacion,
    validar_url_https_permitida,
    volcar_json,
)


class _FakeChatClient:
    def completar_chat(self, mensajes, temperatura, max_tokens):
        return {"choices": [{"message": {"content": f"chat:{temperatura}:{max_tokens}:{len(mensajes)}"}}]}


class _FakeTextClient:
    def completar_texto(self, prompt, n_predict, temperatura):
        return {"content": f"text:{temperatura}:{n_predict}:{bool(prompt)}"}


class TestComunLibrerias(unittest.TestCase):
    def test_serializacion_segura(self) -> None:
        self.assertEqual(a_float_o_none("3.5"), 3.5)
        self.assertIsNone(a_float_o_none(None))
        self.assertIsNone(a_float_o_none(True))
        self.assertEqual(a_int_o_none("7"), 7)
        self.assertIsNone(a_int_o_none("abc"))
        self.assertEqual(cargar_json_seguro('{"a": 1}'), {"a": 1})
        self.assertEqual(cargar_json_seguro("{roto", {"ok": False}), {"ok": False})
        self.assertEqual(extraer_json_llm("```json\n{\"k\": 2}\n```"), {"k": 2})
        self.assertEqual(extraer_json_llm("Salida: [1, 2, 3] fin"), [1, 2, 3])
        self.assertIsNone(extraer_json_llm("sin json"))

    def test_metricas_niveles_y_pilares(self) -> None:
        self.assertEqual(promedio_disponible([100, None, 50, "bad"]), 75.0)
        self.assertIsNone(promedio_disponible([None, "x"]))

        # Plan Auto completo (16 tecnicas + 10 creativas = 26)
        self.assertEqual(resolver_nivel_evaluacion("quick")["reps"], 1)
        self.assertEqual(resolver_nivel_evaluacion("quick")["temperaturas"], [0.1, 0.7])
        self.assertEqual(resolver_nivel_evaluacion("standard")["reps"], 2)
        self.assertEqual(resolver_nivel_evaluacion("standard")["temperaturas"], [0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
        self.assertEqual(resolver_nivel_evaluacion("deep")["capa_especialidades"], "deep")
        self.assertEqual(
            resolver_nivel_evaluacion("deep")["temperaturas"],
            [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
        )

        # Plan especifico de las 10 creativas/humanas
        self.assertEqual(resolver_nivel_evaluacion("quick", modo="creativas")["temperaturas"], [0.7])
        self.assertEqual(
            resolver_nivel_evaluacion("standard", modo="creativas")["temperaturas"],
            [0.4, 0.6, 0.8, 1.0],
        )
        self.assertEqual(
            resolver_nivel_evaluacion("deep", modo="creativas")["temperaturas"],
            [0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
        )

        self.assertIsNone(calcular_viabilidad_operativa(0))
        self.assertGreater(calcular_viabilidad_operativa(30, 500), calcular_viabilidad_operativa(4, 5000))

        pil = calcular_pilares_globales(
            desglose_precision={"factual_pct": 100, "json_pct": 80, "ttft_p95_ms": 1000},
            especialidades_scores={"obediencia_prompt": 80, "orquestador": 100},
            tok_s_medido=15.0,
        )
        self.assertEqual(pil["fiabilidad_obediencia"], 90.0)
        self.assertEqual(pil["estructura_decision"], 90.0)
        self.assertIsNotNone(pil["viabilidad_operativa"])
        self.assertIsNotNone(pil["score_3pilares"])

        pil_vacio = calcular_pilares_globales(None, None, None)
        self.assertIsNone(pil_vacio["score_3pilares"])

    def test_invocar_modelo_texto(self) -> None:
        self.assertEqual(invocar_modelo_texto(_FakeChatClient(), "s", "u", 0.2, 50), "chat:0.2:50:2")
        self.assertEqual(invocar_modelo_texto(_FakeTextClient(), "s", "u", 0.3, 40), "text:0.3:40:True")
        with self.assertRaises(RuntimeError):
            invocar_modelo_texto(object(), "s", "u")

    def test_db_archivos_fechas_y_red(self) -> None:
        self.assertIn("T", ahora_utc_iso())
        self.assertIn("á", volcar_json({"t": "á"}))
        with tempfile.TemporaryDirectory() as tmp:
            base = asegurar_dir(Path(tmp) / "sub" / "nested")
            jf = escribir_json_atomico(base / "cfg.json", {"ok": True, "n": 3})
            self.assertEqual(leer_json_archivo(jf), {"ok": True, "n": 3})
            self.assertEqual(leer_json_archivo(base / "no_existe.json", {"d": 1}), {"d": 1})
            self.assertEqual(len(calcular_sha256(jf)), 64)

            db = base / "test.db"
            with conexion_sqlite_wal(db) as conn:
                conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY);")
                added = asegurar_columnas(conn, "items", {"nombre": "TEXT DEFAULT ''", "nota": "REAL"})
                self.assertEqual(set(added), {"nombre", "nota"})
                self.assertEqual(asegurar_columnas(conn, "items", {"nombre": "TEXT"}), [])

        self.assertEqual(
            validar_url_https_permitida("https://api.github.com/repos/a/b", ["api.github.com"]),
            "https://api.github.com/repos/a/b",
        )
        with self.assertRaises(ValueError):
            validar_url_https_permitida("http://api.github.com/a", ["api.github.com"])
        with self.assertRaises(ValueError):
            validar_url_https_permitida("https://evil.example/a", ["api.github.com"])

        import sys
        res_cmd = ejecutar_comando_seguro([sys.executable, "-c", "print('ok_cmd')"])
        self.assertEqual(res_cmd.returncode, 0)
        self.assertEqual(res_cmd.stdout.strip(), "ok_cmd")


if __name__ == "__main__":
    unittest.main()
