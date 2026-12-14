# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias del bloque Extensiones y UX Opt-In (ADR-038, 046, 064..069)."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from guarida_manager.acciones_so import (
    SUBCOMANDOS_SYSADMIN_SOLO_LECTURA,
    seleccionar_estrategia_automatizacion_escritorio,
)
from guarida_manager.apoyo_clinico import (
    AVISO_CDS_OBLIGATORIO,
    generar_borrador_soap,
    validar_operacion_fhir_solo_lectura,
    verificar_interacciones_rxnorm,
)
from guarida_manager.mcp.hub import ConectorMCP, HubModularMCP
from guarida_manager.msda.catalogos import CatalogoDinamicoMSDA
from guarida_manager.msda.engine import MotorMSDA
from guarida_manager.msda.templates import construir_perfil_accesibilidad
from guarida_manager.reporte_fallos import enviar_reporte_anonimo_relay, sanitizar_payload_anonimo
from guarida_manager.servicios.conectores_optin import (
    ejecutar_sql_solo_lectura_sqlite,
    validar_consulta_sql_solo_lectura,
    validar_peticion_protocolo_optin,
)
from guarida_manager.servicios.contratos import CATALOGO_OPERACIONES_SIL
from guarida_manager.worker.capabilities.vision_determinista import (
    construir_salida_visual_json,
    enrutar_tarea_visual,
)


class TestExtensionesYUXOptIn(unittest.TestCase):
    def test_clinica_sil_rxnorm_soap_y_fhir_solo_lectura_adr038(self) -> None:
        self.assertEqual(CATALOGO_OPERACIONES_SIL["fhir.read_patient"], "lectura")
        self.assertEqual(CATALOGO_OPERACIONES_SIL["fhir.write_note"], "escritura_sensible")

        rx = verificar_interacciones_rxnorm(["Warfarina", "Ibuprofeno", "Paracetamol"])
        self.assertEqual(rx["total_interacciones"], 1)
        self.assertEqual(rx["interacciones"][0]["severidad"], "grave")
        self.assertIn("CDS", rx["aviso_cds"])

        soap = generar_borrador_soap("Dolor lumbar", "Sin fiebre", "Lumbalgia", "Reposo relativo", "ME84.2")
        self.assertEqual(soap["codigo_cie11"], "ME84.2")
        self.assertIn(AVISO_CDS_OBLIGATORIO, soap["markdown"])

        self.assertTrue(validar_operacion_fhir_solo_lectura("fhir.read_patient")["permitida"])
        self.assertFalse(validar_operacion_fhir_solo_lectura("fhir.write_note", aprobacion_humana=False)["permitida"])
        self.assertTrue(validar_operacion_fhir_solo_lectura("fhir.write_note", aprobacion_humana=True)["permitida"])

    def test_buzon_anonimo_offline_first_y_sanitizado_adr046(self) -> None:
        registro = {
            "id": "rep-1",
            "tipo": "fallo",
            "titulo": "Error con token ghp_1234567890abcdef",
            "descripcion": "Ruta C:\\Users\\juan\\secreto fallo",
            "contexto_sistema": {"token": "secreto", "os": "Windows"},
            "ruta_carpeta": "datos/reportes/rep-1",
        }
        limpio = sanitizar_payload_anonimo(registro)
        self.assertNotIn("ghp_1234567890abcdef", limpio["titulo"])
        self.assertNotIn("C:\\Users\\juan", limpio["descripcion"])
        self.assertNotIn("token", limpio["contexto_sistema"])

        offline = enviar_reporte_anonimo_relay(registro, bunker_abierto=False, url_relay="https://relay.test/fb")
        self.assertFalse(offline["enviado"])
        self.assertEqual(offline["modo"], "offline_local")

        enviado = enviar_reporte_anonimo_relay(
            registro,
            bunker_abierto=True,
            url_relay="https://relay.test/fb",
            transport=lambda url, payload: {"issue": 42, "url": url},
        )
        self.assertTrue(enviado["enviado"])
        self.assertEqual(enviado["respuesta"]["issue"], 42)

    def test_hub_mcp_y_vision_determinista_adr064_adr069(self) -> None:
        hub = HubModularMCP()
        hub.registrar_conector(
            ConectorMCP(
                conector_id="sqlite_ro",
                nombre="SQLite RO",
                nivel_autoridad="solo_lectura",
                verificado=True,
                herramientas=("query",),
            )
        )
        hub.registrar_conector(
            ConectorMCP(
                conector_id="no_verif",
                nombre="No Verificado",
                nivel_autoridad="confirmacion_humana",
                verificado=False,
                herramientas=("exec",),
            )
        )
        self.assertFalse(hub.habilitar_para_sesion("no_verif")["ok"])
        self.assertTrue(hub.habilitar_para_sesion("sqlite_ro")["ok"])
        self.assertEqual(len(hub.listar_activos()), 1)
        self.assertTrue(hub.enrutar_llamada("sqlite_ro", "query")["permitida"])

        ruta_ocr = enrutar_tarea_visual("ocr", ocr_instalado=True)
        self.assertEqual(ruta_ocr["motor_elegido"], "ocr_rapido_determinista")
        self.assertTrue(ruta_ocr["ahorra_vlm"])
        salida_json = construir_salida_visual_json([{"texto": "Aceptar", "bbox": [10, 20, 80, 40], "confianza": 0.98}])
        self.assertEqual(salida_json["schema"], "guarida.vision.v1")
        self.assertEqual(salida_json["total_elementos"], 1)

    def test_conectores_datos_devops_y_sysadmin_adr065_adr066(self) -> None:
        self.assertFalse(validar_consulta_sql_solo_lectura("DROP TABLE usuarios")[0])
        self.assertFalse(validar_consulta_sql_solo_lectura("SELECT 1; DELETE FROM x")[0])
        self.assertTrue(validar_consulta_sql_solo_lectura("SELECT id, nombre FROM items")[0])

        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "demo.db"
            conn = sqlite3.connect(db_file)
            conn.execute("CREATE TABLE items (id INTEGER, nombre TEXT)")
            conn.execute("INSERT INTO items VALUES (1, 'alfa'), (2, 'beta')")
            conn.commit()
            conn.close()

            res = ejecutar_sql_solo_lectura_sqlite(db_file, "SELECT id, nombre FROM items ORDER BY id", max_filas=1)
            self.assertTrue(res["ok"])
            self.assertEqual(res["filas"], [[1, "alfa"]])
            self.assertTrue(res["truncado"])

        self.assertFalse(validar_peticion_protocolo_optin("rest", "https://api.ejemplo.com/v1", bunker_abierto=False)["permitida"])
        self.assertTrue(
            validar_peticion_protocolo_optin(
                "rest", "https://api.ejemplo.com/v1", bunker_abierto=True, allowlist=("api.ejemplo.com",)
            )["permitida"]
        )

        self.assertIn("systeminfo", SUBCOMANDOS_SYSADMIN_SOLO_LECTURA)
        self.assertEqual(
            seleccionar_estrategia_automatizacion_escritorio("informe.docx", soporta_archivo_directo=True)["estrategia"],
            "archivo_directo",
        )
        self.assertEqual(
            seleccionar_estrategia_automatizacion_escritorio("ventana", soporta_archivo_directo=False, cli_disponible=False)["estrategia"],
            "ui_automation",
        )

    def test_packs_sectoriales_msda_y_accesibilidad_adr067_adr068(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            motor = MotorMSDA(ruta_db=Path(tmp) / "msda.db")
            cats = CatalogoDinamicoMSDA(motor)
            contenido = {"criterios_rag": ["secops_dfir"], "plantillas": ["informe_incidente"], "conectores_mcp": []}
            canon = json.dumps(contenido, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            firma = hashlib.sha256(canon.encode("utf-8")).hexdigest()

            reg = cats.importar_pack_sectorial_optin("pack_secops", "secops", contenido, firma)
            self.assertEqual(reg["datos"]["especialidad"], "secops")
            self.assertTrue(reg["datos"]["opt_in"])

            with self.assertRaises(ValueError):
                cats.importar_pack_sectorial_optin("pack_erp_demo", "erp", contenido, firma)
            with self.assertRaises(ValueError):
                cats.importar_pack_sectorial_optin("pack_secops_malo", "secops", contenido, "0" * 64)

        perfil = construir_perfil_accesibilidad(tamano_fuente_px=20, alto_contraste=True, lectura_simplificada=True, tts_offline=True)
        self.assertEqual(perfil["tamano_fuente_px"], 20)
        self.assertEqual(perfil["atributos_html"]["data-high-contrast"], "true")
        self.assertTrue(perfil["offline_100"])


if __name__ == "__main__":
    unittest.main()
