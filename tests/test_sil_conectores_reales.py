# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias offline para conectores reales SIL Fase 2 (ADR-032 / IDEA-093)."""

import io
import json
import unittest
from unittest.mock import MagicMock, patch

from guarida_manager.servicios import (
    AdaptadorCalDAV,
    AdaptadorImapSmtp,
    AdaptadorProveedorREST,
    AdaptadorTelegramBot,
    ConfigImapSmtp,
    DespachadorSILReal,
)


class _DummyHTTPResp:
    def __init__(self, status: int, body: str) -> None:
        self.status = status
        self._buf = io.BytesIO(body.encode("utf-8"))

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestSILConectoresReales(unittest.TestCase):
    def test_bunker_cerrado_bloquea_conectores_reales(self):
        desp = DespachadorSILReal()
        desp.registrar_adaptador(
            AdaptadorTelegramBot("tg_main"),
            secreto="123456:SECRET_TG_TOKEN",
        )
        res = desp.ejecutar_operacion(
            "tg_main",
            "messaging.read_messages",
            {"limit": 5},
            bunker_cerrado=True,
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["estado"], "denegada")
        self.assertIn("Bunker", res["motivo"])

    def test_imap_smtp_busqueda_borrador_envio_con_aprobacion_e_idempotencia(self):
        desp = DespachadorSILReal()
        cfg = ConfigImapSmtp(
            imap_host="imap.example.com",
            smtp_host="smtp.example.com",
            usuario="agente@example.com",
        )
        desp.registrar_adaptador(AdaptadorImapSmtp("mail_corp", cfg), secreto="pass-imap-secreta")

        mock_imap = MagicMock()
        mock_imap.search.return_value = ("OK", [b"10 11"])
        with patch("guarida_manager.servicios.conectores_reales.imaplib.IMAP4_SSL", return_value=mock_imap):
            res_search = desp.ejecutar_operacion(
                "mail_corp",
                "mail.search",
                {"query": "factura"},
                bunker_cerrado=False,
            )
        self.assertTrue(res_search["ok"])
        self.assertEqual(res_search["resultado"]["mensajes"], ["10", "11"])

        res_draft = desp.ejecutar_operacion(
            "mail_corp",
            "mail.draft_reply",
            {"para": "cliente@example.com", "asunto": "Re: Factura", "cuerpo": "Adjunto detalle."},
            bunker_cerrado=False,
        )
        self.assertTrue(res_draft["ok"])
        self.assertEqual(res_draft["resultado"]["estado"], "borrador_local")

        # Envio requiere aprobacion humana previa
        res_pend = desp.ejecutar_operacion(
            "mail_corp",
            "mail.send",
            {"para": "cliente@example.com", "asunto": "Hola", "cuerpo": "OK"},
            bunker_cerrado=False,
            clave_idempotencia="mail_idem_1",
        )
        self.assertFalse(res_pend["ok"])
        self.assertEqual(res_pend["estado"], "pendiente_aprobacion")
        apr_id = res_pend["requiere_aprobacion_id"]
        self.assertTrue(desp.autoridad.resolver_aprobacion(apr_id, aprobar=True))

        mock_smtp = MagicMock()
        mock_smtp.__enter__.return_value = mock_smtp
        with patch("guarida_manager.servicios.conectores_reales.smtplib.SMTP_SSL", return_value=mock_smtp) as smtp_cls:
            res_ok = desp.ejecutar_operacion(
                "mail_corp",
                "mail.send",
                {"para": "cliente@example.com", "asunto": "Hola", "cuerpo": "OK"},
                bunker_cerrado=False,
                aprobacion_id=apr_id,
                clave_idempotencia="mail_idem_1",
            )
            self.assertTrue(res_ok["ok"])
            self.assertEqual(smtp_cls.call_count, 1)

            # Reintento con misma clave de idempotencia no reenvia
            res_rep = desp.ejecutar_operacion(
                "mail_corp",
                "mail.send",
                {"para": "cliente@example.com", "asunto": "Hola", "cuerpo": "OK"},
                bunker_cerrado=False,
                clave_idempotencia="mail_idem_1",
            )
            self.assertTrue(res_rep["ok"])
            self.assertEqual(smtp_cls.call_count, 1)

    def test_caldav_y_telegram_y_rest_sin_filtrar_secretos(self):
        desp = DespachadorSILReal()
        desp.registrar_adaptador(
            AdaptadorCalDAV("cal_nextcloud", "https://cloud.example.com/remote.php/dav/calendars/u/personal", usuario="u"),
            secreto="caldav-app-secret-999",
        )
        desp.registrar_adaptador(AdaptadorTelegramBot("tg_bot"), secreto="999:TG_SECRET_XYZ")
        desp.registrar_adaptador(
            AdaptadorProveedorREST(
                "gws_cal",
                proveedor="google_workspace",
                categoria="calendar",
                operaciones_soportadas=("calendar.list_events",),
            ),
            secreto="ya29.OAUTH_SECRET",
        )

        with patch(
            "guarida_manager.servicios.conectores_reales.urllib.request.urlopen",
            return_value=_DummyHTTPResp(201, ""),
        ) as m_open:
            res_cal = desp.ejecutar_operacion(
                "cal_nextcloud",
                "calendar.create_event",
                {"uid": "evt-1", "titulo": "Reunion"},
                bunker_cerrado=False,
            )
            self.assertTrue(res_cal["ok"])
            self.assertEqual(res_cal["resultado"]["uid"], "evt-1")
            req_enviada = m_open.call_args[0][0]
            self.assertTrue(req_enviada.headers["Authorization"].startswith("Basic "))

        # Error en Telegram nunca filtra el token del bot en la salida ni en auditoria
        with patch(
            "guarida_manager.servicios.conectores_reales.urllib.request.urlopen",
            side_effect=RuntimeError("HTTP error on https://api.telegram.org/bot999:TG_SECRET_XYZ/getUpdates"),
        ):
            res_err = desp.ejecutar_operacion("tg_bot", "messaging.read_messages", {}, bunker_cerrado=False)
        self.assertFalse(res_err["ok"])
        self.assertNotIn("TG_SECRET_XYZ", res_err["motivo"])
        self.assertIn("***", res_err["motivo"])

        with patch(
            "guarida_manager.servicios.conectores_reales.urllib.request.urlopen",
            return_value=_DummyHTTPResp(200, json.dumps({"items": [{"id": "e1"}]})),
        ):
            res_gws = desp.ejecutar_operacion(
                "gws_cal",
                "calendar.list_events",
                {"ruta": "calendar/v3/calendars/primary/events"},
                bunker_cerrado=False,
            )
        self.assertTrue(res_gws["ok"])
        self.assertEqual(res_gws["resultado"]["datos"]["items"][0]["id"], "e1")


if __name__ == "__main__":
    unittest.main()
