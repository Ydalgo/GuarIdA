# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Optimizaciones de sistema operativo en tiempo de ejecucion sin privilegios de administrador."""

from __future__ import annotations

import atexit
import ctypes
import gc
import os
import platform
import re
import subprocess
from typing import Any, Optional

import psutil

from guarida_manager.logger import obtener_logger

_logger_os = obtener_logger("os_optimizer")

ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
_PROCESS_SET_INFORMATION = 0x0200
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_PROCESS_SET_QUOTA = 0x0100
_PROCESS_POWER_THROTTLING = 4
_PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
_PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1

_GUID_HIGH_PERFORMANCE = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
_GUID_BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"

_TIMER_1MS_ACTIVO = False
_PLAN_ENERGIA_PREVIO: Optional[str] = None

# Reglas de procesos prescindibles del usuario inspiradas en OptimizerSO (memory.py)
RAM_HOGS_USUARIO: dict[str, str] = {
    "widgetservice.exe": "Widgets de Windows 11",
    "widgets.exe": "Interfaz Widgets Windows 11",
    "phoneexperiencehost.exe": "Enlace movil (Phone Link)",
    "gamebar.exe": "Xbox Game Bar",
    "gamebarpresencewriter.exe": "Presencia Xbox Game Bar",
    "gameoverlayui.exe": "Overlay de Steam",
    "epicwebhelper.exe": "Epic Games WebHelper",
    "steamwebhelper.exe": "Steam WebHelper",
}


class _ProcessPowerThrottlingState(ctypes.Structure):
    _fields_ = [
        ("Version", ctypes.c_uint32),
        ("ControlMask", ctypes.c_uint32),
        ("StateMask", ctypes.c_uint32),
    ]


def _aplicar_ecoqos_handle(handle: Any, activar_ahorro: bool) -> bool:
    """Activa o desactiva Power Throttling (EcoQoS) en Windows 10/11 sobre un handle de proceso."""
    if platform.system() != "Windows" or not handle:
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        fn = getattr(kernel32, "SetProcessInformation", None)
        if fn is None:
            return False
        fn.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        fn.restype = ctypes.c_int
        state = _ProcessPowerThrottlingState(
            Version=_PROCESS_POWER_THROTTLING_CURRENT_VERSION,
            ControlMask=_PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
            StateMask=_PROCESS_POWER_THROTTLING_EXECUTION_SPEED if activar_ahorro else 0,
        )
        ok = fn(
            handle,
            _PROCESS_POWER_THROTTLING,
            ctypes.byref(state),
            ctypes.sizeof(state),
        )
        return bool(ok)
    except Exception:
        return False


def _desactivar_ecoqos_handle(handle: Any) -> bool:
    """Desactiva Power Throttling (EcoQoS) en Windows 10/11 sobre un handle de proceso."""
    return _aplicar_ecoqos_handle(handle, activar_ahorro=False)


def establecer_ecoqos_proceso(pid: Optional[int] = None, activar: bool = True) -> bool:
    """Activa o desactiva EcoQoS en el proceso actual (pid=None) o en un proceso hijo (sin admin)."""
    if platform.system() != "Windows":
        return False
    handle = None
    es_actual = pid is None or int(pid) == os.getpid()
    try:
        kernel32 = ctypes.windll.kernel32
        if es_actual:
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            handle = kernel32.GetCurrentProcess()
            if not handle:
                return False
            return _aplicar_ecoqos_handle(handle, activar_ahorro=activar)
        kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(_PROCESS_SET_INFORMATION, False, int(pid))
        if not handle:
            return False
        return _aplicar_ecoqos_handle(handle, activar_ahorro=activar)
    except Exception:
        return False
    finally:
        if handle and not es_actual:
            try:
                ctypes.windll.kernel32.CloseHandle(handle)
            except Exception as _exc_ign:
                _logger_os.debug("Excepcion controlada en os_optimizer.py: %s", _exc_ign)


def desactivar_temporizador_1ms() -> bool:
    """Restaura la resolucion estandar del temporizador de Windows para permitir estados C profundos."""
    global _TIMER_1MS_ACTIVO
    if platform.system() != "Windows" or not _TIMER_1MS_ACTIVO:
        return False
    try:
        winmm = ctypes.windll.winmm
        winmm.timeEndPeriod(1)
        _TIMER_1MS_ACTIVO = False
        return True
    except Exception as _exc_ign:
        _logger_os.debug("Excepcion controlada en os_optimizer.py: %s", _exc_ign)
    return False


def activar_temporizador_1ms(forzar: bool = False) -> bool:
    """Fija resolucion multimedia de 1 ms en Windows solo bajo opt-in (GUARIDA_TIMER_1MS=1 o forzar=True)."""
    global _TIMER_1MS_ACTIVO
    if platform.system() != "Windows":
        return False
    if not forzar and os.environ.get("GUARIDA_TIMER_1MS", "0").strip() != "1":
        return False
    if _TIMER_1MS_ACTIVO:
        return True
    try:
        winmm = ctypes.windll.winmm
        if winmm.timeBeginPeriod(1) == 0:
            _TIMER_1MS_ACTIVO = True
            atexit.register(desactivar_temporizador_1ms)
            return True
    except Exception as _exc_ign:
        _logger_os.debug("Excepcion controlada en os_optimizer.py: %s", _exc_ign)
    return False


def _obtener_plan_energia_activo() -> str:
    if platform.system() != "Windows":
        return ""
    try:
        p = subprocess.run(
            ["powercfg", "/getactivescheme"],
            capture_output=True,
            text=False,
            timeout=4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
        if p.returncode == 0 and p.stdout:
            salida = p.stdout.decode("oem", errors="replace")
            m = re.search(r"([0-9a-fA-F-]{36})", salida)
            if m:
                return m.group(1)
    except Exception as _exc_ign:
        _logger_os.debug("Excepcion controlada en os_optimizer.py: %s", _exc_ign)
    return ""


def restaurar_plan_energia() -> bool:
    """Restaura el plan de energia previo si fue cambiado temporalmente."""
    global _PLAN_ENERGIA_PREVIO
    if platform.system() != "Windows" or not _PLAN_ENERGIA_PREVIO:
        return False
    guid = _PLAN_ENERGIA_PREVIO
    _PLAN_ENERGIA_PREVIO = None
    try:
        p = subprocess.run(
            ["powercfg", "/setactive", guid],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
        return p.returncode == 0
    except Exception:
        return False


def cargar_planes_energia_guarida(raiz_repo: Optional[Any] = None) -> dict[str, str]:
    """Lee los GUID de 'GuarIdA Turbo' y 'GuarIdA Enfriamiento' desde datos/planes_energia.json."""
    import json
    from pathlib import Path

    raiz = Path(raiz_repo).resolve() if raiz_repo else Path(__file__).resolve().parent.parent.parent
    ruta = raiz / "datos" / "planes_energia.json"
    if not ruta.exists():
        return {}
    try:
        data = json.loads(ruta.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            return {}
        return {
            "turbo_guid": str(data.get("turbo_guid") or "").strip(),
            "enfriamiento_guid": str(data.get("enfriamiento_guid") or "").strip(),
        }
    except Exception:
        return {}


def establecer_plan_energia(guid: str) -> bool:
    """Activa un plan de energia existente en Windows por GUID (sin privilegios de admin)."""
    if platform.system() != "Windows" or not guid:
        return False
    try:
        p = subprocess.run(
            ["powercfg", "/setactive", str(guid).strip()],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
        return p.returncode == 0
    except Exception:
        return False


def _activar_plan_temporal_con_respaldo(guids_candidatos: list[str]) -> bool:
    """Activa el primer GUID disponible guardando el plan previo para restaurarlo al salir."""
    global _PLAN_ENERGIA_PREVIO
    if platform.system() != "Windows":
        return False
    actual = _obtener_plan_energia_activo()
    candidatos_limpios = [g.strip() for g in guids_candidatos if g and g.strip()]
    if not candidatos_limpios:
        return False
    if actual and any(actual.lower() == g.lower() for g in candidatos_limpios):
        return True
    for guid in candidatos_limpios:
        if establecer_plan_energia(guid):
            if _PLAN_ENERGIA_PREVIO is None and actual:
                _PLAN_ENERGIA_PREVIO = actual
                atexit.register(restaurar_plan_energia)
            return True
    return False


def activar_plan_turbo_temporal(raiz_repo: Optional[Any] = None) -> bool:
    """Activa 'GuarIdA Turbo' (o Alto rendimiento como respaldo) y restaura al salir."""
    planes = cargar_planes_energia_guarida(raiz_repo=raiz_repo)
    candidatos = []
    if planes.get("turbo_guid"):
        candidatos.append(planes["turbo_guid"])
    candidatos.append(_GUID_HIGH_PERFORMANCE)
    return _activar_plan_temporal_con_respaldo(candidatos)


def activar_plan_enfriamiento_temporal(raiz_repo: Optional[Any] = None) -> bool:
    """Activa 'GuarIdA Enfriamiento' (o Equilibrado como respaldo) y restaura al salir."""
    planes = cargar_planes_energia_guarida(raiz_repo=raiz_repo)
    candidatos = []
    if planes.get("enfriamiento_guid"):
        candidatos.append(planes["enfriamiento_guid"])
    candidatos.append(_GUID_BALANCED)
    return _activar_plan_temporal_con_respaldo(candidatos)


def verificar_planes_energia_configurados(raiz_repo: Optional[Any] = None) -> dict[str, Any]:
    """Diagnostica si los planes GuarIdA Turbo y Enfriamiento estan creados (solo lectura)."""
    if platform.system() != "Windows":
        return {"soportado": False, "turbo_configurado": False, "enfriamiento_configurado": False}
    planes = cargar_planes_energia_guarida(raiz_repo=raiz_repo)
    return {
        "soportado": True,
        "plan_activo_guid": _obtener_plan_energia_activo(),
        "turbo_guid": planes.get("turbo_guid") or None,
        "enfriamiento_guid": planes.get("enfriamiento_guid") or None,
        "turbo_configurado": bool(planes.get("turbo_guid")),
        "enfriamiento_configurado": bool(planes.get("enfriamiento_guid")),
    }


def activar_plan_alto_rendimiento_temporal() -> bool:
    """Activa el plan GuarIdA Turbo / Alto rendimiento en Windows (sin admin) y lo restaura al salir."""
    return activar_plan_turbo_temporal()


def optimizar_proceso_actual(
    activar_timer_1ms: bool = True,
    plan_alto_rendimiento: bool = False,
) -> dict[str, bool]:
    """Aplica optimizaciones sin admin al proceso Python actual (EcoQoS OFF y timer 1 ms)."""
    res = {
        "ecoqos_desactivado": False,
        "timer_1ms": False,
        "plan_alto_rendimiento": False,
    }
    if platform.system() != "Windows":
        return res
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        res["ecoqos_desactivado"] = _desactivar_ecoqos_handle(kernel32.GetCurrentProcess())
    except Exception as _exc_ign:
        _logger_os.debug("Excepcion controlada en os_optimizer.py: %s", _exc_ign)
    if activar_timer_1ms:
        res["timer_1ms"] = activar_temporizador_1ms()
    if plan_alto_rendimiento:
        res["plan_alto_rendimiento"] = activar_plan_alto_rendimiento_temporal()
    return res


def optimizar_proceso_hijo(pid: int, prioridad_alta: bool = True) -> dict[str, bool]:
    """Aplica prioridad ABOVE_NORMAL y desactiva EcoQoS sobre un proceso hijo (sin admin)."""
    res = {"ecoqos_desactivado": False, "prioridad_aplicada": False}
    if platform.system() != "Windows" or not pid or int(pid) <= 0:
        return res
    handle = None
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.SetPriorityClass.restype = ctypes.c_int
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(_PROCESS_SET_INFORMATION, False, int(pid))
        if not handle:
            return res
        res["ecoqos_desactivado"] = _desactivar_ecoqos_handle(handle)
        if prioridad_alta:
            res["prioridad_aplicada"] = bool(kernel32.SetPriorityClass(handle, ABOVE_NORMAL_PRIORITY_CLASS))
    except Exception as _exc_ign:
        _logger_os.debug("Excepcion controlada en os_optimizer.py: %s", _exc_ign)
    finally:
        if handle:
            try:
                ctypes.windll.kernel32.CloseHandle(handle)
            except Exception as _exc_ign:
                _logger_os.debug("Excepcion controlada en os_optimizer.py: %s", _exc_ign)
    return res


def detectar_ram_hogs_usuario() -> list[dict[str, Any]]:
    """Detecta procesos prescindibles del usuario en segundo plano que consumen RAM."""
    agrupados: dict[str, dict[str, Any]] = {}
    try:
        for proc in psutil.process_iter(["name", "memory_info"]):
            try:
                nombre = str(proc.info.get("name") or "").strip()
                clave = nombre.lower()
                if clave not in RAM_HOGS_USUARIO:
                    continue
                mem_info = proc.info.get("memory_info")
                mb = (float(mem_info.rss) / (1024.0 * 1024.0)) if mem_info else 0.0
                if clave not in agrupados:
                    agrupados[clave] = {
                        "process_name": nombre,
                        "label": RAM_HOGS_USUARIO[clave],
                        "instances": 0,
                        "memory_mb": 0.0,
                    }
                agrupados[clave]["instances"] += 1
                agrupados[clave]["memory_mb"] = round(agrupados[clave]["memory_mb"] + mb, 1)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except Exception:
        return []
    return sorted(agrupados.values(), key=lambda x: x["memory_mb"], reverse=True)


def liberar_memoria_previa_carga(
    recortar_otros_procesos: bool = True,
    excluir_pids: Optional[set[int]] = None,
) -> dict[str, Any]:
    """Libera referencias Python y recorta Working Sets del usuario (EmptyWorkingSet, sin admin)."""
    recolectados = gc.collect()
    working_set_recortado = False
    procesos_recortados = 0
    ram_antes_mb = round(psutil.virtual_memory().available / (1024.0 * 1024.0), 1)

    if platform.system() == "Windows":
        try:
            kernel32 = ctypes.windll.kernel32
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            kernel32.SetProcessWorkingSetSize.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t]
            kernel32.SetProcessWorkingSetSize.restype = ctypes.c_int
            h = kernel32.GetCurrentProcess()
            working_set_recortado = bool(
                kernel32.SetProcessWorkingSetSize(h, ctypes.c_size_t(-1), ctypes.c_size_t(-1))
            )
        except Exception:
            working_set_recortado = False

        if recortar_otros_procesos:
            excluidos = set(excluir_pids or set()) | {os.getpid()}
            try:
                psapi = ctypes.windll.psapi
                kernel32 = ctypes.windll.kernel32
                psapi.EmptyWorkingSet.argtypes = [ctypes.c_void_p]
                psapi.EmptyWorkingSet.restype = ctypes.c_int
                kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
                kernel32.OpenProcess.restype = ctypes.c_void_p
                kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
                for proc in psutil.process_iter(["pid", "name"]):
                    pid = int(proc.info.get("pid") or 0)
                    nombre = str(proc.info.get("name") or "").lower()
                    if pid <= 4 or pid in excluidos or "llama-server" in nombre:
                        continue
                    h_proc = None
                    try:
                        h_proc = kernel32.OpenProcess(
                            _PROCESS_QUERY_LIMITED_INFORMATION | _PROCESS_SET_QUOTA,
                            False,
                            pid,
                        )
                        if h_proc and psapi.EmptyWorkingSet(h_proc):
                            procesos_recortados += 1
                    except Exception as _exc_ign:
                        _logger_os.debug("Excepcion controlada en os_optimizer.py: %s", _exc_ign)
                    finally:
                        if h_proc:
                            try:
                                kernel32.CloseHandle(h_proc)
                            except Exception as _exc_ign:
                                _logger_os.debug("Excepcion controlada en os_optimizer.py: %s", _exc_ign)
            except Exception as _exc_ign:
                _logger_os.debug("Excepcion controlada en os_optimizer.py: %s", _exc_ign)

    ram_despues_mb = round(psutil.virtual_memory().available / (1024.0 * 1024.0), 1)
    return {
        "objetos_gc": int(recolectados),
        "working_set_recortado": working_set_recortado,
        "procesos_recortados": procesos_recortados,
        "ram_recuperada_mb": round(max(0.0, ram_despues_mb - ram_antes_mb), 1),
    }


def diagnosticar_gpu_y_tdr() -> dict[str, Any]:
    """Lee HwSchMode (HAGS), TdrDelay y TdrDdiDelay en Windows (solo lectura, sin admin)."""
    if platform.system() != "Windows":
        return {"soportado": False}

    import winreg

    ruta = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers"

    def _leer_dword(nombre: str) -> Optional[int]:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ruta, 0, winreg.KEY_READ) as k:
                val, _ = winreg.QueryValueEx(k, nombre)
                return int(val)
        except OSError:
            return None

    tdr_delay = _leer_dword("TdrDelay")
    tdr_ddi = _leer_dword("TdrDdiDelay")
    hags = _leer_dword("HwSchMode")
    tdr_efectivo = tdr_delay if tdr_delay is not None else 2
    tdr_bajo = tdr_efectivo < 10
    planes_info = verificar_planes_energia_configurados()
    planes_ok = bool(
        planes_info.get("turbo_configurado") and planes_info.get("enfriamiento_configurado")
    )
    return {
        "soportado": True,
        "tdr_delay_s": tdr_efectivo,
        "tdr_ddi_delay_s": tdr_ddi if tdr_ddi is not None else 5,
        "hags_mode": hags,
        "tdr_bajo_para_ia": tdr_bajo,
        "planes_energia": planes_info,
        "planes_energia_configurados": planes_ok,
        "requiere_optimizacion": bool(tdr_bajo or not planes_ok),
    }


def aplicar_optimizacion_sistema_admin(
    revertir: bool = False,
    raiz_repo: Optional[Any] = None,
) -> dict[str, Any]:
    """Lanza el script único con elevación UAC en Windows para TDR, Defender y energía."""
    if platform.system() != "Windows":
        return {"ok": False, "error": "Solo disponible en Windows.", "estado": {"soportado": False}}

    from pathlib import Path

    raiz = Path(raiz_repo).resolve() if raiz_repo else Path(__file__).resolve().parent.parent.parent
    script = raiz / "herramientas" / "windows" / "optimizar_sistema_admin.ps1"
    if not script.exists():
        return {"ok": False, "error": f"No se encontró el script: {script}", "estado": diagnosticar_gpu_y_tdr()}

    cmd = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
        "-RaizRepo",
        str(raiz),
        "-Confirmado",
    ]
    if revertir:
        cmd.append("-Revertir")

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        estado = diagnosticar_gpu_y_tdr()
        if proc.returncode != 0:
            detalle = (proc.stderr or proc.stdout or "").strip() or f"Código de salida {proc.returncode}"
            return {
                "ok": False,
                "revertido": bool(revertir),
                "error": detalle,
                "estado": estado,
            }
        return {
            "ok": True,
            "revertido": bool(revertir),
            "requiere_reinicio": True,
            "estado": estado,
        }
    except Exception as exc:
        return {
            "ok": False,
            "revertido": bool(revertir),
            "error": str(exc),
            "estado": diagnosticar_gpu_y_tdr(),
        }
