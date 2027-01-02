# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import atexit
import os
import platform
import secrets
import socket
import subprocess
import time
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.cache import GestorCache
from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.hardware import obtener_informacion_hardware
from guarida_manager.logger import obtener_logger

_logger_srv = obtener_logger("engine.server")

FLAGS_PERMITIDOS_EXTRA_ARGS = {
    "--threads", "-t", "--threads-http",
    "-tb", "--threads-batch",
    "-ub", "--ubatch-size",
    "-np", "--parallel",
    "--metrics", "--embedding", "--cont-batching",
    "--flash-attn", "-fa", "--mlock", "--no-mmap",
    "--repack", "-nr", "--no-repack",
    "-nkvo", "--no-kv-offload",
    "-lm", "--load-mode",
    "-sm", "--split-mode", "-mg", "-ts",
    "--device", "-dev",
    "-cmoe", "--cpu-moe", "-ncmoe", "--n-cpu-moe", "-ot",
    "--moe-cache-mib", "--moe-cache-cpu-share", "--moe-cache-fit",
    "-fit", "--fit", "-fitt", "--fit-target", "-fitc", "--fit-ctx",
    "-kvu", "--kv-unified", "-no-kvu", "--no-kv-unified",
    "--jinja", "--no-jinja",
    "-rea", "--reasoning", "--reasoning-format", "--reasoning-budget", "--reasoning-effort",
    "-C", "--cpu-mask", "-Cr", "--cpu-range",
    "--prio", "--poll",
    "--verbose", "-v", "--log-disable", "-lv", "--log-verbosity",
    "--mmproj",
    "--defrag-thold", "--n-predict", "-n",
    "--temp", "--top-p", "--top-k",
    "--ctx-shift", "--cache-reuse", "--cache-ram",
    "--lookup-cache", "--lookup",
    "-lcs", "--lookup-cache-static", "-lcd", "--lookup-cache-dynamic",
    "-md", "--model-draft", "--spec-draft-model",
    "-ngld", "--spec-draft-ngl",
    "--draft", "--draft-min", "--draft-max", "--draft-p-min",
    "--spec-type", "--spec-draft-n-max", "--spec-draft-n-min", "--spec-draft-p-min",
    "--slot-save-path", "--slots",
    "-ctk", "--cache-type-k", "-ctv", "--cache-type-v",
    "--no-ui", "--no-webui",
    "--cpu-strict",
}

_SERVIDORES_ACTIVOS: set["GestorLlamaServer"] = set()
_CACHE_AYUDA_BINARIO: dict[str, str] = {}


def es_modelo_razonamiento_hibrido(nombre: str) -> bool:
    """Detecta modelos con modo de pensamiento híbrido (<think> / --reasoning)."""
    low = (nombre or "").lower()
    return any(tok in low for tok in ("qwen3", "deepseek-r1", "qwq", "r1-distill"))


def _inferir_backend_gpu_binario(dir_bin: str) -> str:
    """Infiere el backend GPU (cuda/rocm/sycl/vulkan/cpu) a partir de las DLL/bibliotecas junto al binario."""
    try:
        carpeta = Path(dir_bin)
        nombres = {p.name.lower() for p in carpeta.iterdir() if p.is_file()} if carpeta.is_dir() else set()
    except OSError:
        nombres = set()
    if any("cuda" in n or "cublas" in n for n in nombres):
        return "cuda"
    if any("hip" in n or "rocm" in n for n in nombres):
        return "rocm"
    if any("sycl" in n for n in nombres):
        return "sycl"
    if any("vulkan" in n for n in nombres) or "gpu" in str(dir_bin).lower():
        return "vulkan"
    return "cpu"


def construir_entorno_binario_llama(
    ruta_binario: str | Path,
    env_base: Optional[dict[str, str]] = None,
    *,
    backend_gpu: Optional[str] = None,
    gpu_index: Optional[int] = None,
    desactivar_f16: bool = False,
) -> dict[str, str]:
    """Construye el entorno de ejecucion para binarios llama.cpp (PATH/LD_LIBRARY_PATH, filtro N9 y entorno GPU)."""
    base = env_base if env_base is not None else dict(os.environ)
    env = {k: v for k, v in base.items() if not k.startswith("LLAMA_ARG_")}
    try:
        dir_bin = str(Path(ruta_binario).resolve().parent)
    except Exception:
        dir_bin = str(Path(ruta_binario).parent)
    sistema = platform.system()
    if sistema == "Windows":
        path_actual = env.get("PATH", "")
        partes = [p for p in path_actual.split(os.pathsep) if p]
        if dir_bin not in partes:
            env["PATH"] = f"{dir_bin}{os.pathsep}{path_actual}" if path_actual else dir_bin
    else:
        var_lib = "DYLD_LIBRARY_PATH" if sistema == "Darwin" else "LD_LIBRARY_PATH"
        lib_actual = env.get(var_lib, "")
        partes = [p for p in lib_actual.split(os.pathsep) if p]
        if dir_bin not in partes:
            env[var_lib] = f"{dir_bin}{os.pathsep}{lib_actual}" if lib_actual else dir_bin
    bk = backend_gpu or _inferir_backend_gpu_binario(dir_bin)
    if bk != "cpu":
        try:
            from guarida_manager.gpu_driver_optimizer import construir_entorno_gpu_motor

            env = construir_entorno_gpu_motor(
                bk,
                gpu_index=gpu_index,
                desactivar_f16=desactivar_f16,
                env_base=env,
            )
        except (ImportError, OSError, ValueError) as exc:
            _logger_srv.debug("Fallback sin entorno GPU extendido: %s", exc)
    return env


def ejecutar_binario_sin_popups(
    cmd: list[str],
    timeout: float = 10.0,
    env: Optional[dict[str, str]] = None,
) -> subprocess.CompletedProcess[str]:
    """Ejecuta un binario suprimiendo cuadros modales de error de DLL en Windows y registrando fallos en el log."""
    modo_previo: Optional[int] = None
    kernel32 = None
    if platform.system() == "Windows":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            # SEM_FAILCRITICALERRORS (0x0001) | SEM_NOGPFAULTERRORBOX (0x0002)
            modo_previo = kernel32.SetErrorMode(0x0001 | 0x0002)
        except Exception:
            kernel32 = None
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=env,
        )
    finally:
        if kernel32 is not None and modo_previo is not None:
            try:
                kernel32.SetErrorMode(modo_previo)
            except Exception as _exc_ign:
                _logger_srv.debug("Excepcion controlada en engine/server.py: %s", _exc_ign)

    if proc.returncode in (-1073741515, 0xC0000135):
        _logger_bin = obtener_logger("binarios")
        _logger_bin.error(
            "Error de sistema al ejecutar '%s': falta una DLL requerida (0xC0000135 / STATUS_DLL_NOT_FOUND).",
            " ".join(cmd),
        )
    elif proc.returncode != 0 and not (proc.stdout or "").strip() and not (proc.stderr or "").strip():
        _logger_bin = obtener_logger("binarios")
        _logger_bin.warning(
            "Ejecucion de '%s' finalizo con codigo %s sin salida.",
            " ".join(cmd),
            proc.returncode,
        )
    return proc


def obtener_ayuda_binario(binario: Optional[Path]) -> str:
    """Devuelve la salida de `--help` del binario (cacheada por ruta y mtime). Cadena vacía si no es ejecutable."""
    if not binario:
        return ""
    try:
        if not Path(binario).is_file():
            return ""
        clave = f"{binario}:{Path(binario).stat().st_mtime_ns}"
        if clave in _CACHE_AYUDA_BINARIO:
            return _CACHE_AYUDA_BINARIO[clave]
        proc = ejecutar_binario_sin_popups(
            [str(binario), "--help"],
            timeout=15.0,
            env=construir_entorno_binario_llama(binario),
        )
        texto = (proc.stdout or "") + "\n" + (proc.stderr or "")
        _CACHE_AYUDA_BINARIO[clave] = texto
        return texto
    except Exception as exc:
        obtener_logger("binarios").warning("Fallo al obtener '--help' de '%s': %s", binario, exc)
        return ""


def _limpiar_servidores_activos() -> None:
    for srv in list(_SERVIDORES_ACTIVOS):
        try:
            srv.detener_servidor(timeout=2.0)
        except Exception as _exc_ign:
            _logger_srv.debug("Excepcion controlada en engine/server.py: %s", _exc_ign)


atexit.register(_limpiar_servidores_activos)


def puerto_esta_disponible(host: str = "127.0.0.1", port: int = 8083) -> bool:
    """Comprueba mediante connect y bind exclusivo si un puerto TCP está libre."""
    puerto = int(port)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s_conn:
            s_conn.settimeout(0.15)
            if s_conn.connect_ex((host, puerto)) == 0:
                return False
    except OSError:
        pass

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s_bind:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s_bind.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            s_bind.bind((host, puerto))
            return True
    except OSError:
        return False


def asegurar_puerto_disponible(
    host: str = "127.0.0.1",
    port_preferido: int = 8083,
    excluir: Optional[set[int]] = None,
) -> int:
    """Retorna `port_preferido` si está disponible o busca un puerto TCP libre alternativo."""
    bloqueados = excluir or set()
    if port_preferido not in bloqueados and puerto_esta_disponible(host, port_preferido):
        return port_preferido
    for candidato in range(8084, 8105):
        if candidato not in bloqueados and puerto_esta_disponible(host, candidato):
            return candidato
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s_efimero:
        s_efimero.bind((host, 0))
        return int(s_efimero.getsockname()[1])


def es_error_vulkan_device_lost(texto_o_exc: Any) -> bool:
    """Detecta si un error o log de llama-server corresponde a pérdida de dispositivo Vulkan (TDR/OOM/hang)."""
    low = str(texto_o_exc or "").lower()
    if not low:
        return False
    if "errordevicelost" in low or "device lost on vulkan" in low or "ggml_vulkan: device lost" in low:
        return True
    return any(
        tok in low for tok in ("vk::queue::submit", "vk::device::getfencestatus", "vk::device::waitforfences")
    ) and "lost" in low


@dataclass
class LlamaServerConfig:
    modelo_path: Path
    binario_path: Optional[Path] = None
    host: str = "127.0.0.1"
    port: int = 8083
    n_gpu_layers: int = 0
    ctx_size: int = 4096
    batch_size: int = 512
    threads: Optional[int] = None
    kv_cache_type: str = "f16"
    alias: Optional[str] = None
    embedding: bool = False
    no_webui: bool = True
    api_key: Optional[str] = None
    ubatch_size: Optional[int] = None
    flash_attn: bool = False
    threads_batch: Optional[int] = None
    ctx_shift: bool = False
    cache_reuse: Optional[int] = None
    lookup_cache: Optional[int] = None
    model_draft_path: Optional[Path] = None
    draft_max: Optional[int] = None
    mlock: bool = False
    no_mmap: bool = False
    kv_cache_type_v: Optional[str] = None
    load_mode: Optional[str] = None
    spec_type: Optional[str] = None
    slot_save_path: Optional[Path] = None
    cpu_moe: bool = False
    n_cpu_moe: Optional[int] = None
    moe_cache_mib: Optional[int] = None
    moe_cache_cpu_share: Optional[float] = None
    moe_cache_fit: bool = False
    mmproj_path: Optional[str] = None
    log_verbosity: Optional[int] = None
    parallel: Optional[int] = None
    device: Optional[str] = None
    fit_mode: Optional[str] = None
    fit_target_mib: Optional[int] = None
    fit_ctx: Optional[int] = None
    reasoning_mode: Optional[str] = None
    reasoning_budget: Optional[int] = None
    poll: Optional[int] = None
    cache_ram_mib: Optional[int] = None
    extra_args: list[str] = field(default_factory=list)

    def _aplicar_cache_y_hilos(
        self,
        ayuda: str,
        hilos_logicos: Optional[int],
        ram_libre_gb: Optional[float],
        nucleos_fisicos: Optional[int],
    ) -> None:
        if self.cache_reuse is None and "--cache-reuse" in ayuda:
            self.cache_reuse = 256
        if self.cache_ram_mib is None and ("--cache-ram" in ayuda or "-cram" in ayuda):
            if ram_libre_gb is not None and ram_libre_gb >= 12.0:
                self.cache_ram_mib = 2048
            elif ram_libre_gb is not None and ram_libre_gb < 6.0:
                self.cache_ram_mib = 512
            else:
                self.cache_ram_mib = 1024
        if self.poll is None and "--poll" in ayuda:
            self.poll = 0 if self.n_gpu_layers > 0 else 50
        if (
            self.threads is None and self.n_gpu_layers == 0
            and isinstance(nucleos_fisicos, int) and not isinstance(nucleos_fisicos, bool) and nucleos_fisicos > 0
        ):
            self.threads = nucleos_fisicos
        if (
            not self.mlock and self.n_gpu_layers == 0 and platform.system() != "Windows" and "--mlock" in ayuda
            and isinstance(ram_libre_gb, (int, float)) and not isinstance(ram_libre_gb, bool)
        ):
            try:
                if self.modelo_path.is_file() and float(ram_libre_gb) >= (self.modelo_path.stat().st_size / (1024**3)) + 4.0:
                    self.mlock = True
            except OSError:
                pass
        if (
            self.threads_batch is None and isinstance(hilos_logicos, int) and hilos_logicos > 0
            and ("--threads-batch" in ayuda or "-tb," in ayuda or "-tb " in ayuda)
        ):
            self.threads_batch = hilos_logicos

    def _aplicar_especulacion_y_carga(
        self,
        ayuda: str,
        modo_codigo: bool,
        desactivar_razonamiento_rapido: bool,
    ) -> None:
        if self.parallel is None and self.host in ("127.0.0.1", "localhost", "::1") and ("--parallel" in ayuda or "-np," in ayuda or "-np " in ayuda):
            self.parallel = 1
        if modo_codigo and self.spec_type is None and self.model_draft_path is None and self.lookup_cache is None and "--spec-type" in ayuda:
            self.spec_type = "ngram-simple" if "ngram-simple" in ayuda else ("ngram-mod" if "ngram-mod" in ayuda else None)
        if (
            desactivar_razonamiento_rapido and self.reasoning_mode is None
            and ("--reasoning" in ayuda or "-rea" in ayuda)
            and es_modelo_razonamiento_hibrido(f"{self.alias or ''} {self.modelo_path.name}")
        ):
            self.reasoning_mode = "off"
        if (
            self.load_mode is None and not self.no_mmap and platform.system() == "Windows"
            and self.n_gpu_layers > 0 and ("--load-mode" in ayuda or "-lm," in ayuda or "-lm " in ayuda)
        ):
            self.load_mode = "none"

    def aplicar_optimizaciones_seguras(
        self,
        hilos_logicos: Optional[int] = None,
        modo_codigo: bool = True,
        ram_libre_gb: Optional[float] = None,
        desactivar_razonamiento_rapido: bool = False,
        nucleos_fisicos: Optional[int] = None,
    ) -> "LlamaServerConfig":
        """Activa la Base Universal empírica solo si el binario la anuncia y no fue fijada por el afinador."""
        if self.embedding:
            return self
        binario = self.binario_path or GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
        ayuda = obtener_ayuda_binario(Path(binario) if binario else None)
        if not ayuda:
            return self
        self._aplicar_cache_y_hilos(ayuda, hilos_logicos, ram_libre_gb, nucleos_fisicos)
        self._aplicar_especulacion_y_carga(ayuda, modo_codigo, desactivar_razonamiento_rapido)
        return self

    def esta_en_modo_seguro_cpu(self) -> bool:
        """Indica si la configuración ya fuerza ejecución CPU pura (-ngl 0 y -dev none)."""
        extra = [str(x).lower() for x in (self.extra_args or [])]
        tiene_dev_none = str(self.device or "").strip().lower() == "none"
        if not tiene_dev_none:
            for idx, arg in enumerate(extra):
                if arg in ("-dev", "--device") and idx + 1 < len(extra) and extra[idx + 1] == "none":
                    tiene_dev_none = True
                    break
        return (
            isinstance(self.n_gpu_layers, int)
            and not isinstance(self.n_gpu_layers, bool)
            and self.n_gpu_layers <= 0
            and tiene_dev_none
        )

    def aplicar_modo_seguro_cpu(self) -> "LlamaServerConfig":
        """Reconfigura el servidor en modo seguro CPU puro (-ngl 0 -dev none --no-repack -nkvo)."""
        self.n_gpu_layers = 0
        self.device = None
        self.load_mode = None
        self.poll = 50
        self.ctx_size = min(int(self.ctx_size or 2048), 2048)
        self.batch_size = min(int(self.batch_size or 512), 256)
        self.ubatch_size = min(int(self.ubatch_size or 512), 128)
        self.kv_cache_type = "f16"
        self.flash_attn = False
        extra_safe = [
            x for x in (self.extra_args or [])
            if x not in ("-lm", "none", "--no-mmap")
        ]
        if "-nkvo" not in extra_safe:
            extra_safe.append("-nkvo")
        if "--no-repack" not in extra_safe and "-nr" not in extra_safe:
            extra_safe.append("--no-repack")
        if "-dev" not in extra_safe and "--device" not in extra_safe:
            extra_safe.extend(["-dev", "none"])
        self.extra_args = extra_safe
        return self

    def _agregar_flags_rendimiento(self, cmd: list[str], ayuda: str) -> None:
        pares = (
            (self.threads and self.threads > 0, "-t", self.threads),
            (self.threads_batch and self.threads_batch > 0, "-tb", self.threads_batch),
            (self.ubatch_size and self.ubatch_size > 0, "-ub", self.ubatch_size),
            (self.parallel and self.parallel > 0, "-np", self.parallel),
            (bool(self.device), "--device", self.device),
        )
        for cond, flag, val in pares:
            if cond:
                cmd.extend([flag, str(val)])

        fa_enum = bool(ayuda and ("on|off|auto" in ayuda or "{on,off,auto}" in ayuda))
        if self.flash_attn:
            cmd.extend(["-fa", "on"] if fa_enum else ["-fa"])
        elif not self.embedding and fa_enum:
            cmd.extend(["-fa", "off"])

        opcionales = (
            (self.fit_mode and (not ayuda or "-fit" in ayuda or "--fit" in ayuda), "-fit", self.fit_mode),
            (self.fit_target_mib is not None and (not ayuda or "--fit-target" in ayuda or "-fitt" in ayuda), "--fit-target", self.fit_target_mib),
            (self.fit_ctx is not None and self.fit_ctx > 0 and (not ayuda or "--fit-ctx" in ayuda or "-fitc" in ayuda), "--fit-ctx", self.fit_ctx),
            (self.reasoning_mode and (not ayuda or "--reasoning" in ayuda or "-rea" in ayuda), "--reasoning", self.reasoning_mode),
            (self.reasoning_budget is not None and (not ayuda or "--reasoning-budget" in ayuda), "--reasoning-budget", self.reasoning_budget),
            (self.poll is not None and 0 <= self.poll <= 100 and (not ayuda or "--poll" in ayuda), "--poll", self.poll),
            (self.cache_reuse and self.cache_reuse > 0, "--cache-reuse", self.cache_reuse),
            (self.cache_ram_mib is not None and self.cache_ram_mib >= 0 and (not ayuda or "--cache-ram" in ayuda or "-cram" in ayuda), "--cache-ram", self.cache_ram_mib),
        )
        if self.ctx_shift:
            cmd.append("--ctx-shift")
        for cond, flag, val in opcionales:
            if cond:
                cmd.extend([flag, str(val)])

    def _agregar_flags_especulacion_y_moe(self, cmd: list[str], ayuda: str) -> None:
        spec_emitido = False
        if self.spec_type and str(self.spec_type).lower() != "none":
            cmd.extend(["--spec-type", str(self.spec_type)])
            spec_emitido = True
        if self.lookup_cache and self.lookup_cache > 0:
            if ayuda and "--lookup-cache " not in ayuda and "--spec-type" in ayuda:
                if not spec_emitido:
                    cmd.extend(["--spec-type", "ngram-mod"])
            else:
                cmd.extend(["--lookup-cache", str(self.lookup_cache)])
        if self.model_draft_path:
            cmd.extend(["-md", str(self.model_draft_path)])
            if self.draft_max and self.draft_max > 0:
                flag_draft = "--spec-draft-n-max" if (ayuda and "--spec-draft-n-max" in ayuda) else "--draft-max"
                cmd.extend([flag_draft, str(self.draft_max)])
        if self.slot_save_path is not None:
            cmd.extend(["--slot-save-path", str(self.slot_save_path)])
        if self.cpu_moe and (not ayuda or "-cmoe" in ayuda or "--cpu-moe" in ayuda):
            cmd.append("-cmoe")
        if self.moe_cache_fit and (not ayuda or "--moe-cache-fit" in ayuda):
            cmd.append("--moe-cache-fit")
        if self.mmproj_path and Path(self.mmproj_path).is_file() and (not ayuda or "--mmproj" in ayuda):
            cmd.extend(["--mmproj", str(self.mmproj_path)])
        if self.log_verbosity is not None and (not ayuda or "-lv" in ayuda or "--log-verbosity" in ayuda):
            cmd.extend(["-lv", str(int(self.log_verbosity))])
        for cond, flag, val in (
            (self.n_cpu_moe is not None and self.n_cpu_moe > 0 and (not ayuda or "--n-cpu-moe" in ayuda or "-ncmoe" in ayuda), "--n-cpu-moe", self.n_cpu_moe),
            (self.moe_cache_mib is not None and self.moe_cache_mib > 0 and (not ayuda or "--moe-cache-mib" in ayuda), "--moe-cache-mib", self.moe_cache_mib),
            (self.moe_cache_cpu_share is not None and 0.0 <= self.moe_cache_cpu_share <= 1.0 and (not ayuda or "--moe-cache-cpu-share" in ayuda), "--moe-cache-cpu-share", self.moe_cache_cpu_share),
        ):
            if cond:
                cmd.extend([flag, str(val)])

    def _agregar_flags_memoria_y_kv(self, cmd: list[str], ayuda: str) -> None:
        if self.mlock:
            if ayuda and "--mlock" not in ayuda:
                warnings.warn(
                    "El binario de llama-server no soporta --mlock; se omite para evitar fallo de arranque.",
                    UserWarning,
                    stacklevel=3,
                )
            else:
                cmd.append("--mlock")
        if self.load_mode:
            cmd.extend(["-lm", str(self.load_mode)])
        elif self.no_mmap:
            if ayuda and ("--load-mode" in ayuda or "-lm," in ayuda or "-lm " in ayuda) and "--no-mmap" not in ayuda:
                cmd.extend(["-lm", "none"])
            else:
                cmd.append("--no-mmap")
        kv_k = self.kv_cache_type or "f16"
        kv_v = self.kv_cache_type_v or kv_k
        if kv_k != "f16" or kv_v != "f16":
            cmd.extend(["--cache-type-k", kv_k, "--cache-type-v", kv_v])
        if self.alias:
            cmd.extend(["-a", str(self.alias)])
        if self.embedding:
            cmd.append("--embedding")
        if self.no_webui:
            cmd.append("--no-ui" if (ayuda and "--no-ui" in ayuda) else "--no-webui")

    def _validar_y_agregar_extra_args(self, cmd: list[str]) -> None:
        if not self.extra_args:
            return
        for arg in self.extra_args:
            if arg.startswith("-"):
                flag = arg.split("=")[0].strip()
                if flag not in FLAGS_PERMITIDOS_EXTRA_ARGS:
                    raise ValueError(
                        f"Argumento extra no seguro detectado en extra_args (S-A1): '{arg}'. "
                        f"Solo se autorizan banderas de la lista blanca: {sorted(FLAGS_PERMITIDOS_EXTRA_ARGS)}"
                    )
            elif any(c in arg for c in (";", "&", "|", "`", "$", "\n", "\r", ">", "<")):
                raise ValueError(f"Argumento extra no seguro detectado: '{arg}'")
        cmd.extend(self.extra_args)

    def construir_comando(self) -> list[str]:
        if self.host not in ("127.0.0.1", "localhost", "::1"):
            warnings.warn(
                f"ADVERTENCIA DE SEGURIDAD (S8): llama-server configurado en interfaz no local '{self.host}'. "
                "Cualquier dispositivo en la red podrá acceder al servidor de inferencia.",
                UserWarning,
                stacklevel=2,
            )

        binario = self.binario_path or GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
        if not binario:
            binario = Path("llama-server.exe" if platform.system() == "Windows" else "llama-server")

        ayuda = obtener_ayuda_binario(Path(binario) if binario else None)
        cmd = [
            str(binario),
            "-m", str(self.modelo_path),
            "--host", str(self.host),
            "--port", str(self.port),
            "-ngl", str(self.n_gpu_layers),
            "-c", str(self.ctx_size),
            "-b", str(self.batch_size),
        ]
        self._agregar_flags_rendimiento(cmd, ayuda)
        self._agregar_flags_especulacion_y_moe(cmd, ayuda)
        self._agregar_flags_memoria_y_kv(cmd, ayuda)
        self._validar_y_agregar_extra_args(cmd)
        return cmd

    @staticmethod
    def _resolver_slot_dir(ayuda_ref: str) -> Optional[Path]:
        if not ayuda_ref or "--slot-save-path" not in ayuda_ref:
            return None
        slot_dir = DIRECTORIO_RAIZ_GUARIDA / "kv_slots"
        try:
            slot_dir.mkdir(parents=True, exist_ok=True)
            return slot_dir
        except Exception:
            return None

    @staticmethod
    def _parsear_extra_args_optima(optima: dict[str, Any]) -> dict[str, Any]:
        claves_meta = (
            "kv_cache_type_v", "spec_type", "poll", "load_mode", "cache_ram_mib", "reasoning_mode",
            "cpu_moe", "n_cpu_moe", "moe_cache_mib", "moe_cache_cpu_share", "moe_cache_fit",
            "ctx_shift", "lookup_cache", "model_draft_path", "draft_max", "fit_mode",
        )
        datos: dict[str, Any] = {"extra": [], **{k: None for k in claves_meta}}
        if not optima.get("extra_args_json"):
            return datos
        try:
            import json

            parsed = json.loads(optima["extra_args_json"])
            if isinstance(parsed, list):
                datos["extra"] = parsed
            elif isinstance(parsed, dict):
                for clave in claves_meta:
                    datos[clave] = parsed.get(clave)
                if isinstance(parsed.get("extra_args"), list):
                    datos["extra"] = parsed["extra_args"]
        except Exception as _exc_ign:
            _logger_srv.debug("Excepcion controlada en engine/server.py: %s", _exc_ign)
        return datos

    @classmethod
    def _construir_desde_optima(
        cls,
        *,
        optima: dict[str, Any],
        info_hw: Any,
        hilos: int,
        modelo_path: Path,
        modelo_id: str,
        binario_path: Optional[Path],
        port: int,
        host: str,
        api_key: Optional[str],
    ) -> "LlamaServerConfig":
        kv_opt = optima.get("kv_cache_tipo") or optima.get("kv_cache_type") or "f16"
        fa = bool(optima.get("flash_attn", 0))
        if kv_opt != "f16" and info_hw.tiene_aceleracion_gpu:
            fa = True
        if not info_hw.tiene_aceleracion_gpu:
            # En CPU pura sin Flash Attention, KV q8_0/q4_0 es invalido en llama.cpp -> forzar f16 si fa=False
            if not fa and kv_opt != "f16":
                kv_opt = "f16"
        bin_ref = binario_path or GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
        ayuda_ref = obtener_ayuda_binario(Path(bin_ref) if bin_ref else None)
        if fa and ayuda_ref and "-fa" not in ayuda_ref and "--flash-attn" not in ayuda_ref:
            fa = False
            if kv_opt != "f16":
                kv_opt = "f16"
        parsed = cls._parsear_extra_args_optima(optima)
        draft_p = Path(parsed["model_draft_path"]) if parsed.get("model_draft_path") else None
        return cls(
            modelo_path=modelo_path,
            binario_path=binario_path,
            host=host,
            port=port,
            n_gpu_layers=optima.get("n_gpu_layers", 0),
            ctx_size=optima.get("ctx_size", 4096),
            batch_size=optima.get("batch_size", 512),
            threads=optima.get("threads") or hilos,
            kv_cache_type=kv_opt,
            kv_cache_type_v=parsed["kv_cache_type_v"] if fa else None,
            alias=modelo_id,
            api_key=api_key,
            ubatch_size=optima.get("ubatch_size"),
            flash_attn=fa,
            spec_type=parsed["spec_type"],
            poll=parsed["poll"],
            load_mode=parsed["load_mode"],
            cache_ram_mib=parsed["cache_ram_mib"],
            reasoning_mode=parsed["reasoning_mode"],
            cpu_moe=bool(parsed.get("cpu_moe")),
            n_cpu_moe=parsed.get("n_cpu_moe"),
            moe_cache_mib=parsed.get("moe_cache_mib"),
            moe_cache_cpu_share=parsed.get("moe_cache_cpu_share"),
            moe_cache_fit=bool(parsed.get("moe_cache_fit")),
            ctx_shift=bool(parsed.get("ctx_shift")),
            lookup_cache=parsed.get("lookup_cache"),
            model_draft_path=draft_p,
            draft_max=parsed.get("draft_max"),
            fit_mode=parsed.get("fit_mode"),
            slot_save_path=cls._resolver_slot_dir(ayuda_ref),
            extra_args=parsed["extra"],
        ).aplicar_optimizaciones_seguras(
            getattr(info_hw, "nucleos_logicos", None),
            ram_libre_gb=getattr(info_hw, "ram_libre_gb", None),
            nucleos_fisicos=getattr(info_hw, "nucleos_fisicos", None),
        )

    @classmethod
    def _construir_fallback_hardware(
        cls,
        *,
        info_hw: Any,
        hilos: int,
        tamano_gb: float,
        debe_forzar_cpu: bool,
        modelo_path: Path,
        modelo_id: str,
        binario_path: Optional[Path],
        port: int,
        host: str,
        api_key: Optional[str],
    ) -> "LlamaServerConfig":
        vram_util_gb = max(0.0, info_hw.gtt_disponible_gb - 1.5)
        extra_fallback: list[str] = []
        if not info_hw.tiene_aceleracion_gpu:
            ngl_def, ctx_def, batch_def, ubatch_def, kv_def = 0, 2048, 256, 256, "f16"
        elif debe_forzar_cpu:
            ngl_def, ctx_def, batch_def, ubatch_def, kv_def = 0, 2048, 256, 128, "f16"
            extra_fallback = ["-nkvo", "--no-repack", "-dev", "none"]
        elif tamano_gb > 0 and tamano_gb > vram_util_gb:
            proporcion = max(0.15, min(0.85, vram_util_gb / tamano_gb))
            ngl_def, ctx_def, batch_def, ubatch_def, kv_def = max(4, int(32 * proporcion)), 2048, 256, 256, "q8_0"
        else:
            ngl_def, ctx_def, batch_def, ubatch_def, kv_def = 33, 4096, 512, 512, "f16"
        bin_ref_fb = binario_path or GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
        ayuda_ref_fb = obtener_ayuda_binario(Path(bin_ref_fb) if bin_ref_fb else None)
        fa_fallback = (
            kv_def != "f16"
            and info_hw.tiene_aceleracion_gpu
            and (not ayuda_ref_fb or "-fa" in ayuda_ref_fb or "--flash-attn" in ayuda_ref_fb)
        )
        return cls(
            modelo_path=modelo_path,
            binario_path=binario_path,
            host=host,
            port=port,
            n_gpu_layers=ngl_def,
            ctx_size=ctx_def,
            batch_size=batch_def,
            ubatch_size=ubatch_def,
            threads=hilos,
            kv_cache_type=kv_def,
            flash_attn=fa_fallback,
            alias=modelo_id,
            api_key=api_key,
            slot_save_path=cls._resolver_slot_dir(ayuda_ref_fb),
            extra_args=extra_fallback,
        ).aplicar_optimizaciones_seguras(
            getattr(info_hw, "nucleos_logicos", None),
            ram_libre_gb=getattr(info_hw, "ram_libre_gb", None),
            nucleos_fisicos=getattr(info_hw, "nucleos_fisicos", None),
        )

    @classmethod
    def desde_afinamiento(
        cls,
        modelo_path: Path,
        modelo_id: str,
        gestor_cache: Optional[GestorCache] = None,
        binario_path: Optional[Path] = None,
        port: int = 8083,
        host: str = "127.0.0.1",
        api_key: Optional[str] = None,
    ) -> "LlamaServerConfig":
        """Construye la configuracion cargando los parametros optimos afinados en SQLite si existen."""
        cache = gestor_cache or GestorCache()
        info_hw = obtener_informacion_hardware()
        optima = cache.obtener_configuracion_optima(modelo_id=modelo_id, hash_hardware=info_hw.hash_hardware)
        hilos = info_hw.nucleos_fisicos if info_hw.nucleos_fisicos > 0 else 4
        try:
            tamano_gb = modelo_path.stat().st_size / (1024**3) if modelo_path.is_file() else 0.0
        except OSError:
            tamano_gb = 0.0
        es_igpu = (
            info_hw.tipo_gpu_principal in ("Intel", "CPU")
            or not info_hw.tiene_aceleracion_gpu
            or (bool(info_hw.gpus) and all(g.tipo == "Integrada" or g.vram_dedicada_gb == 0 for g in info_hw.gpus))
        )
        debe_forzar_cpu = (tamano_gb > 0 and tamano_gb > info_hw.gtt_disponible_gb) or (es_igpu and tamano_gb >= 6.0)
        kwargs = dict(
            info_hw=info_hw, hilos=hilos, modelo_path=modelo_path, modelo_id=modelo_id,
            binario_path=binario_path, port=port, host=host, api_key=api_key,
        )
        tiene_medicion_real = bool(optima and float(optima.get("tok_s_medido") or 0.0) > 0.0)
        if optima and (tiene_medicion_real or not debe_forzar_cpu):
            return cls._construir_desde_optima(optima=optima, **kwargs)
        return cls._construir_fallback_hardware(tamano_gb=tamano_gb, debe_forzar_cpu=debe_forzar_cpu, **kwargs)


class GestorLlamaServer:
    """Gestiona el ciclo de vida (arranque, estado y parada) de la instancia local de llama-server."""

    def __init__(self, gestor_cache: Optional[GestorCache] = None):
        self.gestor_cache = gestor_cache or GestorCache()
        self._proceso: Optional[subprocess.Popen] = None
        self._config_activa: Optional[LlamaServerConfig] = None
        self._timestamp_inicio: Optional[float] = None
        self._archivo_log: Any = None

    @property
    def proceso(self) -> Optional[subprocess.Popen]:
        return self._proceso

    @property
    def config_activa(self) -> Optional[LlamaServerConfig]:
        return self._config_activa

    @property
    def host(self) -> str:
        return self._config_activa.host if self._config_activa else "127.0.0.1"

    @property
    def port(self) -> int:
        return self._config_activa.port if self._config_activa else 8083

    def esta_activo(self) -> bool:
        if self._proceso is None:
            return False
        ret = self._proceso.poll()
        return ret is None

    def _preparar_streams_log(self, stdout: Any, stderr: Any, ruta_log: Optional[Path]) -> tuple[Any, Any]:
        if ruta_log is not None:
            ruta_log.parent.mkdir(parents=True, exist_ok=True)
            self._archivo_log = open(ruta_log, "a", encoding="utf-8")
            return self._archivo_log, self._archivo_log
        return (
            stdout if stdout is not None else subprocess.DEVNULL,
            stderr if stderr is not None else subprocess.DEVNULL,
        )

    def _cerrar_archivo_log(self) -> None:
        if not self._archivo_log:
            return
        try:
            self._archivo_log.close()
        except Exception as _exc_ign:
            _logger_srv.debug("Excepcion controlada en engine/server.py: %s", _exc_ign)
        self._archivo_log = None

    def iniciar_servidor(
        self,
        config: LlamaServerConfig,
        stdout: Any = None,
        stderr: Any = None,
        ruta_log: Optional[Path] = None,
    ) -> dict[str, Any]:
        """Inicia el proceso llama-server de forma asincrona en segundo plano con soporte de log de diagnóstico."""
        if self.esta_activo():
            raise RuntimeError(
                f"El servidor ya esta en ejecucion (PID: {self._proceso.pid}, Puerto: {self._config_activa.port})"
            )
        cmd = config.construir_comando()
        creationflags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | 0x00008000
            if platform.system() == "Windows"
            else 0
        )
        stdout_stream, stderr_stream = self._preparar_streams_log(stdout, stderr, ruta_log)
        env = construir_entorno_binario_llama(cmd[0])
        if config.api_key:
            env["LLAMA_ARG_API_KEY"] = config.api_key
            env["LLAMA_API_KEY"] = config.api_key
        try:
            proceso = subprocess.Popen(cmd, stdout=stdout_stream, stderr=stderr_stream, creationflags=creationflags, env=env)
        except Exception:
            self._cerrar_archivo_log()
            raise
        self._proceso, self._config_activa, self._timestamp_inicio = proceso, config, time.time()
        _SERVIDORES_ACTIVOS.add(self)
        try:
            from guarida_manager.os_optimizer import optimizar_proceso_hijo

            optimizar_proceso_hijo(proceso.pid, prioridad_alta=True)
        except Exception as _exc_ign:
            _logger_srv.debug("Excepcion controlada en engine/server.py: %s", _exc_ign)
        return {
            "pid": proceso.pid, "host": config.host, "port": config.port,
            "modelo": str(config.modelo_path), "comando": cmd, "api_key_configurada": bool(config.api_key),
        }

    @staticmethod
    def terminar_procesos_huerfanos(nombre: str = "llama-server") -> int:
        """Localiza y termina procesos llama-server huérfanos en segundo plano."""
        try:
            import psutil
        except ImportError:
            return 0
        pids_activos = {
            s._proceso.pid
            for s in list(_SERVIDORES_ACTIVOS)
            if s._proceso is not None
            and s._proceso.poll() is None
            and isinstance(getattr(s._proceso, "pid", None), int)
        }
        terminados = 0
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if proc.info.get("pid") in pids_activos:
                    continue
                nombre_p = proc.info.get("name") or ""
                if nombre.lower() in nombre_p.lower():
                    proc.kill()
                    proc.wait(timeout=2.0)
                    terminados += 1
            except Exception as _exc_ign:
                _logger_srv.debug("Excepcion controlada en engine/server.py: %s", _exc_ign)
        return terminados

    def detener_servidor(self, timeout: float = 5.0) -> bool:
        """Detiene de forma limpia el proceso llama-server y limpia procesos huérfanos."""
        _SERVIDORES_ACTIVOS.discard(self)
        if self._proceso:
            proc = self._proceso
            try:
                proc.terminate()
                try:
                    proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2.0)
            except Exception as _exc_ign:
                _logger_srv.debug("Excepcion controlada en engine/server.py: %s", _exc_ign)
        self.terminar_procesos_huerfanos("llama-server")

        if self._archivo_log:
            try:
                self._archivo_log.close()
            except Exception as _exc_ign:
                _logger_srv.debug("Excepcion controlada en engine/server.py: %s", _exc_ign)
            self._archivo_log = None
        self._proceso = None
        self._config_activa = None
        self._timestamp_inicio = None
        return True

    def obtener_estado(self) -> dict[str, Any]:
        """Retorna un resumen del estado del proceso del servidor."""
        activo = self.esta_activo()
        uptime = (time.time() - self._timestamp_inicio) if (activo and self._timestamp_inicio) else 0.0

        return {
            "activo": activo,
            "pid": self._proceso.pid if activo else None,
            "uptime_segundos": round(uptime, 2),
            "host": self._config_activa.host if self._config_activa else None,
            "port": self._config_activa.port if self._config_activa else None,
            "modelo": str(self._config_activa.modelo_path) if self._config_activa else None,
            "n_gpu_layers": self._config_activa.n_gpu_layers if self._config_activa else None,
            "ctx_size": self._config_activa.ctx_size if self._config_activa else None,
        }
