# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""BrowserGuard: aislamiento, perfil efimero y DLP para @playwright/mcp opt-in (ADR-056)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Optional

from guarida_manager.ingesta_web import limpiar_html_a_markdown
from guarida_manager.security.prefiltro_inyeccion import PrefiltroInyeccion
from guarida_manager.security.security_core import InspectorDLPSalida


class BrowserGuard:
    """Supervisa navegacion web automatizada evitando acceso al perfil real del usuario."""

    def __init__(
        self,
        *,
        dlp: Optional[InspectorDLPSalida] = None,
        prefiltro: Optional[PrefiltroInyeccion] = None,
        bunker_cerrado: bool = True,
    ) -> None:
        self.dlp = dlp or InspectorDLPSalida()
        self.prefiltro = prefiltro or PrefiltroInyeccion()
        self.bunker_cerrado = bunker_cerrado
        self._perfil_temporal: Optional[tempfile.TemporaryDirectory[str]] = None

    def preparar_sesion(self, url_inicial: str) -> Path:
        res_dlp = self.dlp.inspeccionar_salida(url_inicial, bunker_cerrado=self.bunker_cerrado)
        if not res_dlp.permitido:
            raise PermissionError(res_dlp.motivo)
        if self._perfil_temporal is None:
            self._perfil_temporal = tempfile.TemporaryDirectory(prefix="guarida_pw_")
        return Path(self._perfil_temporal.name)

    def sanitizar_dom_extraido(self, html_dom: str, *, origen: str = "browser_dom") -> dict[str, Any]:
        # Prefiltro sobre el HTML crudo para detectar inyecciones ocultas en comentarios/CSS/ARIA
        res_html = self.prefiltro.analizar(html_dom, origen=origen)
        md, enlaces = limpiar_html_a_markdown(res_html.texto_limpio)
        res_md = self.prefiltro.analizar(md, origen=origen)
        riesgo = max(res_html.riesgo, res_md.riesgo)
        senales = sorted(set(res_html.senales + res_md.senales))
        accion = (
            "bloquear"
            if (res_html.accion == "bloquear" or res_md.accion == "bloquear")
            else "cuarentena"
            if (res_html.accion == "cuarentena" or res_md.accion == "cuarentena")
            else "permitir"
        )
        contenido_final = (
            res_md.texto_cuarentena
            if accion != "bloquear"
            else f"[DOM BLOQUEADO POR PREFILTRO ANTI-INYECCION | origen={origen} | riesgo={riesgo}]"
        )
        return {
            "contenido_md": md if accion == "permitir" else contenido_final,
            "contenido_cuarentena": contenido_final,
            "enlaces": [] if accion == "bloquear" else enlaces,
            "riesgo_inyeccion": riesgo,
            "es_inyeccion": accion != "permitir",
            "accion": accion,
            "senales": senales,
        }

    def cerrar_sesion(self) -> None:
        if self._perfil_temporal is not None:
            self._perfil_temporal.cleanup()
            self._perfil_temporal = None
