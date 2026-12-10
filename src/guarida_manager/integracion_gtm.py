# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Integracion automatica de GitHub Token Manager (Ydalgo/GitHub-Token-Manager) en GuarIdA."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.logger import obtener_logger

logger = obtener_logger("integracion_gtm")


def _ejecutar_proceso_gtm(cmd: list[str], cwd: Optional[Path] = None, timeout_s: float = 15.0) -> tuple[int, str, str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        check=False,
    )
    return int(proc.returncode), (proc.stdout or "").strip(), (proc.stderr or "").strip()


def obtener_estado_gtm(
    runner: Optional[Callable[..., tuple[int, str, str]]] = None,
) -> dict[str, Any]:
    """Comprueba si GitHub Token Manager esta instalado en el bunker o PATH y su estado basico."""
    ruta = GestorHerramientasBunker.resolver_ruta_ejecutable("github-token-manager")
    if not ruta:
        return {
            "instalado": False,
            "configurado": False,
            "ruta": None,
            "detalle": "Pendiente de descarga en Fase 3 o aprovisionamiento inicial.",
        }

    ejecutar = runner or _ejecutar_proceso_gtm
    try:
        rc, out, err = ejecutar([str(ruta), "backup", "status"], timeout_s=8.0)
        return {
            "instalado": True,
            "configurado": rc == 0,
            "ruta": str(ruta),
            "detalle": out or err or "Disponible",
        }
    except Exception as exc:
        return {
            "instalado": True,
            "configurado": False,
            "ruta": str(ruta),
            "detalle": str(exc),
        }


def configurar_gtm_automatico(
    directorio_proyecto: Optional[Path | str] = None,
    perfil: Optional[str] = None,
    runner: Optional[Callable[..., tuple[int, str, str]]] = None,
) -> dict[str, Any]:
    """Descarga si falta y deja configurado GitHub Token Manager sobre el proyecto actual."""
    ruta = GestorHerramientasBunker.resolver_ruta_ejecutable("github-token-manager")
    if not ruta:
        ruta = GestorHerramientasBunker.descargar_y_desplegar("github-token-manager")

    ejecutar = runner or _ejecutar_proceso_gtm
    cwd = Path(directorio_proyecto).resolve() if directorio_proyecto else Path.cwd()
    acciones: list[str] = []

    if perfil:
        rc_b, out_b, err_b = ejecutar([str(ruta), "bind", str(perfil).strip()], cwd=cwd, timeout_s=10.0)
        acciones.append(f"bind({perfil}): rc={rc_b} {out_b or err_b}".strip())

    rc_st, out_st, err_st = ejecutar([str(ruta), "backup", "status"], cwd=cwd, timeout_s=10.0)
    acciones.append(f"backup_status: rc={rc_st}".strip())
    logger.info(f"GitHub Token Manager configurado en {ruta} (rc={rc_st})")

    return {
        "ok": rc_st == 0,
        "ruta": str(ruta),
        "directorio": str(cwd),
        "acciones": acciones,
        "salida": out_st or err_st,
    }


_SUBCOMANDOS_GIT_REMOTOS = frozenset({"push", "pull", "fetch", "clone", "ls-remote"})


def es_comando_remoto_github(args_comando: list[str]) -> bool:
    """Indica si el comando requiere conexion de red con GitHub (gh o git remoto)."""
    if not args_comando:
        return False
    binario = Path(str(args_comando[0])).stem.lower()
    if binario == "gh":
        return True
    if binario == "git":
        for arg in args_comando[1:]:
            tok = str(arg).strip().lower()
            if tok.startswith("-"):
                continue
            return tok in _SUBCOMANDOS_GIT_REMOTOS
    return False


def ejecutar_comando_gtm(
    args_comando: list[str],
    directorio_proyecto: Optional[Path | str] = None,
    revoke_after: bool = False,
    runner: Optional[Callable[..., tuple[int, str, str]]] = None,
) -> dict[str, Any]:
    """Ejecuta un comando git/gh autenticado mediante `lanzador.cmd exec -- ...` sin exponer tokens."""
    if not args_comando:
        raise ValueError("Se requiere el comando a ejecutar con GitHub Token Manager.")
    if es_comando_remoto_github(args_comando) and os.environ.get("GUARIDA_MODO_OFFLINE", "").strip() == "1":
        raise ValueError(
            "El Modo Búnker está cerrado (100% offline). Ábrelo temporalmente para operar con GitHub vía GTM."
        )
    ruta = GestorHerramientasBunker.resolver_ruta_ejecutable("github-token-manager")
    if not ruta:
        raise FileNotFoundError("GitHub Token Manager no esta instalado en el bunker.")

    cmd = [str(ruta), "exec"]
    if revoke_after:
        cmd.append("--revoke-after")
    cmd.append("--")
    cmd.extend(str(a) for a in args_comando)

    ejecutar = runner or _ejecutar_proceso_gtm
    cwd = Path(directorio_proyecto).resolve() if directorio_proyecto else Path.cwd()
    rc, out, err = ejecutar(cmd, cwd=cwd, timeout_s=30.0)
    return {
        "ok": rc == 0,
        "codigo": rc,
        "stdout": out,
        "stderr": err,
    }
