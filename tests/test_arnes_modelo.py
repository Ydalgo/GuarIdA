# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias para el Arnes Programatico de Modelos y ast-grep externo (ADR-029)."""

import json
import tempfile
import unittest
from pathlib import Path

from guarida_manager.arnes_modelo import (
    analizar_consulta_para_recuperacion,
    buscar_patron_ast_externo,
    comprimir_contexto_rag_por_frases,
    evaluar_calculo_seguro,
    leer_ventana_lineas_segura,
    verificar_anclas_respuesta,
)
from guarida_manager.cache import GestorCache
from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.mcp.server import ServidorMCPGuarida
from guarida_manager.proyectos import GestorProyectos


class TestArnesModelo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.repo = self.base / "repo_arnes"
        self.repo.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_ast_grep_registrado_en_herramientas_bunker(self):
        self.assertIn("ast-grep", GestorHerramientasBunker.HERRAMIENTAS)
        est = GestorHerramientasBunker.verificar_estado_herramienta("ast-grep")
        self.assertEqual(est.id, "ast-grep")
        self.assertFalse(est.es_critica)

    def test_analisis_consulta_y_poda_extractiva_por_frases(self):
        analisis = analizar_consulta_para_recuperacion(
            "Segun el Articulo 14 de server.py, que dice validar_token y ademas como funciona el timeout?"
        )
        self.assertIn(analisis.intencion, ("cita_exacta", "estructural_codigo"))
        self.assertGreater(analisis.peso_lexico, analisis.peso_denso)
        self.assertGreaterEqual(len(analisis.subconsultas), 2)

        relleno = " ".join(
            f"Frase introductoria generica numero {i} sobre historia administrativa sin relacion."
            for i in range(12)
        )
        bloque = (
            "[Fuente: reglamento.md:10-45 (Sección: Garantias, Relevancia: 0.91)]\n"
            f"{relleno} El Articulo 14 establece un plazo maximo improrrogable de 15 dias habiles para resolver. {relleno}"
        )
        comprimido, ahorro = comprimir_contexto_rag_por_frases(
            bloque, "Cual es el plazo maximo del Articulo 14?"
        )
        self.assertGreater(ahorro, 100)
        self.assertIn("[Fuente: reglamento.md:10-45", comprimido)
        self.assertIn("15 dias habiles", comprimido)

    def test_busqueda_patron_ast_lectura_segura_calculadora_y_verificador(self):
        (self.repo / "calc.py").write_text(
            "def procesar_pago(importe, tasa):\n"
            "    return importe * tasa\n",
            encoding="utf-8",
        )
        (self.repo / ".env").write_text("SECRET=123\n", encoding="utf-8")

        res_ast = buscar_patron_ast_externo(
            self.repo,
            patron="def $FUNC($$$ARGS):",
            lenguaje="python",
        )
        self.assertGreaterEqual(res_ast["total"], 1)
        self.assertEqual(res_ast["coincidencias"][0]["archivo"], "calc.py")

        ventana = leer_ventana_lineas_segura(self.repo, "calc.py", 1, 2)
        self.assertIn("1: def procesar_pago", ventana["contenido"])

        with self.assertRaises(PermissionError):
            leer_ventana_lineas_segura(self.repo, ".env", 1, 5)
        with self.assertRaises(PermissionError):
            leer_ventana_lineas_segura(self.repo, "../fuera.txt", 1, 5)

        calc = evaluar_calculo_seguro("round((1250 * 0.21) + min(10, 4), 2)")
        self.assertEqual(calc["resultado"], 266.5)
        with self.assertRaises(ValueError):
            evaluar_calculo_seguro("__import__('os').system('echo 1')")

        ver_ok = verificar_anclas_respuesta(
            "Segun calc.py el plazo es de 15 dias.",
            "Fuente calc.py: plazo de 15 dias.",
        )
        self.assertTrue(ver_ok["verificado"])

        ver_mal = verificar_anclas_respuesta(
            "Segun fantasma.py la multa es de 9876 euros.",
            "Fuente calc.py: plazo de 15 dias.",
        )
        self.assertFalse(ver_mal["verificado"])
        self.assertIn("fantasma.py", ver_mal["archivos_no_encontrados"])
        self.assertIn("9876", ver_mal["cifras_sin_respaldo"])

    def test_herramientas_arnes_expuestas_en_mcp(self):
        cache = GestorCache(self.base / "config.db")
        gestor = GestorProyectos(gestor_cache=cache)
        (self.repo / "app.py").write_text("def iniciar_motor(cfg):\n    return True\n", encoding="utf-8")
        proy = gestor.crear_proyecto("ArnesMCP", self.repo)
        mcp = ServidorMCPGuarida(gestor_cache=cache, gestor_proyectos=gestor)

        nombres = {t["name"] for t in mcp.definiciones_herramientas()}
        self.assertTrue(
            {
                "guarida_buscar_patron_ast",
                "guarida_inspeccionar_lineas",
                "guarida_calcular_expresion",
                "guarida_verificar_respuesta",
            }.issubset(nombres)
        )

        resp = mcp.procesar_mensaje({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "guarida_calcular_expresion",
                "arguments": {"expresion": "12 * 8 + 4"},
            },
        })
        datos = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(datos["resultado"], 100)


if __name__ == "__main__":
    unittest.main()
