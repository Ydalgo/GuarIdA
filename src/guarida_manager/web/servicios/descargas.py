# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helpers puros de estado y progreso para la cola de descargas de `web/server.py`."""

from __future__ import annotations

from dataclasses import asdict
import logging
import threading
from typing import Any, Optional

from guarida_manager import menu_actions
from guarida_manager.downloader.compliance import EstadoCumplimiento, RegionNormativa
from guarida_manager.downloader.core import DescargaCanceladaError
from guarida_manager.downloader.models import CatalogoModelos, DescargadorModelos
from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.integracion_gtm import configurar_gtm_automatico

logger = logging.getLogger("guarida.web.descargas")


def calcular_porcentaje_progreso(actual: float, total: float) -> float:
    """Calcula porcentaje acotado en [0, 100] de forma segura ante division por cero."""
    if total <= 0:
        return 0.0
    return round(max(0.0, min(100.0, (float(actual) / float(total)) * 100.0)), 1)


def resumir_cola_descargas(trabajos: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Genera un resumen compacto de estados de la cola de descargas."""
    vals = list(trabajos.values())
    activos = sum(1 for t in vals if t.get("estado") in ("en_cola", "descargando"))
    completados = sum(1 for t in vals if t.get("estado") == "ok")
    errores = sum(1 for t in vals if t.get("estado") == "error")
    cancelados = sum(1 for t in vals if t.get("estado") == "cancelado")
    return {
        "activa": activos > 0,
        "activos": activos,
        "completados": completados,
        "errores": errores,
        "cancelados": cancelados,
        "total": len(vals),
    }


def construir_resumen_progreso_descargas(
    crudos: list[dict[str, Any]],
    lote_inicio: float | None,
    ahora_mono: float,
) -> dict[str, Any]:
    """Calcula el payload de progreso, porcentaje global y ETA de descargas sin estado mutable."""
    trabajos = [
        {
            "modelo_id": t["modelo_id"],
            "nombre": t.get("nombre") or t["modelo_id"],
            "tipo": t.get("tipo") or "modelo",
            "estado": t["estado"],
            "pct": t["pct"],
            "mensaje": t["mensaje"],
            "descargado_mb": round(float(t.get("descargado_mb") or 0.0), 1),
            "tamano_total_mb": round(float(t.get("tamano_total_mb") or 0.0), 1),
            "velocidad_mb_s": round(float(t.get("velocidad_mb_s") or 0.0), 2),
            "eta_segundos": t.get("eta_segundos"),
        }
        for t in crudos
    ]
    resumen_cola = resumir_cola_descargas({str(t["modelo_id"]): t for t in trabajos})
    activas = bool(resumen_cola["activa"])
    actual = next((t for t in trabajos if t["estado"] == "descargando"), None)
    if actual is None:
        actual = next((t for t in trabajos if t["estado"] == "en_cola"), None)

    en_cola = sum(1 for t in trabajos if t["estado"] == "en_cola")
    pendientes = int(resumen_cola["activos"])
    completadas = int(resumen_cola["completados"])
    errores = int(resumen_cola["errores"])
    descargado_total_mb = round(sum(t["descargado_mb"] for t in trabajos), 1)
    total_mb = round(sum(t["tamano_total_mb"] for t in trabajos), 1)

    if total_mb > 0:
        pct_global = calcular_porcentaje_progreso(descargado_total_mb, total_mb)
    elif trabajos:
        pct_global = round(sum(t["pct"] for t in trabajos) / len(trabajos), 1)
    else:
        pct_global = 0.0

    vel_ref = float(actual["velocidad_mb_s"]) if actual else 0.0
    if vel_ref <= 0.01 and lote_inicio is not None and descargado_total_mb > 0:
        elapsed_lote = max(0.0, ahora_mono - float(lote_inicio))
        if elapsed_lote >= 0.3:
            vel_ref = round(descargado_total_mb / elapsed_lote, 2)

    eta_actual_s = actual["eta_segundos"] if actual else None
    if not activas:
        eta_total_s: float | None = 0.0 if trabajos else None
    elif total_mb > descargado_total_mb and vel_ref > 0.01:
        eta_total_s = round((total_mb - descargado_total_mb) / vel_ref, 1)
    else:
        eta_total_s = None

    return {
        "activas": activas,
        "trabajos": trabajos,
        "resumen": {
            "actual": actual,
            "en_cola": en_cola,
            "pendientes": pendientes,
            "completadas": completadas,
            "errores": errores,
            "total_trabajos": len(trabajos),
            "descargado_mb": descargado_total_mb,
            "total_mb": total_mb,
            "pct_global": pct_global,
            "velocidad_mb_s": round(vel_ref, 2),
            "eta_actual_s": eta_actual_s,
            "eta_total_s": eta_total_s,
        },
    }


def descargar_herramienta_bunker_ctrl(ctrl: Any, herramienta_id: str, forzar: bool = False) -> dict[str, Any]:
    """Descarga y despliega una herramienta concreta o todas las faltantes ('all')."""
    hid = str(herramienta_id or "").strip()
    if not hid:
        raise ValueError("Se requiere 'herramienta_id'.")
    if hid in ("llama-server", "all"):
        ctrl._liberar_binarios_llama_en_uso()

    def _make_cb(tool_name: str, disp_name: str):
        ultimo_pct = [-15.0]

        def _cb(msg: str, pct: float) -> None:
            p = round(float(pct or 0.0), 1)
            desc_mb, tot_mb = ctrl._extraer_mb_progreso(msg)
            ctrl._registrar_trabajo_descarga(
                job_id=tool_name,
                nombre=disp_name,
                tipo="herramienta",
                estado="descargando",
                pct=p,
                mensaje=str(msg or ""),
                tamano_total_mb=tot_mb,
                descargado_mb=desc_mb,
            )
            if p - ultimo_pct[0] >= 15.0 or p >= 100.0:
                ultimo_pct[0] = p
                ctrl._consola(f"Herramienta [{tool_name}] {p:.0f}% · {msg}", "DESCARGA")

        return _cb

    if hid == "all":
        ctrl._consola("Comprobando y descargando herramientas del búnker...", "DESCARGA")
        faltantes = [est for est in GestorHerramientasBunker.verificar_todas_herramientas() if not est.instalada]
        for idx, est in enumerate(faltantes):
            ctrl._registrar_trabajo_descarga(
                job_id=est.id,
                nombre=est.nombre,
                tipo="herramienta",
                estado="en_cola",
                pct=0.0,
                mensaje="En cola...",
                reiniciar_si_inactivo=(idx == 0),
            )
        descargadas: list[str] = []
        for est in faltantes:
            ctrl._consola(f"Descargando herramienta '{est.id}'...", "DESCARGA")
            ctrl._registrar_trabajo_descarga(
                job_id=est.id,
                nombre=est.nombre,
                tipo="herramienta",
                estado="descargando",
                pct=0.0,
                mensaje="Conectando...",
            )
            try:
                ruta_t = GestorHerramientasBunker.descargar_y_desplegar(
                    est.id,
                    callback_progreso=_make_cb(est.id, est.nombre),
                    gestor_cache=ctrl.cache,
                )
                if est.id == "github-token-manager":
                    try:
                        configurar_gtm_automatico()
                    except Exception as _exc_ign:
                        logger.debug("Excepcion controlada en web/servicios/descargas.py: %s", _exc_ign)
                ctrl._registrar_trabajo_descarga(
                    job_id=est.id,
                    nombre=est.nombre,
                    tipo="herramienta",
                    estado="ok",
                    pct=100.0,
                    mensaje="Lista en búnker",
                )
                ctrl._consola(f"Herramienta '{est.id}' lista en {ruta_t}", "DESCARGA")
                descargadas.append(est.id)
            except Exception as exc:
                ctrl._registrar_trabajo_descarga(
                    job_id=est.id,
                    nombre=est.nombre,
                    tipo="herramienta",
                    estado="error",
                    pct=0.0,
                    mensaje=str(exc),
                )
                ctrl._consola(f"[DESCARGA] Error descargando herramienta '{est.id}': {exc}", "ERROR")
                if est.es_critica:
                    raise
        return {
            "ok": True,
            "herramienta_id": "all",
            "descargadas": descargadas,
            "herramientas": ctrl.listar_herramientas_bunker(),
        }
    herr_def = GestorHerramientasBunker.HERRAMIENTAS.get(hid)
    disp_h = herr_def.nombre if herr_def else hid
    ctrl._consola(f"Descargando herramienta '{hid}'...", "DESCARGA")
    ctrl._registrar_trabajo_descarga(
        job_id=hid,
        nombre=disp_h,
        tipo="herramienta",
        estado="descargando",
        pct=0.0,
        mensaje="Conectando...",
        reiniciar_si_inactivo=True,
    )
    try:
        ruta = GestorHerramientasBunker.descargar_y_desplegar(
            hid,
            callback_progreso=_make_cb(hid, disp_h),
            gestor_cache=ctrl.cache,
            forzar=forzar,
        )
        ctrl._registrar_trabajo_descarga(
            job_id=hid,
            nombre=disp_h,
            tipo="herramienta",
            estado="ok",
            pct=100.0,
            mensaje="Lista en búnker",
        )
        ctrl._consola(f"Herramienta '{hid}' lista en {ruta}", "DESCARGA")
        if not ctrl.modo_bunker_cerrado:
            try:
                ctrl._ultimas_actualizaciones = ctrl.comprobar_actualizaciones_sistema()
            except Exception:
                ctrl._ultimas_actualizaciones = None
        else:
            ctrl._ultimas_actualizaciones = None
        return {
            "ok": True,
            "herramienta_id": hid,
            "ruta_local": str(ruta),
            "herramientas": ctrl.listar_herramientas_bunker(),
        }
    except Exception as exc:
        ctrl._registrar_trabajo_descarga(
            job_id=hid,
            nombre=disp_h,
            tipo="herramienta",
            estado="error",
            pct=0.0,
            mensaje=str(exc),
        )
        ctrl._consola(f"[DESCARGA] Error descargando herramienta '{hid}': {exc}", "ERROR")
        raise


def ejecutar_descarga_modelo_sync_ctrl(ctrl: Any, modelo_id: str) -> dict[str, Any]:
    loc_cfg = ctrl.obtener_config_idioma_normativa()
    reg_s = loc_cfg["region_normativa"]
    if reg_s == "GLOBAL":
        region_enum = RegionNormativa.GLOBAL
    elif reg_s == "UK":
        region_enum = RegionNormativa.UK
    else:
        region_enum = RegionNormativa.ES_EU
    ultimo_pct_log = [-10.0]
    mod_def = CatalogoModelos.obtener_modelo(modelo_id)
    nombre_mod = mod_def.nombre_legible if mod_def else modelo_id

    with ctrl._lock_descargas:
        if modelo_id in ctrl._descargas_en_ejecucion:
            ctrl._consola(
                f"Descarga de '{modelo_id}' ya está en curso; omitiendo duplicado.",
                "DESCARGA",
            )
            return {"ok": True, "modelo_id": modelo_id, "duplicada": True}
        ctrl._descargas_en_ejecucion.add(modelo_id)

    def _cb(msg: str, pct: float) -> None:
        p = round(float(pct or 0.0), 1)
        desc_mb, tot_mb = ctrl._extraer_mb_progreso(msg)
        ctrl._registrar_trabajo_descarga(
            job_id=modelo_id,
            nombre=nombre_mod,
            tipo="modelo",
            estado="descargando",
            pct=p,
            mensaje=str(msg or ""),
            tamano_total_mb=tot_mb,
            descargado_mb=desc_mb,
        )
        if p - ultimo_pct_log[0] >= 10.0 or p >= 100.0:
            ultimo_pct_log[0] = p
            ctrl._consola(f"Descarga [{modelo_id}] {p:.0f}% · {msg}", "DESCARGA")

    cancelado_antes = False
    with ctrl._lock_descargas:
        if modelo_id in ctrl._descargas_canceladas:
            ctrl._descargas_canceladas.discard(modelo_id)
            ctrl._descargas_en_ejecucion.discard(modelo_id)
            cancelado_antes = True
    if cancelado_antes:
        ctrl._registrar_trabajo_descarga(
            job_id=modelo_id,
            nombre=nombre_mod,
            tipo="modelo",
            estado="cancelado",
            pct=0.0,
            mensaje="Cancelado por el usuario",
        )
        return {"ok": False, "cancelado": True, "modelo_id": modelo_id}

    ctrl._consola(f"Iniciando descarga de '{modelo_id}' ({region_enum.value})...", "DESCARGA")
    ctrl._registrar_trabajo_descarga(
        job_id=modelo_id,
        nombre=nombre_mod,
        tipo="modelo",
        estado="descargando",
        pct=0.0,
        mensaje="Conectando...",
        reiniciar_si_inactivo=True,
    )
    try:
        dm = DescargadorModelos(gestor_cache=ctrl.cache)
        cancel_fn = lambda: modelo_id in ctrl._descargas_canceladas
        try:
            ruta = dm.descargar_modelo(
                modelo_id,
                region=region_enum,
                callback_progreso=_cb,
                permitir_inseguro=False,
                debe_cancelar=cancel_fn,
            )
        except TypeError:
            ruta = dm.descargar_modelo(
                modelo_id,
                region=region_enum,
                callback_progreso=_cb,
                permitir_inseguro=False,
            )
        ctrl._consola(f"Calculando parámetros óptimos para '{modelo_id}'...", "TESTS")
        reg = menu_actions.afinar_modelo_automatico(
            ctrl.cache, modelo_id, ruta_local=ruta, forzar=False
        )
        ctrl._invalidar_caches_modelos()
        ctrl._registrar_trabajo_descarga(
            job_id=modelo_id,
            nombre=nombre_mod,
            tipo="modelo",
            estado="ok",
            pct=100.0,
            mensaje="Completado en disco",
        )
        ctrl._consola(f"Modelo '{modelo_id}' descargado y listo en {ruta}", "DESCARGA")
        return {
            "ok": True,
            "modelo_id": modelo_id,
            "ruta_local": str(ruta),
            "afinamiento": asdict(reg),
        }
    except DescargaCanceladaError as exc:
        ctrl._registrar_trabajo_descarga(
            job_id=modelo_id,
            nombre=nombre_mod,
            tipo="modelo",
            estado="cancelado",
            pct=0.0,
            mensaje="Cancelado por el usuario",
        )
        ctrl._consola(f"Descarga cancelada por el usuario: '{modelo_id}'", "DESCARGA")
        return {"ok": False, "cancelado": True, "modelo_id": modelo_id, "mensaje": str(exc)}
    except Exception as exc:
        ctrl._registrar_trabajo_descarga(
            job_id=modelo_id,
            nombre=nombre_mod,
            tipo="modelo",
            estado="error",
            pct=0.0,
            mensaje=str(exc),
        )
        ctrl._consola(f"[DESCARGA] Error descargando '{modelo_id}': {exc}", "ERROR")
        raise
    finally:
        with ctrl._lock_descargas:
            ctrl._descargas_en_ejecucion.discard(modelo_id)
            ctrl._descargas_canceladas.discard(modelo_id)


def _modelos_en_cola_o_descarga(ctrl: Any) -> set[str]:
    with ctrl._lock_descargas:
        return {
            mid
            for mid, job in ctrl._descargas_activas.items()
            if job.get("estado") in ("descargando", "en_cola")
        } | set(ctrl._descargas_en_ejecucion)


def _ejecutar_lote_modelos_descarga(
    ctrl: Any,
    modelos_ids: list[str],
    en_segundo_plano: bool,
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    def _lote() -> list[str]:
        ok_ids: list[str] = []
        try:
            with ctrl.autorizar_accion_bunker(
                f"descargar lote de {len(modelos_ids)} modelo(s)",
                autorizado_explicito=True,
            ):
                for mid in modelos_ids:
                    try:
                        ctrl._ejecutar_descarga_modelo_sync(mid)
                        ok_ids.append(mid)
                    except Exception as exc_item:
                        ctrl._consola(f"[DESCARGA] Fallo en lote al descargar '{mid}': {exc_item}", "ERROR")
        except Exception as exc_lote:
            for mid in modelos_ids:
                if mid not in ok_ids:
                    ctrl._registrar_trabajo_descarga(
                        job_id=mid,
                        nombre=mid,
                        tipo="modelo",
                        estado="error",
                        pct=0.0,
                        mensaje=str(exc_lote),
                    )
            ctrl._consola(f"[DESCARGA] Error en lote de descargas: {exc_lote}", "ERROR")
        return ok_ids

    base = {"ok": True, **(extra or {})}
    if en_segundo_plano:
        for idx, mid in enumerate(modelos_ids):
            mod_def = CatalogoModelos.obtener_modelo(mid)
            ctrl._registrar_trabajo_descarga(
                job_id=mid,
                nombre=mod_def.nombre_legible if mod_def else mid,
                tipo="modelo",
                estado="en_cola",
                pct=0.0,
                mensaje="En cola...",
                reiniciar_si_inactivo=(idx == 0),
            )
        threading.Thread(target=_lote, daemon=True).start()
        return {**base, "iniciado": True, "modelos": modelos_ids}
    descargados = _lote()
    return {**base, "iniciado": False, "modelos": descargados}


def descargar_embeddings_conformes_ctrl(ctrl: Any, en_segundo_plano: bool = False) -> dict[str, Any]:
    """Descarga todos los modelos de embeddings conformes con la normativa de la región activa."""
    loc_cfg = ctrl.obtener_config_idioma_normativa()
    region_str = loc_cfg["region_normativa"]
    conformes = [
        mod.id
        for mod in list(CatalogoModelos.MODELOS.values())
        if mod.categoria == "embedding"
        and ctrl._evaluar_cumplimiento_modelo(mod, region_str)["estado"] == EstadoCumplimiento.CONFORME.value
    ]
    if en_segundo_plano:
        ya_activos = _modelos_en_cola_o_descarga(ctrl)
        conformes = [mid for mid in conformes if mid not in ya_activos]
        if not conformes:
            return {"ok": True, "iniciado": False, "region": region_str, "modelos": []}
        ctrl._consola(
            f"Encolando {len(conformes)} embedding(s) conformes ({region_str}): {', '.join(conformes)}",
            "DESCARGA",
        )
    return _ejecutar_lote_modelos_descarga(
        ctrl, conformes, en_segundo_plano=en_segundo_plano, extra={"region": region_str}
    )


def descargar_modelos_seleccionados_ctrl(
    ctrl: Any,
    modelos_ids: Optional[list[str]] = None,
    en_segundo_plano: bool = False,
) -> dict[str, Any]:
    """Descarga únicamente los modelos seleccionados que aún no están en disco."""
    if modelos_ids is not None:
        objetivo = [str(m) for m in modelos_ids if str(m) in CatalogoModelos.MODELOS]
    else:
        af = ctrl.obtener_ajuste_fino()
        objetivo = [
            str(m)
            for m in (af.get("modelos_preseleccionados") or [])
            if str(m) in CatalogoModelos.MODELOS
        ]

    locales_ids = {m["id"] for m in menu_actions.obtener_modelos_locales(ctrl.cache)}
    ya_activos = _modelos_en_cola_o_descarga(ctrl)
    pendientes = [
        mid
        for mid in dict.fromkeys(objetivo)
        if mid not in locales_ids and mid not in ya_activos
    ]

    if not pendientes:
        ctrl._consola("Todos los modelos seleccionados ya están en disco.", "DESCARGA")
        return {
            "ok": True,
            "iniciado": False,
            "modelos": [],
            "omitidos_en_disco": [mid for mid in dict.fromkeys(objetivo) if mid in locales_ids],
            "mensaje": "Todos los modelos seleccionados ya están en disco.",
        }

    ctrl._consola(
        f"Encolando {len(pendientes)} modelo(s) seleccionado(s) para descarga: {', '.join(pendientes)}",
        "DESCARGA",
    )
    return _ejecutar_lote_modelos_descarga(ctrl, pendientes, en_segundo_plano=en_segundo_plano)


def registrar_trabajo_descarga_ctrl(
    ctrl: Any,
    job_id: str,
    nombre: str,
    tipo: str,
    estado: str,
    pct: float,
    mensaje: str,
    tamano_total_mb: Optional[float] = None,
    descargado_mb: Optional[float] = None,
    reiniciar_si_inactivo: bool = False,
) -> None:
    """Registra o actualiza el estado y ETA de un trabajo en la cola de descargas."""
    import time

    ahora = time.monotonic()
    with ctrl._lock_descargas:
        if reiniciar_si_inactivo:
            hay_activos = any(
                t.get("estado") in ("descargando", "en_cola")
                for t in ctrl._descargas_activas.values()
            )
            if not hay_activos:
                ctrl._descargas_activas.clear()
                ctrl._lote_descarga_inicio_ts = ahora

        if ctrl._lote_descarga_inicio_ts is None:
            ctrl._lote_descarga_inicio_ts = ahora

        prev = ctrl._descargas_activas.get(job_id)
        if prev:
            orden = prev.get("orden", 0)
            iniciado_ts = prev.get("iniciado_ts")
        else:
            ctrl._orden_descarga += 1
            orden = ctrl._orden_descarga
            iniciado_ts = None

        if estado == "descargando" and iniciado_ts is None:
            iniciado_ts = ahora
        elif estado == "descargando" and prev and prev.get("estado") == "en_cola":
            iniciado_ts = ahora

        total_mb = float(tamano_total_mb or 0.0)
        if total_mb <= 0.0 and prev:
            total_mb = float(prev.get("tamano_total_mb") or 0.0)
        if total_mb <= 0.0 and tipo == "modelo":
            mod_def = CatalogoModelos.obtener_modelo(job_id)
            if mod_def and mod_def.tamano_gb > 0:
                total_mb = round(float(mod_def.tamano_gb) * 1024.0, 1)

        pct_limpio = round(max(0.0, min(100.0, float(pct or 0.0))), 1)
        if estado == "ok":
            pct_limpio = 100.0
            desc_mb = round(total_mb, 1) if total_mb > 0 else float(prev.get("descargado_mb") or 0.0 if prev else 0.0)
        elif descargado_mb is not None:
            desc_mb = round(float(descargado_mb), 1)
        elif total_mb > 0 and pct_limpio > 0:
            desc_mb = round(total_mb * (pct_limpio / 100.0), 1)
        else:
            desc_mb = float(prev.get("descargado_mb") or 0.0) if prev else 0.0

        vel_mb_s = float(prev.get("velocidad_mb_s") or 0.0) if prev else 0.0
        if estado == "descargando" and iniciado_ts is not None and desc_mb > 0:
            elapsed = max(0.0, ahora - float(iniciado_ts))
            if elapsed >= 0.3:
                vel_mb_s = round(desc_mb / elapsed, 2)

        eta_s: Optional[float] = None
        if estado == "ok":
            eta_s = 0.0
        elif estado == "descargando" and total_mb > desc_mb and vel_mb_s > 0.01:
            eta_s = round((total_mb - desc_mb) / vel_mb_s, 1)

        ctrl._descargas_activas[job_id] = {
            "modelo_id": job_id,
            "nombre": nombre or job_id,
            "tipo": tipo,
            "estado": estado,
            "pct": pct_limpio,
            "mensaje": str(mensaje or ""),
            "descargado_mb": desc_mb,
            "tamano_total_mb": round(total_mb, 1),
            "velocidad_mb_s": vel_mb_s,
            "eta_segundos": eta_s,
            "orden": orden,
            "iniciado_ts": iniciado_ts,
        }


def actualizar_llama_server_ctrl(
    ctrl: Any,
    build_tag: Optional[str] = None,
    sha256_esperado: Optional[str] = None,
) -> dict[str, Any]:
    """Actualiza el binario de llama-server a la ultima release verificada o a un tag concreto."""
    from guarida_manager.downloader.binaries import GestorBinariosLlama

    if ctrl.modo_bunker_cerrado:
        raise ValueError(
            "El Modo Búnker está cerrado (100% offline). Ábrelo temporalmente desde la barra superior o Fase 7 para actualizar llama-server."
        )
    tag = str(build_tag or "").strip()
    sha = sha256_esperado
    if not tag:
        comp = ctrl.comprobar_actualizaciones_sistema()
        llama_info = next(
            (h for h in (comp.get("herramientas") or []) if h.get("herramienta") == "llama-server"),
            None,
        )
        if not llama_info or not llama_info.get("version_remota"):
            raise ValueError("No se pudo obtener la ultima version remota de llama-server.")
        tag = str(llama_info["version_remota"])
        sha = sha or llama_info.get("sha256_remoto")
    modelo_previo = ctrl._liberar_binarios_llama_en_uso()
    try:
        res = GestorBinariosLlama.actualizar_con_validacion_y_rollback(
            build_tag=tag,
            sha256_esperado=sha,
            gestor_cache=ctrl.cache,
            callback_progreso=lambda msg, pct: ctrl._consola(f"[{pct:.0f}%] {msg}", "SISTEMA"),
        )
    finally:
        if modelo_previo:
            try:
                ctrl.iniciar_motor(modelo_previo)
            except Exception as exc_rec:
                ctrl._consola(
                    f"Aviso: no se pudo reiniciar automáticamente '{modelo_previo}' tras actualizar: {exc_rec}",
                    "SISTEMA",
                )
    if res.get("promovida"):
        ctrl._consola(
            f"llama-server actualizado a '{res.get('version_nueva')}' "
            f"(flags nuevos: {len(res.get('flags_nuevos') or [])}, "
            f"reafinamiento: {'recomendado' if res.get('requiere_reafinamiento') else 'no requerido'})",
            "SISTEMA",
        )
        try:
            ctrl.comprobar_actualizaciones_sistema()
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en descargas.py: %s", _exc_ign)
    else:
        ctrl._consola(
            f"Actualizacion de llama-server revertida (rollback={res.get('rollback_ejecutado')}): "
            f"{res.get('motivo_rollback')}",
            "ERROR",
        )
    return res


def comprobar_actualizaciones_sistema_ctrl(
    ctrl: Any,
    fetch_json: Optional[Any] = None,
) -> dict[str, Any]:
    """Comprueba actualizaciones online de llama-server y herramientas instaladas."""
    from guarida_manager.downloader.self_updater import GestorActualizacionGuarida

    if ctrl.modo_bunker_cerrado and fetch_json is None:
        return {
            "herramientas": [],
            "comprobado": False,
            "motivo": "bunker_cerrado",
            "hay_actualizacion": False,
        }
    res = GestorHerramientasBunker.comprobar_actualizaciones_herramientas(
        timeout_s=4.0,
        fetch_json=fetch_json,
    )
    res_guarida = GestorActualizacionGuarida.comprobar_actualizacion(
        timeout_s=4.0,
        fetch_json=fetch_json,
    )
    res["guarida"] = res_guarida
    if res_guarida.get("hay_actualizacion"):
        res["hay_actualizacion"] = True
        ctrl._consola(
            f"Actualizacion disponible para GuarIdA: "
            f"{res_guarida.get('version_actual')} -> {res_guarida.get('version_remota')} "
            f"({len(res_guarida.get('archivos_cambiados') or [])} archivo(s) nuevos/modificados)",
            "SISTEMA",
        )
    ctrl._ultimas_actualizaciones = res
    try:
        ctrl.cache.guardar_preferencia("ultimas_actualizaciones_sistema", res)
    except Exception as _exc_ign:
        logger.debug("Excepcion controlada en descargas.py: %s", _exc_ign)
    for h in res.get("herramientas") or []:
        if h.get("hay_actualizacion"):
            ctrl._consola(
                f"Actualizacion disponible para '{h['herramienta']}': "
                f"{h.get('version_actual')} -> {h.get('version_remota')} ({h.get('url_release')})",
                "SISTEMA",
            )
    novedades = res.get("novedades_tecnologicas") or []
    if novedades:
        resumen_rad = ", ".join(f"{n['nombre']} ({n['idea_ref']})" for n in novedades[:4])
        ctrl._consola(
            f"Radar tecnologico online ({len(novedades)}): {resumen_rad}.",
            "SISTEMA",
        )
    return res
