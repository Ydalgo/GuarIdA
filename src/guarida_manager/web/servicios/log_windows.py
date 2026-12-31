# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Visor de logs categorizados en ventanas independientes (Windows PowerShell/cmd)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from guarida_manager import DIRECTORIO_LOGS as LOGS_DIR

# Allowlist estricta de categorias de log (cero entrada de usuario interpolada en shell).
CATEGORIAS_VENTANA_LOG: dict[str, dict[str, str]] = {
    "descargas": {
        "titulo": "GuarIdA - Logs Descargas",
        "archivo": "guarida.log",
        "patron": r"\[DESCARGA\]",
    },
    "afinamiento": {
        "titulo": "GuarIdA - Logs Afinamiento y Tests",
        "archivo": "guarida.log",
        "patron": r"\[TESTS\]|\[FASE\]|\[MANTENIMIENTO\]",
    },
    "motor": {
        "titulo": "GuarIdA - Logs Motor Interno (llama-server)",
        "archivo": "llama-server.log",
        "patron": "",
    },
    "chat": {
        "titulo": "GuarIdA - Logs Chat (Modelo/Humano)",
        "archivo": "guarida.log",
        "patron": r"\[CHAT\]|\[RAG\]|\[MEMORIA\]",
    },
    "errores": {
        "titulo": "GuarIdA - Logs Errores y Avisos",
        "archivo": "guarida.log",
        "patron": r"\[ERROR\]|\[WARNING\]|\[PRIVACIDAD\]|\[TUNEL\]",
    },
}


def abrir_ventana_log(categoria: str) -> dict[str, Any]:
    """Abre una ventana PowerShell independiente mostrando la cola filtrada del log."""
    clave = str(categoria or "").strip().lower()
    cfg = CATEGORIAS_VENTANA_LOG.get(clave)
    if cfg is None:
        raise ValueError(
            f"Categoría de log no permitida: '{clave}'. Válidas: {', '.join(CATEGORIAS_VENTANA_LOG)}."
        )
    if os.name != "nt":
        raise RuntimeError("La apertura de ventanas PowerShell/cmd solo está soportada en Windows.")

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    ruta_log: Path = LOGS_DIR / cfg["archivo"]
    if not ruta_log.exists():
        ruta_log.touch()

    titulo = cfg["titulo"]
    ruta_str = str(ruta_log.resolve()).replace("'", "''")
    patron = cfg["patron"]
    # Muestra solo desde la ultima sesion v2 (sin arrastrar trazas obsoletas de v1) y sigue en vivo
    filtro_sesion = (
        f"$lineas = Get-Content -LiteralPath '{ruta_str}' -Tail 400 -ErrorAction SilentlyContinue; "
        "$idx = -1; for ($i = $lineas.Count - 1; $i -ge 0; $i--) { if ($lineas[$i] -match 'SESION GUARIDA v2_estricta') { $idx = $i; break } }; "
        "$recientes = if ($idx -ge 0) { $lineas[$idx..($lineas.Count - 1)] } else { $lineas | Select-Object -Last 60 }; "
    )
    if patron:
        cmd_ps = (
            f"$Host.UI.RawUI.WindowTitle='{titulo}'; "
            f"Write-Host '=== {titulo} (solo sesión v2 actual; cerrar esta ventana no afecta a GuarIdA) ===' -ForegroundColor Cyan; "
            f"{filtro_sesion}"
            f"$recientes | Select-String -Pattern '{patron}'; "
            f"Get-Content -LiteralPath '{ruta_str}' -Tail 0 -Wait | Select-String -Pattern '{patron}'"
        )
    else:
        cmd_ps = (
            f"$Host.UI.RawUI.WindowTitle='{titulo}'; "
            f"Write-Host '=== {titulo} (solo sesión v2 actual; cerrar esta ventana no afecta a GuarIdA) ===' -ForegroundColor Cyan; "
            f"{filtro_sesion}"
            f"$recientes; "
            f"Get-Content -LiteralPath '{ruta_str}' -Tail 0 -Wait"
        )

    creationflags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    proc = subprocess.Popen(
        ["powershell.exe", "-NoLogo", "-NoExit", "-Command", cmd_ps],
        creationflags=creationflags,
    )
    return {
        "ok": True,
        "categoria": clave,
        "titulo": titulo,
        "archivo": str(ruta_log),
        "pid": proc.pid,
    }
