# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Calculadores deterministas de metricas para suites multimodales (F5)."""

from __future__ import annotations

import struct
from typing import Any


def _levenshtein(a: list[str] | str, b: list[str] | str) -> int:
    if len(a) < len(b):
        return _levenshtein(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + (0 if ca == cb else 1)))
        prev = curr
    return prev[-1]


def calcular_cer_wer(referencia: str, hipotesis: str) -> dict[str, float]:
    """Calcula Character Error Rate (CER) y Word Error Rate (WER) en porcentaje."""
    ref_norm = " ".join(str(referencia or "").strip().lower().split())
    hyp_norm = " ".join(str(hipotesis or "").strip().lower().split())
    if not ref_norm:
        err = 0.0 if not hyp_norm else 100.0
        return {"cer_pct": err, "wer_pct": err}
    cer = (_levenshtein(ref_norm, hyp_norm) / max(1, len(ref_norm))) * 100.0
    ref_w = ref_norm.split()
    hyp_w = hyp_norm.split()
    wer = (_levenshtein(ref_w, hyp_w) / max(1, len(ref_w))) * 100.0
    return {"cer_pct": round(cer, 2), "wer_pct": round(wer, 2)}


def calcular_rtf(tiempo_procesamiento_s: float, duracion_audio_s: float) -> float:
    """Real-Time Factor (menor que 1.0 significa mas rapido que tiempo real)."""
    dur = float(duracion_audio_s)
    if dur <= 0:
        raise ValueError("La duracion de audio debe ser mayor que 0.")
    return round(max(0.0, float(tiempo_procesamiento_s)) / dur, 4)


def evaluar_tts_roundtrip(
    texto_origen: str,
    texto_transcrito: str,
    *,
    tiempo_sintesis_s: float,
    duracion_audio_s: float,
    similitud_timbre: float | None = None,
) -> dict[str, Any]:
    """Evalua TTS/clonacion mediante transcripcion round-trip (WER) y RTF."""
    errs = calcular_cer_wer(texto_origen, texto_transcrito)
    out: dict[str, Any] = {
        "wer_roundtrip_pct": errs["wer_pct"],
        "cer_roundtrip_pct": errs["cer_pct"],
        "rtf": calcular_rtf(tiempo_sintesis_s, duracion_audio_s),
    }
    if similitud_timbre is not None:
        out["similitud_timbre"] = round(float(similitud_timbre), 4)
    return out


def evaluar_audio_musica_stats(
    muestras: list[float],
    sample_rate: int,
    *,
    umbral_silencio: float = 0.01,
    umbral_clipping: float = 0.99,
) -> dict[str, float]:
    """Mide duracion, ratio de silencio y clipping de una senal PCM normalizada [-1, 1]."""
    sr = max(1, int(sample_rate))
    n = len(muestras)
    if n == 0:
        return {"duracion_s": 0.0, "ratio_silencio": 1.0, "clipping_ratio": 0.0}
    sil = sum(1 for x in muestras if abs(float(x)) <= umbral_silencio)
    clip = sum(1 for x in muestras if abs(float(x)) >= umbral_clipping)
    return {
        "duracion_s": round(n / sr, 3),
        "ratio_silencio": round(sil / n, 4),
        "clipping_ratio": round(clip / n, 4),
    }


def validar_imagen_png_bytes(data: bytes) -> dict[str, Any]:
    """Valida firma PNG y extrae dimensiones IHDR sin dependencias externas (PIL)."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < 24:
        return {"ok": False, "error": "Buffer PNG demasiado corto."}
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return {"ok": False, "error": "Firma PNG o bloque IHDR invalido."}
    width, height = struct.unpack(">II", data[16:24])
    return {
        "ok": width > 0 and height > 0,
        "width": int(width),
        "height": int(height),
        "bytes": len(data),
    }
