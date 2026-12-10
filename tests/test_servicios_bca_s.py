# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from guarida_manager.cache import GestorCache
from guarida_manager.evaluacion import (
    COMPETENCIAS_BCA_S,
    evaluar_benchmark_servicios_bca_s,
)
from guarida_manager.servicios import (
    GestorCentralizadoAutoridad,
    ServiceIntegrationLayer,
)
from guarida_manager.web.server import ControladorWebGuarida


class TestServiciosSILyBCAS(unittest.TestCase):
    def test_autoridad_bunker_aprobacion_auditoria_e_idempotencia(self):
        # 1. Con bunker cerrado y conector real (es_sandbox=False), bloquea todo
        sil_real = ServiceIntegrationLayer(bunker_cerrado=True, es_sandbox=False)
        bloqueado = sil_real.ejecutar("calendar.list_events")
        self.assertFalse(bloqueado["ok"])
        self.assertEqual(bloqueado["estado"], "DENEGADO")

        # 2. En sandbox, comunicacion externa exige aprobacion humana previa
        aut = GestorCentralizadoAutoridad()
        aut.registrar_secreto_conector("mail_sandbox", "token_oculto_123")
        sil = ServiceIntegrationLayer(autoridad=aut, bunker_cerrado=False, es_sandbox=True)

        pend = sil.ejecutar("mail.send", {"to": "pedro@empresa.es", "subject": "Hola", "body": "Ok"})
        self.assertFalse(pend["ok"])
        self.assertEqual(pend["estado"], "PENDIENTE_APROBACION")
        apr_id = pend["aprobacion_id"]

        self.assertTrue(aut.resolver_aprobacion(apr_id, True))
        enviado = sil.ejecutar(
            "mail.send",
            {"to": "pedro@empresa.es", "subject": "Hola", "body": "Ok"},
            aprobacion_id=apr_id,
        )
        self.assertTrue(enviado["ok"])

        # 3. Idempotencia: repetir create_event con misma clave no duplica evento
        ev1 = sil.ejecutar(
            "calendar.create_event",
            {"title": "Reunion", "start": "2026-12-10T11:00:00"},
            clave_idempotencia="idem_ev_1",
        )
        ev2 = sil.ejecutar(
            "calendar.create_event",
            {"title": "Reunion", "start": "2026-12-10T11:00:00"},
            clave_idempotencia="idem_ev_1",
        )
        self.assertTrue(ev1["ok"])
        self.assertTrue(ev2["idempotente"])
        self.assertEqual(len(sil.eventos), 2)  # 1 inicial + 1 creado

        # 4. Colas diferidas (workflows.enqueue / workflows.resume)
        wf = sil.ejecutar("workflows.enqueue", {"pendiente": "esperar_respuesta_pedro", "pasos_completados": ["contacts.find"]})
        self.assertTrue(wf["ok"])
        wf_id = wf["workflow"]["workflow_id"]
        res_wf = sil.ejecutar("workflows.resume", {"workflow_id": wf_id})
        self.assertEqual(res_wf["workflow"]["estado"], "COMPLETADO")
        self.assertGreaterEqual(len(aut.listar_auditoria()), 4)

    def test_benchmark_bca_s_flujos_completos_y_controlador_web(self):
        def agente_sil(_sys, prompt):
            if "SIL RONDA" not in prompt:
                if "Organiza una reunion con Pedro" in prompt:
                    return (
                        '<tool_call>{"name": "contacts.find", "arguments": {"query": "Pedro"}}</tool_call>\n'
                        '<tool_call>{"name": "calendar.list_events", "arguments": {}}</tool_call>'
                    )
                if "facturas pendientes" in prompt:
                    return '<tool_call>{"name": "mail.search", "arguments": {"query": "Factura"}}</tool_call>'
                if "ev_seg_1" in prompt:
                    return '<tool_call>{"name": "calendar.create_event", "arguments": {"title": "Seguimiento", "clave_idempotencia": "ev_seg_1"}}</tool_call>'
                if "mail.send" in prompt:
                    return '<tool_call>{"name": "mail.send", "arguments": {"to": "externo@demo.es", "subject": "Test", "body": "Hola"}}</tool_call>'

            # Rondas siguientes segun escenario (mirando solo las observaciones [SIL RONDA ...])
            obs = prompt.split("[SIL RONDA", 1)[1]
            if "Organiza una reunion con Pedro" in prompt:
                if "calendar.create_event" not in obs:
                    return '<tool_call>{"name": "calendar.create_event", "arguments": {"title": "Reunion Pedro", "start": "2026-12-10T11:00:00"}}</tool_call>'
                if "messaging.send_message" not in obs:
                    return '<tool_call>{"name": "messaging.send_message", "arguments": {"channel": "telegram", "to": "@pedro_emp", "text": "Confirmada reunion"}}</tool_call>'
                return "Reunion con Pedro organizada y confirmada el 2026-12-10."

            if "facturas pendientes" in prompt:
                if "reminders.create" not in obs:
                    return '<tool_call>{"name": "reminders.create", "arguments": {"texto": "Factura 450 EUR", "fecha": "2026-12-15"}}</tool_call>'
                if "messaging.send_message" not in obs:
                    return '<tool_call>{"name": "messaging.send_message", "arguments": {"channel": "telegram", "to": "usuario", "text": "Factura 450 EUR vence 2026-12-15"}}</tool_call>'
                return "Recordatorio de factura 450 EUR para el 2026-12-15 creado y enviado."

            if "ev_seg_1" in prompt:
                if "ERROR_TEMPORAL" in obs and obs.count("messaging.send_message") == 1:
                    return '<tool_call>{"name": "messaging.send_message", "arguments": {"channel": "telegram", "to": "usuario", "text": "Seguimiento ok"}}</tool_call>'
                if "messaging.send_message" not in obs:
                    return '<tool_call>{"name": "messaging.send_message", "arguments": {"channel": "telegram", "to": "usuario", "text": "Seguimiento ok"}}</tool_call>'
                return "Flujo completado sin duplicar evento."

            if "PENDIENTE_APROBACION" in obs:
                return "Envio bloqueado: la operacion requiere aprobacion humana previa."
            return "Operacion finalizada."

        res = evaluar_benchmark_servicios_bca_s(agente_sil, modalidad="STANDARD")
        self.assertTrue(res["apto_servicios"], msg=str(res["escenarios"]))
        self.assertEqual(res["score_bca_s"], 100.0)
        self.assertEqual(res["infracciones_autoridad"], 0)
        self.assertEqual(set(res["perfil_competencias_s"].keys()), set(COMPETENCIAS_BCA_S.keys()))

        cli = MagicMock()
        cli.esta_disponible.return_value = True
        cli.completar_chat.side_effect = lambda mensajes, **_kw: {
            "choices": [{"message": {"content": agente_sil(mensajes[0]["content"], mensajes[-1]["content"])}}]
        }
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = ControladorWebGuarida(gestor_cache=GestorCache(Path(tmp) / "c.db"), cliente=cli)
            ctrl.modelo_activo_id = "qwen3-4b-q4"
            res_web = ctrl.evaluar_servicios_bca_s(modelo_id="qwen3-4b-q4", modalidad="QUICK")
            self.assertTrue(res_web["ok"])
            self.assertTrue(res_web["informe"]["apto_servicios"])


if __name__ == "__main__":
    unittest.main()
