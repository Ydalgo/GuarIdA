# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Gestor de limpieza segura de archivos temporales, descargas .part huerfanas y logs antiguos."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any


_EXTENSIONES_PROTEGIDAS = frozenset({".db", ".sqlite", ".sqlite3", ".gguf", ".safetensors", ".key", ".pem", ".json"})
_SUBCARPETAS_TEMPORALES = ("descargas", "tmp", "sandbox", "worktrees_tmp")


def _es_ruta_segura_en_base(ruta: Path, base: Path) -> bool:
    """Verifica que la ruta resuelta permanece estrictamente dentro de `base` y no es symlink externo."""
    try:
        if ruta.is_symlink():
            return False
        resuelta = ruta.resolve()
        base_res = base.resolve()
        return resuelta.is_relative_to(base_res) and resuelta != base_res
    except OSError:
        return False


def escanear_temporales_seguros(
    directorio_datos: str | Path,
    edad_minima_horas: float = 24.0,
    incluir_logs: bool = False,
) -> dict[str, Any]:
    """Escanea archivos temporales eliminables de forma segura sin tocar BDs, modelos ni descargas activas."""
    base = Path(directorio_datos)
    if not base.exists():
        return {
            "ok": True,
            "directorio_datos": str(base),
            "elementos": [],
            "total_archivos": 0,
            "bytes_recuperables": 0,
            "mb_recuperables": 0.0,
        }

    ahora = time.time()
    umbral_s = max(0.0, float(edad_minima_horas)) * 3600.0
    umbral_logs_s = max(umbral_s, 7.0 * 24.0 * 3600.0)
    elementos: list[dict[str, Any]] = []

    def _agregar_archivo(p: Path, categoria: str, min_edad_s: float) -> None:
        if not p.is_file() or not _es_ruta_segura_en_base(p, base):
            return
        try:
            st = p.stat()
        except OSError:
            return
        if (ahora - st.st_mtime) < min_edad_s:
            return
        elementos.append(
            {
                "ruta": str(p),
                "relativa": str(p.relative_to(base)).replace("\\", "/"),
                "categoria": categoria,
                "bytes": int(st.st_size),
                "edad_horas": round((ahora - st.st_mtime) / 3600.0, 1),
            }
        )

    # 1. Descargas parciales (.part / .tmp) en models/ y raiz de datos/
    for carpeta_cand in (base, base / "models", base / "modelos"):
        if carpeta_cand.is_dir():
            for patron in ("*.part", "*.tmp"):
                for p in carpeta_cand.glob(patron):
                    _agregar_archivo(p, "descarga_parcial", umbral_s)

    # 2. Subcarpetas temporales conocidas
    for sub in _SUBCARPETAS_TEMPORALES:
        sub_dir = base / sub
        if sub_dir.is_dir() and _es_ruta_segura_en_base(sub_dir, base):
            for p in sub_dir.rglob("*"):
                if p.is_file() and p.suffix.lower() not in _EXTENSIONES_PROTEGIDAS:
                    _agregar_archivo(p, f"temporal_{sub}", umbral_s)

    # 3. Logs antiguos (opt-in)
    if incluir_logs:
        logs_dir = base / "logs"
        if logs_dir.is_dir() and _es_ruta_segura_en_base(logs_dir, base):
            for p in logs_dir.glob("*.log*"):
                _agregar_archivo(p, "log_antiguo", umbral_logs_s)

    total_bytes = sum(int(e["bytes"]) for e in elementos)
    return {
        "ok": True,
        "directorio_datos": str(base),
        "elementos": elementos,
        "total_archivos": len(elementos),
        "bytes_recuperables": total_bytes,
        "mb_recuperables": round(total_bytes / (1024 * 1024), 3),
    }


def limpiar_temporales_seguros(
    directorio_datos: str | Path,
    edad_minima_horas: float = 24.0,
    incluir_logs: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Ejecuta la limpieza segura (o vista previa con dry_run=True) de archivos temporales verificados."""
    escaneo = escanear_temporales_seguros(
        directorio_datos=directorio_datos,
        edad_minima_horas=edad_minima_horas,
        incluir_logs=incluir_logs,
    )
    if dry_run:
        return {**escaneo, "dry_run": True, "eliminados": 0, "bytes_liberados": 0, "mb_liberados": 0.0, "errores": []}

    base = Path(directorio_datos)
    eliminados = 0
    bytes_liberados = 0
    errores: list[str] = []

    for item in escaneo["elementos"]:
        ruta = Path(item["ruta"])
        if not _es_ruta_segura_en_base(ruta, base):
            continue
        try:
            ruta.unlink(missing_ok=True)
            eliminados += 1
            bytes_liberados += int(item["bytes"])
        except OSError as exc:
            errores.append(f"{item['relativa']}: {exc}")

    # Limpiar subdirectorios vacios dentro de las carpetas temporales
    for sub in _SUBCARPETAS_TEMPORALES:
        sub_dir = base / sub
        if sub_dir.is_dir() and _es_ruta_segura_en_base(sub_dir, base):
            for child in sorted(sub_dir.rglob("*"), reverse=True):
                if child.is_dir() and not any(child.iterdir()):
                    try:
                        shutil.rmtree(child, ignore_errors=True)
                    except OSError:
                        pass

    return {
        "ok": len(errores) == 0,
        "dry_run": False,
        "directorio_datos": str(base),
        "eliminados": eliminados,
        "bytes_liberados": bytes_liberados,
        "mb_liberados": round(bytes_liberados / (1024 * 1024), 3),
        "errores": errores,
    }
