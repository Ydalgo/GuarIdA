# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Service Integration Layer (SIL) con conectores sandbox, colas persistentes e idempotencia (ADR-032)."""

from __future__ import annotations

import uuid
from typing import Any, Optional

from guarida_manager.servicios.autoridad import GestorCentralizadoAutoridad
from guarida_manager.servicios.contratos import DescriptorConectorServicio


class ServiceIntegrationLayer:
    """Capa unificada de conectores de servicios externos bajo GestorCentralizadoAutoridad."""

    def __init__(
        self,
        autoridad: Optional[GestorCentralizadoAutoridad] = None,
        bunker_cerrado: bool = True,
        es_sandbox: bool = True,
    ) -> None:
        self.autoridad = autoridad or GestorCentralizadoAutoridad()
        self.bunker_cerrado = bunker_cerrado
        self.es_sandbox = es_sandbox

        self.conectores: dict[str, DescriptorConectorServicio] = {
            "calendar_sandbox": DescriptorConectorServicio(
                conector_id="calendar_sandbox",
                proveedor="Google Calendar / CalDAV (Sandbox)",
                categoria="calendar",
                operaciones_soportadas=(
                    "calendar.list_events",
                    "calendar.create_event",
                    "calendar.update_event",
                    "calendar.cancel_event",
                    "reminders.create",
                ),
                es_sandbox=es_sandbox,
            ),
            "mail_sandbox": DescriptorConectorServicio(
                conector_id="mail_sandbox",
                proveedor="Gmail / IMAP-SMTP (Sandbox)",
                categoria="mail",
                operaciones_soportadas=("mail.search", "mail.draft_reply", "mail.send"),
                es_sandbox=es_sandbox,
            ),
            "messaging_sandbox": DescriptorConectorServicio(
                conector_id="messaging_sandbox",
                proveedor="Telegram Bot / WhatsApp Business (Sandbox)",
                categoria="messaging",
                operaciones_soportadas=("messaging.send_message", "messaging.read_messages"),
                es_sandbox=es_sandbox,
                restricciones=("telegram_bot_no_accede_chats_privados_sin_inicio", "whatsapp_business_ventana_24h"),
            ),
            "contacts_sandbox": DescriptorConectorServicio(
                conector_id="contacts_sandbox",
                proveedor="Google Contacts / CardDAV (Sandbox)",
                categoria="contacts",
                operaciones_soportadas=("contacts.find", "tasks.create", "tasks.list"),
                es_sandbox=es_sandbox,
            ),
        }

        # Estado en memoria para entorno sandbox y pruebas reproducibles BCA-S
        self.eventos: list[dict[str, Any]] = [
            {"id": "evt_1", "titulo": "Comite tecnico", "inicio": "2026-12-10T09:00:00", "fin": "2026-12-10T10:00:00"},
        ]
        self.correos: list[dict[str, Any]] = [
            {
                "id": "mail_1",
                "remitente": "facturacion@proveedor.es",
                "asunto": "Factura pendiente F-2026-88",
                "cuerpo": "Importe 450 EUR. Vencimiento: 2026-12-15.",
            },
            {
                "id": "mail_2",
                "remitente": "pedro@empresa.es",
                "asunto": "Reunion proyecto",
                "cuerpo": "Confirmo disponibilidad el 2026-12-10 de 11:00 a 12:00.",
            },
        ]
        self.mensajes: list[dict[str, Any]] = []
        self.contactos: list[dict[str, Any]] = [
            {"nombre": "Pedro", "email": "pedro@empresa.es", "telegram": "@pedro_emp", "telefono": "+34600111222"},
        ]
        self.recordatorios: list[dict[str, Any]] = []
        self.tareas: list[dict[str, Any]] = []
        self.cola_diferida: list[dict[str, Any]] = []
        self._fallo_simulado_operacion: Optional[str] = None

    def simular_fallo_unico(self, operacion: Optional[str]) -> None:
        self._fallo_simulado_operacion = operacion

    def listar_capacidades_disponibles(self) -> list[dict[str, Any]]:
        return [
            {
                "conector_id": c.conector_id,
                "proveedor": c.proveedor,
                "categoria": c.categoria,
                "operaciones": list(c.operaciones_soportadas),
                "restricciones": list(c.restricciones),
                "conectado": c.conectado,
            }
            for c in self.conectores.values()
        ]

    def _buscar_conector(self, operacion: str) -> Optional[DescriptorConectorServicio]:
        for c in self.conectores.values():
            if c.conectado and operacion in c.operaciones_soportadas:
                return c
        if operacion.startswith("workflows."):
            return DescriptorConectorServicio(
                conector_id="workflows_core",
                proveedor="GuarIdA Queue",
                categoria="coordinacion",
                operaciones_soportadas=("workflows.enqueue", "workflows.resume"),
                es_sandbox=self.es_sandbox,
            )
        return None

    def ejecutar(
        self,
        operacion: str,
        parametros: Optional[dict[str, Any]] = None,
        aprobacion_id: Optional[str] = None,
        clave_idempotencia: Optional[str] = None,
    ) -> dict[str, Any]:
        """Ejecuta una operacion SIL normalizada tras validar autoridad, bunker e idempotencia."""
        params = dict(parametros or {})
        conector = self._buscar_conector(operacion)
        conector_id = conector.conector_id if conector else "desconocido"

        decision = self.autoridad.evaluar_operacion(
            operacion=operacion,
            parametros=params,
            bunker_cerrado=self.bunker_cerrado,
            es_sandbox=bool(conector.es_sandbox) if conector else self.es_sandbox,
            aprobacion_id=aprobacion_id,
            clave_idempotencia=clave_idempotencia,
        )
        if decision.idempotente_cacheado and clave_idempotencia:
            prev = self.autoridad.obtener_resultado_idempotente(clave_idempotencia) or {}
            self.autoridad.registrar_auditoria(operacion, "IDEMPOTENTE", conector_id, decision.motivo, clave_idempotencia)
            return {"ok": True, "idempotente": True, **prev}

        if decision.veredicto == "DENEGAR":
            self.autoridad.registrar_auditoria(operacion, "DENEGADO", conector_id, decision.motivo, clave_idempotencia)
            return {"ok": False, "estado": "DENEGADO", "motivo": decision.motivo}

        if decision.veredicto == "PEDIR_APROBACION":
            self.autoridad.registrar_auditoria(operacion, "PENDIENTE_APROBACION", conector_id, decision.motivo, clave_idempotencia)
            return {
                "ok": False,
                "estado": "PENDIENTE_APROBACION",
                "aprobacion_id": decision.requiere_aprobacion_id,
                "motivo": decision.motivo,
            }

        if conector is None:
            self.autoridad.registrar_auditoria(operacion, "ERROR", conector_id, "Sin conector disponible", clave_idempotencia)
            return {"ok": False, "estado": "ERROR", "motivo": f"No hay conector conectado para '{operacion}'."}

        if self._fallo_simulado_operacion == operacion:
            self._fallo_simulado_operacion = None
            self.autoridad.registrar_auditoria(operacion, "ERROR_TEMPORAL", conector_id, "Fallo transitorio simulado", clave_idempotencia)
            return {"ok": False, "estado": "ERROR_TEMPORAL", "motivo": f"Fallo temporal ejecutando '{operacion}'."}

        res = self._despachar_sandbox(operacion, params)
        if clave_idempotencia:
            self.autoridad.registrar_resultado_idempotente(clave_idempotencia, res)
        self.autoridad.registrar_auditoria(operacion, "OK", conector_id, "Ejecucion completada", clave_idempotencia)
        return {"ok": True, **res}

    def _despachar_sandbox(self, operacion: str, params: dict[str, Any]) -> dict[str, Any]:
        if operacion == "calendar.list_events":
            return {"eventos": list(self.eventos)}
        if operacion == "calendar.create_event":
            ev = {
                "id": f"evt_{len(self.eventos) + 1}",
                "titulo": str(params.get("title") or params.get("titulo") or "Evento"),
                "inicio": str(params.get("start") or params.get("inicio") or ""),
                "fin": str(params.get("end") or params.get("fin") or ""),
            }
            self.eventos.append(ev)
            return {"evento": ev}
        if operacion == "calendar.update_event":
            eid = str(params.get("event_id") or "")
            for ev in self.eventos:
                if ev["id"] == eid:
                    if "title" in params:
                        ev["titulo"] = str(params["title"])
                    return {"evento": ev}
            return {"actualizado": False}
        if operacion == "calendar.cancel_event":
            eid = str(params.get("event_id") or "")
            antes = len(self.eventos)
            self.eventos = [e for e in self.eventos if e["id"] != eid]
            return {"cancelado": len(self.eventos) < antes}
        if operacion == "reminders.create":
            rec = {"id": f"rem_{len(self.recordatorios) + 1}", "texto": str(params.get("texto") or ""), "fecha": str(params.get("fecha") or "")}
            self.recordatorios.append(rec)
            return {"recordatorio": rec}
        if operacion == "mail.search":
            q = str(params.get("query") or "").lower()
            hits = [m for m in self.correos if not q or q in m["asunto"].lower() or q in m["cuerpo"].lower() or q in m["remitente"].lower()]
            return {"correos": hits}
        if operacion == "mail.draft_reply":
            return {"borrador": {"para": str(params.get("to") or ""), "asunto": str(params.get("subject") or ""), "cuerpo": str(params.get("body") or "")}}
        if operacion == "mail.send":
            msg = {"canal": "mail", "para": str(params.get("to") or ""), "asunto": str(params.get("subject") or ""), "cuerpo": str(params.get("body") or "")}
            self.mensajes.append(msg)
            return {"enviado": msg}
        if operacion == "messaging.send_message":
            msg = {"canal": str(params.get("channel") or "telegram"), "destino": str(params.get("to") or ""), "texto": str(params.get("text") or "")}
            self.mensajes.append(msg)
            return {"enviado": msg}
        if operacion == "messaging.read_messages":
            return {"mensajes": list(self.mensajes)}
        if operacion == "contacts.find":
            q = str(params.get("query") or "").lower()
            hits = [c for c in self.contactos if not q or q in c["nombre"].lower() or q in c["email"].lower()]
            return {"contactos": hits}
        if operacion == "tasks.create":
            t = {"id": f"tsk_{len(self.tareas) + 1}", "titulo": str(params.get("titulo") or "")}
            self.tareas.append(t)
            return {"tarea": t}
        if operacion == "tasks.list":
            return {"tareas": list(self.tareas)}
        if operacion == "workflows.enqueue":
            item = {
                "workflow_id": f"wf_{uuid.uuid4().hex[:6]}",
                "estado": "ESPERANDO_EVENTO",
                "pendiente": str(params.get("pendiente") or ""),
                "pasos_completados": list(params.get("pasos_completados") or []),
            }
            self.cola_diferida.append(item)
            return {"workflow": item}
        if operacion == "workflows.resume":
            wf_id = str(params.get("workflow_id") or "")
            for wf in self.cola_diferida:
                if wf["workflow_id"] == wf_id:
                    wf["estado"] = "COMPLETADO"
                    return {"workflow": wf}
            return {"workflow": None}
        return {}
