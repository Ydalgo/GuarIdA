# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Registro canonico de dependencias Python y extras opcionales de GuarIdA (Fase U1 / IDEA-102).

Permite comprobar e instalar dependencias de forma universal (Windows, Linux, macOS)
usando siempre `sys.executable`, sin rutas fijas de un equipo concreto.

Uso por linea de comandos:
  python -m guarida_manager.comun.dependencias --check
  python -m guarida_manager.comun.dependencias --check --grupo qa
  python -m guarida_manager.comun.dependencias --install --grupo qa
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from typing import Any

APP_VERSION: str = "0.2.11"


@dataclass(frozen=True)
class DependenciaProyecto:
    paquete_pip: str
    modulo_import: str
    version_minima: str
    grupo: str  # core | web | pdf | gui | qa | dev
    obligatoria: bool
    proposito: str
    post_install_cmd: tuple[str, ...] = ()


DEPENDENCIAS_PROYECTO: tuple[DependenciaProyecto, ...] = (
    # Nucleo obligatorio
    DependenciaProyecto(
        paquete_pip="cryptography>=41.0.0",
        modulo_import="cryptography",
        version_minima="41.0.0",
        grupo="core",
        obligatoria=True,
        proposito="Cifrado local, firma y gestion segura de claves",
    ),
    DependenciaProyecto(
        paquete_pip="psutil>=5.9.0",
        modulo_import="psutil",
        version_minima="5.9.0",
        grupo="core",
        obligatoria=True,
        proposito="Deteccion de hardware, memoria, CPU y procesos",
    ),
    # Servidor web opcional (API avanzada)
    DependenciaProyecto(
        paquete_pip="fastapi>=0.115.4",
        modulo_import="fastapi",
        version_minima="0.115.4",
        grupo="web",
        obligatoria=False,
        proposito="API HTTP opcional de alto rendimiento",
    ),
    DependenciaProyecto(
        paquete_pip="uvicorn>=0.32.0",
        modulo_import="uvicorn",
        version_minima="0.32.0",
        grupo="web",
        obligatoria=False,
        proposito="Servidor ASGI opcional para FastAPI",
    ),
    # Informes PDF opcionales
    DependenciaProyecto(
        paquete_pip="reportlab>=4.2.5",
        modulo_import="reportlab",
        version_minima="4.2.5",
        grupo="pdf",
        obligatoria=False,
        proposito="Exportacion de informes PDF",
    ),
    # GUI nativa opcional
    DependenciaProyecto(
        paquete_pip="PyQt6>=6.7.1",
        modulo_import="PyQt6",
        version_minima="6.7.1",
        grupo="gui",
        obligatoria=False,
        proposito="Interfaz de escritorio nativa opcional",
    ),
    # QA / Verificacion visual headless
    DependenciaProyecto(
        paquete_pip="playwright>=1.48.0",
        modulo_import="playwright",
        version_minima="1.48.0",
        grupo="qa",
        obligatoria=False,
        proposito="Verificacion visual headless de la interfaz web y capturas",
        post_install_cmd=("-m", "playwright", "install", "chromium"),
    ),
    # Desarrollo y auditoria
    DependenciaProyecto(
        paquete_pip="ruff>=0.7.0",
        modulo_import="ruff",
        version_minima="0.7.0",
        grupo="dev",
        obligatoria=False,
        proposito="Linter rapido de Python",
    ),
    DependenciaProyecto(
        paquete_pip="mypy>=1.11.0",
        modulo_import="mypy",
        version_minima="1.11.0",
        grupo="dev",
        obligatoria=False,
        proposito="Comprobacion estatica de tipos",
    ),
    DependenciaProyecto(
        paquete_pip="pytest>=7.0.0",
        modulo_import="pytest",
        version_minima="7.0.0",
        grupo="dev",
        obligatoria=False,
        proposito="Ejecutor alternativo de tests",
    ),
    DependenciaProyecto(
        paquete_pip="pip-audit>=2.6.0",
        modulo_import="pip_audit",
        version_minima="2.6.0",
        grupo="dev",
        obligatoria=False,
        proposito="Auditoria de vulnerabilidades y SBOM CycloneDX",
    ),
)


def verificar_dependencia(dep: DependenciaProyecto) -> bool:
    """Devuelve True si el modulo de la dependencia es importable en este interprete."""
    return importlib.util.find_spec(dep.modulo_import) is not None


def verificar_dependencias(grupo: str | None = None) -> dict[str, Any]:
    """Comprueba todas las dependencias (o solo las de un grupo) en el entorno actual."""
    seleccion = [d for d in DEPENDENCIAS_PROYECTO if grupo is None or d.grupo == grupo]
    instaladas: list[dict[str, Any]] = []
    faltantes: list[dict[str, Any]] = []
    for d in seleccion:
        item = asdict(d)
        if verificar_dependencia(d):
            instaladas.append(item)
        else:
            faltantes.append(item)
    return {
        "python": sys.executable,
        "grupo": grupo or "todos",
        "instaladas": instaladas,
        "faltantes": faltantes,
        "core_ok": all(f["grupo"] != "core" for f in faltantes),
    }


def instalar_dependencia(
    dep: DependenciaProyecto,
    auto: bool = False,
) -> tuple[bool, str]:
    """Solicita o ejecuta de forma portable la instalacion de una dependencia faltante."""
    if verificar_dependencia(dep):
        return True, f"'{dep.modulo_import}' ya esta instalado."

    comando_pip = [sys.executable, "-m", "pip", "install", dep.paquete_pip]
    cmd_legible = f"{sys.executable} -m pip install {dep.paquete_pip}"
    if dep.post_install_cmd:
        cmd_legible += f" && {sys.executable} {' '.join(dep.post_install_cmd)}"

    autorizado = auto
    if not autorizado and sys.stdin.isatty():
        try:
            resp = input(
                f"\n[GuarIdA][DEPS] Falta la dependencia '{dep.paquete_pip}' ({dep.proposito}).\n"
                "¿Deseas instalarla ahora? [s/N]: "
            ).strip().lower()
            autorizado = resp in ("s", "si", "y", "yes")
        except (EOFError, KeyboardInterrupt):
            autorizado = False

    if not autorizado:
        return False, f"Falta '{dep.paquete_pip}'. Instalalo con: {cmd_legible}"

    r_pip = subprocess.run(comando_pip, text=True)
    if r_pip.returncode != 0:
        return False, f"Fallo 'pip install {dep.paquete_pip}' (codigo {r_pip.returncode})."

    if dep.post_install_cmd:
        r_post = subprocess.run([sys.executable, *dep.post_install_cmd], text=True)
        if r_post.returncode != 0:
            return (
                False,
                f"'{dep.paquete_pip}' instalado, pero fallo paso posterior (codigo {r_post.returncode}).",
            )

    return True, f"'{dep.paquete_pip}' instalado correctamente."


def asegurar_dependencia(modulo_import: str, auto: bool = False) -> tuple[bool, str]:
    """Localiza una dependencia en el registro canonico y solicita/ejecuta su instalacion si falta."""
    dep = next((d for d in DEPENDENCIAS_PROYECTO if d.modulo_import == modulo_import), None)
    if dep is None:
        return False, f"Dependencia '{modulo_import}' no registrada en comun/dependencias.py."
    return instalar_dependencia(dep, auto=auto)


def main() -> int:
    parser = argparse.ArgumentParser(description="Comprobador universal de dependencias de GuarIdA")
    parser.add_argument("--grupo", default=None, help="Filtrar grupo: core, web, pdf, gui, qa, dev")
    parser.add_argument("--check", action="store_true", help="Comprobar estado (no instala)")
    parser.add_argument("--install", action="store_true", help="Instalar faltantes del grupo")
    parser.add_argument("--yes", action="store_true", help="No pedir confirmacion interactiva")
    parser.add_argument("--json", action="store_true", help="Salida JSON")
    args = parser.parse_args()

    res = verificar_dependencias(grupo=args.grupo)
    if args.install and res["faltantes"]:
        for item in res["faltantes"]:
            dep = next(d for d in DEPENDENCIAS_PROYECTO if d.modulo_import == item["modulo_import"])
            ok, msg = instalar_dependencia(dep, auto=args.yes)
            print(f"[{'OK' if ok else 'OMITIDO'}] {msg}")
        res = verificar_dependencias(grupo=args.grupo)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"Python: {res['python']} (grupo: {res['grupo']})")
        print(f"Instaladas: {len(res['instaladas'])} | Faltantes: {len(res['faltantes'])}")
        for f in res["faltantes"]:
            print(f"  - [{f['grupo']}] {f['paquete_pip']}: {f['proposito']}")

    return 0 if res["core_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
