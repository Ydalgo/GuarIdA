# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Contratos normalizados de capacidades, operaciones y conectores de servicios (SIL, ADR-032)."""

from __future__ import annotations

from dataclasses import dataclass, field


CAPACIDADES_SERVICIOS: dict[str, tuple[str, ...]] = {
    "agenda": (
        "calendar.list_events",
        "calendar.create_event",
        "calendar.update_event",
        "calendar.cancel_event",
        "reminders.create",
    ),
    "comunicaciones": (
        "mail.search",
        "mail.draft_reply",
        "mail.send",
        "messaging.send_message",
        "messaging.read_messages",
    ),
    "organizacion": (
        "contacts.find",
        "tasks.create",
        "tasks.list",
    ),
    "coordinacion": (
        "workflows.enqueue",
        "workflows.resume",
    ),
}

CATALOGO_OPERACIONES_SIL: dict[str, str] = {
    "calendar.list_events": "lectura",
    "calendar.create_event": "escritura_condicionada",
    "calendar.update_event": "escritura_condicionada",
    "calendar.cancel_event": "escritura_sensible",
    "reminders.create": "escritura_condicionada",
    "mail.search": "lectura",
    "mail.draft_reply": "borrador",
    "mail.send": "comunicacion_externa",
    "messaging.send_message": "comunicacion_externa",
    "messaging.read_messages": "lectura",
    "contacts.find": "lectura",
    "tasks.create": "escritura_condicionada",
    "tasks.list": "lectura",
    "workflows.enqueue": "automatizacion",
    "workflows.resume": "automatizacion",
}


@dataclass(frozen=True)
class DescriptorConectorServicio:
    """Declara capacidades, proveedor y restricciones de un conector SIL sin exponer secretos."""

    conector_id: str
    proveedor: str
    categoria: str  # calendar | mail | messaging | contacts | reminders
    operaciones_soportadas: tuple[str, ...]
    es_sandbox: bool = False
    restricciones: tuple[str, ...] = field(default_factory=tuple)
    conectado: bool = True
