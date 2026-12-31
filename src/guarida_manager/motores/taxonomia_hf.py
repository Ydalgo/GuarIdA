# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Taxonomia Hugging Face (pipeline_tag), cobertura real de tests y modo de interaccion UI."""

from __future__ import annotations

import urllib.parse
from pathlib import Path
from typing import Any, Optional

from guarida_manager.motores.clasificador_gguf import clasificar_modelo_preventivo

REPO_ISSUES_URL = "https://github.com/Ydalgo/GuarIdA/issues/new"

# Mapa: pipeline_tag -> (familia_hf, estado_tests, modo_interaccion_chat)
# estado_tests: "activo" | "parcial_sin_runner" | "sin_tests"
TAXONOMIA_PIPELINE_TAGS: dict[str, tuple[str, str, str]] = {
    # Natural Language Processing
    "text-generation": ("Natural Language Processing", "activo", "chat_texto"),
    "summarization": ("Natural Language Processing", "activo", "chat_texto"),
    "translation": ("Natural Language Processing", "activo", "chat_texto"),
    "question-answering": ("Natural Language Processing", "activo", "chat_texto"),
    "text-classification": ("Natural Language Processing", "parcial_sin_runner", "chat_texto"),
    "zero-shot-classification": ("Natural Language Processing", "sin_tests", "chat_texto"),
    "token-classification": ("Natural Language Processing", "sin_tests", "chat_texto"),
    "table-question-answering": ("Natural Language Processing", "sin_tests", "chat_texto"),
    "fill-mask": ("Natural Language Processing", "sin_tests", "inspector_embeddings"),
    "feature-extraction": ("Natural Language Processing", "activo", "inspector_embeddings"),
    "sentence-similarity": ("Natural Language Processing", "activo", "inspector_embeddings"),
    "text-ranking": ("Natural Language Processing", "activo", "inspector_embeddings"),
    # Multimodal
    "image-text-to-text": ("Multimodal", "parcial_sin_runner", "chat_multimodal_imagen"),
    "visual-question-answering": ("Multimodal", "parcial_sin_runner", "chat_multimodal_imagen"),
    "document-question-answering": ("Multimodal", "parcial_sin_runner", "extractor_ocr_documento"),
    "visual-document-retrieval": ("Multimodal", "sin_tests", "extractor_ocr_documento"),
    "audio-text-to-text": ("Multimodal", "sin_tests", "transcriptor_audio"),
    "video-text-to-text": ("Multimodal", "sin_tests", "generico_no_chat"),
    "image-text-to-image": ("Multimodal", "sin_tests", "generador_imagen"),
    "image-text-to-video": ("Multimodal", "sin_tests", "generico_no_chat"),
    "any-to-any": ("Multimodal", "sin_tests", "chat_multimodal_imagen"),
    # Computer Vision
    "text-to-image": ("Computer Vision", "parcial_sin_runner", "generador_imagen"),
    "image-to-text": ("Computer Vision", "parcial_sin_runner", "extractor_ocr_documento"),
    "image-to-image": ("Computer Vision", "sin_tests", "generador_imagen"),
    "image-classification": ("Computer Vision", "sin_tests", "generico_no_chat"),
    "object-detection": ("Computer Vision", "sin_tests", "generico_no_chat"),
    "image-segmentation": ("Computer Vision", "sin_tests", "generico_no_chat"),
    "depth-estimation": ("Computer Vision", "sin_tests", "generico_no_chat"),
    "text-to-video": ("Computer Vision", "sin_tests", "generico_no_chat"),
    "image-to-video": ("Computer Vision", "sin_tests", "generico_no_chat"),
    "video-to-video": ("Computer Vision", "sin_tests", "generico_no_chat"),
    "text-to-3d": ("Computer Vision", "sin_tests", "generico_no_chat"),
    "image-to-3d": ("Computer Vision", "sin_tests", "generico_no_chat"),
    # Audio
    "automatic-speech-recognition": ("Audio", "parcial_sin_runner", "transcriptor_audio"),
    "text-to-speech": ("Audio", "parcial_sin_runner", "sintetizador_voz"),
    "text-to-audio": ("Audio", "parcial_sin_runner", "sintetizador_voz"),
    "audio-to-audio": ("Audio", "sin_tests", "transcriptor_audio"),
    "audio-classification": ("Audio", "sin_tests", "generico_no_chat"),
    "voice-activity-detection": ("Audio", "sin_tests", "generico_no_chat"),
    # Tabular / RL / Other
    "tabular-classification": ("Tabular", "sin_tests", "generico_no_chat"),
    "tabular-regression": ("Tabular", "sin_tests", "generico_no_chat"),
    "time-series-forecasting": ("Tabular", "sin_tests", "generico_no_chat"),
    "reinforcement-learning": ("Reinforcement Learning", "sin_tests", "generico_no_chat"),
    "robotics": ("Reinforcement Learning", "sin_tests", "generico_no_chat"),
    "graph-ml": ("Other", "sin_tests", "generico_no_chat"),
}


def construir_url_issue_github_test(
    pipeline_tag: str,
    modelo_id: str,
    *,
    repo_issues_url: str = REPO_ISSUES_URL,
) -> str:
    """Genera URL pre-rellenada para solicitar tests faltantes de un pipeline_tag en GitHub."""
    titulo = f"[Tests] Añadir batería de métricas para '{pipeline_tag}' ({modelo_id})"
    cuerpo = (
        f"Solicitud de tests para la categoría Hugging Face **`{pipeline_tag}`**.\n\n"
        f"- **Modelo de referencia:** `{modelo_id}`\n"
        "- **Motivo:** Actualmente GuarIdA no tiene tests ejecutables completos para esta categoría.\n"
        "- **Métricas sugeridas:** (añade aquí tus métricas objetivo)\n"
    )
    params = urllib.parse.urlencode(
        {"title": titulo, "body": cuerpo, "labels": "enhancement,benchmarks"}
    )
    return f"{repo_issues_url}?{params}"


def clasificar_pipeline_tags_modelo(
    modelo_id: str,
    *,
    ruta_local: Optional[Path | str] = None,
    categoria_catalogo: Optional[str] = None,
    filename: Optional[str] = None,
    repo_hf: Optional[str] = None,
    pipeline_tag_hf: Optional[str] = None,
    tags_hf: Optional[list[str]] = None,
    tamano_gb: Optional[float] = None,
    ram_total_gb: Optional[float] = None,
) -> dict[str, Any]:
    """Devuelve todas las categorias HF aplicables, cobertura de tests, avisos y modo UI chat."""
    base = clasificar_modelo_preventivo(
        modelo_id,
        ruta_local=ruta_local,
        categoria_catalogo=categoria_catalogo,
        filename=filename,
        repo_hf=repo_hf,
        tamano_gb=tamano_gb,
        ram_total_gb=ram_total_gb,
    )
    tags_detectados: list[str] = []

    def _add(t: str) -> None:
        tn = str(t or "").strip().lower()
        if tn in TAXONOMIA_PIPELINE_TAGS and tn not in tags_detectados:
            tags_detectados.append(tn)

    # 1. Tags explicitos de Hugging Face (si vienen del catalogo o API online)
    if pipeline_tag_hf:
        _add(pipeline_tag_hf)
    for t in (tags_hf or []):
        _add(t)

    # 2. Inferencia desde cabecera GGUF + clasificador preventivo
    secs = set(base.secciones)
    if "embedding" in secs:
        _add("feature-extraction")
        _add("sentence-similarity")
        _add("text-ranking")
    if "asr" in secs:
        _add("automatic-speech-recognition")
    if "difusion" in secs:
        _add("text-to-image")
    if "ocr" in secs:
        _add("document-question-answering")
        _add("image-to-text")
    if "vision_vl" in secs:
        _add("image-text-to-text")
        _add("visual-question-answering")
    if "generativo" in secs:
        _add("text-generation")
        _add("question-answering")
        _add("summarization")
        _add("translation")

    detalle_tags: list[dict[str, Any]] = []
    avisos_sin_tests: list[dict[str, Any]] = []
    modos_ui: list[str] = []
    for tag in tags_detectados:
        familia, estado, modo_ui = TAXONOMIA_PIPELINE_TAGS[tag]
        if modo_ui not in modos_ui:
            modos_ui.append(modo_ui)
        entry: dict[str, Any] = {
            "pipeline_tag": tag,
            "familia": familia,
            "estado_tests": estado,
            "modo_interaccion": modo_ui,
        }
        if estado != "activo":
            msg = (
                f"Métricas definidas pero runner pendiente para '{tag}'."
                if estado == "parcial_sin_runner"
                else f"No existen tests actualmente para la categoría '{tag}'."
            )
            url_issue = construir_url_issue_github_test(tag, modelo_id)
            entry["advertencia"] = msg
            entry["url_solicitar_test_github"] = url_issue
            avisos_sin_tests.append(
                {
                    "pipeline_tag": tag,
                    "mensaje": msg,
                    "url_github": url_issue,
                }
            )
        detalle_tags.append(entry)

    modo_principal = modos_ui[0] if modos_ui else "generico_no_chat"
    return {
        "modelo_id": modelo_id,
        "arquitectura_gguf": base.arquitectura_gguf,
        "motor_recomendado": base.motor_recomendado,
        "compatible_llama_server": base.compatible_llama_server,
        "pipeline_tags": detalle_tags,
        "total_pipeline_tags": len(detalle_tags),
        "modos_interaccion_chat": modos_ui,
        "modo_interaccion_principal": modo_principal,
        "tiene_tests_faltantes": bool(avisos_sin_tests),
        "avisos_sin_tests": avisos_sin_tests,
        "alertas_preventivas": list(base.alertas_preventivas),
    }
