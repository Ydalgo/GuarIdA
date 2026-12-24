# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helpers compartidos para directorios, escritura atomica JSON/texto y hashes SHA-256."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


def asegurar_dir(ruta: str | Path) -> Path:
    """Crea la carpeta (y padres) si no existe y devuelve su `Path`."""
    p = Path(ruta)
    p.mkdir(parents=True, exist_ok=True)
    return p


def escribir_texto_atomico(ruta: str | Path, contenido: str, encoding: str = "utf-8") -> Path:
    """Escribe texto mediante archivo temporal y `os.replace` atomico."""
    p = Path(ruta)
    asegurar_dir(p.parent)
    tmp = p.with_name(f".{p.name}.tmp")
    tmp.write_text(contenido, encoding=encoding)
    os.replace(tmp, p)
    return p


def escribir_json_atomico(ruta: str | Path, datos: Any, indent: int = 2) -> Path:
    """Serializa y escribe JSON UTF-8 de forma atomica."""
    return escribir_texto_atomico(ruta, json.dumps(datos, indent=indent, ensure_ascii=False))


def leer_json_archivo(ruta: str | Path, defecto: Any = None) -> Any:
    """Lee un archivo JSON devolviendo `defecto` si no existe o esta corrupto."""
    p = Path(ruta)
    if not p.is_file():
        return defecto
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return defecto


def calcular_sha256(ruta: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Calcula el hash SHA-256 hexadecimal en bloques para no saturar RAM."""
    h = hashlib.sha256()
    with Path(ruta).open("rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()
