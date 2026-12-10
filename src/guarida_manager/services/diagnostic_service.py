# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio compartido de diagnostico del entorno (Web + TUI/CLI 'guarida doctor')."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Optional

from guarida_manager.cache import GestorCache
from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.execution.sandbox import SandboxEjecucion
from guarida_manager.hardware import obtener_informacion_hardware
from guarida_manager.services.model_service import ModelService
from guarida_manager.services.project_service import ProjectService


class DiagnosticService:
    """Inspecciona hardware, binarios, sandbox, modelos locales y proyectos."""

    def __init__(self, gestor_cache: Optional[GestorCache] = None) -> None:
        self.cache = gestor_cache or GestorCache()
        self.models = ModelService(gestor_cache=self.cache)
        self.projects = ProjectService(gestor_cache=self.cache)

    def ejecutar_diagnostico(self) -> dict[str, Any]:
        hw = obtener_informacion_hardware()
        hw_dict = asdict(hw)

        binarios: dict[str, Optional[str]] = {}
        for tool_id in ("llama-server", "git", "ast-grep", "cloudflared"):
            try:
                ruta = GestorHerramientasBunker.resolver_ruta_ejecutable(tool_id)
                binarios[tool_id] = str(ruta) if ruta else None
            except Exception:
                binarios[tool_id] = None

        backend_sbx, aislamiento_completo = SandboxEjecucion.detectar_backend_disponible()
        wsb_path = SandboxEjecucion.detectar_windows_sandbox()

        modelos_locales = self.models.listar_locales()
        proyectos = self.projects.listar_proyectos()

        recomendaciones: list[str] = []
        if not binarios.get("llama-server"):
            recomendaciones.append("Instala o aprovisiona 'llama-server' con 'guarida setup' o desde Ajustes.")
        if not modelos_locales:
            recomendaciones.append("Descarga al menos un modelo local con 'guarida models --download <id>'.")
        if not aislamiento_completo:
            recomendaciones.append(
                f"Sandbox activo en modo '{backend_sbx}' (aislamiento OS parcial); usa repositorios de confianza o perfil .wsb."
            )

        return {
            "ok": bool(binarios.get("llama-server")) and bool(modelos_locales),
            "hardware": hw_dict,
            "binarios": binarios,
            "sandbox": {
                "backend": backend_sbx,
                "aislamiento_os_completo": aislamiento_completo,
                "windows_sandbox": wsb_path,
            },
            "modelos_locales_count": len(modelos_locales),
            "modelos_locales": modelos_locales,
            "proyectos_count": len(proyectos),
            "recomendaciones": recomendaciones,
        }
