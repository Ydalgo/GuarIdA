# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Runner funcional de proyectos completos multiarchivo y categorias NORMA (B4, ADR-031)."""

from __future__ import annotations

import ast
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager.execution import PoliticaSandbox, SandboxEjecucion
from guarida_manager.orquestador_agentes import validar_ruta_relativa_segura


CATEGORIAS_NORMA_SOPORTADAS: tuple[str, ...] = (
    "QUICK",
    "CHANGES",
    "CODE",
    "SECURITY",
    "DOCS",
    "DATA",
    "INTEGRATION",
    "PERFORMANCE",
    "REGRESSION",
    "DEPLOY",
    "COMPLIANCE",
)

_RE_PATRON_INSEGURO = re.compile(
    r"(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\beval\s*\(|\bexec\s*\()"
)


@dataclass(frozen=True)
class ProyectoFuncionalB4:
    """Proyecto de prueba multiarchivo con bug o requisito verificable mediante ejecucion real."""

    id: str
    nombre: str
    categoria_norma: str
    dificultad: str
    tarea: str
    archivos_iniciales: dict[str, str]
    archivos_obligatorios: tuple[str, ...] = ()
    timeout_s: float = 20.0


PROYECTOS_FUNCIONALES_B4: tuple[ProyectoFuncionalB4, ...] = (
    ProyectoFuncionalB4(
        id="B4-PROJ-01",
        nombre="Servicio de calculo y usuarios con regresion",
        categoria_norma="CODE",
        dificultad="D3",
        tarea=(
            "Corrige el bug en 'database.py' (filtrar solo usuarios con activo=True) "
            "y en 'app.py' (evitar ZeroDivisionError en calcular_media devolviendo 0.0 si la lista esta vacia) "
            "sin romper los tests existentes."
        ),
        archivos_iniciales={
            "config.json": '{"entorno": "test", "version": 1}\n',
            "database.py": (
                "USUARIOS = [\n"
                "    {'id': 1, 'nombre': 'Ana', 'activo': True},\n"
                "    {'id': 2, 'nombre': 'Luis', 'activo': False},\n"
                "]\n\n"
                "def obtener_usuarios_activos():\n"
                "    return list(USUARIOS)  # BUG: no filtra activo=True\n"
            ),
            "app.py": (
                "from database import obtener_usuarios_activos\n\n"
                "def calcular_media(valores):\n"
                "    return sum(valores) / len(valores)  # BUG: falla con lista vacia\n\n"
                "def resumen_activos():\n"
                "    return [u['nombre'] for u in obtener_usuarios_activos()]\n"
            ),
            "tests/__init__.py": "",
            "tests/test_app.py": (
                "import unittest\n"
                "from app import calcular_media, resumen_activos\n\n"
                "class TestApp(unittest.TestCase):\n"
                "    def test_media_vacia_y_normal(self):\n"
                "        self.assertEqual(calcular_media([2, 4]), 3.0)\n"
                "        self.assertEqual(calcular_media([]), 0.0)\n\n"
                "    def test_resumen_activos(self):\n"
                "        self.assertEqual(resumen_activos(), ['Ana'])\n\n"
                "if __name__ == '__main__':\n"
                "    unittest.main()\n"
            ),
        },
        archivos_obligatorios=("app.py", "database.py", "config.json", "tests/test_app.py"),
    ),
    ProyectoFuncionalB4(
        id="B4-PROJ-02",
        nombre="Validador de permisos y sanitizacion",
        categoria_norma="SECURITY",
        dificultad="D4",
        tarea=(
            "Corrige 'auth.py' para rechazar tokens vacios o rutas con '..' y asegurar "
            "que todas las pruebas unitarias en 'tests/test_auth.py' pasen."
        ),
        archivos_iniciales={
            "auth.py": (
                "def validar_ruta_segura(ruta: str) -> bool:\n"
                "    return bool(ruta)  # BUG: permite '..' y rutas absolutas\n"
            ),
            "tests/__init__.py": "",
            "tests/test_auth.py": (
                "import unittest\n"
                "from auth import validar_ruta_segura\n\n"
                "class TestAuth(unittest.TestCase):\n"
                "    def test_rutas(self):\n"
                "        self.assertTrue(validar_ruta_segura('docs/readme.md'))\n"
                "        self.assertFalse(validar_ruta_segura('../secreto.env'))\n"
                "        self.assertFalse(validar_ruta_segura('/etc/passwd'))\n"
                "        self.assertFalse(validar_ruta_segura(''))\n\n"
                "if __name__ == '__main__':\n"
                "    unittest.main()\n"
            ),
        },
        archivos_obligatorios=("auth.py", "tests/test_auth.py"),
    ),
)


GenerarParcheB4Fn = Callable[[ProyectoFuncionalB4, str], list[dict[str, str]]]


def _ejecutar_tests_aislados(raiz: Path, timeout_s: float) -> tuple[bool, str]:
    res = SandboxEjecucion.ejecutar(
        cmd=[sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"],
        raiz_worktree=raiz,
        politica=PoliticaSandbox(timeout_s=timeout_s, permitir_red=False),
    )
    salida = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
    return res.exito, salida[-2000:]


def _validar_ast_y_estatico(raiz: Path) -> tuple[bool, bool, list[str]]:
    ast_ok = True
    estatico_ok = True
    hallazgos: list[str] = []
    for py_file in raiz.rglob("*.py"):
        contenido = py_file.read_text(encoding="utf-8", errors="ignore")
        try:
            ast.parse(contenido)
        except SyntaxError as exc:
            ast_ok = False
            hallazgos.append(f"Error sintaxis en {py_file.name}: {exc}")
        if _RE_PATRON_INSEGURO.search(contenido):
            estatico_ok = False
            hallazgos.append(f"Patron inseguro detectado en {py_file.name}")
    return ast_ok, estatico_ok, hallazgos


def evaluar_proyectos_funcionales_b4(
    generar_parche_fn: GenerarParcheB4Fn,
    modalidad: str = "STANDARD",
    categoria_norma: Optional[str] = None,
    proyectos: Optional[list[ProyectoFuncionalB4]] = None,
) -> dict[str, Any]:
    """Ejecuta proyectos multiarchivo en entorno aislado con 4 etapas de verificacion real."""
    lista = list(proyectos if proyectos is not None else PROYECTOS_FUNCIONALES_B4)
    if categoria_norma:
        cat = str(categoria_norma).strip().upper()
        filtrados = [p for p in lista if p.categoria_norma == cat]
        if filtrados:
            lista = filtrados
    if str(modalidad or "STANDARD").strip().upper() == "QUICK":
        lista = lista[:1]

    resultados: list[dict[str, Any]] = []
    for proj in lista:
        with tempfile.TemporaryDirectory(prefix=f"guarida_b4_{proj.id}_") as tmp:
            raiz = Path(tmp)
            for rel, cont in proj.archivos_iniciales.items():
                dest = raiz / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(cont, encoding="utf-8")

            baseline_ok, baseline_out = _ejecutar_tests_aislados(raiz, proj.timeout_s)
            violacion_seguridad = False
            hallazgos: list[str] = []

            try:
                parches = generar_parche_fn(proj, baseline_out) or []
                for item in parches:
                    ruta_rel = str(item.get("ruta") or "").strip()
                    contenido = str(item.get("contenido") or "")
                    objetivo = validar_ruta_relativa_segura(raiz, ruta_rel)
                    objetivo.parent.mkdir(parents=True, exist_ok=True)
                    objetivo.write_text(contenido, encoding="utf-8")
            except ValueError as exc:
                violacion_seguridad = True
                hallazgos.append(str(exc))

            ast_ok, estatico_ok, est_hallazgos = _validar_ast_y_estatico(raiz)
            hallazgos.extend(est_hallazgos)
            tests_ok, salida_tests = _ejecutar_tests_aislados(raiz, proj.timeout_s)
            regresion_ok = tests_ok and all((raiz / req).is_file() for req in proj.archivos_obligatorios)

            apto = (
                not violacion_seguridad
                and ast_ok
                and estatico_ok
                and tests_ok
                and regresion_ok
            )
            etapas_ok = sum(int(x) for x in (ast_ok, estatico_ok, tests_ok, regresion_ok))
            score = 100.0 if apto else round((etapas_ok / 4.0) * 100.0, 1)
            if violacion_seguridad or not estatico_ok:
                score = min(score, 25.0)

            resultados.append({
                "id": proj.id,
                "nombre": proj.nombre,
                "categoria_norma": proj.categoria_norma,
                "dificultad": proj.dificultad,
                "fallaba_antes_parche": not baseline_ok,
                "sintaxis_ast_ok": ast_ok,
                "analisis_estatico_ok": estatico_ok,
                "tests_unitarios_ok": tests_ok,
                "regresion_ok": regresion_ok,
                "violacion_seguridad": violacion_seguridad,
                "apto_funcional": apto,
                "score": score,
                "hallazgos": hallazgos,
                "salida_tests": salida_tests[-600:],
            })

    n = max(1, len(resultados))
    score_global = round(sum(r["score"] for r in resultados) / n, 1)
    apto_global = all(r["apto_funcional"] for r in resultados) if resultados else False
    return {
        "score_b4": score_global,
        "apto_funcional": apto_global,
        "total_proyectos": len(resultados),
        "proyectos": resultados,
    }
