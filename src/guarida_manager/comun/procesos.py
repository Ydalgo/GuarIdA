# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helper seguro compartido para ejecutar subprocesos sin shell."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional, Sequence


def ejecutar_comando_seguro(
    args: Sequence[str],
    cwd: Optional[str | Path] = None,
    timeout_s: float = 30.0,
) -> subprocess.CompletedProcess[str]:
    """Ejecuta un comando con `shell=False`, salida UTF-8 y `timeout` acotado."""
    return subprocess.run(
        [str(a) for a in args],
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        shell=False,
    )
