# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de sistema, bunker, fases, herramientas, actualizaciones, GTM y permisos SO."""

from http import HTTPStatus
from typing import Any


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/status":
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_estado_sistema())
        return True
    if ruta == "/api/phases":
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_libro_fases())
        return True
    if ruta == "/api/settings/locale":
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_config_idioma_normativa())
        return True
    if ruta == "/api/tools":
        handler._enviar_json(HTTPStatus.OK, {"herramientas": ctrl.listar_herramientas_bunker()})
        return True
    if ruta == "/api/system/os-tuning":
        from guarida_manager.os_optimizer import diagnosticar_gpu_y_tdr

        handler._enviar_json(HTTPStatus.OK, diagnosticar_gpu_y_tdr())
        return True
    if ruta == "/api/updates":
        forzar_comp = (qs.get("comprobar") or [""])[0].lower() in ("1", "true", "si")
        datos_up = (
            ctrl.comprobar_actualizaciones_sistema()
            if forzar_comp or ctrl._ultimas_actualizaciones is None
            else ctrl._ultimas_actualizaciones
        )
        handler._enviar_json(HTTPStatus.OK, datos_up)
        return True
    if ruta.startswith("/api/metrics/specialties/"):
        from dataclasses import asdict
        from guarida_manager.evaluacion.especialidades import (
            ESPECIALIDADES_MODELO,
            AlmacenMetricasEspecialidades,
        )

        almacen = getattr(ctrl, "_almacen_especialidades", None)
        if almacen is None:
            almacen = AlmacenMetricasEspecialidades()
            ctrl._almacen_especialidades = almacen
        if ruta == "/api/metrics/specialties/catalog":
            handler._enviar_json(
                HTTPStatus.OK,
                {"especialidades": [asdict(e) for e in ESPECIALIDADES_MODELO.values()]},
            )
            return True
        if ruta == "/api/metrics/specialties/profile":
            modelo_id = (qs.get("modelo_id") or [""])[0].strip()
            if not modelo_id:
                handler._enviar_json(HTTPStatus.OK, {"modelos": almacen.listar_modelos_evaluados()})
                return True
            handler._enviar_json(HTTPStatus.OK, almacen.obtener_perfil_modelo(modelo_id))
            return True
        if ruta == "/api/metrics/specialties/ranking":
            esp = (qs.get("especialidad") or ["orquestador"])[0].strip()
            orden = (qs.get("ordenar_por") or ["score"])[0].strip()
            handler._enviar_json(
                HTTPStatus.OK,
                {"especialidad": esp, "ranking": almacen.ranking_por_especialidad(esp, ordenar_por=orden)},
            )
            return True
        if ruta == "/api/metrics/specialties/recommendations":
            handler._enviar_json(
                HTTPStatus.OK,
                {"recomendaciones": almacen.recomendar_roles_optimos()},
            )
            return True
        if ruta == "/api/metrics/specialties/history":
            modelo_id = (qs.get("modelo_id") or [""])[0].strip()
            esp = (qs.get("especialidad") or [""])[0].strip() or None
            handler._enviar_json(
                HTTPStatus.OK,
                {"historial": almacen.obtener_historial_modelo(modelo_id, especialidad=esp)},
            )
            return True
    if ruta == "/api/community/preview":
        handler._enviar_json(HTTPStatus.OK, ctrl.previsualizar_contribucion_comunitaria())
        return True
    if ruta == "/api/os/permissions":
        solo_pend = (qs.get("pendientes") or [""])[0].lower() in ("1", "true", "si")
        handler._enviar_json(
            HTTPStatus.OK,
            {"solicitudes": ctrl.listar_solicitudes_so(solo_pendientes=solo_pend)},
        )
        return True
    if ruta == "/api/gtm/status":
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_estado_gtm())
        return True
    if ruta == "/api/paths":
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_rutas_sistema())
        return True
    if ruta == "/api/bunker/mode":
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_estado_bunker())
        return True
    if ruta == "/api/doctor":
        from guarida_manager.services import DiagnosticService

        handler._enviar_json(HTTPStatus.OK, DiagnosticService(gestor_cache=ctrl.cache).ejecutar_diagnostico())
        return True
    if ruta == "/api/system/temp-cleanup":
        from guarida_manager.limpieza_temporales import escanear_temporales_seguros

        rutas = ctrl.obtener_rutas_sistema()
        datos_dir = rutas.get("datos_dir") or str(ctrl.cache.ruta_db.parent)
        edad_h = float((qs.get("edad_horas") or ["24"])[0] or 24)
        incluir_logs = (qs.get("incluir_logs") or ["0"])[0].lower() in ("1", "true", "si")
        handler._enviar_json(
            HTTPStatus.OK,
            escanear_temporales_seguros(datos_dir, edad_minima_horas=edad_h, incluir_logs=incluir_logs),
        )
        return True
    if ruta == "/api/oauth/status":
        gestor = getattr(ctrl, "_gestor_oauth_sil", None)
        if gestor is None:
            from guarida_manager.servicios.oauth import GestorOAuthSIL

            gestor = GestorOAuthSIL()
            ctrl._gestor_oauth_sil = gestor
        handler._enviar_json(HTTPStatus.OK, gestor.obtener_estado())
        return True
    if ruta == "/api/oauth/callback":
        import html as _html

        gestor = getattr(ctrl, "_gestor_oauth_sil", None)
        if gestor is None:
            from guarida_manager.servicios.oauth import GestorOAuthSIL

            gestor = GestorOAuthSIL()
            ctrl._gestor_oauth_sil = gestor
        state = (qs.get("state") or [""])[0]
        code = (qs.get("code") or [""])[0]
        try:
            res = gestor.completar_callback(state=state, code=code)
            prov = _html.escape(str(res.get("proveedor") or ""))
            cuerpo = f"<html><body><h2>Conexion OAuth completada ({prov})</h2><p>Ya puedes cerrar esta pestana y volver a GuarIdA.</p></body></html>"
            handler._enviar_html(HTTPStatus.OK, cuerpo)
        except Exception as exc:
            err_esc = _html.escape(str(exc))
            handler._enviar_html(HTTPStatus.BAD_REQUEST, f"<html><body><h2>Error OAuth</h2><p>{err_esc}</p></body></html>")
        return True
    if ruta == "/api/config/constantes":
        from guarida_manager.comun.constantes import exportar_constantes_ui

        handler._enviar_json(HTTPStatus.OK, exportar_constantes_ui())
        return True
    if ruta == "/api/security/red-lines":
        gestor = getattr(ctrl, "_verificador_lineas_rojas", None)
        if gestor is None:
            from guarida_manager.security.lineas_rojas import VerificadorLineasRojas

            gestor = VerificadorLineasRojas(db_path=ctrl.cache.ruta_db)
            ctrl._verificador_lineas_rojas = gestor
        handler._enviar_json(HTTPStatus.OK, gestor.obtener_estado())
        return True
    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/web/close":
        motivo = str(body.get("motivo") or "tab_closed")
        handler._enviar_json(HTTPStatus.OK, ctrl.solicitar_cierre_web(motivo))
        return True
    if ruta == "/api/bunker/mode":
        res = ctrl.configurar_modo_bunker(
            cerrado=body.get("cerrado"),
            modo=body.get("modo"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/system/idle-shutdown":
        res = ctrl.configurar_cierre_inactividad(bool(body.get("activo", True)))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/system/temp-cleanup":
        from guarida_manager.limpieza_temporales import limpiar_temporales_seguros

        rutas = ctrl.obtener_rutas_sistema()
        datos_dir = rutas.get("datos_dir") or str(ctrl.cache.ruta_db.parent)
        res = limpiar_temporales_seguros(
            datos_dir,
            edad_minima_horas=float(body.get("edad_horas", 24.0)),
            incluir_logs=bool(body.get("incluir_logs", False)),
            dry_run=bool(body.get("dry_run", False)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/oauth/start":
        gestor = getattr(ctrl, "_gestor_oauth_sil", None)
        if gestor is None:
            from guarida_manager.servicios.oauth import GestorOAuthSIL

            gestor = GestorOAuthSIL()
            ctrl._gestor_oauth_sil = gestor
        res = gestor.iniciar_flujo(
            proveedor=str(body.get("proveedor") or ""),
            client_id=str(body.get("client_id") or ""),
            redirect_uri=str(body.get("redirect_uri") or "http://127.0.0.1:8080/api/oauth/callback"),
            scopes=body.get("scopes"),
            client_secret=body.get("client_secret"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/oauth/refresh":
        gestor = getattr(ctrl, "_gestor_oauth_sil", None)
        if gestor is None:
            from guarida_manager.servicios.oauth import GestorOAuthSIL

            gestor = GestorOAuthSIL()
            ctrl._gestor_oauth_sil = gestor
        res = gestor.refrescar_token(str(body.get("proveedor") or ""))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/security/red-lines":
        gestor = getattr(ctrl, "_verificador_lineas_rojas", None)
        if gestor is None:
            from guarida_manager.security.lineas_rojas import VerificadorLineasRojas

            gestor = VerificadorLineasRojas(db_path=ctrl.cache.ruta_db)
            ctrl._verificador_lineas_rojas = gestor
        try:
            res = gestor.configurar(
                activas=body.get("activas"),
                palabras_prohibidas=body.get("palabras_prohibidas"),
                actor=str(body.get("actor") or "usuario"),
            )
            handler._enviar_json(HTTPStatus.OK, res)
        except PermissionError as exc:
            handler._enviar_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": str(exc)})
        return True
    if ruta == "/api/paths":
        res = ctrl.configurar_rutas_sistema(
            datos_dir=body.get("datos_dir"),
            modelos_dir=body.get("modelos_dir"),
            embeddings_dir=body.get("embeddings_dir"),
            binarios_dir=body.get("binarios_dir"),
            restaurar_defecto=bool(body.get("restaurar_defecto", False)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/asistente_fases":
        res = ctrl.consultar_asistente_fases(str(body.get("consulta") or ""))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/web/search":
        res = ctrl.consultar_internet(
            consulta=str(body.get("consulta") or ""),
            autorizado=bool(body.get("autorizado", False)),
            permitir_fuentes_no_verificadas=bool(body.get("permitir_fuentes_no_verificadas", False)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/phases/complete":
        res = ctrl.completar_fase_libro(
            fase_num=int(body.get("fase_num") or 0),
            resumen=body.get("resumen"),
            datos=body.get("datos"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/fs/pick":
        res = ctrl.seleccionar_ruta_nativa(modo=str(body.get("modo") or "folder"))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/settings/locale":
        res = ctrl.guardar_config_idioma_normativa(
            idioma=body.get("idioma"),
            region_normativa=body.get("region_normativa"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/hardware/redetect":
        res = ctrl.redetectar_hardware()
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/system/os-tuning/apply":
        from guarida_manager.os_optimizer import aplicar_optimizacion_sistema_admin

        res = aplicar_optimizacion_sistema_admin(revertir=False)
        status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
        handler._enviar_json(status, res)
        return True
    if ruta == "/api/system/os-tuning/revert":
        from guarida_manager.os_optimizer import aplicar_optimizacion_sistema_admin

        res = aplicar_optimizacion_sistema_admin(revertir=True)
        status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
        handler._enviar_json(status, res)
        return True
    if ruta == "/api/tools/download":
        res = ctrl.descargar_herramienta_bunker(
            str(body.get("herramienta_id") or ""),
            forzar=bool(body.get("forzar", False)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/gtm/configure":
        res = ctrl.configurar_gtm(
            directorio_proyecto=body.get("directorio_proyecto"),
            perfil=body.get("perfil"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/gtm/exec":
        args_cmd = body.get("args") or body.get("comando") or []
        if isinstance(args_cmd, str):
            args_cmd = args_cmd.split()
        res = ctrl.ejecutar_gtm(
            args_comando=[str(a) for a in args_cmd],
            directorio_proyecto=body.get("directorio_proyecto"),
            revoke_after=bool(body.get("revoke_after", False)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/updates/apply":
        res = ctrl.actualizar_llama_server(
            build_tag=body.get("build_tag"),
            sha256_esperado=body.get("sha256_esperado"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/updates/guarida":
        res = ctrl.actualizar_guarida()
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/app/restart":
        tipo = str(body.get("tipo") or "completo").strip().lower()
        res = ctrl.solicitar_reinicio_aplicacion(tipo=tipo)
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/community/share":
        res = ctrl.enviar_contribucion_comunitaria(
            consentimiento=bool(body.get("consentimiento", False)),
            url_colector=body.get("url_colector"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/os/permissions/request":
        res = ctrl.solicitar_accion_so(
            accion=str(body.get("accion") or ""),
            objetivo=str(body.get("objetivo") or ""),
            motivo=str(body.get("motivo") or ""),
            proyecto_id=body.get("proyecto_id"),
            editor=str(body.get("editor") or "vscode"),
            elevado=bool(body.get("elevado", False)),
        )
        handler._enviar_json(HTTPStatus.CREATED, {"solicitud": res})
        return True
    if ruta == "/api/os/permissions/approve":
        res = ctrl.resolver_solicitud_so(
            solicitud_id=str(body.get("solicitud_id") or ""),
            aprobado=bool(body.get("aprobado", False)),
        )
        handler._enviar_json(HTTPStatus.OK, {"solicitud": res})
        return True
    if ruta == "/api/feedback/anonymous":
        from guarida_manager.reporte_fallos import enviar_reporte_anonimo_relay

        estado_bunker = ctrl.obtener_estado_bunker()
        bunker_abierto = not bool(estado_bunker.get("cerrado", True))
        registro = body.get("registro") if isinstance(body.get("registro"), dict) else body
        res = enviar_reporte_anonimo_relay(
            registro=registro,
            bunker_abierto=bunker_abierto,
            url_relay=body.get("url_relay"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    return False
