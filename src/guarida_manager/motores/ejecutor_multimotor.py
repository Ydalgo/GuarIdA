# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Ejecutor real de barrido HW y baterias multimodales v2 para motores especializados (SD.cpp, mllama, ASR, OCR)."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.evaluacion_v2.contrato import VERSION_BATERIA_V2
from guarida_manager.evaluacion_v2.generador_seed import (
    generar_entidades_seed,
    generar_png_cuadrantes_seed,
    generar_wav_sintetico_seed,
)
from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2
from guarida_manager.hardware import obtener_informacion_hardware
from guarida_manager.motores.barrido_multimotor import (
    ResultadoBarridoMotor,
    generar_plan_barrido_hardware,
)
from guarida_manager.motores.baterias_multimodales import (
    calcular_cer_wer,
    calcular_rtf,
    validar_imagen_png_bytes,
)
from guarida_manager.motores.registro import CATALOGO_MOTORES, listar_motores_con_estado
from guarida_manager.telemetry import MonitorTelemetriaHardware
from guarida_manager.tuning.perfil_hardware_motor import (
    PerfilHardwareMotor,
    cargar_perfil_hardware_motor,
    guardar_perfil_hardware_motor,
)

logger = logging.getLogger("guarida.motores.ejecutor")

_RE_FLAG = re.compile(r"(?<!\w)(--?[a-zA-Z][a-zA-Z0-9_-]{0,40})\b")
_MODALIDAD_POR_MOTOR: dict[str, tuple[str, str]] = {
    "stable-diffusion-cpp": ("difusion", "text-to-image"),
    "llama-mllama": ("vision_vl", "image-text-to-text"),
    "asr-dedicado": ("asr", "automatic-speech-recognition"),
    "ocr-dedicado": ("ocr", "document-question-answering"),
}


def _sha256_rapido(ruta: Path) -> str:
    h = hashlib.sha256()
    try:
        st = ruta.stat()
        h.update(f"{ruta.name}:{st.st_size}:{int(st.st_mtime)}".encode())
        with ruta.open("rb") as fh:
            h.update(fh.read(65536))
    except OSError:
        h.update(str(ruta).encode())
    return h.hexdigest()


def _ejecutar_cmd_seguro(
    cmd: list[str],
    *,
    cwd: Path,
    timeout_s: float = 180.0,
) -> subprocess.CompletedProcess[str]:
    kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout_s,
        "check": False,
    }
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return subprocess.run(cmd, **kwargs)


def inspeccionar_flags_binario_motor(
    ruta_binario: Path,
    *,
    ejecutor_cmd: Optional[Callable[..., subprocess.CompletedProcess[str]]] = None,
) -> dict[str, Any]:
    """Descubre dinamicamente flags soportados y version de un binario especializado via `--help`."""
    runner = ejecutor_cmd or _ejecutar_cmd_seguro
    try:
        proc = runner([str(ruta_binario), "--help"], cwd=ruta_binario.parent, timeout_s=15.0)
        texto = f"{proc.stdout or ''}\n{proc.stderr or ''}"
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("No se pudo inspeccionar --help de '%s': %s", ruta_binario, exc)
        texto = ""
    flags = sorted(set(_RE_FLAG.findall(texto)))
    m_ver = re.search(r"(?:version|build|v)\s*[:=]?\s*([0-9][0-9a-zA-Z._-]{1,24})", texto, re.IGNORECASE)
    version = m_ver.group(1) if m_ver else ruta_binario.stem
    return {
        "ruta_binario": str(ruta_binario),
        "sha256_binario": _sha256_rapido(ruta_binario),
        "version_motor": version,
        "flags_soportados": flags,
    }


def _resolver_binario_instalado(
    motor_id: str,
    raices_busqueda: Optional[tuple[Path, ...]] = None,
) -> Path:
    if motor_id not in CATALOGO_MOTORES:
        raise ValueError(f"Motor especializado no registrado: '{motor_id}'.")
    estados = listar_motores_con_estado(raices_busqueda=raices_busqueda)
    info = next((m for m in estados if m["id"] == motor_id), None)
    if not info or not info.get("instalado") or not info.get("ruta_binario"):
        raise FileNotFoundError(
            f"El motor '{motor_id}' aún no está instalado. Descárgalo primero desde Fase 1 → Herramientas."
        )
    return Path(str(info["ruta_binario"]))


def _construir_comando_candidato(
    motor_id: str,
    binario: Path,
    ruta_modelo: Path,
    cand: dict[str, Any],
    *,
    flags_soportados: set[str],
    prompt: str,
    ruta_salida: Path,
    ruta_entrada: Optional[Path] = None,
    seed: int = 101,
) -> list[str]:
    if motor_id == "stable-diffusion-cpp":
        flag_mod = "--diffusion-model" if ("--diffusion-model" in flags_soportados and "-m" not in flags_soportados) else "-m"
        cmd = [
            str(binario),
            flag_mod,
            str(ruta_modelo),
            "-p",
            prompt,
            "-W",
            str(int(cand.get("width", 512))),
            "-H",
            str(int(cand.get("height", 512))),
            "--steps",
            str(int(cand.get("steps", 4))),
            "-t",
            str(int(cand.get("threads", 4))),
            "--seed",
            str(int(seed)),
            "-o",
            str(ruta_salida),
        ]
        if cand.get("vae_tiling") and (not flags_soportados or "--vae-tiling" in flags_soportados):
            cmd.append("--vae-tiling")
        return cmd

    if motor_id == "llama-mllama":
        cmd = [
            str(binario),
            "-m",
            str(ruta_modelo),
            "-ngl",
            str(int(cand.get("ngl", 0))),
            "-c",
            str(int(cand.get("ctx_size", 2048))),
            "-t",
            str(int(cand.get("threads", 4))),
            "-n",
            "64",
            "-p",
            prompt,
        ]
        if ruta_entrada is not None and ("--image" in flags_soportados or not flags_soportados):
            cmd.extend(["--image", str(ruta_entrada)])
        return cmd

    if motor_id == "asr-dedicado":
        cmd = [
            str(binario),
            "-m",
            str(ruta_modelo),
            "-t",
            str(int(cand.get("threads", 4))),
        ]
        if ruta_entrada is not None:
            cmd.extend(["-f", str(ruta_entrada)])
        return cmd

    if motor_id == "ocr-dedicado":
        cmd = [
            str(binario),
            "-m",
            str(ruta_modelo),
            "-t",
            str(int(cand.get("threads", 4))),
        ]
        if ruta_entrada is not None:
            cmd.extend(["-i", str(ruta_entrada)])
        return cmd

    return [str(binario), "-m", str(ruta_modelo)]


def _es_binario_ollama(binario: Path) -> bool:
    return binario.name.lower() in {"ollama.exe", "ollama"}


def _ejecutar_ocr_con_ollama_aislado(
    *,
    binario: Path,
    ruta_modelo: Path,
    ruta_imagen: Optional[Path],
    prompt: str,
    cand: dict[str, Any],
    cwd: Path,
    timeout_s: float = 180.0,
) -> subprocess.CompletedProcess[str]:
    """Ejecuta un modelo GGUF 'deepseekocr' via instancia local aislada y efimera de ollama portable."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        puerto = int(s.getsockname()[1])

    models_dir = cwd / f"ollama_models_{puerto}"
    models_dir.mkdir(parents=True, exist_ok=True)
    host_addr = f"127.0.0.1:{puerto}"
    env = dict(os.environ)
    env.update(
        {
            "OLLAMA_HOST": host_addr,
            "OLLAMA_MODELS": str(models_dir),
            "OLLAMA_ORIGINS": "http://127.0.0.1",
            "OLLAMA_NOHISTORY": "1",
            "OLLAMA_NUM_PARALLEL": "1",
        }
    )
    popen_kw: dict[str, Any] = {
        "cwd": str(cwd),
        "env": env,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        popen_kw["creationflags"] = subprocess.CREATE_NO_WINDOW

    srv = subprocess.Popen([str(binario), "serve"], **popen_kw)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base_url = f"http://{host_addr}"
    try:
        listo = False
        limite_srv = time.monotonic() + 15.0
        while time.monotonic() < limite_srv:
            if srv.poll() is not None:
                break
            try:
                with opener.open(f"{base_url}/api/version", timeout=1.5) as resp:
                    if resp.status == 200:
                        listo = True
                        break
            except (urllib.error.URLError, TimeoutError, OSError):
                time.sleep(0.25)
        if not listo:
            err_srv = ""
            if srv.stderr is not None and srv.poll() is not None:
                err_srv = (srv.stderr.read() or "")[:240]
            return subprocess.CompletedProcess(
                [str(binario), "serve"],
                1,
                "",
                f"No se pudo iniciar instancia local aislada de Ollama OCR: {err_srv}",
            )

        modelfile = cwd / f"Modelfile.ocr.{puerto}"
        num_gpu = 0 if str(cand.get("device") or "").lower() == "cpu" else 99
        num_threads = max(1, int(cand.get("threads", 4)))
        modelfile.write_text(
            f"FROM {ruta_modelo.resolve()}\n"
            f"PARAMETER num_thread {num_threads}\n"
            f"PARAMETER num_gpu {num_gpu}\n",
            encoding="utf-8",
        )
        run_kw: dict[str, Any] = {
            "cwd": str(cwd),
            "env": env,
            "capture_output": True,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "timeout": min(timeout_s, 120.0),
            "check": False,
        }
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            run_kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        proc_create = subprocess.run(
            [str(binario), "create", "guarida-ocr-eval", "-f", str(modelfile)],
            **run_kw,
        )
        if proc_create.returncode != 0:
            return proc_create

        imagenes: list[str] = []
        if ruta_imagen is not None and ruta_imagen.is_file():
            imagenes.append(base64.b64encode(ruta_imagen.read_bytes()).decode("ascii"))
        payload = {
            "model": "guarida-ocr-eval",
            "prompt": prompt or "Free OCR.",
            "images": imagenes,
            "stream": False,
            "options": {
                "temperature": 0.0,
                "num_predict": int(cand.get("max_tokens", 512)),
            },
        }
        req = urllib.request.Request(
            f"{base_url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        texto = str(data.get("response") or "")
        return subprocess.CompletedProcess([str(binario), "generate"], 0, texto, "")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return subprocess.CompletedProcess([str(binario), "generate"], 1, "", str(exc))
    finally:
        try:
            srv.terminate()
            srv.wait(timeout=4)
        except (OSError, subprocess.SubprocessError) as exc_term:
            logger.debug("No se pudo terminar suavemente Ollama OCR aislado: %s", exc_term)
            try:
                srv.kill()
            except OSError as exc_kill:
                logger.debug("No se pudo forzar cierre de Ollama OCR aislado: %s", exc_kill)


def ejecutar_barrido_motor(
    motor_id: str,
    modelo_id: str,
    ruta_modelo: Path | str,
    *,
    hw: Optional[Any] = None,
    directorio_datos: Optional[Path | str] = None,
    ejecutor_cmd: Optional[Callable[..., subprocess.CompletedProcess[str]]] = None,
    raices_busqueda: Optional[tuple[Path, ...]] = None,
    timeout_por_etapa_s: float = 180.0,
) -> ResultadoBarridoMotor:
    """Ejecuta un barrido hardware real adaptado al motor y guarda el perfil ganador en evaluacion_v2.db."""
    binario = _resolver_binario_instalado(motor_id, raices_busqueda=raices_busqueda)
    modelo_p = Path(ruta_modelo)
    if not modelo_p.exists():
        raise FileNotFoundError(f"Archivo de modelo no encontrado en disco: {modelo_p}")

    runner = ejecutor_cmd or _ejecutar_cmd_seguro
    info_bin = inspeccionar_flags_binario_motor(binario, ejecutor_cmd=runner)
    flags_set = set(info_bin["flags_soportados"])

    hw_info = hw or obtener_informacion_hardware()
    datos_dir = Path(directorio_datos) if directorio_datos is not None else Path(DIRECTORIO_RAIZ_GUARIDA)
    hash_hw = str(getattr(hw_info, "hash_hardware", "hw_local") or "hw_local")
    perfil_hw_prev = cargar_perfil_hardware_motor(
        motor_id=motor_id,
        hash_hardware=hash_hw,
        sha256_binario=info_bin["sha256_binario"],
        directorio_datos=datos_dir,
    )
    tam_gb = round(modelo_p.stat().st_size / (1024**3), 2) if modelo_p.is_file() else 1.0
    plan = generar_plan_barrido_hardware(
        motor_id,
        nucleos_cpu=int(getattr(hw_info, "nucleos_fisicos", 4) or 4),
        ram_total_gb=float(getattr(hw_info, "ram_total_gb", 16.0) or 16.0),
        vram_gb=float(getattr(hw_info, "gtt_disponible_gb", 0.0) or 0.0),
        tamano_gb=tam_gb,
        tiene_gpu=bool(getattr(hw_info, "tiene_aceleracion_gpu", False)),
        perfil_hw=perfil_hw_prev.a_dict() if perfil_hw_prev else None,
    )

    mediciones: list[dict[str, Any]] = []
    mejor_cand: Optional[dict[str, Any]] = None
    mejor_lat = float("inf")
    ultimo_error: Optional[str] = None
    backends_descartados: set[str] = set()
    backends_lentos: set[str] = set()

    with tempfile.TemporaryDirectory(prefix=f"guarida_barrido_{motor_id}_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        entrada_aux: Optional[Path] = None
        if motor_id in ("llama-mllama", "ocr-dedicado"):
            png_bytes, _ = generar_png_cuadrantes_seed(101, width=128, height=128)
            entrada_aux = tmp_path / "entrada_barrido.png"
            entrada_aux.write_bytes(png_bytes)
        elif motor_id == "asr-dedicado":
            wav_bytes, _ = generar_wav_sintetico_seed(101, duracion_s=1.0, modo="tono_ruido")
            entrada_aux = tmp_path / "entrada_barrido.wav"
            entrada_aux.write_bytes(wav_bytes)

        for idx, cand in enumerate(plan):
            bk_cand = str(cand.get("backend") or cand.get("device") or cand.get("provider") or "cpu").lower()
            es_pesado = bool(cand.get("escalon_pesado"))
            if es_pesado and (bk_cand in backends_descartados or bk_cand in backends_lentos):
                motivo_poda = (
                    "desbordamiento/error en escalón previo del mismo backend"
                    if bk_cand in backends_descartados
                    else "latencia elevada en escalón base (equipo de recursos limitados)"
                )
                mediciones.append(
                    {
                        "etapa": cand.get("etapa", f"etapa_{idx}"),
                        "config": dict(cand),
                        "ok": False,
                        "omitido_por_poda": True,
                        "motivo": motivo_poda,
                    }
                )
                continue
            out_png = tmp_path / f"out_{idx}.png"
            cmd = _construir_comando_candidato(
                motor_id,
                binario,
                modelo_p,
                cand,
                flags_soportados=flags_set,
                prompt="studio photograph of a geometric wooden cube on white desk, clean lighting",
                ruta_salida=out_png,
                ruta_entrada=entrada_aux,
                seed=101,
            )
            t0 = time.perf_counter()
            try:
                if motor_id == "ocr-dedicado" and _es_binario_ollama(binario) and ejecutor_cmd is None:
                    proc = _ejecutar_ocr_con_ollama_aislado(
                        binario=binario,
                        ruta_modelo=modelo_p,
                        ruta_imagen=entrada_aux,
                        prompt="Free OCR.",
                        cand=cand,
                        cwd=tmp_path,
                        timeout_s=timeout_por_etapa_s,
                    )
                else:
                    proc = runner(cmd, cwd=tmp_path, timeout_s=timeout_por_etapa_s)
                lat_s = round(time.perf_counter() - t0, 3)
                vram_mb = round(max(0.0, MonitorTelemetriaHardware.obtener_vram_usada_real_gb()) * 1024.0, 1)
                salida_ok = proc.returncode == 0
                detalle_val: dict[str, Any] = {}
                if salida_ok and motor_id == "stable-diffusion-cpp":
                    if out_png.is_file():
                        val_png = validar_imagen_png_bytes(out_png.read_bytes())
                        salida_ok = bool(val_png.get("ok"))
                        detalle_val = val_png
                    else:
                        salida_ok = False
                        detalle_val = {"ok": False, "error": "No se genero PNG de salida"}
                med = {
                    "etapa": cand.get("etapa", f"etapa_{idx}"),
                    "config": dict(cand),
                    "ok": salida_ok,
                    "latencia_s": lat_s,
                    "vram_pico_mb": vram_mb,
                    "returncode": proc.returncode,
                    "validacion": detalle_val,
                }
                mediciones.append(med)
                if salida_ok and lat_s < mejor_lat:
                    mejor_lat = lat_s
                    mejor_cand = dict(cand)
                if salida_ok and not es_pesado and lat_s > (float(timeout_por_etapa_s) * 0.55):
                    backends_lentos.add(bk_cand)
                elif not salida_ok:
                    backends_descartados.add(bk_cand)
                    ultimo_error = (proc.stderr or proc.stdout or detalle_val.get("error") or f"exit={proc.returncode}")[:240]
            except (OSError, subprocess.SubprocessError) as exc:
                backends_descartados.add(bk_cand)
                ultimo_error = str(exc)
                mediciones.append(
                    {
                        "etapa": cand.get("etapa", f"etapa_{idx}"),
                        "config": dict(cand),
                        "ok": False,
                        "error": ultimo_error,
                    }
                )

    if mejor_cand is None:
        return ResultadoBarridoMotor(
            motor_id=motor_id,
            modelo_id=modelo_id,
            exito=False,
            metricas={"mediciones": mediciones},
            error=ultimo_error or f"Ninguna etapa del barrido de '{motor_id}' completo con exito.",
        )

    perfil_nuevo = PerfilHardwareMotor(
        motor_id=motor_id,
        hash_hardware=hash_hw,
        sha256_binario=info_bin["sha256_binario"],
        version_motor=info_bin["version_motor"],
        backend_ganador=str(mejor_cand.get("backend") or mejor_cand.get("device") or mejor_cand.get("provider") or "cpu"),
        threads_optimos=int(mejor_cand.get("threads", 4)),
        flags_soportados=info_bin["flags_soportados"],
        flags_descartados=[],
        mediciones_hardware=mediciones,
        timestamp_utc=datetime.now(UTC).isoformat(),
    )
    guardar_perfil_hardware_motor(perfil_nuevo, directorio_datos=datos_dir)

    pasos = int(mejor_cand.get("steps") or 0)
    pasos_s = round(pasos / max(0.01, mejor_lat), 2) if pasos > 0 else 0.0
    return ResultadoBarridoMotor(
        motor_id=motor_id,
        modelo_id=modelo_id,
        exito=True,
        config_optima=mejor_cand,
        metricas={
            "latencia_s": mejor_lat,
            "pasos_por_s": pasos_s,
            "version_motor": info_bin["version_motor"],
            "total_flags_help": len(info_bin["flags_soportados"]),
            "mediciones": mediciones,
        },
    )


def ejecutar_test_multimodal_motor(
    motor_id: str,
    modelo_id: str,
    ruta_modelo: Path | str,
    *,
    seeds: tuple[int, ...] = (101, 202),
    config_hw: Optional[dict[str, Any]] = None,
    hw: Optional[Any] = None,
    directorio_datos: Optional[Path | str] = None,
    ejecutor_cmd: Optional[Callable[..., subprocess.CompletedProcess[str]]] = None,
    raices_busqueda: Optional[tuple[Path, ...]] = None,
    timeout_por_caso_s: float = 180.0,
) -> dict[str, Any]:
    """Ejecuta la bateria multimodal determinista v2 para un modelo especializado y guarda en evaluacion_v2.db."""
    if len(seeds) < 2:
        raise ValueError("Se requieren al menos 2 seeds para evaluacion multimodal v2 fiable.")
    binario = _resolver_binario_instalado(motor_id, raices_busqueda=raices_busqueda)
    modelo_p = Path(ruta_modelo)
    if not modelo_p.exists():
        raise FileNotFoundError(f"Archivo de modelo no encontrado en disco: {modelo_p}")

    runner = ejecutor_cmd or _ejecutar_cmd_seguro
    info_bin = inspeccionar_flags_binario_motor(binario, ejecutor_cmd=runner)
    flags_set = set(info_bin["flags_soportados"])
    hw_info = hw or obtener_informacion_hardware()
    hash_hw = str(getattr(hw_info, "hash_hardware", "hw_local") or "hw_local")
    cfg = dict(config_hw or {"threads": int(getattr(hw_info, "nucleos_fisicos", 4) or 4), "width": 512, "height": 512, "steps": 4, "vae_tiling": True})
    modalidad, pipeline_tag = _MODALIDAD_POR_MOTOR.get(motor_id, ("multimodal", "other"))

    resultados_seeds: list[dict[str, Any]] = []
    scores: list[float] = []
    oks = 0

    with tempfile.TemporaryDirectory(prefix=f"guarida_test_{motor_id}_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        for seed in seeds:
            ent = generar_entidades_seed(seed)
            out_png = tmp_path / f"gen_{seed}.png"
            entrada_aux: Optional[Path] = None
            prompt = f"minimalist geometric {ent['ciudad']} emblem code {ent['codigo']}, clean studio lighting"

            if motor_id in ("llama-mllama", "ocr-dedicado"):
                png_b, _ = generar_png_cuadrantes_seed(seed, width=128, height=128)
                entrada_aux = tmp_path / f"in_{seed}.png"
                entrada_aux.write_bytes(png_b)
                prompt = (
                    "Devuelve JSON puro con colores arriba_izquierda y abajo_derecha"
                    if motor_id == "llama-mllama"
                    else "Extrae el texto literal del documento."
                )
            elif motor_id == "asr-dedicado":
                wav_b, _ = generar_wav_sintetico_seed(seed, duracion_s=1.0, modo="tono_ruido")
                entrada_aux = tmp_path / f"in_{seed}.wav"
                entrada_aux.write_bytes(wav_b)

            cmd = _construir_comando_candidato(
                motor_id,
                binario,
                modelo_p,
                cfg,
                flags_soportados=flags_set,
                prompt=prompt,
                ruta_salida=out_png,
                ruta_entrada=entrada_aux,
                seed=seed,
            )
            t0 = time.perf_counter()
            if motor_id == "ocr-dedicado" and _es_binario_ollama(binario) and ejecutor_cmd is None:
                proc = _ejecutar_ocr_con_ollama_aislado(
                    binario=binario,
                    ruta_modelo=modelo_p,
                    ruta_imagen=entrada_aux,
                    prompt=prompt,
                    cand=cfg,
                    cwd=tmp_path,
                    timeout_s=timeout_por_caso_s,
                )
            else:
                proc = runner(cmd, cwd=tmp_path, timeout_s=timeout_por_caso_s)
            lat_s = round(time.perf_counter() - t0, 3)

            if motor_id == "stable-diffusion-cpp":
                raw_png = out_png.read_bytes() if out_png.is_file() else b""
                val = validar_imagen_png_bytes(raw_png)
                ok_dim = bool(val.get("ok")) and int(val.get("width", 0)) >= 256 and int(val.get("height", 0)) >= 256
                entropia_ok = len(set(raw_png[:512])) > 12 if raw_png else False
                ok_caso = proc.returncode == 0 and ok_dim and entropia_ok
                sc = 100.0 if ok_caso else (50.0 if (proc.returncode == 0 and val.get("ok")) else 0.0)
                pasos_s = round(int(cfg.get("steps", 4)) / max(0.01, lat_s), 2)
                resultados_seeds.append(
                    {"seed": seed, "ok": ok_caso, "score": sc, "latencia_s": lat_s, "pasos_por_s": pasos_s, "png": val}
                )
            elif motor_id == "asr-dedicado":
                rtf = calcular_rtf(lat_s, 1.0)
                texto_out = (proc.stdout or "").strip()
                ok_caso = proc.returncode == 0 and rtf < 2.0
                sc = round(max(0.0, min(100.0, (1.0 / max(0.25, rtf)) * 50.0)), 1) if ok_caso else 0.0
                resultados_seeds.append(
                    {"seed": seed, "ok": ok_caso, "score": sc, "latencia_s": lat_s, "rtf": rtf, "chars": len(texto_out)}
                )
            else:
                texto_out = (proc.stdout or "").strip()
                errs = calcular_cer_wer(ent["codigo"], texto_out) if texto_out else {"cer_pct": 100.0, "wer_pct": 100.0}
                ok_caso = proc.returncode == 0 and bool(texto_out)
                sc = round(max(0.0, 100.0 - errs["cer_pct"]), 1) if ok_caso else 0.0
                resultados_seeds.append(
                    {"seed": seed, "ok": ok_caso, "score": sc, "latencia_s": lat_s, "cer_pct": errs["cer_pct"]}
                )

            scores.append(sc)
            if ok_caso:
                oks += 1

    estabilidad = round(oks / len(seeds), 3)
    score_medio = sum(scores) / len(scores)
    score_fiable = round(score_medio * (0.4 + 0.6 * estabilidad), 2)
    nivel_techo = int(round(score_fiable / 10.0))
    lat_media = round(sum(r["latencia_s"] for r in resultados_seeds) / len(resultados_seeds), 3)
    vram_mb = round(max(0.0, MonitorTelemetriaHardware.obtener_vram_usada_real_gb()) * 1024.0, 1)

    metricas_globales = {
        "motor_id": motor_id,
        "config_hw": cfg,
        "latencia_media_s": lat_media,
        "vram_pico_mb": vram_mb,
        "casos_ok": oks,
        "casos_totales": len(seeds),
        "por_seed": resultados_seeds,
    }
    ts = datetime.now(UTC).isoformat()
    datos_dir = Path(directorio_datos) if directorio_datos is not None else Path(DIRECTORIO_RAIZ_GUARIDA)
    almacen = AlmacenEvaluacionV2(datos_dir / "evaluacion_v2.db")
    reg_id = almacen.guardar_multimodal(
        modelo_id=modelo_id,
        sha256_modelo=_sha256_rapido(modelo_p),
        version_motor=info_bin["version_motor"],
        hash_hardware=hash_hw,
        modalidad=modalidad,
        pipeline_tag_hf=pipeline_tag,
        nivel_techo=nivel_techo,
        score_fiable=score_fiable,
        estabilidad_pass_k=estabilidad,
        metricas=metricas_globales,
        seeds_usadas=list(seeds),
        version_bateria=VERSION_BATERIA_V2,
        es_valido_ranking=True,
        timestamp_utc=ts,
    )
    return {
        "ok": True,
        "id": reg_id,
        "modelo_id": modelo_id,
        "motor_id": motor_id,
        "modalidad": modalidad,
        "version_bateria": VERSION_BATERIA_V2,
        "nivel_techo": nivel_techo,
        "score_fiable": score_fiable,
        "estabilidad_pass_k": estabilidad,
        "metricas": metricas_globales,
        "timestamp_utc": ts,
    }
