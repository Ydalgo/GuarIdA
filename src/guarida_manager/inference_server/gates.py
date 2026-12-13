# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Gates de admision, presupuesto universal de RAM y ranking para Servidor de Inferencia (ADR-033)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from guarida_manager.cache import GestorCache
from guarida_manager.comparator import ComparadorModelosHardware
from guarida_manager.downloader.models import CatalogoModelos
from guarida_manager.hardware import obtener_informacion_hardware

MODOS_SERVIDOR = ("guarida-rapido", "guarida-chat", "guarida-potente")

FACTOR_KV_POR_TIPO: dict[str, float] = {
    "f16": 1.0,
    "fp16": 1.0,
    "q8_0": 0.55,
    "q4_0": 0.30,
}

UMBRALES_GATE_MODO: dict[str, dict[str, Any]] = {
    "guarida-potente": {
        "score_min": 70.0,
        "codigo_min": 65.0,
        "json_min": 80.0,
        "requiere_tool_calling": True,
    },
    "guarida-chat": {
        "score_min": 50.0,
        "factual_min": 50.0,
        "requiere_tool_calling": False,
    },
    "guarida-rapido": {
        "score_min": 40.0,
        "tok_s_min": 15.0,
        "requiere_tool_calling": False,
    },
    "guarida-rapido-hibrido": {
        "score_min": 55.0,
        "tok_s_min": 15.0,
        "json_min": 80.0,
        "requiere_tool_calling": True,
    },
}


@dataclass(frozen=True)
class ResultadoGateModo:
    """Resultado determinista de admision por calidad y presupuesto de RAM."""

    modo: str
    admitido: bool
    motivos_rechazo: list[str] = field(default_factory=list)
    ram_estimada_gb: float = 0.0
    ram_disponible_gb: float = 0.0
    score_general: float = 0.0

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


def calcular_memoria_total_perfil(
    tamano_gb: float,
    ctx_size: int,
    kv_cache_type: str = "f16",
    margen_so_gb: float = 2.0,
) -> dict[str, float]:
    """Calcula Pesos_GGUF + KV_cache(ctx_size, kv_type) + Margen_SO_y_Cliente."""
    pesos = max(0.0, float(tamano_gb))
    factor_kv = FACTOR_KV_POR_TIPO.get((kv_cache_type or "f16").strip().lower(), 1.0)
    kv_por_1k = ComparadorModelosHardware.estimar_consumo_kv_por_1k(pesos)
    kv_gb = round(kv_por_1k * (max(0, int(ctx_size)) / 1000.0) * factor_kv, 3)
    margen = max(0.0, float(margen_so_gb))
    return {
        "pesos_gb": round(pesos, 3),
        "kv_gb": kv_gb,
        "margen_so_gb": round(margen, 3),
        "total_gb": round(pesos + kv_gb + margen, 3),
    }


def validar_presupuesto_ram_simple(
    tamano_gb: float,
    ctx_size: int,
    ram_total_gb: float,
    kv_cache_type: str = "f16",
    margen_so_gb: float = 2.0,
) -> tuple[bool, dict[str, float]]:
    desglose = calcular_memoria_total_perfil(tamano_gb, ctx_size, kv_cache_type, margen_so_gb)
    return desglose["total_gb"] <= float(ram_total_gb), desglose


def validar_presupuesto_ram_dual(
    tamano_ligero_gb: float,
    ctx_ligero: int,
    kv_ligero: str,
    tamano_potente_gb: float,
    ctx_potente: int,
    kv_potente: str,
    ram_total_gb: float,
    margen_so_gb: float = 2.0,
) -> tuple[bool, dict[str, float]]:
    """Presupuesto dual simultaneo: Pesos_1 + KV_1 + Pesos_2 + KV_2 + Margen_SO <= RAM_total."""
    m1 = calcular_memoria_total_perfil(tamano_ligero_gb, ctx_ligero, kv_ligero, margen_so_gb=0.0)
    m2 = calcular_memoria_total_perfil(tamano_potente_gb, ctx_potente, kv_potente, margen_so_gb=0.0)
    total = round(m1["total_gb"] + m2["total_gb"] + max(0.0, float(margen_so_gb)), 3)
    desglose = {
        "ligero_gb": m1["total_gb"],
        "potente_gb": m2["total_gb"],
        "margen_so_gb": round(max(0.0, float(margen_so_gb)), 3),
        "total_gb": total,
    }
    return total <= float(ram_total_gb), desglose


def _resolver_tamano_modelo_gb(modelo_id: str, metricas: dict[str, Any]) -> float:
    if metricas.get("tamano_gb") is not None:
        return float(metricas["tamano_gb"])
    cat = CatalogoModelos.MODELOS.get(modelo_id)
    if cat is not None:
        return float(cat.tamano_gb)
    return 0.0


def evaluar_admision_modo(
    metricas: dict[str, Any],
    modo: str,
    *,
    ram_total_gb: Optional[float] = None,
    tamano_gb: Optional[float] = None,
    ctx_size: int = 4096,
    kv_cache_type: str = "f16",
    margen_so_gb: float = 2.0,
    dual_con: Optional[dict[str, Any]] = None,
) -> ResultadoGateModo:
    """Evalua fail-closed si un modelo cumple calidad y presupuesto RAM para un modo."""
    clave_gate = modo
    if modo not in UMBRALES_GATE_MODO:
        raise ValueError(f"Modo de servidor desconocido: '{modo}'")

    umbrales = UMBRALES_GATE_MODO[clave_gate]
    motivos: list[str] = []

    score = float(metricas.get("score_general") or 0.0)
    codigo = float(metricas.get("codigo_ast_pct") or 0.0)
    json_pct = float(metricas.get("json_valido_pct") or 0.0)
    factual = float(metricas.get("factual_pct") or 0.0)
    tok_s = float(metricas.get("tok_s") or 0.0)
    exito_tools = bool(metricas.get("exito_tool_calling", json_pct >= 80.0))

    if score < float(umbrales.get("score_min", 0.0)):
        motivos.append(
            f"Score general insuficiente ({score:.1f} < {umbrales['score_min']:.1f})."
        )
    if "codigo_min" in umbrales and codigo < float(umbrales["codigo_min"]):
        motivos.append(
            f"Puntuacion de codigo AST insuficiente ({codigo:.1f}% < {umbrales['codigo_min']:.1f}%)."
        )
    if "json_min" in umbrales and json_pct < float(umbrales["json_min"]):
        motivos.append(
            f"Formato JSON estructurado insuficiente ({json_pct:.1f}% < {umbrales['json_min']:.1f}%)."
        )
    if "factual_min" in umbrales and factual < float(umbrales["factual_min"]):
        motivos.append(
            f"Fidelidad factual insuficiente ({factual:.1f}% < {umbrales['factual_min']:.1f}%)."
        )
    if "tok_s_min" in umbrales and tok_s < float(umbrales["tok_s_min"]):
        motivos.append(
            f"Velocidad insuficiente para modo rapido ({tok_s:.1f} < {umbrales['tok_s_min']:.1f} tok/s)."
        )
    if umbrales.get("requiere_tool_calling") and not exito_tools:
        motivos.append("El modelo no supera el gate de tool_calling / enrutado limpio.")

    ram_disp = (
        float(ram_total_gb)
        if ram_total_gb is not None
        else float(obtener_informacion_hardware().ram_total_gb)
    )
    modelo_id = str(metricas.get("modelo_id") or "")
    peso_gb = float(tamano_gb) if tamano_gb is not None else _resolver_tamano_modelo_gb(modelo_id, metricas)

    if modo == "guarida-rapido-hibrido" and dual_con is not None:
        peso_potente = float(dual_con.get("tamano_gb") or 0.0)
        ctx_potente = int(dual_con.get("ctx_size") or 4096)
        kv_potente = str(dual_con.get("kv_cache_type") or "f16")
        ok_ram, desglose = validar_presupuesto_ram_dual(
            peso_gb, ctx_size, kv_cache_type, peso_potente, ctx_potente, kv_potente, ram_disp, margen_so_gb
        )
    else:
        ok_ram, desglose = validar_presupuesto_ram_simple(
            peso_gb, ctx_size, ram_disp, kv_cache_type, margen_so_gb
        )

    if not ok_ram:
        motivos.append(
            f"Supera el presupuesto RAM ({desglose['total_gb']:.2f} GB > {ram_disp:.2f} GB disponibles)."
        )

    return ResultadoGateModo(
        modo=modo,
        admitido=len(motivos) == 0,
        motivos_rechazo=motivos,
        ram_estimada_gb=desglose["total_gb"],
        ram_disponible_gb=round(ram_disp, 3),
        score_general=score,
    )


def seleccionar_mejor_por_ranking(
    cache: GestorCache,
    modo: str,
    *,
    hash_hardware: Optional[str] = None,
    ram_total_gb: Optional[float] = None,
    ctx_size: int = 4096,
    kv_cache_type: str = "f16",
) -> Optional[dict[str, Any]]:
    """Selecciona el #1 del ranking en config.db que supera los gates de calidad y RAM."""
    filas = cache.listar_metricas_globales(hash_hardware=hash_hardware)
    candidatos: list[dict[str, Any]] = []
    for f in filas:
        prec = f.get("precision") if isinstance(f.get("precision"), dict) else {}
        barr = f.get("barrido") if isinstance(f.get("barrido"), dict) else {}
        metricas_norm = {
            **f,
            "score_general": float(prec.get("score_general") or f.get("score_general") or 0.0),
            "codigo_ast_pct": float(prec.get("codigo_ast_pct") or f.get("codigo_ast_pct") or 0.0),
            "json_valido_pct": float(prec.get("json_valido_pct") or f.get("json_valido_pct") or 0.0),
            "factual_pct": float(prec.get("factual_pct") or f.get("factual_pct") or 0.0),
            "tok_s": float(barr.get("tok_s") or prec.get("tok_s") or f.get("tok_s") or 0.0),
            "ctx_size": int(barr.get("ctx_size") or f.get("ctx_size") or ctx_size),
            "kv_cache_type": str(barr.get("kv_cache_type") or f.get("kv_cache_type") or kv_cache_type),
            "tamano_gb": barr.get("tamano_gb") or f.get("tamano_gb"),
        }
        ev = evaluar_admision_modo(
            metricas_norm,
            modo,
            ram_total_gb=ram_total_gb,
            ctx_size=int(metricas_norm["ctx_size"]),
            kv_cache_type=str(metricas_norm["kv_cache_type"]),
        )
        if ev.admitido:
            candidatos.append({**metricas_norm, "gate": ev.a_dict()})

    if not candidatos:
        return None

    if modo.startswith("guarida-rapido"):
        candidatos.sort(
            key=lambda x: (float(x.get("tok_s") or 0.0), float(x.get("score_general") or 0.0)),
            reverse=True,
        )
    else:
        candidatos.sort(
            key=lambda x: (float(x.get("score_general") or 0.0), float(x.get("tok_s") or 0.0)),
            reverse=True,
        )
    return candidatos[0]


def guardar_perfil_servidor(cache: GestorCache, perfil: dict[str, Any]) -> dict[str, Any]:
    """Persiste el perfil del servidor de inferencia en config.db."""
    cache.guardar_preferencia("perfil_servidor", json.dumps(perfil, ensure_ascii=False))
    return perfil


def obtener_perfil_servidor(cache: GestorCache) -> dict[str, Any]:
    """Recupera el perfil del servidor de inferencia desde config.db."""
    raw = cache.obtener_preferencia("perfil_servidor", None)
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
    return {
        "cierre_inactividad": False,
        "sin_spa": True,
        "sin_embeddings_salvo_rag": True,
        "modos": {},
    }
