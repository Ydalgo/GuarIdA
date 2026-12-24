# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Despachador de comandos slash del chat web (extraido de `web/server.py`)."""

from __future__ import annotations

from typing import Any, Callable, Optional


def _respuesta_comando(
    sesion_id_activa: str,
    respuesta: str,
    hechos_detectados: Optional[list[dict[str, Any]]] = None,
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    res: dict[str, Any] = {
        "sesion_id": sesion_id_activa,
        "respuesta": respuesta,
        "comando": True,
        "fuentes": [],
        "metricas": None,
        "hechos_detectados": hechos_detectados or [],
        "redacciones_privacidad": 0,
    }
    if extra:
        res.update(extra)
    return res


def ejecutar_comando_chat(
    ctrl: Any,
    msg: str,
    sesion_id_activa: str,
    proy_activo: Optional[dict[str, Any]],
    proyecto_id: Optional[str],
    cliente_disponible_fn: Callable[[Any], bool],
) -> Optional[dict[str, Any]]:
    """Ejecuta comandos slash (/ficheros, /remember, /recall, /rgpd, /clinica) o devuelve None."""
    msg_lower = msg.lower()
    if msg_lower in ("/ficheros", "/archivos", "/files"):
        if proy_activo:
            docs = ctrl.cache.listar_documentos_proyecto(proy_activo["id"])
            if docs:
                lineas = [
                    f"**Ficheros indexados en '{proy_activo['nombre']}' ({len(docs)} archivos):**"
                ]
                for d in docs:
                    lineas.append(
                        f"- `{d['ruta_relativa']}` [{d['tipo_documento']}] ({d['nodos_ast_count']} fragmentos)"
                    )
                resp_txt = "\n".join(lineas)
            else:
                resp_txt = f"No hay archivos indexados en el proyecto '{proy_activo['nombre']}'."
        else:
            resp_txt = "No hay ningún proyecto activo asociado a esta sesión de chat."
        return _respuesta_comando(sesion_id_activa, resp_txt)

    if msg_lower.startswith("/remember") or msg_lower.startswith("/recordar"):
        cuerpo = msg.split(None, 1)[1].strip() if len(msg.split(None, 1)) > 1 else ""
        partes = [p.strip() for p in cuerpo.split("|")]
        if len(partes) == 3 and all(partes):
            hecho_id = ctrl.proyectos.registrar_hecho(
                partes[0],
                partes[1],
                partes[2],
                proyecto_id=proyecto_id,
                sesion_id=sesion_id_activa,
                origen_tipo="comando",
            )
            return _respuesta_comando(
                sesion_id_activa,
                f"[OK] Hecho registrado en memoria inmutable (#{hecho_id}): `{partes[0]} | {partes[1]} | {partes[2]}`",
                hechos_detectados=[
                    {"id": hecho_id, "sujeto": partes[0], "predicado": partes[1], "objeto": partes[2]}
                ],
            )
        return _respuesta_comando(
            sesion_id_activa,
            "Uso: `/remember <sujeto> | <predicado> | <objeto>`",
        )

    if (
        msg_lower == "/recall"
        or msg_lower.startswith("/recall ")
        or msg_lower == "/memoria"
        or msg_lower.startswith("/memoria ")
    ):
        tokens_cmd = msg_lower.split()
        incluir_todo = len(tokens_cmd) > 1 and tokens_cmd[1] in (
            "all",
            "todo",
            "historico",
            "histórico",
        )
        hechos = ctrl.obtener_memoria(
            proyecto_id=proyecto_id,
            sesion_id=sesion_id_activa,
            incluir_superseded=incluir_todo,
        )
        if not hechos:
            resp_txt = "No hay hechos registrados en la memoria de esta sesión/proyecto."
        else:
            titulo = (
                "AUDITORÍA COMPLETA DE MEMORIA"
                if incluir_todo
                else "MEMORIA DECLARATIVA ACTIVA"
            )
            lineas = [f"**[{titulo}] ({len(hechos)} hechos):**"]
            for h in hechos:
                etiqueta = (
                    f"[SUPERSEDED -> #{h.get('sustituido_por_id')}]"
                    if h.get("estado") == "superseded"
                    else "[ACTIVO]"
                )
                sha_corta = str(h.get("sha_origen", ""))[:8]
                lineas.append(
                    f"- `#{h['id']}` {etiqueta} `{h['sujeto']} | {h['predicado']} | {h['objeto']}` (sha:{sha_corta})"
                )
            resp_txt = "\n".join(lineas)
        return _respuesta_comando(sesion_id_activa, resp_txt)

    if msg_lower == "/rgpd" or msg_lower.startswith("/rgpd "):
        arg = msg_lower.split(None, 1)[1].strip() if len(msg_lower.split(None, 1)) > 1 else "status"
        if arg in ("on", "estricto", "rgpd_estricto", "1", "true"):
            priv = ctrl.configurar_privacidad("rgpd_estricto")
            resp_txt = "[OK] Modo de privacidad: `rgpd_estricto` (anonimización irreversible + auditoría HMAC)."
        elif arg in ("off", "estandar", "estándar", "0", "false"):
            priv = ctrl.configurar_privacidad("estandar")
            resp_txt = "[OK] Modo de privacidad: `estandar` (bloques `<private>` y secretos explícitos)."
        else:
            priv = {
                "modo": ctrl.proyectos.sanitizador.modo,
                "eventos_hmac": len(ctrl.proyectos.sanitizador.historial_auditoria),
            }
            resp_txt = (
                f"[Privacidad] Modo activo: `{priv['modo']}` | "
                f"Eventos HMAC registrados en sesión: {priv['eventos_hmac']}"
            )
        return _respuesta_comando(sesion_id_activa, resp_txt, extra={"privacidad": priv})

    if msg_lower == "/clinica" or msg_lower.startswith("/clinica "):
        cuerpo = msg[len("/clinica"):].strip()
        cuerpo_low = cuerpo.lower()
        if cuerpo_low in ("modo", "modo status"):
            est = "ON" if ctrl._es_contexto_clinico_activo() else "OFF"
            resp_txt = f"[Modo Clinico] Estado actual: `{est}` (usa `/clinica modo on` o `/clinica modo off`)."
        elif cuerpo_low in ("modo on", "modo 1", "modo true"):
            ctrl.configurar_modo_clinico(True)
            resp_txt = "[OK] Modo clinico activado: el modelo conoce y puede invocar herramientas clinicas autonomamente."
        elif cuerpo_low in ("modo off", "modo 0", "modo false"):
            ctrl.configurar_modo_clinico(False)
            resp_txt = "[OK] Modo clinico desactivado."
        elif not cuerpo:
            resp_txt = (
                "Uso: `/clinica <texto de sesion>` o `/clinica <paciente_id> | <texto de sesion>`. "
                "Analiza patrones de lenguaje, estado emocional, sugiere hipotesis orientativas, "
                "camino de diagnostico diferencial y plan conductual basado en evidencia."
            )
        elif "|" in cuerpo:
            pid_raw, txt_raw = cuerpo.split("|", 1)
            informe = ctrl.registrar_sesion_clinica(
                paciente_id=pid_raw.strip(),
                texto_sesion=txt_raw.strip(),
                usar_modelo=cliente_disponible_fn(ctrl.cliente),
            )
            resp_txt = informe["informe_markdown"]
        else:
            res_clin = ctrl.analizar_patron_clinico(cuerpo)
            a = res_clin["analisis"]
            resp_txt = (
                f"**[Analisis Clinico Rapido]**\n"
                f"- Emocion predominante: `{a['emocion_predominante']}` "
                f"(valencia={a['valencia_afectiva']:+.2f}, activacion={a['activacion_emocional']:.2f})\n"
                f"- Nivel de riesgo: `{a['nivel_riesgo'].upper()}`\n"
                f"- Absolutismos: {a['marcadores_cognitivos']['pensamiento_dicotomico_absolutismos']} | "
                f"Rumiacion: {a['marcadores_cognitivos']['indicadores_rumiacion']}\n"
                f"- Alertas: {', '.join(a['alertas_seguridad']) if a['alertas_seguridad'] else 'Ninguna'}"
            )
        return _respuesta_comando(sesion_id_activa, resp_txt)

    return None
