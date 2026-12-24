# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Adaptadores reales de proveedores para SIL Fase 2 (IMAP/SMTP, CalDAV, Telegram Bot y REST OAuth, ADR-032)."""

from __future__ import annotations

import base64
import imaplib
import json
import smtplib
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Optional

from guarida_manager.servicios.autoridad import GestorCentralizadoAutoridad
from guarida_manager.logger import obtener_logger
from guarida_manager.servicios.contratos import DescriptorConectorServicio

_logger_con = obtener_logger("servicios.conectores_reales")


def _sanitizar_secreto(texto: str, secreto: Optional[str]) -> str:
    """Elimina cualquier aparicion accidental del secreto en mensajes de error o trazas."""
    msg = str(texto or "")
    if secreto and len(secreto) >= 4:
        msg = msg.replace(secreto, "***")
    return msg


class AdaptadorSILBase:
    """Interfaz base para conectores reales externos bajo control del Gestor de Autoridad."""

    descriptor: DescriptorConectorServicio

    def ejecutar(self, operacion: str, parametros: dict[str, Any], secreto: Optional[str]) -> dict[str, Any]:
        raise NotImplementedError


@dataclass
class ConfigImapSmtp:
    """Configuracion de servidor IMAP/SMTP sin almacenar credenciales."""

    imap_host: str
    imap_port: int = 993
    smtp_host: str = ""
    smtp_port: int = 465
    usuario: str = ""
    usar_ssl: bool = True
    timeout_s: float = 15.0
    backup_dir: Optional[str] = None


class AdaptadorImapSmtp(AdaptadorSILBase):
    """Conector real IMAP/SMTP para busqueda, borrador, envio y papelera reversible de correo."""

    def __init__(self, conector_id: str, config: ConfigImapSmtp) -> None:
        self.config = config
        self.descriptor = DescriptorConectorServicio(
            conector_id=conector_id,
            proveedor="imap_smtp",
            categoria="mail",
            operaciones_soportadas=("mail.search", "mail.draft_reply", "mail.send", "mail.trash", "mail.restore"),
            es_sandbox=False,
            restricciones=("requiere_bunker_abierto", "envio_y_borrado_requieren_aprobacion"),
            conectado=True,
        )

    def ejecutar(self, operacion: str, parametros: dict[str, Any], secreto: Optional[str]) -> dict[str, Any]:
        if not secreto:
            raise ValueError("Falta credencial aislada para el conector IMAP/SMTP.")
        if operacion == "mail.search":
            return self._buscar_imap(parametros, secreto)
        if operacion == "mail.draft_reply":
            return self._crear_borrador(parametros)
        if operacion == "mail.send":
            return self._enviar_smtp(parametros, secreto)
        if operacion == "mail.trash":
            return self._mover_a_papelera_con_respaldo(parametros, secreto)
        if operacion == "mail.restore":
            return self._restaurar_desde_respaldo(parametros, secreto)
        raise ValueError(f"Operacion no soportada por IMAP/SMTP: '{operacion}'.")

    def _buscar_imap(self, parametros: dict[str, Any], secreto: str) -> dict[str, Any]:
        carpeta = str(parametros.get("carpeta") or "INBOX")
        criterio = str(parametros.get("query") or "ALL")
        limite = max(1, min(int(parametros.get("limite", 10)), 50))
        imap_cls = imaplib.IMAP4_SSL if self.config.usar_ssl else imaplib.IMAP4
        conn = imap_cls(self.config.imap_host, self.config.imap_port, timeout=self.config.timeout_s)
        try:
            conn.login(self.config.usuario, secreto)
            conn.select(carpeta, readonly=True)
            criterio_imap = "ALL" if criterio == "ALL" else f'(TEXT "{criterio}")'
            estado, datos = conn.search(None, criterio_imap)
            if estado != "OK":
                return {"ok": False, "mensajes": [], "total": 0}
            ids = (datos[0] or b"").split()[-limite:]
            return {"ok": True, "mensajes": [i.decode("utf-8", errors="replace") for i in ids], "total": len(ids)}
        finally:
            try:
                conn.logout()
            except Exception as _exc_ign:
                _logger_con.debug("Excepcion controlada en servicios/conectores_reales.py: %s", _exc_ign)

    def _crear_borrador(self, parametros: dict[str, Any]) -> dict[str, Any]:
        return {
            "ok": True,
            "estado": "borrador_local",
            "para": str(parametros.get("para") or ""),
            "asunto": str(parametros.get("asunto") or "Sin asunto"),
            "cuerpo": str(parametros.get("cuerpo") or ""),
        }

    def _enviar_smtp(self, parametros: dict[str, Any], secreto: str) -> dict[str, Any]:
        destino = str(parametros.get("para") or "").strip()
        if not destino:
            raise ValueError("El parametro 'para' es obligatorio para enviar correo.")
        msg = EmailMessage()
        msg["From"] = self.config.usuario
        msg["To"] = destino
        msg["Subject"] = str(parametros.get("asunto") or "Mensaje de GuarIdA")
        msg.set_content(str(parametros.get("cuerpo") or ""))

        host = self.config.smtp_host or self.config.imap_host
        smtp_cls = smtplib.SMTP_SSL if self.config.usar_ssl else smtplib.SMTP
        with smtp_cls(host, self.config.smtp_port, timeout=self.config.timeout_s) as srv:
            srv.login(self.config.usuario, secreto)
            srv.send_message(msg)
        return {"ok": True, "estado": "enviado", "para": destino, "asunto": msg["Subject"]}

    def _mover_a_papelera_con_respaldo(self, parametros: dict[str, Any], secreto: str) -> dict[str, Any]:
        msg_id = str(parametros.get("message_id") or "").strip()
        if not msg_id:
            raise ValueError("'message_id' es obligatorio para mover a papelera IMAP.")
        carpeta = str(parametros.get("carpeta") or "INBOX")
        bdir = Path(self.config.backup_dir) if self.config.backup_dir else Path("datos/respaldos_imap")
        bdir.mkdir(parents=True, exist_ok=True)
        backup_id = f"eml_{uuid.uuid4().hex[:10]}"

        imap_cls = imaplib.IMAP4_SSL if self.config.usar_ssl else imaplib.IMAP4
        conn = imap_cls(self.config.imap_host, self.config.imap_port, timeout=self.config.timeout_s)
        try:
            conn.login(self.config.usuario, secreto)
            conn.select(carpeta, readonly=False)
            estado, fetch_data = conn.fetch(msg_id, "(RFC822)")
            raw_eml = b""
            if estado == "OK" and fetch_data:
                for part in fetch_data:
                    if isinstance(part, tuple) and len(part) >= 2 and isinstance(part[1], (bytes, bytearray)):
                        raw_eml = bytes(part[1])
                        break
            (bdir / f"{backup_id}.eml").write_bytes(raw_eml)
            (bdir / f"{backup_id}.json").write_text(
                json.dumps({"backup_id": backup_id, "message_id": msg_id, "carpeta": carpeta}, ensure_ascii=True),
                encoding="utf-8",
            )
            conn.store(msg_id, "+FLAGS", "\\Deleted")
            conn.expunge()
            return {"ok": True, "estado": "en_papelera_con_respaldo", "backup_id": backup_id, "carpeta": carpeta}
        finally:
            try:
                conn.logout()
            except Exception as _exc_ign:
                _logger_con.debug("Excepcion controlada en servicios/conectores_reales.py: %s", _exc_ign)

    def _restaurar_desde_respaldo(self, parametros: dict[str, Any], secreto: str) -> dict[str, Any]:
        backup_id = str(parametros.get("backup_id") or "").strip()
        if not backup_id:
            raise ValueError("'backup_id' es obligatorio para restaurar un correo respaldado.")
        bdir = Path(self.config.backup_dir) if self.config.backup_dir else Path("datos/respaldos_imap")
        eml_path = bdir / f"{backup_id}.eml"
        meta_path = bdir / f"{backup_id}.json"
        if not eml_path.is_file():
            raise FileNotFoundError(f"Respaldo IMAP '{backup_id}' no encontrado.")
        carpeta = str(parametros.get("carpeta") or "INBOX")
        if meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            carpeta = str(parametros.get("carpeta") or meta.get("carpeta") or "INBOX")
        raw_eml = eml_path.read_bytes()

        imap_cls = imaplib.IMAP4_SSL if self.config.usar_ssl else imaplib.IMAP4
        conn = imap_cls(self.config.imap_host, self.config.imap_port, timeout=self.config.timeout_s)
        try:
            conn.login(self.config.usuario, secreto)
            conn.append(carpeta, "", None, raw_eml)
            return {"ok": True, "estado": "restaurado", "backup_id": backup_id, "carpeta": carpeta}
        finally:
            try:
                conn.logout()
            except Exception as _exc_ign:
                _logger_con.debug("Excepcion controlada en servicios/conectores_reales.py: %s", _exc_ign)


class AdaptadorCalDAV(AdaptadorSILBase):
    """Conector real CalDAV (RFC 4791) sobre HTTPS para gestion de eventos."""

    def __init__(
        self,
        conector_id: str,
        url_calendario: str,
        usuario: str = "",
        timeout_s: float = 15.0,
    ) -> None:
        self.url_calendario = url_calendario.rstrip("/")
        self.usuario = usuario
        self.timeout_s = float(timeout_s)
        self.descriptor = DescriptorConectorServicio(
            conector_id=conector_id,
            proveedor="caldav",
            categoria="calendar",
            operaciones_soportadas=(
                "calendar.list_events",
                "calendar.create_event",
                "calendar.update_event",
                "calendar.cancel_event",
            ),
            es_sandbox=False,
            restricciones=("requiere_bunker_abierto", "cancelacion_requiere_aprobacion"),
            conectado=True,
        )

    def _headers(self, secreto: Optional[str], extra: Optional[dict[str, str]] = None) -> dict[str, str]:
        hdrs = {"User-Agent": "GuarIdA-SIL/1.0"}
        if secreto:
            if self.usuario:
                token_b64 = base64.b64encode(f"{self.usuario}:{secreto}".encode("utf-8")).decode("ascii")
                hdrs["Authorization"] = f"Basic {token_b64}"
            else:
                hdrs["Authorization"] = f"Bearer {secreto}"
        if extra:
            hdrs.update(extra)
        return hdrs

    def ejecutar(self, operacion: str, parametros: dict[str, Any], secreto: Optional[str]) -> dict[str, Any]:
        if not self.url_calendario.startswith(("https://", "http://")):
            raise ValueError("URL CalDAV invalida.")
        if operacion == "calendar.list_events":
            body = (
                '<?xml version="1.0" encoding="utf-8" ?>'
                '<C:calendar-query xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav">'
                "<D:prop><D:getetag/><C:calendar-data/></D:prop>"
                "<C:filter><C:comp-filter name=\"VCALENDAR\"><C:comp-filter name=\"VEVENT\"/></C:comp-filter></C:filter>"
                "</C:calendar-query>"
            ).encode("utf-8")
            req = urllib.request.Request(
                self.url_calendario,
                data=body,
                headers=self._headers(secreto, {"Depth": "1", "Content-Type": "application/xml; charset=utf-8"}),
                method="REPORT",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                xml_txt = resp.read().decode("utf-8", errors="replace")
            return {"ok": True, "status": resp.status, "respuesta_caldav": xml_txt[:4000]}

        if operacion in ("calendar.create_event", "calendar.update_event"):
            uid = str(parametros.get("uid") or uuid.uuid4().hex)
            titulo = str(parametros.get("titulo") or "Evento GuarIdA")
            inicio = str(parametros.get("inicio") or "20261215T090000Z")
            fin = str(parametros.get("fin") or "20261215T100000Z")
            ics = (
                "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//GuarIdA//SIL//ES\r\n"
                "BEGIN:VEVENT\r\n"
                f"UID:{uid}\r\n"
                f"DTSTART:{inicio}\r\n"
                f"DTEND:{fin}\r\n"
                f"SUMMARY:{titulo}\r\n"
                "END:VEVENT\r\nEND:VCALENDAR\r\n"
            ).encode("utf-8")
            url_evt = f"{self.url_calendario}/{urllib.parse.quote(uid)}.ics"
            req = urllib.request.Request(
                url_evt,
                data=ics,
                headers=self._headers(secreto, {"Content-Type": "text/calendar; charset=utf-8"}),
                method="PUT",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                return {"ok": True, "status": resp.status, "uid": uid, "titulo": titulo}

        if operacion == "calendar.cancel_event":
            uid = str(parametros.get("uid") or "").strip()
            if not uid:
                raise ValueError("El parametro 'uid' es obligatorio para cancelar un evento CalDAV.")
            url_evt = f"{self.url_calendario}/{urllib.parse.quote(uid)}.ics"
            req = urllib.request.Request(url_evt, headers=self._headers(secreto), method="DELETE")
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                return {"ok": True, "status": resp.status, "uid": uid, "estado": "cancelado"}

        raise ValueError(f"Operacion no soportada por CalDAV: '{operacion}'.")


class AdaptadorTelegramBot(AdaptadorSILBase):
    """Conector real Telegram Bot API (HTTPS api.telegram.org)."""

    def __init__(self, conector_id: str, timeout_s: float = 15.0) -> None:
        self.timeout_s = float(timeout_s)
        self.descriptor = DescriptorConectorServicio(
            conector_id=conector_id,
            proveedor="telegram_bot",
            categoria="messaging",
            operaciones_soportadas=("messaging.send_message", "messaging.read_messages"),
            es_sandbox=False,
            restricciones=("requiere_bunker_abierto", "envio_requiere_aprobacion", "solo_bot_api"),
            conectado=True,
        )

    def ejecutar(self, operacion: str, parametros: dict[str, Any], secreto: Optional[str]) -> dict[str, Any]:
        if not secreto:
            raise ValueError("Falta bot token aislado para Telegram Bot API.")
        base = f"https://api.telegram.org/bot{secreto}"

        if operacion == "messaging.send_message":
            chat_id = str(parametros.get("chat_id") or "").strip()
            texto = str(parametros.get("texto") or "").strip()
            if not chat_id or not texto:
                raise ValueError("'chat_id' y 'texto' son obligatorios en Telegram sendMessage.")
            payload = json.dumps({"chat_id": chat_id, "text": texto}).encode("utf-8")
            req = urllib.request.Request(
                f"{base}/sendMessage",
                data=payload,
                headers={"Content-Type": "application/json", "User-Agent": "GuarIdA-SIL/1.0"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return {"ok": bool(data.get("ok", True)), "resultado": data.get("result", {})}

        if operacion == "messaging.read_messages":
            offset = int(parametros.get("offset", 0))
            limit = max(1, min(int(parametros.get("limit", 10)), 100))
            req = urllib.request.Request(
                f"{base}/getUpdates?offset={offset}&limit={limit}",
                headers={"User-Agent": "GuarIdA-SIL/1.0"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            updates = data.get("result", [])
            return {"ok": bool(data.get("ok", True)), "mensajes": updates, "total": len(updates)}

        raise ValueError(f"Operacion no soportada por Telegram Bot: '{operacion}'.")


class AdaptadorTelegramPersonal(AdaptadorSILBase):
    """Conector Telegram cuenta personal (MTProto via Telethon opcional o bridge local)."""

    def __init__(
        self,
        conector_id: str,
        api_id: int,
        api_hash: str,
        client_factory: Optional[Any] = None,
    ) -> None:
        self.api_id = int(api_id)
        self.api_hash = str(api_hash or "").strip()
        self._client_factory = client_factory
        self.descriptor = DescriptorConectorServicio(
            conector_id=conector_id,
            proveedor="telegram_personal",
            categoria="messaging",
            operaciones_soportadas=("messaging.send_message", "messaging.read_messages"),
            es_sandbox=False,
            restricciones=("requiere_bunker_abierto", "envio_requiere_aprobacion", "sesion_mtproto_aislada"),
            conectado=True,
        )

    def _crear_cliente(self, session_string: str) -> Any:
        if self._client_factory is not None:
            return self._client_factory(session_string, self.api_id, self.api_hash)
        try:
            from telethon.sessions import StringSession  # type: ignore
            from telethon.sync import TelegramClient  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "Dependencia opcional 'telethon' no instalada para Telegram personal (pip install telethon)."
            ) from exc
        return TelegramClient(StringSession(session_string), self.api_id, self.api_hash)

    def ejecutar(self, operacion: str, parametros: dict[str, Any], secreto: Optional[str]) -> dict[str, Any]:
        if not secreto:
            raise ValueError("Falta StringSession aislada para Telegram personal.")
        if not self.api_id or not self.api_hash:
            raise ValueError("api_id y api_hash son obligatorios para Telegram personal.")

        cliente = self._crear_cliente(secreto)
        with cliente:
            if operacion == "messaging.send_message":
                destino = str(parametros.get("chat_id") or parametros.get("destino") or "").strip()
                texto = str(parametros.get("texto") or "").strip()
                if not destino or not texto:
                    raise ValueError("'chat_id'/'destino' y 'texto' son obligatorios en Telegram personal.")
                enviado = cliente.send_message(destino, texto)
                msg_id = getattr(enviado, "id", None)
                return {"ok": True, "proveedor": "telegram_personal", "destino": destino, "message_id": msg_id}

            if operacion == "messaging.read_messages":
                destino = str(parametros.get("chat_id") or parametros.get("destino") or "me").strip()
                limite = max(1, min(int(parametros.get("limit", 10)), 100))
                mensajes_raw = cliente.get_messages(destino, limit=limite)
                mensajes = [
                    {
                        "id": getattr(m, "id", None),
                        "texto": str(getattr(m, "message", None) or getattr(m, "text", "") or ""),
                        "sender_id": getattr(m, "sender_id", None),
                    }
                    for m in (mensajes_raw or [])
                ]
                return {"ok": True, "proveedor": "telegram_personal", "mensajes": mensajes, "total": len(mensajes)}

        raise ValueError(f"Operacion no soportada por Telegram personal: '{operacion}'.")


class AdaptadorWhatsAppPersonal(AdaptadorSILBase):
    """Conector WhatsApp cuenta personal via bridge local HTTP (WAHA / whatsmeow / whatsapp-web.js)."""

    def __init__(
        self,
        conector_id: str,
        bridge_url: str = "http://127.0.0.1:3000",
        sesion: str = "default",
        timeout_s: float = 15.0,
    ) -> None:
        self.bridge_url = bridge_url.rstrip("/")
        self.sesion = str(sesion or "default").strip()
        self.timeout_s = float(timeout_s)
        self.descriptor = DescriptorConectorServicio(
            conector_id=conector_id,
            proveedor="whatsapp_personal",
            categoria="messaging",
            operaciones_soportadas=("messaging.send_message", "messaging.read_messages"),
            es_sandbox=False,
            restricciones=(
                "requiere_bunker_abierto",
                "envio_requiere_aprobacion",
                "bridge_local_whatsapp_web",
            ),
            conectado=True,
        )

    def _headers(self, secreto: Optional[str]) -> dict[str, str]:
        hdrs = {"Content-Type": "application/json", "User-Agent": "GuarIdA-SIL/1.0"}
        if secreto:
            hdrs["X-Api-Key"] = secreto
            hdrs["Authorization"] = f"Bearer {secreto}"
        return hdrs

    def ejecutar(self, operacion: str, parametros: dict[str, Any], secreto: Optional[str]) -> dict[str, Any]:
        if not self.bridge_url.startswith(("http://", "https://")):
            raise ValueError("URL de bridge WhatsApp personal invalida.")

        if operacion == "messaging.send_message":
            chat_id = str(parametros.get("chat_id") or parametros.get("telefono") or "").strip()
            texto = str(parametros.get("texto") or "").strip()
            if not chat_id or not texto:
                raise ValueError("'chat_id'/'telefono' y 'texto' son obligatorios en WhatsApp personal.")
            payload = json.dumps({"session": self.sesion, "chatId": chat_id, "text": texto}).encode("utf-8")
            req = urllib.request.Request(
                f"{self.bridge_url}/api/sendText",
                data=payload,
                headers=self._headers(secreto),
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8") or "{}")
            return {"ok": True, "proveedor": "whatsapp_personal", "resultado": data}

        if operacion == "messaging.read_messages":
            chat_id = str(parametros.get("chat_id") or "").strip()
            limit = max(1, min(int(parametros.get("limit", 10)), 100))
            query = urllib.parse.urlencode({"session": self.sesion, "chatId": chat_id, "limit": limit})
            req = urllib.request.Request(
                f"{self.bridge_url}/api/messages?{query}",
                headers=self._headers(secreto),
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8") or "[]")
            mensajes = data if isinstance(data, list) else data.get("messages", [])
            return {"ok": True, "proveedor": "whatsapp_personal", "mensajes": mensajes, "total": len(mensajes)}

        raise ValueError(f"Operacion no soportada por WhatsApp personal: '{operacion}'.")


class AdaptadorGoogleDriveDocs(AdaptadorSILBase):
    """Conector dedicado Google Drive + Google Docs sobre HTTPS con Bearer OAuth aislado."""

    def __init__(self, conector_id: str, timeout_s: float = 15.0) -> None:
        self.timeout_s = float(timeout_s)
        self.descriptor = DescriptorConectorServicio(
            conector_id=conector_id,
            proveedor="google_drive_docs",
            categoria="nube_ofimatica",
            operaciones_soportadas=(
                "drive.list_files",
                "drive.download",
                "drive.upload",
                "docs.read_document",
                "docs.append_text",
            ),
            es_sandbox=False,
            restricciones=("requiere_bunker_abierto", "oauth_aislado"),
            conectado=True,
        )

    def _hdrs(self, secreto: str, ctype: Optional[str] = None) -> dict[str, str]:
        h = {"Authorization": f"Bearer {secreto}", "User-Agent": "GuarIdA-SIL/1.0"}
        if ctype:
            h["Content-Type"] = ctype
        return h

    def ejecutar(self, operacion: str, parametros: dict[str, Any], secreto: Optional[str]) -> dict[str, Any]:
        if not secreto:
            raise ValueError("Falta token OAuth aislado para Google Drive/Docs.")

        if operacion == "drive.list_files":
            q = str(parametros.get("query") or "trashed=false")
            limit = max(1, min(int(parametros.get("limit", 20)), 100))
            qs = urllib.parse.urlencode({"q": q, "pageSize": limit, "fields": "files(id,name,mimeType,modifiedTime)"})
            req = urllib.request.Request(
                f"https://www.googleapis.com/drive/v3/files?{qs}",
                headers=self._hdrs(secreto),
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8") or "{}")
            return {"ok": True, "archivos": data.get("files", [])}

        if operacion == "drive.download":
            file_id = str(parametros.get("file_id") or "").strip()
            if not file_id:
                raise ValueError("'file_id' es obligatorio para drive.download.")
            req = urllib.request.Request(
                f"https://www.googleapis.com/drive/v3/files/{urllib.parse.quote(file_id)}?alt=media",
                headers=self._hdrs(secreto),
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                contenido = resp.read()
            destino = parametros.get("destino_local")
            if destino:
                Path(str(destino)).write_bytes(contenido)
                return {"ok": True, "file_id": file_id, "bytes": len(contenido), "destino_local": str(destino)}
            return {"ok": True, "file_id": file_id, "bytes": len(contenido), "texto": contenido.decode("utf-8", errors="replace")[:4000]}

        if operacion == "drive.upload":
            nombre = str(parametros.get("nombre") or "documento.txt").strip()
            contenido_raw = str(parametros.get("contenido") or "")
            meta_bytes = json.dumps({"name": nombre}).encode("utf-8")
            req = urllib.request.Request(
                "https://www.googleapis.com/upload/drive/v3/files?uploadType=media",
                data=contenido_raw.encode("utf-8") if contenido_raw else meta_bytes,
                headers=self._hdrs(secreto, "application/octet-stream"),
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8") or "{}")
            return {"ok": True, "archivo": data}

        if operacion == "docs.read_document":
            doc_id = str(parametros.get("document_id") or "").strip()
            if not doc_id:
                raise ValueError("'document_id' es obligatorio para docs.read_document.")
            req = urllib.request.Request(
                f"https://docs.googleapis.com/v1/documents/{urllib.parse.quote(doc_id)}",
                headers=self._hdrs(secreto),
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8") or "{}")
            return {"ok": True, "document_id": doc_id, "titulo": data.get("title", ""), "documento": data}

        if operacion == "docs.append_text":
            doc_id = str(parametros.get("document_id") or "").strip()
            texto = str(parametros.get("texto") or "")
            if not doc_id or not texto:
                raise ValueError("'document_id' y 'texto' son obligatorios para docs.append_text.")
            indice = int(parametros.get("index", 1))
            payload = json.dumps({"requests": [{"insertText": {"location": {"index": indice}, "text": texto}}]}).encode("utf-8")
            req = urllib.request.Request(
                f"https://docs.googleapis.com/v1/documents/{urllib.parse.quote(doc_id)}:batchUpdate",
                data=payload,
                headers=self._hdrs(secreto, "application/json"),
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8") or "{}")
            return {"ok": True, "document_id": doc_id, "resultado": data}

        raise ValueError(f"Operacion no soportada por Google Drive/Docs: '{operacion}'.")


class AdaptadorOneDrive(AdaptadorSILBase):
    """Conector dedicado Microsoft OneDrive / Office Online via Microsoft Graph."""

    def __init__(self, conector_id: str, timeout_s: float = 15.0) -> None:
        self.timeout_s = float(timeout_s)
        self.descriptor = DescriptorConectorServicio(
            conector_id=conector_id,
            proveedor="onedrive_graph",
            categoria="nube_ofimatica",
            operaciones_soportadas=("onedrive.list_files", "onedrive.download", "onedrive.upload"),
            es_sandbox=False,
            restricciones=("requiere_bunker_abierto", "oauth_aislado"),
            conectado=True,
        )

    def ejecutar(self, operacion: str, parametros: dict[str, Any], secreto: Optional[str]) -> dict[str, Any]:
        if not secreto:
            raise ValueError("Falta token OAuth aislado para OneDrive.")
        hdrs = {"Authorization": f"Bearer {secreto}", "User-Agent": "GuarIdA-SIL/1.0"}

        if operacion == "onedrive.list_files":
            carpeta = str(parametros.get("carpeta") or "").strip("/")
            endpoint = (
                f"https://graph.microsoft.com/v1.0/me/drive/root:/{urllib.parse.quote(carpeta)}:/children"
                if carpeta
                else "https://graph.microsoft.com/v1.0/me/drive/root/children"
            )
            req = urllib.request.Request(endpoint, headers=hdrs, method="GET")
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8") or "{}")
            return {"ok": True, "archivos": data.get("value", [])}

        if operacion == "onedrive.download":
            item_id = str(parametros.get("item_id") or "").strip()
            if not item_id:
                raise ValueError("'item_id' es obligatorio para onedrive.download.")
            req = urllib.request.Request(
                f"https://graph.microsoft.com/v1.0/me/drive/items/{urllib.parse.quote(item_id)}/content",
                headers=hdrs,
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                contenido = resp.read()
            destino = parametros.get("destino_local")
            if destino:
                Path(str(destino)).write_bytes(contenido)
                return {"ok": True, "item_id": item_id, "bytes": len(contenido), "destino_local": str(destino)}
            return {"ok": True, "item_id": item_id, "bytes": len(contenido), "texto": contenido.decode("utf-8", errors="replace")[:4000]}

        if operacion == "onedrive.upload":
            ruta_remota = str(parametros.get("ruta_remota") or "documento.txt").strip("/")
            contenido_raw = str(parametros.get("contenido") or "").encode("utf-8")
            req = urllib.request.Request(
                f"https://graph.microsoft.com/v1.0/me/drive/root:/{urllib.parse.quote(ruta_remota)}:/content",
                data=contenido_raw,
                headers={**hdrs, "Content-Type": "application/octet-stream"},
                method="PUT",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8") or "{}")
            return {"ok": True, "archivo": data}

        raise ValueError(f"Operacion no soportada por OneDrive: '{operacion}'.")


class AdaptadorProveedorREST(AdaptadorSILBase):
    """Conector HTTPS generico con Bearer OAuth para Google Workspace, Microsoft Graph y WhatsApp Business."""

    _ENDPOINTS_BASE = {
        "google_workspace": "https://www.googleapis.com",
        "microsoft_graph": "https://graph.microsoft.com/v1.0",
        "whatsapp_business": "https://graph.facebook.com/v20.0",
    }

    def __init__(
        self,
        conector_id: str,
        proveedor: str,
        categoria: str,
        operaciones_soportadas: tuple[str, ...],
        timeout_s: float = 15.0,
    ) -> None:
        if proveedor not in self._ENDPOINTS_BASE:
            raise ValueError(f"Proveedor REST no soportado: '{proveedor}'.")
        self.base_url = self._ENDPOINTS_BASE[proveedor]
        self.timeout_s = float(timeout_s)
        self.descriptor = DescriptorConectorServicio(
            conector_id=conector_id,
            proveedor=proveedor,
            categoria=categoria,
            operaciones_soportadas=operaciones_soportadas,
            es_sandbox=False,
            restricciones=("requiere_bunker_abierto", "oauth_aislado"),
            conectado=True,
        )

    def ejecutar(self, operacion: str, parametros: dict[str, Any], secreto: Optional[str]) -> dict[str, Any]:
        if not secreto:
            raise ValueError(f"Falta token OAuth aislado para {self.descriptor.proveedor}.")
        ruta = str(parametros.get("ruta") or "/me").lstrip("/")
        metodo = str(parametros.get("metodo") or ("GET" if operacion.endswith(("list_events", "search", "find", "read_messages")) else "POST")).upper()
        cuerpo = parametros.get("payload")
        data_bytes = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
        headers = {
            "Authorization": f"Bearer {secreto}",
            "Content-Type": "application/json",
            "User-Agent": "GuarIdA-SIL/1.0",
        }
        req = urllib.request.Request(f"{self.base_url}/{ruta}", data=data_bytes, headers=headers, method=metodo)
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                parsed = {"raw": raw[:2000]}
        return {"ok": True, "status": resp.status, "proveedor": self.descriptor.proveedor, "datos": parsed}


class DespachadorSILReal:
    """Ejecutor SIL de conectores reales bajo GestorCentralizadoAutoridad, Lineas Rojas, Modo Bunker e idempotencia."""

    def __init__(
        self,
        autoridad: Optional[GestorCentralizadoAutoridad] = None,
        lineas_rojas: Optional[Any] = None,
    ) -> None:
        self.autoridad = autoridad or GestorCentralizadoAutoridad()
        self.lineas_rojas = lineas_rojas
        self._adaptadores: dict[str, AdaptadorSILBase] = {}

    def registrar_adaptador(self, adaptador: AdaptadorSILBase, secreto: Optional[str] = None) -> None:
        cid = adaptador.descriptor.conector_id
        self._adaptadores[cid] = adaptador
        if secreto is not None:
            self.autoridad.registrar_secreto_conector(cid, secreto)

    def listar_conectores(self) -> list[DescriptorConectorServicio]:
        return [a.descriptor for a in self._adaptadores.values()]

    def ejecutar_operacion(
        self,
        conector_id: str,
        operacion: str,
        parametros: Optional[dict[str, Any]] = None,
        bunker_cerrado: bool = True,
        aprobacion_id: Optional[str] = None,
        clave_idempotencia: Optional[str] = None,
    ) -> dict[str, Any]:
        params = dict(parametros or {})
        adaptador = self._adaptadores.get(conector_id)
        if adaptador is None:
            return {"ok": False, "estado": "conector_no_encontrado", "motivo": f"Conector '{conector_id}' no registrado."}
        if operacion not in adaptador.descriptor.operaciones_soportadas:
            return {
                "ok": False,
                "estado": "operacion_no_soportada",
                "motivo": f"'{conector_id}' no soporta '{operacion}'.",
            }

        if self.lineas_rojas is not None:
            chk_lr = self.lineas_rojas.verificar_accion(
                operacion=operacion,
                parametros=params,
                es_externo=not adaptador.descriptor.es_sandbox,
                aprobacion_humana=bool(aprobacion_id),
            )
            if not chk_lr.get("permitida", True):
                self.autoridad.registrar_auditoria(operacion, "bloqueada_linea_roja", conector_id, str(chk_lr.get("motivo")), clave_idempotencia)
                return {
                    "ok": False,
                    "estado": "bloqueada_linea_roja",
                    "linea_roja": chk_lr.get("linea_roja"),
                    "motivo": chk_lr.get("motivo"),
                }

        decision = self.autoridad.evaluar_operacion(
            operacion=operacion,
            parametros=params,
            bunker_cerrado=bunker_cerrado,
            es_sandbox=adaptador.descriptor.es_sandbox,
            aprobacion_id=aprobacion_id,
            clave_idempotencia=clave_idempotencia,
        )
        if decision.idempotente_cacheado and clave_idempotencia:
            previo = self.autoridad.obtener_resultado_idempotente(clave_idempotencia)
            if previo is not None:
                return previo

        if decision.veredicto == "DENEGAR":
            self.autoridad.registrar_auditoria(operacion, "denegada", conector_id, decision.motivo, clave_idempotencia)
            return {"ok": False, "estado": "denegada", "motivo": decision.motivo}

        if decision.veredicto == "PEDIR_APROBACION":
            self.autoridad.registrar_auditoria(operacion, "pendiente_aprobacion", conector_id, decision.motivo, clave_idempotencia)
            return {
                "ok": False,
                "estado": "pendiente_aprobacion",
                "motivo": decision.motivo,
                "requiere_aprobacion_id": decision.requiere_aprobacion_id,
            }

        secreto = self.autoridad._secretos_aislados.get(conector_id)
        try:
            res = adaptador.ejecutar(operacion, params, secreto)
        except Exception as exc:
            motivo_limpio = _sanitizar_secreto(str(exc), secreto)
            self.autoridad.registrar_auditoria(operacion, "error", conector_id, motivo_limpio, clave_idempotencia)
            return {"ok": False, "estado": "error_conector", "motivo": motivo_limpio}

        salida = {"ok": True, "estado": "ejecutada", "conector_id": conector_id, "operacion": operacion, "resultado": res}
        if clave_idempotencia:
            self.autoridad.registrar_resultado_idempotente(clave_idempotencia, salida)
        self.autoridad.registrar_auditoria(operacion, "ejecutada", conector_id, "ok", clave_idempotencia)
        return salida
