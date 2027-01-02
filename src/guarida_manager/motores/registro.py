# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Registro declarativo de motores de inferencia y deteccion de estado en disco."""

from __future__ import annotations

import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from guarida_manager import DIRECTORIO_BINARIOS_CPU, DIRECTORIO_BINARIOS_GPU, DIRECTORIO_HERRAMIENTAS


@dataclass(frozen=True)
class DefinicionMotor:
    id: str
    nombre: str
    tipos_modelo: tuple[str, ...]
    binarios_win: tuple[str, ...]
    binarios_unix: tuple[str, ...]
    repo_origen: str
    formatos: tuple[str, ...]
    soporta_barrido_hw: bool
    estado_integracion: str
    descripcion: str
    notas_hardware: str
    descargable_auto: bool = True
    motivo_no_descargable: str = ""


CATALOGO_MOTORES: dict[str, DefinicionMotor] = {
    "llama-server": DefinicionMotor(
        id="llama-server",
        nombre="llama-server (llama.cpp)",
        tipos_modelo=("generativo", "embedding", "vision"),
        binarios_win=("llama-server.exe",),
        binarios_unix=("llama-server",),
        repo_origen="ggml-org/llama.cpp",
        formatos=("gguf",),
        soporta_barrido_hw=True,
        estado_integracion="activo",
        descripcion="Motor principal de texto, codigo y embeddings con aceleracion Vulkan/CUDA/CPU.",
        notas_hardware="Optimiza ngl, ctx_size, batch, ubatch, flash_attn, kv_cache y threads.",
    ),
    "llama-mllama": DefinicionMotor(
        id="llama-mllama",
        nombre="Backend mllama (Llama 3.2 Vision)",
        tipos_modelo=("mllama",),
        binarios_win=("llama-mllama-server.exe", "llama-mtmd-cli.exe"),
        binarios_unix=("llama-mllama-server", "llama-mtmd-cli"),
        repo_origen="ggml-org/llama.cpp",
        formatos=("gguf",),
        soporta_barrido_hw=True,
        estado_integracion="pendiente_binario_verificado",
        descripcion="Backend aislado para arquitectura multimodal 'mllama' no soportada por build 13801.",
        notas_hardware="Requiere URL y SHA-256 verificados de una build compatible con mllama.",
    ),
    "stable-diffusion-cpp": DefinicionMotor(
        id="stable-diffusion-cpp",
        nombre="stable-diffusion.cpp (sd-cli / sd-server)",
        tipos_modelo=("difusion",),
        binarios_win=("sd-server.exe", "sd-cli.exe", "sd.exe"),
        binarios_unix=("sd-server", "sd-cli", "sd"),
        repo_origen="leejet/stable-diffusion.cpp",
        formatos=("gguf", "safetensors", "ckpt"),
        soporta_barrido_hw=True,
        estado_integracion="pendiente_binario_verificado",
        descripcion="Motor offline de generacion de imagen por difusion (p. ej. Realistic Vision HyperVAE).",
        notas_hardware="Optimiza backend Vulkan/CUDA/CPU, tiled VAE, steps, resolucion y threads.",
    ),
    "asr-dedicado": DefinicionMotor(
        id="asr-dedicado",
        nombre="Motor ASR Dedicado (Voz a Texto)",
        tipos_modelo=("asr",),
        binarios_win=("whisper-cli.exe", "sherpa-onnx-offline.exe"),
        binarios_unix=("whisper-cli", "sherpa-onnx-offline"),
        repo_origen="k2-fsa/sherpa-onnx",
        formatos=("onnx", "gguf", "nemo"),
        soporta_barrido_hw=True,
        estado_integracion="pendiente_binario_verificado",
        descripcion="Motor especializado en reconocimiento de voz y streaming ASR (Parakeet / Nemotron ASR).",
        notas_hardware="Optimiza threads, chunk_ms, beam_size y proveedor CPU/GPU (RTF < 1.0).",
    ),
    "ocr-dedicado": DefinicionMotor(
        id="ocr-dedicado",
        nombre="Motor OCR Dedicado (DeepSeek-OCR · Ollama portable)",
        tipos_modelo=("ocr",),
        binarios_win=("ollama.exe", "ocr-runner.exe"),
        binarios_unix=("ollama", "ocr-runner"),
        repo_origen="ollama/ollama",
        formatos=("gguf", "safetensors", "onnx"),
        soporta_barrido_hw=True,
        estado_integracion="activo_descargable",
        descripcion="Motor portable Ollama para arquitectura 'deepseekocr' (DeepSeek-OCR GGUF) y extraccion de texto, tablas y documentos.",
        notas_hardware="Optimiza num_thread, num_gpu, resolucion de entrada y max_tokens en instancia local aislada.",
        descargable_auto=True,
        motivo_no_descargable="",
    ),
}


def es_modelo_vl(
    modelo_id: str,
    categoria: Optional[str] = None,
    filename: Optional[str] = None,
    nombre_legible: Optional[str] = None,
) -> bool:
    """Detecta modelos Vision-Language (VL) capaces de pruebas de texto y de imagen/vision."""
    cat = str(categoria or "").strip().lower()
    if cat in {"vision", "vl", "vlm"}:
        return True
    blob = " ".join(str(x or "").lower() for x in (modelo_id, filename, nombre_legible))
    if any(k in blob for k in ("deepseek-ocr", "deepseekocr", "realisticvision", "realistic_vision", "realistic-vision")):
        return False
    return any(k in blob for k in ("-vl", "_vl", "vl-", "vision", "llava", "moondream", "mllama", "pixtral", "visionpsy"))


def resolver_motor_para_modelo(
    modelo_id: str,
    categoria: Optional[str] = None,
    filename: Optional[str] = None,
    nombre_legible: Optional[str] = None,
) -> DefinicionMotor:
    """Asigna el motor mas adecuado segun categoria y firma del modelo."""
    cat = str(categoria or "").strip().lower()
    blob = " ".join(str(x or "").lower() for x in (modelo_id, filename, nombre_legible))

    if cat in {"image", "imagen", "difusion", "diffusion"} or any(
        k in blob for k in ("realisticvision", "realistic_vision", "realistic-vision", "stable-diffusion", "stable_diffusion", "sdxl", "flux", "hypervae")
    ):
        return CATALOGO_MOTORES["stable-diffusion-cpp"]
    if cat in {"audio", "tts", "asr"} or any(
        k in blob for k in ("asr", "parakeet", "whisper", "transcribe", "tts", "kokoro")
    ):
        return CATALOGO_MOTORES["asr-dedicado"]
    if cat == "ocr" or any(k in blob for k in ("deepseek-ocr", "deepseekocr")):
        return CATALOGO_MOTORES["ocr-dedicado"]
    if "llama3.2-vision" in blob or "mllama" in blob:
        return CATALOGO_MOTORES["llama-mllama"]
    return CATALOGO_MOTORES["llama-server"]


def _buscar_binario_local(motor: DefinicionMotor, raices: tuple[Path, ...]) -> Optional[Path]:
    nombres = motor.binarios_win if platform.system() == "Windows" else motor.binarios_unix
    for raiz in raices:
        if not raiz.exists():
            continue
        for nombre in nombres:
            cand = raiz / nombre
            if cand.is_file():
                return cand
            sub_dir = raiz / motor.id
            if sub_dir.is_dir():
                sub = sub_dir / nombre
                if sub.is_file():
                    return sub
                # Soportar archivos extraidos con subcarpeta raiz (p. ej. sherpa-onnx-.../bin/sherpa-onnx-offline.exe)
                for match in sub_dir.rglob(nombre):
                    if match.is_file():
                        return match
    return None


def listar_motores_con_estado(raices_busqueda: Optional[tuple[Path, ...]] = None) -> list[dict[str, Any]]:
    """Devuelve el estado real de instalacion de todos los motores registrados."""
    raices = raices_busqueda or (
        Path(DIRECTORIO_BINARIOS_GPU),
        Path(DIRECTORIO_BINARIOS_CPU),
        Path(DIRECTORIO_HERRAMIENTAS),
    )
    salida: list[dict[str, Any]] = []
    for motor in CATALOGO_MOTORES.values():
        ruta = _buscar_binario_local(motor, raices)
        salida.append(
            {
                "id": motor.id,
                "nombre": motor.nombre,
                "tipos_modelo": list(motor.tipos_modelo),
                "repo_origen": motor.repo_origen,
                "formatos": list(motor.formatos),
                "soporta_barrido_hw": motor.soporta_barrido_hw,
                "estado_integracion": motor.estado_integracion,
                "instalado": ruta is not None,
                "ruta_binario": str(ruta) if ruta else None,
                "descripcion": motor.descripcion,
                "notas_hardware": motor.notas_hardware,
                "descargable_auto": motor.descargable_auto,
                "motivo_no_descargable": motor.motivo_no_descargable,
            }
        )
    return salida
