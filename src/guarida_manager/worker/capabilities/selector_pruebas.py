# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Selector determinista de pruebas por categorias segun archivos modificados (NORMA / unittest)."""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class PlanPruebasSelectivas:
    archivos_analizados: list[str]
    categorias: list[str]
    patrones_unittest: list[str]
    validar_docs: bool
    comandos_unittest: list[list[str]]

    def a_dict(self) -> dict[str, object]:
        return asdict(self)


class SelectorPruebas:
    """Mapea rutas modificadas a categorias de prueba y patrones de unittest en GuarIdA."""

    @staticmethod
    def _normalizar(rutas: Iterable[str]) -> list[str]:
        res: list[str] = []
        for r in rutas:
            norm = str(r or "").replace("\\", "/").strip().lstrip("./")
            if norm and norm not in res:
                res.append(norm)
        return res

    @classmethod
    def seleccionar(
        cls,
        archivos_modificados: Iterable[str],
        python_exe: str | None = None,
    ) -> PlanPruebasSelectivas:
        """Determina categorias y suites de prueba minimas segun los archivos cambiados."""
        rutas = cls._normalizar(archivos_modificados)
        categorias: set[str] = set()
        patrones: list[str] = []
        validar_docs = False

        def _anadir_patron(patron: str) -> None:
            if patron not in patrones:
                patrones.append(patron)

        if rutas:
            categorias.add("CHANGES")

        for ruta in rutas:
            low = ruta.lower()
            if low.startswith("docs/") or low in ("readme.md", "agents.md", "contributing.md", "licensing.md"):
                categorias.add("DOCS")
                validar_docs = True
                continue

            if any(
                seg in low
                for seg in (
                    "src/guarida_manager/security/",
                    "src/guarida_manager/servicios/autoridad.py",
                    "src/guarida_manager/execution/",
                    "src/guarida_manager/acciones_so.py",
                )
            ):
                categorias.update({"CODE", "SECURITY", "INTEGRATION"})
                for p in (
                    "test_security_critical.py",
                    "test_rce_and_tester.py",
                    "test_acciones_so.py",
                    "test_execution_sandbox.py",
                    "test_servicios_bca_s.py",
                ):
                    _anadir_patron(p)
                continue

            if "src/guarida_manager/web/" in low:
                categorias.update({"CODE", "INTEGRATION", "WEB"})
                for p in ("test_web.py", "test_services_and_cli.py"):
                    _anadir_patron(p)
                continue

            if "src/guarida_manager/worker/" in low:
                categorias.update({"CODE", "INTEGRATION"})
                for p in ("test_worker_etapa1.py", "test_services_and_cli.py"):
                    _anadir_patron(p)
                continue

            if "src/guarida_manager/tuning/" in low or "src/guarida_manager/calibracion/" in low:
                categorias.update({"CODE", "QUICK", "TUNING"})
                for p in ("test_tuning.py", "test_cam.py"):
                    _anadir_patron(p)
                continue

            if "src/guarida_manager/mcp/" in low or "src/guarida_manager/cli.py" in low:
                categorias.update({"CODE", "INTEGRATION"})
                for p in ("test_mcp.py", "test_services_and_cli.py", "test_worker_etapa1.py"):
                    _anadir_patron(p)
                continue

            if "src/guarida_manager/busqueda_web.py" in low:
                categorias.update({"CODE", "RESEARCH"})
                _anadir_patron("test_web.py")
                continue

            if low.startswith("src/guarida_manager/"):
                categorias.update({"QUICK", "CODE"})
                stem = Path(low).stem
                if stem:
                    _anadir_patron(f"test_{stem}.py")
                _anadir_patron("test_services_and_cli.py")
                continue

            if low.startswith("tests/") and low.endswith(".py"):
                categorias.add("QUICK")
                _anadir_patron(Path(low).name)

        if not patrones and any(r.startswith("src/") or r.startswith("tests/") for r in rutas):
            categorias.add("REGRESSION")
            _anadir_patron("test_*.py")

        exe = python_exe or sys.executable
        comandos = [
            [exe, "-m", "unittest", "discover", "-s", "tests", "-p", patron, "-v"]
            for patron in patrones
        ]
        return PlanPruebasSelectivas(
            archivos_analizados=rutas,
            categorias=sorted(categorias),
            patrones_unittest=patrones,
            validar_docs=validar_docs,
            comandos_unittest=comandos,
        )
