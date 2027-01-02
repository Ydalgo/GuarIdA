# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de sistema, bunker, fases, herramientas, actualizaciones, GTM y permisos SO."""

from __future__ import annotations

import html as _html
from dataclasses import asdict
from http import HTTPStatus
from typing import Any, Callable

GetHandler = Callable[[Any, dict[str, list[str]]], None]
PostHandler = Callable[[Any, dict[str, Any]], None]


def _es_verdadero(qs: dict[str, list[str]], clave: str, defecto: str = "0") -> bool:
    return (qs.get(clave) or [defecto])[0].lower() in ("1", "true", "si")


def _obtener_gestor_oauth(ctrl: Any) -> Any:
    gestor = getattr(ctrl, "_gestor_oauth_sil", None)
    if gestor is None:
        from guarida_manager.servicios.oauth import GestorOAuthSIL

        gestor = GestorOAuthSIL()
        ctrl._gestor_oauth_sil = gestor
    return gestor


def _obtener_verificador_lineas_rojas(ctrl: Any) -> Any:
    gestor = getattr(ctrl, "_verificador_lineas_rojas", None)
    if gestor is None:
        from guarida_manager.security.lineas_rojas import VerificadorLineasRojas

        gestor = VerificadorLineasRojas(db_path=ctrl.cache.ruta_db)
        ctrl._verificador_lineas_rojas = gestor
    return gestor


def _obtener_almacen_especialidades(ctrl: Any) -> Any:
    from guarida_manager.evaluacion.especialidades import AlmacenMetricasEspecialidades

    almacen = getattr(ctrl, "_almacen_especialidades", None)
    if almacen is None:
        almacen = AlmacenMetricasEspecialidades()
        ctrl._almacen_especialidades = almacen
    return almacen


def _get_os_tuning(handler: Any, _qs: dict[str, list[str]]) -> None:
    from guarida_manager.os_optimizer import diagnosticar_gpu_y_tdr

    handler._enviar_json(HTTPStatus.OK, diagnosticar_gpu_y_tdr())


def _get_gpu_drivers(handler: Any, _qs: dict[str, list[str]]) -> None:
    from guarida_manager.gpu_driver_optimizer import diagnosticar_controladores_gpu

    handler._enviar_json(HTTPStatus.OK, diagnosticar_controladores_gpu())


def _post_gpu_drivers_optimize(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.gpu_driver_optimizer import (
        aplicar_preferencia_gpu_alto_rendimiento,
        diagnosticar_controladores_gpu,
    )

    revertir = bool(body.get("revertir", False))
    res = aplicar_preferencia_gpu_alto_rendimiento(revertir=revertir)
    res["diagnostico"] = diagnosticar_controladores_gpu()
    handler._enviar_json(HTTPStatus.OK, res)


def _get_updates(handler: Any, qs: dict[str, list[str]]) -> None:
    ctrl = handler.controlador
    forzar_comp = _es_verdadero(qs, "comprobar", "")
    datos_up = (
        ctrl.comprobar_actualizaciones_sistema()
        if forzar_comp or ctrl._ultimas_actualizaciones is None
        else ctrl._ultimas_actualizaciones
    )
    handler._enviar_json(HTTPStatus.OK, datos_up)


def _get_specialties_catalog(handler: Any, _qs: dict[str, list[str]]) -> None:
    from guarida_manager.evaluacion.especialidades import ESPECIALIDADES_MODELO

    handler._enviar_json(
        HTTPStatus.OK,
        {"especialidades": [asdict(e) for e in ESPECIALIDADES_MODELO.values()]},
    )


def _get_specialties_profile(handler: Any, qs: dict[str, list[str]]) -> None:
    almacen = _obtener_almacen_especialidades(handler.controlador)
    modelo_id = (qs.get("modelo_id") or [""])[0].strip()
    if not modelo_id:
        handler._enviar_json(HTTPStatus.OK, {"modelos": almacen.listar_modelos_evaluados()})
        return
    handler._enviar_json(HTTPStatus.OK, almacen.obtener_perfil_modelo(modelo_id))


def _get_specialties_ranking(handler: Any, qs: dict[str, list[str]]) -> None:
    almacen = _obtener_almacen_especialidades(handler.controlador)
    esp = (qs.get("especialidad") or ["orquestador"])[0].strip()
    orden = (qs.get("ordenar_por") or ["score"])[0].strip()
    handler._enviar_json(
        HTTPStatus.OK,
        {"especialidad": esp, "ranking": almacen.ranking_por_especialidad(esp, ordenar_por=orden)},
    )


def _get_specialties_recommendations(handler: Any, _qs: dict[str, list[str]]) -> None:
    almacen = _obtener_almacen_especialidades(handler.controlador)
    handler._enviar_json(
        HTTPStatus.OK,
        {"recomendaciones": almacen.recomendar_roles_optimos()},
    )


def _get_specialties_history(handler: Any, qs: dict[str, list[str]]) -> None:
    almacen = _obtener_almacen_especialidades(handler.controlador)
    modelo_id = (qs.get("modelo_id") or [""])[0].strip()
    esp = (qs.get("especialidad") or [""])[0].strip() or None
    handler._enviar_json(
        HTTPStatus.OK,
        {"historial": almacen.obtener_historial_modelo(modelo_id, especialidad=esp)},
    )


def _get_os_permissions(handler: Any, qs: dict[str, list[str]]) -> None:
    solo_pend = _es_verdadero(qs, "pendientes", "")
    handler._enviar_json(
        HTTPStatus.OK,
        {"solicitudes": handler.controlador.listar_solicitudes_so(solo_pendientes=solo_pend)},
    )


def _get_doctor(handler: Any, _qs: dict[str, list[str]]) -> None:
    from guarida_manager.services import DiagnosticService

    handler._enviar_json(
        HTTPStatus.OK,
        DiagnosticService(gestor_cache=handler.controlador.cache).ejecutar_diagnostico(),
    )


def _get_temp_cleanup(handler: Any, qs: dict[str, list[str]]) -> None:
    from guarida_manager.limpieza_temporales import escanear_temporales_seguros

    ctrl = handler.controlador
    rutas = ctrl.obtener_rutas_sistema()
    datos_dir = rutas.get("datos_dir") or str(ctrl.cache.ruta_db.parent)
    edad_h = float((qs.get("edad_horas") or ["24"])[0] or 24)
    incluir_logs = _es_verdadero(qs, "incluir_logs")
    handler._enviar_json(
        HTTPStatus.OK,
        escanear_temporales_seguros(datos_dir, edad_minima_horas=edad_h, incluir_logs=incluir_logs),
    )


def _get_oauth_callback(handler: Any, qs: dict[str, list[str]]) -> None:
    gestor = _obtener_gestor_oauth(handler.controlador)
    state = (qs.get("state") or [""])[0]
    code = (qs.get("code") or [""])[0]
    try:
        res = gestor.completar_callback(state=state, code=code)
        prov = _html.escape(str(res.get("proveedor") or ""))
        cuerpo = (
            f"<html><body><h2>Conexion OAuth completada ({prov})</h2>"
            "<p>Ya puedes cerrar esta pestana y volver a GuarIdA.</p></body></html>"
        )
        handler._enviar_html(HTTPStatus.OK, cuerpo)
    except Exception as exc:
        err_esc = _html.escape(str(exc))
        handler._enviar_html(
            HTTPStatus.BAD_REQUEST,
            f"<html><body><h2>Error OAuth</h2><p>{err_esc}</p></body></html>",
        )


def _get_constantes_ui(handler: Any, _qs: dict[str, list[str]]) -> None:
    from guarida_manager.comun.constantes import exportar_constantes_ui

    handler._enviar_json(HTTPStatus.OK, exportar_constantes_ui())


def _get_logs_tail(handler: Any, qs: dict[str, list[str]]) -> None:
    from guarida_manager.web.servicios.log_windows import leer_cola_log

    categoria = (qs.get("categoria") or ["errores"])[0]
    raw_n = (qs.get("lineas") or ["120"])[0]
    try:
        max_lineas = max(10, min(500, int(raw_n)))
    except ValueError:
        max_lineas = 120
    solo_sesion = _es_verdadero(qs, "solo_sesion")
    try:
        res = leer_cola_log(categoria, max_lineas=max_lineas, solo_sesion=solo_sesion)
        handler._enviar_json(HTTPStatus.OK, res)
    except ValueError as exc:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})


_GET_ROUTES: dict[str, GetHandler] = {
    "/api/status": lambda h, _q: h._enviar_json(HTTPStatus.OK, h.controlador.obtener_estado_sistema()),
    "/api/phases": lambda h, _q: h._enviar_json(HTTPStatus.OK, h.controlador.obtener_libro_fases()),
    "/api/settings/locale": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, h.controlador.obtener_config_idioma_normativa()
    ),
    "/api/tools": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, {"herramientas": h.controlador.listar_herramientas_bunker()}
    ),
    "/api/system/os-tuning": _get_os_tuning,
    "/api/system/gpu-drivers": _get_gpu_drivers,
    "/api/updates": _get_updates,
    "/api/metrics/specialties/catalog": _get_specialties_catalog,
    "/api/metrics/specialties/profile": _get_specialties_profile,
    "/api/metrics/specialties/ranking": _get_specialties_ranking,
    "/api/metrics/specialties/recommendations": _get_specialties_recommendations,
    "/api/metrics/specialties/history": _get_specialties_history,
    "/api/community/preview": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, h.controlador.previsualizar_contribucion_comunitaria()
    ),
    "/api/os/permissions": _get_os_permissions,
    "/api/gtm/status": lambda h, _q: h._enviar_json(HTTPStatus.OK, h.controlador.obtener_estado_gtm()),
    "/api/paths": lambda h, _q: h._enviar_json(HTTPStatus.OK, h.controlador.obtener_rutas_sistema()),
    "/api/bunker/mode": lambda h, _q: h._enviar_json(HTTPStatus.OK, h.controlador.obtener_estado_bunker()),
    "/api/doctor": _get_doctor,
    "/api/system/temp-cleanup": _get_temp_cleanup,
    "/api/oauth/status": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, _obtener_gestor_oauth(h.controlador).obtener_estado()
    ),
    "/api/oauth/callback": _get_oauth_callback,
    "/api/config/constantes": _get_constantes_ui,
    "/api/logs/tail": _get_logs_tail,
    "/api/security/red-lines": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, _obtener_verificador_lineas_rojas(h.controlador).obtener_estado()
    ),
}


def _post_temp_cleanup(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.limpieza_temporales import limpiar_temporales_seguros

    ctrl = handler.controlador
    rutas = ctrl.obtener_rutas_sistema()
    datos_dir = rutas.get("datos_dir") or str(ctrl.cache.ruta_db.parent)
    res = limpiar_temporales_seguros(
        datos_dir,
        edad_minima_horas=float(body.get("edad_horas", 24.0)),
        incluir_logs=bool(body.get("incluir_logs", False)),
        dry_run=bool(body.get("dry_run", False)),
    )
    handler._enviar_json(HTTPStatus.OK, res)


def _post_oauth_start(handler: Any, body: dict[str, Any]) -> None:
    gestor = _obtener_gestor_oauth(handler.controlador)
    with handler.controlador.autorizar_accion_bunker(
        f"iniciar OAuth '{body.get('proveedor') or ''}'",
        autorizado_explicito=bool(body.get("autorizado_bunker")),
    ):
        res = gestor.iniciar_flujo(
            proveedor=str(body.get("proveedor") or ""),
            client_id=str(body.get("client_id") or ""),
            redirect_uri=str(body.get("redirect_uri") or "http://127.0.0.1:8080/api/oauth/callback"),
            scopes=body.get("scopes"),
            client_secret=body.get("client_secret"),
        )
    handler._enviar_json(HTTPStatus.OK, res)


def _refrescar_oauth_con_bunker(ctrl: Any, body: dict[str, Any]) -> dict[str, Any]:
    prov = str(body.get("proveedor") or "")
    with ctrl.autorizar_accion_bunker(
        f"refrescar OAuth '{prov}'",
        autorizado_explicito=bool(body.get("autorizado_bunker")),
    ):
        return _obtener_gestor_oauth(ctrl).refrescar_token(prov)


def _post_red_lines(handler: Any, body: dict[str, Any]) -> None:
    gestor = _obtener_verificador_lineas_rojas(handler.controlador)
    try:
        res = gestor.configurar(
            activas=body.get("activas"),
            palabras_prohibidas=body.get("palabras_prohibidas"),
            actor=str(body.get("actor") or "usuario"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
    except PermissionError as exc:
        handler._enviar_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": str(exc)})


def _post_os_tuning(handler: Any, *, revertir: bool) -> None:
    from guarida_manager.os_optimizer import aplicar_optimizacion_sistema_admin

    res = aplicar_optimizacion_sistema_admin(revertir=revertir)
    status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
    handler._enviar_json(status, res)


def _post_gtm_exec(handler: Any, body: dict[str, Any]) -> None:
    args_cmd = body.get("args") or body.get("comando") or []
    if isinstance(args_cmd, str):
        args_cmd = args_cmd.split()
    res = handler.controlador.ejecutar_gtm(
        args_comando=[str(a) for a in args_cmd],
        directorio_proyecto=body.get("directorio_proyecto"),
        revoke_after=bool(body.get("revoke_after", False)),
    )
    handler._enviar_json(HTTPStatus.OK, res)


def _post_os_permission_request(handler: Any, body: dict[str, Any]) -> None:
    res = handler.controlador.solicitar_accion_so(
        accion=str(body.get("accion") or ""),
        objetivo=str(body.get("objetivo") or ""),
        motivo=str(body.get("motivo") or ""),
        proyecto_id=body.get("proyecto_id"),
        editor=str(body.get("editor") or "vscode"),
        elevado=bool(body.get("elevado", False)),
    )
    handler._enviar_json(HTTPStatus.CREATED, {"solicitud": res})


def _post_feedback_anonymous(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.reporte_fallos import enviar_reporte_anonimo_relay

    registro = body.get("registro") if isinstance(body.get("registro"), dict) else body
    with handler.controlador.autorizar_accion_bunker(
        "enviar reporte anónimo de fallos",
        autorizado_explicito=bool(body.get("autorizado_bunker")),
    ):
        res = enviar_reporte_anonimo_relay(
            registro=registro,
            bunker_abierto=True,
            url_relay=body.get("url_relay"),
        )
    handler._enviar_json(HTTPStatus.OK, res)


_POST_ROUTES: dict[str, PostHandler] = {
    "/api/web/close": lambda h, b: h._enviar_json(
        HTTPStatus.OK, h.controlador.solicitar_cierre_web(str(b.get("motivo") or "tab_closed"))
    ),
    "/api/bunker/mode": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.configurar_modo_bunker(cerrado=b.get("cerrado"), modo=b.get("modo")),
    ),
    "/api/system/idle-shutdown": lambda h, b: h._enviar_json(
        HTTPStatus.OK, h.controlador.configurar_cierre_inactividad(bool(b.get("activo", True)))
    ),
    "/api/system/temp-cleanup": _post_temp_cleanup,
    "/api/oauth/start": _post_oauth_start,
    "/api/oauth/refresh": lambda h, b: (
        h._enviar_json(
            HTTPStatus.OK,
            _refrescar_oauth_con_bunker(h.controlador, b),
        )
    ),
    "/api/security/red-lines": _post_red_lines,
    "/api/paths": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.configurar_rutas_sistema(
            datos_dir=b.get("datos_dir"),
            modelos_dir=b.get("modelos_dir"),
            embeddings_dir=b.get("embeddings_dir"),
            binarios_dir=b.get("binarios_dir"),
            restaurar_defecto=bool(b.get("restaurar_defecto", False)),
        ),
    ),
    "/api/asistente_fases": lambda h, b: h._enviar_json(
        HTTPStatus.OK, h.controlador.consultar_asistente_fases(str(b.get("consulta") or ""))
    ),
    "/api/web/search": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.consultar_internet(
            consulta=str(b.get("consulta") or ""),
            autorizado=bool(b.get("autorizado", False)),
            permitir_fuentes_no_verificadas=bool(b.get("permitir_fuentes_no_verificadas", False)),
        ),
    ),
    "/api/phases/complete": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.completar_fase_libro(
            fase_num=int(b.get("fase_num") or 0),
            resumen=b.get("resumen"),
            datos=b.get("datos"),
        ),
    ),
    "/api/logs/open-window": lambda h, b: (
        h._enviar_json(
            HTTPStatus.FORBIDDEN,
            {"ok": False, "error": "Solo disponible en sesión local (loopback)."},
        )
        if getattr(h, "_es_peticion_externa", lambda: False)()
        else h._enviar_json(
            HTTPStatus.OK,
            __import__(
                "guarida_manager.web.servicios.log_windows",
                fromlist=["abrir_ventana_log"],
            ).abrir_ventana_log(str(b.get("categoria") or "")),
        )
    ),
    "/api/fs/pick": lambda h, b: h._enviar_json(
        HTTPStatus.OK, h.controlador.seleccionar_ruta_nativa(modo=str(b.get("modo") or "folder"))
    ),
    "/api/settings/locale": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.guardar_config_idioma_normativa(
            idioma=b.get("idioma"),
            region_normativa=b.get("region_normativa"),
        ),
    ),
    "/api/hardware/redetect": lambda h, _b: h._enviar_json(
        HTTPStatus.OK, h.controlador.redetectar_hardware()
    ),
    "/api/system/os-tuning/apply": lambda h, _b: _post_os_tuning(h, revertir=False),
    "/api/system/os-tuning/revert": lambda h, _b: _post_os_tuning(h, revertir=True),
    "/api/system/gpu-drivers/optimize": _post_gpu_drivers_optimize,
    "/api/tools/download": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.descargar_herramienta_bunker(
            str(b.get("herramienta_id") or ""),
            forzar=bool(b.get("forzar", False)),
            autorizado_bunker=bool(b.get("autorizado_bunker", False)),
        ),
    ),
    "/api/gtm/configure": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.configurar_gtm(
            directorio_proyecto=b.get("directorio_proyecto"),
            perfil=b.get("perfil"),
        ),
    ),
    "/api/gtm/exec": _post_gtm_exec,
    "/api/updates/apply": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.actualizar_llama_server(
            build_tag=b.get("build_tag"),
            sha256_esperado=b.get("sha256_esperado"),
            autorizado_bunker=bool(b.get("autorizado_bunker", False)),
        ),
    ),
    "/api/updates/guarida": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.actualizar_guarida(
            autorizado_bunker=bool(b.get("autorizado_bunker", False)),
        ),
    ),
    "/api/app/restart": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.solicitar_reinicio_aplicacion(
            tipo=str(b.get("tipo") or "completo").strip().lower()
        ),
    ),
    "/api/community/share": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.enviar_contribucion_comunitaria(
            consentimiento=bool(b.get("consentimiento", False)),
            url_colector=b.get("url_colector"),
            autorizado_bunker=bool(b.get("autorizado_bunker", False)),
        ),
    ),
    "/api/os/permissions/request": _post_os_permission_request,
    "/api/os/permissions/approve": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        {
            "solicitud": h.controlador.resolver_solicitud_so(
                solicitud_id=str(b.get("solicitud_id") or ""),
                aprobado=bool(b.get("aprobado", False)),
            )
        },
    ),
    "/api/feedback/anonymous": _post_feedback_anonymous,
}


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    fn = _GET_ROUTES.get(ruta)
    if fn is None:
        return False
    fn(handler, qs)
    return True


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    fn = _POST_ROUTES.get(ruta)
    if fn is None:
        return False
    fn(handler, body)
    return True
