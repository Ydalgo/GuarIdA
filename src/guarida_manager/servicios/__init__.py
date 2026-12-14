# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Capa de Integracion de Servicios (SIL), Gestor de Autoridad y Flujos Persistentes (ADR-032)."""

from guarida_manager.servicios.autoridad import (
    DecisionAutoridad,
    GestorCentralizadoAutoridad,
)
from guarida_manager.servicios.contratos import (
    CAPACIDADES_SERVICIOS,
    CATALOGO_OPERACIONES_SIL,
    DescriptorConectorServicio,
)
from guarida_manager.servicios.conectores_reales import (
    AdaptadorCalDAV,
    AdaptadorGoogleDriveDocs,
    AdaptadorImapSmtp,
    AdaptadorOneDrive,
    AdaptadorProveedorREST,
    AdaptadorTelegramBot,
    AdaptadorTelegramPersonal,
    AdaptadorWhatsAppPersonal,
    ConfigImapSmtp,
    DespachadorSILReal,
)
from guarida_manager.servicios.oauth import GestorOAuthSIL
from guarida_manager.servicios.sandbox import ServiceIntegrationLayer

__all__ = [
    "AdaptadorCalDAV",
    "AdaptadorGoogleDriveDocs",
    "AdaptadorImapSmtp",
    "AdaptadorOneDrive",
    "AdaptadorProveedorREST",
    "AdaptadorTelegramBot",
    "AdaptadorTelegramPersonal",
    "AdaptadorWhatsAppPersonal",
    "CAPACIDADES_SERVICIOS",
    "CATALOGO_OPERACIONES_SIL",
    "ConfigImapSmtp",
    "DecisionAutoridad",
    "DescriptorConectorServicio",
    "DespachadorSILReal",
    "GestorCentralizadoAutoridad",
    "GestorOAuthSIL",
    "ServiceIntegrationLayer",
]
