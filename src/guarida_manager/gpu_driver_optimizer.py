# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Diagnostico y optimizacion segura de controladores GPU ya instalados (Windows/Linux).

Reglas de diseno:
- Cero tweaks destructivos (nunca TdrLevel=0, nunca overclock/undervolt automatico).
- Las preferencias por ejecutable (UserGpuPreferences -> GpuPreference=2;) se aplican
  en HKCU sin permisos de administrador y con respaldo reversible en datos/.
- Las variables de entorno del backend (Vulkan/CUDA/ROCm/SYCL) son estrictamente
  documentadas y no pisan overrides explicitos del usuario.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.os_optimizer import diagnosticar_gpu_y_tdr

logger = logging.getLogger("guarida.gpu_driver_optimizer")

_REG_CLASS_DISPLAY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
_REG_USER_GPU_PREFS = r"Software\Microsoft\DirectX\UserGpuPreferences"

_EJECUTABLES_MOTOR_GPU = frozenset(
    {
        "llama-server.exe",
        "llama-bench.exe",
        "llama-cli.exe",
        "llama-mtmd-cli.exe",
        "sd-server.exe",
        "sd-cli.exe",
        "whisper-server.exe",
        "whisper-cli.exe",
    }
)

_URLS_OFICIALES_DRIVERS: dict[str, str] = {
    "intel": "https://www.intel.com/content/www/us/en/download/785597/intel-arc-iris-xe-graphics-windows.html",
    "nvidia": "https://www.nvidia.com/Download/index.aspx",
    "amd": "https://www.amd.com/en/support/download/drivers.html",
}


def _resolver_raiz_proyecto(raiz_repo: Path | str | None = None) -> Path:
    if raiz_repo is not None:
        return Path(raiz_repo).resolve()
    # DIRECTORIO_RAIZ_GUARIDA apunta a <repo>/datos
    return Path(DIRECTORIO_RAIZ_GUARIDA).resolve().parent


def _clasificar_fabricante(provider: str, desc: str) -> str:
    txt = f"{provider} {desc}".lower()
    if "microsoft basic" in txt:
        return "microsoft_basico"
    if "nvidia" in txt or "geforce" in txt or "quadro" in txt or "rtx" in txt:
        return "nvidia"
    if "intel" in txt or "iris" in txt or "uhd graphics" in txt or "arc(" in txt or "arc " in txt:
        return "intel"
    if "amd" in txt or "radeon" in txt or "advanced micro devices" in txt:
        return "amd"
    return "otro"


def _parsear_fecha_driver_windows(raw: str) -> tuple[str | None, int | None]:
    """Convierte fecha del registro Windows (MM-DD-YYYY) a ISO y dias de antiguedad."""
    limpio = str(raw or "").strip()
    m = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$", limpio)
    if not m:
        return None, None
    mes, dia, anio = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        dt = datetime(anio, mes, dia, tzinfo=UTC).date()
    except ValueError:
        return None, None
    hoy = datetime.now(UTC).date()
    dias = (hoy - dt).days
    return dt.isoformat(), max(0, dias) if dias >= 0 else 0


def listar_controladores_gpu_windows() -> list[dict[str, Any]]:
    """Lee controladores de pantalla instalados desde el registro de Windows (sin WMI ni admin)."""
    if platform.system() != "Windows":
        return []
    import winreg

    encontrados: list[dict[str, Any]] = []
    for idx in range(16):
        subclave = f"{_REG_CLASS_DISPLAY}\\{idx:04d}"
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subclave, 0, winreg.KEY_READ) as sk:
                datos: dict[str, str] = {}
                for campo in ("DriverDesc", "ProviderName", "DriverVersion", "DriverDate"):
                    try:
                        val, _ = winreg.QueryValueEx(sk, campo)
                        datos[campo] = str(val).strip()
                    except OSError:
                        datos[campo] = ""
        except OSError:
            continue

        desc = datos.get("DriverDesc") or ""
        if not desc:
            continue
        provider = datos.get("ProviderName") or ""
        fab = _clasificar_fabricante(provider, desc)
        fecha_iso, dias = _parsear_fecha_driver_windows(datos.get("DriverDate") or "")
        desactualizado = bool(dias is not None and dias > 180 and fab != "microsoft_basico")
        encontrados.append(
            {
                "indice_registro": f"{idx:04d}",
                "nombre": desc,
                "fabricante": fab,
                "proveedor": provider,
                "version": datos.get("DriverVersion") or "",
                "fecha_raw": datos.get("DriverDate") or "",
                "fecha_iso": fecha_iso,
                "antiguedad_dias": dias,
                "desactualizado": desactualizado,
                "url_oficial": _URLS_OFICIALES_DRIVERS.get(fab, ""),
            }
        )
    return encontrados


def localizar_ejecutables_motores_gpu(raiz_repo: Path | str | None = None) -> list[Path]:
    """Localiza ejecutables de motores GPU instalados bajo `binarios/` (excluyendo `.rollback_*`)."""
    raiz = _resolver_raiz_proyecto(raiz_repo)
    bin_dir = raiz / "binarios"
    if not bin_dir.is_dir():
        return []
    hallados: list[Path] = []
    for ruta in sorted(bin_dir.rglob("*.exe")):
        if any(parte.startswith(".rollback") for parte in ruta.relative_to(bin_dir).parts):
            continue
        if ruta.name.lower() in _EJECUTABLES_MOTOR_GPU and ruta.is_file():
            hallados.append(ruta.resolve())
    return hallados


def leer_preferencias_gpu_usuario() -> dict[str, str]:
    """Lee las preferencias de GPU por ejecutable en HKCU (sin permisos de admin)."""
    if platform.system() != "Windows":
        return {}
    import winreg

    prefs: dict[str, str] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_USER_GPU_PREFS, 0, winreg.KEY_READ) as key:
            idx = 0
            while True:
                try:
                    nombre, valor, _ = winreg.EnumValue(key, idx)
                    prefs[str(nombre)] = str(valor)
                    idx += 1
                except OSError:
                    break
    except OSError:
        return {}
    return prefs


def _fusionar_gpu_preference_alto_rendimiento(valor_previo: str | None) -> str:
    """Devuelve cadena UserGpuPreferences con `GpuPreference=2;` preservando otras banderas."""
    prev = str(valor_previo or "").strip()
    if not prev:
        return "GpuPreference=2;"
    if re.search(r"GpuPreference=\d+;", prev, flags=re.IGNORECASE):
        return re.sub(r"GpuPreference=\d+;", "GpuPreference=2;", prev, flags=re.IGNORECASE)
    sufijo = "" if prev.endswith(";") else ";"
    return f"{prev}{sufijo}GpuPreference=2;"


def _tiene_gpu_preference_2(valor: str | None) -> bool:
    return bool(re.search(r"(?:^|;)GpuPreference=2;", str(valor or ""), flags=re.IGNORECASE))


def aplicar_preferencia_gpu_alto_rendimiento(
    raiz_repo: Path | str | None = None,
    *,
    revertir: bool = False,
    ejecutables: list[Path | str] | None = None,
) -> dict[str, Any]:
    """Configura `GpuPreference=2;` en HKCU para los motores GPU de GuarIdA (sin admin, 100% reversible)."""
    if platform.system() != "Windows":
        return {"ok": False, "soportado": False, "error": "Solo disponible en Windows."}

    import winreg

    raiz = _resolver_raiz_proyecto(raiz_repo)
    backup_path = raiz / "datos" / "backup_gpu_prefs_usuario.json"

    if revertir:
        if not backup_path.is_file():
            return {"ok": True, "soportado": True, "revertidos": [], "nota": "No había respaldo previo que revertir."}
        try:
            respaldo = json.loads(backup_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return {"ok": False, "soportado": True, "error": f"No se pudo leer respaldo: {exc}"}

        revertidos: list[str] = []
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _REG_USER_GPU_PREFS) as key:
            for ruta_exe, valor_ant in (respaldo.get("valores_previos") or {}).items():
                try:
                    if valor_ant is None:
                        winreg.DeleteValue(key, ruta_exe)
                    else:
                        winreg.SetValueEx(key, ruta_exe, 0, winreg.REG_SZ, str(valor_ant))
                    revertidos.append(ruta_exe)
                except OSError as exc:
                    logger.debug("No se pudo revertir preferencia GPU para %s: %s", ruta_exe, exc)
        return {"ok": True, "soportado": True, "revertido": True, "revertidos": revertidos}

    lista_exes = (
        [Path(e).resolve() for e in ejecutables]
        if ejecutables is not None
        else localizar_ejecutables_motores_gpu(raiz)
    )
    if not lista_exes:
        return {
            "ok": True,
            "soportado": True,
            "aplicados": [],
            "ya_configurados": [],
            "nota": "No se encontraron ejecutables de motor en binarios/.",
        }

    actuales = leer_preferencias_gpu_usuario()
    # Mapa case-insensitive para localizar entradas previas de la misma ruta en Windows
    actuales_low = {k.lower(): (k, v) for k, v in actuales.items()}

    respaldo_existente: dict[str, Any] = {}
    if backup_path.is_file():
        try:
            respaldo_existente = json.loads(backup_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            respaldo_existente = {}
    valores_previos: dict[str, str | None] = dict(respaldo_existente.get("valores_previos") or {})

    aplicados: list[str] = []
    ya_configurados: list[str] = []

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _REG_USER_GPU_PREFS) as key:
        for exe in lista_exes:
            clave_exe = str(exe)
            clave_orig, val_prev = actuales_low.get(clave_exe.lower(), (clave_exe, None))
            if _tiene_gpu_preference_2(val_prev):
                ya_configurados.append(clave_orig)
                continue
            if clave_orig not in valores_previos:
                valores_previos[clave_orig] = val_prev
            nuevo_val = _fusionar_gpu_preference_alto_rendimiento(val_prev)
            winreg.SetValueEx(key, clave_orig, 0, winreg.REG_SZ, nuevo_val)
            aplicados.append(clave_orig)

    if aplicados:
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        backup_path.write_text(
            json.dumps(
                {
                    "fecha_utc": datetime.now(UTC).isoformat(),
                    "valores_previos": valores_previos,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    return {
        "ok": True,
        "soportado": True,
        "aplicados": aplicados,
        "ya_configurados": ya_configurados,
        "ruta_backup": str(backup_path) if backup_path.is_file() else None,
    }


def construir_entorno_gpu_motor(
    backend: str = "vulkan",
    *,
    gpu_index: int | None = None,
    directorio_cache: Path | str | None = None,
    desactivar_f16: bool = False,
    env_base: dict[str, str] | None = None,
) -> dict[str, str]:
    """Construye variables de entorno documentadas para el backend GPU sin pisar overrides del usuario."""
    env = dict(os.environ if env_base is None else env_base)
    bk = str(backend or "vulkan").strip().lower()
    cache_root = (
        Path(directorio_cache)
        if directorio_cache is not None
        else (Path(DIRECTORIO_RAIZ_GUARIDA) / "cache_shaders_gpu")
    )

    if bk == "vulkan":
        if gpu_index is not None and int(gpu_index) >= 0:
            env.setdefault("GGML_VK_VISIBLE_DEVICES", str(int(gpu_index)))
        if desactivar_f16:
            env["GGML_VK_DISABLE_F16"] = "1"
    elif bk == "cuda":
        env.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")
        env.setdefault("CUDA_CACHE_MAXSIZE", "2147483648")
        cuda_cache = cache_root / "cuda"
        try:
            cuda_cache.mkdir(parents=True, exist_ok=True)
            env.setdefault("CUDA_CACHE_PATH", str(cuda_cache))
        except OSError as exc:
            logger.debug("No se pudo crear cache CUDA %s: %s", cuda_cache, exc)
        if gpu_index is not None and int(gpu_index) >= 0:
            env.setdefault("CUDA_VISIBLE_DEVICES", str(int(gpu_index)))
    elif bk in ("rocm", "hip"):
        env.setdefault("GPU_MAX_HEAP_SIZE", "100")
        env.setdefault("GPU_MAX_ALLOC_PERCENT", "100")
        if gpu_index is not None and int(gpu_index) >= 0:
            env.setdefault("ROCR_VISIBLE_DEVICES", str(int(gpu_index)))
    elif bk == "sycl":
        env.setdefault("SYCL_CACHE_PERSISTENT", "1")
        sycl_cache = cache_root / "sycl"
        try:
            sycl_cache.mkdir(parents=True, exist_ok=True)
            env.setdefault("SYCL_CACHE_DIR", str(sycl_cache))
        except OSError as exc:
            logger.debug("No se pudo crear cache SYCL %s: %s", sycl_cache, exc)
    return env


def diagnosticar_controladores_gpu(raiz_repo: Path | str | None = None) -> dict[str, Any]:
    """Genera diagnostico integral de drivers GPU, preferencias por app, TDR/HAGS y recomendaciones."""
    raiz = _resolver_raiz_proyecto(raiz_repo)
    drivers = listar_controladores_gpu_windows()
    exes = localizar_ejecutables_motores_gpu(raiz)
    prefs = leer_preferencias_gpu_usuario()
    prefs_low = {k.lower(): v for k, v in prefs.items()}
    tdr_info = diagnosticar_gpu_y_tdr()

    estado_exes: list[dict[str, Any]] = []
    pendientes_pref: list[str] = []
    for exe in exes:
        ruta_s = str(exe)
        val = prefs_low.get(ruta_s.lower())
        ok_alto = _tiene_gpu_preference_2(val)
        estado_exes.append(
            {
                "nombre": exe.name,
                "ruta": ruta_s,
                "alto_rendimiento_activo": ok_alto,
                "valor_registro": val or "",
            }
        )
        if not ok_alto:
            pendientes_pref.append(ruta_s)

    recomendaciones: list[dict[str, Any]] = []
    fabricantes = {d["fabricante"] for d in drivers}

    if pendientes_pref:
        recomendaciones.append(
            {
                "id": "win_gpu_pref_alto_rendimiento",
                "fabricante": "windows",
                "severidad": "alta",
                "titulo": f"Asignar GPU de Alto Rendimiento a {len(pendientes_pref)} ejecutable(s) de motor",
                "detalle": (
                    "Fija GpuPreference=2 en HKCU para llama-server/llama-bench/sd-server sin permisos de admin. "
                    "Evita topes de frecuencia en segundo plano y selecciona la dGPU en equipos híbridos."
                ),
                "automatizable_sin_admin": True,
                "url_referencia": "",
            }
        )

    for drv in drivers:
        if drv.get("desactualizado"):
            recomendaciones.append(
                {
                    "id": f"driver_antiguo_{drv['fabricante']}_{drv['indice_registro']}",
                    "fabricante": drv["fabricante"],
                    "severidad": "alta",
                    "titulo": f"Controlador {drv['nombre']} con {drv['antiguedad_dias']} días de antigüedad",
                    "detalle": (
                        f"Versión instalada: {drv['version']} ({drv['fecha_iso']}). Actualizar el driver oficial "
                        "suele aportar mejoras importantes en compilador SPIR-V/Vulkan y CUDA para llama.cpp."
                    ),
                    "automatizable_sin_admin": False,
                    "url_referencia": drv.get("url_oficial") or "",
                }
            )

    if "nvidia" in fabricantes:
        recomendaciones.append(
            {
                "id": "nvidia_no_sysmem_fallback",
                "fabricante": "nvidia",
                "severidad": "alta",
                "titulo": "NVIDIA: desactivar CUDA Sysmem Fallback Policy para llama-server.exe",
                "detalle": (
                    "En el Panel de Control de NVIDIA -> Controlar la configuración 3D -> Configuración de programa "
                    "(llama-server.exe): fija 'CUDA - Directiva de reserva de memoria del sistema' = 'Preferir sin reserva "
                    "de memoria del sistema' y 'Modo de control de energía' = 'Preferir rendimiento máximo'. Evita caídas "
                    "silenciosas de ~50 tok/s a 2–3 tok/s por desborde a RAM."
                ),
                "automatizable_sin_admin": False,
                "url_referencia": _URLS_OFICIALES_DRIVERS["nvidia"],
            }
        )

    if "intel" in fabricantes:
        recomendaciones.append(
            {
                "id": "intel_shared_gpu_memory_y_hags",
                "fabricante": "intel",
                "severidad": "media",
                "titulo": "Intel iGPU/Arc: revisar Shared GPU Memory Override y comportamiento de HAGS",
                "detalle": (
                    "En Intel Graphics Software (equipos compatibles), 'Shared GPU Memory Override' permite superar "
                    "el límite del 50% de RAM compartida de Windows. Si sufres errores VK_ERROR_DEVICE_LOST al límite "
                    "de GTT con HAGS activo (HwSchMode=2), prueba a evaluar el equipo con HAGS desactivado."
                ),
                "automatizable_sin_admin": False,
                "url_referencia": _URLS_OFICIALES_DRIVERS["intel"],
            }
        )

    if "amd" in fabricantes:
        recomendaciones.append(
            {
                "id": "amd_uma_y_rebar",
                "fabricante": "amd",
                "severidad": "media",
                "titulo": "AMD Radeon/APU: activar Resizable BAR (SAM) y ampliar UMA Frame Buffer en BIOS",
                "detalle": (
                    "En APUs AMD, ampliar el UMA Frame Buffer en BIOS y mantener Resizable BAR activo mejora la "
                    "asignación contigua de memoria para pesos GGUF y KV cache bajo Vulkan."
                ),
                "automatizable_sin_admin": False,
                "url_referencia": _URLS_OFICIALES_DRIVERS["amd"],
            }
        )

    if tdr_info.get("tdr_bajo_para_ia"):
        recomendaciones.append(
            {
                "id": "tdr_bajo_windows",
                "fabricante": "windows",
                "severidad": "alta",
                "titulo": f"TdrDelay bajo ({tdr_info.get('tdr_delay_s')} s): riesgo de VK_ERROR_DEVICE_LOST",
                "detalle": "Ejecuta la optimización reversible de sistema (admin) para elevar TdrDelay a 30 s sin desactivar TDR.",
                "automatizable_sin_admin": False,
                "url_referencia": "",
            }
        )

    return {
        "soportado": platform.system() == "Windows",
        "controladores": drivers,
        "fabricantes_detectados": sorted(fabricantes),
        "ejecutables_gpu": estado_exes,
        "pendientes_preferencia_alto_rendimiento": len(pendientes_pref),
        "requiere_ajuste_usuario": bool(pendientes_pref),
        "tdr_y_hags": tdr_info,
        "recomendaciones": recomendaciones,
    }
