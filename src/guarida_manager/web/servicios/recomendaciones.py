# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Clasificacion y recomendacion de modelos por hardware (extraido de `web/server.py`)."""

from __future__ import annotations

from typing import Any, Callable

from guarida_manager import menu_actions
from guarida_manager.comparator import ComparadorModelosHardware
from guarida_manager.downloader.compliance import EstadoCumplimiento
from guarida_manager.downloader.models import CatalogoModelos


def calcular_recomendaciones_por_hardware(
    cache: Any,
    hw: Any,
    loc_cfg: dict[str, Any],
    evaluar_cumplimiento_fn: Callable[[Any, str], dict[str, Any]],
    objetivo: str = "equilibrado",
) -> dict[str, Any]:
    """Clasifica modelos en Por debajo, Recomendado y Por encima segun hardware, idioma y normativa."""
    region_str = loc_cfg["region_normativa"]
    tokens_lang = [t.lower() for t in loc_cfg["tokens_lang"]]
    locales = {m["id"] for m in menu_actions.obtener_modelos_locales(cache)}
    vram_util = (
        float(hw.gtt_disponible_gb)
        if hw.tiene_aceleracion_gpu and hw.gtt_disponible_gb > 0
        else float(hw.ram_total_gb) * 0.5
    )
    techo_recomendado_gb = min(max(3.5, vram_util * 0.65), 7.5)
    obj = (objetivo or "equilibrado").strip().lower()

    por_debajo: list[dict[str, Any]] = []
    recomendado: list[dict[str, Any]] = []
    por_encima: list[dict[str, Any]] = []
    todos_items: list[dict[str, Any]] = []
    embeddings_conformes: list[dict[str, Any]] = []

    for mod in list(CatalogoModelos.MODELOS.values()):
        ev = ComparadorModelosHardware.evaluar_modelo_completo(
            mod.id, mod.tamano_gb, hw, cache
        )
        cump = evaluar_cumplimiento_fn(mod, region_str)
        idiomas_low = (mod.idiomas_destacados or "").lower()
        soporta_idioma = any(tok in idiomas_low for tok in tokens_lang)

        item = {
            "id": mod.id,
            "nombre_legible": mod.nombre_legible,
            "categoria": mod.categoria,
            "tamano_gb": mod.tamano_gb,
            "cuantizacion": mod.cuantizacion,
            "idiomas_destacados": mod.idiomas_destacados,
            "soporta_idioma": soporta_idioma,
            "es_sin_censura": bool(mod.es_sin_censura),
            "cumplimiento": cump,
            "descripcion": mod.descripcion,
            "tok_s_estimado": ev.tok_s_estimado,
            "estrategia_vram": ev.estrategia_vram,
            "vram_requerida_4k_gb": ev.vram_requerida_4k_gb,
            "en_disco": mod.id in locales,
        }

        if mod.categoria == "embedding":
            if cump["estado"] == EstadoCumplimiento.CONFORME.value:
                embeddings_conformes.append(item)
            continue

        prioridad = 0.0
        if soporta_idioma:
            prioridad += 2.0
        if obj == "codigo" and mod.categoria == "coder":
            prioridad += 2.0
        elif obj == "redaccion" and (mod.categoria == "redaccion" or getattr(mod, "es_escritor", False)):
            prioridad += 3.0
        elif obj == "redaccion" and mod.categoria == "chat":
            prioridad += 1.0
        elif obj == "clinico" and mod.categoria == "clinico":
            prioridad += 3.0
        elif obj in ("chat", "documentos") and mod.categoria == "chat":
            prioridad += 2.0
        elif obj == "equilibrado" and mod.categoria in ("chat", "coder"):
            prioridad += 1.5
        if "qwen3" in mod.id.lower():
            prioridad += 1.5
        item["_prio"] = prioridad
        todos_items.append(item)

        if (
            ev.estrategia_vram in ("OFFLOAD_PARCIAL", "CPU_PURO")
            or ev.vram_requerida_4k_gb > vram_util
            or mod.tamano_gb > techo_recomendado_gb
        ):
            por_encima.append(item)
        elif mod.tamano_gb <= 2.1 and ev.estrategia_vram == "GPU_COMPLETO":
            por_debajo.append(item)
        else:
            recomendado.append(item)

    def _ordenar(lista: list[dict[str, Any]], desc_tam: bool = False, limite: int = 5) -> list[dict[str, Any]]:
        lista.sort(
            key=lambda x: (-x["_prio"], -x["tamano_gb"] if desc_tam else x["tamano_gb"], -x["tok_s_estimado"])
        )
        return lista[:limite]

    res_debajo = _ordenar(por_debajo, desc_tam=True, limite=4)
    res_rec = _ordenar(recomendado, desc_tam=False, limite=5)
    res_encima = _ordenar(por_encima, desc_tam=False, limite=4)

    if not any("qwen3" in x["id"].lower() for x in res_rec):
        qwen3_cands = [x for x in todos_items if "qwen3" in x["id"].lower() and x["tamano_gb"] <= techo_recomendado_gb]
        if qwen3_cands:
            qwen3_cands.sort(key=lambda x: x["tamano_gb"])
            res_rec.insert(0, qwen3_cands[0])

    sin_censura_all = [x for x in todos_items if x["es_sin_censura"]]
    if sin_censura_all and not any(x["es_sin_censura"] for x in (res_debajo + res_rec + res_encima)):
        res_rec.append(sin_censura_all[0])

    for grupo in (res_debajo, res_rec, res_encima):
        for x in grupo:
            x.pop("_prio", None)

    return {
        "objetivo": obj,
        "idioma": loc_cfg["idioma"],
        "region_normativa": region_str,
        "normativa_descripcion": loc_cfg["normativa_descripcion"],
        "vram_util_gb": round(vram_util, 1),
        "hardware_resumen": (
            f"{hw.nombre_gpu_principal} ({hw.tipo_gpu_principal}) · "
            f"{hw.ram_total_gb:.0f} GB RAM · {vram_util:.1f} GB VRAM/GTT"
        ),
        "por_debajo": res_debajo,
        "recomendado": res_rec,
        "por_encima": res_encima,
        "sin_censura_disponibles": [x["id"] for x in sin_censura_all],
        "modelo_coordinador_ligero": {
            "id": "qwen2.5-0.5b-chat-q4",
            "nombre": "Qwen2.5 0.5B (Coordinador Ultraligero)",
            "rol": "Comunicación rápida con el usuario y enrutamiento a modelos especialistas (Chat, Coder, Visión/OCR, Audio, Imagen).",
        },
        "embeddings_conformes": embeddings_conformes,
    }
