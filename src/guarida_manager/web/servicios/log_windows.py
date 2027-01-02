# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Visor de logs categorizados en ventanas independientes (Windows PowerShell) y cola web en vivo."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections import deque
from pathlib import Path
from typing import Any

from guarida_manager import DIRECTORIO_LOGS as LOGS_DIR

MARCA_SESION_V2 = "SESION GUARIDA v2_estricta"

# Allowlist estricta de categorias de log (cero entrada de usuario interpolada en shell).
CATEGORIAS_VENTANA_LOG: dict[str, dict[str, str]] = {
    "descargas": {
        "titulo": "GuarIdA - Logs Descargas",
        "archivo": "guarida.log",
        "patron": r"\[DESCARGA\]|\[DESCARGAS\]|motores\.descargador|downloader",
    },
    "afinamiento": {
        "titulo": "GuarIdA - Logs Afinamiento y Tests",
        "archivo": "guarida.log",
        "patron": r"\[TESTS\]|\[V2\]|\[FASE\]|\[MANTENIMIENTO\]|\[CALIBRACION\]|\[AFINAMIENTO\]|evaluacion_v2|calibracion|motores\.ejecutor",
    },
    "motor": {
        "titulo": "GuarIdA - Logs Motor Interno (llama-server)",
        "archivo": "llama-server.log",
        "patron": "",
    },
    "chat": {
        "titulo": "GuarIdA - Logs Chat (Modelo/Humano)",
        "archivo": "guarida.log",
        "patron": r"\[CHAT\]|\[RAG\]|\[MEMORIA\]|\[CLINICA\]|\[AGENTE\]|turno_chat",
    },
    "errores": {
        "titulo": "GuarIdA - Logs Errores y Avisos",
        "archivo": "guarida.log",
        "patron": r"\[ERROR\]|\[CRITICAL\]|\[WARNING\]|\[PRIVACIDAD\]|\[TUNEL\]|Traceback|EXCEPCI",
    },
}


def _resolver_categoria(categoria: str) -> tuple[str, dict[str, str]]:
    clave = str(categoria or "").strip().lower()
    cfg = CATEGORIAS_VENTANA_LOG.get(clave)
    if cfg is None:
        raise ValueError(
            f"Categoría de log no permitida: '{clave}'. Válidas: {', '.join(CATEGORIAS_VENTANA_LOG)}."
        )
    return clave, cfg


def leer_cola_log(
    categoria: str,
    *,
    max_lineas: int = 120,
    solo_sesion: bool = False,
) -> dict[str, Any]:
    """Lee de forma segura las ultimas lineas filtradas de una categoria de log para el visor web."""
    clave, cfg = _resolver_categoria(categoria)
    limite = max(10, min(500, int(max_lineas or 120)))
    ruta_log: Path = LOGS_DIR / cfg["archivo"]
    if not ruta_log.is_file():
        return {
            "ok": True,
            "categoria": clave,
            "titulo": cfg["titulo"],
            "archivo": str(ruta_log),
            "origen": "vacio",
            "total_lineas": 0,
            "lineas": [],
        }

    cola_bruta: deque[str] = deque(maxlen=4000)
    with ruta_log.open("r", encoding="utf-8", errors="replace") as fh:
        for linea in fh:
            cola_bruta.append(linea.rstrip("\r\n"))

    todas = list(cola_bruta)
    patron = cfg["patron"]
    regex = re.compile(patron, re.IGNORECASE) if patron else None

    idx_sesion = -1
    if cfg["archivo"] == "guarida.log":
        for i in range(len(todas) - 1, -1, -1):
            if MARCA_SESION_V2 in todas[i]:
                idx_sesion = i
                break

    lineas_sesion = todas[idx_sesion:] if idx_sesion >= 0 else todas
    if regex is not None:
        filtradas_sesion = [ln for ln in lineas_sesion if regex.search(ln)]
    else:
        filtradas_sesion = list(lineas_sesion)

    if filtradas_sesion:
        salida = filtradas_sesion[-limite:]
        origen = "sesion_actual" if idx_sesion >= 0 else "recientes"
    elif not solo_sesion:
        if regex is not None:
            filtradas_hist = [ln for ln in todas if regex.search(ln)]
        else:
            filtradas_hist = list(todas)
        salida = filtradas_hist[-min(limite, 40) :]
        origen = "historico_previo" if salida else "vacio"
    else:
        salida = []
        origen = "vacio"

    return {
        "ok": True,
        "categoria": clave,
        "titulo": cfg["titulo"],
        "archivo": str(ruta_log),
        "origen": origen,
        "total_lineas": len(salida),
        "lineas": salida,
    }


def _construir_comando_powershell(titulo: str, ruta_str: str, patron: str, usa_marca_sesion: bool) -> str:
    """Construye un script PowerShell robusto en UTF-8 y ASCII puro para consola independiente."""
    enc_utf8 = (
        "[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false); "
        "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
        "$OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
    )
    cabecera = (
        f"$Host.UI.RawUI.WindowTitle='{titulo}'; "
        f"Write-Host '=== {titulo} (sesion v2 actual; cerrar esta ventana no afecta a GuarIdA) ===' -ForegroundColor Cyan; "
    )
    lectura = (
        f"$lineas = @(Get-Content -LiteralPath '{ruta_str}' -Tail 2500 -Encoding UTF8 -ErrorAction SilentlyContinue); "
    )
    if usa_marca_sesion:
        seleccion_sesion = (
            f"$idx = -1; for ($i = $lineas.Count - 1; $i -ge 0; $i--) {{ if ($lineas[$i] -match '{MARCA_SESION_V2}') {{ $idx = $i; break }} }}; "
            "$sesion = if ($idx -ge 0) { @($lineas[$idx..($lineas.Count - 1)]) } else { @($lineas | Select-Object -Last 120) }; "
        )
    else:
        seleccion_sesion = "$sesion = @($lineas | Select-Object -Last 120); "

    if patron:
        cuerpo = (
            f"$coinc = @($sesion | Where-Object {{ $_ -match '{patron}' }}); "
            "if ($coinc.Count -gt 0) { $coinc | Select-Object -Last 120 | ForEach-Object { Write-Output $_ } } "
            f"else {{ $hist = @($lineas | Where-Object {{ $_ -match '{patron}' }} | Select-Object -Last 25); "
            "if ($hist.Count -gt 0) { Write-Host '--- Sin eventos en esta sesion todavia; mostrando ultimos registros previos ---' -ForegroundColor Yellow; $hist | ForEach-Object { Write-Output $_ } } "
            "else { Write-Host '--- Sin eventos registrados todavia para esta categoria; escuchando en vivo... ---' -ForegroundColor Yellow } }; "
            "Write-Host '--- Escuchando en vivo (puedes cerrar esta ventana sin afectar a GuarIdA) ---' -ForegroundColor DarkGray; "
            f"Get-Content -LiteralPath '{ruta_str}' -Tail 0 -Wait -Encoding UTF8 | Where-Object {{ $_ -match '{patron}' }}"
        )
    else:
        cuerpo = (
            "if ($sesion.Count -gt 0) { $sesion | ForEach-Object { Write-Output $_ } } "
            "else { Write-Host '--- Sin actividad de llama-server todavia; escuchando en vivo... ---' -ForegroundColor Yellow }; "
            "Write-Host '--- Escuchando en vivo (puedes cerrar esta ventana sin afectar a GuarIdA) ---' -ForegroundColor DarkGray; "
            f"Get-Content -LiteralPath '{ruta_str}' -Tail 0 -Wait -Encoding UTF8"
        )
    return enc_utf8 + cabecera + lectura + seleccion_sesion + cuerpo


def abrir_ventana_log(categoria: str) -> dict[str, Any]:
    """Abre una ventana PowerShell independiente mostrando la cola filtrada del log."""
    clave, cfg = _resolver_categoria(categoria)
    if os.name != "nt":
        raise RuntimeError("La apertura de ventanas PowerShell/cmd solo está soportada en Windows.")

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    ruta_log: Path = LOGS_DIR / cfg["archivo"]
    if not ruta_log.exists():
        ruta_log.touch()

    titulo = cfg["titulo"]
    ruta_str = str(ruta_log.resolve()).replace("'", "''")
    patron = cfg["patron"]
    cmd_ps = _construir_comando_powershell(
        titulo=titulo,
        ruta_str=ruta_str,
        patron=patron,
        usa_marca_sesion=(cfg["archivo"] == "guarida.log"),
    )

    ps_exe = shutil.which("powershell.exe") or shutil.which("pwsh.exe") or "powershell.exe"
    creationflags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    kwargs: dict[str, Any] = {
        "creationflags": creationflags,
        "close_fds": True,
    }
    startupinfo_cls = getattr(subprocess, "STARTUPINFO", None)
    startf_show = getattr(subprocess, "STARTF_USESHOWWINDOW", 0)
    if startupinfo_cls is not None and startf_show:
        si = startupinfo_cls()
        si.dwFlags |= startf_show
        si.wShowWindow = 1  # SW_SHOWNORMAL: evita heredar ventana minimizada
        kwargs["startupinfo"] = si

    proc = subprocess.Popen(
        [ps_exe, "-NoLogo", "-NoExit", "-Command", cmd_ps],
        **kwargs,
    )
    return {
        "ok": True,
        "categoria": clave,
        "titulo": titulo,
        "archivo": str(ruta_log),
        "pid": proc.pid,
    }
