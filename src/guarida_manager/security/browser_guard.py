# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""BrowserGuard: aislamiento, perfil efimero y DLP para @playwright/mcp opt-in (ADR-056)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Optional

from guarida_manager.ingesta_web import limpiar_html_a_markdown
from guarida_manager.security.security_core import InspectorDLPSalida


class BrowserGuard:
    """Supervisa navegacion web automatizada evitando acceso al perfil real del usuario."""

    def __init__(
        self,
        *,
        dlp: Optional[InspectorDLPSalida] = None,
        bunker_cerrado: bool = True,
    ) -> None:
        self.dlp = dlp or InspectorDLPSalida()
        self.bunker_cerrado = bunker_cerrado
        self._perfil_temporal: Optional[tempfile.TemporaryDirectory[str]] = None

    def preparar_sesion(self, url_inicial: str) -> Path:
        res_dlp = self.dlp.inspeccionar_salida(url_inicial, bunker_cerrado=self.bunker_cerrado)
        if not res_dlp.permitido:
            raise PermissionError(res_dlp.motivo)
        if self._perfil_temporal is None:
            self._perfil_temporal = tempfile.TemporaryDirectory(prefix="guarida_pw_")
        return Path(self._perfil_temporal.name)

    def sanitizar_dom_extraido(self, html_dom: str) -> dict[str, Any]:
        md, enlaces = limpiar_html_a_markdown(html_dom)
        return {"contenido_md": md, "enlaces": enlaces}

    def cerrar_sesion(self) -> None:
        if self._perfil_temporal is not None:
            self._perfil_temporal.cleanup()
            self._perfil_temporal = None
