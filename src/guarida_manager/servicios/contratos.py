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
        "mail.trash",
        "mail.restore",
        "messaging.send_message",
        "messaging.read_messages",
    ),
    "nube_ofimatica": (
        "drive.list_files",
        "drive.download",
        "drive.upload",
        "docs.read_document",
        "docs.append_text",
        "onedrive.list_files",
        "onedrive.download",
        "onedrive.upload",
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
    "clinica": (
        "fhir.read_patient",
        "fhir.read_observations",
        "fhir.write_note",
        "rxnorm.check_interactions",
    ),
    "datos_devops": (
        "sql.query_readonly",
        "sql.execute_write",
        "protocol.rest_get",
        "protocol.mqtt_publish",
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
    "mail.trash": "escritura_sensible",
    "mail.restore": "escritura_condicionada",
    "messaging.send_message": "comunicacion_externa",
    "messaging.read_messages": "lectura",
    "contacts.find": "lectura",
    "tasks.create": "escritura_condicionada",
    "tasks.list": "lectura",
    "workflows.enqueue": "automatizacion",
    "workflows.resume": "automatizacion",
    "fhir.read_patient": "lectura",
    "fhir.read_observations": "lectura",
    "fhir.write_note": "escritura_sensible",
    "rxnorm.check_interactions": "lectura",
    "sql.query_readonly": "lectura",
    "sql.execute_write": "escritura_sensible",
    "protocol.rest_get": "lectura",
    "protocol.mqtt_publish": "comunicacion_externa",
    "drive.list_files": "lectura",
    "drive.download": "lectura",
    "drive.upload": "escritura_condicionada",
    "docs.read_document": "lectura",
    "docs.append_text": "escritura_condicionada",
    "onedrive.list_files": "lectura",
    "onedrive.download": "lectura",
    "onedrive.upload": "escritura_condicionada",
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
