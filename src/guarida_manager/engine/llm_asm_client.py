# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Adaptador opcional para `llm.asm` en Linux x86-64 AVX2/FMA con fallback transparente a llama-server (ADR-017)."""

from __future__ import annotations

import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional


def soporta_avx2_fma_linux() -> bool:
    """Devuelve True solo en Linux x86-64/WSL2 cuando /proc/cpuinfo anuncia avx2 y fma."""
    if platform.system() != "Linux":
        return False
    arch = platform.machine().lower()
    if arch not in ("x86_64", "amd64"):
        return False
    cpuinfo = Path("/proc/cpuinfo")
    if not cpuinfo.is_file():
        return False
    try:
        flags = cpuinfo.read_text(encoding="utf-8", errors="ignore").lower()
        return ("avx2" in flags) and ("fma" in flags)
    except OSError:
        return False


class BackendLlmAsm:
    """Adaptador ligero para ejecutar Qwen3-0.6B Q8_0 (.asmbin) en Linux x86-64 cuando esté disponible."""

    def __init__(
        self,
        binario_path: Optional[Path] = None,
        modelo_asmbin: Optional[Path] = None,
    ) -> None:
        self.binario_path = Path(binario_path) if binario_path else self._resolver_binario()
        self.modelo_asmbin = Path(modelo_asmbin) if modelo_asmbin else None
        self._activo = False

    @staticmethod
    def _resolver_binario() -> Optional[Path]:
        encontrado = shutil.which("llm-asm") or shutil.which("llm.asm")
        return Path(encontrado) if encontrado else None

    def es_viable(self) -> bool:
        """Comprueba si existe entorno Linux AVX2/FMA, binario llm.asm y pesos .asmbin."""
        return bool(
            soporta_avx2_fma_linux()
            and self.binario_path
            and self.binario_path.is_file()
            and self.modelo_asmbin
            and self.modelo_asmbin.is_file()
        )

    def completar_texto(self, prompt: str, max_tokens: int = 256, timeout: float = 15.0) -> dict[str, Any]:
        """Ejecuta una pasada única contra el binario ELF llm.asm si es viable."""
        if not self.es_viable():
            raise RuntimeError(
                "Backend llm.asm no disponible en este entorno (requiere Linux x86-64 AVX2/FMA + binario + .asmbin)."
            )
        proc = subprocess.run(
            [str(self.binario_path), str(self.modelo_asmbin), "-n", str(int(max_tokens)), "-p", prompt],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Error ejecutando llm.asm (code={proc.returncode}): {proc.stderr.strip()}")
        return {
            "backend": "llm.asm",
            "contenido": (proc.stdout or "").strip(),
        }
