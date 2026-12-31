# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Interfaz comun de adaptadores de runtime para modelos no-GGUF (F4)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


class AdaptadorRuntimeNoGGUF(Protocol):
    """Contrato unificado (cargar, ejecutar, medir, liberar_ram) para runtimes no-GGUF."""

    runtime_id: str

    def cargar(self, ruta_modelo: str, config_hw: dict[str, Any]) -> dict[str, Any]: ...
    def ejecutar(self, entrada: dict[str, Any]) -> dict[str, Any]: ...
    def medir(self, casos: list[dict[str, Any]]) -> dict[str, Any]: ...
    def liberar_ram(self) -> None: ...


@dataclass(frozen=True)
class DescriptorRuntimeNoGGUF:
    id: str
    familia: str
    modalidad: str
    backends: tuple[str, ...]
    formatos: tuple[str, ...]
    notas: str = ""
    metricas_clave: tuple[str, ...] = field(default_factory=tuple)


CATALOGO_RUNTIMES_NO_GGUF: dict[str, DescriptorRuntimeNoGGUF] = {
    "kokoro": DescriptorRuntimeNoGGUF(
        id="kokoro",
        familia="Kokoro",
        modalidad="tts",
        backends=("onnxruntime", "pytorch"),
        formatos=("onnx", "pt", "safetensors"),
        notas="Sintesis TTS ligera determinista/local.",
        metricas_clave=("wer_roundtrip_pct", "rtf", "ram_pico_mb"),
    ),
    "chatterbox": DescriptorRuntimeNoGGUF(
        id="chatterbox",
        familia="Chatterbox",
        modalidad="tts_clonacion",
        backends=("pytorch", "diffusers/transformers"),
        formatos=("safetensors", "pt"),
        notas="TTS y clonacion de voz expresiva.",
        metricas_clave=("wer_roundtrip_pct", "similitud_timbre", "rtf", "vram_pico_mb"),
    ),
    "f5-tts": DescriptorRuntimeNoGGUF(
        id="f5-tts",
        familia="F5-TTS",
        modalidad="tts_clonacion",
        backends=("pytorch", "onnxruntime"),
        formatos=("safetensors", "pt", "onnx"),
        notas="Clonacion de voz con referencia corta.",
        metricas_clave=("wer_roundtrip_pct", "similitud_timbre", "rtf", "vram_pico_mb"),
    ),
    "ace-step": DescriptorRuntimeNoGGUF(
        id="ace-step",
        familia="ACE-Step",
        modalidad="musica",
        backends=("diffusers/transformers", "pytorch"),
        formatos=("safetensors", "pt"),
        notas="Generacion musical local.",
        metricas_clave=("duracion_s", "ratio_silencio", "clipping_ratio", "bpm_est"),
    ),
    "musicgen": DescriptorRuntimeNoGGUF(
        id="musicgen",
        familia="MusicGen",
        modalidad="musica",
        backends=("diffusers/transformers", "pytorch"),
        formatos=("safetensors", "pt"),
        notas="Generacion de musica/audio condicionado por texto.",
        metricas_clave=("duracion_s", "ratio_silencio", "clipping_ratio", "latencia_s"),
    ),
    "flux": DescriptorRuntimeNoGGUF(
        id="flux",
        familia="FLUX",
        modalidad="imagen",
        backends=("sd.cpp", "diffusers/transformers"),
        formatos=("gguf", "safetensors"),
        notas="Generacion de imagen de alta calidad.",
        metricas_clave=("latencia_s", "pasos_por_s", "vram_pico_mb", "ocr_texto_pct"),
    ),
}


def listar_runtimes_no_gguf() -> list[dict[str, Any]]:
    """Lista los descriptores de runtime no-GGUF soportados por contrato."""
    return [
        {
            "id": d.id,
            "familia": d.familia,
            "modalidad": d.modalidad,
            "backends": list(d.backends),
            "formatos": list(d.formatos),
            "notas": d.notas,
            "metricas_clave": list(d.metricas_clave),
        }
        for d in CATALOGO_RUNTIMES_NO_GGUF.values()
    ]
