# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias para IDEA-012 (CodeGraph: AST poliglota, watcher, blast radius, MCP y multi-agente)."""

import json
import tempfile
import unittest
from pathlib import Path

from guarida_manager.cache import GestorCache
from guarida_manager.mcp.server import ServidorMCPGuarida
from guarida_manager.opencode_integrator import (
    instalar_mcp_multi_agente,
    sincronizar_config_opencode,
)
from guarida_manager.proyectos import GestorProyectos
from guarida_manager.vigilante_archivos import VigilanteArchivosProyecto


class TestIdea012CodeGraph(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.cache = GestorCache(self.base / "config.db")
        self.gestor = GestorProyectos(gestor_cache=self.cache)
        self.repo = self.base / "repo_poliglota"
        self.repo.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_ast_poliglota_js_y_persistencia_en_grafo(self):
        (self.repo / "auth.js").write_text(
            "import { hashToken } from './crypto.js';\n"
            "export class AuthService extends BaseService {\n"
            "  login(user) {\n"
            "    return hashToken(user);\n"
            "  }\n"
            "}\n"
            "export function verificarSesion(tok) {\n"
            "  return hashToken(tok);\n"
            "}\n",
            encoding="utf-8",
        )
        (self.repo / "crypto.js").write_text(
            "export function hashToken(val) {\n"
            "  return String(val);\n"
            "}\n",
            encoding="utf-8",
        )
        proy = self.gestor.crear_proyecto("Poliglota", self.repo)
        res = self.gestor.escanear_e_indexar_proyecto(proy.id)
        self.assertGreaterEqual(res["nodos_ast"], 4)

        nodos = self.cache.buscar_nodos_ast(proy.id, "verificarSesion")
        self.assertTrue(nodos)
        self.assertEqual(nodos[0]["ruta_archivo"], "auth.js")

    def test_blast_radius_codigo_muerto_y_ciclos_ast(self):
        (self.repo / "nucleo.py").write_text(
            "def calcular_hash(x):\n"
            "    return str(x)\n\n"
            "def funcion_muerta_sin_uso():\n"
            "    return 42\n",
            encoding="utf-8",
        )
        (self.repo / "servicio.py").write_text(
            "from nucleo import calcular_hash\n\n"
            "def procesar(dato):\n"
            "    return calcular_hash(dato)\n",
            encoding="utf-8",
        )
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_servicio.py").write_text(
            "from servicio import procesar\n\n"
            "def test_ok():\n"
            "    assert procesar('a') == 'a'\n",
            encoding="utf-8",
        )
        (self.repo / "ciclo_a.py").write_text(
            "from ciclo_b import b_fn\n"
            "def a_fn():\n"
            "    return b_fn()\n",
            encoding="utf-8",
        )
        (self.repo / "ciclo_b.py").write_text(
            "from ciclo_a import a_fn\n"
            "def b_fn():\n"
            "    return a_fn()\n",
            encoding="utf-8",
        )

        proy = self.gestor.crear_proyecto("ImpactoAST", self.repo)
        self.gestor.escanear_e_indexar_proyecto(proy.id)

        br = self.cache.calcular_blast_radius(
            proy.id,
            ["nucleo.py::raiz::funcion::calcular_hash"],
            max_profundidad=3,
        )
        self.assertGreaterEqual(br["total_afectados"], 2)
        self.assertIn("servicio.py", br["modulos_afectados"])
        self.assertIn("tests/test_servicio.py", br["tests_afectados"])

        muertos = self.cache.detectar_codigo_muerto(proy.id, incluir_tests=False)
        nombres_muertos = {m["nombre"] for m in muertos}
        self.assertIn("funcion_muerta_sin_uso", nombres_muertos)

        ciclos = self.cache.detectar_ciclos_ast(proy.id)
        self.assertTrue(ciclos)

    def test_mcp_guarida_explorar_y_analizar_impacto(self):
        (self.repo / "motor.py").write_text(
            "def validar_entrada(v):\n"
            "    return bool(v)\n",
            encoding="utf-8",
        )
        (self.repo / "api.py").write_text(
            "from motor import validar_entrada\n"
            "def manejar_peticion(p):\n"
            "    return validar_entrada(p)\n",
            encoding="utf-8",
        )
        proy = self.gestor.crear_proyecto("McpCodeGraph", self.repo)
        self.gestor.escanear_e_indexar_proyecto(proy.id)
        mcp = ServidorMCPGuarida(gestor_cache=self.cache, gestor_proyectos=self.gestor)

        nombres_tools = {t["name"] for t in mcp.definiciones_herramientas()}
        self.assertIn("guarida_explorar", nombres_tools)
        self.assertIn("guarida_analizar_impacto", nombres_tools)

        res_exp = mcp._ejecutar_herramienta(
            "guarida_explorar",
            {"proyecto_id": proy.id, "consulta": "validar_entrada", "top_k": 3},
        )
        self.assertIn("validar_entrada", res_exp["contexto"])
        self.assertTrue(res_exp["simbolos_coincidentes"])
        self.assertIsNotNone(res_exp["blast_radius"])
        self.assertIn("api.py", res_exp["blast_radius"]["modulos_afectados"])

        res_imp = mcp._ejecutar_herramienta(
            "guarida_analizar_impacto",
            {
                "proyecto_id": proy.id,
                "modo": "completo",
                "nodos_semilla": ["motor.py::raiz::funcion::validar_entrada"],
            },
        )
        self.assertIn("blast_radius", res_imp)
        self.assertIn("codigo_muerto", res_imp)
        self.assertIn("ciclos", res_imp)

    def test_vigilante_archivos_con_debounce(self):
        (self.repo / "uno.py").write_text("x = 1\n", encoding="utf-8")
        eventos: list[list[str]] = []
        vigilante = VigilanteArchivosProyecto(
            self.repo,
            callback_cambio=lambda rutas: eventos.append(rutas),
            debounce_ms=200,
        )
        vigilante._huellas = vigilante.escanear_huellas()
        (self.repo / "uno.py").write_text("x = 2000\n", encoding="utf-8")

        cambiados = vigilante.detectar_y_encolar_cambios(ahora=10.0)
        self.assertEqual(cambiados, ["uno.py"])
        # Antes del debounce no dispara
        self.assertEqual(vigilante.procesar_cambios_pendientes(ahora=10.1), [])
        self.assertEqual(eventos, [])
        # Tras el debounce dispara exactamente una vez
        self.assertEqual(vigilante.procesar_cambios_pendientes(ahora=10.25), ["uno.py"])
        self.assertEqual(eventos, [["uno.py"]])

    def test_instalador_mcp_multi_agente_con_backup(self):
        rutas = {
            "opencode": self.base / "opencode.json",
            "claude_code": self.base / ".claude.json",
            "codex": self.base / ".codex" / "mcp.json",
            "cursor": self.base / ".cursor" / "mcp.json",
            "gemini_cli": self.base / ".gemini" / "settings.json",
        }
        rutas["claude_code"].write_text('{"theme": "dark"}\n', encoding="utf-8")

        res = instalar_mcp_multi_agente(
            rutas_override=rutas,
            python_exe="python.exe",
            hacer_backup=True,
        )
        self.assertTrue(res["ok"])
        self.assertTrue((self.base / ".claude.json.bak").is_file())
        claude_data = json.loads(rutas["claude_code"].read_text(encoding="utf-8"))
        self.assertEqual(claude_data["theme"], "dark")
        self.assertIn("guarida-mcp", claude_data["mcpServers"])

        oc_data = json.loads(rutas["opencode"].read_text(encoding="utf-8"))
        self.assertIn("guarida-mcp", oc_data["mcp"])

        # Verificar tambien sincronizar_config_opencode incluye MCP
        res_oc = sincronizar_config_opencode(
            ruta_config=self.base / "oc2.json",
            modelo_id="qwen2.5-coder-7b-q4",
        )
        self.assertTrue(res_oc["mcp_registrado"])
        oc2 = json.loads((self.base / "oc2.json").read_text(encoding="utf-8"))
        self.assertIn("guarida-mcp", oc2["mcp"])


if __name__ == "__main__":
    unittest.main()
