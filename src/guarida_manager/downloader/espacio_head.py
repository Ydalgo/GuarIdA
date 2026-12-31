# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Verificacion HEAD previa (F2) y reserva acumulada de espacio en cola (F1)."""

from __future__ import annotations

import shutil
import threading
import urllib.request
from pathlib import Path
from typing import Callable, Optional


def consultar_tamano_head(
    url: str,
    *,
    timeout_s: float = 5.0,
    opener: Optional[Callable[..., object]] = None,
) -> Optional[int]:
    """Consulta Content-Length mediante peticion HEAD sin descargar el fichero."""
    url_limpia = str(url or "").strip()
    if not url_limpia.startswith(("http://", "https://")):
        return None
    req = urllib.request.Request(
        url_limpia,
        method="HEAD",
        headers={"User-Agent": "GuarIdA-Downloader/1.0"},
    )
    fn_open = opener or urllib.request.urlopen
    try:
        with fn_open(req, timeout=timeout_s) as resp:  # type: ignore[attr-defined]
            headers = getattr(resp, "headers", None)
            if headers is None:
                return None
            raw = headers.get("Content-Length")
            if raw is None:
                return None
            val = int(str(raw).strip())
            return val if val > 0 else None
    except Exception:
        return None


class ReservaEspacioCola:
    """Control thread-safe de bytes reservados por descargas concurrentes (evita Errno 28)."""

    def __init__(self, margen_seguridad_bytes: int = 256 * 1024 * 1024) -> None:
        self._lock = threading.Lock()
        self._reservas: dict[str, int] = {}
        self.margen_seguridad_bytes = max(0, int(margen_seguridad_bytes))

    def bytes_reservados(self) -> int:
        with self._lock:
            return sum(self._reservas.values())

    def reservar(
        self,
        tarea_id: str,
        tamano_bytes: int,
        directorio_destino: Path,
        *,
        espacio_libre_fn: Optional[Callable[[Path], int]] = None,
    ) -> dict[str, int | bool]:
        """Reserva espacio acumulado; lanza ValueError si no cabe en disco."""
        bytes_req = max(0, int(tamano_bytes))
        destino = Path(directorio_destino)
        if not destino.exists():
            destino = destino.parent if destino.parent.exists() else Path(".")
        libre = (
            int(espacio_libre_fn(destino))
            if espacio_libre_fn is not None
            else int(shutil.disk_usage(destino).free)
        )
        with self._lock:
            actual_otros = sum(v for k, v in self._reservas.items() if k != tarea_id)
            total_necesario = actual_otros + bytes_req + self.margen_seguridad_bytes
            if bytes_req > 0 and total_necesario > libre:
                raise ValueError(
                    f"Espacio insuficiente en '{destino}': requiere "
                    f"{total_necesario / (1024**3):.2f} GiB (incluye cola y margen) "
                    f"y solo hay {libre / (1024**3):.2f} GiB libres."
                )
            self._reservas[tarea_id] = bytes_req
            return {
                "ok": True,
                "reservado_bytes": bytes_req,
                "total_cola_bytes": actual_otros + bytes_req,
                "libre_bytes": libre,
            }

    def liberar(self, tarea_id: str) -> None:
        with self._lock:
            self._reservas.pop(tarea_id, None)
