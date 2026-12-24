# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Finalizacion de turno de chat: metricas, contexto, persistencia y verificacion AST."""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from guarida_manager.arnes_modelo import verificar_anclas_respuesta
from guarida_manager.chat import calcular_metricas_interaccion

logger = logging.getLogger("guarida.web.turno_chat")


def finalizar_turno_chat(
    ctrl: Any,
    prep: dict[str, Any],
    contenido_asistente: str,
    resp: dict[str, Any],
    tiempo_total_s: float,
    serializar_json_fn: Callable[[Any], Any],
    ttft_s: Optional[float] = None,
) -> dict[str, Any]:
    """Calcula metricas, registra en BD/KV-cache y persiste el slot en disco si procede."""
    metricas = calcular_metricas_interaccion(
        tokens_mensaje=prep["tokens_msg"],
        respuesta_api=resp,
        tiempo_total_s=tiempo_total_s,
        cliente=ctrl.cliente,
        contenido_salida=contenido_asistente,
        metricas_rag=prep["datos_rag_turno"],
    )
    enviado = int(metricas.get("tokens_enviados_realmente") or 0)
    salida = int(metricas.get("tokens_generados") or 0)
    reutilizado_kv = min(enviado, max(0, int(metricas.get("tokens_cache_kv") or 0)))
    ahorrado_ast = max(0, int(prep.get("tokens_ahorrados_ast") or 0))
    ahorrado_dedup_kv = max(0, int(prep.get("tokens_ahorrados_dedup_kv") or 0))
    ahorrado_total = ahorrado_ast + ahorrado_dedup_kv + reutilizado_kv
    sin_ahorro = enviado + ahorrado_ast + ahorrado_dedup_kv
    ahorro_pct = round((ahorrado_total / sin_ahorro) * 100.0, 1) if sin_ahorro > 0 else 0.0

    ctx_real = max(1, int(prep.get("ctx_srv") or 4096))
    ocupado = enviado + salida
    uso_pct = round(min(100.0, (ocupado / ctx_real) * 100.0), 1)
    libre = max(0, ctx_real - ocupado)

    ttft_eff = ttft_s
    if ttft_eff is None and metricas.get("prompt_ms"):
        try:
            ttft_eff = float(metricas["prompt_ms"]) / 1000.0
        except (TypeError, ValueError):
            ttft_eff = None

    metricas["ttft_s"] = round(ttft_eff, 2) if ttft_eff is not None else None
    metricas["modelo_id"] = prep.get("modelo_activo_id")
    metricas["precision"] = ctrl._obtener_precision_modelo_activo(
        prep.get("modelo_activo_id"), prep["fuentes_turno"]
    )
    metricas["contexto"] = {
        "enviado_tokens": enviado,
        "salida_tokens": salida,
        "mensaje_tokens": int(metricas.get("tokens_mensaje") or 0),
        "rag_tokens": int(prep.get("tokens_ctx_enviado") or 0),
        "ahorrado_tokens": ahorrado_total,
        "ahorro_pct": ahorro_pct,
        "ahorrado_ast_tokens": ahorrado_ast,
        "ahorrado_dedup_kv_tokens": ahorrado_dedup_kv,
        "reutilizado_kv_tokens": reutilizado_kv,
        "sin_ahorro_tokens": sin_ahorro,
        "proyecto_total_tokens": int(prep.get("tokens_proyecto_total") or 0),
        "archivos_consultados_tokens": int(prep.get("tokens_archivos_consultados") or 0),
        "ventana_real_modelo_tokens": ctx_real,
        "ctx_nativo_modelo_tokens": prep.get("ctx_nativo_modelo"),
        "ocupado_tokens": ocupado,
        "libre_tokens": libre,
        "uso_pct": uso_pct,
    }
    estado_cache = prep["estado_cache"]
    estado_cache.registrar_telemetria_turno(
        prompt_tokens=metricas.get("tokens_enviados_realmente", 0),
        cache_n=metricas.get("tokens_cache_kv"),
        prompt_eval_n=metricas.get("prompt_eval_tokens"),
    )
    estado_cache.registrar_turno_kv(
        prompt_usuario_enviado=prep["prompt_usuario_final"],
        respuesta_asistente=contenido_asistente,
        msg_usuario_limpio=prep["msg"],
        ctx_size=prep["ctx_srv"],
    )

    sesion_id_activa = prep["sesion_id_activa"]
    ctrl.proyectos.registrar_mensaje(
        sesion_id=sesion_id_activa,
        rol="user",
        contenido=prep["msg"],
        tokens_prompt=metricas["tokens_mensaje"],
    )
    ctrl.proyectos.registrar_mensaje(
        sesion_id=sesion_id_activa,
        rol="assistant",
        contenido=contenido_asistente,
        fuentes=prep["fuentes_turno"] if prep["fuentes_turno"] else None,
        tokens_generados=metricas["tokens_generados"],
    )
    if hasattr(ctrl.cliente, "guardar_slot"):
        try:
            ctrl.cliente.guardar_slot(0, f"slot_{sesion_id_activa}.bin")
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en web/servicios/turno_chat.py: %s", _exc_ign)

    verificacion_arnes: Optional[dict[str, Any]] = None
    if prep.get("fuentes_turno") and prep.get("ctx_doc_verificacion"):
        archivos_validos = [
            str(f.get("archivo") or "")
            for f in prep["fuentes_turno"]
            if f.get("archivo")
        ]
        verificacion_arnes = verificar_anclas_respuesta(
            contenido_asistente,
            prep["ctx_doc_verificacion"],
            archivos_validos=archivos_validos,
        )
        metricas["verificacion_arnes"] = verificacion_arnes
    if prep.get("arnes_zero_turn"):
        metricas["arnes_zero_turn"] = prep["arnes_zero_turn"]

    ctrl._consola(
        f"Respuesta lista ({metricas.get('tokens_generados', 0)} tok · "
        f"{metricas.get('tg_tok_s', 0):.1f} tok/s · {metricas.get('latencia_s', 0):.2f}s · "
        f"enviado={metricas.get('tokens_enviados_realmente', 0)} tok · "
        f"ahorrado={metricas.get('tokens_ahorrados_real', 0)} tok)",
        "CHAT",
    )
    return {
        "sesion_id": sesion_id_activa,
        "respuesta": contenido_asistente,
        "fuentes": prep["fuentes_turno"],
        "metricas": serializar_json_fn(metricas),
        "cache_sesion": estado_cache.a_dict(),
        "hechos_detectados": prep["hechos_detectados"],
        "redacciones_privacidad": prep["redacciones_privacidad"],
        "verificacion_arnes": verificacion_arnes,
        "cam_perfil": prep.get("cam_perfil"),
        "solicitudes_so_pendientes": ctrl.listar_solicitudes_so(solo_pendientes=True),
        "comando": False,
    }
