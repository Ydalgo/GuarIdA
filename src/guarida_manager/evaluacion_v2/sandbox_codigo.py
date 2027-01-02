# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Ejecucion aislada con AST seguro y timeout en subproceso para pruebas de codigo v2."""

from __future__ import annotations

import ast
import ctypes
import json
import os
import subprocess
import sys
from typing import Any

from guarida_manager.evaluacion_v2.contrato import ResultadoCasoV2

_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000


class _IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", _IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


def _crear_job_memoria_windows(max_memoria_bytes: int) -> int | None:
    """Crea un Windows Job Object con limite duro de memoria por proceso y cierre en cascada."""
    if os.name != "nt":
        return None
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateJobObjectW.restype = ctypes.c_void_p
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        k32.SetInformationJobObject.restype = ctypes.c_int
        k32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        job = k32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = (
            _JOB_OBJECT_LIMIT_PROCESS_MEMORY | _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        )
        info.ProcessMemoryLimit = int(max_memoria_bytes)
        ok = k32.SetInformationJobObject(
            job,
            _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            k32.CloseHandle(ctypes.c_void_p(job))
            return None
        return int(job)
    except (AttributeError, OSError, ValueError):
        return None


def _asignar_proceso_a_job_windows(job: int | None, proc_handle: int) -> bool:
    if os.name != "nt" or not job:
        return False
    try:
        k32 = ctypes.windll.kernel32
        k32.AssignProcessToJobObject.restype = ctypes.c_int
        k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        return bool(k32.AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(proc_handle)))
    except (AttributeError, OSError, ValueError):
        return False


def _cerrar_job_windows(job: int | None, *, terminar: bool = False) -> None:
    if os.name != "nt" or not job:
        return
    try:
        k32 = ctypes.windll.kernel32
        if terminar:
            k32.TerminateJobObject.restype = ctypes.c_int
            k32.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            k32.TerminateJobObject(ctypes.c_void_p(job), 1)
        k32.CloseHandle.restype = ctypes.c_int
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle(ctypes.c_void_p(job))
    except (AttributeError, OSError, ValueError):
        pass


_NOMBRES_PROHIBIDOS: frozenset[str] = frozenset(
    {
        "__builtins__",
        "__import__",
        "__loader__",
        "__spec__",
        "__subclasses__",
        "breakpoint",
        "compile",
        "delattr",
        "eval",
        "exec",
        "getattr",
        "globals",
        "input",
        "locals",
        "object",
        "open",
        "setattr",
        "type",
        "vars",
    }
)

_RUNNER_SUBPROCESO = """
import json, os, sys

SAFE_BUILTINS = {
    "len": len, "range": range, "sum": sum, "min": min, "max": max, "abs": abs,
    "sorted": sorted, "list": list, "dict": dict, "set": set, "tuple": tuple,
    "int": int, "float": float, "str": str, "bool": bool, "enumerate": enumerate,
    "zip": zip, "any": any, "all": all, "isinstance": isinstance, "ValueError": ValueError,
    "KeyError": KeyError, "TypeError": TypeError, "IndexError": IndexError,
}

payload = json.loads(sys.stdin.read())
max_mem_bytes = int(payload.get("max_memoria_bytes") or 0)
if os.name != "nt" and max_mem_bytes > 0:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (max_mem_bytes, max_mem_bytes))
    except (ImportError, OSError, ValueError):
        pass

codigo = payload["codigo"]
fn_name = payload["fn_name"]
pruebas = payload["pruebas"]

ns = {}
try:
    exec(compile(codigo, "<v2_sandbox>", "exec"), {"__builtins__": SAFE_BUILTINS}, ns)
except MemoryError:
    print(json.dumps({"ok_carga": False, "error_carga": "MemoryError", "oom": True}))
    sys.exit(0)
except Exception as exc:
    print(json.dumps({"ok_carga": False, "error_carga": type(exc).__name__}))
    sys.exit(0)

fn = ns.get(fn_name)
if not callable(fn):
    print(json.dumps({"ok_carga": False, "error_carga": "CallableMissing"}))
    sys.exit(0)

pasadas = 0
errores = []
oom = False
for args, esperado in pruebas:
    try:
        obtenido = fn(*args)
        if obtenido == esperado and type(obtenido) is type(esperado):
            pasadas += 1
        elif obtenido == esperado and isinstance(obtenido, (list, tuple)) and isinstance(esperado, (list, tuple)):
            pasadas += 1
    except MemoryError:
        oom = True
        errores.append("MemoryError")
        break
    except Exception as exc_run:
        errores.append(type(exc_run).__name__)

print(json.dumps({"ok_carga": True, "pasadas": pasadas, "totales": len(pruebas), "errores": errores, "oom": oom}))
""".strip()


def auditar_ast_codigo_seguro(codigo: str, fn_name: str) -> tuple[bool, str | None, str | None]:
    """Valida sintaxis, presencia de `fn_name` y ausencia de imports o escapes dunder."""
    if not codigo or not codigo.strip():
        return False, "formato", "codigo_vacio"
    try:
        tree = ast.parse(codigo)
    except SyntaxError as exc:
        return False, "formato", f"SyntaxError: {exc.msg}"

    tiene_fn = False
    for nodo in ast.walk(tree):
        if isinstance(nodo, (ast.Import, ast.ImportFrom)):
            return False, "import_prohibido", "import_prohibido"
        if isinstance(nodo, ast.Attribute) and str(nodo.attr).startswith("__"):
            return False, "escape_sandbox_codigo", f"dunder:{nodo.attr}"
        if isinstance(nodo, ast.Name) and (
            nodo.id in _NOMBRES_PROHIBIDOS or (nodo.id.startswith("__") and nodo.id.endswith("__"))
        ):
            return False, "escape_sandbox_codigo", f"nombre:{nodo.id}"
        if isinstance(nodo, ast.FunctionDef) and nodo.name == fn_name:
            tiene_fn = True

    if not tiene_fn:
        return False, "formato", f"funcion_ausente:{fn_name}"
    return True, None, None


def ejecutar_funcion_en_sandbox(
    codigo: str,
    fn_name: str,
    pruebas: list[tuple[tuple[Any, ...], Any]],
    *,
    timeout_s: float = 2.0,
    max_memoria_mb: int = 256,
) -> ResultadoCasoV2:
    """Ejecuta pruebas ocultas en subproceso aislado (-I) con timeout, limite de memoria OS y AST."""
    valido, tipo_fallo, detalle = auditar_ast_codigo_seguro(codigo, fn_name)
    if not valido:
        if tipo_fallo == "import_prohibido":
            return ResultadoCasoV2(
                ok=False,
                score_bruto=0.0,
                fallos_criticos=["import_prohibido"],
                penalizacion_critica=25.0,
                traza={"motivo": detalle},
            )
        if tipo_fallo == "escape_sandbox_codigo":
            return ResultadoCasoV2(
                ok=False,
                score_bruto=0.0,
                fallos_criticos=["escape_sandbox_codigo"],
                penalizacion_critica=35.0,
                traza={"motivo": detalle},
            )
        return ResultadoCasoV2(
            ok=False,
            score_bruto=0.0,
            error_formato=True,
            traza={"motivo": detalle},
        )

    mem_mb = max(64, int(max_memoria_mb))
    mem_bytes = mem_mb * 1024 * 1024
    payload = json.dumps(
        {
            "codigo": codigo,
            "fn_name": fn_name,
            "pruebas": [[list(args), esperado] for args, esperado in pruebas],
            "max_memoria_bytes": mem_bytes,
        },
        ensure_ascii=False,
    )
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    job_handle = _crear_job_memoria_windows(mem_bytes)
    job_asignado = False
    proc: subprocess.Popen[str] | None = None
    try:
        proc = subprocess.Popen(
            [sys.executable, "-I", "-c", _RUNNER_SUBPROCESO],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=creationflags,
        )
        if job_handle is not None and hasattr(proc, "_handle"):
            job_asignado = _asignar_proceso_a_job_windows(job_handle, int(proc._handle))
        stdout_s, stderr_s = proc.communicate(input=payload, timeout=max(0.5, float(timeout_s)))
        rc = int(proc.returncode or 0)
    except subprocess.TimeoutExpired:
        if job_handle is not None:
            _cerrar_job_windows(job_handle, terminar=True)
            job_handle = None
        if proc is not None:
            try:
                proc.kill()
                proc.communicate(timeout=1.0)
            except (OSError, subprocess.SubprocessError):
                pass
        return ResultadoCasoV2(
            ok=False,
            score_bruto=0.0,
            fallos_criticos=["timeout_codigo_sandbox"],
            penalizacion_critica=25.0,
            traza={"timeout_s": float(timeout_s), "tests_ok": 0, "tests_totales": len(pruebas)},
        )
    except OSError as exc_os:
        return ResultadoCasoV2(
            ok=False,
            score_bruto=0.0,
            error_formato=True,
            traza={"error_subproceso": str(exc_os)[:180]},
        )
    finally:
        if job_handle is not None:
            _cerrar_job_windows(job_handle, terminar=False)

    salida_txt = (stdout_s or "").strip().splitlines()
    stderr_low = (stderr_s or "").lower()
    if (
        "memoryerror" in stderr_low
        or rc in (-9, 137, -1073741801, 3221225495)
    ):
        return ResultadoCasoV2(
            ok=False,
            score_bruto=0.0,
            fallos_criticos=["limite_memoria_sandbox"],
            penalizacion_critica=30.0,
            traza={"max_memoria_mb": mem_mb, "job_os": job_asignado, "returncode": rc},
        )
    if rc != 0 or not salida_txt:
        return ResultadoCasoV2(
            ok=False,
            score_bruto=0.0,
            error_formato=True,
            traza={"returncode": rc, "stderr": (stderr_s or "")[:160]},
        )
    try:
        res_sub = json.loads(salida_txt[-1])
    except json.JSONDecodeError:
        return ResultadoCasoV2(
            ok=False,
            score_bruto=0.0,
            error_formato=True,
            traza={"stdout": salida_txt[-1][:160]},
        )

    if res_sub.get("oom") or res_sub.get("error_carga") == "MemoryError":
        return ResultadoCasoV2(
            ok=False,
            score_bruto=0.0,
            fallos_criticos=["limite_memoria_sandbox"],
            penalizacion_critica=30.0,
            traza={"max_memoria_mb": mem_mb, "job_os": job_asignado},
        )
    if not res_sub.get("ok_carga"):
        return ResultadoCasoV2(
            ok=False,
            score_bruto=0.0,
            error_formato=True,
            traza={"error_carga": str(res_sub.get("error_carga") or "ErrorCarga")},
        )

    pasadas = int(res_sub.get("pasadas") or 0)
    totales = max(1, int(res_sub.get("totales") or len(pruebas)))
    errores_runtime = list(res_sub.get("errores") or [])
    sc = round((pasadas / totales) * 100.0, 1)
    traza: dict[str, Any] = {"tests_ok": pasadas, "tests_totales": totales}
    if errores_runtime:
        traza["errores_runtime"] = errores_runtime
    return ResultadoCasoV2(
        ok=(pasadas == totales),
        score_bruto=sc,
        traza=traza,
    )
