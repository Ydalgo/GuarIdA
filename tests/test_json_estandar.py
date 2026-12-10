# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import tempfile
import unittest
from pathlib import Path

from guarida_manager.apoyo_clinico import extraer_llamada_herramienta_clinica
from guarida_manager.cache import GestorCache
from guarida_manager.json_estandar import (
    exportar_json_estandar,
    extraer_llamadas_herramienta_universal,
    importar_json_tolerante,
    instruccion_salida_json_compacta,
)
from guarida_manager.mcp.server import ServidorMCPGuarida
from guarida_manager.proyectos import GestorProyectos


class TestJsonEstandar(unittest.TestCase):
    def test_reparacion_markdown_comas_comentarios_y_python_literales(self):
        crudo = (
            "Aqui tienes el resultado:\n"
            "```json\n"
            "{\n"
            "  // comentario\n"
            "  'tool': 'guarida_analizar_patron_clinico',\n"
            "  'activo': True,\n"
            "  'items': [1, 2,],\n"
            "}\n"
            "```\n"
            "Espero que sirva."
        )
        res = importar_json_tolerante(crudo, campos_requeridos=["tool", "activo"])
        self.assertTrue(res.ok)
        self.assertTrue(res.reparado)
        self.assertEqual(res.datos["tool"], "guarida_analizar_patron_clinico")
        self.assertTrue(res.datos["activo"])
        self.assertEqual(res.datos["items"], [1, 2])
        self.assertNotIn("\n", res.json_estandar)

    def test_reparacion_json_truncado_por_max_tokens(self):
        truncado = '{"paciente_id": "PAC-1", "notas": ["ansiedad", "insomnio"'
        res = importar_json_tolerante(truncado, campos_requeridos=["paciente_id", "notas"])
        self.assertTrue(res.ok)
        self.assertIn("cierre_delimitadores_truncados", res.reparaciones_aplicadas)
        self.assertEqual(res.datos["notas"], ["ansiedad", "insomnio"])

    def test_conversion_clave_valor_compacto_y_ahorro_tokens(self):
        kv_txt = "modelo: qwen3-4b\nactivo: true\ntok_s: 28.5\n"
        res = importar_json_tolerante(kv_txt)
        self.assertTrue(res.ok)
        self.assertIn("conversion_clave_valor_a_json", res.reparaciones_aplicadas)
        self.assertEqual(res.datos["tok_s"], 28.5)

        compacto = exportar_json_estandar(res.datos, compacto=True)
        legible = exportar_json_estandar(res.datos, compacto=False)
        self.assertLess(len(compacto), len(legible))

    def test_validacion_campos_requeridos_detecta_faltantes(self):
        res = importar_json_tolerante('{"a": 1}', campos_requeridos=["a", "b"])
        self.assertFalse(res.ok)
        self.assertTrue(any("b" in e for e in res.errores))

    def test_tool_call_clinico_tolerante_y_mcp_normalizar_json(self):
        llamada = extraer_llamada_herramienta_clinica(
            "<tool_call>{'tool': 'guarida_analizar_patron_clinico', 'arguments': {'texto': 'hola',},}</tool_call>"
        )
        self.assertEqual(llamada, ("guarida_analizar_patron_clinico", {"texto": "hola"}))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cache = GestorCache(
                ruta_base_datos=tmp_dir / "config.db",
                ruta_db_proyectos=tmp_dir / "proyectos.db",
                ruta_db_sesiones=tmp_dir / "sesiones.db",
            )
            proy = GestorProyectos(gestor_cache=cache)
            mcp = ServidorMCPGuarida(gestor_cache=cache, gestor_proyectos=proy)
            nombres = {t["name"] for t in mcp.definiciones_herramientas()}
            self.assertIn("guarida_normalizar_json", nombres)

            resp = mcp.procesar_mensaje(
                {
                    "jsonrpc": "2.0",
                    "id": 99,
                    "method": "tools/call",
                    "params": {
                        "name": "guarida_normalizar_json",
                        "arguments": {
                            "texto": "```json\n{'k': 1, 'v': True,}\n```",
                            "campos_requeridos": ["k", "v"],
                        },
                    },
                }
            )
            datos = json.loads(resp["result"]["content"][0]["text"])
            self.assertTrue(datos["ok"])
            self.assertEqual(datos["json_estandar"], '{"k":1,"v":true}')
            # Verificar que la respuesta MCP en si misma es JSON compacto sin sangrias
            self.assertNotIn("\n  ", resp["result"]["content"][0]["text"])

    def test_v2_think_urls_nullable_saltos_crudos_claves_y_coercion(self):
        crudo = (
            "<think>Primero pienso en {'borrador': 99} antes de responder</think>\n"
            "Respuesta final:\n"
            "{\n"
            "  /* comentario de bloque */\n"
            '  url: "https://ejemplo.local/api//v1",\n'
            '  estado: "nullable_untrue",\n'
            '  codigo: "def f():\n    return 1",\n'
            '  top_k: "5",\n'
            '  activo: "si",\n'
            "}\n"
        )
        res = importar_json_tolerante(
            crudo,
            campos_requeridos=["url", "estado", "codigo", "top_k", "activo", "modo"],
            tipos_esperados={"top_k": int, "activo": bool},
            valores_defecto={"modo": "exclusivo"},
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.datos["url"], "https://ejemplo.local/api//v1")
        self.assertEqual(res.datos["estado"], "nullable_untrue")
        self.assertEqual(res.datos["codigo"], "def f():\n    return 1")
        self.assertEqual(res.datos["top_k"], 5)
        self.assertIs(res.datos["activo"], True)
        self.assertEqual(res.datos["modo"], "exclusivo")

        inst = instruccion_salida_json_compacta({"ok": True})
        self.assertIn('{"ok":true}', inst)

        calls = extraer_llamadas_herramienta_universal(
            "<tool_call>{tool: 'guarida_calcular_expresion', arguments: {expresion: '2 + 3'}}</tool_call>"
        )
        self.assertEqual(calls, [("guarida_calcular_expresion", {"expresion": "2 + 3"})])


if __name__ == "__main__":
    unittest.main()
