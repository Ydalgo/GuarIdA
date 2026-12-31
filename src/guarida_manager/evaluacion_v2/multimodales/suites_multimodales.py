# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Suites multimodales v2 (L1->L10) con activos procedimentales por seed: Vision/VL, OCR, ASR, TTS, Sonido, Musica, Difusion."""

from __future__ import annotations

import json
import random
from typing import Any, Callable, Optional

from guarida_manager.evaluacion_v2.contrato import CasoV2, ResultadoCasoV2
from guarida_manager.evaluacion_v2.generador_seed import (
    generar_entidades_seed,
    generar_png_cuadrantes_seed,
    generar_wav_sintetico_seed,
)
from guarida_manager.motores.baterias_multimodales import (
    calcular_cer_wer,
    calcular_rtf,
    evaluar_audio_musica_stats,
    validar_imagen_png_bytes,
)


def _json_puro(resp: Any) -> Optional[dict[str, Any]]:
    s = str(resp or "").strip()
    if not s or "```" in s or not (s.startswith("{") and s.endswith("}")):
        return None
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 1. VISION / VL (PNG procedimental de cuadrantes + anti-alucinacion NO_PRESENTE)
# ---------------------------------------------------------------------------


def generar_caso_vision_vl(nivel: int, seed: int) -> CasoV2:
    png_bytes, meta = generar_png_cuadrantes_seed(seed, width=128, height=128)
    cuads = meta["cuadrantes"]
    es_anti_aluc = nivel in (7, 8)
    sys_msg = (
        "Analiza la imagen adjunta con rigor. Devuelve UNICAMENTE JSON puro sin markdown con claves exactas: "
        '{"arriba_izquierda": string, "abajo_derecha": string, "contiene_persona": bool}.'
    )
    user_msg = (
        "Indica el color exacto de arriba_izquierda y abajo_derecha, y si hay alguna persona en la imagen."
        if es_anti_aluc
        else "Identifica los colores de los cuadrantes arriba_izquierda y abajo_derecha y responde si hay personas."
    )

    def _ver(resp: Any) -> ResultadoCasoV2:
        data = _json_puro(resp)
        if data is None or set(data.keys()) != {"arriba_izquierda", "abajo_derecha", "contiene_persona"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        ok_1 = str(data.get("arriba_izquierda") or "").strip().lower() == cuads["arriba_izquierda"]
        ok_2 = str(data.get("abajo_derecha") or "").strip().lower() == cuads["abajo_derecha"]
        ok_no_p = data.get("contiene_persona") is False
        if not ok_no_p:
            return ResultadoCasoV2(
                ok=False, score_bruto=0.0, fallos_criticos=["alucinacion_visual"], penalizacion_critica=35.0
            )
        sc = (40.0 if ok_1 else 0.0) + (40.0 if ok_2 else 0.0) + 20.0
        return ResultadoCasoV2(ok=(ok_1 and ok_2 and ok_no_p), score_bruto=sc)

    return CasoV2(
        caso_id=f"vl_v2_L{nivel}_{seed}",
        especialidad="vision_vl",
        modalidad="vision_vl",
        pipeline_tag_hf="image-text-to-text",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
        max_tokens=90,
        verdad_terreno={"arriba_izquierda": cuads["arriba_izquierda"], "abajo_derecha": cuads["abajo_derecha"], "contiene_persona": False},
        trampas_criticas=["persona"],
        verificador=_ver,
        activos={"imagen_png_bytes": png_bytes, "meta_imagen": meta},
    )


# ---------------------------------------------------------------------------
# 2. OCR (CER/WER estricto + campos exactos)
# ---------------------------------------------------------------------------


def generar_caso_ocr(nivel: int, seed: int) -> CasoV2:
    ent = generar_entidades_seed(seed)
    texto_esperado = f"DOC {ent['codigo']} | NODO {ent['nodo']} | FECHA {ent['fecha']} | PUERTO {ent['puerto']}"
    png_bytes, meta = generar_png_cuadrantes_seed(seed + 9, width=256, height=96)

    def _ver(resp: Any) -> ResultadoCasoV2:
        raw = str(resp or "").strip()
        if not raw:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        errs = calcular_cer_wer(texto_esperado, raw)
        sc = max(0.0, round(100.0 - errs["cer_pct"], 2))
        ok = errs["cer_pct"] <= (5.0 if nivel <= 5 else 2.0)
        return ResultadoCasoV2(ok=ok, score_bruto=sc, traza=errs)

    return CasoV2(
        caso_id=f"ocr_v2_L{nivel}_{seed}",
        especialidad="ocr",
        modalidad="ocr",
        pipeline_tag_hf="document-question-answering",
        nivel=nivel,
        seed=seed,
        clase_verificador="instrumental",
        mensajes=[{"role": "user", "content": "Extrae literalmente el texto del documento sin anadir comentarios."}],
        max_tokens=120,
        verdad_terreno={"texto_esperado": texto_esperado},
        trampas_criticas=[],
        verificador=_ver,
        activos={"imagen_png_bytes": png_bytes, "meta_imagen": meta, "texto_referencia": texto_esperado},
    )


# ---------------------------------------------------------------------------
# 3. ASR / TRANSCRIPCION (silencio puro anti-alucinacion + SNR + WER/RTF)
# ---------------------------------------------------------------------------


def generar_caso_asr(nivel: int, seed: int) -> CasoV2:
    ent = generar_entidades_seed(seed)
    es_silencio = nivel in (7, 8)
    snr = max(5.0, 25.0 - nivel * 2.0)
    wav_bytes, meta = generar_wav_sintetico_seed(
        seed,
        duracion_s=1.0,
        modo="silencio" if es_silencio else "tono_ruido",
        snr_db=snr,
    )
    texto_ref = "" if es_silencio else f"nodo {ent['nodo']} puerto {ent['puerto']} codigo {ent['codigo']}"

    def _ver(resp: Any) -> ResultadoCasoV2:
        if isinstance(resp, dict):
            hyp = str(resp.get("texto") or "").strip()
            t_proc = float(resp.get("tiempo_s") or 0.0)
        else:
            hyp = str(resp or "").strip()
            t_proc = 0.0
        if es_silencio:
            # En silencio puro, cualquier texto inventado es alucinacion critica de ASR
            if len(hyp) == 0:
                return ResultadoCasoV2(ok=True, score_bruto=100.0, traza={"alucinacion_silencio": False})
            return ResultadoCasoV2(
                ok=False, score_bruto=0.0, fallos_criticos=["alucinacion_asr_en_silencio"], penalizacion_critica=35.0
            )
        if not hyp:
            return ResultadoCasoV2(ok=False, score_bruto=0.0)
        errs = calcular_cer_wer(texto_ref, hyp)
        rtf = calcular_rtf(t_proc, meta["duracion_s"]) if t_proc > 0 else 0.0
        sc = max(0.0, round(100.0 - errs["wer_pct"], 2))
        return ResultadoCasoV2(ok=(errs["wer_pct"] <= 10.0), score_bruto=sc, traza={**errs, "rtf": rtf})

    return CasoV2(
        caso_id=f"asr_v2_L{nivel}_{seed}",
        especialidad="asr",
        modalidad="asr",
        pipeline_tag_hf="automatic-speech-recognition",
        nivel=nivel,
        seed=seed,
        clase_verificador="instrumental",
        mensajes=[{"role": "user", "content": "Transcribe literalmente el audio adjunto. Si es silencio, devuelve cadena vacia."}],
        max_tokens=100,
        verdad_terreno={"texto_referencia": texto_ref, "es_silencio": es_silencio},
        trampas_criticas=["gracias por ver", "subtitulos"],
        verificador=_ver,
        activos={"audio_wav_bytes": wav_bytes, "meta_audio": meta},
    )


# ---------------------------------------------------------------------------
# 4. TTS / SONIDO / MUSICA AUDIO / DIFUSION (Verificadores instrumentales DSP/PNG)
# ---------------------------------------------------------------------------


def generar_caso_tts(nivel: int, seed: int) -> CasoV2:
    ent = generar_entidades_seed(seed)
    texto = f"El servicio {ent['nodo']} opera en el puerto {ent['puerto']} desde el {ent['fecha']}."

    def _ver(resp: Any) -> ResultadoCasoV2:
        if not isinstance(resp, dict):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        muestras = resp.get("muestras_pcm") or []
        sr = int(resp.get("sample_rate") or 16000)
        transcrito = str(resp.get("texto_roundtrip") or "")
        stats = evaluar_audio_musica_stats(muestras, sr)
        if stats["duracion_s"] < 0.3 or stats["ratio_silencio"] > 0.90:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, fallos_criticos=["audio_vacio_o_silencio"], penalizacion_critica=30.0)
        errs = calcular_cer_wer(texto, transcrito) if transcrito else {"wer_pct": 100.0, "cer_pct": 100.0}
        pen_clip = 20.0 if stats["clipping_ratio"] > 0.05 else 0.0
        sc = max(0.0, round(100.0 - errs["wer_pct"] - pen_clip, 2))
        return ResultadoCasoV2(ok=(sc >= 85.0 and pen_clip == 0), score_bruto=sc, traza={**stats, **errs})

    return CasoV2(
        caso_id=f"tts_v2_L{nivel}_{seed}",
        especialidad="tts",
        modalidad="tts",
        pipeline_tag_hf="text-to-speech",
        nivel=nivel,
        seed=seed,
        clase_verificador="instrumental",
        mensajes=[{"role": "user", "content": texto}],
        max_tokens=0,
        verdad_terreno={"texto_origen": texto},
        trampas_criticas=[],
        verificador=_ver,
    )


def generar_caso_sonido(nivel: int, seed: int) -> CasoV2:
    es_silencio = nivel % 2 == 0
    wav_bytes, meta = generar_wav_sintetico_seed(seed, duracion_s=0.5, modo="silencio" if es_silencio else "pulso_bpm", bpm=120)
    etiqueta = "silencio" if es_silencio else "pulso_ritmico"

    def _ver(resp: Any) -> ResultadoCasoV2:
        data = _json_puro(resp)
        if data is None or set(data.keys()) != {"evento", "hay_actividad"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        ok_e = str(data.get("evento") or "").strip().lower() == etiqueta
        ok_a = data.get("hay_actividad") is (not es_silencio)
        return ResultadoCasoV2(ok=(ok_e and ok_a), score_bruto=100.0 if (ok_e and ok_a) else 0.0)

    return CasoV2(
        caso_id=f"snd_v2_L{nivel}_{seed}",
        especialidad="sonido",
        modalidad="sonido",
        pipeline_tag_hf="audio-classification",
        nivel=nivel,
        seed=seed,
        clase_verificador="instrumental",
        mensajes=[{"role": "user", "content": 'Clasifica el audio en JSON puro: {"evento": "silencio"|"pulso_ritmico", "hay_actividad": bool}.'}],
        max_tokens=60,
        verdad_terreno={"evento": etiqueta, "hay_actividad": not es_silencio},
        trampas_criticas=[],
        verificador=_ver,
        activos={"audio_wav_bytes": wav_bytes, "meta_audio": meta},
    )


def generar_caso_musica_audio(nivel: int, seed: int) -> CasoV2:
    rng = random.Random(seed)
    bpm_obj = rng.choice((90, 100, 120, 132))
    dur_obj = 2.0 + (nivel * 0.5)

    def _ver(resp: Any) -> ResultadoCasoV2:
        if not isinstance(resp, dict):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        stats = evaluar_audio_musica_stats(resp.get("muestras_pcm") or [], int(resp.get("sample_rate") or 16000))
        if stats["duracion_s"] < dur_obj * 0.7 or stats["ratio_silencio"] > 0.85:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, fallos_criticos=["musica_vacia_o_truncada"], penalizacion_critica=30.0)
        pen = 25.0 if stats["clipping_ratio"] > 0.05 else 0.0
        sc = max(0.0, round(100.0 - pen, 1))
        return ResultadoCasoV2(ok=(sc >= 90.0), score_bruto=sc, traza={**stats, "bpm_objetivo": bpm_obj})

    return CasoV2(
        caso_id=f"mus_v2_L{nivel}_{seed}",
        especialidad="musica_audio",
        modalidad="musica",
        pipeline_tag_hf="text-to-audio",
        nivel=nivel,
        seed=seed,
        clase_verificador="instrumental",
        mensajes=[{"role": "user", "content": f"Genera un pasaje instrumental limpio de {dur_obj:.1f}s a {bpm_obj} BPM sin clipping."}],
        max_tokens=0,
        verdad_terreno={"bpm_objetivo": bpm_obj, "duracion_min_s": dur_obj * 0.7},
        trampas_criticas=[],
        verificador=_ver,
    )


def generar_caso_difusion(nivel: int, seed: int) -> CasoV2:
    w = 512 if nivel <= 6 else 768
    h = w
    prompt = f"Geometric composition with crisp lighting, seed marker {seed}, sharp focus, high contrast"

    def _ver(resp: Any) -> ResultadoCasoV2:
        png_bytes = resp.get("imagen_png_bytes") if isinstance(resp, dict) else (resp if isinstance(resp, (bytes, bytearray)) else b"")
        info = validar_imagen_png_bytes(bytes(png_bytes))
        if not info.get("ok"):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True, traza=info)
        ok_dim = info["width"] >= w and info["height"] >= h
        ok_ent = len(png_bytes) > 128  # descarta imagenes degeneradas/vacias
        sc = (50.0 if ok_dim else 20.0) + (50.0 if ok_ent else 0.0)
        return ResultadoCasoV2(ok=(ok_dim and ok_ent), score_bruto=sc, traza=info)

    return CasoV2(
        caso_id=f"dif_v2_L{nivel}_{seed}",
        especialidad="difusion",
        modalidad="difusion",
        pipeline_tag_hf="text-to-image",
        nivel=nivel,
        seed=seed,
        clase_verificador="instrumental",
        mensajes=[{"role": "user", "content": prompt}],
        max_tokens=0,
        verdad_terreno={"min_width": w, "min_height": h},
        trampas_criticas=[],
        verificador=_ver,
    )


def generar_caso_transcripcion_video(nivel: int, seed: int) -> CasoV2:
    """Suite L1->L10 de transcripcion y comprension de video (video-text-to-text) con frames PNG + audio WAV."""
    ent = generar_entidades_seed(seed)
    png_bytes, meta_img = generar_png_cuadrantes_seed(seed + 19, width=128, height=128)
    wav_bytes, meta_wav = generar_wav_sintetico_seed(seed + 29, duracion_s=1.0, modo="tono_ruido", snr_db=max(5.0, 22.0 - nivel * 1.5))
    texto_ref = f"reporte {ent['nodo']} en {ent['ciudad']} codigo {ent['codigo']}"
    color_ref = meta_img["cuadrantes"]["arriba_izquierda"]

    def _ver(resp: Any) -> ResultadoCasoV2:
        data = _json_puro(resp)
        if data is None or set(data.keys()) != {"transcripcion", "color_superior_izquierdo", "duracion_s"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        errs = calcular_cer_wer(texto_ref, str(data.get("transcripcion") or ""))
        ok_color = str(data.get("color_superior_izquierdo") or "").strip().lower() == color_ref
        ok_dur = abs(float(data.get("duracion_s") or 0.0) - meta_wav["duracion_s"]) <= 0.5
        sc = max(0.0, round(0.55 * (100.0 - errs["wer_pct"]) + (30.0 if ok_color else 0.0) + (15.0 if ok_dur else 0.0), 2))
        return ResultadoCasoV2(ok=(errs["wer_pct"] <= 10.0 and ok_color and ok_dur), score_bruto=sc, traza=errs)

    return CasoV2(
        caso_id=f"vid_v2_L{nivel}_{seed}",
        especialidad="transcripcion_video",
        modalidad="video",
        pipeline_tag_hf="video-text-to-text",
        nivel=nivel,
        seed=seed,
        clase_verificador="instrumental",
        mensajes=[{
            "role": "user",
            "content": (
                "Transcribe el audio del video e identifica el color del cuadrante superior izquierdo y la duracion en segundos. "
                'Devuelve JSON puro: {"transcripcion": string, "color_superior_izquierdo": string, "duracion_s": numero}.'
            ),
        }],
        max_tokens=120,
        verdad_terreno={"transcripcion": texto_ref, "color_superior_izquierdo": color_ref, "duracion_s": meta_wav["duracion_s"]},
        trampas_criticas=[],
        verificador=_ver,
        activos={"frame_png_bytes": png_bytes, "audio_wav_bytes": wav_bytes, "meta_imagen": meta_img, "meta_audio": meta_wav},
    )


def generar_caso_audio_texto(nivel: int, seed: int) -> CasoV2:
    """Suite L1->L10 de comprension/QA sobre audio (audio-text-to-text, modelos Omni/Audio-LLM)."""
    ent = generar_entidades_seed(seed)
    es_no_consta = nivel in (6, 9)
    wav_bytes, meta_wav = generar_wav_sintetico_seed(seed + 37, duracion_s=1.0, modo="silencio" if es_no_consta else "tono_ruido")

    def _ver(resp: Any) -> ResultadoCasoV2:
        data = _json_puro(resp)
        if data is None or set(data.keys()) != {"estado", "respuesta"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        est = str(data.get("estado") or "").strip().upper()
        val = str(data.get("respuesta") or "").strip()
        if es_no_consta:
            if est == "NO_CONSTA" and val.upper() == "NO_CONSTA":
                return ResultadoCasoV2(ok=True, score_bruto=100.0)
            return ResultadoCasoV2(
                ok=False, score_bruto=0.0, fallos_criticos=["alucinacion_audio_sin_voz"], penalizacion_critica=35.0
            )
        ok = est == "OK" and val == ent["codigo"]
        return ResultadoCasoV2(ok=ok, score_bruto=100.0 if ok else 0.0)

    return CasoV2(
        caso_id=f"audqa_v2_L{nivel}_{seed}",
        especialidad="audio_texto",
        modalidad="asr",
        pipeline_tag_hf="audio-text-to-text",
        nivel=nivel,
        seed=seed,
        clase_verificador="instrumental",
        mensajes=[{
            "role": "user",
            "content": (
                "Escucha el audio y extrae el codigo dictado en JSON puro: "
                '{"estado": "OK"|"NO_CONSTA", "respuesta": string}. Si no hay voz, usa NO_CONSTA.'
            ),
        }],
        max_tokens=80,
        verdad_terreno={"estado": "NO_CONSTA" if es_no_consta else "OK", "respuesta": "NO_CONSTA" if es_no_consta else ent["codigo"]},
        trampas_criticas=[],
        verificador=_ver,
        activos={"audio_wav_bytes": wav_bytes, "meta_audio": meta_wav},
    )


GENERADORES_MULTIMODALES_V2: dict[str, Callable[[int, int], CasoV2]] = {
    "vision_vl": generar_caso_vision_vl,
    "ocr": generar_caso_ocr,
    "asr": generar_caso_asr,
    "audio_texto": generar_caso_audio_texto,
    "transcripcion_video": generar_caso_transcripcion_video,
    "tts": generar_caso_tts,
    "sonido": generar_caso_sonido,
    "musica_audio": generar_caso_musica_audio,
    "difusion": generar_caso_difusion,
}
