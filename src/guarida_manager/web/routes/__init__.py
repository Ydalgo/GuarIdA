# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Routers HTTP cohesivos extraidos de HandlerWebGuarida."""

from guarida_manager.web.routes import (
    agents,
    analytics,
    auth,
    integrations,
    memory,
    models,
    projects,
    worker,
)

__all__ = [
    "agents",
    "analytics",
    "auth",
    "integrations",
    "memory",
    "models",
    "projects",
    "worker",
]
