# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Interaccion controlada con el Sistema Operativo bajo lista blanca y permiso previo.

Reglas de seguridad (fuera del modelo):
1. Ninguna accion sobre el SO se ejecuta automaticamente al ser solicitada por el modelo;
   siempre queda en estado 'pendiente' hasta que el usuario la aprueba explicitamente.
2. Lista blanca cerrada de acciones: 'abrir_en_editor', 'abrir_carpeta', 'abrir_url'.
   Prohibido ejecutar shells arbitrarios o comandos libres.
3. Validacion estricta de rutas: solo archivos/carpetas dentro de un proyecto registrado
   (o directorios permitidos explicitos), bloqueando .env, .git, claves y bases de datos.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import uuid
import webbrowser
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager.orquestador_agentes import validar_ruta_relativa_segura

ACCIONES_SO_PERMITIDAS = ("abrir_en_editor", "abrir_carpeta", "abrir_url")
EDITORES_PERMITIDOS = ("vscode", "notepad")


@dataclass
class SolicitudAccionSO:
    """Solicitud auditable de interaccion con el SO pendiente de aprobacion humana."""

    solicitud_id: str
    accion: str
    objetivo: str
    motivo: str
    proyecto_id: Optional[str] = None
    editor: str = "vscode"
    estado: str = "pendiente"   # "pendiente" | "ejecutada" | "denegada" | "error"
    fecha_solicitud_utc: str = ""
    fecha_resolucion_utc: Optional[str] = None
    detalle_resultado: str = ""

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolver_ejecutable_editor(editor: str) -> Optional[str]:
    """Resuelve un editor de la lista blanca sin usar shell."""
    ed = (editor or "vscode").strip().lower()
    if ed not in EDITORES_PERMITIDOS:
        raise ValueError(f"Editor no permitido: '{editor}'. Permitidos: {EDITORES_PERMITIDOS}")
    if ed == "vscode":
        for cand in ("code", "code.cmd", "code.exe"):
            ruta = shutil.which(cand)
            if ruta:
                return ruta
        if platform.system() == "Windows":
            posible = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe"
            if posible.is_file():
                return str(posible)
        return None
    if ed == "notepad":
        if platform.system() == "Windows":
            return shutil.which("notepad.exe") or "notepad.exe"
        return shutil.which("nano") or shutil.which("gedit")
    return None


class GestorAccionesSO:
    """Cola de solicitudes con permiso previo obligatorio para interactuar con el SO."""

    def __init__(
        self,
        resolvedor_proyecto: Optional[Callable[[str], Optional[dict[str, Any]]]] = None,
        ejecutor_proceso: Optional[Callable[[list[str]], Any]] = None,
        abridor_url: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self._resolvedor_proyecto = resolvedor_proyecto
        self._ejecutor_proceso = ejecutor_proceso or (lambda cmd: subprocess.Popen(cmd, shell=False))
        self._abridor_url = abridor_url or webbrowser.open
        self._solicitudes: dict[str, SolicitudAccionSO] = {}

    def _validar_objetivo(
        self,
        accion: str,
        objetivo: str,
        proyecto_id: Optional[str],
        editor: str,
    ) -> str:
        acc = (accion or "").strip().lower()
        if acc not in ACCIONES_SO_PERMITIDAS:
            raise ValueError(
                f"Accion de SO no permitida: '{accion}'. Permitidas: {ACCIONES_SO_PERMITIDAS}"
            )
        obj = str(objetivo or "").strip()
        if not obj:
            raise ValueError("Se requiere 'objetivo' para la accion de SO.")

        if acc == "abrir_url":
            low = obj.lower()
            if not (low.startswith("http://127.0.0.1") or low.startswith("http://localhost") or low.startswith("https://")):
                raise ValueError("Solo se permiten URLs locales (127.0.0.1/localhost) o HTTPS.")
            return obj

        if acc == "abrir_en_editor":
            resolver_ejecutable_editor(editor)  # valida editor en lista blanca

        if not proyecto_id:
            raise ValueError("Las acciones sobre archivos o carpetas requieren 'proyecto_id' registrado.")
        if self._resolvedor_proyecto is None:
            raise ValueError("No hay resolvedor de proyectos configurado.")
        proy = self._resolvedor_proyecto(proyecto_id)
        if not proy:
            raise FileNotFoundError(f"Proyecto no encontrado: '{proyecto_id}'")

        raiz = Path(proy["ruta_directorio"] if isinstance(proy, dict) else proy.ruta_directorio).resolve()
        if acc == "abrir_carpeta" and obj in (".", "./", ""):
            return str(raiz)

        ruta_validada = validar_ruta_relativa_segura(raiz, obj)
        if not ruta_validada.exists():
            raise FileNotFoundError(f"La ruta solicitada no existe en el proyecto: '{obj}'")
        return str(ruta_validada)

    def solicitar_accion(
        self,
        accion: str,
        objetivo: str,
        motivo: str = "",
        proyecto_id: Optional[str] = None,
        editor: str = "vscode",
    ) -> dict[str, Any]:
        """Valida seguridad y registra una solicitud pendiente de aprobacion humana (no ejecuta)."""
        objetivo_seguro = self._validar_objetivo(
            accion=accion,
            objetivo=objetivo,
            proyecto_id=proyecto_id,
            editor=editor,
        )
        sid = f"so_{uuid.uuid4().hex[:10]}"
        sol = SolicitudAccionSO(
            solicitud_id=sid,
            accion=accion.strip().lower(),
            objetivo=objetivo_seguro,
            motivo=str(motivo or "Solicitado por el modelo para verificacion del usuario.").strip(),
            proyecto_id=proyecto_id,
            editor=(editor or "vscode").strip().lower(),
            estado="pendiente",
            fecha_solicitud_utc=datetime.now(timezone.utc).isoformat(),
        )
        self._solicitudes[sid] = sol
        return sol.a_dict()

    def listar_solicitudes(self, solo_pendientes: bool = False) -> list[dict[str, Any]]:
        items = list(self._solicitudes.values())
        if solo_pendientes:
            items = [s for s in items if s.estado == "pendiente"]
        return [s.a_dict() for s in reversed(items)]

    def resolver_solicitud(self, solicitud_id: str, aprobado: bool) -> dict[str, Any]:
        """Aprueba y ejecuta la accion validada, o la deniega dejando trazabilidad."""
        sol = self._solicitudes.get(solicitud_id)
        if not sol:
            raise FileNotFoundError(f"Solicitud de SO no encontrada: '{solicitud_id}'")
        if sol.estado != "pendiente":
            raise ValueError(f"La solicitud '{solicitud_id}' ya fue resuelta ({sol.estado}).")

        ahora = datetime.now(timezone.utc).isoformat()
        if not aprobado:
            sol.estado = "denegada"
            sol.fecha_resolucion_utc = ahora
            sol.detalle_resultado = "Denegada explicitamente por el usuario."
            return sol.a_dict()

        try:
            if sol.accion == "abrir_url":
                self._abridor_url(sol.objetivo)
                sol.detalle_resultado = f"URL abierta en navegador: {sol.objetivo}"
            elif sol.accion == "abrir_carpeta":
                sistema = platform.system()
                if sistema == "Windows":
                    self._ejecutor_proceso(["explorer", sol.objetivo])
                elif sistema == "Darwin":
                    self._ejecutor_proceso(["open", sol.objetivo])
                else:
                    self._ejecutor_proceso(["xdg-open", sol.objetivo])
                sol.detalle_resultado = f"Carpeta abierta: {sol.objetivo}"
            elif sol.accion == "abrir_en_editor":
                bin_ed = resolver_ejecutable_editor(sol.editor)
                if not bin_ed:
                    raise FileNotFoundError(
                        f"No se encontro el ejecutable del editor '{sol.editor}' en el sistema."
                    )
                self._ejecutor_proceso([bin_ed, sol.objetivo])
                sol.detalle_resultado = f"Abierto en {sol.editor}: {sol.objetivo}"

            sol.estado = "ejecutada"
            sol.fecha_resolucion_utc = ahora
        except Exception as exc:
            sol.estado = "error"
            sol.fecha_resolucion_utc = ahora
            sol.detalle_resultado = str(exc)
            raise
        return sol.a_dict()
