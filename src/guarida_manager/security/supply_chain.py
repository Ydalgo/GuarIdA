# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Generador determinista de SBOM CycloneDX desde paquetes pineados y manifiestos (ADR-050)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from guarida_manager.comun.dependencias import APP_VERSION
from guarida_manager.downloader.manifest import MANIFIESTO_HERRAMIENTAS
from guarida_manager.downloader.packages import GestorPaquetesPython


def generar_sbom_cyclonedx(*, version_proyecto: str = APP_VERSION) -> dict[str, Any]:
    """Genera un SBOM CycloneDX 1.5 JSON con dependencias Python y binarios externos."""
    componentes: list[dict[str, Any]] = []

    for grupo, specs in GestorPaquetesPython.PAQUETES_PINNED.items():
        for spec in specs:
            nombre = spec.split("==")[0].split(">=")[0].strip()
            componentes.append(
                {
                    "type": "library",
                    "name": nombre,
                    "version": spec,
                    "scope": "optional",
                    "group": grupo,
                    "purl": f"pkg:pypi/{nombre}",
                }
            )

    for tid, entrada in MANIFIESTO_HERRAMIENTAS.items():
        comp: dict[str, Any] = {
            "type": "application",
            "name": tid,
            "version": entrada.version,
        }
        hashes: list[dict[str, str]] = []
        if entrada.sha256_win_x64:
            hashes.append({"alg": "SHA-256", "content": entrada.sha256_win_x64})
        if entrada.sha256_linux_x64:
            hashes.append({"alg": "SHA-256", "content": entrada.sha256_linux_x64})
        if hashes:
            comp["hashes"] = hashes
        componentes.append(comp)

    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "component": {"type": "application", "name": "GuarIdA", "version": version_proyecto},
        },
        "components": componentes,
    }
