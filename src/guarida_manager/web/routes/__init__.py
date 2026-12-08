"""Routers HTTP cohesivos extraidos de HandlerWebGuarida."""

from guarida_manager.web.routes import (
    agents,
    analytics,
    auth,
    integrations,
    memory,
    models,
    projects,
)

__all__ = [
    "agents",
    "analytics",
    "auth",
    "integrations",
    "memory",
    "models",
    "projects",
]
