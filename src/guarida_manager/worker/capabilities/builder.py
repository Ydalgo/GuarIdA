# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Constructor aislado de capacidades nuevas en sandbox (Etapa 3)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Optional

from guarida_manager.worker.capabilities.registry import CapacidadRegistrada, RegistroCapacidades

_RE_ID_SEGURO = re.compile(r"^[a-zA-Z0-9_\-\.]+$")


class ConstructorCapacidades:
    """Genera codigo de capacidades en un directorio sandbox aislado sin tocar el repo."""

    def __init__(self, sandbox_root: Path, registry: RegistroCapacidades) -> None:
        self.sandbox_root = Path(sandbox_root).resolve()
        self.sandbox_root.mkdir(parents=True, exist_ok=True)
        self.registry = registry

    @staticmethod
    def _validar_segmento(valor: str, campo: str) -> str:
        val = str(valor or "").strip()
        if not val or ".." in val or not _RE_ID_SEGURO.match(val):
            raise ValueError(f"Identificador invalido para {campo}: '{valor}'")
        return val

    def construir_en_sandbox(
        self,
        capability_id: str,
        version: str,
        codigo_python: str,
        *,
        codigo_pruebas: Optional[str] = None,
        metadatos: Optional[dict[str, Any]] = None,
    ) -> CapacidadRegistrada:
        cid = self._validar_segmento(capability_id, "capability_id")
        ver = self._validar_segmento(version, "version")

        dir_cap = (self.sandbox_root / cid / ver).resolve()
        if self.sandbox_root not in dir_cap.parents:
            raise ValueError("Intento de path traversal fuera del sandbox.")
        dir_cap.mkdir(parents=True, exist_ok=True)

        archivo_codigo = dir_cap / "capability.py"
        archivo_codigo.write_text(codigo_python, encoding="utf-8")
        if codigo_pruebas is not None:
            (dir_cap / "test_capability.py").write_text(codigo_pruebas, encoding="utf-8")

        sha = hashlib.sha256(codigo_python.encode("utf-8")).hexdigest()
        return self.registry.registrar(
            capability_id=cid,
            version=ver,
            sha256=sha,
            state="SANDBOXED",
            ruta_codigo=str(archivo_codigo),
            metadatos=metadatos,
        )
