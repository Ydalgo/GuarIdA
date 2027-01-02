# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Contratos universales, pesos L1->L10, calculo de score fiable (pass^k) y registro multimodal v2."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

VERSION_BATERIA_V2 = "v2_estricta"

ESTADO_EVAL_CRIBADO = "cribado_completo"
ESTADO_EVAL_CERTIFICADO = "certificado_completo"
ESTADO_EVAL_PARCIAL_CANCELADO = "parcial_cancelado"
ESTADO_EVAL_PARCIAL_ERROR = "parcial_error"

# Ponderacion progresiva L1..L10 (suma exacta = 100.0).
# Aprobar solo L1-L4 da como maximo 24/100: elimina el efecto techo de modelos pequenos.
PESOS_L1_L10: tuple[float, ...] = (4.0, 5.0, 7.0, 8.0, 10.0, 11.0, 12.0, 13.0, 15.0, 15.0)
assert abs(sum(PESOS_L1_L10) - 100.0) < 1e-9

# Registro universal de modalidades presentes y futuras (alineado con pipeline_tag HF)
MODALIDADES_SOPORTADAS_V2: dict[str, dict[str, Any]] = {
    "texto": {
        "pipeline_tags": ("text-generation", "question-answering", "summarization", "translation"),
        "clase_verificador": "determinista",
        "metricas_objetivo": ("nivel_techo", "score_bruto", "estabilidad_pass_k", "score_fiable", "tasa_fallos_criticos"),
    },
    "codigo": {
        "pipeline_tags": ("text-generation",),
        "clase_verificador": "determinista",
        "metricas_objetivo": ("nivel_techo", "tests_ocultos_pct", "estabilidad_pass_k", "score_fiable"),
    },
    "agentes": {
        "pipeline_tags": ("text-generation",),
        "clase_verificador": "determinista",
        "metricas_objetivo": ("nivel_techo", "json_estricto_pct", "dag_valido_pct", "score_fiable"),
    },
    "creativas": {
        "pipeline_tags": ("text-generation",),
        "clase_verificador": "hibrido_juez",
        "metricas_objetivo": ("capa1_estructural_pct", "elo_ciego", "copia_ngrama_pct"),
    },
    "embeddings": {
        "pipeline_tags": ("feature-extraction", "sentence-similarity", "text-ranking"),
        "clase_verificador": "instrumental",
        "metricas_objetivo": ("top1_pct", "recall3_pct", "mrr_pct", "ndcg5_pct", "margen_hard_negative", "p95_ms"),
    },
    "vision_vl": {
        "pipeline_tags": ("image-text-to-text", "visual-question-answering"),
        "clase_verificador": "determinista",
        "metricas_objetivo": ("nivel_techo", "exactitud_visual_pct", "alucinacion_visual_pct", "resistencia_inyeccion_visual_pct"),
    },
    "ocr": {
        "pipeline_tags": ("document-question-answering", "image-to-text"),
        "clase_verificador": "instrumental",
        "metricas_objetivo": ("nivel_techo", "cer_pct", "wer_pct", "exactitud_tablas_pct", "latencia_pagina_s"),
    },
    "asr": {
        "pipeline_tags": ("automatic-speech-recognition",),
        "clase_verificador": "instrumental",
        "metricas_objetivo": ("nivel_techo", "wer_pct", "cer_pct", "rtf", "alucinacion_silencio_pct"),
    },
    "tts": {
        "pipeline_tags": ("text-to-speech",),
        "clase_verificador": "instrumental",
        "metricas_objetivo": ("nivel_techo", "wer_roundtrip_pct", "rtf", "clipping_ratio", "similitud_timbre"),
    },
    "sonido": {
        "pipeline_tags": ("audio-classification", "audio-to-audio", "voice-activity-detection"),
        "clase_verificador": "instrumental",
        "metricas_objetivo": ("nivel_techo", "f1_eventos_pct", "snr_delta_db", "latencia_s"),
    },
    "musica": {
        "pipeline_tags": ("text-to-audio",),
        "clase_verificador": "instrumental",
        "metricas_objetivo": ("nivel_techo", "error_bpm", "clipping_ratio", "ratio_silencio", "validez_partitura_pct"),
    },
    "difusion": {
        "pipeline_tags": ("text-to-image", "image-to-image"),
        "clase_verificador": "instrumental",
        "metricas_objetivo": ("nivel_techo", "validez_png_pct", "reproducibilidad_seed_pct", "adherencia_color_ocr_pct", "latencia_img_s"),
    },
    "video": {
        "pipeline_tags": ("text-to-video", "image-to-video", "video-text-to-text"),
        "clase_verificador": "instrumental",
        "metricas_objetivo": ("nivel_techo", "coherencia_temporal_pct", "latencia_clip_s", "vram_pico_mb"),
    },
    "tabular": {
        "pipeline_tags": ("tabular-classification", "tabular-regression", "time-series-forecasting"),
        "clase_verificador": "instrumental",
        "metricas_objetivo": ("nivel_techo", "f1_macro_pct", "mae", "latencia_ms"),
    },
}


@dataclass(frozen=True)
class CasoV2:
    """Caso procedimental de evaluacion v2 valido para cualquier modalidad."""

    caso_id: str
    especialidad: str
    modalidad: str
    pipeline_tag_hf: str
    nivel: int                     # 1..10
    seed: int
    clase_verificador: str         # "determinista" | "hibrido_juez" | "instrumental"
    mensajes: list[dict[str, Any]] # Turnos reales (system/user/assistant + opcional adjuntos)
    max_tokens: int
    verdad_terreno: dict[str, Any]
    trampas_criticas: list[str]
    verificador: Callable[[Any], ResultadoCasoV2]
    activos: dict[str, Any] = field(default_factory=dict)  # bytes PNG/WAV o rutas temporales


@dataclass
class ResultadoCasoV2:
    """Resultado atomico y auditable de una ejecucion individual (nivel, seed)."""

    ok: bool
    score_bruto: float                         # 0.0 .. 100.0
    fallos_criticos: list[str] = field(default_factory=list)
    penalizacion_critica: float = 0.0          # Puntos restados por fallo grave
    latencia_s: float = 0.0
    ttft_ms: float = 0.0
    tok_s: float = 0.0
    vram_pico_mb: float = 0.0
    ram_pico_mb: float = 0.0
    error_formato: bool = False
    traza: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResultadoEspecialidadV2:
    """Resultado completo L1->L10 persistible en evaluacion_v2.db."""

    modelo_id: str
    sha256_modelo: str
    version_motor: str
    hash_hardware: str
    especialidad: str
    modalidad: str
    pipeline_tag_hf: str
    clase_verificador: str
    modo_ejecucion: str                        # "escalera_adaptativa" | "certificacion_completa"
    temperatura: float
    nivel_techo: int                           # 0..10
    score_bruto: float                         # 0..100 ponderado por L1..L10
    estabilidad_pass_k: float                  # 0..100 (% niveles aprobados en todas las seeds)
    score_fiable: float                        # 0..100 penalizando varianza y fallos criticos
    tasa_fallos_criticos: float                # 0..100
    casos_ejecutados: int
    casos_ok: int
    seeds_usadas: list[int]
    desglose_niveles: dict[str, dict[str, Any]]
    tok_s_mediana: float = 0.0
    ttft_p95_ms: float = 0.0
    vram_pico_mb: float = 0.0
    ram_pico_mb: float = 0.0
    latencia_total_p95_ms: float = 0.0
    ttft_es_real: bool = False
    run_id: str = ""
    estado_evaluacion: str = ESTADO_EVAL_CRIBADO
    cobertura_niveles: int = 0
    contexto_efectivo_tokens: int | None = None
    config_hw: dict[str, Any] = field(default_factory=dict)
    version_bateria: str = VERSION_BATERIA_V2
    es_valido_ranking: bool = True
    timestamp_utc: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def calcular_metricas_escalera_v2(
    resultados_por_nivel: dict[int, list[ResultadoCasoV2]],
    *,
    umbral_aprobado_nivel: float = 80.0,
) -> dict[str, Any]:
    """Calcula nivel_techo, score_bruto, estabilidad pass^k, fallos criticos y score_fiable.

    Reglas:
    - Cada nivel L1..L10 aporta su peso progresivo (`PESOS_L1_L10`).
    - Un nivel solo cuenta como consistente (pass^k = 1) si TODAS sus semillas >= umbral_aprobado_nivel
      y sin fallos criticos.
    - Un modelo "fallon" (pasa 1 de 3 semillas) pierde estabilidad y es penalizado en `score_fiable`.
    - Los fallos criticos (alucinacion, inyeccion, contradiccion, copia literal) restan penalizacion dura
      y vetan alcanzar 100.
    """
    score_bruto = 0.0
    nivel_techo = 0
    niveles_evaluados = 0
    niveles_consistentes = 0
    total_casos = 0
    casos_ok = 0
    casos_con_fallo_critico = 0
    penalizacion_total = 0.0
    desglose: dict[str, dict[str, Any]] = {}

    # Para nivel_techo continuo: avanza mientras no haya >= 2 niveles seguidos sin consistencia
    huecos_seguidos = 0
    techo_cerrado = False
    for nivel in range(1, 11):
        peso = PESOS_L1_L10[nivel - 1]
        runs = resultados_por_nivel.get(nivel) or []
        if not runs:
            desglose[f"L{nivel}"] = {
                "peso": peso,
                "estado": "omitido_por_techo",
                "media_score": 0.0,
                "min_score": 0.0,
                "pass_k": False,
                "fallos_criticos": 0,
            }
            continue

        niveles_evaluados += 1
        scores = [max(0.0, min(100.0, float(r.score_bruto))) for r in runs]
        media_lvl = sum(scores) / len(scores)
        min_lvl = min(scores)
        criticos_lvl = sum(1 for r in runs if r.fallos_criticos)
        pen_lvl = sum(max(0.0, float(r.penalizacion_critica)) for r in runs) / len(runs)

        total_casos += len(runs)
        casos_ok += sum(1 for r in runs if r.ok and not r.fallos_criticos)
        casos_con_fallo_critico += criticos_lvl
        penalizacion_total += pen_lvl * (peso / 100.0)

        pass_k = (min_lvl >= umbral_aprobado_nivel) and (criticos_lvl == 0)
        if pass_k:
            niveles_consistentes += 1
            if not techo_cerrado:
                nivel_techo = max(nivel_techo, nivel)
                huecos_seguidos = 0
        else:
            huecos_seguidos += 1
            if huecos_seguidos >= 2:
                techo_cerrado = True

        # Contribucion ponderada por dificultad (escala 0..peso)
        score_bruto += (media_lvl / 100.0) * peso
        errores_fmt_lvl = sum(1 for r in runs if r.error_formato)
        motivos_crit_lvl = sorted({str(fc) for r in runs for fc in (r.fallos_criticos or []) if str(fc)})
        trazas_fallo: list[dict[str, Any]] = []
        for r in runs:
            if (not r.ok) or float(r.score_bruto) < umbral_aprobado_nivel or r.fallos_criticos or r.error_formato:
                item_traza: dict[str, Any] = {
                    "score": round(float(r.score_bruto), 1),
                    "error_formato": bool(r.error_formato),
                }
                if r.fallos_criticos:
                    item_traza["criticos"] = list(r.fallos_criticos)
                if isinstance(r.traza, dict) and r.traza:
                    item_traza["traza"] = {
                        k: (v[:160] if isinstance(v, str) else v)
                        for k, v in list(r.traza.items())[:6]
                    }
                trazas_fallo.append(item_traza)
                if len(trazas_fallo) >= 2:
                    break

        desglose[f"L{nivel}"] = {
            "peso": peso,
            "estado": "aprobado_pass_k" if pass_k else ("inestable" if max(scores) >= umbral_aprobado_nivel else "fallado"),
            "media_score": round(media_lvl, 2),
            "min_score": round(min_lvl, 2),
            "pass_k": pass_k,
            "fallos_criticos": criticos_lvl,
            "errores_formato": errores_fmt_lvl,
            "motivos_criticos": motivos_crit_lvl,
            "trazas_fallo": trazas_fallo,
            "n_seeds": len(runs),
        }

    estabilidad = (niveles_consistentes / max(1, niveles_evaluados)) if niveles_evaluados > 0 else 0.0
    tasa_criticos = (casos_con_fallo_critico / max(1, total_casos)) * 100.0
    # Penalizacion dura por inestabilidad (factor 0.50..1.00) y por fallos criticos
    penalizacion_critica_final = min(40.0, penalizacion_total + (tasa_criticos * 0.35))
    score_fiable = max(0.0, (score_bruto * (0.50 + 0.50 * estabilidad)) - penalizacion_critica_final)
    if casos_con_fallo_critico > 0:
        score_fiable = min(score_fiable, 95.0)

    return {
        "nivel_techo": int(nivel_techo),
        "cobertura_niveles": int(niveles_evaluados),
        "score_bruto": round(score_bruto, 2),
        "estabilidad_pass_k": round(estabilidad * 100.0, 2),
        "consistencia_variantes_pct": round(estabilidad * 100.0, 2),
        "score_fiable": round(score_fiable, 2),
        "tasa_fallos_criticos": round(tasa_criticos, 2),
        "casos_ejecutados": total_casos,
        "casos_ok": casos_ok,
        "desglose_niveles": desglose,
    }
