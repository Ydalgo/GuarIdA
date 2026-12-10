# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from guarida_manager.arnes_modelo import (
    construir_gramatica_gbnf_json_estandar,
    ejecutar_herramienta_arnes,
    extraer_llamadas_herramienta_universal,
    podar_fragmento_por_frases,
    pre_inferencia_zero_turn,
)
from guarida_manager.cache import GestorCache
from guarida_manager.coordinador_cpu import CoordinadorCPU
from guarida_manager.motor_contexto_hibrido import (
    CacheTokenizadoSHA256,
    calcular_prevision_capacidad_hardware,
    construir_texto_indice_contextual,
    determinar_perfil_hardware_rag,
    extraer_anclas_documento,
    generar_resumen_extractivo_documento,
    ordenar_lost_in_the_middle,
    segmentar_parent_child,
)
from guarida_manager.web.server import ControladorWebGuarida


class TestIdeas077078079(unittest.TestCase):
    def test_idea_078_motor_contexto_hibrido_y_proteccion_condicional(self):
        hw_ligero = SimpleNamespace(ram_total_gb=8.0, gtt_disponible_gb=2.0, tipo_gpu_principal="cpu")
        perfil = determinar_perfil_hardware_rag(hw_ligero)
        self.assertEqual(perfil.nombre, "light")
        self.assertEqual(perfil.modo_embedding, "bajo_demanda")

        hw_pro = SimpleNamespace(ram_total_gb=32.0, gtt_disponible_gb=12.0, tipo_gpu_principal="nvidia_cuda")
        self.assertEqual(determinar_perfil_hardware_rag(hw_pro).nombre, "pro")

        texto = (
            "El Articulo 14 establece un plazo de 30 dias para presentar el informe RGPD el 2026-05-01. "
            "Salvo que exista autorizacion expresa, no se permite exportar datos fuera del bunker. "
            "El coste base es 1500 EUR en entorno local. "
            "Otro parrafo de relleno sin relacion directa con plazos ni importes administrativos. "
            "Texto adicional de cierre sobre mantenimiento general de archivos y copias."
        )
        anclas = extraer_anclas_documento(texto)
        self.assertTrue(any("14" in a for a in anclas))
        self.assertIn("2026-05-01", anclas)

        resumen = generar_resumen_extractivo_documento(texto, ruta="normativa.md", max_frases=2)
        self.assertIn("normativa.md", resumen)

        idx_txt = construir_texto_indice_contextual("normativa.md", "Plazos", texto, anclas)
        self.assertTrue(idx_txt.startswith("[Doc: normativa.md | Seccion: Plazos"))

        padres = segmentar_parent_child(texto * 6, "normativa.md", padre_chars=600, hijo_chars=220)
        self.assertGreaterEqual(len(padres), 2)
        self.assertGreaterEqual(len(padres[0]["hijos"]), 1)

        podado = podar_fragmento_por_frases(
            "[Fuente: normativa.md:1-10]\n" + texto,
            "cual es el plazo del Articulo 14",
            max_frases=1,
            ventana_vecina=0,
        )
        self.assertIn("Salvo que exista autorizacion", podado)

        cache_tok = CacheTokenizadoSHA256()
        n1 = cache_tok.contar("hola mundo guarida", tokenizador=lambda t: 3)
        n2 = cache_tok.contar("hola mundo guarida")
        self.assertEqual(n1, 3)
        self.assertEqual(n2, 3)

        reorden = ordenar_lost_in_the_middle([
            {"id": "a", "relevancia": 0.9},
            {"id": "b", "relevancia": 0.8},
            {"id": "c", "relevancia": 0.5},
            {"id": "d", "relevancia": 0.2},
        ])
        self.assertEqual(reorden[0]["id"], "a")
        self.assertEqual(reorden[-1]["id"], "b")

        cap = calcular_prevision_capacidad_hardware(
            hw_ligero,
            [{"n_tokens_est": 500} for _ in range(25)],
            ctx_size=2048,
        )
        self.assertEqual(cap["modo_contexto_recomendado"], "resumen_map_reduce")

    def test_idea_079_arnes_zero_turn_tool_call_y_gbnf(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_f = Path(tmp) / "calc.py"
            ruta_f.write_text("def suma(a, b):\n    return a + b\n", encoding="utf-8")

            zt = pre_inferencia_zero_turn(
                "calcula 12 * 4 + 2 y revisa calc.py:1-2",
                raiz_proyecto=tmp,
            )
            self.assertTrue(zt["activo"])
            self.assertIn("calcular_expresion", zt["herramientas"])
            self.assertIn("inspeccionar_lineas", zt["herramientas"])
            self.assertIn("50", zt["contexto_inyectado"])
            self.assertIn("def suma", zt["contexto_inyectado"])

            llamadas = extraer_llamadas_herramienta_universal(
                "<tool_call>{'name': 'inspeccionar_lineas', 'arguments': {'ruta': 'calc.py', 'inicio': 1, 'fin': 2}}</tool_call>"
            )
            self.assertEqual(len(llamadas), 1)
            self.assertEqual(llamadas[0]["name"], "inspeccionar_lineas")

            res_tool = ejecutar_herramienta_arnes(
                llamadas[0]["name"],
                llamadas[0]["arguments"],
                raiz_proyecto=tmp,
            )
            self.assertIn("def suma", res_tool["contenido"])

            gbnf = construir_gramatica_gbnf_json_estandar()
            self.assertIn("root   ::= object", gbnf)

    def test_idea_077_asistente_fases_y_controlador_web(self):
        coord = CoordinadorCPU()
        hw = SimpleNamespace(ram_total_gb=16.0, nombre_gpu_principal="Intel Iris Xe", gtt_disponible_gb=8.0)
        catalogo = [
            {"id": "qwen2.5-3b-chat-q4", "nombre_legible": "Qwen 2.5 3B", "tamano_gb": 2.1, "en_disco": True, "compatible": True, "cabe_en_memoria": True, "categoria": "chat"},
            {"id": "qwen2.5-coder-7b-q4", "nombre_legible": "Qwen Coder 7B", "tamano_gb": 4.7, "en_disco": False, "compatible": True, "cabe_en_memoria": True, "categoria": "codigo"},
        ]

        res_sec = coord.asistente_fases_lenguaje_natural(
            "configura el modo mas seguro rgpd y sincroniza opencode",
            hw_info=hw,
            modelos_catalogo=catalogo,
        )
        self.assertEqual(res_sec["intencion"], "configuracion_seguridad")
        self.assertTrue(res_sec["requiere_confirmacion"])
        self.assertFalse(res_sec["aplicado"])
        endpoints = {a["endpoint"] for a in res_sec["acciones_propuestas"]}
        self.assertIn("/api/privacy", endpoints)
        self.assertIn("/api/opencode/sync", endpoints)

        res_mod = coord.asistente_fases_lenguaje_natural(
            "busco un modelo de codigo compatible con mi equipo",
            hw_info=hw,
            modelos_catalogo=catalogo,
        )
        self.assertEqual(res_mod["intencion"], "filtrar_modelos")
        self.assertEqual(res_mod["modelos_sugeridos"][0]["id"], "qwen2.5-coder-7b-q4")

        res_upd = coord.asistente_fases_lenguaje_natural(
            "esta actualizado llama?",
            hw_info=hw,
            modelos_catalogo=catalogo,
            estado_sistema={
                "actualizaciones": {
                    "llama_cpp": {
                        "version_local": "b12823",
                        "version_remota": "b12900",
                        "hay_actualizacion": True,
                    }
                }
            },
        )
        self.assertEqual(res_upd["intencion"], "estado_motor_y_actualizaciones")
        self.assertIn("b12823", res_upd["respuesta"])
        self.assertIn("b12900", res_upd["respuesta"])
        self.assertTrue(any(a["endpoint"] == "/api/updates/apply" for a in res_upd["acciones_propuestas"]))

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "c.db")
            cli = MagicMock()
            cli.esta_disponible.return_value = True
            cli.completar_chat.side_effect = [
                {"choices": [{"message": {"content": '<tool_call>{"name": "calcular_expresion", "arguments": {"expresion": "6 * 7"}}</tool_call>'}}], "usage": {"prompt_tokens": 10, "completion_tokens": 10}},
                {"choices": [{"message": {"content": "El resultado es 42."}}], "usage": {"prompt_tokens": 20, "completion_tokens": 5}},
            ]
            srv_mock = MagicMock()
            srv_mock.esta_activo.return_value = False
            srv_mock.obtener_estado.return_value = {"activo": False, "ctx_size": 4096}
            ctrl = ControladorWebGuarida(gestor_cache=cache, gestor_server=srv_mock, cliente=cli)

            proy_dir = Path(tmp) / "repo"
            proy_dir.mkdir()
            (proy_dir / "app.py").write_text("x = 42\n", encoding="utf-8")
            proy = ctrl.crear_proyecto("Demo", str(proy_dir))["proyecto"]
            cap = ctrl.obtener_prevision_capacidad_proyecto(proy["id"])
            self.assertIn("perfil", cap)

            turno = ctrl.procesar_turno_chat("cuanto es 6 * 7 en el proyecto", proyecto_id=proy["id"])
            self.assertIn("42", turno["respuesta"])
            self.assertGreaterEqual(cli.completar_chat.call_count, 2)

            asist = ctrl.consultar_asistente_fases("que hace la fase 7")
            self.assertEqual(asist["intencion"], "explicar_fase_o_hardware")
            self.assertIn("Fase 7", asist["respuesta"])


if __name__ == "__main__":
    unittest.main()
