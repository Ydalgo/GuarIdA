# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import os
import platform
import shutil
import subprocess
import threading
import time
import uuid
import zlib
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import psutil

try:
    import zstandard as zstd

    _TIENE_ZSTD = True
except ImportError:
    zstd = None  # type: ignore
    _TIENE_ZSTD = False

from guarida_manager import DIRECTORIO_TELEMETRIA_LOGS
from guarida_manager.hardware import obtener_informacion_hardware
from guarida_manager.logger import obtener_logger

_logger_tel = obtener_logger("telemetry")

logger = obtener_logger("telemetry")


@dataclass
class MetricasTelemetria:
    cpu_pct: float
    ram_usada_gb: float
    ram_total_gb: float
    ram_pct: float
    vram_usada_gb: float
    vram_total_gb: float
    temperatura_c: Optional[float] = None
    es_critica: bool = False
    disco_usado_gb: float = 0.0
    disco_total_gb: float = 0.0
    disco_pct: float = 0.0
    disco_libre_gb: float = 0.0
    gpu_nombre: str = ""
    gpu_tipo: str = ""
    nucleos_cpu: str = ""


class MonitorTelemetriaHardware:
    """Monitor en tiempo real de métricas críticas de silicio (RAM, CPU, VRAM/GTT y temperatura)."""

    _lock_pausa_termica = threading.Lock()
    _pausa_termica_activa: bool = False
    _pausa_termica_inicio_ts: Optional[float] = None
    _pausa_termica_acumulada_s: float = 0.0
    _pausa_termica_temp_c: Optional[float] = None
    _ultima_temp_c: Optional[float] = None
    _ultima_temp_ts: float = 0.0
    _lock_lector_ps = threading.Lock()
    _ps_proc: Optional[subprocess.Popen] = None
    _ps_queue: Any = None
    _temp_refresh_activo: bool = False
    _hw_cache: Any = None
    _hw_cache_ts: float = 0.0

    @classmethod
    def _cerrar_lector_ps(cls) -> None:
        proc = cls._ps_proc
        cls._ps_proc = None
        cls._ps_queue = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except OSError as exc_kill:
                    _logger_tel.debug("Fallo al forzar cierre de lector termico: %s", exc_kill)

    @classmethod
    def _leer_temp_windows_persistente(cls, timeout_s: float = 2.5) -> Optional[float]:
        """Lector persistente con timeout estricto: evita spawnear PowerShell y nunca bloquea."""
        import atexit
        import queue

        with cls._lock_lector_ps:
            if cls._ps_proc is None or cls._ps_proc.poll() is not None or cls._ps_queue is None:
                ps_loop = (
                    "$ErrorActionPreference='SilentlyContinue';"
                    "while ($null -ne ($ln = [Console]::In.ReadLine())) {"
                    " $t=@();"
                    " try { $t += Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature | ForEach-Object { ($_.CurrentTemperature - 2732)/10.0 } } catch {};"
                    " if (-not $t) { try { $t += Get-CimInstance -Namespace root/cimv2 -ClassName Win32_PerfFormattedData_Counters_ThermalZoneInformation | ForEach-Object { if ($_.HighPrecisionTemperature -gt 2000) { ($_.HighPrecisionTemperature - 2732)/10.0 } elseif ($_.Temperature -gt 200) { $_.Temperature - 273.15 } else { $_.Temperature } } } catch {} };"
                    " if (-not $t) { foreach ($ns in @('root/LibreHardwareMonitor','root/OpenHardwareMonitor')) { try { $t += Get-CimInstance -Namespace $ns -ClassName Sensor | Where-Object { $_.SensorType -eq 'Temperature' } | Select-Object -ExpandProperty Value } catch {} } };"
                    " $v = $t | Where-Object { $_ -gt 0 -and $_ -lt 120 };"
                    " if ($v) { [Console]::Out.WriteLine((($v | Measure-Object -Maximum).Maximum)) } else { [Console]::Out.WriteLine('NONE') };"
                    " [Console]::Out.Flush();"
                    "}"
                )
                try:
                    proc = subprocess.Popen(
                        ["powershell", "-NoProfile", "-Command", ps_loop],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                        text=True,
                        errors="replace",
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                    )
                    q: queue.Queue[str] = queue.Queue()

                    def _pump(p: subprocess.Popen, dest: queue.Queue[str]) -> None:
                        try:
                            assert p.stdout is not None
                            for line in p.stdout:
                                dest.put(line)
                        except OSError as exc_pump:
                            _logger_tel.debug("Lectura de tuberia termica cerrada: %s", exc_pump)

                    threading.Thread(target=_pump, args=(proc, q), daemon=True, name="tel-ps-reader").start()
                    cls._ps_proc = proc
                    cls._ps_queue = q
                    atexit.register(cls._cerrar_lector_ps)
                except Exception as exc:
                    _logger_tel.debug("No se pudo iniciar lector termico persistente: %s", exc)
                    cls._ps_proc = None
                    cls._ps_queue = None
                    return None
            try:
                assert cls._ps_proc.stdin is not None
                # Vaciar posibles respuestas viejas antes de pedir una nueva
                while not cls._ps_queue.empty():
                    try:
                        cls._ps_queue.get_nowait()
                    except queue.Empty:
                        break
                cls._ps_proc.stdin.write("READ\n")
                cls._ps_proc.stdin.flush()
                linea = cls._ps_queue.get(timeout=timeout_s).strip().replace(",", ".")
                if linea and linea != "NONE":
                    val = float(linea)
                    if 0 < val < 120:
                        return val
            except queue.Empty:
                _logger_tel.debug("Timeout (%ss) leyendo temperatura en lector persistente; reiniciando.", timeout_s)
                cls._cerrar_lector_ps()
            except Exception as exc:
                _logger_tel.debug("Fallo leyendo temperatura en lector persistente: %s", exc)
                cls._cerrar_lector_ps()
        return None

    @classmethod
    def obtener_vram_usada_real_gb(cls) -> float:
        """Obtiene VRAM usada real (nvidia-smi o RSS real del proceso llama-server/sd-server; nunca inventa ram*0.4)."""
        try:
            p = subprocess.run(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                errors="replace",
                timeout=1.5,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if platform.system() == "Windows" else 0,
            )
            vals = [float(ln.strip()) for ln in (p.stdout or "").splitlines() if ln.strip().replace(".", "", 1).isdigit()]
            if vals:
                return round(sum(vals) / 1024.0, 2)
        except (OSError, subprocess.SubprocessError, ValueError) as exc_nv:
            _logger_tel.debug("nvidia-smi no disponible para lectura de VRAM: %s", exc_nv)
        # Fallback honesto en iGPU/UMA: suma RSS real de los procesos de inferencia activos (0.0 si no hay ninguno)
        try:
            total_bytes = 0
            for proc in psutil.process_iter(["name", "memory_info"]):
                nom = str((proc.info or {}).get("name") or "").lower()
                if any(k in nom for k in ("llama-server", "llama-bench", "sd-server", "sd-cli")):
                    mi = (proc.info or {}).get("memory_info")
                    if mi:
                        total_bytes += int(mi.rss)
            return round(total_bytes / (1024 ** 3), 2)
        except Exception:
            return 0.0

    @classmethod
    def obtener_ram_inferencia_mb(cls) -> float:
        """Devuelve la RAM real (RSS en MiB) consumida por los procesos activos de inferencia local."""
        try:
            total_bytes = 0
            for proc in psutil.process_iter(["name", "memory_info"]):
                nom = str((proc.info or {}).get("name") or "").lower()
                if any(k in nom for k in ("llama-server", "llama-bench", "sd-server", "sd-cli", "ollama", "whisper")):
                    mi = (proc.info or {}).get("memory_info")
                    if mi:
                        total_bytes += int(mi.rss)
            return round(total_bytes / (1024 ** 2), 1)
        except (OSError, psutil.Error, ValueError):
            return 0.0

    @classmethod
    def obtener_segundos_pausa_termica(cls) -> float:
        """Devuelve el tiempo acumulado (s) en pausas de enfriamiento térmico."""
        with cls._lock_pausa_termica:
            en_curso = 0.0
            if cls._pausa_termica_activa and cls._pausa_termica_inicio_ts is not None:
                en_curso = max(0.0, time.monotonic() - cls._pausa_termica_inicio_ts)
            return cls._pausa_termica_acumulada_s + en_curso

    @classmethod
    def pausa_termica_en_curso(cls) -> dict[str, Any]:
        """Devuelve el estado actual de la pausa térmica (activa, segundos en curso y acumulados)."""
        with cls._lock_pausa_termica:
            en_curso = 0.0
            if cls._pausa_termica_activa and cls._pausa_termica_inicio_ts is not None:
                en_curso = max(0.0, time.monotonic() - cls._pausa_termica_inicio_ts)
            return {
                "activa": bool(cls._pausa_termica_activa),
                "en_curso_s": round(en_curso, 1),
                "acumulada_s": round(cls._pausa_termica_acumulada_s + en_curso, 1),
                "temperatura_c": cls._pausa_termica_temp_c,
            }

    @classmethod
    def _registrar_temp_cache(cls, temp_c: float) -> float:
        valor = round(float(temp_c), 1)
        cls._ultima_temp_c = valor
        cls._ultima_temp_ts = time.monotonic()
        return valor

    @classmethod
    def obtener_temperatura_actual(
        cls,
        usar_cache_s: float = 4.0,
        tolerancia_fallback_s: float = 20.0,
        no_bloquear: bool = False,
    ) -> Optional[float]:
        """Intenta leer la temperatura de CPU/GPU a través de psutil, nvidia-smi o WMI sin bloquear HTTP."""
        ahora = time.monotonic()
        if cls._ultima_temp_c is not None and usar_cache_s > 0 and (ahora - cls._ultima_temp_ts) < usar_cache_s:
            return cls._ultima_temp_c

        if no_bloquear:
            if not cls._temp_refresh_activo:
                cls._temp_refresh_activo = True

                def _bg_temp() -> None:
                    try:
                        cls.obtener_temperatura_actual(usar_cache_s=0.0, tolerancia_fallback_s=tolerancia_fallback_s, no_bloquear=False)
                    finally:
                        cls._temp_refresh_activo = False

                threading.Thread(target=_bg_temp, daemon=True, name="tel-temp-bg").start()
            if cls._ultima_temp_c is not None and (ahora - cls._ultima_temp_ts) <= max(tolerancia_fallback_s, 60.0):
                return cls._ultima_temp_c
            return None

        # 1. psutil sensors (Linux / macOS / algunos sistemas Windows con soporte)
        try:
            if hasattr(psutil, "sensors_temperatures"):
                temps = psutil.sensors_temperatures()
                if temps:
                    for nombre, entradas in temps.items():
                        for entrada in entradas:
                            if entrada.current and entrada.current > 0:
                                return cls._registrar_temp_cache(entrada.current)
        except Exception as _exc_ign:
            _logger_tel.debug("Excepcion controlada en telemetry.py: %s", _exc_ign)

        # 2. nvidia-smi para GPU dedicada NVIDIA si está presente
        try:
            p = subprocess.run(
                ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                errors="replace",
                timeout=2,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if platform.system() == "Windows" else 0,
            )
            salida = p.stdout.strip()
            if salida and salida.isdigit():
                return cls._registrar_temp_cache(float(salida))
        except Exception as _exc_ign:
            _logger_tel.debug("Excepcion controlada en telemetry.py: %s", _exc_ign)

        # 3. WMI / CIM en Windows mediante lector persistente (cero spawns repetidos de powershell.exe)
        if platform.system() == "Windows":
            val_win = cls._leer_temp_windows_persistente()
            if val_win is not None:
                return cls._registrar_temp_cache(val_win)

        # Si el sensor tardó demasiado bajo carga CPU alta, conservar brevemente la última lectura válida
        if cls._ultima_temp_c is not None and (time.monotonic() - cls._ultima_temp_ts) <= tolerancia_fallback_s:
            return cls._ultima_temp_c
        return None

    @classmethod
    def capturar_metricas(cls) -> MetricasTelemetria:
        """Captura una instantánea de las métricas vitales del sistema."""
        cpu = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        ram_usada = (vm.total - vm.available) / (1024 ** 3)
        ram_total = vm.total / (1024 ** 3)
        ram_pct = vm.percent

        ahora_hw = time.monotonic()
        if cls._hw_cache is None or (ahora_hw - cls._hw_cache_ts) > 300.0:
            cls._hw_cache = obtener_informacion_hardware()
            cls._hw_cache_ts = ahora_hw
        hw = cls._hw_cache
        vram_total = hw.gtt_disponible_gb if hw.tiene_aceleracion_gpu else 0.0
        vram_usada = min(vram_total, cls.obtener_vram_usada_real_gb()) if vram_total > 0 else 0.0

        temp = cls.obtener_temperatura_actual(no_bloquear=True)
        es_critica = temp is not None and temp >= 82.0

        try:
            du = shutil.disk_usage(os.getcwd())
            disco_total = du.total / (1024 ** 3)
            disco_usado = du.used / (1024 ** 3)
            disco_libre = du.free / (1024 ** 3)
            disco_pct = (du.used / du.total * 100.0) if du.total > 0 else 0.0
        except Exception:
            disco_total = disco_usado = disco_libre = disco_pct = 0.0

        nucleos_cpu = f"{hw.nucleos_fisicos}C / {hw.nucleos_logicos}T"
        gpu_nombre = hw.nombre_gpu_principal or "CPU"
        gpu_tipo = hw.tipo_gpu_principal or "CPU"

        return MetricasTelemetria(
            cpu_pct=round(cpu, 1),
            ram_usada_gb=round(ram_usada, 2),
            ram_total_gb=round(ram_total, 2),
            ram_pct=round(ram_pct, 1),
            vram_usada_gb=round(vram_usada, 2),
            vram_total_gb=round(vram_total, 2),
            temperatura_c=temp,
            es_critica=es_critica,
            disco_usado_gb=round(disco_usado, 1),
            disco_total_gb=round(disco_total, 1),
            disco_pct=round(disco_pct, 1),
            disco_libre_gb=round(disco_libre, 1),
            gpu_nombre=gpu_nombre,
            gpu_tipo=gpu_tipo,
            nucleos_cpu=nucleos_cpu,
        )

    @classmethod
    def formatear_linea_telemetria(cls) -> str:
        """Genera una barra compacta con los valores de telemetría actuales."""
        m = cls.capturar_metricas()
        temp_str = f"{m.temperatura_c:.0f}°C" if m.temperatura_c is not None else "N/D"
        alerta = " [! ALERTA TÉRMICA !]" if m.es_critica else ""
        return (
            f"[TELEMETRÍA] CPU: {m.cpu_pct:4.1f}% | RAM: {m.ram_usada_gb:.1f}/{m.ram_total_gb:.1f} GB ({m.ram_pct:.0f}%) | "
            f"VRAM/GTT: {m.vram_total_gb:.1f} GB | Temp: {temp_str}{alerta}"
        )

    @classmethod
    def comprobar_y_aplicar_proteccion_termica(
        cls,
        umbral_critico_c: float = 82.0,
        umbral_recuperacion_c: float = 70.0,
        callback_aviso: Optional[Callable[[str], None]] = None,
        max_espera_s: int = 120,
        gestionar_energia: bool = True,
        pids_carga: Optional[list[int]] = None,
    ) -> bool:
        """Si la temperatura excede el umbral crítico, pausa la ejecución y activa enfriamiento activo."""
        temp = cls.obtener_temperatura_actual()
        if temp is None or temp < umbral_critico_c:
            return False

        mensaje = (
            f"\n[!] ALERTA DE SEGURIDAD TÉRMICA: Temperatura alcanzada: {temp:.1f}°C "
            f"(Límite crítico: {umbral_critico_c:.0f}°C).\n"
            f"Pausando inferencia y cronómetros para permitir el enfriamiento del silicio..."
        )
        logger.warning(mensaje)
        if callback_aviso:
            callback_aviso(mensaje)
        else:
            print(mensaje)

        inicio_pausa = time.monotonic()
        with cls._lock_pausa_termica:
            cls._pausa_termica_activa = True
            cls._pausa_termica_inicio_ts = inicio_pausa
            cls._pausa_termica_temp_c = float(temp)

        plan_previo_pausa: Optional[str] = None
        ecoqos_pids_activados: list[Optional[int]] = []
        if gestionar_energia:
            try:
                from guarida_manager.os_optimizer import (
                    activar_plan_enfriamiento_temporal,
                    desactivar_temporizador_1ms,
                    establecer_ecoqos_proceso,
                    _obtener_plan_energia_activo,
                )

                desactivar_temporizador_1ms()
                plan_previo_pausa = _obtener_plan_energia_activo() or None
                activar_plan_enfriamiento_temporal()
                if establecer_ecoqos_proceso(pid=None, activar=True):
                    ecoqos_pids_activados.append(None)
                # Detecta automaticamente cualquier proceso llama-server / llama-bench activo aunque no venga en pids_carga
                pids_objetivo: set[int] = {int(x) for x in (pids_carga or []) if x}
                try:
                    for proc in psutil.process_iter(["pid", "name"]):
                        nom = str((proc.info or {}).get("name") or "").lower()
                        if any(k in nom for k in ("llama-server", "llama-bench", "sd-server", "sd-cli")):
                            pids_objetivo.add(int(proc.info["pid"]))
                except (psutil.Error, OSError, ValueError) as exc_ps:
                    logger.debug("No se pudieron enumerar procesos para EcoQoS: %s", exc_ps)
                for pid_hijo in pids_objetivo:
                    if establecer_ecoqos_proceso(pid=pid_hijo, activar=True):
                        ecoqos_pids_activados.append(pid_hijo)
            except Exception as exc:
                logger.debug("No se pudo activar enfriamiento de energía: %s", exc)

        try:
            segundos_espera = 0
            while True:
                time.sleep(3.0)
                segundos_espera += 3
                temp_actual = cls.obtener_temperatura_actual()
                with cls._lock_pausa_termica:
                    cls._pausa_termica_temp_c = float(temp_actual) if temp_actual is not None else None
                if temp_actual is not None and temp_actual <= umbral_recuperacion_c:
                    msg_ok = f">> Silicio estabilizado ({temp_actual:.1f}°C). Reanudando ejecución."
                    logger.info(msg_ok)
                    if callback_aviso:
                        callback_aviso(msg_ok)
                    else:
                        print(msg_ok)
                    break
                if temp_actual is None or segundos_espera >= max_espera_s:
                    razon = "sensor no disponible" if temp_actual is None else f"tiempo máximo de espera agotado ({max_espera_s}s, temp={temp_actual:.1f}°C)"
                    msg_warn = f"[!] Fin de pausa térmica sin confirmar enfriamiento completo ({razon}). Reanudando con precaución."
                    logger.warning(msg_warn)
                    if callback_aviso:
                        callback_aviso(msg_warn)
                    else:
                        print(msg_warn)
                    break
        finally:
            if gestionar_energia:
                try:
                    from guarida_manager.os_optimizer import (
                        establecer_ecoqos_proceso,
                        establecer_plan_energia,
                    )

                    for pid_mod in ecoqos_pids_activados:
                        establecer_ecoqos_proceso(pid=pid_mod, activar=False)
                    if plan_previo_pausa:
                        establecer_plan_energia(plan_previo_pausa)
                except Exception as exc:
                    logger.debug("No se pudo restaurar energía tras enfriamiento: %s", exc)

            dur_pausa = max(0.0, time.monotonic() - inicio_pausa)
            with cls._lock_pausa_termica:
                cls._pausa_termica_acumulada_s += dur_pausa
                cls._pausa_termica_activa = False
                cls._pausa_termica_inicio_ts = None
                cls._pausa_termica_temp_c = None

        return True


class GestorTelemetriaJSONL:
    """Gestor append-only de eventos de telemetría en JSONL particionado por día con rotación Zstd."""

    def __init__(self, directorio_logs: Optional[Path | str] = None) -> None:
        self.directorio_logs = Path(directorio_logs) if directorio_logs else DIRECTORIO_TELEMETRIA_LOGS
        self.directorio_logs.mkdir(parents=True, exist_ok=True)

    def ruta_particion_fecha(self, fecha_str: str) -> Path:
        """Devuelve la ruta de la partición JSONL correspondiente a una fecha YYYY-MM-DD."""
        return self.directorio_logs / f"telemetria_{fecha_str}.jsonl"

    def registrar_evento(
        self,
        tipo_evento: str,
        datos: dict[str, Any],
        timestamp_utc: Optional[datetime] = None,
        auto_rotar: bool = True,
    ) -> Path:
        """Registra un evento estructurado en la partición JSONL diaria sin contención de base de datos."""
        ts = timestamp_utc or datetime.now(timezone.utc)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        else:
            ts = ts.astimezone(timezone.utc)

        fecha_str = ts.strftime("%Y-%m-%d")
        if auto_rotar:
            self.rotar_y_comprimir_particiones_antiguas(fecha_activa=fecha_str)

        ruta = self.ruta_particion_fecha(fecha_str)
        evento = {
            "timestamp_utc": ts.isoformat(),
            "tipo_evento": tipo_evento,
            "datos": datos,
        }
        linea = json.dumps(evento, ensure_ascii=False, separators=(",", ":")) + "\n"
        with open(ruta, "a", encoding="utf-8") as archivo:
            archivo.write(linea)
        return ruta

    def registrar_metricas_hardware(
        self,
        metricas: Optional[MetricasTelemetria] = None,
        timestamp_utc: Optional[datetime] = None,
    ) -> Path:
        """Captura y registra una instantánea de métricas de hardware en JSONL."""
        m = metricas or MonitorTelemetriaHardware.capturar_metricas()
        return self.registrar_evento("metricas_hardware", asdict(m), timestamp_utc=timestamp_utc)

    def rotar_y_comprimir_particiones_antiguas(
        self, fecha_activa: Optional[str] = None
    ) -> list[Path]:
        """Comprime con zstd (o zlib) particiones JSONL de días distintos al activo y elimina el origen."""
        activa = fecha_activa or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        comprimidos: list[Path] = []
        for ruta in sorted(self.directorio_logs.glob("telemetria_*.jsonl")):
            nombre = ruta.name
            if not (nombre.startswith("telemetria_") and nombre.endswith(".jsonl")):
                continue
            fecha_archivo = nombre[len("telemetria_"):-len(".jsonl")]
            if fecha_archivo == activa:
                continue

            raw = ruta.read_bytes()
            if _TIENE_ZSTD and zstd is not None:
                destino = ruta.with_name(f"{nombre}.zst")
                if destino.exists():
                    raw = zstd.ZstdDecompressor().decompress(destino.read_bytes()) + raw
                destino.write_bytes(zstd.ZstdCompressor(level=3).compress(raw))
            else:
                destino = ruta.with_name(f"{nombre}.zlib")
                if destino.exists():
                    raw = zlib.decompress(destino.read_bytes()) + raw
                destino.write_bytes(zlib.compress(raw, level=6))

            ruta.unlink()
            comprimidos.append(destino)

        return comprimidos

    def leer_eventos(self, fecha_str: Optional[str] = None) -> list[dict[str, Any]]:
        """Lee eventos desde particiones JSONL activas y comprimidas (.zst / .zlib)."""
        patron = f"telemetria_{fecha_str}.jsonl*" if fecha_str else "telemetria_*.jsonl*"
        eventos: list[dict[str, Any]] = []

        for ruta in sorted(self.directorio_logs.glob(patron)):
            nombre = ruta.name
            if nombre.endswith(".jsonl"):
                texto = ruta.read_text(encoding="utf-8")
            elif nombre.endswith(".jsonl.zst"):
                if not _TIENE_ZSTD or zstd is None:
                    raise RuntimeError("Se requiere el paquete 'zstandard' para leer telemetría .zst.")
                texto = zstd.ZstdDecompressor().decompress(ruta.read_bytes()).decode("utf-8")
            elif nombre.endswith(".jsonl.zlib"):
                texto = zlib.decompress(ruta.read_bytes()).decode("utf-8")
            else:
                continue

            for linea in texto.splitlines():
                linea_limpia = linea.strip()
                if linea_limpia:
                    eventos.append(json.loads(linea_limpia))

        return eventos


@dataclass
class SpanTrazaAgente:
    """Unidad de trazabilidad compatible OpenTelemetry para pasos de agentes y llamadas MCP."""

    trace_id: str
    span_id: str
    padre_span_id: Optional[str]
    agente: str
    accion: str
    estado: str
    duracion_ms: float
    tokens_in: int
    tokens_out: int
    timestamp_utc: str
    detalle: dict[str, Any]


class GestorTrazasAgentes:
    """Registro de trazas paso a paso de agentes/MCP con deteccion de bucles y retencion acotada."""

    def __init__(self, max_trazas_memoria: int = 100) -> None:
        self._lock = threading.RLock()
        self._max_trazas = max(10, int(max_trazas_memoria))
        self._trazas: dict[str, dict[str, Any]] = {}
        self._orden_ids: list[str] = []

    def iniciar_traza(self, origen: str, tarea: str) -> str:
        trace_id = uuid.uuid4().hex[:16]
        with self._lock:
            self._trazas[trace_id] = {
                "trace_id": trace_id,
                "origen": str(origen or "orquestador"),
                "tarea": str(tarea or "")[:300],
                "estado": "en_progreso",
                "inicio_utc": datetime.now(timezone.utc).isoformat(),
                "fin_utc": None,
                "resumen": "",
                "bucle_detectado": None,
                "spans": [],
            }
            self._orden_ids.append(trace_id)
            while len(self._orden_ids) > self._max_trazas:
                viejo = self._orden_ids.pop(0)
                self._trazas.pop(viejo, None)
        return trace_id

    def registrar_span(
        self,
        trace_id: str,
        agente: str,
        accion: str,
        estado: str = "ok",
        duracion_ms: float = 0.0,
        tokens_in: int = 0,
        tokens_out: int = 0,
        detalle: Optional[dict[str, Any]] = None,
        padre_span_id: Optional[str] = None,
    ) -> str:
        span_id = uuid.uuid4().hex[:12]
        span = SpanTrazaAgente(
            trace_id=trace_id,
            span_id=span_id,
            padre_span_id=padre_span_id,
            agente=str(agente),
            accion=str(accion),
            estado=str(estado),
            duracion_ms=round(float(duracion_ms), 2),
            tokens_in=int(tokens_in),
            tokens_out=int(tokens_out),
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            detalle=dict(detalle or {}),
        )
        with self._lock:
            traza = self._trazas.get(trace_id)
            if traza is not None:
                traza["spans"].append(asdict(span))
                bucle = self._detectar_bucle_interno(traza["spans"])
                if bucle:
                    traza["bucle_detectado"] = bucle
        return span_id

    @staticmethod
    def _detectar_bucle_interno(spans: list[dict[str, Any]], umbral: int = 3) -> Optional[str]:
        if len(spans) < umbral:
            return None
        ultimos = [(s.get("agente"), s.get("accion")) for s in spans[-umbral:]]
        if len(set(ultimos)) == 1:
            return f"Posible bucle detectado en '{ultimos[0][0]}:{ultimos[0][1]}' ({umbral} repeticiones consecutivas)."
        return None

    def detectar_bucle(self, trace_id: str, repeticiones_umbral: int = 3) -> Optional[str]:
        with self._lock:
            traza = self._trazas.get(trace_id)
            if not traza:
                return None
            return self._detectar_bucle_interno(traza["spans"], umbral=repeticiones_umbral)

    def cerrar_traza(self, trace_id: str, estado: str = "completada", resumen: str = "") -> None:
        with self._lock:
            traza = self._trazas.get(trace_id)
            if traza is not None:
                traza["estado"] = str(estado)
                traza["fin_utc"] = datetime.now(timezone.utc).isoformat()
                traza["resumen"] = str(resumen or "")[:400]

    def obtener_traza(self, trace_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            t = self._trazas.get(trace_id)
            return json.loads(json.dumps(t)) if t is not None else None

    def listar_trazas(self, limite: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            ids = list(reversed(self._orden_ids[-max(1, int(limite)):]))
            return [json.loads(json.dumps(self._trazas[i])) for i in ids if i in self._trazas]


TRAZADOR_AGENTES = GestorTrazasAgentes()
