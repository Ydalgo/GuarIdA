# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas para Lineas Rojas, Constructor de Workflows n8n/Make, Fabrica de Documentos y Escritorio."""

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

from guarida_manager.acciones_so import ControladorEscritorioSeguro
from guarida_manager.herramientas_documentos import (
    crear_docx,
    crear_esquema_png,
    crear_ods,
    crear_odt,
    crear_pdf_buscable,
    crear_pptx,
    crear_xlsx,
)
from guarida_manager.security.lineas_rojas import VerificadorLineasRojas
from guarida_manager.servicios import AdaptadorTelegramBot, DespachadorSILReal
from guarida_manager.worker.workflows_builder import ConstructorWorkflows


class TestBloque3LineasRojasWorkflowsDocs(unittest.TestCase):
    def test_lineas_rojas_persistencia_bloqueo_modelo_y_sil(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "lr.db"
            lr = VerificadorLineasRojas(db_path=db)
            with self.assertRaises(PermissionError):
                lr.configurar(activas=[], actor="modelo")

            lr.configurar(
                activas=["no_gastar_dinero", "no_compartir_datos_externos", "no_automatizar_escritorio"],
                palabras_prohibidas=["secreto_fiscal"],
                actor="usuario",
            )
            lr2 = VerificadorLineasRojas(db_path=db)
            self.assertIn("no_compartir_datos_externos", lr2.obtener_estado()["activas"])

            chk_gasto = lr2.verificar_accion("webhook.call", {"url": "https://api.stripe.com/v1/checkout"}, coste_estimado=10.0)
            self.assertFalse(chk_gasto["permitida"])
            self.assertEqual(chk_gasto["linea_roja"], "no_gastar_dinero")

            chk_kw = lr2.verificar_accion("notes.save", {"texto": "datos secreto_fiscal 2026"})
            self.assertFalse(chk_kw["permitida"])

            desp = DespachadorSILReal(lineas_rojas=lr2)
            desp.registrar_adaptador(AdaptadorTelegramBot("tg"), secreto="123:tok")
            res = desp.ejecutar_operacion("tg", "messaging.read_messages", {}, bunker_cerrado=False)
            self.assertEqual(res["estado"], "bloqueada_linea_roja")

    def test_constructor_workflows_dry_run_y_export_n8n(self):
        with tempfile.TemporaryDirectory() as tmp:
            lr = VerificadorLineasRojas()
            lr.configurar(activas=["no_compartir_datos_externos"], actor="usuario")
            cw = ConstructorWorkflows(db_path=Path(tmp) / "wf.db", lineas_rojas=lr)

            wf_mal = cw.crear_workflow(
                "Subir datos fuera",
                {"tipo": "manual"},
                [{"id": "p1", "tipo": "sil", "conector_id": "gd", "operacion": "drive.upload", "parametros": {"nombre": "a.txt"}}],
            )
            dry_mal = cw.probar_workflow_dry_run(wf_mal["workflow_id"])
            self.assertFalse(dry_mal["ok"])
            with self.assertRaises(RuntimeError):
                cw.activar_workflow(wf_mal["workflow_id"])

            wf_ok = cw.crear_workflow(
                "Borrador local",
                {"tipo": "cron", "expr": "0 9 * * *"},
                [{"id": "p1", "tipo": "transform", "operacion": "resumir_local", "parametros": {"texto": "hola"}}],
            )
            dry_ok = cw.probar_workflow_dry_run(wf_ok["workflow_id"])
            self.assertTrue(dry_ok["ok"])
            cw.activar_workflow(wf_ok["workflow_id"])
            ej = cw.ejecutar_workflow(wf_ok["workflow_id"])
            self.assertTrue(ej["ok"])

            n8n = cw.exportar_a_n8n_json(wf_ok["workflow_id"])
            self.assertEqual(n8n["name"], "Borrador local")
            self.assertEqual(len(n8n["nodes"]), 2)

    def test_fabrica_documentos_multiformato_y_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            pdf = crear_pdf_buscable(d / "informe.pdf", "Titulo GuarIdA", ["Linea buscable uno", "Linea dos"])
            self.assertTrue(pdf.read_bytes().startswith(b"%PDF-1.4"))
            self.assertIn(b"Linea buscable uno", pdf.read_bytes())

            for ruta, esperado in (
                (crear_docx(d / "doc.docx", "Titulo", ["Parrafo 1"]), "word/document.xml"),
                (crear_xlsx(d / "hoja.xlsx", [["Nombre", "Total"], ["A", 42]]), "xl/worksheets/sheet1.xml"),
                (crear_odt(d / "doc.odt", "Titulo", ["Texto ODT"]), "content.xml"),
                (crear_ods(d / "hoja.ods", [["Col", 10]]), "content.xml"),
                (crear_pptx(d / "pres.pptx", [{"titulo": "Slide 1", "texto": "Resumen"}]), "ppt/presentation.xml"),
            ):
                self.assertTrue(zipfile.is_zipfile(ruta))
                with zipfile.ZipFile(ruta) as zf:
                    self.assertIn(esperado, zf.namelist())

            png = crear_esquema_png(d / "mapa.png", ["Centro", "Rama A", "Rama B"])
            self.assertTrue(png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_escritorio_seguro_doble_puerta_y_linea_roja(self):
        lr = VerificadorLineasRojas()
        lr.configurar(activas=["no_automatizar_escritorio"], actor="usuario")
        be = MagicMock()
        ctrl = ControladorEscritorioSeguro(backend=be, lineas_rojas=lr)

        r_lr = ctrl.ejecutar_accion_gui("type_text", {"texto": "hola"}, aprobacion_humana=True)
        self.assertEqual(r_lr["estado"], "bloqueada_linea_roja")

        lr.configurar(activas=[], actor="usuario")
        r_no_apr = ctrl.ejecutar_accion_gui("type_text", {"texto": "hola"}, aprobacion_humana=False)
        self.assertEqual(r_no_apr["estado"], "pendiente_aprobacion")

        r_ok = ctrl.ejecutar_accion_gui("type_text", {"texto": "hola"}, aprobacion_humana=True)
        self.assertTrue(r_ok["ok"])
        be.write.assert_called_once_with("hola")

    def test_web_ui_incluye_lineas_rojas(self):
        raiz = Path(__file__).resolve().parent.parent / "src" / "guarida_manager" / "web" / "static"
        html = (raiz / "index.html").read_text(encoding="utf-8")
        js = "\n".join(
            (raiz / p).read_text(encoding="utf-8")
            for p in ("app.js", "js/integraciones_ui.js", "js/services/sistema_api.js")
        )
        self.assertIn("phase7-red-lines-card", html)
        self.assertIn("btn-save-red-lines", html)
        self.assertIn("/api/security/red-lines", js)


if __name__ == "__main__":
    unittest.main()
