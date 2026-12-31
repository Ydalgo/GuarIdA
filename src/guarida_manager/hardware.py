# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import psutil

from guarida_manager import DIRECTORIO_BINARIOS_CPU, DIRECTORIO_BINARIOS_GPU
from guarida_manager import hardware_detectors as hwd
from guarida_manager.logger import obtener_logger

_logger_hw = obtener_logger("hardware")


@dataclass(frozen=True)
class DispositivoGPU:
    identificador: str
    nombre: str
    memoria_mb: float
    memoria_gb: float
    backend: str
    tipo: str = "Desconocida"              # "Integrada / APU", "Dedicada", "Software"
    vram_dedicada_gb: float = 0.0          # VRAM fisica en la placa (e.g. 128 MB en APU, 12 GB en dedicada)
    memoria_compartida_gb: float = 0.0     # Memoria compartida asignada por el SO (WDDM GTT / Linux DRM)
    limite_seguro_gb: float = 0.0          # Margen seguro de uso (80-85% del heap)
    limite_extremo_gb: float = 0.0         # Limite maximo forzable al extremo (RAM - reserva SO)


@dataclass(frozen=True)
class InformacionHardware:
    modelo_cpu: str
    nucleos_fisicos: int
    nucleos_logicos: int
    ram_total_bytes: int
    ram_total_gb: float
    gpus: tuple[DispositivoGPU, ...]
    nombre_gpu_principal: str
    tiene_aceleracion_gpu: bool
    gtt_disponible_gb: float
    hash_hardware: str
    memoria_extrema_forzable_gb: float = 0.0    # Memoria maxima que se puede forzar para inferencia
    tipo_gpu_principal: str = "CPU"
    reserva_sistema_gb: float = 0.0             # Reserva minima vital para que el SO no sufra OOM
    extensiones_isa_cpu: tuple[str, ...] = ()   # Extensiones SIMD detectadas (T2)

    @property
    def ram_libre_gb(self) -> float:
        """RAM disponible real en GB (leida al vuelo sin coste de subproceso)."""
        try:
            return round(psutil.virtual_memory().available / (1024**3), 2)
        except Exception:
            return max(0.0, round(self.ram_total_gb - self.reserva_sistema_gb, 2))


def obtener_modelo_cpu() -> str:
    sistema = platform.system()

    if sistema == "Windows":
        try:
            import winreg

            clave_registro = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            )
            valor_cpu, _ = winreg.QueryValueEx(clave_registro, "ProcessorNameString")
            winreg.CloseKey(clave_registro)
            if valor_cpu and str(valor_cpu).strip():
                return str(valor_cpu).strip()
        except Exception as _exc_ign:
            _logger_hw.debug("Excepcion controlada en hardware.py: %s", _exc_ign)

    elif sistema == "Linux":
        ruta_cpuinfo = Path("/proc/cpuinfo")
        if ruta_cpuinfo.exists():
            try:
                with open(ruta_cpuinfo, "r", encoding="utf-8") as archivo:
                    for linea in archivo:
                        if "model name" in linea:
                            return linea.split(":", 1)[1].strip()
            except Exception as _exc_ign:
                _logger_hw.debug("Excepcion controlada en hardware.py: %s", _exc_ign)

    elif sistema == "Darwin":
        try:
            resultado = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                check=True,
            )
            if resultado.stdout.strip():
                return resultado.stdout.strip()
        except Exception as _exc_ign:
            _logger_hw.debug("Excepcion controlada en hardware.py: %s", _exc_ign)

    return platform.processor().strip() or platform.machine().strip() or "CPU Desconocida"


def obtener_nucleos_cpu() -> tuple[int, int]:
    nucleos_fisicos = psutil.cpu_count(logical=False) or 1
    nucleos_logicos = psutil.cpu_count(logical=True) or nucleos_fisicos
    return nucleos_fisicos, nucleos_logicos


def obtener_memoria_ram_total() -> int:
    return int(psutil.virtual_memory().total)


def convertir_cadena_memoria_a_megabytes(cantidad_texto: str, unidad_texto: str) -> float:
    cantidad = float(cantidad_texto)
    unidad = unidad_texto.upper()

    if unidad in ("GB", "GIB"):
        return round(cantidad * 1024.0, 2)
    elif unidad in ("MB", "MIB"):
        return round(cantidad, 2)
    elif unidad in ("KB", "KIB"):
        return round(cantidad / 1024.0, 2)
    return round(cantidad, 2)


def clasificar_tipo_gpu(nombre: str, vram_dedicada_gb: float) -> tuple[str, bool]:
    """Determina si la GPU es una integrada/APU o dedicada segun nombre y VRAM."""
    nombre_lower = nombre.lower()
    pistas_integrada = (
        "intel",
        "iris",
        "uhd",
        "hd graphics",
        "radeon graphics",
        "vega",
        "apu",
        "680m",
        "780m",
        "890m",
        "microsoft basic render",
    )
    es_integrada = any(p in nombre_lower for p in pistas_integrada) or vram_dedicada_gb < 1.0
    tipo = "Integrada / APU" if es_integrada else "Dedicada"
    return tipo, es_integrada


def calcular_limites_memoria_gpu(
    vram_dedicada_gb: float,
    memoria_compartida_gb: float,
    ram_total_gb: float,
    es_integrada: bool,
    sistema: Optional[str] = None,
) -> tuple[float, float, float]:
    """Calcula (limite_seguro_gb, limite_extremo_gb, reserva_so_gb).

    El 'limite_extremo_gb' cuantifica cuanta memoria se puede forzar al subsistema
    grafico / GTT al maximo sin provocar un colapso del sistema operativo por OOM.
    """
    if sistema is None:
        sistema = platform.system()

    if sistema == "Windows":
        reserva_so_gb = 3.5
    elif sistema == "Darwin":
        reserva_so_gb = 2.5
    else:
        reserva_so_gb = 1.8

    if es_integrada:
        # En APU / iGPU la memoria real reside en el espacio GTT / RAM compartida
        limite_seguro_gb = round(max(vram_dedicada_gb, memoria_compartida_gb * 0.85), 2)
        # Limite extremo: Forzar toda la RAM disponible menos la reserva minima vital del SO
        limite_extremo_gb = round(max(memoria_compartida_gb, ram_total_gb - reserva_so_gb), 2)
    else:
        # En GPUs dedicadas:
        # Limite seguro: 85% de la VRAM dedicada pura
        limite_seguro_gb = round(max(0.0, vram_dedicada_gb * 0.85), 2)
        # Limite extremo en VRAM fisica: VRAM total menos 0.5 GB para framebuffer del escritorio
        limite_extremo_gb = round(max(0.0, vram_dedicada_gb - 0.5), 2)

    return limite_seguro_gb, limite_extremo_gb, reserva_so_gb


def detectar_soporte_vulkan() -> bool:
    """Verifica si la libreria o entorno Vulkan esta presente en el sistema."""
    if shutil.which("vulkaninfo"):
        return True
    try:
        import ctypes

        sistema = platform.system()
        if sistema == "Windows":
            ctypes.cdll.LoadLibrary("vulkan-1.dll")
            return True
        elif sistema == "Linux":
            ctypes.cdll.LoadLibrary("libvulkan.so.1")
            return True
    except Exception as _exc_ign:
        _logger_hw.debug("Excepcion controlada en hardware.py: %s", _exc_ign)
    return False


def detectar_soporte_cuda() -> bool:
    """Verifica si NVIDIA CUDA esta disponible."""
    if shutil.which("nvidia-smi"):
        return True
    try:
        import ctypes

        sistema = platform.system()
        if sistema == "Windows":
            ctypes.cdll.LoadLibrary("nvcuda.dll")
            return True
        elif sistema == "Linux":
            ctypes.cdll.LoadLibrary("libcuda.so.1")
            return True
    except Exception as _exc_ign:
        _logger_hw.debug("Excepcion controlada en hardware.py: %s", _exc_ign)
    return False


def detectar_gpus_dxgi_windows(ram_total_gb: float) -> list[DispositivoGPU]:
    """Detecta adaptadores graficos nativos en Windows mediante DXGI."""
    return hwd.detectar_gpus_dxgi_windows(
        ram_total_gb=ram_total_gb,
        detectar_soporte_vulkan_fn=detectar_soporte_vulkan,
        detectar_soporte_cuda_fn=detectar_soporte_cuda,
        calcular_limites_memoria_gpu_fn=calcular_limites_memoria_gpu,
        clasificar_tipo_gpu_fn=clasificar_tipo_gpu,
        dispositivo_gpu_cls=DispositivoGPU,
    )


def detectar_gpus_linux(ram_total_gb: float) -> list[DispositivoGPU]:
    """Detecta GPUs en Linux mediante nvidia-smi y los subsistemas DRM/GTT."""
    return hwd.detectar_gpus_linux(
        ram_total_gb=ram_total_gb,
        detectar_soporte_vulkan_fn=detectar_soporte_vulkan,
        calcular_limites_memoria_gpu_fn=calcular_limites_memoria_gpu,
        clasificar_tipo_gpu_fn=clasificar_tipo_gpu,
        dispositivo_gpu_cls=DispositivoGPU,
    )


def detectar_gpus_macos(ram_total_gb: float) -> list[DispositivoGPU]:
    """Detecta GPU Apple Silicon o discreta en macOS."""
    return hwd.detectar_gpus_macos(
        ram_total_gb=ram_total_gb,
        calcular_limites_memoria_gpu_fn=calcular_limites_memoria_gpu,
        dispositivo_gpu_cls=DispositivoGPU,
    )


def parsear_dispositivos_llama(
    salida_texto: str, ram_total_gb: Optional[float] = None
) -> list[DispositivoGPU]:
    """Parsea la salida del comando --list-devices de llama.cpp."""
    if ram_total_gb is None:
        ram_total_gb = round(obtener_memoria_ram_total() / (1024**3), 2)
    return hwd.parsear_dispositivos_llama(
        salida_texto=salida_texto,
        ram_total_gb=ram_total_gb,
        convertir_cadena_memoria_fn=convertir_cadena_memoria_a_megabytes,
        clasificar_tipo_gpu_fn=clasificar_tipo_gpu,
        calcular_limites_memoria_gpu_fn=calcular_limites_memoria_gpu,
        dispositivo_gpu_cls=DispositivoGPU,
    )


def resolver_ruta_binario_llama(ruta_solicitada: Optional[Path | str] = None) -> Optional[Path]:
    return hwd.resolver_ruta_binario_llama(ruta_solicitada)


def ejecutar_listado_dispositivos_llama(ruta_binario: Path) -> str:
    return hwd.ejecutar_listado_dispositivos_llama(ruta_binario)


def detectar_dispositivos_gpu(
    ruta_binario_llama: Optional[Path | str] = None,
    ram_total_gb: Optional[float] = None,
) -> tuple[DispositivoGPU, ...]:
    """Detecta GPUs disponibles mediante binarios llama.cpp o deteccion nativa del SO."""
    if ram_total_gb is None:
        ram_total_gb = round(obtener_memoria_ram_total() / (1024**3), 2)

    # 1. Intentar con llama-server si el binario ya existe
    binario_resuelto = resolver_ruta_binario_llama(ruta_binario_llama)
    if binario_resuelto:
        try:
            salida_texto = ejecutar_listado_dispositivos_llama(binario_resuelto)
            dispositivos_llama = parsear_dispositivos_llama(salida_texto, ram_total_gb=ram_total_gb)
            if dispositivos_llama:
                return tuple(dispositivos_llama)
        except Exception as _exc_ign:
            _logger_hw.debug("Excepcion controlada en hardware.py: %s", _exc_ign)

    # 2. Deteccion nativa multiplataforma (Windows DXGI, Linux DRM/CUDA, macOS Metal)
    sistema = platform.system()
    gpus_nativas: list[DispositivoGPU] = []
    if sistema == "Windows":
        gpus_nativas = detectar_gpus_dxgi_windows(ram_total_gb)
    elif sistema == "Linux":
        gpus_nativas = detectar_gpus_linux(ram_total_gb)
    elif sistema == "Darwin":
        gpus_nativas = detectar_gpus_macos(ram_total_gb)

    return tuple(gpus_nativas)


def calcular_hash_hardware(
    modelo_cpu: str,
    ram_total_bytes: int,
    nombre_gpu: str,
) -> str:
    huella_cruda = f"{modelo_cpu.strip()}|{ram_total_bytes}|{nombre_gpu.strip()}"
    return hashlib.sha256(huella_cruda.encode("utf-8")).hexdigest()


_HW_CACHE_VALOR: Optional[InformacionHardware] = None
_HW_CACHE_TS: float = 0.0
_HW_CACHE_CLAVE: str = ""


def obtener_informacion_hardware(
    ruta_binario_llama: Optional[Path | str] = None,
    *,
    forzar: bool = False,
) -> InformacionHardware:
    global _HW_CACHE_VALOR, _HW_CACHE_TS, _HW_CACHE_CLAVE
    import time as _time

    clave = str(ruta_binario_llama or "")
    ahora = _time.monotonic()
    if (
        not forzar
        and _HW_CACHE_VALOR is not None
        and _HW_CACHE_CLAVE == clave
        and (ahora - _HW_CACHE_TS) < 120.0
    ):
        return _HW_CACHE_VALOR

    modelo_cpu = obtener_modelo_cpu()
    nucleos_fisicos, nucleos_logicos = obtener_nucleos_cpu()
    ram_total_bytes = obtener_memoria_ram_total()
    ram_total_gb = round(ram_total_bytes / (1024**3), 2)

    gpus_detectadas = detectar_dispositivos_gpu(ruta_binario_llama, ram_total_gb=ram_total_gb)
    tiene_aceleracion = len(gpus_detectadas) > 0

    sistema = platform.system()
    reserva_so_gb = 3.5 if sistema == "Windows" else (2.5 if sistema == "Darwin" else 1.8)

    if tiene_aceleracion:
        gpu_principal = gpus_detectadas[0]
        nombre_gpu_principal = gpu_principal.nombre
        tipo_gpu_principal = gpu_principal.tipo
        gtt_disponible_gb = (
            gpu_principal.memoria_compartida_gb
            if gpu_principal.memoria_compartida_gb > 0
            else gpu_principal.memoria_gb
        )
        memoria_extrema = gpu_principal.limite_extremo_gb
    else:
        nombre_gpu_principal = "CPU"
        tipo_gpu_principal = "CPU"
        gtt_disponible_gb = 0.0
        memoria_extrema = max(0.0, round(ram_total_gb - reserva_so_gb, 2))

    hash_hardware = calcular_hash_hardware(
        modelo_cpu=modelo_cpu,
        ram_total_bytes=ram_total_bytes,
        nombre_gpu=nombre_gpu_principal,
    )

    info = InformacionHardware(
        modelo_cpu=modelo_cpu,
        nucleos_fisicos=nucleos_fisicos,
        nucleos_logicos=nucleos_logicos,
        ram_total_bytes=ram_total_bytes,
        ram_total_gb=ram_total_gb,
        gpus=gpus_detectadas,
        nombre_gpu_principal=nombre_gpu_principal,
        tiene_aceleracion_gpu=tiene_aceleracion,
        gtt_disponible_gb=gtt_disponible_gb,
        hash_hardware=hash_hardware,
        memoria_extrema_forzable_gb=memoria_extrema,
        tipo_gpu_principal=tipo_gpu_principal,
        reserva_sistema_gb=reserva_so_gb,
        extensiones_isa_cpu=hwd.detectar_extensiones_isa_cpu(),
    )
    _HW_CACHE_VALOR = info
    _HW_CACHE_TS = _time.monotonic()
    _HW_CACHE_CLAVE = clave
    return info


def recomendar_motores_por_hardware(
    hw: InformacionHardware,
    sistema: Optional[str] = None,
) -> dict[str, object]:
    """Selecciona el motor de inferencia mas optimo y alternativas segun el hardware detectado."""
    sys_name = str(sistema or platform.system()).strip()
    gpu_low = str(hw.nombre_gpu_principal or "").lower()
    tipo_low = str(hw.tipo_gpu_principal or "").lower()
    backends = {str(g.backend or "").lower() for g in (hw.gpus or ())}

    if sys_name == "Darwin" or "apple" in gpu_low or "metal" in backends:
        perfil = "apple_silicon"
        principal = {
            "id": "mlx",
            "nombre": "MLX / llama.cpp (Metal)",
            "backend": "Metal",
            "formato_optimo": "MLX / Safetensors / GGUF",
            "motivo": "Aprovecha la memoria unificada de Apple Silicon con maximo ancho de banda.",
        }
        alternativas = ["llama.cpp (Metal)", "ik_llama.cpp"]
        nota_moe = "En Apple Silicon, MLX y llama.cpp Metal ejecutan MoE (minicpm5_moe, Qwen4) sin copiar entre RAM y VRAM."
    elif "nvidia" in gpu_low or "cuda" in backends:
        perfil = "nvidia_cuda"
        principal = {
            "id": "vllm_sglang",
            "nombre": "vLLM / SGLang (Safetensors) · llama.cpp (CUDA)",
            "backend": "CUDA",
            "formato_optimo": "Safetensors / EXL2 / GGUF",
            "motivo": "vLLM/SGLang dan soporte dia 0 a arquitecturas nuevas (minicpm5_moe) y tool calling; ExLlamaV2/llama.cpp destacan en VRAM monousuario.",
        }
        alternativas = ["llama.cpp (CUDA)", "ExLlamaV2 (EXL2)", "KTransformers (MoE >100B)"]
        nota_moe = "Usa vLLM/SGLang para Safetensors nativo o llama.cpp CUDA para GGUF; reserva KTransformers para MoE gigantes."
    elif ("amd" in gpu_low or "radeon" in gpu_low) and "dedicada" in tipo_low:
        perfil = "amd_rocm"
        principal = {
            "id": "llama_cpp_rocm",
            "nombre": "llama.cpp (ROCm / Vulkan)",
            "backend": "ROCm / Vulkan",
            "formato_optimo": "GGUF / Safetensors (vLLM ROCm)",
            "motivo": "Mejor compatibilidad en escritorio con Radeon dedicadas; vLLM ROCm en Linux para concurrencia.",
        }
        alternativas = ["vLLM (ROCm)", "ik_llama.cpp"]
        nota_moe = "llama.cpp ROCm/Vulkan ofrece menor friccion en Windows/Linux con GGUF."
    elif hw.tiene_aceleracion_gpu and ("intel" in gpu_low or "iris" in gpu_low or "arc" in gpu_low or "uhd" in gpu_low):
        perfil = "intel_igpu"
        principal = {
            "id": "llama_cpp_vulkan",
            "nombre": "llama.cpp (Vulkan · ultima release)",
            "backend": "Vulkan",
            "formato_optimo": "GGUF (Q4_K_M / Q5_K_M)",
            "motivo": "Mejor prefill (pp) en iGPU Intel sin dependencias oneAPI; actualizar a ultima release soporta minicpm5_moe.",
        }
        alternativas = ["llama.cpp (SYCL/oneAPI)", "OpenVINO (CPU+iGPU+NPU)", "ik_llama.cpp (CPU/RAM MoE)"]
        nota_moe = "En memoria compartida Intel, prioriza llama.cpp Vulkan para prefill rapido y ik_llama.cpp si el MoE supera el heap iGPU."
    elif hw.tiene_aceleracion_gpu:
        perfil = "amd_igpu"
        principal = {
            "id": "llama_cpp_vulkan",
            "nombre": "llama.cpp (Vulkan · ultima release)",
            "backend": "Vulkan",
            "formato_optimo": "GGUF",
            "motivo": "Aceleracion grafica portable sobre memoria compartida.",
        }
        alternativas = ["ik_llama.cpp", "llama.cpp (CPU)"]
        nota_moe = "Vulkan acelera la ingesta de contexto RAG; si hay cuello en memoria compartida, prueba CPU/ik_llama.cpp."
    else:
        perfil = "cpu_puro"
        principal = {
            "id": "ik_llama_cpp",
            "nombre": "ik_llama.cpp / llama.cpp (CPU AVX2/AVX-512)",
            "backend": "CPU",
            "formato_optimo": "GGUF (Q4_K_M / IQ4_KSS)",
            "motivo": "Sin GPU acelerada, ik_llama.cpp y llama.cpp CPU optimizan hilos y cuantizaciones bajas para MoE en RAM.",
        }
        alternativas = ["llama.cpp (CPU)", "OpenVINO (CPU)"]
        nota_moe = "Usa modelos MoE de pocos parametros activos (2.5B-3B) con cuantizacion Q4_K_M o IQ4_KSS."

    return {
        "perfil_hardware": perfil,
        "motor_principal": principal,
        "motores_alternativos": alternativas,
        "recomendacion_moe": nota_moe,
    }


if __name__ == "__main__":
    hardware = obtener_informacion_hardware()
    print("=== GUARIDA: DETECTOR DE HARDWARE Y LIMITES DE MEMORIA ===")
    print(f"Modelo CPU:                  {hardware.modelo_cpu}")
    print(f"Nucleos Fisicos / Logicos:   {hardware.nucleos_fisicos} / {hardware.nucleos_logicos}")
    print(f"RAM Total del Sistema:       {hardware.ram_total_gb} GB ({hardware.ram_total_bytes:,} bytes)")
    print(f"Aceleracion GPU Activa:      {'SI' if hardware.tiene_aceleracion_gpu else 'NO'}")
    print(f"Dispositivo Principal:       {hardware.nombre_gpu_principal} ({hardware.tipo_gpu_principal})")
    print(f"Memoria Compartida / GTT:    {hardware.gtt_disponible_gb} GB")
    print(f"Reserva Minima Sistema SO:   {hardware.reserva_sistema_gb} GB")
    print(f"MEMORIA EXTREMA FORZABLE:    {hardware.memoria_extrema_forzable_gb} GB")
    print(f"Hash Hardware SHA-256:       {hardware.hash_hardware}")

    if hardware.gpus:
        print("\nDetalle de Adaptadores Graficos:")
        for g in hardware.gpus:
            print(f"  * {g.identificador}: {g.nombre} [{g.backend}]")
            print(f"    - Tipo:                   {g.tipo}")
            print(f"    - VRAM Dedicada Fisica:   {g.vram_dedicada_gb} GB")
            print(f"    - Memoria Compartida SO:  {g.memoria_compartida_gb} GB")
            print(f"    - Limite Seguro (85%):    {g.limite_seguro_gb} GB")
            print(f"    - LIMITE MAXIMO EXTREMO:  {g.limite_extremo_gb} GB")
