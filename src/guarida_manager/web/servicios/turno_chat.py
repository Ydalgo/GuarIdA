# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Finalizacion de turno de chat: metricas, contexto, persistencia y verificacion AST."""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from guarida_manager.arnes_modelo import verificar_anclas_respuesta
import hashlib
import re
import time
from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.apoyo_clinico import (
    extraer_llamada_herramienta_clinica,
    instrucciones_herramientas_clinicas_para_prompt,
)
from guarida_manager.arnes_modelo import extraer_llamadas_herramienta_universal
from guarida_manager.json_estandar import exportar_json_estandar
from guarida_manager.arnes_modelo import pre_inferencia_zero_turn
from guarida_manager.chat import (
    calcular_metricas_interaccion,
    ensamblar_mensajes_cache_aware,
    estimar_tokens_rapido,
    extraer_hechos_declarativos,
    obtener_parejas_recomendadas,
)
from guarida_manager.contexto_adaptativo import EstadoCacheSesion
from guarida_manager.engine.client import ClienteLlamaOffline

TEMPERATURA_BASE_CALIBRADA = 0.2

logger = logging.getLogger("guarida.web.turno_chat")


def preparar_turno_chat(
    ctrl: Any,
    cliente_disponible_fn: Callable[[Any], bool],
    mensaje: str,
    sesion_id: Optional[str] = None,
    proyecto_id: Optional[str] = None,
    modelo_id: Optional[str] = None,
    motor_emb_id: Optional[str] = None,
    archivos_seleccionados: Optional[list[str]] = None,
    modo_rag: Optional[str] = None,
    autorizar_internet: bool = False,
    permitir_fuentes_no_verificadas: bool = False,
) -> dict[str, Any]:
    """Prepara contexto RAG/M3/M4, memoria L1 y mensajes para un turno (síncrono o streaming)."""
    msg = (mensaje or "").strip()
    if not msg:
        raise ValueError("El mensaje no puede estar vacío.")

    msg_low = msg.lower()
    solicita_web_cmd = msg_low.startswith("/web ") or msg_low.startswith("/internet ")
    solicita_web_natural = bool(
        re.search(
            r"\b(?:busca(?:r)?|consulta(?:r)?|investiga(?:r)?)\s+(?:en\s+)?internet\b|https?://",
            msg_low,
        )
    )
    solicita_web = solicita_web_cmd or solicita_web_natural
    if solicita_web_cmd:
        consulta_web = msg.split(" ", 1)[1].strip()
        msg = consulta_web or msg
    else:
        consulta_web = re.sub(
            r"^(?:busca(?:r)?|consulta(?:r)?|investiga(?:r)?)\s+(?:en\s+)?internet\s*(?:sobre|de|la|el)?\s*",
            "",
            msg,
            flags=re.IGNORECASE,
        ).strip() or msg

    if (autorizar_internet or solicita_web) and ctrl.modo_bunker_cerrado:
        raise ValueError(
            "No se puede consultar a internet mientras el Modo Búnker esté activo. Ábrelo primero si deseas autorizar la consulta."
        )

    proy_id = proyecto_id or None
    proy_activo = ctrl.proyectos.obtener_proyecto(proy_id) if proy_id else None
    sesion_id_activa = ctrl._asegurar_sesion_chat(
        sesion_id=sesion_id,
        proyecto_id=proy_id,
        proy_activo=proy_activo,
        modelo_id=modelo_id,
    )

    res_cmd = ctrl._ejecutar_comando_chat(msg, sesion_id_activa, proy_activo, proy_id)
    if res_cmd is not None:
        return {"comando_resultado": res_cmd}

    if motor_emb_id:
        ctrl.motor_emb_id = motor_emb_id

    modelo_objetivo = modelo_id or ctrl.modelo_activo_id
    huerfano_sin_clave = (
        isinstance(ctrl.cliente, ClienteLlamaOffline)
        and not getattr(ctrl.cliente, "api_key", None)
        and not ctrl.gestor_server.esta_activo()
    )
    necesita_arranque = (
        not cliente_disponible_fn(ctrl.cliente)
        or huerfano_sin_clave
        or bool(modelo_id and ctrl.modelo_activo_id and modelo_id != ctrl.modelo_activo_id)
    )
    if necesita_arranque:
        if not modelo_objetivo:
            parejas = obtener_parejas_recomendadas(ctrl.cache)
            modelo_objetivo = parejas[0]["modelo_gen_id"] if parejas else "qwen2.5-3b-chat-q4"
        ctrl.iniciar_motor(modelo_objetivo, motor_emb_id=motor_emb_id)

    if sesion_id_activa not in ctrl._slots_restaurados and hasattr(ctrl.cliente, "restaurar_slot"):
        ruta_slot = DIRECTORIO_RAIZ_GUARIDA / "kv_slots" / f"slot_{sesion_id_activa}.bin"
        if ruta_slot.is_file():
            try:
                ctrl.cliente.restaurar_slot(0, ruta_slot.name)
            except Exception as _exc_ign:
                logger.debug("Excepcion controlada en web/servicios/turno_chat.py: %s", _exc_ign)
        ctrl._slots_restaurados.add(sesion_id_activa)

    redacciones_privacidad = 0
    if ctrl.proyectos.sanitizador.necesita_sanitizacion(msg):
        res_san = ctrl.proyectos.sanitizador.sanitizar_texto(
            msg, origen=f"web:{sesion_id_activa}"
        )
        if res_san.total_redacciones > 0:
            msg = res_san.texto_sanitizado
            redacciones_privacidad = res_san.total_redacciones

    hechos_detectados: list[dict[str, Any]] = []
    for subj, pred, obj in extraer_hechos_declarativos(msg):
        sha_msg = hashlib.sha256(msg.encode("utf-8")).hexdigest()
        hid = ctrl.proyectos.registrar_hecho(
            subj,
            pred,
            obj,
            proyecto_id=proy_id,
            sesion_id=sesion_id_activa,
            origen_tipo="chat",
            sha_origen=sha_msg,
        )
        hechos_detectados.append(
            {"id": hid, "sujeto": subj, "predicado": pred, "objeto": obj}
        )

    ajuste_fino = ctrl.obtener_ajuste_fino()
    prompt_sistema = ajuste_fino["prompt_madre"]
    modo_clinico_turno = ctrl._es_contexto_clinico_activo(modelo_objetivo)
    cam_perfil = ctrl.resolver_perfil_cam_turno(
        modelo_objetivo,
        msg,
        modo_clinico=modo_clinico_turno,
        tiene_proyecto=bool(proy_activo),
    )
    temperatura_turno = float(ajuste_fino.get("temperatura", TEMPERATURA_BASE_CALIBRADA))
    if cam_perfil.get("aplicado") and not ajuste_fino.get("modificado_manual"):
        temperatura_turno = float(cam_perfil.get("temperature", temperatura_turno))
        prompt_cam = str(cam_perfil.get("prompt_texto") or "").strip()
        if prompt_cam:
            loc_cfg = ctrl.obtener_config_idioma_normativa()
            prompt_sistema = f"{prompt_cam} {loc_cfg['prompt_idioma']}".strip()
    if modo_clinico_turno:
        prompt_sistema += instrucciones_herramientas_clinicas_para_prompt()
    historial_previo = ctrl.proyectos.obtener_historial_sesion(sesion_id_activa)

    fuentes_turno: list[dict[str, Any]] = []
    datos_rag_turno: Optional[dict[str, Any]] = None
    prompt_usuario_final = msg
    try:
        est_srv = ctrl.gestor_server.obtener_estado() or {}
    except Exception:
        est_srv = {}
    ctx_srv, ctx_nativo_modelo = ctrl._obtener_info_contexto_modelo(est_srv)
    tokens_proyecto_total = 0
    tokens_archivos_consultados = 0
    tokens_ahorrados_ast = 0
    tokens_ahorrados_dedup_kv = 0
    tokens_ctx_enviado = 0
    max_tokens_turno = 1024
    estado_cache = ctrl._estados_cache_sesion.setdefault(
        sesion_id_activa, EstadoCacheSesion(session_id=sesion_id_activa)
    )

    seleccion_archivos: Optional[list[str]] = None
    if archivos_seleccionados is not None:
        seleccion_archivos = [
            str(a).strip() for a in archivos_seleccionados if str(a).strip()
        ]
    modo_rag_norm = str(modo_rag or "exclusivo").strip().lower()
    if modo_rag_norm not in ("exclusivo", "complementario", "general"):
        modo_rag_norm = "exclusivo"
    if seleccion_archivos is not None and len(seleccion_archivos) == 0:
        modo_rag_norm = "general"
    rag_desactivado_por_seleccion = modo_rag_norm == "general"

    if proy_activo:
        fn_emb_activa = (
            ctrl._obtener_funcion_embedding_activa()
            if hasattr(ctrl, "_obtener_funcion_embedding_activa")
            else None
        )
        if (
            proy_activo["id"] not in ctrl.proyectos._chunks_texto
            and proy_activo["id"] not in ctrl.proyectos._arboles_codigo
        ):
            ctrl.proyectos.escanear_e_indexar_proyecto(
                proy_activo["id"],
                funcion_embedding=fn_emb_activa,
                modelo_emb_id=ctrl.motor_emb_id,
            )

        docs_idx = ctrl.cache.listar_documentos_proyecto(proy_activo["id"])
        tokens_proyecto_total = sum(int(d.get("n_tokens_est") or 0) for d in docs_idx)
        if not rag_desactivado_por_seleccion:
            if docs_idx:
                if modo_rag_norm == "complementario":
                    prompt_sistema += (
                        f"\n\n[PROYECTO ACTIVO]: '{proy_activo['nombre']}' (MODO COMPLEMENTARIO / ORIENTATIVO).\n"
                        "DIRECTIVAS DE USO COMPLEMENTARIO DE DOCUMENTACIÓN:\n"
                        "1. Toma los fragmentos en [Contexto del Repositorio/Documentación] como orientación y referencia prioritaria para tu respuesta.\n"
                        "2. NO te limites exclusivamente a esos fragmentos: puedes completar y enriquecer tu respuesta con tu conocimiento general cuando la documentación no cubra algún aspecto.\n"
                        "3. Distingue con claridad qué información procede de los documentos consultados y qué parte aporta tu conocimiento general.\n"
                        "4. Siempre que uses datos de los fragmentos, cita la referencia completa (nombre del documento o archivo, ruta, líneas/páginas, artículos o secciones exactas).\n"
                        "5. Para listar los archivos indexados del proyecto, indícale al usuario que use el comando '/ficheros'."
                    )
                else:
                    prompt_sistema += (
                        f"\n\n[PROYECTO ACTIVO]: '{proy_activo['nombre']}'.\n"
                        "DIRECTIVAS ESTRICTAS DE RESPUESTA Y FIDELIDAD DOCUMENTAL:\n"
                        "1. Responde ÚNICAMENTE basándote en la información explícita de los fragmentos en [Contexto del Repositorio/Documentación].\n"
                        "2. Si la información no aparece en los fragmentos citados, responde con total sinceridad: "
                        "'No consta en los fragmentos disponibles del documento consultado'.\n"
                        "3. NUNCA inventes requisitos, normativas, excepciones ni nombres de documentos o archivos que no se indiquen explícitamente en el contexto.\n"
                        "4. Cita siempre la referencia completa que sustenta tu respuesta (nombre del documento o archivo, ruta, líneas/páginas, artículos o secciones exactas).\n"
                        "5. Para listar los archivos indexados del proyecto, indícale al usuario que use el comando '/ficheros'."
                    )

            consulta_rag = msg
            if len(historial_previo) >= 2 and len(msg.split()) < 15:
                previos_usr = [m["contenido"] for m in historial_previo if m["rol"] == "user"]
                if previos_usr:
                    consulta_rag = f"{previos_usr[-1]} {msg}"

            t_busq_0 = time.perf_counter()
            tokens_hist_est = sum(
                estimar_tokens_rapido(m.get("contenido", "")) for m in historial_previo
            )
            decision_rag = ctrl._controlador_contexto.evaluar_presupuesto(
                consulta_rag,
                ctx_disponible_tokens=ctx_srv,
                tokens_historial_est=tokens_hist_est,
            )
            decision_ruta = ctrl.proyectos.enrutador.decidir(
                consulta=msg,
                modo="codigo",
                historial_turnos=len(historial_previo) // 2,
            )
            max_tokens_turno = max(384, min(1024, decision_ruta.max_tokens))
            top_k_turno = min(decision_rag.top_k_sugerido, decision_ruta.top_k_sugerido)

            res_m3 = ctrl.proyectos.verificar_cambios_y_prefetch_proyecto(
                proy_activo["id"],
                msg,
                presupuesto_tokens=decision_rag.presupuesto_tokens_rag,
            )
            hit_jit = res_m3.get("hit_jit")
            usar_hit_jit = bool(hit_jit and hit_jit.get("contexto"))
            if usar_hit_jit and seleccion_archivos is not None:
                seleccion_norm = {a.replace("\\", "/") for a in seleccion_archivos}
                fuentes_jit = hit_jit.get("fuentes") or []
                usar_hit_jit = bool(fuentes_jit) and all(
                    str(f.get("archivo", "")).replace("\\", "/") in seleccion_norm
                    for f in fuentes_jit
                )
            if usar_hit_jit:
                ctx_doc = str(hit_jit["contexto"])
                fuentes_turno = list(hit_jit.get("fuentes") or [])
            else:
                ctx_doc, fuentes_turno = ctrl.proyectos.buscar_contexto_hibrido(
                    proyecto_id=proy_activo["id"],
                    consulta=consulta_rag,
                    top_k=top_k_turno,
                    funcion_embedding=fn_emb_activa,
                    presupuesto_tokens=decision_rag.presupuesto_tokens_rag,
                    decision_presupuesto=decision_rag,
                    archivos_seleccionados=seleccion_archivos,
                )
            t_busq_1 = time.perf_counter()

            t_ctx_0 = time.perf_counter()
            tokens_ctx = 0
            tokens_ctx_antes_kv = estimar_tokens_rapido(ctx_doc) if ctx_doc else 0
            if ctx_doc:
                ctx_doc, _omitidos_kv = estado_cache.filtrar_rag_ya_en_kv(ctx_doc)
            if ctx_doc:
                prompt_usuario_final = (
                    f"{msg}\n\n[Contexto del Repositorio/Documentación]:\n{ctx_doc}"
                )
                tokens_ctx = estimar_tokens_rapido(ctx_doc)
            tokens_ctx_enviado = tokens_ctx
            tokens_ahorrados_dedup_kv = max(0, tokens_ctx_antes_kv - tokens_ctx)
            t_ctx_1 = time.perf_counter()

            n_fragmentos = len(ctrl.proyectos._chunks_texto.get(proy_activo["id"], []))
            ficheros_consultados = list(
                dict.fromkeys(f.get("archivo", "") for f in fuentes_turno if f.get("archivo"))
            )
            ficheros_set = set(ficheros_consultados)
            tokens_archivos_consultados = sum(
                int(d.get("n_tokens_est") or 0)
                for d in docs_idx
                if d.get("ruta_relativa") in ficheros_set
            )
            if tokens_archivos_consultados > tokens_ctx_antes_kv:
                tokens_ahorrados_ast = tokens_archivos_consultados - tokens_ctx_antes_kv
            elif docs_idx and tokens_proyecto_total > tokens_ctx_antes_kv:
                tokens_ahorrados_ast = tokens_proyecto_total - tokens_ctx_antes_kv
            else:
                tokens_ahorrados_ast = 0
            datos_rag_turno = {
                "tiempo_busqueda_ms": (t_busq_1 - t_busq_0) * 1000.0,
                "fragmentos_evaluados": n_fragmentos,
                "fragmentos_citados": len(fuentes_turno),
                "top_score": fuentes_turno[0].get("relevancia") if fuentes_turno else None,
                "tiempo_contexto_ms": (t_ctx_1 - t_ctx_0) * 1000.0,
                "tokens_contexto": tokens_ctx,
                "chars_contexto": len(ctx_doc) if ctx_doc else 0,
                "ficheros_consultados": ficheros_consultados,
                "complejidad_rag": decision_rag.complejidad,
                "presupuesto_tokens_rag": decision_rag.presupuesto_tokens_rag,
            }

    if proy_activo is None and modo_clinico_turno and len(msg.split()) >= 4:
        try:
            ctrl._asegurar_rag_clinico_si_aplica([modelo_objetivo] if modelo_objetivo else [])
            res_esp = ctrl.rag_especialidades.consultar_rag_especialidad(
                especialidad="psicologia_psiquiatria",
                consulta=msg,
                top_k=2,
            )
            fuentes_esp = [
                f for f in (res_esp.get("fuentes") or [])
                if float(f.get("relevancia") or 0.0) >= 0.25
            ]
            ctx_esp = str(res_esp.get("contexto") or "").strip()
            if fuentes_esp and ctx_esp:
                if len(ctx_esp) > 1200:
                    ctx_esp = ctx_esp[:1200].rsplit("\n", 1)[0] + "\n..."
                fuentes_turno = fuentes_esp
                prompt_usuario_final = (
                    f"{msg}\n\n[Referencia Clinica Breve]:\n{ctx_esp}"
                )
                tokens_ctx_enviado = estimar_tokens_rapido(ctx_esp)
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en web/servicios/turno_chat.py: %s", _exc_ign)

    ctx_doc_verificacion = (
        ctx_doc if (proy_activo is not None and "ctx_doc" in locals() and ctx_doc) else ""
    )
    ruta_proy_activa = (
        (proy_activo.get("ruta_raiz") or proy_activo.get("ruta_directorio") or proy_activo.get("ruta"))
        if proy_activo
        else None
    )
    zero_turn = pre_inferencia_zero_turn(msg, raiz_proyecto=ruta_proy_activa)
    if zero_turn.get("activo") and zero_turn.get("contexto_inyectado"):
        prompt_usuario_final = (
            f"{prompt_usuario_final}\n\n[Datos Verificados Pre-Inferencia]:\n{zero_turn['contexto_inyectado']}"
        )

    if (autorizar_internet or solicita_web) and not ctrl.modo_bunker_cerrado:
        res_web = ctrl.consultar_internet(
            consulta_web,
            autorizado=True,
            permitir_fuentes_no_verificadas=permitir_fuentes_no_verificadas,
        )
        if res_web.get("requiere_confirmacion_insegura"):
            doms = ", ".join(res_web.get("dominios_no_verificados") or [])
            riesgos_md = "\n".join(f"- {r}" for r in (res_web.get("riesgos") or []))
            return {
                "comando_resultado": {
                    "sesion_id": sesion_id_activa,
                    "respuesta": (
                        f"**Aviso de seguridad y contraste de fuentes:** no se encontraron fuentes oficiales o verificadas para esta consulta.\n\n"
                        f"Dominios externos detectados: `{doms}`\n\n"
                        f"**Riesgos de consultar fuentes no verificadas:**\n{riesgos_md}\n\n"
                        "¿Deseas autorizar igualmente la búsqueda en estas fuentes no verificadas?"
                    ),
                    "comando": True,
                    "fuentes": [],
                    "metricas": None,
                    "hechos_detectados": [],
                    "redacciones_privacidad": 0,
                    "requiere_confirmacion_web_insegura": True,
                    "consulta_web_original": mensaje,
                    "dominios_no_verificados": res_web.get("dominios_no_verificados") or [],
                    "riesgos_web": res_web.get("riesgos") or [],
                }
            }
        if res_web.get("contexto"):
            prompt_usuario_final = (
                f"{prompt_usuario_final}\n\n"
                "[Información Actualizada de Internet (autorizada por el usuario)]:\n"
                "Usa estos datos reales obtenidos ahora mismo de internet para responder directamente con la información completa "
                "(tablas, posiciones, cifras o hechos). No invites al usuario a consultar enlaces externos por su cuenta si los datos figuran abajo.\n\n"
                f"{res_web['contexto']}"
            )
            fuentes_turno.extend(res_web.get("fuentes") or [])

    ctx_memoria = ctrl.proyectos.formatear_contexto_memoria_canonica(
        proyecto_id=proy_id, sesion_id=sesion_id_activa
    )
    estado_cache.registrar_prefijo(prompt_sistema, ctx_memoria)
    tokens_extra = max(1, (len(prompt_sistema) + len(ctx_memoria) + len(prompt_usuario_final)) // 3)
    estado_cache.compactar_si_necesario(tokens_extra_est=tokens_extra, ctx_size=ctx_srv)

    historial_convertido = [
        {"role": m["rol"], "content": m["contenido"]} for m in historial_previo
    ]
    historial_kv = estado_cache.obtener_historial_kv()
    historial_envio = (
        historial_kv
        if historial_kv and len(historial_kv) == len(historial_convertido)
        else historial_convertido
    )
    mensajes_envio = ensamblar_mensajes_cache_aware(
        prompt_sistema=prompt_sistema,
        ctx_memoria=ctx_memoria,
        historial_previo=historial_envio,
        prompt_usuario_final=prompt_usuario_final,
    )
    # Modelos basados en Mistral v0.1 (ej. BioMistral-7B) no soportan rol 'system' en su chat_template
    if modelo_objetivo and "mistral" in modelo_objetivo.lower() and mensajes_envio:
        sys_parts = [m["content"] for m in mensajes_envio if m.get("role") == "system"]
        sin_sys = [dict(m) for m in mensajes_envio if m.get("role") != "system"]
        if sys_parts and sin_sys and sin_sys[0].get("role") == "user":
            sin_sys[0]["content"] = "\n\n".join(sys_parts) + "\n\n" + sin_sys[0]["content"]
            mensajes_envio = sin_sys

    return {
        "comando_resultado": None,
        "msg": msg,
        "proyecto_id": proy_activo["id"] if proy_activo else proyecto_id,
        "sesion_id_activa": sesion_id_activa,
        "mensajes_envio": mensajes_envio,
        "max_tokens": max_tokens_turno,
        "tokens_msg": estimar_tokens_rapido(msg),
        "prompt_usuario_final": prompt_usuario_final,
        "ctx_srv": ctx_srv,
        "ctx_nativo_modelo": ctx_nativo_modelo,
        "modelo_activo_id": ctrl.modelo_activo_id or modelo_id,
        "tokens_proyecto_total": tokens_proyecto_total,
        "tokens_archivos_consultados": tokens_archivos_consultados,
        "tokens_ahorrados_ast": tokens_ahorrados_ast,
        "tokens_ahorrados_dedup_kv": tokens_ahorrados_dedup_kv,
        "tokens_ctx_enviado": tokens_ctx_enviado,
        "estado_cache": estado_cache,
        "fuentes_turno": fuentes_turno,
        "datos_rag_turno": datos_rag_turno,
        "hechos_detectados": hechos_detectados,
        "redacciones_privacidad": redacciones_privacidad,
        "modo_clinico": modo_clinico_turno,
        "modo_rag": modo_rag_norm if "modo_rag_norm" in locals() else "general",
        "ruta_proyecto_activa": ruta_proy_activa,
        "ctx_doc_verificacion": ctx_doc_verificacion,
        "arnes_zero_turn": zero_turn.get("herramientas") or [],
        "temperatura_turno": temperatura_turno,
        "cam_perfil": cam_perfil,
    }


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


def procesar_turno_chat_ctrl(
    ctrl: Any,
    mensaje: str,
    sesion_id: Optional[str] = None,
    proyecto_id: Optional[str] = None,
    modelo_id: Optional[str] = None,
    motor_emb_id: Optional[str] = None,
    archivos_seleccionados: Optional[list[str]] = None,
    modo_rag: Optional[str] = None,
    autorizar_internet: bool = False,
    permitir_fuentes_no_verificadas: bool = False,
) -> dict[str, Any]:
    """Procesa un comando o turno conversacional con RAG local, memoria declarativa y métricas."""
    prep = ctrl._preparar_turno_chat(
        mensaje=mensaje,
        sesion_id=sesion_id,
        proyecto_id=proyecto_id,
        modelo_id=modelo_id,
        motor_emb_id=motor_emb_id,
        archivos_seleccionados=archivos_seleccionados,
        modo_rag=modo_rag,
        autorizar_internet=autorizar_internet,
        permitir_fuentes_no_verificadas=permitir_fuentes_no_verificadas,
    )
    if prep["comando_resultado"] is not None:
        return prep["comando_resultado"]

    t_inicio = time.perf_counter()
    temp_turno = float(
        prep.get("temperatura_turno", ctrl.obtener_ajuste_fino().get("temperatura", TEMPERATURA_BASE_CALIBRADA))
    )
    cam_perfil = prep.get("cam_perfil") or {}
    segmentos_hib = cam_perfil.get("segmentos_hibridos") or []
    es_hibrida_activa = (
        bool(cam_perfil.get("aplicado"))
        and bool(cam_perfil.get("es_hibrida"))
        and len(segmentos_hib) >= 2
        and not prep.get("modo_clinico")
        and not bool(ctrl.obtener_ajuste_fino().get("modificado_manual"))
    )
    if es_hibrida_activa:
        resp, contenido_asistente = ctrl._ejecutar_turno_hibrido_cam(prep, segmentos_hib)
    else:
        ctrl._consola(
            f"Consultando modelo '{ctrl.modelo_activo_id or 'local'}' "
            f"(mensajes={len(prep['mensajes_envio'])}, RAG={len(prep['fuentes_turno'])} fuentes, temp={temp_turno:.2f})...",
            "CHAT",
        )
        resp = ctrl._completar_chat_con_recuperacion_vulkan(
            mensajes=prep["mensajes_envio"],
            temperatura=temp_turno,
            max_tokens=prep["max_tokens"],
            timeout=300.0,
            id_slot=0,
            cache_prompt=True,
        )
        elecciones = resp.get("choices", [])
        contenido_asistente = (
            elecciones[0].get("message", {}).get("content", "") if elecciones else ""
        )

    # Bucle autonomo de herramientas clinicas (hasta 2 rondas)
    if prep.get("modo_clinico"):
        mensajes_loop = list(prep["mensajes_envio"])
        for _ in range(2):
            llamada = extraer_llamada_herramienta_clinica(contenido_asistente)
            if not llamada:
                break
            nom_tool, args_tool = llamada
            ctrl._consola(f"Modelo invoco herramienta clinica '{nom_tool}'...", "CLINICA")
            try:
                res_tool = ctrl.apoyo_clinico.ejecutar_herramienta_clinica(nom_tool, args_tool)
                obs_txt = exportar_json_estandar(res_tool, compacto=True)
            except Exception as exc_tool:
                obs_txt = exportar_json_estandar({"error": str(exc_tool)}, compacto=True)
            mensajes_loop.append({"role": "assistant", "content": contenido_asistente})
            mensajes_loop.append(
                {
                    "role": "user",
                    "content": f"[RESULTADO HERRAMIENTA {nom_tool}]:\n{obs_txt}\n\nElabora ahora la respuesta clinica completa para el profesional.",
                }
            )
            resp = ctrl.cliente.completar_chat(
                mensajes=mensajes_loop,
                temperatura=temp_turno,
                max_tokens=prep["max_tokens"],
                timeout=300.0,
                id_slot=0,
                cache_prompt=True,
            )
            elecciones = resp.get("choices", [])
            contenido_asistente = (
                elecciones[0].get("message", {}).get("content", "") if elecciones else ""
            )

    # Bucle autonomo universal del Arnes Cognitivo (IDEA-079, max 2 rondas)
    else:
        mensajes_loop = list(prep["mensajes_envio"])
        for _ in range(2):
            llamadas = extraer_llamadas_herramienta_universal(contenido_asistente)
            if not llamadas:
                break
            resultados_ronda: list[dict[str, Any]] = []
            for ll in llamadas[:3]:
                try:
                    res_ll = ctrl._despachar_herramienta_chat(
                        ll["name"],
                        ll.get("arguments"),
                        ruta_proyecto_activa=prep["ruta_proyecto_activa"],
                        proyecto_id=prep.get("proyecto_id"),
                    )
                    resultados_ronda.append({"tool": ll["name"], "ok": True, "data": res_ll})
                except Exception as exc_ll:
                    resultados_ronda.append({"tool": ll["name"], "ok": False, "error": str(exc_ll)})
            obs_compacto = exportar_json_estandar(resultados_ronda, compacto=True)
            mensajes_loop.append({"role": "assistant", "content": contenido_asistente})
            mensajes_loop.append({
                "role": "user",
                "content": f"[RESULTADO ARNES]:\n{obs_compacto}\n\nResponde de forma directa usando estos datos verificados.",
            })
            resp = ctrl.cliente.completar_chat(
                mensajes=mensajes_loop,
                temperatura=temp_turno,
                max_tokens=prep["max_tokens"],
                timeout=300.0,
                id_slot=0,
                cache_prompt=True,
            )
            elecciones = resp.get("choices", [])
            contenido_asistente = (
                elecciones[0].get("message", {}).get("content", "") if elecciones else ""
            )

    tiempo_total_s = time.perf_counter() - t_inicio
    return ctrl._finalizar_turno_chat(prep, contenido_asistente, resp, tiempo_total_s)

def procesar_turno_chat_stream_ctrl(
    ctrl: Any,
    mensaje: str,
    sesion_id: Optional[str] = None,
    proyecto_id: Optional[str] = None,
    modelo_id: Optional[str] = None,
    motor_emb_id: Optional[str] = None,
    archivos_seleccionados: Optional[list[str]] = None,
    modo_rag: Optional[str] = None,
    autorizar_internet: bool = False,
    permitir_fuentes_no_verificadas: bool = False,
):
    """Genera eventos SSE (`delta` y `fin`) para el turno conversacional web."""
    prep = ctrl._preparar_turno_chat(
        mensaje=mensaje,
        sesion_id=sesion_id,
        proyecto_id=proyecto_id,
        modelo_id=modelo_id,
        motor_emb_id=motor_emb_id,
        archivos_seleccionados=archivos_seleccionados,
        modo_rag=modo_rag,
        autorizar_internet=autorizar_internet,
        permitir_fuentes_no_verificadas=permitir_fuentes_no_verificadas,
    )
    if prep["comando_resultado"] is not None:
        yield {"tipo": "fin", "payload": prep["comando_resultado"]}
        return

    t_inicio = time.perf_counter()
    temp_turno = float(
        prep.get("temperatura_turno", ctrl.obtener_ajuste_fino().get("temperatura", TEMPERATURA_BASE_CALIBRADA))
    )
    ctrl._consola(
        f"Consultando en streaming '{ctrl.modelo_activo_id or 'local'}' "
        f"(mensajes={len(prep['mensajes_envio'])}, RAG={len(prep['fuentes_turno'])} fuentes, temp={temp_turno:.2f})...",
        "CHAT",
    )
    resp: dict[str, Any] = {}
    contenido_asistente = ""
    emitio_delta = False
    ttft_s: Optional[float] = None

    if hasattr(ctrl.cliente, "completar_chat_stream"):
        try:
            for ev in ctrl.cliente.completar_chat_stream(
                mensajes=prep["mensajes_envio"],
                temperatura=temp_turno,
                max_tokens=prep["max_tokens"],
                timeout=300.0,
                id_slot=0,
                cache_prompt=True,
            ):
                if ev.get("tipo") == "delta":
                    frag = str(ev.get("texto") or "")
                    if frag:
                        if ttft_s is None:
                            ttft_s = time.perf_counter() - t_inicio
                        emitio_delta = True
                        yield {"tipo": "delta", "texto": frag}
                elif ev.get("tipo") == "fin":
                    resp = ev.get("respuesta") or {}
                    contenido_asistente = str(ev.get("contenido") or "")
        except Exception:
            if emitio_delta:
                raise

    if not resp and not emitio_delta:
        resp = ctrl._completar_chat_con_recuperacion_vulkan(
            mensajes=prep["mensajes_envio"],
            temperatura=temp_turno,
            max_tokens=prep["max_tokens"],
            timeout=300.0,
            id_slot=0,
            cache_prompt=True,
        )
        elecciones = resp.get("choices", [])
        contenido_asistente = (
            elecciones[0].get("message", {}).get("content", "") if elecciones else ""
        )
        if contenido_asistente:
            if ttft_s is None:
                ttft_s = time.perf_counter() - t_inicio
            yield {"tipo": "delta", "texto": contenido_asistente}

    # Bucle autonomo universal del Arnes Cognitivo (IDEA-079, max 2 rondas)
    else:
        mensajes_loop = list(prep["mensajes_envio"])
        for _ in range(2):
            llamadas = extraer_llamadas_herramienta_universal(contenido_asistente)
            if not llamadas:
                break
            resultados_ronda: list[dict[str, Any]] = []
            for ll in llamadas[:3]:
                try:
                    res_ll = ctrl._despachar_herramienta_chat(
                        ll["name"],
                        ll.get("arguments"),
                        ruta_proyecto_activa=prep["ruta_proyecto_activa"],
                        proyecto_id=prep.get("proyecto_id"),
                    )
                    resultados_ronda.append({"tool": ll["name"], "ok": True, "data": res_ll})
                except Exception as exc_ll:
                    resultados_ronda.append({"tool": ll["name"], "ok": False, "error": str(exc_ll)})
            obs_compacto = exportar_json_estandar(resultados_ronda, compacto=True)
            mensajes_loop.append({"role": "assistant", "content": contenido_asistente})
            mensajes_loop.append({
                "role": "user",
                "content": f"[RESULTADO ARNES]:\n{obs_compacto}\n\nResponde de forma directa usando estos datos verificados.",
            })
            resp = ctrl.cliente.completar_chat(
                mensajes=mensajes_loop,
                temperatura=temp_turno,
                max_tokens=prep["max_tokens"],
                timeout=300.0,
                id_slot=0,
                cache_prompt=True,
            )
            elecciones = resp.get("choices", [])
            contenido_asistente = (
                elecciones[0].get("message", {}).get("content", "") if elecciones else ""
            )

    tiempo_total_s = time.perf_counter() - t_inicio
    payload = ctrl._finalizar_turno_chat(
        prep, contenido_asistente, resp, tiempo_total_s, ttft_s=ttft_s
    )
    yield {"tipo": "fin", "payload": payload}


def ejecutar_turno_hibrido_cam_ctrl(
    ctrl: Any,
    prep: dict[str, Any],
    segmentos_hib: list[dict[str, Any]],
) -> tuple[dict[str, Any], str]:
    """Resuelve cada segmento de una consulta hibrida con su temperatura optima y reunifica la respuesta."""
    mensajes_base = list(prep["mensajes_envio"])
    respuestas_parciales: list[dict[str, Any]] = []
    ultimo_resp: dict[str, Any] = {}
    max_tok_seg = max(256, int(prep["max_tokens"]) // max(1, len(segmentos_hib)))

    ctrl._consola(
        f"Consulta híbrida CAM detectada ({len(segmentos_hib)} segmentos): "
        + ", ".join(f"{s['categoria']}@T={s['temperature']}" for s in segmentos_hib),
        "CHAT",
    )
    for seg in segmentos_hib:
        mensajes_seg = [dict(m) for m in mensajes_base]
        if mensajes_seg and mensajes_seg[-1].get("role") == "user":
            mensajes_seg[-1]["content"] = seg["texto"]
        if seg.get("prompt_texto") and mensajes_seg and mensajes_seg[0].get("role") == "system":
            mensajes_seg[0]["content"] = f"{seg['prompt_texto']}\n\n{mensajes_seg[0]['content']}"
        r_seg = ctrl.cliente.completar_chat(
            mensajes=mensajes_seg,
            temperatura=float(seg.get("temperature", 0.3)),
            max_tokens=max_tok_seg,
            timeout=300.0,
            id_slot=0,
            cache_prompt=True,
        )
        ultimo_resp = r_seg
        el = r_seg.get("choices", [])
        txt_seg = (el[0].get("message", {}).get("content", "") if el else "").strip()
        respuestas_parciales.append({
            "categoria": seg["categoria"],
            "etiqueta": seg.get("etiqueta") or seg["categoria"],
            "temperature": seg.get("temperature"),
            "contenido": txt_seg,
        })

    bloques_validos = [p for p in respuestas_parciales if p["contenido"]]
    if len(bloques_validos) <= 1:
        return ultimo_resp, (bloques_validos[0]["contenido"] if bloques_validos else "")

    resumen_bloques = "\n\n".join(
        f"### Parte {i + 1} ({p['etiqueta']}, T={p['temperature']})\n{p['contenido']}"
        for i, p in enumerate(bloques_validos)
    )
    try:
        r_sint = ctrl.cliente.completar_chat(
            mensajes=[
                {
                    "role": "system",
                    "content": "Integra y unifica las respuestas parciales en una sola respuesta coherente, ordenada y con buen formato, sin perder datos ni código.",
                },
                {
                    "role": "user",
                    "content": f"Consulta original:\n{prep['msg']}\n\nRespuestas parciales a integrar:\n{resumen_bloques}",
                },
            ],
            temperatura=0.25,
            max_tokens=prep["max_tokens"],
            timeout=300.0,
            id_slot=0,
            cache_prompt=False,
        )
        el_s = r_sint.get("choices", [])
        txt_s = (el_s[0].get("message", {}).get("content", "") if el_s else "").strip()
        if txt_s:
            return r_sint, txt_s
    except Exception as _exc_ign:
        logger.debug("Excepcion controlada en turno_chat.py: %s", _exc_ign)
    return ultimo_resp, resumen_bloques
