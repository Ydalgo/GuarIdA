# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Planificador comun de barrido por hardware y baterias de test para motores no-LLM."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class ResultadoBarridoMotor:
    motor_id: str
    modelo_id: str
    exito: bool
    config_optima: dict[str, Any] = field(default_factory=dict)
    metricas: dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


def generar_plan_barrido_hardware(
    motor_id: str,
    *,
    nucleos_cpu: int = 8,
    ram_total_gb: float = 16.0,
    vram_gb: float = 0.0,
    tamano_gb: float = 0.0,
    tiene_gpu: bool = False,
) -> list[dict[str, Any]]:
    """Genera candidatos ordenados de prueba de hardware segun motor y equipo."""
    hilos = max(1, int(nucleos_cpu))
    hilos_med = max(1, hilos // 2)
    cabe_en_vram = tiene_gpu and vram_gb > 0 and tamano_gb > 0 and (tamano_gb * 1.25 <= vram_gb)

    if motor_id == "stable-diffusion-cpp":
        candidatos = [
            {
                "etapa": "baseline_cpu",
                "backend": "cpu",
                "threads": hilos,
                "width": 512,
                "height": 512,
                "steps": 4,
                "vae_tiling": True,
            },
            {
                "etapa": "cpu_calidad_8steps",
                "backend": "cpu",
                "threads": hilos,
                "width": 512,
                "height": 512,
                "steps": 8,
                "vae_tiling": True,
            },
        ]
        if tiene_gpu:
            candidatos.insert(
                0,
                {
                    "etapa": "gpu_rapida_512",
                    "backend": "gpu",
                    "threads": hilos_med,
                    "width": 512,
                    "height": 512,
                    "steps": 4,
                    "vae_tiling": not cabe_en_vram,
                },
            )
            if ram_total_gb >= 16:
                candidatos.append(
                    {
                        "etapa": "gpu_calidad_768",
                        "backend": "gpu",
                        "threads": hilos_med,
                        "width": 768,
                        "height": 768,
                        "steps": 8,
                        "vae_tiling": True,
                    }
                )
        return candidatos

    if motor_id == "llama-mllama":
        candidatos = [
            {"etapa": "cpu_base", "ngl": 0, "ctx_size": 2048, "kv_cache": "q8_0", "threads": hilos},
        ]
        if tiene_gpu:
            ngl_opt = 99 if cabe_en_vram else 16
            candidatos.insert(
                0,
                {"etapa": "gpu_mllama", "ngl": ngl_opt, "ctx_size": 4096, "kv_cache": "q8_0", "threads": hilos_med},
            )
        return candidatos

    if motor_id == "asr-dedicado":
        return [
            {"etapa": "cpu_low_latency", "provider": "cpu", "threads": hilos_med, "chunk_ms": 500, "beam_size": 1},
            {"etapa": "cpu_precision", "provider": "cpu", "threads": hilos, "chunk_ms": 1500, "beam_size": 4},
        ]

    if motor_id == "ocr-dedicado":
        candidatos = [
            {"etapa": "cpu_doc_base", "device": "cpu", "threads": hilos, "max_pixels": 1024 * 1024, "max_tokens": 1024},
        ]
        if tiene_gpu:
            candidatos.insert(
                0,
                {"etapa": "gpu_doc_hd", "device": "gpu", "threads": hilos_med, "max_pixels": 1280 * 1280, "max_tokens": 2048},
            )
        return candidatos

    return [{"etapa": "cpu_base", "ngl": 0, "ctx_size": 2048, "threads": hilos}]


def definir_bateria_tests_motor(motor_id: str) -> list[dict[str, Any]]:
    """Define las metricas y escenarios de validacion para cada motor especializado."""
    if motor_id == "stable-diffusion-cpp":
        return [
            {
                "id": "sd_arranque",
                "nombre": "Carga y arranque del modelo",
                "metricas": ["tiempo_arranque_s", "vram_min_mb", "ram_pico_mb"],
            },
            {
                "id": "sd_512_hypervae",
                "nombre": "Generación 512x512 (4 steps HyperVAE)",
                "metricas": ["latencia_s", "pasos_por_s", "vram_pico_mb", "imagen_valida_png"],
            },
            {
                "id": "sd_consistencia_seed",
                "nombre": "Reproducibilidad con seed fija y rango dinámico",
                "metricas": ["no_nan_ok", "entropia_ok", "consistencia_seed_pct"],
            },
        ]
    if motor_id == "llama-mllama":
        return [
            {"id": "mllama_arranque", "nombre": "Carga multimodal mllama", "metricas": ["tiempo_arranque_s", "vram_min_mb"]},
            {"id": "mllama_qa_visual", "nombre": "Comprensión visual básica", "metricas": ["precision_pct", "tok_s", "ttft_ms"]},
            {"id": "mllama_ocr_corto", "nombre": "Lectura de texto en imagen", "metricas": ["cer_pct", "fidelidad_pct"]},
        ]
    if motor_id == "asr-dedicado":
        return [
            {"id": "asr_rtf", "nombre": "Factor de tiempo real (RTF)", "metricas": ["rtf", "latencia_primer_chunk_ms"]},
            {"id": "asr_wer", "nombre": "Exactitud de transcripción (WER)", "metricas": ["wer_pct", "ram_pico_mb"]},
        ]
    if motor_id == "ocr-dedicado":
        return [
            {"id": "ocr_texto", "nombre": "Extracción de texto limpio", "metricas": ["cer_pct", "wer_pct", "latencia_pagina_s"]},
            {"id": "ocr_tablas_json", "nombre": "Extracción estructurada de tablas/JSON", "metricas": ["json_valido_pct", "vram_pico_mb"]},
        ]
    return []
