# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas offline para SIL Nube/Docs (Drive, Docs, OneDrive), OAuth2 PKCE y respaldo IMAP."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from guarida_manager.servicios import (
    AdaptadorGoogleDriveDocs,
    AdaptadorImapSmtp,
    AdaptadorOneDrive,
    ConfigImapSmtp,
    DespachadorSILReal,
    GestorOAuthSIL,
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


class TestSILNubeOAuthYRespaldo(unittest.TestCase):
    def test_google_drive_docs_y_onedrive(self):
        desp = DespachadorSILReal()
        desp.registrar_adaptador(AdaptadorGoogleDriveDocs("gdrive"), secreto="ya29.G_TOKEN")
        desp.registrar_adaptador(AdaptadorOneDrive("onedrive"), secreto="ms.OD_TOKEN")

        with patch(
            "guarida_manager.servicios.conectores_reales.urllib.request.urlopen",
            side_effect=[
                _DummyHTTPResp(200, json.dumps({"files": [{"id": "f1", "name": "Acta.docx"}]})),
                _DummyHTTPResp(200, json.dumps({"title": "Memoria", "body": {}})),
                _DummyHTTPResp(200, json.dumps({"replies": []})),
                _DummyHTTPResp(200, json.dumps({"value": [{"id": "od1", "name": "Presupuesto.xlsx"}]})),
            ],
        ):
            r1 = desp.ejecutar_operacion("gdrive", "drive.list_files", {}, bunker_cerrado=False)
            r2 = desp.ejecutar_operacion("gdrive", "docs.read_document", {"document_id": "d1"}, bunker_cerrado=False)
            r3 = desp.ejecutar_operacion(
                "gdrive", "docs.append_text", {"document_id": "d1", "texto": "Anexo"}, bunker_cerrado=False
            )
            r4 = desp.ejecutar_operacion("onedrive", "onedrive.list_files", {}, bunker_cerrado=False)

        self.assertTrue(r1["ok"] and r1["resultado"]["archivos"][0]["id"] == "f1")
        self.assertTrue(r2["ok"] and r2["resultado"]["titulo"] == "Memoria")
        self.assertTrue(r3["ok"])
        self.assertTrue(r4["ok"] and r4["resultado"]["archivos"][0]["id"] == "od1")

    def test_imap_papelera_con_respaldo_y_restauracion(self):
        with tempfile.TemporaryDirectory() as tmp:
            desp = DespachadorSILReal()
            cfg = ConfigImapSmtp(
                imap_host="imap.example.com",
                usuario="u@example.com",
                backup_dir=tmp,
            )
            desp.registrar_adaptador(AdaptadorImapSmtp("mail_respaldo", cfg), secreto="pass-imap")

            # mail.trash exige aprobacion humana
            pend = desp.ejecutar_operacion(
                "mail_respaldo",
                "mail.trash",
                {"message_id": "42", "carpeta": "INBOX"},
                bunker_cerrado=False,
            )
            self.assertEqual(pend["estado"], "pendiente_aprobacion")
            apr_id = pend["requiere_aprobacion_id"]
            self.assertTrue(desp.autoridad.resolver_aprobacion(apr_id, aprobar=True))

            mock_imap = MagicMock()
            mock_imap.fetch.return_value = ("OK", [(b"42 (RFC822 {12})", b"Subject: Test\r\n\r\nHola")])
            with patch("guarida_manager.servicios.conectores_reales.imaplib.IMAP4_SSL", return_value=mock_imap):
                res_trash = desp.ejecutar_operacion(
                    "mail_respaldo",
                    "mail.trash",
                    {"message_id": "42", "carpeta": "INBOX"},
                    bunker_cerrado=False,
                    aprobacion_id=apr_id,
                )
            self.assertTrue(res_trash["ok"])
            backup_id = res_trash["resultado"]["backup_id"]
            self.assertTrue((Path(tmp) / f"{backup_id}.eml").is_file())

            # Restauracion mediante IMAP.append
            with patch("guarida_manager.servicios.conectores_reales.imaplib.IMAP4_SSL", return_value=mock_imap):
                res_rest = desp.ejecutar_operacion(
                    "mail_respaldo",
                    "mail.restore",
                    {"backup_id": backup_id},
                    bunker_cerrado=False,
                )
            self.assertTrue(res_rest["ok"])
            self.assertEqual(mock_imap.append.call_count, 1)

    def test_oauth_pkce_auto_refresh_y_aislamiento(self):
        oauth = GestorOAuthSIL()
        inicio = oauth.iniciar_flujo("google", client_id="cid-123", redirect_uri="http://127.0.0.1:8080/api/oauth/callback")
        self.assertTrue(inicio["ok"])
        self.assertIn("code_challenge_method=S256", inicio["auth_url"])

        with patch(
            "guarida_manager.servicios.oauth.urllib.request.urlopen",
            side_effect=[
                _DummyHTTPResp(200, json.dumps({"access_token": "tok-1", "refresh_token": "ref-1", "expires_in": 60})),
                _DummyHTTPResp(200, json.dumps({"access_token": "tok-2", "expires_in": 3600})),
            ],
        ):
            cb = oauth.completar_callback(state=inicio["state"], code="auth-code-99")
            self.assertTrue(cb["conectado"])
            self.assertEqual(oauth.autoridad._secretos_aislados.get("google_drive_docs"), "tok-1")

            # Forzar caducidad cercana para disparar auto-refresh
            oauth._sesiones["google"]["expires_at"] = 0.0
            tok = oauth.obtener_token_valido("google")
            self.assertEqual(tok, "tok-2")
            self.assertEqual(oauth.autoridad._secretos_aislados.get("google_workspace"), "tok-2")

        estado = oauth.obtener_estado()
        estado_txt = json.dumps(estado)
        self.assertNotIn("tok-2", estado_txt)
        self.assertNotIn("ref-1", estado_txt)

    def test_web_ui_incluye_tarjeta_oauth(self):
        raiz = Path(__file__).resolve().parent.parent / "src" / "guarida_manager" / "web" / "static"
        html = (raiz / "index.html").read_text(encoding="utf-8")
        js = "\n".join(
            (raiz / p).read_text(encoding="utf-8")
            for p in ("app.js", "js/integraciones_ui.js", "js/services/sistema_api.js")
        )
        self.assertIn("phase9-oauth-card", html)
        self.assertIn("btn-oauth-connect", html)
        self.assertIn("/api/oauth/start", js)
        self.assertIn("/api/oauth/refresh", js)


if __name__ == "__main__":
    unittest.main()
