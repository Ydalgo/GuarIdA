# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import tempfile
import unittest
from pathlib import Path

from guarida_manager.cache import GestorCache
from guarida_manager.mcp.server import ServidorMCPGuarida
from guarida_manager.proyectos import GestorProyectos
from guarida_manager.rag_especialidades import (
    GestorRagsEspecialidad,
    validar_documento_contra_criterio,
)
from guarida_manager.web.server import ControladorWebGuarida


class TestRagsEspecialidades(unittest.TestCase):
    def _crear_entorno(self, tmp: str):
        tmp_dir = Path(tmp)
        cache = GestorCache(
            ruta_base_datos=tmp_dir / "config.db",
            ruta_db_proyectos=tmp_dir / "proyectos.db",
            ruta_db_sesiones=tmp_dir / "sesiones.db",
        )
        proy = GestorProyectos(gestor_cache=cache)
        gestor = GestorRagsEspecialidad(
            gestor_proyectos=proy,
            ruta_db=tmp_dir / "rag_esp.db",
            directorio_packs=tmp_dir / "rag_packs",
        )
        return cache, proy, gestor

    def test_validacion_curacion_cientifica_vigencia_y_pais(self):
        ok_psi, _ = validar_documento_contra_criterio(
            "psicologia_psiquiatria",
            "Guia clinica basada en evidencia para Activacion Conductual y TCC.",
        )
        self.assertTrue(ok_psi)

        bad_psi, motivos_psi = validar_documento_contra_criterio(
            "psicologia_psiquiatria",
            "Protocolo basado en constelaciones familiares y biorresonancia.",
        )
        self.assertFalse(bad_psi)
        self.assertGreaterEqual(len(motivos_psi), 2)

        bad_abog, _ = validar_documento_contra_criterio(
            "abogacia",
            "Articulo sobre normativa vigente.",
            pais_usuario="ES",
            pais_documento="MX",
        )
        self.assertFalse(bad_abog)

        bad_abog_der, _ = validar_documento_contra_criterio(
            "abogacia",
            "Texto de ley derogada en 2015.",
            pais_usuario="ES",
            pais_documento="ES",
        )
        self.assertFalse(bad_abog_der)

        bad_inf, _ = validar_documento_contra_criterio(
            "informatica",
            "Instalacion de servidor legacy con Python 2.7 y SSLv3.",
        )
        self.assertFalse(bad_inf)

    def test_aprovisionar_conservar_desestimar_incorporar_y_borrar(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, gestor = self._crear_entorno(tmp)

            esps = {e["especialidad"] for e in gestor.listar_especialidades()}
            self.assertEqual(esps, {"psicologia_psiquiatria", "abogacia", "informatica"})

            res_aprov = gestor.aprovisionar_especialidad("psicologia_psiquiatria")
            self.assertEqual(res_aprov["documentos_conservados"], 5)
            self.assertIn("psi-evidencia-tcc-ac", res_aprov["packs_aprovisionados"])
            self.assertIn("psi-tests-escalas-diagnosticas", res_aprov["packs_aprovisionados"])

            # Desestimar un pack descargado: debe salir del indice activo
            res_des = gestor.cambiar_estado_documento("psi-descartes-organicos", "desestimado")
            self.assertEqual(res_des["documentos_conservados"], 4)

            # Volver a conservarlo: se restaura automaticamente
            res_cons = gestor.cambiar_estado_documento("psi-descartes-organicos", "conservado")
            self.assertEqual(res_cons["documentos_conservados"], 5)

            # Incorporar documento propio rechazado si viola curacion
            with self.assertRaises(ValueError):
                gestor.incorporar_documento_propio(
                    especialidad="psicologia_psiquiatria",
                    titulo="Nota no valida",
                    contenido="Aplicar terapia regresiva y flores de bach.",
                )

            # Incorporar documento propio valido
            res_prop = gestor.incorporar_documento_propio(
                especialidad="psicologia_psiquiatria",
                titulo="Protocolo propio Activacion Conductual",
                contenido="Protocolo interno basado en Activacion Conductual y registro diario de refuerzo positivo.",
            )
            self.assertEqual(res_prop["documentos_conservados"], 6)

            consulta = gestor.consultar_rag_especialidad(
                "psicologia_psiquiatria",
                "Activacion Conductual refuerzo positivo",
                top_k=3,
            )
            self.assertTrue(len(consulta["fuentes"]) >= 1)

            consulta_tests = gestor.consultar_rag_especialidad(
                "psicologia_psiquiatria",
                "PHQ-9 GAD-7 puntos de corte cribado",
                top_k=3,
            )
            self.assertIn("PHQ-9", consulta_tests["contexto"])

            # Borrar definitivamente el documento propio
            res_del = gestor.borrar_documento(res_prop["doc_id"])
            self.assertTrue(res_del["eliminado"])
            self.assertEqual(res_del["documentos_conservados"], 5)

    def test_mcp_y_web_controlador_rag_especialidades(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache, proy, gestor = self._crear_entorno(tmp)
            ctrl = ControladorWebGuarida(
                gestor_cache=cache,
                gestor_rag_especialidades=gestor,
            )
            ctrl.proyectos = proy
            res_web = ctrl.aprovisionar_rag_especialidad("psicologia_psiquiatria")
            self.assertEqual(res_web["documentos_conservados"], 5)

            mcp = ServidorMCPGuarida(
                gestor_cache=cache,
                gestor_proyectos=proy,
                gestor_rag_especialidades=gestor,
            )
            nombres = {t["name"] for t in mcp.definiciones_herramientas()}
            self.assertIn("guarida_consultar_rag_especialidad", nombres)

            resp = mcp.procesar_mensaje(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "guarida_consultar_rag_especialidad",
                        "arguments": {
                            "especialidad": "psicologia_psiquiatria",
                            "consulta": "TDAH escala DIVA-5 diagnostico diferencial",
                        },
                    },
                }
            )
            datos = json.loads(resp["result"]["content"][0]["text"])
            self.assertEqual(datos["especialidad"], "psicologia_psiquiatria")
            self.assertIn("DIVA-5", datos["contexto"])

    def test_auto_aprovisiona_rag_clinico_al_seleccionar_modelo_clinico(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache, proy, gestor = self._crear_entorno(tmp)
            ctrl = ControladorWebGuarida(
                gestor_cache=cache,
                gestor_rag_especialidades=gestor,
            )
            ctrl.proyectos = proy
            self.assertEqual(len(gestor.listar_documentos("psicologia_psiquiatria")), 0)

            ctrl.guardar_ajuste_fino(modelos_preseleccionados=["mmed-llama3-8b-q4"])
            docs = gestor.listar_documentos("psicologia_psiquiatria")
            self.assertEqual(len(docs), 5)
            self.assertTrue(ctrl.modo_clinico_activo)


if __name__ == "__main__":
    unittest.main()
