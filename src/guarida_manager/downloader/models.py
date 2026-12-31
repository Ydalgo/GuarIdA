# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import hmac
import logging
import os
import re
import shutil
import struct
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager import (
    DIRECTORIO_MODELOS,
    resolver_directorio_embeddings_guarida,
    resolver_directorio_modelos_guarida,
)
from guarida_manager.cache import (
    ConfiguracionOptimaRegistro,
    GestorCache,
    ModeloRegistro,
)
from guarida_manager.downloader.compliance import (
    EvaluacionCumplimiento,
    GestorCumplimientoNormativo,
    RegionNormativa,
)
from guarida_manager.downloader.core import DescargaCanceladaError, DescargadorSeguro, calcular_sha256_archivo

logger = logging.getLogger(__name__)


def validar_repo_hf(repo: str) -> str:
    """Valida y sanea el identificador del repositorio de Hugging Face."""
    repo = repo.strip()
    partes = repo.split("/")
    if len(partes) != 2 or not partes[0] or not partes[1]:
        raise ValueError(
            f"Identificador de repositorio Hugging Face inválido: '{repo}'. Formato requerido: 'usuario_u_org/nombre_repo'"
        )
    for parte in partes:
        if not re.match(r"^[a-zA-Z0-9_\-\.]+$", parte) or ".." in parte:
            raise ValueError(f"Caracteres no permitidos o path traversal en repositorio Hugging Face: '{repo}'")
    return repo


def validar_filename_hf(filename: str) -> str:
    """Valida y sanea el nombre de archivo del modelo GGUF o Safetensors evitando path traversal."""
    filename = filename.strip()
    if "/" in filename or "\\" in filename or ".." in filename or Path(filename).name != filename:
        raise ValueError(f"Ruta o nombre de archivo sospechoso (intento de path traversal): '{filename}'")
    if not re.match(r"^[a-zA-Z0-9_\-\.]+\.(gguf|safetensors|bin|pt)$", filename, re.IGNORECASE):
        raise ValueError(
            f"Nombre de archivo de modelo no válido. Debe tener extensión .gguf, .safetensors, .bin o .pt: '{filename}'"
        )
    return filename


def validar_revision_hf(revision: Optional[str]) -> str:
    """Valida la revisión, rama o commit SHA de Hugging Face."""
    if not revision or not revision.strip():
        return "main"
    rev = revision.strip()
    if "/" in rev or "\\" in rev or ".." in rev or not re.match(r"^[a-zA-Z0-9_\-\.]+$", rev):
        raise ValueError(f"Identificador de revisión no válido: '{rev}'")
    return rev


@dataclass(frozen=True)
class DefinicionModeloCatalogo:
    id: str
    nombre_legible: str
    categoria: str                 # "coder", "chat", "redaccion", "uncensored", "embedding", "general"
    cuantizacion: str              # "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K", etc.
    idiomas_destacados: str        # "es, en", "multilingüe", "código"
    repo_hf: str
    filename: str
    tamano_gb: float
    ram_minima_gb: float
    ram_recomendada_gb: float
    licencia: str
    training_summary_url: Optional[str]
    copyright_compliant: bool
    es_sin_censura: bool
    descripcion: str
    sha256_esperado: Optional[str] = None
    revision: str = "main"
    formato: str = "gguf"  # "gguf", "safetensors", "pytorch"
    mmproj_filename: Optional[str] = None
    es_escritor: bool = False


class CatalogoModelos:
    """Catálogo flexible y multirrol de modelos auditados y personalizables."""

    MODELOS: dict[str, DefinicionModeloCatalogo] = {
        # =========================================================================
        # 1. ROL CODER (PROGRAMACIÓN Y GENERACIÓN DE PARCHES)
        # =========================================================================
        "qwen2.5-coder-7b-q5": DefinicionModeloCatalogo(
            id="qwen2.5-coder-7b-q5",
            nombre_legible="Qwen2.5-Coder 7B (Q5_K_M - Alta Fidelidad)",
            categoria="coder",
            cuantizacion="Q5_K_M",
            idiomas_destacados="código, en, es",
            repo_hf="Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
            filename="qwen2.5-coder-7b-instruct-q5_k_m.gguf",
            tamano_gb=5.40,
            ram_minima_gb=10.0,
            ram_recomendada_gb=16.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Máxima precisión sintáctica para generación de código complejo. Recomendado con >16 GB RAM.",
        ),
        "qwen2.5-coder-7b-q4": DefinicionModeloCatalogo(
            id="qwen2.5-coder-7b-q4",
            nombre_legible="Qwen2.5-Coder 7B (Q4_K_M - Estándar Equilibrado)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, en, es",
            repo_hf="Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
            filename="qwen2.5-coder-7b-instruct-q4_k_m.gguf",
            tamano_gb=4.68,
            ram_minima_gb=8.0,
            ram_recomendada_gb=16.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Estándar óptimo de inferencia local. Soporta 32k contexto y tool calling estructurado.",
        ),
        "qwen2.5-coder-7b-q3": DefinicionModeloCatalogo(
            id="qwen2.5-coder-7b-q3",
            nombre_legible="Qwen2.5-Coder 7B (Q3_K_M - Ahorro de VRAM)",
            categoria="coder",
            cuantizacion="Q3_K_M",
            idiomas_destacados="código, en, es",
            repo_hf="Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
            filename="qwen2.5-coder-7b-instruct-q3_k_m.gguf",
            tamano_gb=3.74,
            ram_minima_gb=6.5,
            ram_recomendada_gb=12.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Reduce consumo de memoria para permitir contextos de 32k tokens en APUs de 16 GB.",
        ),
        "qwen2.5-coder-0.5b-q4": DefinicionModeloCatalogo(
            id="qwen2.5-coder-0.5b-q4",
            nombre_legible="Qwen2.5-Coder 0.5B (Q4_K_M - Ultraligero CPU)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, es, en",
            repo_hf="Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF",
            filename="qwen2.5-coder-0.5b-instruct-q4_k_m.gguf",
            tamano_gb=0.39,
            ram_minima_gb=1.5,
            ram_recomendada_gb=3.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo de código ultracompacto para hardware muy modesto o ejecución ultra-rápida en CPU.",
        ),
        "qwen2.5-coder-1.5b-q4": DefinicionModeloCatalogo(
            id="qwen2.5-coder-1.5b-q4",
            nombre_legible="Qwen2.5-Coder 1.5B (Q4_K_M - Ultraligero)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, en, es",
            repo_hf="Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF",
            filename="qwen2.5-coder-1.5b-instruct-q4_k_m.gguf",
            tamano_gb=1.10,
            ram_minima_gb=3.5,
            ram_recomendada_gb=8.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Para PCs muy modestos o tareas de autocompletado rápido sin saturar la GPU.",
        ),
        "deepseek-coder-1.3b-q4": DefinicionModeloCatalogo(
            id="deepseek-coder-1.3b-q4",
            nombre_legible="DeepSeek-Coder 1.3B (Q4_K_M)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, en",
            repo_hf="TheBloke/deepseek-coder-1.3b-instruct-GGUF",
            filename="deepseek-coder-1.3b-instruct.Q4_K_M.gguf",
            tamano_gb=0.87,
            ram_minima_gb=3.0,
            ram_recomendada_gb=6.0,
            licencia="deepseek-license",
            training_summary_url="https://huggingface.co/deepseek-ai/deepseek-coder-1.3b-instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo alternativo rápido para pruebas sintácticas unitarias.",
        ),
        "qwen2.5-coder-3b-q4": DefinicionModeloCatalogo(
            id="qwen2.5-coder-3b-q4",
            nombre_legible="Qwen2.5-Coder 3B (Q4_K_M - Paso Intermedio)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, es, en",
            repo_hf="Qwen/Qwen2.5-Coder-3B-Instruct-GGUF",
            filename="qwen2.5-coder-3b-instruct-q4_k_m.gguf",
            tamano_gb=1.95,
            ram_minima_gb=4.5,
            ram_recomendada_gb=8.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Excelente equilibrio intermedio entre 1.5B y 7B para portátiles con memoria moderada.",
        ),
        "qwen3-8b-q4": DefinicionModeloCatalogo(
            id="qwen3-8b-q4",
            nombre_legible="Qwen3 8B (Q4_K_M - Generación Código y Razonamiento)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, es, en",
            repo_hf="Qwen/Qwen3-8B-GGUF",
            filename="Qwen3-8B-Q4_K_M.gguf",
            tamano_gb=5.03,
            ram_minima_gb=8.5,
            ram_recomendada_gb=16.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen3-8B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Arquitectura Qwen3 de última generación para código, AST y resolución algorítmica.",
        ),
        "qwen3-4b-q4": DefinicionModeloCatalogo(
            id="qwen3-4b-q4",
            nombre_legible="Qwen3 4B (Q4_K_M - Punto Dulce iGPU Intel/AMD)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, es, en",
            repo_hf="Qwen/Qwen3-4B-GGUF",
            filename="Qwen3-4B-Q4_K_M.gguf",
            tamano_gb=2.50,
            ram_minima_gb=5.0,
            ram_recomendada_gb=8.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen3-4B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Equilibrio ideal velocidad/calidad para gráficas integradas (Iris Xe / Radeon) con contexto amplio.",
        ),
        "qwen3-30b-a3b-q4": DefinicionModeloCatalogo(
            id="qwen3-30b-a3b-q4",
            nombre_legible="Qwen3-30B-A3B MoE (Q4_K_M - 3B Activos con --n-cpu-moe)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, es, en",
            repo_hf="Qwen/Qwen3-30B-A3B-GGUF",
            filename="Qwen3-30B-A3B-Q4_K_M.gguf",
            tamano_gb=17.30,
            ram_minima_gb=20.0,
            ram_recomendada_gb=32.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen3-30B-A3B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo MoE de 30B que solo activa 3B por token; permite descargar expertos a RAM con --n-cpu-moe.",
        ),
        "qwen2.5-coder-14b-q4": DefinicionModeloCatalogo(
            id="qwen2.5-coder-14b-q4",
            nombre_legible="Qwen2.5-Coder 14B (Q4_K_M - Alta Capacidad y Refactorización)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, es, en",
            repo_hf="Qwen/Qwen2.5-Coder-14B-Instruct-GGUF",
            filename="qwen2.5-coder-14b-instruct-q4_k_m.gguf",
            tamano_gb=8.99,
            ram_minima_gb=14.0,
            ram_recomendada_gb=24.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-Coder-14B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Rendimiento excepcional en código complejo, arquitectura multi-archivo y refactorizaciones.",
        ),
        "qwen2.5-coder-32b-q4": DefinicionModeloCatalogo(
            id="qwen2.5-coder-32b-q4",
            nombre_legible="Qwen2.5-Coder 32B (Q4_K_M - Buque Insignia Código)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, es, en",
            repo_hf="Qwen/Qwen2.5-Coder-32B-Instruct-GGUF",
            filename="qwen2.5-coder-32b-instruct-q4_k_m.gguf",
            tamano_gb=19.85,
            ram_minima_gb=24.0,
            ram_recomendada_gb=36.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-Coder-32B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo insignia de programación con nivel competitivo frente a modelos cerrados punteros.",
        ),
        "deepseek-r1-distill-qwen-7b-q4": DefinicionModeloCatalogo(
            id="deepseek-r1-distill-qwen-7b-q4",
            nombre_legible="DeepSeek-R1 Distill Qwen 7B (Q4_K_M - Razonamiento 7B)",
            categoria="reasoning",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, razonamiento, es, en",
            repo_hf="bartowski/DeepSeek-R1-Distill-Qwen-7B-GGUF",
            filename="DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf",
            tamano_gb=4.68,
            ram_minima_gb=8.0,
            ram_recomendada_gb=16.0,
            licencia="mit",
            training_summary_url="https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Especialista en Razonamiento CoT (<think>). Deducción analítica profunda antes de emitir respuesta.",
        ),
        "deepseek-r1-distill-qwen-14b-q4": DefinicionModeloCatalogo(
            id="deepseek-r1-distill-qwen-14b-q4",
            nombre_legible="DeepSeek-R1 Distill Qwen 14B (Q4_K_M - Razonamiento Puro 14B)",
            categoria="reasoning",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, razonamiento, es, en",
            repo_hf="bartowski/DeepSeek-R1-Distill-Qwen-14B-GGUF",
            filename="DeepSeek-R1-Distill-Qwen-14B-Q4_K_M.gguf",
            tamano_gb=8.98,
            ram_minima_gb=14.0,
            ram_recomendada_gb=24.0,
            licencia="mit",
            training_summary_url="https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-14B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Destilación de DeepSeek-R1 para razonamiento exhaustivo, síntesis profunda y deducción lógica a partir de referencias.",
        ),
        "codestral-22b-q4": DefinicionModeloCatalogo(
            id="codestral-22b-q4",
            nombre_legible="Codestral 22B (Q4_K_M - Ventana 32k Mistral)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, 80+ lenguajes, es, en",
            repo_hf="bartowski/Codestral-22B-v0.1-GGUF",
            filename="Codestral-22B-v0.1-Q4_K_M.gguf",
            tamano_gb=13.50,
            ram_minima_gb=18.0,
            ram_recomendada_gb=32.0,
            licencia="mnpl",
            training_summary_url="https://huggingface.co/mistralai/Codestral-22B-v0.1",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo de Mistral especializado en programación con soporte nativo de fill-in-the-middle y 32k contexto.",
        ),
        # =========================================================================
        # NUEVA GENERACIÓN: QWEN4, QWEN3.8, GLM-4.7, GEMMA 4, GPT-OSS, MINISTRAL 3, MINICPM5
        # =========================================================================
        "qwen4-35b-a3b-q4": DefinicionModeloCatalogo(
            id="qwen4-35b-a3b-q4",
            nombre_legible="Qwen4-35B-A3B MoE (Q4_K_M - 3B Activos, 1M Contexto, Visión)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, razonamiento, visión, es, en",
            repo_hf="bartowski/Qwen4-35B-A3B-GGUF",
            filename="Qwen4-35B-A3B-Q4_K_M.gguf",
            tamano_gb=25.00,
            ram_minima_gb=28.0,
            ram_recomendada_gb=36.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen4-35B-A3B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="MoE 35B (~3B activos) con visión y contexto hasta 1M. Excelente para razonamiento, programación y agentes.",
        ),
        "qwen4-9b-a3b-q4": DefinicionModeloCatalogo(
            id="qwen4-9b-a3b-q4",
            nombre_legible="Qwen4-9B-A3B MoE (Q4_K_M - 3B Activos, Compacto)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, razonamiento, en, es",
            repo_hf="Theunixroot/Qwen4-9B-A3B",
            filename="Qwen4-9B-v3-Q4_K_M.gguf",
            tamano_gb=5.23,
            ram_minima_gb=8.0,
            ram_recomendada_gb=12.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Theunixroot/Qwen4-9B-A3B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="MoE compacto de 9B (~3B activos, 48 expertos/capa) podado y recuperado desde Qwen4-35B-A3B. Requiere llama.cpp con arquitectura qwen4exp.",
        ),
        "qwen3.8-27b-q4": DefinicionModeloCatalogo(
            id="qwen3.8-27b-q4",
            nombre_legible="Qwen3.8-27B Denso (Q4_K_M - Equilibrio General)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, razonamiento, es, en",
            repo_hf="unsloth/Qwen3.8-27B-GGUF",
            filename="Qwen3.8-27B-UD-Q4_K_M.gguf",
            tamano_gb=16.50,
            ram_minima_gb=20.0,
            ram_recomendada_gb=28.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen3.8-27B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo denso de 27B para programación, razonamiento y tareas complejas cuando prima la calidad.",
        ),
        "glm-4.7-flash-q4": DefinicionModeloCatalogo(
            id="glm-4.7-flash-q4",
            nombre_legible="GLM-4.7-Flash MoE (Q4_K_M - 3B Activos, Agentes)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, herramientas, agentes, en, zh",
            repo_hf="zai-org/GLM-4.7-Flash-GGUF",
            filename="GLM-4.7-Flash-Q4_K_M.gguf",
            tamano_gb=18.50,
            ram_minima_gb=22.0,
            ram_recomendada_gb=32.0,
            licencia="mit",
            training_summary_url="https://huggingface.co/zai-org/GLM-4.7-Flash",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="MoE de ~30B (~3B activos) especialmente optimizado para programación, tool calling y agentes.",
        ),
        "gemma-4-26b-a4b-q4": DefinicionModeloCatalogo(
            id="gemma-4-26b-a4b-q4",
            nombre_legible="Gemma 4 26B-A4B MoE (Q4_K_M - 3.8B Activos, Multimodal)",
            categoria="vision",
            cuantizacion="Q4_K_M",
            idiomas_destacados="multimodal, visión, es, en",
            repo_hf="unsloth/gemma-4-26B-A4B-it-GGUF",
            filename="gemma-4-26B-A4B-it-Q4_K_M.gguf",
            tamano_gb=16.00,
            ram_minima_gb=20.0,
            ram_recomendada_gb=28.0,
            licencia="gemma",
            training_summary_url="https://huggingface.co/google/gemma-4-26B-A4B-it",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="MoE de 26B (~3.8B activos) con gran equilibrio entre velocidad, comprensión y capacidades multimodales.",
        ),
        "gpt-oss-20b-mxfp4": DefinicionModeloCatalogo(
            id="gpt-oss-20b-mxfp4",
            nombre_legible="gpt-oss-20b MoE (MXFP4 - 3.6B Activos, Apache 2.0)",
            categoria="chat",
            cuantizacion="MXFP4",
            idiomas_destacados="razonamiento, herramientas, es, en",
            repo_hf="openai/gpt-oss-20b-GGUF",
            filename="gpt-oss-20b-MXFP4.gguf",
            tamano_gb=12.10,
            ram_minima_gb=16.0,
            ram_recomendada_gb=24.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/openai/gpt-oss-20b",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="MoE de 21B (~3.6B activos) en formato MXFP4 ideal para razonamiento, herramientas y asistentes locales.",
        ),
        "ministral-3-14b-q4": DefinicionModeloCatalogo(
            id="ministral-3-14b-q4",
            nombre_legible="Ministral 3 14B (Q4_K_M - Compacto)",
            categoria="chat",
            cuantizacion="Q4_K_M",
            idiomas_destacados="multilingüe, es, en, fr",
            repo_hf="mistralai/Ministral-3-14B-Instruct-GGUF",
            filename="Ministral-3-14B-Instruct-Q4_K_M.gguf",
            tamano_gb=9.00,
            ram_minima_gb=12.0,
            ram_recomendada_gb=16.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/mistralai/Ministral-3-14B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo compacto de 14B para ejecución local con recursos moderados, asistentes generales y tareas diarias.",
            es_escritor=True,
        ),
        "minicpm5-15b-a2.5b-q4": DefinicionModeloCatalogo(
            id="minicpm5-15b-a2.5b-q4",
            nombre_legible="MiniCPM5-15B-A2.5B MoE (Q4_K_M - 2.5B Activos)",
            categoria="chat",
            cuantizacion="Q4_K_M",
            idiomas_destacados="multilingüe, es, en, zh",
            repo_hf="openbmb/MiniCPM5-15B-A2.5B-GGUF",
            filename="MiniCPM5-15B-A2.5B-Q4_K_M.gguf",
            tamano_gb=9.50,
            ram_minima_gb=12.0,
            ram_recomendada_gb=16.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="MoE de 15B (2.5B activos) de bajo coste de inferencia. Verificar compatibilidad de runtime y cuantización.",
        ),
        "deepseek-r1-distill-qwen-32b-q4": DefinicionModeloCatalogo(
            id="deepseek-r1-distill-qwen-32b-q4",
            nombre_legible="DeepSeek-R1-Distill-Qwen-32B (Q4_K_M - Especialista Razonamiento)",
            categoria="reasoning",
            cuantizacion="Q4_K_M",
            idiomas_destacados="razonamiento, matemáticas, código, es, en",
            repo_hf="bartowski/DeepSeek-R1-Distill-Qwen-32B-GGUF",
            filename="DeepSeek-R1-Distill-Qwen-32B-Q4_K_M.gguf",
            tamano_gb=20.00,
            ram_minima_gb=24.0,
            ram_recomendada_gb=32.0,
            licencia="mit",
            training_summary_url="https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-32B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Especializado en razonamiento profundo, matemáticas, resolución de problemas y análisis.",
        ),
        "qwen3-coder-next-80b-a3b-q4": DefinicionModeloCatalogo(
            id="qwen3-coder-next-80b-a3b-q4",
            nombre_legible="Qwen3-Coder-Next 80B MoE (Q4_K_M - 3B Activos, Agentes Dev)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, agentes, terminal, es, en",
            repo_hf="Qwen/Qwen3-Coder-Next-GGUF",
            filename="Qwen3-Coder-Next-Q4_K_M.gguf",
            tamano_gb=48.00,
            ram_minima_gb=56.0,
            ram_recomendada_gb=64.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen3-Coder-Next",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Especializado en programación y agentes de desarrollo sobre repositorios y terminal. Requiere mucha RAM.",
        ),
        "gemma-4-12b-q4": DefinicionModeloCatalogo(
            id="gemma-4-12b-q4",
            nombre_legible="Gemma 4 12B Denso (Q4_K_M - Redacción y Asistente)",
            categoria="redaccion",
            cuantizacion="Q4_K_M",
            idiomas_destacados="multilingüe, clasificación, es, en",
            repo_hf="bartowski/gemma-4-12B-it-GGUF",
            filename="gemma-4-12B-it-Q4_K_M.gguf",
            tamano_gb=7.50,
            ram_minima_gb=10.0,
            ram_recomendada_gb=16.0,
            licencia="gemma",
            training_summary_url="https://huggingface.co/google/gemma-4-12b-it",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Alternativa densa ideal para redacción natural en español, síntesis de textos y asistentes permanentes.",
            es_escritor=True,
        ),
        "qwen2.5-coder-32b-q8": DefinicionModeloCatalogo(
            id="qwen2.5-coder-32b-q8",
            nombre_legible="Qwen2.5-Coder 32B (Q8_0 - Máxima Precisión Coder)",
            categoria="coder",
            cuantizacion="Q8_0",
            idiomas_destacados="código, es, en",
            repo_hf="Qwen/Qwen2.5-Coder-32B-Instruct-GGUF",
            filename="qwen2.5-coder-32b-instruct-q8_0.gguf",
            tamano_gb=34.50,
            ram_minima_gb=40.0,
            ram_recomendada_gb=64.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-Coder-32B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Insignia Coder sin pérdida de cuantización. Ideal para GPUs de 48-64 GB VRAM.",
        ),
        "llama-3.3-70b-instruct-q4": DefinicionModeloCatalogo(
            id="llama-3.3-70b-instruct-q4",
            nombre_legible="Llama 3.3 70B Instruct (Q4_K_M - Nivel Flagship)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, es, en, multilingüe",
            repo_hf="bartowski/Llama-3.3-70B-Instruct-GGUF",
            filename="Llama-3.3-70B-Instruct-Q4_K_M.gguf",
            tamano_gb=42.50,
            ram_minima_gb=48.0,
            ram_recomendada_gb=64.0,
            licencia="llama-3.3-license",
            training_summary_url="https://huggingface.co/meta-llama/Llama-3.3-70B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo de 70B de Meta con rendimiento comparable a GPT-4. Óptimo para VRAM >=48 GB.",
        ),
        "qwen2.5-72b-instruct-q4": DefinicionModeloCatalogo(
            id="qwen2.5-72b-instruct-q4",
            nombre_legible="Qwen2.5 72B Instruct (Q4_K_M - Titán Open Source)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, es, en, 29+ idiomas",
            repo_hf="Qwen/Qwen2.5-72B-Instruct-GGUF",
            filename="qwen2.5-72b-instruct-q4_k_m.gguf",
            tamano_gb=43.50,
            ram_minima_gb=50.0,
            ram_recomendada_gb=64.0,
            licencia="qwen-license",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-72B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Capacidad de razonamiento y generación de arquitectura de software a gran escala (VRAM >=48 GB).",
        ),
        "deepseek-r1-distill-llama-70b-q4": DefinicionModeloCatalogo(
            id="deepseek-r1-distill-llama-70b-q4",
            nombre_legible="DeepSeek-R1 Distill Llama 70B (Q4_K_M - Razonamiento 70B)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, razonamiento matemático, es, en",
            repo_hf="bartowski/DeepSeek-R1-Distill-Llama-70B-GGUF",
            filename="DeepSeek-R1-Distill-Llama-70B-Q4_K_M.gguf",
            tamano_gb=42.50,
            ram_minima_gb=48.0,
            ram_recomendada_gb=64.0,
            licencia="mit",
            training_summary_url="https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Llama-70B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Razonamiento CoT de frontera sobre arquitectura Llama 70B para problemas algorítmicos complejos.",
        ),
        "qwen2.5-72b-instruct-q8": DefinicionModeloCatalogo(
            id="qwen2.5-72b-instruct-q8",
            nombre_legible="Qwen2.5 72B Instruct (Q8_0 - Monstruo 128 GB VRAM)",
            categoria="coder",
            cuantizacion="Q8_0",
            idiomas_destacados="código, es, en, multilingüe",
            repo_hf="Qwen/Qwen2.5-72B-Instruct-GGUF",
            filename="qwen2.5-72b-instruct-q8_0.gguf",
            tamano_gb=77.00,
            ram_minima_gb=85.0,
            ram_recomendada_gb=128.0,
            licencia="qwen-license",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-72B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Máxima fidelidad FP8 para equipos con 96-128 GB VRAM (Mac Ultra, dual A100/H100 o multi-GPU).",
        ),

        # =========================================================================
        # 2. ROL CHAT / CONVERSACIONAL (INTERFAZ HUMANA EN ESPAÑOL Y COORDINADOR)
        # =========================================================================
        "qwen2.5-3b-chat-q4": DefinicionModeloCatalogo(
            id="qwen2.5-3b-chat-q4",
            nombre_legible="Qwen2.5 3B Chat (Q4_K_M - Coordinador Multilingüe)",
            categoria="chat",
            cuantizacion="Q4_K_M",
            idiomas_destacados="es (nativo), en, multilingüe",
            repo_hf="Qwen/Qwen2.5-3B-Instruct-GGUF",
            filename="qwen2.5-3b-instruct-q4_k_m.gguf",
            tamano_gb=2.00,
            ram_minima_gb=4.5,
            ram_recomendada_gb=8.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-3B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Ideal como agente conversacional con el usuario en español. Rápido, empático y traduce intenciones a JSON para el Coder.",
        ),
        "llama-3.2-3b-chat-q4": DefinicionModeloCatalogo(
            id="llama-3.2-3b-chat-q4",
            nombre_legible="Llama 3.2 3B Instruct (Q4_K_M)",
            categoria="chat",
            cuantizacion="Q4_K_M",
            idiomas_destacados="es, en",
            repo_hf="bartowski/Llama-3.2-3B-Instruct-GGUF",
            filename="Llama-3.2-3B-Instruct-Q4_K_M.gguf",
            tamano_gb=2.02,
            ram_minima_gb=4.5,
            ram_recomendada_gb=8.0,
            licencia="llama-3.2-license",
            training_summary_url="https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo ligero de Meta con excelente razonamiento lógico y diálogo estructurado.",
        ),
        "llama-3.2-1b-chat-q4": DefinicionModeloCatalogo(
            id="llama-3.2-1b-chat-q4",
            nombre_legible="Llama 3.2 1B Instruct (Q4_K_M - Meta Ligero)",
            categoria="chat",
            cuantizacion="Q4_K_M",
            idiomas_destacados="es, en",
            repo_hf="bartowski/Llama-3.2-1B-Instruct-GGUF",
            filename="Llama-3.2-1B-Instruct-Q4_K_M.gguf",
            tamano_gb=0.80,
            ram_minima_gb=2.0,
            ram_recomendada_gb=4.0,
            licencia="llama-3.2-license",
            training_summary_url="https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo conversacional ultracompacto de Meta para bajo consumo de memoria.",
        ),
        "qwen2.5-0.5b-chat-q4": DefinicionModeloCatalogo(
            id="qwen2.5-0.5b-chat-q4",
            nombre_legible="Qwen2.5 0.5B Chat (Q4_K_M - Asistente Ultraligero)",
            categoria="chat",
            cuantizacion="Q4_K_M",
            idiomas_destacados="es, en, multilingüe",
            repo_hf="Qwen/Qwen2.5-0.5B-Instruct-GGUF",
            filename="qwen2.5-0.5b-instruct-q4_k_m.gguf",
            tamano_gb=0.39,
            ram_minima_gb=1.5,
            ram_recomendada_gb=3.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Asistente ultraligero con excelente entendimiento de español y consumo inferior a 400 MB.",
        ),
        "smollm2-360m-instruct-q8": DefinicionModeloCatalogo(
            id="smollm2-360m-instruct-q8",
            nombre_legible="SmolLM2 360M Instruct (Q8_0 - Micro Agente)",
            categoria="chat",
            cuantizacion="Q8_0",
            idiomas_destacados="es, en",
            repo_hf="HuggingFaceTB/SmolLM2-360M-Instruct-GGUF",
            filename="smollm2-360m-instruct-q8_0.gguf",
            tamano_gb=0.38,
            ram_minima_gb=1.0,
            ram_recomendada_gb=2.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Micro-modelo de HuggingFace optimizado para interacciones locales inmediatas con CPU modesta.",
        ),
        "qwen2.5-7b-instruct-q4": DefinicionModeloCatalogo(
            id="qwen2.5-7b-instruct-q4",
            nombre_legible="Qwen2.5 7B Instruct (Q4_K_M - Especialista Contexto/RAG)",
            categoria="chat",
            cuantizacion="Q4_K_M",
            idiomas_destacados="es (nativo), en, multilingüe",
            repo_hf="bartowski/Qwen2.5-7B-Instruct-GGUF",
            filename="Qwen2.5-7B-Instruct-Q4_K_M.gguf",
            tamano_gb=4.68,
            ram_minima_gb=8.0,
            ram_recomendada_gb=16.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-7B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Especialista en comprensión documental en español, 128k contexto y extracción fiel de referencias sin alucinaciones.",
        ),
        "qwen2.5-14b-instruct-q4": DefinicionModeloCatalogo(
            id="qwen2.5-14b-instruct-q4",
            nombre_legible="Qwen2.5 14B Instruct (Q4_K_M - Síntesis y Análisis Complejo)",
            categoria="chat",
            cuantizacion="Q4_K_M",
            idiomas_destacados="es (nativo), en, multilingüe",
            repo_hf="bartowski/Qwen2.5-14B-Instruct-GGUF",
            filename="Qwen2.5-14B-Instruct-Q4_K_M.gguf",
            tamano_gb=8.98,
            ram_minima_gb=14.0,
            ram_recomendada_gb=24.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-14B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Alta capacidad analítica para sintetizar manuales extensos, normativa jurídica y contexto RAG.",
        ),
        "mistral-nemo-12b-instruct-q4": DefinicionModeloCatalogo(
            id="mistral-nemo-12b-instruct-q4",
            nombre_legible="Mistral Nemo 12B Instruct (Q4_K_M - Redacción y Libros)",
            categoria="redaccion",
            cuantizacion="Q4_K_M",
            idiomas_destacados="es, en, multilingüe",
            repo_hf="bartowski/Mistral-Nemo-Instruct-2407-GGUF",
            filename="Mistral-Nemo-Instruct-2407-Q4_K_M.gguf",
            tamano_gb=7.45,
            ram_minima_gb=12.0,
            ram_recomendada_gb=18.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo conjunto Mistral/NVIDIA de 12B con prosa natural en español, ventana de 128k tokens y gran coherencia.",
            es_escritor=True,
        ),
        "nvidia-nemotron-3-nano-4b-q4": DefinicionModeloCatalogo(
            id="nvidia-nemotron-3-nano-4b-q4",
            nombre_legible="NVIDIA Nemotron 3 Nano 4B (Q4_K_M - Híbrido Rápido)",
            categoria="chat",
            cuantizacion="Q4_K_M",
            idiomas_destacados="en, es, código",
            repo_hf="unsloth/NVIDIA-Nemotron-3-Nano-4B-GGUF",
            filename="NVIDIA-Nemotron-3-Nano-4B-Q4_K_M.gguf",
            tamano_gb=2.70,
            ram_minima_gb=6.0,
            ram_recomendada_gb=8.0,
            licencia="nvidia-open-model",
            training_summary_url="https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Nano-4B-BF16",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Arquitectura híbrida Mamba-2 + Attention de NVIDIA (4B). Muy ligero, rápido en portátil y apto para razonamiento y tareas locales.",
            sha256_esperado="e515c9ceb10ae503db22a201fade92167f757510d1247a65987f8b6ae9e296e7",
        ),
        "nvidia-nemotron-3-nano-30b-a3b-q4": DefinicionModeloCatalogo(
            id="nvidia-nemotron-3-nano-30b-a3b-q4",
            nombre_legible="NVIDIA Nemotron 3 Nano 30B-A3B (Q4_K_M - MoE Híbrido)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="en, es, código",
            repo_hf="unsloth/Nemotron-3-Nano-30B-A3B-GGUF",
            filename="Nemotron-3-Nano-30B-A3B-Q4_K_M.gguf",
            tamano_gb=22.89,
            ram_minima_gb=28.0,
            ram_recomendada_gb=36.0,
            licencia="nvidia-open-model",
            training_summary_url="https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B-BF16",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo MoE híbrido Mamba-2 + Attention de NVIDIA (30B total / 3B activos). Archivo único GGUF con alto rendimiento por token en equipos de 32 GB+.",
            sha256_esperado="0e7f6e51fdd9039928749d07eed9e846dbfd97681646544c5406bcdd788e5940",
        ),
        "muse-glimmer-30b-q4": DefinicionModeloCatalogo(
            id="muse-glimmer-30b-q4",
            nombre_legible="Muse Glimmer 30B (Q4_K_M - Código y Agentes)",
            categoria="coder",
            cuantizacion="Q4_K_M",
            idiomas_destacados="en, es, código",
            repo_hf="bartowski/Muse-Glimmer-30B-GGUF",
            filename="Muse-Glimmer-30B-Q4_K_M.gguf",
            tamano_gb=16.12,
            ram_minima_gb=22.0,
            ram_recomendada_gb=32.0,
            licencia="meta-muse",
            training_summary_url="https://huggingface.co/bartowski/Muse-Glimmer-30B-GGUF",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo abierto Muse Glimmer 30B optimizado para programación, agentes locales y razonamiento multipaso en un único archivo GGUF.",
            sha256_esperado="0d3fc85f61d10fdc84072f0bba6005d61c1ac5605a2627b0fd5ea4ff8194c384",
        ),

        # =========================================================================
        # 3. ROL SIN CENSURA / ABLITERATED (INVESTIGACIÓN Y CÓDIGO SIN FILTROS)
        # =========================================================================
        "qwen2.5-coder-7b-abliterated-q4": DefinicionModeloCatalogo(
            id="qwen2.5-coder-7b-abliterated-q4",
            nombre_legible="Qwen2.5-Coder 7B Abliterated (Sin Censura Q4)",
            categoria="uncensored",
            cuantizacion="Q4_K_M",
            idiomas_destacados="código, en, es",
            repo_hf="bartowski/Qwen2.5-Coder-7B-Instruct-abliterated-GGUF",
            filename="Qwen2.5-Coder-7B-Instruct-abliterated-Q4_K_M.gguf",
            tamano_gb=4.68,
            ram_minima_gb=8.0,
            ram_recomendada_gb=16.0,
            licencia="comunitaria-abliterated",
            training_summary_url=None,
            copyright_compliant=True,
            es_sin_censura=True,
            descripcion="Filtros de alineación neutralizados. Permite auditar vulnerabilidades, payloads y análisis de seguridad sin bloqueos éticos.",
        ),

        # =========================================================================
        # 4. ROL EMBEDDINGS (ÁRBOLES DE NODOS, GRAFOS AST Y MEMORIA SEMÁNTICA)
        # =========================================================================
        "bge-m3-q4": DefinicionModeloCatalogo(
            id="bge-m3-q4",
            nombre_legible="BGE-M3 (Referencia Multilingüe Español/Inglés/Código)",
            categoria="embedding",
            cuantizacion="Q4_K_M",
            idiomas_destacados="es, en, código, 100+ idiomas",
            repo_hf="gpustack/bge-m3-GGUF",
            filename="bge-m3-Q4_K_M.gguf",
            tamano_gb=0.42,
            ram_minima_gb=1.5,
            ram_recomendada_gb=3.0,
            licencia="mit",
            training_summary_url="https://huggingface.co/BAAI/bge-m3",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Estándar de referencia para indexación densa/dispersa con soporte nativo en español y 8192 contexto.",
        ),
        "qwen3-embedding-0.6b-q5": DefinicionModeloCatalogo(
            id="qwen3-embedding-0.6b-q5",
            nombre_legible="Qwen3-Embedding-0.6B (Q5_K_M - Multilingüe, Código, 32K)",
            categoria="embedding",
            cuantizacion="Q5_K_M",
            idiomas_destacados="es, en, código, 100+ idiomas",
            repo_hf="smarttasks/Qwen3-Embedding-0.6B-GGUF",
            filename="Qwen3-Embedding-0.6B-Q5_K_M.gguf",
            tamano_gb=0.44,
            ram_minima_gb=1.5,
            ram_recomendada_gb=3.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen3-Embedding-0.6B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Nueva generación (600M): texto y código, 32K de contexto, instrucciones personalizadas y hasta 1024 dims.",
        ),
        "nomic-embed-text-v2-moe-q4": DefinicionModeloCatalogo(
            id="nomic-embed-text-v2-moe-q4",
            nombre_legible="Nomic Embed v2 MoE (Q4_K_M - 305M Activos, 100+ Idiomas)",
            categoria="embedding",
            cuantizacion="Q4_K_M",
            idiomas_destacados="es, en, multilingüe (~100 idiomas)",
            repo_hf="nomic-ai/nomic-embed-text-v2-moe-GGUF",
            filename="nomic-embed-text-v2-moe.Q4_K_M.gguf",
            tamano_gb=0.33,
            ram_minima_gb=1.0,
            ram_recomendada_gb=2.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/nomic-ai/nomic-embed-text-v2-moe",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Alternativa ultraligera MoE para CPU (475M totales / 305M activos, 768 dims, contexto 512 tokens).",
        ),
        "nomic-embed-text-v1.5": DefinicionModeloCatalogo(
            id="nomic-embed-text-v1.5",
            nombre_legible="Nomic Embed Text v1.5 (Auditable)",
            categoria="embedding",
            cuantizacion="Q4_K_M",
            idiomas_destacados="en, código",
            repo_hf="nomic-ai/nomic-embed-text-v1.5-GGUF",
            filename="nomic-embed-text-v1.5.Q4_K_M.gguf",
            tamano_gb=0.15,
            ram_minima_gb=1.0,
            ram_recomendada_gb=2.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/nomic-ai/nomic-embed-text-v1.5",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo compacto y auditable para recuperación semántica de funciones y variables.",
        ),
        "jina-embeddings-v2-code-q4": DefinicionModeloCatalogo(
            id="jina-embeddings-v2-code-q4",
            nombre_legible="Jina Embeddings v2 Code (Especializado AST / Código)",
            categoria="embedding",
            cuantizacion="Q4_K_M",
            idiomas_destacados="en, python, js, ts, c++, rust, 30+ lenguajes",
            repo_hf="second-state/jina-embeddings-v2-base-code-GGUF",
            filename="jina-embeddings-v2-base-code-Q4_K_M.gguf",
            tamano_gb=0.10,
            ram_minima_gb=1.0,
            ram_recomendada_gb=1.5,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/jinaai/jina-embeddings-v2-base-code",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Entrenado específicamente sobre repositorios de código y árboles sintácticos (8192 ctx, 768 dims).",
        ),
        "snowflake-arctic-embed-m-q4": DefinicionModeloCatalogo(
            id="snowflake-arctic-embed-m-q4",
            nombre_legible="Snowflake Arctic Embed M (Alta Precisión Técnica)",
            categoria="embedding",
            cuantizacion="Q4_K_M",
            idiomas_destacados="en, código técnico",
            repo_hf="mradermacher/snowflake-arctic-embed-m-GGUF",
            filename="snowflake-arctic-embed-m.Q4_K_M.gguf",
            tamano_gb=0.08,
            ram_minima_gb=0.8,
            ram_recomendada_gb=1.5,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Snowflake/snowflake-arctic-embed-m",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Recuperación semántica ultrarrápida de alta precisión para consultas técnicas (768 dims).",
        ),
        "all-minilm-l6-v2-q8": DefinicionModeloCatalogo(
            id="all-minilm-l6-v2-q8",
            nombre_legible="All-MiniLM-L6-v2 Q8 (Ultraligero CPU/iGPU)",
            categoria="embedding",
            cuantizacion="Q8_0",
            idiomas_destacados="en, código",
            repo_hf="second-state/All-MiniLM-L6-v2-Embedding-GGUF",
            filename="all-MiniLM-L6-v2-ggml-model-q8_0.gguf",
            tamano_gb=0.04,
            ram_minima_gb=0.5,
            ram_recomendada_gb=1.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Vectorizador ultraligero (40 MB, 384 dims) para hardware modesto con >100 emb/s en CPU.",
            formato="gguf",
        ),

        # =========================================================================
        # 5. MODELOS CON TENSORES Y PESOS NATIVOS (SAFETENSORS / PYTORCH)
        # =========================================================================
        "smollm2-135m-safetensors": DefinicionModeloCatalogo(
            id="smollm2-135m-safetensors",
            nombre_legible="SmolLM2 135M (Pesos Safetensors Nativo)",
            categoria="chat",
            cuantizacion="FP16/BF16",
            idiomas_destacados="es, en",
            repo_hf="HuggingFaceTB/SmolLM2-135M-Instruct",
            filename="model.safetensors",
            tamano_gb=0.27,
            ram_minima_gb=1.0,
            ram_recomendada_gb=2.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Tensores y pesos originales Safetensors ejecutables con transformers/torch.",
            formato="safetensors",
        ),
        "qwen2.5-0.5b-safetensors": DefinicionModeloCatalogo(
            id="qwen2.5-0.5b-safetensors",
            nombre_legible="Qwen2.5 0.5B Instruct (Safetensors Nativo)",
            categoria="chat",
            cuantizacion="FP16/BF16",
            idiomas_destacados="es, en, multilingüe",
            repo_hf="Qwen/Qwen2.5-0.5B-Instruct",
            filename="model.safetensors",
            tamano_gb=0.98,
            ram_minima_gb=2.0,
            ram_recomendada_gb=4.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Pesos Safetensors de Qwen2.5 0.5B para carga directa en tensores.",
            formato="safetensors",
        ),
        "qwen3-1.7b-safetensors": DefinicionModeloCatalogo(
            id="qwen3-1.7b-safetensors",
            nombre_legible="Qwen3 1.7B (Pesos Safetensors Nativo)",
            categoria="chat",
            cuantizacion="BF16",
            idiomas_destacados="es, en, código",
            repo_hf="Qwen/Qwen3-1.7B",
            filename="model.safetensors",
            tamano_gb=3.44,
            ram_minima_gb=6.0,
            ram_recomendada_gb=10.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen3-1.7B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Pesos originales Safetensors de Qwen3 1.7B ejecutables directamente con transformers/torch.",
            formato="safetensors",
        ),
        # =========================================================================
        # VISIÓN MULTIMODAL / VLM (INGESTA DE DIAGRAMAS, CAPTURAS E IMÁGENES)
        # =========================================================================
        "qwen2-vl-2b-instruct-q4": DefinicionModeloCatalogo(
            id="qwen2-vl-2b-instruct-q4",
            nombre_legible="Qwen2-VL 2B Instruct (Q4_K_M + mmproj - Visión/OCR)",
            categoria="vision",
            cuantizacion="Q4_K_M",
            idiomas_destacados="multilingüe, diagramas, código",
            repo_hf="bartowski/Qwen2-VL-2B-Instruct-GGUF",
            filename="Qwen2-VL-2B-Instruct-Q4_K_M.gguf",
            tamano_gb=1.65,
            ram_minima_gb=4.0,
            ram_recomendada_gb=8.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/Qwen/Qwen2-VL-2B-Instruct",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo Vision-Language local para transcripción de diagramas de arquitectura, tablas y capturas de código.",
            formato="gguf",
            mmproj_filename="mmproj-Qwen2-VL-2B-Instruct-f16.gguf",
        ),
        # =========================================================================
        # 7. ROL CLINICO Y SALUD MENTAL (APOYO A PSICOLOGIA Y PSIQUIATRIA)
        # =========================================================================
        "mmed-llama3-8b-q4": DefinicionModeloCatalogo(
            id="mmed-llama3-8b-q4",
            nombre_legible="MMed-Llama-3 8B (Q4_K_S - Clínico Español / Recomendado)",
            categoria="clinico",
            cuantizacion="Q4_K_S",
            idiomas_destacados="es, en, multilingüe clínico",
            repo_hf="QuantFactory/MMed-Llama-3-8B-GGUF",
            filename="MMed-Llama-3-8B.Q4_K_S.gguf",
            tamano_gb=4.66,
            ram_minima_gb=8.0,
            ram_recomendada_gb=16.0,
            licencia="llama3",
            training_summary_url="https://huggingface.co/Henrychur/MMed-Llama-3-8B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Recomendado para consultas clínicas en español. Modelo médico multilingüe sobre Llama 3 entrenado en corpus clínico MMedC.",
        ),
        "biomistral-7b-q4": DefinicionModeloCatalogo(
            id="biomistral-7b-q4",
            nombre_legible="BioMistral 7B (Q4_K_M - Biomédico Inglés / 32k)",
            categoria="clinico",
            cuantizacion="Q4_K_M",
            idiomas_destacados="en (principal), biomédico",
            repo_hf="MaziyarPanahi/BioMistral-7B-GGUF",
            filename="BioMistral-7B.Q4_K_M.gguf",
            tamano_gb=4.37,
            ram_minima_gb=8.0,
            ram_recomendada_gb=16.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/BioMistral/BioMistral-7B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo biomédico basado en Mistral 7B (enfocado principalmente a inglés y literatura PubMed; para español clínico usa MMed-Llama-3 8B).",
        ),
        "openbiollm-llama3-8b-q4": DefinicionModeloCatalogo(
            id="openbiollm-llama3-8b-q4",
            nombre_legible="OpenBioLLM-Llama3 8B (Q4_K_M - Razonamiento Clínico)",
            categoria="clinico",
            cuantizacion="Q4_K_M",
            idiomas_destacados="en, es, clínico",
            repo_hf="bartowski/OpenBioLLM-Llama3-8B-GGUF",
            filename="OpenBioLLM-Llama3-8B-Q4_K_M.gguf",
            tamano_gb=4.92,
            ram_minima_gb=8.0,
            ram_recomendada_gb=16.0,
            licencia="llama3",
            training_summary_url="https://huggingface.co/aaditya/Llama3-OpenBioLLM-8B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Especializado en síntesis clínica, notas estructuradas y evaluación médica/psiquiátrica de apoyo.",
        ),
        "mentalhealth-chat-7b-q4": DefinicionModeloCatalogo(
            id="mentalhealth-chat-7b-q4",
            nombre_legible="MentalHealthChat (Q4_K_M - Apoyo Salud Mental)",
            categoria="clinico",
            cuantizacion="Q4_K_M",
            idiomas_destacados="en, es, psicología",
            repo_hf="mradermacher/MentalHealthChat-GGUF",
            filename="MentalHealthChat.Q4_K_M.gguf",
            tamano_gb=4.37,
            ram_minima_gb=8.0,
            ram_recomendada_gb=16.0,
            licencia="apache-2.0",
            training_summary_url="https://huggingface.co/mradermacher/MentalHealthChat-GGUF",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Ajustado específicamente para apoyo conversacional en salud mental, empatía terapéutica y seguimiento psicoeducativo.",
        ),
        "mentallama-chat-7b-q4": DefinicionModeloCatalogo(
            id="mentallama-chat-7b-q4",
            nombre_legible="MentaLLaMA-chat 7B (Q4_K_M - Estrés y Salud Mental Interpretable)",
            categoria="clinico",
            cuantizacion="Q4_K_M",
            idiomas_destacados="en, es, estrés, salud mental",
            repo_hf="QuantFactory/MentaLLaMA-chat-7B-GGUF",
            filename="MentaLLaMA-chat-7B.Q4_K_M.gguf",
            tamano_gb=4.08,
            ram_minima_gb=8.0,
            ram_recomendada_gb=16.0,
            licencia="llama2",
            training_summary_url="https://huggingface.co/YangLinyi/MentaLLaMA-chat-7B",
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion="Modelo entrenado en el conjunto IMHI para análisis interpretable de estrés, depresión e indicadores de salud mental en texto.",
        ),
    }

    @classmethod
    def listar_modelos(
        cls,
        categoria: Optional[str] = None,
        region: RegionNormativa = RegionNormativa.ES_EU,
    ) -> list[tuple[DefinicionModeloCatalogo, EvaluacionCumplimiento]]:
        resultados = []
        for mod in list(cls.MODELOS.values()):
            if categoria and mod.categoria != categoria:
                continue

            evaluacion = GestorCumplimientoNormativo.evaluar_modelo(
                modelo_id=mod.id,
                licencia=mod.licencia,
                training_summary_url=mod.training_summary_url,
                copyright_compliant=mod.copyright_compliant,
                es_sin_censura=mod.es_sin_censura,
                region=region,
            )
            resultados.append((mod, evaluacion))
        return resultados

    @classmethod
    def obtener_modelo(cls, modelo_id: str) -> Optional[DefinicionModeloCatalogo]:
        return cls.MODELOS.get(modelo_id)

    @classmethod
    def agregar_modelo_personalizado(
        cls,
        id_unico: str,
        nombre_legible: str,
        repo_hf: str,
        filename: str,
        tamano_gb: float,
        categoria: str = "coder",
        cuantizacion: str = "Q4_K_M",
        idiomas: str = "es, en, código",
        licencia: str = "custom",
        training_summary_url: Optional[str] = None,
        es_sin_censura: bool = False,
        descripcion: str = "Modelo personalizado añadido por el usuario.",
        sha256_esperado: Optional[str] = None,
        revision: str = "main",
    ) -> DefinicionModeloCatalogo:
        """Permite al usuario registrar cualquier modelo GGUF arbitrario de Hugging Face validando entradas."""
        repo_seguro = validar_repo_hf(repo_hf)
        filename_seguro = validar_filename_hf(filename)
        revision_segura = validar_revision_hf(revision)

        formato = "safetensors" if filename_seguro.lower().endswith((".safetensors", ".bin", ".pt")) else "gguf"
        nuevo = DefinicionModeloCatalogo(
            id=id_unico.strip(),
            nombre_legible=nombre_legible.strip(),
            categoria=categoria.strip(),
            cuantizacion=cuantizacion.strip(),
            idiomas_destacados=idiomas.strip(),
            repo_hf=repo_seguro,
            filename=filename_seguro,
            tamano_gb=tamano_gb,
            ram_minima_gb=round(tamano_gb * 1.5, 1),
            ram_recomendada_gb=round(tamano_gb * 2.5, 1),
            licencia=licencia.strip(),
            training_summary_url=training_summary_url.strip() if training_summary_url else None,
            copyright_compliant=True,
            es_sin_censura=es_sin_censura,
            descripcion=descripcion.strip(),
            sha256_esperado=sha256_esperado.strip().lower() if sha256_esperado else None,
            revision=revision_segura,
            formato=formato,
        )
        cls.MODELOS[id_unico] = nuevo
        return nuevo


@dataclass
class CestaDescarga:
    """Cola de modelos seleccionados para ser descargados en lote durante la ventana de conexión."""

    modelos: list[DefinicionModeloCatalogo]

    @property
    def tamano_total_gb(self) -> float:
        return round(sum(m.tamano_gb for m in self.modelos), 2)

    def verificar_espacio_disco(self, ruta_destino: Path) -> tuple[bool, float]:
        """Comprueba si hay suficiente espacio libre en el disco de destino."""
        total, usado, libre = shutil.disk_usage(ruta_destino)
        libre_gb = libre / (1024**3)
        # Margen de seguridad del 10%
        suficiente = libre_gb >= (self.tamano_total_gb * 1.1)
        return suficiente, round(libre_gb, 2)


def validar_archivo_gguf(ruta: Path, tamano_minimo_gb: float = 0.0) -> tuple[bool, str]:
    """Verifica que el archivo exista, tenga cabecera binaria GGUF válida y no sea una página HTML de error."""
    if not ruta.exists() or not ruta.is_file():
        return False, f"El archivo '{ruta.name}' no existe en disco."
    tamano_bytes = ruta.stat().st_size
    if tamano_bytes < 4:
        return False, f"El archivo '{ruta.name}' está vacío ({tamano_bytes} bytes)."
    try:
        with open(ruta, "rb") as f:
            cabecera = f.read(4)
            if cabecera != b"GGUF":
                f.seek(0)
                muestra = f.read(512).decode("utf-8", errors="replace")
                if "<html" in muestra.lower() or "<!doctype" in muestra.lower():
                    return False, f"El archivo '{ruta.name}' es una página HTML de Hugging Face (modelo restringido/gated o error HTTP 401/403)."
                if "{" in muestra and "error" in muestra.lower():
                    return False, f"El archivo '{ruta.name}' contiene un error JSON de Hugging Face: {muestra.strip()[:100]}"
                return False, f"Cabecera GGUF inválida ({cabecera!r}). El archivo no es un modelo GGUF válido."
    except Exception as e:
        return False, f"No se pudo leer la cabecera de '{ruta.name}': {e}"

    return True, "OK"


def validar_archivo_safetensors(ruta: Path) -> tuple[bool, str]:
    """Verifica que un archivo .safetensors tenga cabecera JSON válida y no sea HTML/error."""
    import json

    if not ruta.exists() or not ruta.is_file():
        return False, f"El archivo '{ruta.name}' no existe en disco."
    tamano_bytes = ruta.stat().st_size
    if tamano_bytes < 16:
        return False, f"El archivo '{ruta.name}' es demasiado pequeño ({tamano_bytes} bytes)."
    try:
        with open(ruta, "rb") as f:
            raw_len = f.read(8)
            header_len = struct.unpack("<Q", raw_len)[0]
            if header_len == 0 or header_len > 100_000_000 or 8 + header_len > tamano_bytes:
                f.seek(0)
                muestra = f.read(512).decode("utf-8", errors="replace")
                if "<html" in muestra.lower() or "<!doctype" in muestra.lower():
                    return False, f"El archivo '{ruta.name}' es una página HTML (modelo restringido o error HTTP)."
                return False, f"Cabecera Safetensors inválida (header_len={header_len})."
            header_bytes = f.read(min(header_len, 2_000_000))
            if header_len <= 2_000_000:
                parsed = json.loads(header_bytes.decode("utf-8"))
                if not isinstance(parsed, dict) or not parsed:
                    return False, "Cabecera JSON de Safetensors vacía o no válida."
    except Exception as e:
        return False, f"No se pudo validar Safetensors '{ruta.name}': {e}"
    return True, "OK"


GGML_TYPE_BLOCK_INFO: dict[int, tuple[int, int]] = {
    0: (1, 4),
    1: (1, 2),
    2: (32, 18),
    3: (32, 20),
    6: (32, 22),
    7: (32, 24),
    8: (32, 34),
    9: (32, 36),
    10: (256, 84),
    11: (256, 110),
    12: (256, 144),
    13: (256, 176),
    14: (256, 210),
    15: (256, 292),
    16: (256, 66),
    17: (256, 74),
    18: (256, 136),
    19: (256, 104),
    20: (32, 18),
    21: (256, 82),
    22: (256, 54),
    23: (256, 110),
    24: (1, 1),
    25: (1, 2),
    26: (1, 4),
    27: (1, 8),
    28: (1, 8),
    29: (256, 56),
    30: (1, 2),
}
_GGUF_SCALAR_SIZES: dict[int, int] = {
    0: 1,
    1: 1,
    2: 2,
    3: 2,
    4: 4,
    5: 4,
    6: 4,
    7: 1,
    10: 8,
    11: 8,
    12: 8,
}


def _leer_exacto_gguf(f: Any, n: int) -> bytes:
    data = f.read(n)
    if len(data) < n:
        raise EOFError(f"Lectura truncada (esperados {n} bytes, leídos {len(data)})")
    return data


def _omitir_valor_gguf(f: Any, tipo: int) -> Optional[bytes]:
    if tipo in _GGUF_SCALAR_SIZES:
        return _leer_exacto_gguf(f, _GGUF_SCALAR_SIZES[tipo])
    if tipo == 8:
        n = struct.unpack("<Q", _leer_exacto_gguf(f, 8))[0]
        if n > 64 * 1024 * 1024:
            raise ValueError(f"Cadena GGUF anormalmente grande ({n} bytes)")
        f.seek(n, 1)
        return None
    if tipo == 9:
        et, cnt = struct.unpack("<IQ", _leer_exacto_gguf(f, 12))
        if cnt > 10_000_000:
            raise ValueError(f"Array GGUF anormalmente grande ({cnt} elementos)")
        if et in _GGUF_SCALAR_SIZES:
            f.seek(cnt * _GGUF_SCALAR_SIZES[et], 1)
        else:
            for _ in range(cnt):
                _omitir_valor_gguf(f, et)
        return None
    raise ValueError(f"Tipo de metadato GGUF desconocido: {tipo}")


_GGUF_ARQUITECTURAS_AUXILIARES = frozenset({
    "dflash",
    "clip",
    "mmproj",
    "lora",
    "adapter",
    "projector",
})


def _leer_cadena_gguf(f: Any) -> str:
    n = struct.unpack("<Q", _leer_exacto_gguf(f, 8))[0]
    if n > 64 * 1024 * 1024:
        raise ValueError(f"Cadena GGUF anormalmente grande ({n} bytes)")
    return _leer_exacto_gguf(f, n).decode("utf-8", errors="replace")


def _decodificar_entero_gguf(val_raw: Optional[bytes], vt: int) -> Optional[int]:
    if not val_raw:
        return None
    if vt == 2:
        return int(struct.unpack("<H", val_raw)[0])
    if vt == 3:
        return int(struct.unpack("<h", val_raw)[0])
    if vt == 4:
        return int(struct.unpack("<I", val_raw)[0])
    if vt == 5:
        return int(struct.unpack("<i", val_raw)[0])
    if vt == 10:
        return int(struct.unpack("<Q", val_raw)[0])
    if vt == 11:
        return int(struct.unpack("<q", val_raw)[0])
    return None


def validar_integridad_gguf_estricta(ruta: Path) -> tuple[bool, str]:
    """Valida cabecera GGUF, ejecutabilidad independiente, tabla de tensores y tamano exacto."""
    es_val, motivo = validar_archivo_gguf(ruta)
    if not es_val:
        return False, motivo

    file_size = ruta.stat().st_size
    general_type: Optional[str] = None
    general_arch: Optional[str] = None
    split_count: int = 1
    try:
        with open(ruta, "rb") as f:
            magic = _leer_exacto_gguf(f, 4)
            if magic != b"GGUF":
                return False, "Cabecera GGUF inválida."
            version, tensor_count, kv_count = struct.unpack("<IQQ", _leer_exacto_gguf(f, 20))
            if version not in (2, 3):
                return False, f"Versión GGUF no soportada ({version})."
            if tensor_count == 0 or tensor_count > 1_000_000:
                return False, f"Cabecera o tabla de tensores GGUF vacía/inválida ({tensor_count} tensores)."

            align = 32
            for _ in range(kv_count):
                kl = struct.unpack("<Q", _leer_exacto_gguf(f, 8))[0]
                if kl > 1024 * 1024:
                    raise ValueError(f"Clave GGUF inválida ({kl} bytes)")
                key_name = _leer_exacto_gguf(f, kl).decode("utf-8", errors="replace")
                vt = struct.unpack("<I", _leer_exacto_gguf(f, 4))[0]
                if key_name in ("general.type", "general.architecture") and vt == 8:
                    txt_val = _leer_cadena_gguf(f).strip().lower()
                    if key_name == "general.type":
                        general_type = txt_val
                    else:
                        general_arch = txt_val
                    continue
                val_raw = _omitir_valor_gguf(f, vt)
                if key_name == "general.alignment" and vt == 4 and val_raw:
                    align = max(1, struct.unpack("<I", val_raw)[0])
                elif key_name == "split.count":
                    n_split = _decodificar_entero_gguf(val_raw, vt)
                    if n_split is not None and n_split > 1:
                        split_count = n_split

            if general_type and general_type != "model":
                return (
                    False,
                    f"Archivo GGUF auxiliar no ejecutable de forma independiente (general.type='{general_type}').",
                )
            if general_arch and general_arch in _GGUF_ARQUITECTURAS_AUXILIARES:
                return (
                    False,
                    f"Arquitectura GGUF auxiliar no ejecutable de forma independiente (general.architecture='{general_arch}').",
                )
            if split_count > 1:
                m_split = re.match(r"^(.*)-(\d{5})-of-(\d{5})\.gguf$", ruta.name, re.IGNORECASE)
                if not m_split or int(m_split.group(3)) != split_count:
                    return (
                        False,
                        f"Archivo GGUF dividido incompleto (split.count={split_count}, nombre '{ruta.name}'): "
                        "llama.cpp exige todos los fragmentos con sufijo -00001-of-0000N.gguf.",
                    )
                prefijo_split = m_split.group(1)
                faltantes = [
                    i for i in range(1, split_count + 1)
                    if not (ruta.parent / f"{prefijo_split}-{i:05d}-of-{split_count:05d}.gguf").exists()
                ]
                if faltantes:
                    return (
                        False,
                        f"Faltan fragmentos del GGUF dividido ({split_count} partes): {faltantes}.",
                    )

            max_end = 0
            todos_tipos_conocidos = True
            for _ in range(tensor_count):
                nl = struct.unpack("<Q", _leer_exacto_gguf(f, 8))[0]
                if nl > 65536:
                    raise ValueError(f"Nombre de tensor GGUF inválido ({nl} bytes)")
                f.seek(nl, 1)
                nd = struct.unpack("<I", _leer_exacto_gguf(f, 4))[0]
                if nd == 0 or nd > 8:
                    raise ValueError(f"Dimensión de tensor GGUF inválida ({nd})")
                dims = struct.unpack(f"<{nd}Q", _leer_exacto_gguf(f, 8 * nd))
                gt, off = struct.unpack("<IQ", _leer_exacto_gguf(f, 12))
                elems = 1
                for d in dims:
                    elems *= d
                if gt in GGML_TYPE_BLOCK_INFO:
                    be, bb = GGML_TYPE_BLOCK_INFO[gt]
                    nbytes = ((elems + be - 1) // be) * bb
                else:
                    todos_tipos_conocidos = False
                    nbytes = 0
                end = off + nbytes
                if end > max_end:
                    max_end = end

            data_start = ((f.tell() + align - 1) // align) * align
            expected_size = data_start + max_end
    except Exception as exc:
        return False, f"Estructura GGUF dañada: {exc}"

    if file_size < data_start or file_size < expected_size:
        return (
            False,
            f"Archivo GGUF truncado/incompleto ({file_size / (1024**2):.1f} MB en disco vs "
            f"{expected_size / (1024**2):.1f} MB requeridos por sus tensores).",
        )

    tolerancia_extra = max(4 * 1024 * 1024, int(expected_size * 0.01))
    if todos_tipos_conocidos and file_size > expected_size + tolerancia_extra:
        return (
            False,
            f"Archivo GGUF corrupto por datos extra (+{(file_size - expected_size) / (1024**2):.1f} MB "
            f"respecto a sus tensores; posible descarga duplicada previa).",
        )

    return True, "OK"


def validar_archivo_safetensors(ruta: Path) -> tuple[bool, str]:
    """Verifica que un archivo .safetensors tenga cabecera JSON válida y no sea HTML/error."""
    import json

    if not ruta.exists() or not ruta.is_file():
        return False, f"El archivo '{ruta.name}' no existe en disco."
    tamano_bytes = ruta.stat().st_size
    if tamano_bytes < 16:
        return False, f"El archivo '{ruta.name}' es demasiado pequeño ({tamano_bytes} bytes)."
    try:
        with open(ruta, "rb") as f:
            raw_len = f.read(8)
            header_len = struct.unpack("<Q", raw_len)[0]
            if header_len == 0 or header_len > 100_000_000 or 8 + header_len > tamano_bytes:
                f.seek(0)
                muestra = f.read(512).decode("utf-8", errors="replace")
                if "<html" in muestra.lower() or "<!doctype" in muestra.lower():
                    return False, f"El archivo '{ruta.name}' es una página HTML (modelo restringido o error HTTP)."
                return False, f"Cabecera Safetensors inválida (header_len={header_len})."
            header_bytes = f.read(min(header_len, 2_000_000))
            if header_len <= 2_000_000:
                parsed = json.loads(header_bytes.decode("utf-8"))
                if not isinstance(parsed, dict) or not parsed:
                    return False, "Cabecera JSON de Safetensors vacía o no válida."
    except Exception as e:
        return False, f"No se pudo validar Safetensors '{ruta.name}': {e}"
    return True, "OK"


def limpiar_archivos_modelos_danados(
    directorio_modelos: Optional[Path] = None,
    gestor_cache: Optional[GestorCache] = None,
    limpiar_part: bool = True,
    callback_log: Optional[Callable[[str], None]] = None,
) -> dict[str, Any]:
    """Inspecciona al inicio los modelos GGUF y .part huérfanos, eliminando los truncados o corruptos."""
    dir_m = directorio_modelos or DIRECTORIO_MODELOS
    if not dir_m.exists() or not dir_m.is_dir():
        return {
            "revisados": 0,
            "validos": 0,
            "eliminados": [],
            "part_eliminados": [],
            "mb_liberados_total": 0.0,
        }

    def _log(msg: str) -> None:
        if callback_log:
            callback_log(msg)

    part_eliminados: list[dict[str, Any]] = []
    eliminados: list[dict[str, Any]] = []
    total_mb = 0.0

    if limpiar_part:
        for ruta_part in sorted(dir_m.glob("*.part")):
            if not ruta_part.is_file():
                continue
            mb = round(ruta_part.stat().st_size / (1024**2), 1)
            try:
                ruta_part.unlink()
                total_mb += mb
                part_eliminados.append({"archivo": ruta_part.name, "mb_liberados": mb})
                _log(f"Temporal huérfano eliminado: {ruta_part.name} ({mb:.1f} MB)")
            except OSError:
                pass

    por_filename = {m.filename.lower(): m.id for m in list(CatalogoModelos.MODELOS.values())}
    revisados = 0
    validos = 0

    for ruta_gguf in sorted(dir_m.glob("*.gguf")):
        if not ruta_gguf.is_file():
            continue
        revisados += 1
        es_ok, motivo = validar_integridad_gguf_estricta(ruta_gguf)
        if es_ok:
            validos += 1
            continue

        mb = round(ruta_gguf.stat().st_size / (1024**2), 1)
        modelo_id = por_filename.get(ruta_gguf.name.lower())
        if not modelo_id and gestor_cache is not None:
            try:
                with gestor_cache.sesion() as conn:
                    fila = conn.execute(
                        "SELECT id FROM modelos WHERE LOWER(filename) = ? OR LOWER(ruta_local) = ? LIMIT 1;",
                        (ruta_gguf.name.lower(), str(ruta_gguf).lower()),
                    ).fetchone()
                    if fila:
                        modelo_id = str(fila["id"])
            except Exception as _exc_ign:
                logger.debug("No se pudo consultar modelo en BD para '%s': %s", ruta_gguf.name, _exc_ign)

        try:
            ruta_gguf.unlink()
            total_mb += mb
        except OSError:
            continue

        if gestor_cache is not None and modelo_id:
            try:
                with gestor_cache.sesion() as conn:
                    conn.execute(
                        "UPDATE modelos SET estado = 'disponible', ruta_local = '' WHERE id = ? AND estado != 'archivado_sin_archivo';",
                        (modelo_id,),
                    )
                    conn.execute(
                        "UPDATE configuraciones_optimas SET precision_pct = NULL, score_general = NULL, precision_desglose_json = NULL WHERE modelo_id = ?;",
                        (modelo_id,),
                    )
            except Exception as _exc_ign:
                logger.debug("No se pudo limpiar estado en BD para modelo '%s': %s", modelo_id, _exc_ign)

        eliminados.append(
            {
                "archivo": ruta_gguf.name,
                "modelo_id": modelo_id,
                "motivo": motivo,
                "mb_liberados": mb,
            }
        )
        _log(f"Modelo dañado eliminado: {ruta_gguf.name} ({mb:.1f} MB) -> {motivo}")

    # Limpieza automatica adicional: auxiliares no-modelo, caches OpenVINO descartadas,
    # carpetas safetensors incompletas, subcarpetas vacias y reubicacion segura de gguf/*.gguf.
    import shutil

    carpetas_limpiadas: list[dict[str, Any]] = []
    movidos_raiz: list[str] = []

    for ruta_tmp in sorted(dir_m.glob("*.tmp")):
        if not ruta_tmp.is_file():
            continue
        mb = round(ruta_tmp.stat().st_size / (1024**2), 1)
        try:
            ruta_tmp.unlink()
            total_mb += mb
            part_eliminados.append({"archivo": ruta_tmp.name, "mb_liberados": mb})
            _log(f"Temporal huérfano eliminado: {ruta_tmp.name} ({mb:.1f} MB)")
        except OSError:
            pass

    for ruta_aux in sorted(dir_m.glob("*.gguf")):
        if not ruta_aux.is_file():
            continue
        nom_low = ruta_aux.name.lower()
        if nom_low.startswith(("token-embd-", "mmproj-", "imatrix-", "mtp-", "dflash-")):
            mb = round(ruta_aux.stat().st_size / (1024**2), 1)
            try:
                ruta_aux.unlink()
                total_mb += mb
                eliminados.append(
                    {
                        "archivo": ruta_aux.name,
                        "modelo_id": None,
                        "motivo": "Archivo auxiliar no ejecutable (token-embd/mmproj/imatrix/mtp/dflash).",
                        "mb_liberados": mb,
                    }
                )
                _log(f"Archivo auxiliar eliminado: {ruta_aux.name} ({mb:.1f} MB)")
            except OSError:
                pass

    subdir_gguf = dir_m / "gguf"
    if subdir_gguf.is_dir():
        for ruta_sub in sorted(subdir_gguf.glob("*.gguf")):
            destino = dir_m / ruta_sub.name
            if destino.exists():
                continue
            try:
                shutil.move(str(ruta_sub), str(destino))
                movidos_raiz.append(ruta_sub.name)
                _log(f"Reubicado desde gguf/ a la raíz: {ruta_sub.name}")
            except OSError:
                pass

    for sub in sorted(dir_m.iterdir()):
        if not sub.is_dir():
            continue
        ov_cache = sub / ".ov_cache"
        if ov_cache.is_dir():
            bytes_ov = sum(p.stat().st_size for p in ov_cache.rglob("*") if p.is_file())
            mb_ov = round(bytes_ov / (1024**2), 1)
            try:
                shutil.rmtree(ov_cache)
                total_mb += mb_ov
                carpetas_limpiadas.append({"carpeta": f"{sub.name}/.ov_cache", "motivo": "Caché OpenVINO descartada (IDEA-009)", "mb_liberados": mb_ov})
                _log(f"Caché OpenVINO eliminada: {sub.name}/.ov_cache ({mb_ov:.1f} MB)")
            except OSError:
                pass
        if sub.name.lower().endswith("-safetensors") and not (sub / "config.json").is_file():
            bytes_inc = sum(p.stat().st_size for p in sub.rglob("*") if p.is_file())
            mb_inc = round(bytes_inc / (1024**2), 1)
            try:
                shutil.rmtree(sub)
                total_mb += mb_inc
                carpetas_limpiadas.append({"carpeta": sub.name, "motivo": "Carpeta safetensors incompleta (falta config.json)", "mb_liberados": mb_inc})
                _log(f"Carpeta safetensors incompleta eliminada: {sub.name} ({mb_inc:.1f} MB)")
            except OSError:
                pass
            continue
        try:
            if not any(sub.iterdir()):
                sub.rmdir()
                carpetas_limpiadas.append({"carpeta": sub.name, "motivo": "Subcarpeta vacía huérfana", "mb_liberados": 0.0})
                _log(f"Subcarpeta vacía eliminada: {sub.name}")
        except OSError:
            pass

    return {
        "revisados": revisados,
        "validos": validos,
        "eliminados": eliminados,
        "part_eliminados": part_eliminados,
        "carpetas_limpiadas": carpetas_limpiadas,
        "movidos_raiz": movidos_raiz,
        "mb_liberados_total": round(total_mb, 1),
    }


class DescargadorModelos:
    """Descarga modelos GGUF con reanudación, cálculo de hash y registro inmutable en SQLite."""

    def __init__(
        self,
        directorio_modelos: Optional[Path] = None,
        gestor_cache: Optional[GestorCache] = None,
        directorio_embeddings: Optional[Path] = None,
    ) -> None:
        self.directorio_modelos = directorio_modelos or resolver_directorio_modelos_guarida()
        self.directorio_embeddings = directorio_embeddings or (
            directorio_modelos
            if directorio_modelos is not None
            else resolver_directorio_embeddings_guarida(dir_modelos=self.directorio_modelos)
        )
        self.directorio_modelos.mkdir(parents=True, exist_ok=True)
        self.directorio_embeddings.mkdir(parents=True, exist_ok=True)
        self.cache = gestor_cache or GestorCache()

    def descargar_modelo(
        self,
        modelo: Any,
        region: RegionNormativa = RegionNormativa.ES_EU,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
        permitir_inseguro: bool = False,
        debe_cancelar: Optional[Callable[[], bool]] = None,
    ) -> Path:
        if isinstance(modelo, str):
            def_mod = CatalogoModelos.obtener_modelo(modelo)
            if not def_mod:
                raise ValueError(f"Modelo '{modelo}' no encontrado en el catálogo.")
            modelo = def_mod
        es_emb = str(getattr(modelo, "categoria", "") or "").strip().lower() == "embedding"
        dir_destino_base = self.directorio_embeddings if es_emb else self.directorio_modelos
        dir_destino_base.mkdir(parents=True, exist_ok=True)
        es_pesos_nativos = getattr(modelo, "formato", "gguf") in ("safetensors", "pytorch")
        mod_id_limpio = str(getattr(modelo, "id", "") or "").strip()
        fname_limpio = str(getattr(modelo, "filename", "") or "").strip()
        if not mod_id_limpio or not re.fullmatch(r"[A-Za-z0-9._-]{1,160}", mod_id_limpio):
            raise ValueError(f"ID de modelo invalido o inseguro: '{mod_id_limpio}'")
        fname_norm = fname_limpio.replace("\\", "/")
        if not fname_norm or fname_norm.startswith("/") or ":" in fname_norm or ".." in fname_norm.split("/"):
            raise ValueError(f"Ruta de archivo de modelo invalida o insegura: '{fname_limpio}'")
        base_resuelta = dir_destino_base.resolve()
        if es_pesos_nativos:
            dir_destino_pesos = (dir_destino_base / mod_id_limpio).resolve()
            if not dir_destino_pesos.is_relative_to(base_resuelta):
                raise ValueError(f"Path traversal detectado en directorio de modelo: '{mod_id_limpio}'")
            dir_destino_pesos.mkdir(parents=True, exist_ok=True)
            ruta_archivo_final = (dir_destino_pesos / fname_norm).resolve()
        else:
            ruta_archivo_final = (dir_destino_base / fname_norm).resolve()
        if not ruta_archivo_final.is_relative_to(base_resuelta):
            raise ValueError(f"Path traversal detectado en archivo de modelo: '{fname_limpio}'")
        ruta_archivo_final.parent.mkdir(parents=True, exist_ok=True)

        # Limpiar posibles restos de versiones antiguas (.partial)
        ruta_antigua_partial = ruta_archivo_final.with_name(f"{ruta_archivo_final.name}.partial")
        if ruta_antigua_partial.exists():
            try:
                ruta_antigua_partial.unlink()
            except OSError:
                pass

        if not es_pesos_nativos:
            nombre_base_low = ruta_archivo_final.name.lower()
            if re.match(r"^(dspark|dflash|imatrix|mtp|draft|eagle\d?)[-_]", nombre_base_low):
                raise ValueError(
                    f"Archivo auxiliar/borrador no ejecutable de forma independiente: '{ruta_archivo_final.name}'. "
                    "No se descargara para evitar consumo innecesario de ancho de banda y disco."
                )

        def log(msg: str, pct: float = 0.0) -> None:
            if callback_progreso:
                callback_progreso(msg, pct)
            else:
                print(f"[{pct:.1f}%] {msg}")

        def _validar_peso(ruta_obj: Path) -> tuple[bool, str]:
            if es_pesos_nativos:
                if ruta_obj.suffix.lower() == ".safetensors":
                    return validar_archivo_safetensors(ruta_obj)
                return (ruta_obj.exists() and ruta_obj.stat().st_size > 16, "Archivo de pesos válido" if ruta_obj.exists() else "No existe")
            return validar_archivo_gguf(ruta_obj, modelo.tamano_gb)

        if ruta_archivo_final.exists() and ruta_archivo_final.stat().st_size > 0:
            es_val, mot_inval = _validar_peso(ruta_archivo_final)
            if not es_val:
                log(f"Archivo previo descartado por inválido/incompleto ({mot_inval}). Re-descargando...", 0.0)
                try:
                    ruta_archivo_final.unlink()
                except OSError:
                    pass
            elif modelo.sha256_esperado:
                hash_actual = calcular_sha256_archivo(ruta_archivo_final)
                if not hmac.compare_digest(hash_actual.lower(), modelo.sha256_esperado.lower()):
                    raise ValueError(
                        f"Integridad comprometida en modelo existente {ruta_archivo_final.name}: "
                        f"esperado {modelo.sha256_esperado}, actual {hash_actual}"
                    )
                log(f"El modelo ya está presente y verificado con SHA-256 en el Búnker: {ruta_archivo_final.name}", 100.0)
                self._registrar_en_cache(modelo, str(ruta_archivo_final))
                return ruta_archivo_final
            else:
                log(f"El modelo ya está presente y con cabecera GGUF válida: {ruta_archivo_final.name}", 100.0)
                self._registrar_en_cache(modelo, str(ruta_archivo_final))
                return ruta_archivo_final

        ruta_archivo_final.parent.mkdir(parents=True, exist_ok=True)
        if modelo.tamano_gb > 0 and not ruta_archivo_final.exists():
            ruta_parcial_est = ruta_archivo_final.with_suffix(ruta_archivo_final.suffix + ".part")
            bytes_ya = ruta_parcial_est.stat().st_size if ruta_parcial_est.exists() else 0
            bytes_req = max(0, int(modelo.tamano_gb * (1024 ** 3)) - bytes_ya)
            margen_seg = 256 * 1024 * 1024
            try:
                libre = shutil.disk_usage(ruta_archivo_final.parent).free
            except OSError:
                libre = None
            if libre is not None and bytes_req > 0 and libre < (bytes_req + margen_seg):
                raise ValueError(
                    f"Espacio insuficiente en disco para descargar '{modelo.filename}': "
                    f"disponibles {libre / (1024**3):.2f} GB, necesarios "
                    f"{(bytes_req + margen_seg) / (1024**3):.2f} GB (incluyendo margen de seguridad)."
                )

        es_ollama = (
            str(modelo.repo_hf or "").strip().startswith("library/")
            or str(modelo.id or "").strip().startswith("ollama-")
        )
        url_hf = f"https://huggingface.co/{modelo.repo_hf}/resolve/{modelo.revision}/{modelo.filename}"
        sha_esperado = modelo.sha256_esperado
        if es_ollama:
            repo_ollama = str(modelo.repo_hf or "").strip()
            if "/" not in repo_ollama and repo_ollama:
                repo_ollama = f"library/{repo_ollama}"
            log(f"Consultando manifiesto OCI y SHA-256 oficial en Ollama Registry para {repo_ollama}...", 1.0)
            res_oci = self._resolver_ollama_oci(repo_ollama, tag=modelo.revision if modelo.revision != "main" else "latest")
            if res_oci is None:
                raise ValueError(
                    f"No se pudo resolver la capa GGUF ni el SHA-256 en Ollama Registry para '{repo_ollama}'."
                )
            url_hf, sha_esperado, _size_oci = res_oci
        elif not sha_esperado and not es_pesos_nativos and self.cache is not None:
            try:
                verif_bd = self.cache.obtener_verificacion_catalogo("modelo", modelo.id)
                if verif_bd and verif_bd.get("url_verificada") and verif_bd.get("sha256_verificado"):
                    url_hf = str(verif_bd["url_verificada"])
                    sha_esperado = str(verif_bd["sha256_verificado"])
            except Exception as _exc_ign:
                logger.debug("No se pudo leer verificacion de catalogo para '%s': %s", modelo.id, _exc_ign)
        if not es_ollama and not sha_esperado and not permitir_inseguro:
            log(f"Consultando hash SHA-256 LFS en Hugging Face para {modelo.filename}...", 1.0)
            sha_esperado = self._resolver_sha256_remoto_hf(
                modelo.repo_hf,
                modelo.filename,
                modelo.revision,
            )
            if not sha_esperado and not es_pesos_nativos:
                url_alt = self._resolver_url_hf_fallback(modelo)
                if url_alt:
                    partes_alt = self._extraer_hf_desde_url_resolve(url_alt)
                    if partes_alt is not None:
                        repo_alt, rev_alt, file_alt = partes_alt
                        sha_alt = self._resolver_sha256_remoto_hf(repo_alt, file_alt, rev_alt)
                        if sha_alt:
                            log(f"Resolviendo espejo/nombre exacto en Hugging Face: {file_alt}...", 2.0)
                            url_hf = url_alt
                            sha_esperado = sha_alt

        try:
            try:
                DescargadorSeguro.descargar_archivo(
                    url=url_hf,
                    ruta_destino=ruta_archivo_final,
                    sha256_esperado=sha_esperado,
                    permitir_reanudacion=True,
                    permitir_inseguro=permitir_inseguro,
                    callback_progreso=callback_progreso,
                    user_agent="GuarIdA-Bunker-Downloader/1.0",
                    debe_cancelar=debe_cancelar,
                )
            except DescargaCanceladaError:
                raise
            except Exception as err_primario:
                err_txt = str(err_primario)
                es_not_found_o_unauth = ("404" in err_txt or "401" in err_txt) and not modelo.sha256_esperado
                if es_pesos_nativos and es_not_found_o_unauth:
                    ruta_sharded = self._descargar_pesos_sharded_hf(
                        modelo=modelo,
                        dir_destino=ruta_archivo_final.parent,
                        callback_progreso=callback_progreso,
                        debe_cancelar=debe_cancelar,
                    )
                    if ruta_sharded is not None:
                        log(f"Pesos Safetensors sharded de '{modelo.id}' integrados en {ruta_sharded.name}.", 100.0)
                        self._registrar_en_cache(modelo, str(ruta_sharded))
                        return ruta_sharded
                    raise err_primario
                if es_not_found_o_unauth:
                    url_alt = self._resolver_url_hf_fallback(modelo)
                    if url_alt and url_alt != url_hf:
                        sha_alt = modelo.sha256_esperado
                        if not sha_alt and not permitir_inseguro:
                            partes_alt = self._extraer_hf_desde_url_resolve(url_alt)
                            if partes_alt is not None:
                                sha_alt = self._resolver_sha256_remoto_hf(*partes_alt)
                        log(f"Resolviendo espejo/nombre exacto en Hugging Face: {url_alt.split('/')[-1]}...", 5.0)
                        DescargadorSeguro.descargar_archivo(
                            url=url_alt,
                            ruta_destino=ruta_archivo_final,
                            sha256_esperado=sha_alt,
                            permitir_reanudacion=True,
                            permitir_inseguro=permitir_inseguro,
                            callback_progreso=callback_progreso,
                            user_agent="GuarIdA-Bunker-Downloader/1.0",
                            debe_cancelar=debe_cancelar,
                        )
                        sha_esperado = sha_alt
                    else:
                        raise err_primario
                else:
                    raise err_primario

            es_val_desc, mot_desc = _validar_peso(ruta_archivo_final)
            if not es_pesos_nativos and es_val_desc and ruta_archivo_final.stat().st_size >= 1024 * 1024:
                es_val_desc, mot_desc = validar_integridad_gguf_estricta(ruta_archivo_final)
            if not es_val_desc:
                try:
                    ruta_archivo_final.unlink()
                except OSError:
                    pass
                raise ValueError(f"Fallo de integridad tras descarga en {modelo.filename}: {mot_desc}")

            if es_pesos_nativos:
                for comp in ("config.json", "tokenizer.json", "tokenizer_config.json", "generation_config.json"):
                    ruta_comp = ruta_archivo_final.parent / comp
                    if not ruta_comp.exists():
                        url_comp = f"https://huggingface.co/{modelo.repo_hf}/resolve/{modelo.revision}/{comp}"
                        try:
                            DescargadorSeguro.descargar_archivo(
                                url=url_comp,
                                ruta_destino=ruta_comp,
                                sha256_esperado=None,
                                permitir_reanudacion=False,
                                permitir_inseguro=permitir_inseguro,
                                user_agent="GuarIdA-Bunker-Downloader/1.0",
                            )
                        except Exception:
                            if ruta_comp.exists():
                                try:
                                    ruta_comp.unlink()
                                except OSError:
                                    pass

            if sha_esperado:
                log(f"Modelo {modelo.filename} verificado criptográficamente con SHA-256 e integrado.", 100.0)
            else:
                log(f"Modelo {modelo.filename} integrado (aviso: descargado sin hash SHA-256 verificado).", 100.0)
            self._registrar_en_cache(modelo, str(ruta_archivo_final))
            return ruta_archivo_final
        except Exception as e:
            log(f"Interrupción en la descarga de {modelo.filename}: {e}", 0.0)
            raise

    @staticmethod
    def _resolver_ollama_oci(
        repo_ollama: str,
        tag: str = "latest",
        fetch_fn: Optional[Callable[[str, int], bytes]] = None,
    ) -> Optional[tuple[str, str, int]]:
        """Resuelve URL del blob GGUF, SHA-256 y tamaño desde el registro OCI oficial de Ollama."""
        import json
        import urllib.request

        repo_limpio = str(repo_ollama or "").strip().strip("/")
        if not repo_limpio or ".." in repo_limpio:
            return None
        if "/" not in repo_limpio:
            repo_limpio = f"library/{repo_limpio}"

        def _fetch_default(url: str, timeout: int) -> bytes:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "GuarIdA-Bunker-Downloader/1.0",
                    "Accept": "application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read(1024 * 256)

        lector = fetch_fn or _fetch_default
        tags_probar = [tag] if tag == "latest" else [tag, "latest"]
        for t in tags_probar:
            try:
                url_man = f"https://registry.ollama.ai/v2/{repo_limpio}/manifests/{t}"
                raw = lector(url_man, 10)
                data = json.loads(raw.decode("utf-8"))
                for capa in data.get("layers") or []:
                    if not isinstance(capa, dict):
                        continue
                    if capa.get("mediaType") == "application/vnd.ollama.image.model":
                        digest = str(capa.get("digest") or "").strip().lower()
                        if digest.startswith("sha256:") and re.fullmatch(r"[0-9a-f]{64}", digest[7:]):
                            sha_hex = digest[7:]
                            size_b = int(capa.get("size") or 0)
                            url_blob = f"https://registry.ollama.ai/v2/{repo_limpio}/blobs/{digest}"
                            return url_blob, sha_hex, size_b
            except Exception:
                continue
        return None

    @staticmethod
    def _resolver_sha256_remoto_hf(
        repo_hf: str,
        filename: str,
        revision: str = "main",
        fetch_fn: Optional[Callable[[str, Optional[bytes], int], bytes]] = None,
        timeout_s: float = 10.0,
    ) -> Optional[str]:
        """Resuelve el hash SHA-256 LFS de un archivo en Hugging Face Hub antes de descargarlo."""
        import json
        import urllib.parse
        import urllib.request

        if not repo_hf or not filename or not revision:
            return None
        if ".." in filename or filename.startswith("/") or ".." in revision or revision.startswith("/"):
            return None
        try:
            repo_limpio = validar_repo_hf(repo_hf)
        except ValueError:
            return None

        timeout_int = max(2, int(timeout_s))

        def _fetch_default(url: str, data: Optional[bytes], timeout: int) -> bytes:
            headers = {"User-Agent": "GuarIdA-Bunker-Downloader/1.0"}
            if data is not None:
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read(1024 * 64)

        lector = fetch_fn or _fetch_default
        rev_enc = urllib.parse.quote(revision, safe="")
        file_enc = "/".join(urllib.parse.quote(part, safe="") for part in filename.split("/"))

        # 1. API paths-info de Hugging Face (devuelve lfs.oid con el SHA-256 real del binario)
        try:
            api_url = f"https://huggingface.co/api/models/{repo_limpio}/paths-info/{rev_enc}"
            payload = json.dumps({"paths": [filename]}).encode("utf-8")
            raw_json = lector(api_url, payload, timeout_int)
            items = json.loads(raw_json.decode("utf-8"))
            if isinstance(items, list):
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    if item.get("path") == filename or len(items) == 1:
                        lfs = item.get("lfs")
                        if isinstance(lfs, dict):
                            oid = str(lfs.get("oid") or "").strip().lower()
                            if re.fullmatch(r"[0-9a-f]{64}", oid):
                                return oid
        except Exception as _exc_ign:
            logger.debug("Fallo consulta tree API LFS HF para '%s/%s': %s", repo_limpio, filename, _exc_ign)

        # 2. Respaldo: puntero Git LFS en /raw/{revision}/{filename}
        try:
            raw_url = f"https://huggingface.co/{repo_limpio}/raw/{rev_enc}/{file_enc}"
            raw_ptr = lector(raw_url, None, 10)
            texto_ptr = raw_ptr[:1024].decode("utf-8", errors="ignore")
            if "https://git-lfs.github.com/spec/v1" in texto_ptr:
                m_oid = re.search(r"(?m)^oid\s+sha256:([0-9a-fA-F]{64})\s*$", texto_ptr)
                if m_oid:
                    return m_oid.group(1).lower()
        except Exception as _exc_ign:
            logger.debug("Fallo lectura puntero raw LFS HF para '%s/%s': %s", repo_limpio, filename, _exc_ign)

        return None

    @staticmethod
    def _extraer_hf_desde_url_resolve(url: str) -> Optional[tuple[str, str, str]]:
        """Extrae (repo_hf, revision, filename) desde una URL /resolve/ de Hugging Face."""
        m = re.match(
            r"^https://huggingface\.co/([^/]+/[^/]+)/resolve/([^/]+)/(.+)$",
            url.strip(),
        )
        if not m:
            return None
        return m.group(1), m.group(2), m.group(3)

    @staticmethod
    def _resolver_url_hf_fallback(modelo: DefinicionModeloCatalogo) -> Optional[str]:
        """Consulta la API de Hugging Face o espejos alternativos si el nombre exacto del .gguf varía."""
        import json
        import urllib.request

        espejos_por_id: dict[str, list[str]] = {
            "qwen4-35b-a3b-q4": [
                "bartowski/Qwen4-35B-A3B-GGUF",
                "unsloth/Qwen4-35B-A3B-GGUF",
                "ggml-org/Qwen4-35B-A3B-GGUF",
                "lmstudio-community/Qwen3.5-35B-A3B-GGUF",
                "ggml-org/Qwen3.5-35B-A3B-GGUF",
            ],
            "qwen3.8-27b-q4": [
                "unsloth/Qwen3.8-27B-GGUF",
            ],
            "gemma-4-26b-a4b-q4": [
                "unsloth/gemma-4-26B-A4B-it-GGUF",
                "bartowski/google_gemma-4-26B-A4B-it-GGUF",
                "lmstudio-community/gemma-4-26B-A4B-it-GGUF",
                "ggml-org/gemma-4-26B-A4B-it-GGUF",
            ],
            "gemma-4-12b-q4": [
                "bartowski/gemma-4-12B-it-GGUF",
                "unsloth/gemma-4-12b-it-GGUF",
                "lmstudio-community/gemma-4-12B-it-GGUF",
                "ggml-org/gemma-4-12B-it-GGUF",
            ],
            "bge-m3-q4": ["gpustack/bge-m3-GGUF", "cstr/bge-m3-GGUF", "CompendiumLabs/bge-m3-gguf"],
            "qwen3-embedding-0.6b-q5": ["smarttasks/Qwen3-Embedding-0.6B-GGUF", "Qwen/Qwen3-Embedding-0.6B-GGUF"],
            "nomic-embed-text-v2-moe-q4": ["nomic-ai/nomic-embed-text-v2-moe-GGUF"],
            "jina-embeddings-v2-code-q4": [
                "second-state/jina-embeddings-v2-base-code-GGUF",
                "gandolfi/jina-embeddings-v2-base-code-Q4_K_M-GGUF",
                "gaianet/jina-embeddings-v2-base-code-GGUF",
            ],
            "snowflake-arctic-embed-m-q4": [
                "mradermacher/snowflake-arctic-embed-m-GGUF",
                "gpustack/snowflake-arctic-embed-m-GGUF",
                "yixuan-chia/snowflake-arctic-embed-m-GGUF",
            ],
            "qwen3-8b-q4": ["Qwen/Qwen3-8B-GGUF", "bartowski/Qwen_Qwen3-8B-GGUF", "unsloth/Qwen3-8B-GGUF"],
            "qwen3-4b-q4": ["Qwen/Qwen3-4B-GGUF", "bartowski/Qwen_Qwen3-4B-GGUF", "unsloth/Qwen3-4B-GGUF"],
        }
        repos_candidatos = [modelo.repo_hf] + [
            r for r in espejos_por_id.get(modelo.id, []) if r != modelo.repo_hf
        ]
        cuant_lower = modelo.cuantizacion.lower().replace("_", "")

        for repo in repos_candidatos:
            api_url = f"https://huggingface.co/api/models/{repo}"
            try:
                req = urllib.request.Request(api_url, headers={"User-Agent": "GuarIdA-Bunker-Downloader/1.0"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    datos = json.loads(resp.read().decode("utf-8"))
                siblings = datos.get("siblings", [])
                ggufs_raw = [
                    s.get("rfilename", "")
                    for s in siblings
                    if s.get("rfilename", "").lower().endswith(".gguf")
                ]
                ggufs = [
                    g for g in ggufs_raw
                    if not Path(g).name.lower().startswith(("mmproj", "imatrix", "mtp-", "dflash", "dspark", "draft-", "eagle-"))
                    and "/mtp/" not in f"/{g.lower()}"
                    and not re.search(r"-\d{5}-of-\d{5}\.gguf$", g.lower())
                ]
                if not ggufs:
                    continue
                # Buscar coincidencia por cuantización (ej. q4_k_m, q8_0, f16)
                for g in ggufs:
                    gl = g.lower().replace("_", "").replace("-", "")
                    if cuant_lower in gl:
                        return f"https://huggingface.co/{repo}/resolve/main/{g}"
                # Si no hay Q4_K_M exacto, preferir Q8_0 o el primer .gguf disponible
                for pref in ("q4", "q5", "q8", "f16"):
                    for g in ggufs:
                        if pref in g.lower():
                            return f"https://huggingface.co/{repo}/resolve/main/{g}"
                return f"https://huggingface.co/{repo}/resolve/main/{ggufs[0]}"
            except Exception:
                continue
        return None

    @classmethod
    def sincronizar_catalogo_online(
        cls,
        gestor_cache: Optional[GestorCache] = None,
        timeout_s: float = 5.0,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
        resolver_sha_hf: Optional[Callable[[str, str, str], Optional[str]]] = None,
        resolver_fallback_hf: Optional[Callable[[DefinicionModeloCatalogo], Optional[str]]] = None,
        resolver_sha_tool: Optional[Callable[[str, str, Optional[str]], Optional[str]]] = None,
    ) -> dict[str, int]:
        """Verifica URLs y refresca hashes SHA-256 en SQLite al abrir el Modo Bunker."""
        import platform
        from guarida_manager.downloader.tools import GestorHerramientasBunker

        cache = gestor_cache or GestorCache()
        fn_sha_hf = resolver_sha_hf or (
            lambda r, f, rev: cls._resolver_sha256_remoto_hf(r, f, rev, timeout_s=timeout_s)
        )
        fn_fb_hf = resolver_fallback_hf or (lambda m: cls._resolver_url_hf_fallback(m))
        fn_sha_tool = resolver_sha_tool or (
            lambda hid, fname, url_d: GestorHerramientasBunker._resolver_sha256_remoto_github(
                hid, fname, timeout_s=timeout_s, url_descarga=url_d
            )
        )

        modelos_gguf = [
            m for m in list(CatalogoModelos.MODELOS.values())
            if getattr(m, "formato", "gguf") == "gguf" and "/" in (m.repo_hf or "")
        ]
        sistema = platform.system()
        herrs = [
            h for h in GestorHerramientasBunker.HERRAMIENTAS.values()
            if (h.url_win_x64 if sistema == "Windows" else h.url_linux_x64)
        ]
        total = max(1, len(modelos_gguf) + len(herrs))
        verif_mod = 0
        corr_mod = 0
        verif_herr = 0
        errores = 0

        for idx, mod in enumerate(modelos_gguf, 1):
            url_prim = f"https://huggingface.co/{mod.repo_hf}/resolve/{mod.revision}/{mod.filename}"
            try:
                sha = mod.sha256_esperado or fn_sha_hf(mod.repo_hf, mod.filename, mod.revision)
                url_ok = url_prim
                repo_ok = mod.repo_hf
                file_ok = mod.filename
                if not sha:
                    url_alt = fn_fb_hf(mod)
                    if url_alt:
                        partes = cls._extraer_hf_desde_url_resolve(url_alt)
                        if partes is not None:
                            repo_alt, rev_alt, file_alt = partes
                            sha_alt = fn_sha_hf(repo_alt, file_alt, rev_alt)
                            if sha_alt:
                                sha = sha_alt
                                url_ok = url_alt
                                repo_ok = repo_alt
                                file_ok = file_alt
                                corr_mod += 1
                if sha:
                    cache.guardar_verificacion_catalogo(
                        tipo="modelo",
                        item_id=mod.id,
                        url_verificada=url_ok,
                        sha256_verificado=sha,
                        repo_origen=repo_ok,
                        filename=file_ok,
                        estado_http=200,
                    )
                    verif_mod += 1
                else:
                    errores += 1
            except Exception:
                errores += 1
            if callback_progreso:
                callback_progreso(f"Verificando catalogo ({idx}/{total}): {mod.id}", (idx / total) * 100.0)

        base_idx = len(modelos_gguf)
        for j, h in enumerate(herrs, 1):
            url_h = h.url_win_x64 if sistema == "Windows" else h.url_linux_x64
            sha_h = h.sha256_win_x64 if sistema == "Windows" else h.sha256_linux_x64
            if not url_h:
                continue
            try:
                if not sha_h and "/releases/" in url_h:
                    sha_h = fn_sha_tool(h.id, Path(url_h).name or f"{h.id}.zip", url_h)
                if sha_h:
                    cache.guardar_verificacion_catalogo(
                        tipo="herramienta",
                        item_id=h.id,
                        url_verificada=url_h,
                        sha256_verificado=sha_h,
                        repo_origen=GestorHerramientasBunker.REPOS_GITHUB_HERRAMIENTAS.get(h.id),
                        filename=Path(url_h).name,
                        estado_http=200,
                    )
                    verif_herr += 1
                else:
                    errores += 1
            except Exception:
                errores += 1
            if callback_progreso:
                idx_g = base_idx + j
                callback_progreso(f"Verificando herramienta ({idx_g}/{total}): {h.id}", (idx_g / total) * 100.0)

        return {
            "modelos_verificados": verif_mod,
            "modelos_corregidos": corr_mod,
            "herramientas_verificadas": verif_herr,
            "errores": errores,
        }

    def descargar_cesta(
        self,
        cesta: CestaDescarga,
        region: RegionNormativa = RegionNormativa.ES_EU,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
        permitir_inseguro: bool = False,
    ) -> list[Path]:
        """Descarga todos los modelos de la cesta informando del avance global."""
        rutas_descargadas = []
        total_modelos = len(cesta.modelos)

        for i, mod in enumerate(cesta.modelos, 1):
            if callback_progreso:
                callback_progreso(f"\n[Lote {i}/{total_modelos}] Procesando {mod.nombre_legible}...", 0.0)

            ruta = self.descargar_modelo(
                modelo=mod,
                region=region,
                callback_progreso=callback_progreso,
                permitir_inseguro=permitir_inseguro,
            )
            rutas_descargadas.append(ruta)

        return rutas_descargadas

    @staticmethod
    def _descargar_pesos_sharded_hf(
        modelo: DefinicionModeloCatalogo,
        dir_destino: Path,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
        debe_cancelar: Optional[Callable[[], bool]] = None,
        permitir_inseguro: bool = False,
    ) -> Optional[Path]:
        """Descarga pesos Safetensors fragmentados (model-00001-of-0000N.safetensors) + metadatos desde HF."""
        import json
        import urllib.request

        api_url = f"https://huggingface.co/api/models/{modelo.repo_hf}"
        try:
            req = urllib.request.Request(api_url, headers={"User-Agent": "GuarIdA-Bunker-Downloader/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                datos = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return None

        siblings = [s.get("rfilename", "") for s in datos.get("siblings", [])]
        shards = sorted(
            r for r in siblings
            if r.lower().endswith(".safetensors") and "/" not in r and ".." not in r
        )
        if not shards:
            return None

        extras = [
            r for r in siblings
            if r in (
                "model.safetensors.index.json",
                "config.json",
                "tokenizer.json",
                "tokenizer_config.json",
                "generation_config.json",
                "special_tokens_map.json",
            )
        ]
        dir_destino.mkdir(parents=True, exist_ok=True)
        for idx, nombre in enumerate(shards + extras):
            dest = dir_destino / nombre
            url = f"https://huggingface.co/{modelo.repo_hf}/resolve/{modelo.revision}/{nombre}"
            sha_shard = None
            if nombre.endswith(".safetensors") and not permitir_inseguro:
                sha_shard = DescargadorModelos._resolver_sha256_remoto_hf(
                    modelo.repo_hf,
                    nombre,
                    modelo.revision,
                )
            DescargadorSeguro.descargar_archivo(
                url=url,
                ruta_destino=dest,
                sha256_esperado=sha_shard,
                permitir_reanudacion=nombre.endswith(".safetensors"),
                permitir_inseguro=permitir_inseguro,
                callback_progreso=callback_progreso if idx < len(shards) else None,
                user_agent="GuarIdA-Bunker-Downloader/1.0",
                debe_cancelar=debe_cancelar,
            )
            if nombre.endswith(".safetensors"):
                ok_st, mot_st = validar_archivo_safetensors(dest)
                if not ok_st:
                    try:
                        dest.unlink()
                    except OSError:
                        pass
                    raise ValueError(f"Fallo de integridad en fragmento {nombre}: {mot_st}")
        return dir_destino

    def archivar_modelo_sin_archivo(self, modelo_id: str) -> bool:
        """Elimina el archivo .gguf para liberar espacio en disco manteniendo el registro en SQLite."""
        modelo_dict = self.cache.obtener_modelo(modelo_id)
        if not modelo_dict:
            return False

        ruta_local = modelo_dict.get("ruta_local")
        if ruta_local and Path(ruta_local).exists():
            try:
                os.remove(Path(ruta_local))
            except Exception as _exc_ign:
                logger.debug("No se pudo eliminar archivo '%s' al archivar '%s': %s", ruta_local, modelo_id, _exc_ign)

        # Preservar automáticamente el mejor benchmark en la tabla de configuraciones óptimas si no existe
        benchmarks = self.cache.listar_benchmarks_por_modelo(modelo_id)
        if benchmarks:
            mejor_b = benchmarks[0]
            config_existente = self.cache.obtener_configuracion_optima(modelo_id, mejor_b["hash_hardware"])
            if not config_existente:
                self.cache.guardar_configuracion_optima(
                    ConfiguracionOptimaRegistro(
                        modelo_id=modelo_id,
                        hash_hardware=mejor_b["hash_hardware"],
                        n_gpu_layers=mejor_b["n_gpu_layers"],
                        ctx_size=mejor_b["ctx_size"],
                        batch_size=512,
                        kv_cache_tipo="q4_0",
                        tok_s_medido=mejor_b["tok_s"],
                        gtt_pico_mb=mejor_b["gtt_pico_mb"],
                        fecha_afinamiento=datetime.now(timezone.utc).isoformat(),
                        motivo_descarte_o_nota=f"Afinamiento preservado al archivar: {mejor_b['tok_s']} t/s con {mejor_b['n_gpu_layers']} capas GPU",
                        es_recomendada=True,
                    )
                )

        registro_actualizado = ModeloRegistro(
            id=modelo_dict["id"],
            repo_hf=modelo_dict["repo_hf"],
            filename=modelo_dict["filename"],
            ruta_local="",
            estado="archivado_sin_archivo",
            motivo_descarte=modelo_dict.get("motivo_descarte"),
            license=modelo_dict.get("license"),
            training_summary_url=modelo_dict.get("training_summary_url"),
        )
        self.cache.guardar_modelo(registro_actualizado)
        return True

    def consultar_afinamiento_guardado(
        self, modelo_id: str, hash_hardware: str
    ) -> Optional[dict[str, Any]]:
        """Recupera la mejor configuración afinada guardada en el histórico para este hardware."""
        return self.cache.obtener_configuracion_optima(modelo_id, hash_hardware)

    def _registrar_en_cache(self, modelo: DefinicionModeloCatalogo, ruta_local: str) -> None:
        registro = ModeloRegistro(
            id=modelo.id,
            repo_hf=modelo.repo_hf,
            filename=modelo.filename,
            ruta_local=ruta_local,
            estado="descargado",
            motivo_descarte=None,
            license=modelo.licencia,
            training_summary_url=modelo.training_summary_url,
        )
        self.cache.guardar_modelo(registro)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Gestor de descarga y catálogo de modelos GGUF de GuarIdA.")
    parser.add_argument("--descargar", type=str, help="ID del modelo del catálogo a descargar (ej. bge-m3-q4 o nomic-embed-text-v1.5)")
    parser.add_argument("--listar", action="store_true", help="Listar modelos disponibles en el catálogo")
    parser.add_argument("--categoria", type=str, default=None, help="Filtrar por categoría (coder, chat, embedding, etc.)")
    args = parser.parse_args()

    if args.listar:
        print("\nModelos disponibles en catálogo:")
        for m in list(CatalogoModelos.MODELOS.values()):
            if not args.categoria or m.categoria.lower() == args.categoria.lower():
                print(f"  * {m.id:<25} [{m.categoria:<10}] {m.tamano_gb:.2f} GB - {m.nombre_legible}")
    elif args.descargar:
        descargador = DescargadorModelos()
        print(f">> Iniciando descarga de '{args.descargar}'...")
        try:
            ruta = descargador.descargar_modelo(args.descargar, permitir_inseguro=False)
            print(f"[OK] Modelo descargado y registrado en: {ruta}")
        except Exception as e:
            print(f"[ERROR]: {e}")
            raise
