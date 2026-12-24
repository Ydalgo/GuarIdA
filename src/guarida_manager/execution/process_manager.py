# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Gestion segura de arboles de procesos y limites de recursos (Windows Job / POSIX rlimit)."""

from __future__ import annotations

import os
import platform
import signal
import subprocess
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

from guarida_manager.logger import obtener_logger

_logger_pm = obtener_logger("execution.process_manager")


@dataclass(frozen=True)
class ResultadoProceso:
    codigo_salida: int
    stdout: str
    stderr: str
    duracion_s: float
    expirado_timeout: bool
    arbol_terminado: bool
    backend_procesos: str


def _crear_job_object_windows(max_memoria_mb: int = 1024) -> Optional[int]:
    """Crea un Job Object de Windows con KILL_ON_JOB_CLOSE y JOB_MEMORY cuando kernel32 esta disponible."""
    if platform.system() != "Windows":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        handle = kernel32.CreateJobObjectW(None, None)
        if not handle:
            return None

        # JOBOBJECT_BASIC_LIMIT_INFORMATION + IO_COUNTERS + extended fields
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
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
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

        JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
        mem_bytes = max(64, int(max_memoria_mb)) * 1024 * 1024
        info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = (
            JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_JOB_MEMORY
        )
        info.JobMemoryLimit = mem_bytes

        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            wintypes.LPVOID,
            wintypes.DWORD,
        ]
        kernel32.SetInformationJobObject.restype = wintypes.BOOL
        ok = kernel32.SetInformationJobObject(
            handle,
            9,  # JobObjectExtendedLimitInformation
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            kernel32.CloseHandle(handle)
            return None
        return int(handle)
    except Exception:
        return None


def _asignar_proceso_a_job_windows(job_handle: Optional[int], proc_handle: Any) -> bool:
    if not job_handle or not proc_handle:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
        return bool(kernel32.AssignProcessToJobObject(wintypes.HANDLE(job_handle), wintypes.HANDLE(int(proc_handle))))
    except Exception:
        return False


def _reanudar_proceso_windows(pid: int, proc_handle: Any = None) -> bool:
    """Reanuda los hilos de un proceso creado con CREATE_SUSPENDED via ResumeThread (fallback NtResumeProcess)."""
    if platform.system() != "Windows":
        return True
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        TH32CS_SNAPTHREAD = 0x00000004
        THREAD_SUSPEND_RESUME = 0x0002
        INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value

        class _THREADENTRY32(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ThreadID", wintypes.DWORD),
                ("th32OwnerProcessID", wintypes.DWORD),
                ("tpBasePri", wintypes.LONG),
                ("tpDeltaPri", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
            ]

        kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.Thread32First.argtypes = [wintypes.HANDLE, ctypes.POINTER(_THREADENTRY32)]
        kernel32.Thread32First.restype = wintypes.BOOL
        kernel32.Thread32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(_THREADENTRY32)]
        kernel32.Thread32Next.restype = wintypes.BOOL
        kernel32.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenThread.restype = wintypes.HANDLE
        kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
        kernel32.ResumeThread.restype = wintypes.DWORD
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
        if snap and snap != INVALID_HANDLE_VALUE:
            reanudados = 0
            try:
                te = _THREADENTRY32()
                te.dwSize = ctypes.sizeof(_THREADENTRY32)
                if kernel32.Thread32First(snap, ctypes.byref(te)):
                    while True:
                        if int(te.th32OwnerProcessID) == int(pid):
                            hth = kernel32.OpenThread(THREAD_SUSPEND_RESUME, False, te.th32ThreadID)
                            if hth:
                                try:
                                    if kernel32.ResumeThread(hth) != 0xFFFFFFFF:
                                        reanudados += 1
                                finally:
                                    kernel32.CloseHandle(hth)
                        if not kernel32.Thread32Next(snap, ctypes.byref(te)):
                            break
            finally:
                kernel32.CloseHandle(snap)
            if reanudados > 0:
                return True
    except Exception as _exc_ign:
        _logger_pm.debug("Excepcion controlada en execution/process_manager.py: %s", _exc_ign)

    if proc_handle:
        try:
            import ctypes
            from ctypes import wintypes

            ntdll = ctypes.windll.ntdll
            ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
            ntdll.NtResumeProcess.restype = ctypes.c_long
            return ntdll.NtResumeProcess(wintypes.HANDLE(int(proc_handle))) == 0
        except Exception as _exc_ign:
            _logger_pm.debug("Excepcion controlada en execution/process_manager.py: %s", _exc_ign)
    return False


def _cerrar_job_windows(job_handle: Optional[int], terminar: bool = True) -> bool:
    if not job_handle:
        return False
    terminado = False
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        if terminar:
            kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
            kernel32.TerminateJobObject.restype = wintypes.BOOL
            terminado = bool(kernel32.TerminateJobObject(wintypes.HANDLE(job_handle), 1))
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle(wintypes.HANDLE(job_handle))
    except Exception as _exc_ign:
        _logger_pm.debug("Excepcion controlada en execution/process_manager.py: %s", _exc_ign)
    return terminado


def terminar_arbol_procesos(pid: int, job_handle: Optional[int] = None) -> bool:
    """Termina el proceso y todos sus descendientes de forma multiplataforma."""
    if platform.system() == "Windows":
        cerrado_job = _cerrar_job_windows(job_handle, terminar=True) if job_handle else False
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(int(pid))],
                capture_output=True,
                text=True,
                timeout=5.0,
                check=False,
            )
            return True
        except Exception:
            return cerrado_job
    try:
        os.killpg(os.getpgid(int(pid)), signal.SIGKILL)
        return True
    except Exception:
        try:
            os.kill(int(pid), signal.SIGKILL)
            return True
        except Exception:
            return False


def _construir_preexec_posix(max_memoria_mb: int, timeout_s: float) -> Optional[Callable[[], None]]:
    if platform.system() == "Windows":
        return None
    try:
        import resource
    except ImportError:
        return None

    mem_bytes = max(64, int(max_memoria_mb)) * 1024 * 1024
    cpu_secs = max(5, int(timeout_s) + 2)

    def _aplicar_limites() -> None:
        try:
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_secs, cpu_secs))
        except Exception as _exc_ign:
            _logger_pm.debug("Excepcion controlada en execution/process_manager.py: %s", _exc_ign)
        try:
            resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
        except Exception as _exc_ign:
            _logger_pm.debug("Excepcion controlada en execution/process_manager.py: %s", _exc_ign)

    return _aplicar_limites


def ejecutar_con_limites(
    cmd: list[str],
    cwd: str,
    env: dict[str, str],
    timeout_s: float = 45.0,
    max_memoria_mb: int = 1024,
) -> ResultadoProceso:
    """Ejecuta un comando con aislamiento de grupo/Job y limpieza total de descendientes."""
    inicio = time.monotonic()
    es_win = platform.system() == "Windows"
    job_handle = _crear_job_object_windows(max_memoria_mb=max_memoria_mb) if es_win else None
    creationflags = 0
    usar_suspended = False
    if es_win:
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if job_handle:
            creationflags |= 0x00000004  # CREATE_SUSPENDED
            usar_suspended = True

    kwargs: dict[str, Any] = {
        "cwd": cwd,
        "env": env,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
    }
    if es_win:
        kwargs["creationflags"] = creationflags
    else:
        kwargs["start_new_session"] = True
        preexec = _construir_preexec_posix(max_memoria_mb=max_memoria_mb, timeout_s=timeout_s)
        if preexec is not None:
            kwargs["preexec_fn"] = preexec

    proc = subprocess.Popen(cmd, **kwargs)
    asignado_job = _asignar_proceso_a_job_windows(job_handle, getattr(proc, "_handle", None)) if es_win else False
    if es_win and usar_suspended:
        if not _reanudar_proceso_windows(proc.pid, getattr(proc, "_handle", None)):
            terminar_arbol_procesos(proc.pid, job_handle=job_handle)
            raise RuntimeError("No se pudo reanudar el proceso suspendido tras asignarlo al Job Object.")
    backend = (
        "windows_job_object"
        if (es_win and asignado_job)
        else ("windows_process_group" if es_win else "posix_rlimit_pgroup")
    )

    expirado = False
    arbol_terminado = False
    stdout = ""
    stderr = ""
    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
        codigo = int(proc.returncode or 0)
    except subprocess.TimeoutExpired:
        expirado = True
        arbol_terminado = terminar_arbol_procesos(proc.pid, job_handle=job_handle)
        try:
            stdout_rem, stderr_rem = proc.communicate(timeout=2.0)
            stdout = stdout_rem or ""
            stderr = stderr_rem or ""
        except Exception as _exc_ign:
            _logger_pm.debug("Excepcion controlada en execution/process_manager.py: %s", _exc_ign)
        codigo = -1
        stderr = (stderr + f"\n[Sandbox] Tiempo maximo superado ({timeout_s:.1f}s); arbol de procesos terminado.").strip()
    finally:
        if es_win and job_handle:
            # Asegura limpieza de cualquier hijo residual tras finalizar el padre
            terminado_fin = _cerrar_job_windows(job_handle, terminar=True)
            arbol_terminado = arbol_terminado or terminado_fin

    return ResultadoProceso(
        codigo_salida=codigo,
        stdout=stdout or "",
        stderr=stderr or "",
        duracion_s=round(time.monotonic() - inicio, 3),
        expirado_timeout=expirado,
        arbol_terminado=arbol_terminado,
        backend_procesos=backend,
    )
