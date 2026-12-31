# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Evaluador determinista separado para capacidades generadas (AST + SandboxEjecucion)."""

from __future__ import annotations

import ast
import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from guarida_manager.execution.sandbox import PoliticaSandbox, SandboxEjecucion
from guarida_manager.worker.capabilities.registry import CapacidadRegistrada, RegistroCapacidades

_MODULOS_PROHIBIDOS = frozenset(
    {
        "subprocess",
        "socket",
        "urllib",
        "http",
        "ctypes",
        "shutil",
        "requests",
        "ftplib",
        "os",
        "sys",
        "importlib",
        "builtins",
        "pathlib",
        "sqlite3",
        "runpy",
        "multiprocessing",
        "pty",
        "fcntl",
        "signal",
        "webbrowser",
        "io",
    }
)
_LLAMADAS_PROHIBIDAS = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "__import__",
        "system",
        "popen",
        "open",
        "getattr",
        "setattr",
        "delattr",
        "globals",
        "locals",
        "vars",
    }
)
_RUTAS_SENSIBLES = (".env", ".git", "datos/", ".db", ".sqlite", ".key", ".pem")


@dataclass(frozen=True)
class ResultadoEvaluacionCapacidad:
    aprobado: bool
    hallazgos: list[str] = field(default_factory=list)
    sha256_verificado: bool = False
    codigo_salida_sandbox: int = -1
    salida_sandbox: str = ""


class EvaluadorCapacidades:
    """Verifica integridad, seguridad AST y tests en sandbox sin red antes de aprobar."""

    @staticmethod
    def analizar_codigo_ast(codigo: str) -> list[str]:
        hallazgos: list[str] = []
        try:
            arbol = ast.parse(codigo)
        except SyntaxError as exc:
            return [f"Error de sintaxis Python: {exc}"]

        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    raiz = alias.name.split(".")[0]
                    if raiz in _MODULOS_PROHIBIDOS:
                        hallazgos.append(f"Importacion prohibida en capacidad: '{alias.name}'")
            elif isinstance(nodo, ast.ImportFrom):
                raiz = (nodo.module or "").split(".")[0]
                if raiz in _MODULOS_PROHIBIDOS:
                    hallazgos.append(f"Importacion prohibida en capacidad: '{nodo.module}'")
            elif isinstance(nodo, ast.Call):
                nombre_fn = ""
                if isinstance(nodo.func, ast.Name):
                    nombre_fn = nodo.func.id
                elif isinstance(nodo.func, ast.Attribute):
                    nombre_fn = nodo.func.attr
                if nombre_fn in _LLAMADAS_PROHIBIDAS:
                    hallazgos.append(f"Llamada peligrosa prohibida: '{nombre_fn}()'")
            elif isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
                val_low = nodo.value.lower().replace("\\", "/")
                for sens in _RUTAS_SENSIBLES:
                    if sens in val_low:
                        hallazgos.append(f"Acceso a ruta o artefacto prohibido: '{nodo.value}'")
        return hallazgos

    @classmethod
    def evaluar(
        cls,
        cap: CapacidadRegistrada,
        *,
        registry: Optional[RegistroCapacidades] = None,
        actor_evaluador: str = "worker",
    ) -> ResultadoEvaluacionCapacidad:
        ruta = Path(cap.ruta_codigo)
        if not ruta.is_file():
            return ResultadoEvaluacionCapacidad(
                aprobado=False,
                hallazgos=[f"Archivo de capacidad no encontrado: {ruta}"],
            )

        codigo = ruta.read_text(encoding="utf-8")
        sha_actual = hashlib.sha256(codigo.encode("utf-8")).hexdigest()
        if sha_actual != cap.sha256:
            return ResultadoEvaluacionCapacidad(
                aprobado=False,
                hallazgos=["Integridad SHA-256 invalida respecto al registro."],
                sha256_verificado=False,
            )

        hallazgos = cls.analizar_codigo_ast(codigo)
        if hallazgos:
            return ResultadoEvaluacionCapacidad(
                aprobado=False,
                hallazgos=hallazgos,
                sha256_verificado=True,
            )

        test_file = ruta.parent / "test_capability.py"
        if test_file.is_file():
            res = SandboxEjecucion.ejecutar(
                [
                    sys.executable,
                    "-m",
                    "unittest",
                    "discover",
                    "-s",
                    str(ruta.parent),
                    "-p",
                    "test_capability.py",
                    "-v",
                ],
                raiz_worktree=ruta.parent,
                politica=PoliticaSandbox(
                    timeout_s=15.0,
                    max_memoria_mb=512,
                    permitir_red=False,
                    verificar_symlinks=False,
                ),
            )
            salida = (res.stdout or "") + "\n" + (res.stderr or "")
            if not res.exito:
                return ResultadoEvaluacionCapacidad(
                    aprobado=False,
                    hallazgos=[f"Tests en sandbox fallaron (code={res.codigo_salida}): {salida.strip()[:300]}"],
                    sha256_verificado=True,
                    codigo_salida_sandbox=res.codigo_salida,
                    salida_sandbox=salida,
                )
            code = res.codigo_salida
        else:
            return ResultadoEvaluacionCapacidad(
                aprobado=False,
                hallazgos=[
                    "Falta archivo obligatorio de pruebas 'test_capability.py' (politica fail-closed)."
                ],
                sha256_verificado=True,
                codigo_salida_sandbox=-1,
                salida_sandbox="",
            )

        if registry is not None and cap.state == "SANDBOXED":
            registry.transicionar(
                cap.capability_id,
                cap.version,
                "EVALUATED",
                actor=actor_evaluador,
                evaluacion_ok=True,
            )

        return ResultadoEvaluacionCapacidad(
            aprobado=True,
            hallazgos=[],
            sha256_verificado=True,
            codigo_salida_sandbox=code,
            salida_sandbox=salida,
        )
