# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helpers de calibracion y evaluacion extraidos de `web/server.py`."""

from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import queue
import threading
import logging
import time
import uuid
from guarida_manager import menu_actions
from guarida_manager.engine.server import es_error_vulkan_device_lost
from typing import Any, Callable, Iterator, Optional

from guarida_manager.comun.metricas import (
    TEMPERATURAS_AUTO_DEEP,
    TEMPERATURAS_AUTO_QUICK,
    TEMPERATURAS_AUTO_STANDARD,
    TEMPERATURAS_CREATIVAS_DEEP,
    TEMPERATURAS_CREATIVAS_QUICK,
    TEMPERATURAS_CREATIVAS_STANDARD,
)
from guarida_manager.comun.constantes import PREF_PREFIJO_CAM_FICHA, PREF_PREFIJO_ESP_RESUMEN
from guarida_manager.downloader.models import CatalogoModelos
from guarida_manager.downloader.tools import GestorHerramientasBunker

logger = logging.getLogger("guarida.web.calibracion")


_LOCK_COLA_FALLBACK = threading.Lock()
_LOCAL_LOCK_CAL = threading.local()


def tiene_lock_calibracion_actual(ctrl: Any) -> bool:
    """Indica si el hilo actual ya posee el lock de ejecución de calibración para `ctrl`."""
    activos = getattr(_LOCAL_LOCK_CAL, "ctrls", None)
    return bool(activos and id(ctrl) in activos)


@contextmanager
def adquirir_lock_calibracion(ctrl: Any) -> Iterator[None]:
    """Adquiere el lock de ejecución de calibración de forma reentrante por hilo (Lock o RLock)."""
    activos = getattr(_LOCAL_LOCK_CAL, "ctrls", None)
    if activos is None:
        activos = set()
        _LOCAL_LOCK_CAL.ctrls = activos
    cid = id(ctrl)
    if cid in activos:
        yield
        return
    lock = getattr(ctrl, "_lock_ejecucion_calibracion", None)
    if lock is None:
        activos.add(cid)
        try:
            yield
        finally:
            activos.discard(cid)
        return
    with lock:
        activos.add(cid)
        try:
            yield
        finally:
            activos.discard(cid)


def _obtener_cancel_event(ctrl: Any) -> threading.Event:
    ev = getattr(ctrl, "_calibracion_cancel_event", None)
    if ev is None:
        ev = threading.Event()
        ctrl._calibracion_cancel_event = ev
    return ev


def _limpiar_cancelacion(ctrl: Any) -> None:
    _obtener_cancel_event(ctrl).clear()


def _cancelacion_solicitada(ctrl: Any) -> bool:
    return _obtener_cancel_event(ctrl).is_set()


def _esta_trabajo_cancelado_individual(ctrl: Any, target_id: str) -> bool:
    lock_cal = getattr(ctrl, "_lock_calibracion", None) or _LOCK_COLA_FALLBACK
    with lock_cal:
        trabajos = getattr(ctrl, "_calibracion_trabajos", None) or {}
        job = trabajos.get(target_id)
        if not isinstance(job, dict):
            return False
        return job.get("estado") == "error" and "cancelado" in str(job.get("error") or "").lower()


def _worker_cola_calibracion(ctrl: Any, cola: "queue.Queue[tuple[str, str, int, Callable[[], Any]]]") -> None:
    """Worker FIFO único: ejecuta una sola tarea pesada de afinamiento/evaluación a la vez."""
    lock_cal = getattr(ctrl, "_lock_calibracion", None) or _LOCK_COLA_FALLBACK
    while True:
        target_id, nombre_trabajo, gen_encolado, fn = cola.get()
        try:
            with lock_cal:
                cancel_gen = int(getattr(ctrl, "_calibracion_cancel_generacion", 0) or 0)
            if (
                gen_encolado < cancel_gen
                or _cancelacion_solicitada(ctrl)
                or _esta_trabajo_cancelado_individual(ctrl, target_id)
            ):
                logger.info(
                    "Trabajo en cola omitido por cancelación: %s (%s)",
                    target_id,
                    nombre_trabajo,
                )
                continue
            fn()
        except Exception as exc:
            logger.exception(
                "Error no capturado en worker FIFO de calibración (%s · %s): %s",
                target_id,
                nombre_trabajo,
                exc,
            )
            if hasattr(ctrl, "_actualizar_progreso_calibracion"):
                try:
                    ctrl._actualizar_progreso_calibracion(
                        modelo_id=target_id,
                        nombre=nombre_trabajo,
                        estado="error",
                        paso=1,
                        total_pasos=1,
                        paso_texto=f"Error en {nombre_trabajo}",
                        error=str(exc),
                    )
                except Exception as exc_prog:
                    logger.debug("No se pudo actualizar progreso tras fallo FIFO: %s", exc_prog)
            if hasattr(ctrl, "_consola"):
                ctrl._consola(f"[{target_id}] Error en {nombre_trabajo}: {exc}", "ERROR")
        finally:
            with lock_cal:
                pend = int(getattr(ctrl, "_calibracion_pendientes_fifo", 1) or 1)
                ctrl._calibracion_pendientes_fifo = max(0, pend - 1)
                if ctrl._calibracion_pendientes_fifo == 0 and cola.empty():
                    _limpiar_cancelacion(ctrl)
            cola.task_done()


def encolar_trabajo_calibracion(
    ctrl: Any,
    target_id: str,
    fn: Callable[[], Any],
    *,
    nombre_trabajo: str = "",
) -> None:
    """Encola una tarea de barrido/calibración/evaluación en el worker FIFO serializado."""
    lock_cal = getattr(ctrl, "_lock_calibracion", None) or _LOCK_COLA_FALLBACK
    with lock_cal:
        cola = getattr(ctrl, "_cola_calibracion", None)
        if cola is None:
            cola = queue.Queue()
            ctrl._cola_calibracion = cola
            ctrl._calibracion_pendientes_fifo = 0
            ctrl._calibracion_cancel_generacion = int(getattr(ctrl, "_calibracion_cancel_generacion", 0) or 0)
            hilo = threading.Thread(
                target=_worker_cola_calibracion,
                args=(ctrl, cola),
                name="guarida-calibracion-fifo",
                daemon=True,
            )
            ctrl._hilo_cola_calibracion = hilo
            hilo.start()
        pend = int(getattr(ctrl, "_calibracion_pendientes_fifo", 0) or 0)
        if pend <= 0 and cola.empty():
            _limpiar_cancelacion(ctrl)
        cancel_gen = int(getattr(ctrl, "_calibracion_cancel_generacion", 0) or 0)
        ctrl._calibracion_pendientes_fifo = pend + 1
        cola.put((str(target_id), str(nombre_trabajo or target_id), cancel_gen, fn))


def cancelar_calibracion_ctrl(ctrl: Any, modelo_id: Optional[str] = None) -> dict[str, Any]:
    """Solicita la detencion cooperativa global o la cancelacion individual de una tarea en cola."""
    target = str(modelo_id or "").strip() or None
    ev = _obtener_cancel_event(ctrl)
    cancelados: list[str] = []
    detuvo_activa = False
    hora_str = time.strftime("%H:%M:%S")
    with ctrl._lock_calibracion:
        for mid, job in list(ctrl._calibracion_trabajos.items()):
            if target and mid != target:
                continue
            estado_job = job.get("estado")
            if estado_job in ("probando", "en_cola"):
                if estado_job == "probando":
                    detuvo_activa = True
                job["estado"] = "error"
                job["error"] = "Cancelado por el usuario"
                job["paso_texto"] = "Cancelado por el usuario"
                ctrl._auto_contexto.pop(mid, None)
                cancelados.append(mid)
        if target is None:
            ctrl._calibracion_cancel_generacion = int(getattr(ctrl, "_calibracion_cancel_generacion", 0) or 0) + 1
        if target is None or detuvo_activa:
            ev.set()
        if cancelados:
            ctrl._calibracion_eventos.append(
                f"[{hora_str}] Cancelacion individual solicitada ({', '.join(cancelados)})."
                if target and not detuvo_activa
                else f"[{hora_str}] Detencion solicitada por el usuario ({', '.join(cancelados)})."
            )
    if cancelados:
        ctrl._consola(
            f"Cancelación solicitada para calibración/evaluación: {', '.join(cancelados)}",
            "TESTS",
        )
    return {"ok": True, "cancelados": cancelados, "detencion_activa": bool(target is None or detuvo_activa)}


def resolver_plan_especialidades(
    capa: Optional[str] = "quick",
    temperaturas: Optional[list[float]] = None,
    modo: str = "auto",
) -> tuple[str, list[float]]:
    """Normaliza nivel ('quick'|'standard'|'deep', o alias 'rapida'|'profunda') y temperaturas.

    - `modo="auto"` (26 especialidades): quick=[0.1, 0.7], standard=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
      deep=[0.0..1.0 paso 0.1].
    - `modo="creativas"` (10 creativas/humanas): quick=[0.7], standard=[0.4, 0.6, 0.8, 1.0],
      deep=[0.5, 0.6, 0.7, 0.8, 0.9, 1.0].
    """
    raw = str(capa or "quick").strip().lower()
    es_creativas = str(modo or "auto").strip().lower() in ("creativas", "creativo", "creative")
    if raw in ("deep", "profunda", "profundo", "exhaustivo"):
        capa_norm = "profunda"
        temps_def = list(TEMPERATURAS_CREATIVAS_DEEP if es_creativas else TEMPERATURAS_AUTO_DEEP)
    elif raw in ("standard", "estandar"):
        capa_norm = "standard"
        temps_def = list(TEMPERATURAS_CREATIVAS_STANDARD if es_creativas else TEMPERATURAS_AUTO_STANDARD)
    else:
        capa_norm = "rapida"
        temps_def = list(TEMPERATURAS_CREATIVAS_QUICK if es_creativas else TEMPERATURAS_AUTO_QUICK)
    if temperaturas:
        return capa_norm, [round(float(t), 2) for t in temperaturas]
    return capa_norm, temps_def


def obtener_config_hw_optima(cache: Any, modelo_id: str, hash_hardware: str) -> dict[str, Any]:
    """Lee la configuracion hardware ganadora usando el repositorio SQL comun."""
    from guarida_manager.comun.repositorio_sql import leer_config_hw_optima

    opt_row = leer_config_hw_optima(cache, modelo_id, hash_hardware)
    return {
        "hash_hardware": hash_hardware,
        "ngl": (opt_row or {}).get("n_gpu_layers"),
        "ctx_size": (opt_row or {}).get("ctx_size"),
        "batch_size": (opt_row or {}).get("batch_size"),
        "kv_cache_tipo": (opt_row or {}).get("kv_cache_tipo"),
        "tok_s_barrido": (opt_row or {}).get("tok_s_medido"),
    }


def construir_resumen_progreso_calibracion(
    crudos: list[dict[str, Any]],
    lote_inicio: Optional[float],
    lote_inicio_hora: Optional[str],
    lote_pausa_base_s: float,
    dur_ok: list[float],
    eventos_cal: list[Any],
    historial_cal: list[Any],
    ahora: float,
    estado_pausa: dict[str, Any],
    pausa_total_ahora: float,
    estimar_duracion_fn: Callable[[str, str, float], Optional[float]],
) -> tuple[bool, dict[str, Any]]:
    """Calcula el payload de progreso, porcentaje global y ETA de calibracion sin estado mutable."""
    trabajos = [
        {
            "modelo_id": t["modelo_id"],
            "nombre": t.get("nombre") or t["modelo_id"],
            "estado": t["estado"],
            "paso": t["paso"],
            "total_pasos": t["total_pasos"],
            "etapa_actual": t.get("etapa_actual"),
            "total_etapas": t.get("total_etapas"),
            "etapa_nombre": t.get("etapa_nombre"),
            "pct": t["pct"],
            "paso_texto": t["paso_texto"],
            "precision_pct": t.get("precision_pct"),
            "score_general": t.get("score_general"),
            "tg_mediana": t.get("tg_mediana"),
            "error": t.get("error"),
        }
        for t in crudos
    ]
    activa = any(t["estado"] in ("probando", "en_cola") for t in trabajos)
    actual_raw = next((t for t in crudos if t["estado"] == "probando"), None)
    if actual_raw is None:
        actual_raw = next((t for t in crudos if t["estado"] == "en_cola"), None)

    en_cola = sum(1 for t in trabajos if t["estado"] == "en_cola")
    pendientes = sum(1 for t in trabajos if t["estado"] in ("probando", "en_cola"))
    completados = sum(1 for t in trabajos if t["estado"] == "ok")
    errores = sum(1 for t in trabajos if t["estado"] == "error")
    total_modelos = len(trabajos)

    pasos_totales = 0.0
    pasos_hechos = 0.0
    for t, t_raw in zip(trabajos, crudos):
        tot_et = int(t.get("total_etapas") or 0)
        if tot_et > 1:
            pasos_totales += float(tot_et)
            if t["estado"] in ("ok", "error"):
                pasos_hechos += float(tot_et)
            elif t["estado"] == "probando":
                et_act = max(1, int(t.get("etapa_actual") or 1))
                tot_sub = max(1, int(t["total_pasos"]))
                sub_base = max(0.0, float(t["paso"] - 1)) / tot_sub
                ini_t = t_raw.get("iniciado_ts")
                elapsed_t = max(0.0, ahora - float(ini_t)) if ini_t else 0.0
                frac_intra = (
                    min(0.85 / tot_sub, (elapsed_t / 600.0) * (1.0 / tot_sub))
                    if elapsed_t >= 1.0
                    else 0.0
                )
                pasos_hechos += min(float(tot_et) - 0.05, float(et_act - 1) + sub_base + frac_intra)
        else:
            tot_t = max(1, t["total_pasos"])
            pasos_totales += float(tot_t)
            if t["estado"] in ("ok", "error"):
                pasos_hechos += float(tot_t)
            elif t["estado"] == "probando":
                hechos_base = max(0, t["paso"] - 1)
                ini_t = t_raw.get("iniciado_ts")
                elapsed_t = max(0.0, ahora - float(ini_t)) if ini_t else 0.0
                dur_paso_est = (
                    (sum(dur_ok) / len(dur_ok) / tot_t)
                    if dur_ok
                    else (180.0 if "Auto" in t["nombre"] else 90.0)
                )
                frac_intra = min(0.85, elapsed_t / max(30.0, dur_paso_est)) if elapsed_t >= 1.0 else 0.0
                pasos_hechos += min(float(tot_t) - 0.05, hechos_base + frac_intra)
    pct_global = round(min(100.0, (pasos_hechos / pasos_totales) * 100.0), 1) if pasos_totales > 0 else 0.0

    def _estimacion_base_trabajo(trab: Optional[dict[str, Any]]) -> float:
        nom_t = str((trab or {}).get("nombre") or "").lower()
        mid_t = str((trab or {}).get("modelo_id") or "")
        tipo_p = (
            "auto_v2"
            if "auto v2" in nom_t
            else (
                "auto_3_en_1"
                if "auto 3-en-1" in nom_t
                else ("barrido" if ("barrido" in nom_t or "sweep" in nom_t) else ("cam" if "cam" in nom_t else "precision"))
            )
        )
        try:
            mod_def = CatalogoModelos.obtener_modelo(mid_t) if mid_t else None
            tam_gb = float(mod_def.tamano_gb) if mod_def else 0.0
            est_hist = estimar_duracion_fn(tipo_p, mid_t, tam_gb)
            if est_hist is not None and est_hist > 0:
                return float(est_hist)
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en web/servicios/calibracion.py: %s", _exc_ign)
        if dur_ok:
            return sum(dur_ok) / len(dur_ok)
        if "auto v2" in nom_t or "auto 3-en-1" in nom_t:
            return 900.0
        if "barrido" in nom_t or "sweep" in nom_t:
            return 600.0
        return 120.0

    lote_pausa_s = round(max(0.0, pausa_total_ahora - lote_pausa_base_s), 1) if lote_inicio else 0.0
    dur_media_modelo = _estimacion_base_trabajo(actual_raw)
    eta_actual_s: Optional[float] = None
    if actual_raw and actual_raw["estado"] == "probando":
        ini = actual_raw.get("iniciado_ts")
        pausa_job_base = float(actual_raw.get("pausa_termica_base_s") or 0.0)
        pausa_job_s = max(0.0, pausa_total_ahora - pausa_job_base)
        tot_et = int(actual_raw.get("total_etapas") or 0)
        paso_act = max(1, int(actual_raw.get("paso") or 1))
        tot_p = max(1, int(actual_raw.get("total_pasos") or 4))
        elapsed_act = max(0.0, (ahora - float(ini)) - pausa_job_s) if ini else 0.0
        if tot_et > 1:
            pct_act = max(0.0, min(99.5, float(actual_raw.get("pct") or 0.0)))
            if pct_act >= 5.0 and elapsed_act >= 5.0:
                est_total_auto = elapsed_act / (pct_act / 100.0)
                eta_actual_s = round(max(15.0, est_total_auto - elapsed_act), 1)
            else:
                eta_actual_s = round(max(30.0, dur_media_modelo - elapsed_act), 1)
        elif paso_act > 1 and elapsed_act >= 1.0:
            sec_por_paso = elapsed_act / (paso_act - 1)
            eta_actual_s = round(max(5.0, (tot_p - (paso_act - 1)) * sec_por_paso), 1)
        elif elapsed_act >= dur_media_modelo * 0.85:
            eta_actual_s = round(max(30.0, elapsed_act * max(1, tot_p - 1)), 1)
        else:
            eta_actual_s = round(max(15.0, dur_media_modelo - elapsed_act), 1)
    elif actual_raw:
        eta_actual_s = round(dur_media_modelo, 1)

    if not activa:
        eta_total_s: Optional[float] = 0.0 if trabajos else None
    else:
        eta_total_s = round((eta_actual_s or dur_media_modelo) + (en_cola * dur_media_modelo), 1)

    actual_pub = next((t for t in trabajos if t["modelo_id"] == actual_raw["modelo_id"]), None) if actual_raw else None
    transcurrido_s = round(max(0.0, (ahora - float(lote_inicio)) - lote_pausa_s), 1) if lote_inicio else 0.0
    hora_fin_est = (
        time.strftime("%H:%M:%S", time.localtime(time.time() + float(eta_total_s)))
        if activa and eta_total_s is not None
        else None
    )

    payload = {
        "activa": activa,
        "trabajos": trabajos,
        "eventos": eventos_cal,
        "historial": historial_cal,
        "telemetria": None,
        "resumen": {
            "actual": actual_pub,
            "en_cola": en_cola,
            "pendientes": pendientes,
            "completados": completados,
            "errores": errores,
            "total_modelos": total_modelos,
            "pct_global": pct_global,
            "eta_actual_s": eta_actual_s,
            "eta_total_s": eta_total_s,
            "transcurrido_s": transcurrido_s,
            "pausa_termica_activa": bool(estado_pausa.get("activa")),
            "pausa_termica_s": lote_pausa_s,
            "pausa_termica_temp_c": estado_pausa.get("temperatura_c"),
            "inicio_hora": lote_inicio_hora,
            "hora_fin_est": hora_fin_est,
        },
    }
    return activa, payload


def ejecutar_calibracion_precision_modelo(
    ctrl: Any,
    modelo_id: Optional[str] = None,
    nivel: str = "quick",
    modo_evaluacion: str = "auto",
) -> dict[str, Any]:
    """Ejecuta una calibración de precisión (JSON, código AST/clínico y factual) con niveles y dimensiones."""
    target_id = str(modelo_id or ctrl.modelo_activo_id or "").strip()
    if not target_id:
        raise ValueError("No hay ningún modelo activo para calibrar.")

    from guarida_manager.comun.metricas import resolver_nivel_evaluacion

    cfg_nivel = resolver_nivel_evaluacion(nivel)
    nivel_norm = cfg_nivel["nivel"]
    reps = cfg_nivel["reps"]

    mod_def = CatalogoModelos.obtener_modelo(target_id)
    nombre_mod = mod_def.nombre_legible if mod_def else target_id
    ctrl._consola(f"Iniciando tests de precisión para '{target_id}'...", "TESTS")
    ctrl._actualizar_progreso_calibracion(
        modelo_id=target_id,
        nombre=nombre_mod,
        estado="probando",
        paso=1,
        total_pasos=4,
        paso_texto="1/4 Carga: Arrancando motor llama-server...",
        reiniciar_si_inactivo=True,
    )

    try:
        if ctrl.modelo_activo_id != target_id or not ctrl.cliente.esta_disponible():
            ctrl.iniciar_motor(target_id)

        from guarida_manager.tuning.bateria import BateriaEstresLlama
        from guarida_manager.tuning.perfiles import PerfilBateria
        from guarida_manager.tuning.scoring import EvaluadorScoring

        perfil = PerfilBateria(
            nombre=f"calibracion_{nivel_norm}_web",
            descripcion="Calibración multidimensional de precisión (JSON, código AST/clínico y fidelidad factual)",
            repeticiones_min=reps,
            repeticiones_max=reps,
            calentamientos_descartados=0,
            enfriamiento_segundos=0.0,
            timeout_por_peticion_s=45.0,
        )
        bateria = BateriaEstresLlama(cliente=ctrl.cliente, perfil=perfil)
        modo_norm = str(modo_evaluacion or "auto").strip().lower()
        es_clinico = (modo_norm == "clinico") or (
            modo_norm == "auto" and mod_def is not None and mod_def.categoria == "clinico"
        )

        def _ejecutar_bateria_precision() -> list[dict[str, Any]]:
            res_ejec: list[dict[str, Any]] = []
            ctrl._actualizar_progreso_calibracion(
                target_id, nombre_mod, "probando", 2, 4, "2/4 JSON: Formato JSON estructurado..."
            )
            ctrl._consola(f"[{target_id}] Escenario 1/3: Formato JSON estructurado...", "TESTS")
            res_ejec.extend(bateria.ejecutar_escenario_calidad())
            if es_clinico:
                ctrl._actualizar_progreso_calibracion(
                    target_id, nombre_mod, "probando", 3, 4, "3/4 Clínico: Razonamiento clínico y enfoque conductual..."
                )
                ctrl._consola(f"[{target_id}] Escenario 2/3: Razonamiento clinico diferencial...", "TESTS")
                res_ejec.extend(bateria.ejecutar_escenario_razonamiento_clinico())
            else:
                ctrl._actualizar_progreso_calibracion(
                    target_id, nombre_mod, "probando", 3, 4, "3/4 Código AST: Edición y ejecución..."
                )
                ctrl._consola(f"[{target_id}] Escenario 2/3: Edición de código AST...", "TESTS")
                res_ejec.extend(bateria.ejecutar_escenario_edicion_codigo())
            ctrl._actualizar_progreso_calibracion(
                target_id, nombre_mod, "probando", 4, 4, "4/4 Factual: Fidelidad factual, instrucciones y herramientas..."
            )
            ctrl._consola(f"[{target_id}] Escenario 3/3: Fidelidad factual...", "TESTS")
            res_ejec.extend(bateria.ejecutar_escenario_precision_factual())

            if hasattr(bateria, "ejecutar_escenario_instrucciones_razonamiento"):
                res_inst = bateria.ejecutar_escenario_instrucciones_razonamiento()
                if isinstance(res_inst, list):
                    res_ejec.extend(res_inst)
            if hasattr(bateria, "ejecutar_escenario_herramientas"):
                res_tools = bateria.ejecutar_escenario_herramientas()
                if isinstance(res_tools, list):
                    res_ejec.extend(res_tools)
            return res_ejec

        ejecuciones: list[dict[str, Any]] = []
        for intento in range(2):
            try:
                ejecuciones = _ejecutar_bateria_precision()
            except Exception as exc_bat:
                if (
                    intento == 0
                    and es_error_vulkan_device_lost(exc_bat)
                    and ctrl._reiniciar_motor_modo_seguro_cpu(
                        target_id,
                        motivo=f"ErrorDeviceLost en Vulkan para '{target_id}' durante calibración",
                        persistir_cache=True,
                    )
                ):
                    continue
                raise
            if (
                intento == 0
                and any(es_error_vulkan_device_lost(e.get("error", "")) for e in ejecuciones)
                and ctrl._reiniciar_motor_modo_seguro_cpu(
                    target_id,
                    motivo=f"ErrorDeviceLost en Vulkan para '{target_id}' durante calibración",
                    persistir_cache=True,
                )
            ):
                continue
            break

        resumen = EvaluadorScoring.extraer_metricas_resumen(ejecuciones)
        precision_pct = round(float(resumen.get("precision_pct", 0.0)), 1)
        desglose = dict(resumen.get("precision_desglose") or {})

        tg_stats = resumen.get("tg_stats") or {}
        ttft_stats = resumen.get("ttft_stats") or {}
        tg_mediana = float(
            tg_stats.get("mediana")
            or resumen.get("tg_mediana")
            or 0.0
        )
        tg_p95 = float(tg_stats.get("p95") or tg_mediana)
        ttft_ms = float(
            ttft_stats.get("mediana")
            or resumen.get("ttft_ms")
            or 1000.0
        )
        ttft_p95 = float(ttft_stats.get("p95") or ttft_ms)
        tam_mod = float(mod_def.tamano_gb) if mod_def else 0.0
        dims = EvaluadorScoring.calcular_dimensiones_generativas(
            precision_pct=precision_pct,
            tg_mediana=tg_mediana,
            ttft_ms=ttft_ms,
            tamano_gb=tam_mod,
            ttft_p95_ms=ttft_p95,
        )
        score_general = float(dims["score_general"])
        desglose.update({
            "calidad_pct": dims["calidad_pct"],
            "rendimiento_pct": dims["rendimiento_pct"],
            "eficiencia_pct": dims["eficiencia_pct"],
            "umbral_calidad_ok": dims["umbral_calidad_ok"],
            "tg_p50": round(tg_mediana, 2),
            "tg_p95": round(tg_p95, 2),
            "ttft_p50_ms": round(ttft_ms, 1),
            "ttft_p95_ms": round(ttft_p95, 1),
            "nivel_benchmark": nivel_norm,
            "version_benchmark": "2.0",
        })
        desglose_json = json.dumps(desglose, ensure_ascii=False)
    except Exception as exc:
        msg_err = ctrl._traducir_error_modelo(exc)
        ctrl._actualizar_progreso_calibracion(
            target_id,
            nombre_mod,
            "error",
            0,
            4,
            msg_err,
            error=msg_err,
        )
        raise

    hw = ctrl._obtener_hw()
    tg_val = round(tg_mediana, 2)
    necesita_afinado = False
    with ctrl.cache.sesion() as conn:
        cur = conn.execute(
            """
            UPDATE configuraciones_optimas
            SET precision_pct = ?, precision_desglose_json = ?, score_general = ?,
                tok_s_medido = CASE WHEN ? > 0 THEN ? ELSE tok_s_medido END
            WHERE modelo_id = ? AND hash_hardware = ?;
            """,
            (precision_pct, desglose_json, score_general, tg_val, tg_val, target_id, hw.hash_hardware),
        )
        necesita_afinado = cur.rowcount == 0

    if necesita_afinado:
        try:
            menu_actions.afinar_modelo_automatico(ctrl.cache, target_id, forzar=False)
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en web/servicios/calibracion.py: %s", _exc_ign)

    with ctrl.cache.sesion() as conn:
        if necesita_afinado:
            conn.execute(
                """
                UPDATE configuraciones_optimas
                SET precision_pct = ?, precision_desglose_json = ?, score_general = ?,
                    tok_s_medido = CASE WHEN ? > 0 THEN ? ELSE tok_s_medido END
                WHERE modelo_id = ? AND hash_hardware = ?;
                """,
                (precision_pct, desglose_json, score_general, tg_val, tg_val, target_id, hw.hash_hardware),
            )

        # Registrar también en bench_sesiones / bench_configs para que Fase 5 (Informes) tenga datos reales
        try:
            from datetime import datetime, timezone

            ahora_iso = datetime.now(timezone.utc).isoformat()
            ses_id = f"cal_{uuid.uuid4().hex[:8]}"
            cfg_id = f"{ses_id}_cfg"
            conn.execute(
                "INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, ?, ?);",
                (target_id, "local", f"{target_id}.gguf", "", "descargado"),
            )
            conn.execute(
                """
                INSERT INTO bench_sesiones (
                    id, modelo_id, sha256_modelo, hash_hardware, sha256_binario,
                    version_build, hash_perfil_barrido, hash_perfil_bateria,
                    objetivo, estado, inicio, fin
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    ses_id, target_id, "calibracion_web", hw.hash_hardware, "llama-server",
                    "b12823", "web_rapida", "web_rapida",
                    "precision", "completada", ahora_iso, ahora_iso,
                ),
            )
            args_cfg = json.dumps({"n_gpu_layers": 33, "ctx_size": 8192, "kv_cache_tipo": "f16", "spec_type": "ngram-simple"})
            conn.execute(
                """
                INSERT INTO bench_configs (
                    id, sesion_id, hash_config, args_json, etapa, estado,
                    ram_pico_mb, vram_pico_mb, score, precision_pct
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (cfg_id, ses_id, uuid.uuid4().hex[:12], args_cfg, "fase4_precision", "ok", 0.0, 0.0, score_general, precision_pct),
            )
            for ej in ejecuciones:
                conn.execute(
                    """
                    INSERT INTO bench_ejecuciones (
                        config_id, escenario, rep, es_calentamiento,
                        prompt_n, predicted_n, pp_tok_s, tg_tok_s,
                        ttft_ms, latencia_total_ms, exito, calidad_pct,
                        temperatura_c, pausa_termica_s
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        cfg_id,
                        str(ej.get("escenario") or "calidad"),
                        int(ej.get("rep") or 1),
                        int(ej.get("es_calentamiento") or 0),
                        int(ej.get("prompt_n") or 0),
                        int(ej.get("predicted_n") or 0),
                        float(ej.get("pp_tok_s") or 0.0),
                        float(ej.get("tg_tok_s") or 0.0),
                        float(ej.get("ttft_ms") or 0.0),
                        float(ej.get("latencia_total_ms") or 0.0),
                        int(ej.get("exito", 1)),
                        float(ej.get("calidad_pct") or precision_pct),
                        ej.get("temperatura_c"),
                        float(ej.get("pausa_termica_s") or 0.0),
                    ),
                )
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en web/servicios/calibracion.py: %s", _exc_ign)

    ctrl._precision_desglose_cache[target_id] = desglose
    ctrl._catalogo_cache = None
    ctrl._registrar_metrica_global_modelo(
        target_id,
        precision={
            "precision_pct": precision_pct,
            "score_general": score_general,
            "tg_mediana": tg_val,
            "desglose": desglose,
        },
    )
    if hasattr(ctrl.cliente, "borrar_slot"):
        try:
            ctrl.cliente.borrar_slot(0)
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en web/servicios/calibracion.py: %s", _exc_ign)

    ctrl._actualizar_progreso_calibracion(
        modelo_id=target_id,
        nombre=nombre_mod,
        estado="ok",
        paso=4,
        total_pasos=4,
        paso_texto=f"Tests de precisión completados ({precision_pct:.1f}%)",
        precision_pct=precision_pct,
        score_general=score_general,
        tg_mediana=round(tg_mediana, 2),
    )
    ctrl._consola(
        f"Calibración '{target_id}' lista: Precisión {precision_pct:.1f}% · "
        f"Score {score_general:.1f}/100 · Velocidad {tg_mediana:.1f} tok/s",
        "TESTS",
    )
    return {
        "ok": True,
        "modelo_id": target_id,
        "precision_pct": precision_pct,
        "score_general": score_general,
        "desglose": desglose,
        "tg_mediana": round(tg_mediana, 2),
    }


def detectar_tipo_no_llama(
    modelo_id: str,
    categoria: Optional[str] = None,
    filename: Optional[str] = None,
    nombre_legible: Optional[str] = None,
) -> Optional[str]:
    """Detecta modelos ASR, difusion u OCR incompatibles con Auto 4-en-1 de llama-server."""
    cat = str(categoria or "").strip().lower()
    if cat in {"audio", "tts", "asr"}:
        return "asr"
    if cat in {"image", "imagen", "difusion", "diffusion"}:
        return "difusion"
    if cat in {"ocr"}:
        return "ocr"
    blob = " ".join(
        str(x or "").lower() for x in (modelo_id, filename, nombre_legible)
    )
    if any(k in blob for k in ("asr", "parakeet", "whisper", "transcribe", "tts", "kokoro")):
        return "asr"
    if any(k in blob for k in ("realisticvision", "realistic_vision", "realistic-vision", "stable-diffusion", "stable_diffusion", "sdxl", "flux", "hypervae")):
        return "difusion"
    if any(k in blob for k in ("deepseek-ocr", "deepseekocr")):
        return "ocr"
    return None


def ejecutar_auto_completo_modelo_ctrl(
    ctrl: Any,
    modelo_id: str,
    perfil: str = "rapido",
    nivel: str = "quick",
    modo_evaluacion: str = "auto",
    modo_cam: str = "rapido",
    en_segundo_plano: bool = False,
) -> dict[str, Any]:
    """Ejecuta en orden optimo: 1) Barrido llama.cpp -> 2) Tests (y 3) CAM en generativos)."""
    target_id = str(modelo_id or "").strip()
    if not target_id:
        raise ValueError("Se requiere 'modelo_id' para la calibración automática completa.")

    es_embedding = ctrl._es_modelo_embedding(target_id)
    mod_def = CatalogoModelos.obtener_modelo(target_id)
    tipo_no_llama = detectar_tipo_no_llama(
        target_id,
        categoria=getattr(mod_def, "categoria", None),
        filename=getattr(mod_def, "filename", None),
        nombre_legible=getattr(mod_def, "nombre_legible", None),
    )
    if tipo_no_llama:
        etiquetas = {
            "asr": "ASR / Audio",
            "difusion": "Difusión / Imagen",
            "ocr": "OCR especializado",
        }
        raise ValueError(
            f"El modelo '{target_id}' ({etiquetas.get(tipo_no_llama, tipo_no_llama)}) "
            "no es compatible con Auto 4-en-1 de llama-server y debe evaluarse en su propio motor."
        )
    etiqueta_auto = "Auto 2-en-1" if es_embedding else "Auto 4-en-1"
    nombre_mod = f"{etiqueta_auto} · {mod_def.nombre_legible if mod_def else target_id}"

    def _ejecutar_auto() -> dict[str, Any]:
        with ctrl._lock_ejecucion_calibracion:
            return _ejecutar_auto_interno()

    def _ejecutar_auto_interno() -> dict[str, Any]:
        t_inicio_auto = time.monotonic()
        total_etapas = 2 if es_embedding else 4
        try:
            locales_auto = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}
            ruta_auto = (locales_auto.get(target_id) or {}).get("ruta_local")
            es_tensores_auto = ctrl._es_modelo_safetensors(target_id, ruta_auto)
            if es_embedding:
                ctrl._consola(f"[{target_id}] Iniciando Auto completo embedding (1. Barrido -> 2. Tests RAG)...", "TESTS")
            else:
                ctrl._consola(f"[{target_id}] Iniciando Auto completo (1. Barrido -> 2. Tests -> 3. CAM -> 4. 16 Especialidades)...", "TESTS")
            if es_tensores_auto:
                ctrl._consola(
                    f"[{target_id}] Modelo Safetensors nativo detectado: omitiendo barrido llama.cpp.",
                    "TESTS",
                )
                res_sweep = {"ok": True, "omitido_safetensors": True, "tok_s_medido": None}
            else:
                with ctrl._lock_calibracion:
                    ctrl._auto_contexto[target_id] = {
                        "nombre": nombre_mod,
                        "etapa_actual": 1,
                        "total_etapas": total_etapas,
                        "etapa_nombre": f"Fase 1/{total_etapas} · Barrido Hardware",
                    }
                ctrl._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=1,
                    total_pasos=6,
                    paso_texto=f"Fase 1/{total_etapas}: Barrido empírico llama.cpp (ngl, ctx, KV)...",
                    reiniciar_si_inactivo=not en_segundo_plano,
                )
                res_sweep = ctrl.ejecutar_barrido_real_modelo(
                    modelo_id=target_id,
                    perfil=perfil,
                    en_segundo_plano=False,
                )

            if es_embedding:
                with ctrl._lock_calibracion:
                    ctrl._auto_contexto[target_id] = {
                        "nombre": nombre_mod,
                        "etapa_actual": 2,
                        "total_etapas": 2,
                        "etapa_nombre": "Fase 2/2 · Tests de Embedding",
                    }
                ctrl._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=1,
                    total_pasos=3,
                    paso_texto="Fase 2/2: Tests RAG de Embedding (Top-1, Recall@3, MRR)...",
                )
                res_emb = ctrl.calibrar_embedding(modelo_id=target_id, nivel=nivel)
                prec_pct = res_emb.get("precision_pct")
                emb_por_s = res_emb.get("emb_por_s")
                with ctrl._lock_calibracion:
                    ctrl._auto_contexto.pop(target_id, None)
                ctrl._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="ok",
                    paso=2,
                    total_pasos=2,
                    paso_texto="Auto 2-en-1 completado (Barrido + Tests Embedding)",
                    precision_pct=prec_pct,
                    tg_mediana=emb_por_s,
                )
                ctrl._consola(f"[{target_id}] Auto completo 2-en-1 embedding finalizado correctamente.", "TESTS")
                ctrl._registrar_tiempo_proceso(target_id, "auto_2_en_1_embedding", t_inicio_auto, exito=True)
                return {
                    "ok": True,
                    "modelo_id": target_id,
                    "tipo": "embedding",
                    "sweep": res_sweep,
                    "embedding": res_emb,
                }

            if _cancelacion_solicitada(ctrl):
                return {"ok": False, "cancelado": True, "modelo_id": target_id}
            with ctrl._lock_calibracion:
                ctrl._auto_contexto[target_id] = {
                    "nombre": nombre_mod,
                    "etapa_actual": 2,
                    "total_etapas": 4,
                    "etapa_nombre": "Fase 2/4 · Tests de Precisión",
                }
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="probando",
                paso=1,
                total_pasos=4,
                paso_texto="Fase 2/4: Tests de Precisión (JSON, código AST, factual)...",
            )
            res_prec = ctrl.calibrar_precision_modelo_activo(
                modelo_id=target_id,
                nivel=nivel,
                modo_evaluacion=modo_evaluacion,
            )

            if _cancelacion_solicitada(ctrl):
                return {"ok": False, "cancelado": True, "modelo_id": target_id}
            with ctrl._lock_calibracion:
                ctrl._auto_contexto[target_id] = {
                    "nombre": nombre_mod,
                    "etapa_actual": 3,
                    "total_etapas": 4,
                    "etapa_nombre": "Fase 3/4 · Calibración CAM",
                }
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="probando",
                paso=1,
                total_pasos=7,
                paso_texto="Fase 3/4: Calibración Adaptativa CAM (temperatura, prompt, perfiles)...",
            )
            res_cam = ctrl.calibrar_adaptativo_cam(
                modelo_id=target_id,
                modo=modo_cam,
                en_segundo_plano=False,
            )

            from guarida_manager.comun.metricas import resolver_nivel_evaluacion

            cfg_nivel_esp = resolver_nivel_evaluacion(nivel)
            capa_esp = cfg_nivel_esp["capa_especialidades"]
            temps_esp = cfg_nivel_esp["temperaturas"]
            if _cancelacion_solicitada(ctrl):
                return {"ok": False, "cancelado": True, "modelo_id": target_id}
            with ctrl._lock_calibracion:
                ctrl._auto_contexto[target_id] = {
                    "nombre": nombre_mod,
                    "etapa_actual": 4,
                    "total_etapas": 4,
                    "etapa_nombre": "Fase 4/4 · 26 Especialidades (16 téc. + 10 creat.)",
                }
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="probando",
                paso=1,
                total_pasos=26 * len(temps_esp),
                paso_texto=f"Fase 4/4: Evaluando 26 Especialidades (16 téc. + 10 creat., {capa_esp}, {len(temps_esp)} temp.)...",
            )
            res_esp = ctrl.evaluar_especialidades_modelo(
                modelo_id=target_id,
                capa=capa_esp,
                en_segundo_plano=False,
                temperaturas=temps_esp,
                modo="auto",
            )

            prec_pct = res_prec.get("precision_pct")
            tok_s = res_sweep.get("tok_s_medido")
            with ctrl._lock_calibracion:
                ctrl._auto_contexto.pop(target_id, None)
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="ok",
                paso=4,
                total_pasos=4,
                paso_texto=f"Auto 4-en-1 completado (Barrido + Precisión + CAM + Especialidades {res_esp.get('score_global', 0)}%)",
                precision_pct=prec_pct,
                tg_mediana=tok_s,
            )
            ctrl._consola(f"[{target_id}] Auto completo 4-en-1 finalizado correctamente.", "TESTS")
            ctrl._registrar_tiempo_proceso(target_id, "auto_4_en_1", t_inicio_auto, exito=True)
            return {
                "ok": True,
                "modelo_id": target_id,
                "sweep": res_sweep,
                "precision": res_prec,
                "cam": res_cam,
                "especialidades": res_esp,
            }
        except Exception as exc:
            with ctrl._lock_calibracion:
                ctrl._auto_contexto.pop(target_id, None)
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="error",
                paso=1,
                total_pasos=total_etapas,
                paso_texto=f"Error en {etiqueta_auto}",
                error=str(exc),
            )
            ctrl._consola(f"[{target_id}] Error en {etiqueta_auto}: {exc}", "ERROR")
            if not en_segundo_plano:
                raise
            return {"ok": False, "error": str(exc)}

    if en_segundo_plano:
        total_etapas = 2 if es_embedding else 4
        with ctrl._lock_calibracion:
            ctrl._auto_contexto[target_id] = {
                "nombre": nombre_mod,
                "etapa_actual": 1,
                "total_etapas": total_etapas,
                "etapa_nombre": f"Fase 1/{total_etapas} · Barrido Hardware",
            }
        ctrl._actualizar_progreso_calibracion(
            modelo_id=target_id,
            nombre=nombre_mod,
            estado="en_cola",
            paso=0,
            total_pasos=6,
            paso_texto=(
                "En cola para Auto 2-en-1 (Barrido -> Tests Embedding)..."
                if es_embedding
                else "En cola para Auto 4-en-1 (Barrido -> Tests -> CAM -> 16 Especialidades)..."
            ),
        )
        encolar_trabajo_calibracion(ctrl, target_id, _ejecutar_auto, nombre_trabajo=nombre_mod)
        return {"ok": True, "en_cola": True, "modelo_id": target_id}

    return _ejecutar_auto()


def ejecutar_barrido_real_modelo_ctrl(
    ctrl: Any,
    modelo_id: str,
    perfil: str = "rapido",
    en_segundo_plano: bool = False,
    objetivo_scoring: str | None = None,
) -> dict[str, Any]:
    """Ejecuta un barrido empirico real con BuscadorAfinamientoEtapas sobre llama.cpp."""
    target_id = str(modelo_id or "").strip()
    if not target_id:
        raise ValueError("Se requiere 'modelo_id' para el barrido hardware.")
    locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}
    mod_loc = locales.get(target_id)
    if not mod_loc:
        raise ValueError(f"El modelo '{target_id}' no está descargado en disco.")
    if ctrl._es_modelo_safetensors(target_id, mod_loc.get("ruta_local")):
        raise ValueError(
            f"El modelo '{target_id}' usa formato Safetensors nativo (PyTorch) y no requiere barrido llama.cpp; ejecuta 'Tests Precisión' y 'Calibrar CAM'."
        )

    mod_def = CatalogoModelos.obtener_modelo(target_id)
    nombre_mod = f"Barrido · {mod_def.nombre_legible if mod_def else target_id}"

    def _ejecutar_barrido() -> dict[str, Any]:
        with adquirir_lock_calibracion(ctrl):
            if _cancelacion_solicitada(ctrl):
                return {"ok": False, "cancelado": True, "modelo_id": target_id}
            return _ejecutar_barrido_interno()

    def _ejecutar_barrido_interno() -> dict[str, Any]:
        t_inicio_barrido = time.monotonic()
        try:
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="probando",
                paso=1,
                total_pasos=6,
                paso_texto="[FASE 1/6 · HW/Motor] Descubriendo capacidades y perfil permanente de hardware...",
            )
            from guarida_manager.tuning.buscador import BuscadorAfinamientoEtapas
            from guarida_manager.tuning.capacidades import DescubridorCapacidades
            from guarida_manager.tuning.perfil_hardware_motor import extraer_paso_desde_mensaje
            from guarida_manager.tuning.perfiles import GestorPerfilesTuning
            from guarida_manager.tuning.scoring import EvaluadorScoring

            binario = GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
            if not binario:
                raise RuntimeError("No se encontró 'llama-server'. Descárgalo en Fase 3.")

            if ctrl.gestor_server.esta_activo():
                ctrl.gestor_server.detener_servidor()

            def _on_sweep_prog(linea: str, pct: float) -> None:
                texto_linea = str(linea or "Probando configuración...")
                paso_est = extraer_paso_desde_mensaje(texto_linea, float(pct or 0.0), total_pasos=6)
                ctrl._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=paso_est,
                    total_pasos=6,
                    paso_texto=texto_linea,
                )

            caps = DescubridorCapacidades.descubrir(Path(binario), gestor_cache=ctrl.cache)
            perfil_obj = GestorPerfilesTuning.obtener_perfil_barrido(perfil)
            if objetivo_scoring and str(objetivo_scoring).strip():
                perfil_obj.objetivo_scoring = str(objetivo_scoring).strip().lower()
            buscador = BuscadorAfinamientoEtapas(
                modelo_path=Path(mod_loc["ruta_local"]),
                modelo_id=target_id,
                capacidades=caps,
                perfil_barrido=perfil_obj,
                gestor_cache=ctrl.cache,
                callback_progreso=_on_sweep_prog,
            )
            ctrl._consola(
                f"[{target_id}] Iniciando barrido empírico real llama.cpp "
                f"(perfil='{perfil_obj.nombre}', objetivo='{perfil_obj.objetivo_scoring}')...",
                "TUNING",
            )
            res_opt = buscador.ejecutar_barrido_completo()
            ctrl._invalidar_caches_modelos()
            if res_opt is None:
                detalle_err = getattr(buscador, "ultimo_error_resumen", None) or (
                    buscador.baseline_resultado.error_resumen
                    if getattr(buscador, "baseline_resultado", None) is not None
                    else None
                )
                if detalle_err:
                    raise RuntimeError(
                        f"No se encontró ninguna configuración válida en el barrido para '{target_id}': {detalle_err}"
                    )
                raise RuntimeError(f"No se encontró ninguna configuración válida en el barrido para '{target_id}'.")

            args_opt = dict(res_opt.args or {})
            ngl = int(args_opt.get("n_gpu_layers") or 0)
            ctx = int(args_opt.get("ctx_size") or 2048)
            kv = str(
                args_opt.get("kv_cache_type")
                or args_opt.get("kv_cache_tipo")
                or args_opt.get("cache_type_k")
                or "f16"
            )
            batch = int(args_opt.get("batch_size") or 512)
            fa = args_opt.get("flash_attn")
            flags_extra = list(args_opt.get("flags_extra") or [])
            metricas_opt = EvaluadorScoring.extraer_metricas_resumen(res_opt.ejecuciones_crudo or [])
            tg_stats = metricas_opt.get("tg_stats") or {}
            tok_s = float(tg_stats.get("mediana") or 0.0)
            ctrl._registrar_metrica_global_modelo(
                target_id,
                barrido={
                    "n_gpu_layers": ngl,
                    "ctx_size": ctx,
                    "kv_cache_tipo": kv,
                    "batch_size": batch,
                    "flash_attn": fa,
                    "flags_extra": flags_extra,
                    "tok_s_medido": tok_s,
                },
            )
            ctrl._consola(
                f"[{target_id}] Barrido real completado: ngl={ngl}, ctx={ctx}, KV={kv}, {tok_s:.1f} tok/s.",
                "TUNING",
            )
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="ok",
                paso=6,
                total_pasos=6,
                paso_texto=f"Barrido listo: ngl={ngl}, ctx={ctx}, KV={kv}, {tok_s:.1f} tok/s",
                tg_mediana=tok_s,
            )
            ctrl._registrar_tiempo_proceso(target_id, "barrido", t_inicio_barrido, exito=True)
            return {
                "ok": True,
                "modelo_id": target_id,
                "n_gpu_layers": ngl,
                "ctx_size": ctx,
                "kv_cache_tipo": kv,
                "tok_s_medido": tok_s,
            }
        except Exception as exc:
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="error",
                paso=1,
                total_pasos=6,
                paso_texto="Error en barrido llama.cpp",
                error=str(exc),
            )
            ctrl._consola(f"[{target_id}] Error en barrido llama.cpp: {exc}", "ERROR")
            if not en_segundo_plano:
                raise
            return {"ok": False, "error": str(exc)}

    if en_segundo_plano:
        ctrl._actualizar_progreso_calibracion(
            modelo_id=target_id,
            nombre=nombre_mod,
            estado="en_cola",
            paso=0,
            total_pasos=6,
            paso_texto="En cola para barrido empírico llama.cpp...",
        )
        encolar_trabajo_calibracion(ctrl, target_id, _ejecutar_barrido, nombre_trabajo=nombre_mod)
        return {"ok": True, "en_cola": True, "modelo_id": target_id}

    return _ejecutar_barrido()


def evaluar_especialidades_modelo_ctrl(
    ctrl: Any,
    modelo_id: Optional[str] = None,
    capa: str = "rapida",
    en_segundo_plano: bool = False,
    temperaturas: Optional[list[float]] = None,
    modo: str = "auto",
    especialidades: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Evalua especialidades segun `modo` o lista explicita `especialidades` y persiste en SQLite."""
    target_id = str(modelo_id or ctrl.modelo_activo_id or "").strip()
    if not target_id:
        raise ValueError("No hay ningún modelo activo para evaluar especialidades.")
    esp_filtradas = [str(e).strip() for e in (especialidades or []) if str(e).strip()]
    modo_norm = str(modo or "auto").strip().lower()
    if esp_filtradas:
        modo_norm = "seleccion"
        etiqueta_grupo = f"Métrica: {', '.join(esp_filtradas[:2])}" + (f" (+{len(esp_filtradas)-2})" if len(esp_filtradas) > 2 else "")
        clave_tiempo = "especialidades_seleccion"
    elif modo_norm in ("creativas", "creativo", "creative"):
        modo_norm = "creativas"
        etiqueta_grupo = "10 Creativas"
        clave_tiempo = "especialidades_10_creativas"
    elif modo_norm in ("tecnicas", "tecnico", "tech", "16"):
        modo_norm = "tecnicas"
        etiqueta_grupo = "16 Especialidades"
        clave_tiempo = "especialidades_16"
    else:
        modo_norm = "auto"
        etiqueta_grupo = "26 Especialidades"
        clave_tiempo = "especialidades_26"
    capa_norm, lista_temps = resolver_plan_especialidades(
        capa=capa, temperaturas=temperaturas, modo=modo_norm
    )

    mod_def = CatalogoModelos.obtener_modelo(target_id)
    nombre_mod = f"{etiqueta_grupo} · {mod_def.nombre_legible if mod_def else target_id}"

    def _ejecutar() -> dict[str, Any]:
        with ctrl._lock_ejecucion_calibracion:
            return _ejecutar_interno()

    def _ejecutar_interno() -> dict[str, Any]:
        t_inicio = time.monotonic()
        try:
            from guarida_manager.evaluacion.especialidades import (
                ESPECIALIDADES_CREATIVAS,
                ESPECIALIDADES_MODELO,
                AlmacenMetricasEspecialidades,
                EvaluadorEspecialidades,
            )

            if esp_filtradas:
                seleccion = {k: v for k, v in ESPECIALIDADES_MODELO.items() if k in esp_filtradas}
                if not seleccion:
                    raise ValueError(f"Ninguna especialidad válida en: {esp_filtradas}")
            elif modo_norm == "creativas":
                seleccion = {k: v for k, v in ESPECIALIDADES_MODELO.items() if k in ESPECIALIDADES_CREATIVAS}
            elif modo_norm == "tecnicas":
                seleccion = {k: v for k, v in ESPECIALIDADES_MODELO.items() if k not in ESPECIALIDADES_CREATIVAS}
            else:
                seleccion = dict(ESPECIALIDADES_MODELO)

            total_pasos = len(seleccion) * len(lista_temps)
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="probando",
                paso=0,
                total_pasos=total_pasos,
                paso_texto=f"Iniciando motor para test de {etiqueta_grupo}...",
            )
            if ctrl.modelo_activo_id != target_id or not ctrl.cliente.esta_disponible():
                ctrl.iniciar_motor(target_id)

            hw = ctrl._obtener_hw()
            config_hw = obtener_config_hw_optima(ctrl.cache, target_id, hw.hash_hardware)

            def _crear_invocar(temp_val: float):
                from guarida_manager.comun.invocacion_llm import invocar_modelo_texto

                return lambda ps, pu, mt: invocar_modelo_texto(
                    ctrl.cliente, ps, pu, temperatura=temp_val, max_tokens=mt
                )

            almacen = getattr(ctrl, "_almacen_especialidades", None)
            if almacen is None:
                almacen = AlmacenMetricasEspecialidades()
                ctrl._almacen_especialidades = almacen
            evaluador = EvaluadorEspecialidades(almacen=almacen)

            resultados: dict[str, dict[str, Any]] = {}
            errores_esp: list[dict[str, Any]] = []
            paso_idx = 0
            for temp_val in lista_temps:
                if _cancelacion_solicitada(ctrl):
                    ctrl._consola(f"[{target_id}] {etiqueta_grupo} cancelado por el usuario.", "TESTS")
                    return {"ok": False, "cancelado": True, "modelo_id": target_id, "modo": modo_norm}
                inv_fn = _crear_invocar(temp_val)
                for esp_id, def_esp in seleccion.items():
                    if _cancelacion_solicitada(ctrl):
                        ctrl._consola(f"[{target_id}] {etiqueta_grupo} cancelado por el usuario.", "TESTS")
                        return {"ok": False, "cancelado": True, "modelo_id": target_id, "modo": modo_norm}
                    paso_idx += 1
                    ctrl._actualizar_progreso_calibracion(
                        modelo_id=target_id,
                        nombre=nombre_mod,
                        estado="probando",
                        paso=paso_idx,
                        total_pasos=total_pasos,
                        paso_texto=f"T={temp_val:.2f} · {def_esp.nombre} ({paso_idx}/{total_pasos})...",
                    )
                    try:
                        res_esp = evaluador.evaluar_especialidad(
                            modelo_id=target_id,
                            especialidad=esp_id,
                            invocar_fn=inv_fn,
                            capa=capa_norm,
                            persistir=True,
                            temperatura=temp_val,
                            config_hw=config_hw,
                        )
                    except Exception as exc_esp:
                        errores_esp.append(
                            {
                                "especialidad": esp_id,
                                "temperatura": temp_val,
                                "error": str(exc_esp),
                            }
                        )
                        ctrl._consola(
                            f"[{target_id}] T={temp_val:.2f} · {def_esp.nombre} omitida por error: {exc_esp}",
                            "ERROR",
                        )
                        continue
                    prev = resultados.get(esp_id)
                    if prev is None or (res_esp.score, res_esp.fiabilidad, res_esp.eficiencia) > (
                        prev["score"], prev["fiabilidad"], prev["eficiencia"]
                    ):
                        resultados[esp_id] = res_esp.to_dict()

            scores = [r["score"] for r in resultados.values()]
            score_global = round(sum(scores) / max(len(scores), 1), 1)
            perfil = almacen.obtener_perfil_modelo(target_id)
            ctrl.cache.guardar_preferencia(f"{PREF_PREFIJO_ESP_RESUMEN}{target_id}", {
                "modelo_id": target_id,
                "capa": capa_norm,
                "score_global": score_global,
                "especialidades_evaluadas": perfil["especialidades_evaluadas"],
                "especialidades_totales": perfil["especialidades_totales"],
                "mejores_especialidades": perfil["mejores_especialidades"],
                "especialidades_scores": {
                    k: float(v["score"])
                    for k, v in (perfil.get("radar") or {}).items()
                    if isinstance(v, dict) and v.get("score") is not None
                },
                "especialidades_latencias": {
                    k: float(v["latencia_s"])
                    for k, v in (perfil.get("radar") or {}).items()
                    if isinstance(v, dict) and v.get("latencia_s") is not None
                },
                "especialidades_tok_s": {
                    k: float(v["tokens_por_seg"])
                    for k, v in (perfil.get("radar") or {}).items()
                    if isinstance(v, dict) and v.get("tokens_por_seg") is not None
                },
                "especialidades_temps": {
                    k: float(v["temperatura"])
                    for k, v in (perfil.get("radar") or {}).items()
                    if isinstance(v, dict) and v.get("temperatura") is not None
                },
            })
            ctrl._catalogo_cache = None
            ctrl._consola(
                f"[{target_id}] {etiqueta_grupo} ({capa_norm}) completadas: "
                f"Score global={score_global}% | Top={', '.join(perfil['mejores_especialidades'])}.",
                "TESTS",
            )
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="ok",
                paso=total_pasos,
                total_pasos=total_pasos,
                paso_texto=f"{etiqueta_grupo} listas (Score global {score_global}%)",
                precision_pct=score_global,
            )
            ctrl._registrar_tiempo_proceso(target_id, clave_tiempo, t_inicio, exito=True)
            return {
                "ok": True,
                "modelo_id": target_id,
                "modo": modo_norm,
                "capa": capa_norm,
                "score_global": score_global,
                "perfil": perfil,
                "resultados": resultados,
                "errores_especialidades": errores_esp,
            }
        except Exception as exc:
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="error",
                paso=0,
                total_pasos=10 if modo_norm == "creativas" else (16 if modo_norm == "tecnicas" else 26),
                paso_texto=f"Error en {etiqueta_grupo}",
                error=str(exc),
            )
            ctrl._consola(f"[{target_id}] Error en {etiqueta_grupo}: {exc}", "ERROR")
            if not en_segundo_plano:
                raise
            return {"ok": False, "error": str(exc)}

    if en_segundo_plano:
        ctrl._actualizar_progreso_calibracion(
            modelo_id=target_id,
            nombre=nombre_mod,
            estado="en_cola",
            paso=0,
            total_pasos=16,
            paso_texto="En cola para test de 16 Especialidades...",
        )
        encolar_trabajo_calibracion(ctrl, target_id, _ejecutar, nombre_trabajo=nombre_mod)
        return {"ok": True, "en_cola": True, "modelo_id": target_id}

    return _ejecutar()


def calibrar_adaptativo_cam_ctrl(
    ctrl: Any,
    modelo_id: Optional[str] = None,
    modo: str = "rapido",
    en_segundo_plano: bool = False,
) -> dict[str, Any]:
    """Ejecuta Calibracion Adaptativa de Modelos (CAM, ADR-030) y persiste la ficha por hardware."""
    target_id = str(modelo_id or ctrl.modelo_activo_id or "").strip()
    if not target_id:
        raise ValueError("No hay ningún modelo activo para calibrar con CAM.")

    mod_def = CatalogoModelos.obtener_modelo(target_id)
    nombre_mod = f"CAM · {mod_def.nombre_legible if mod_def else target_id}"

    def _ejecutar() -> dict[str, Any]:
        with ctrl._lock_ejecucion_calibracion:
            return _ejecutar_interno()

    def _ejecutar_interno() -> dict[str, Any]:
        t_inicio_cam = time.monotonic()
        try:
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="probando",
                paso=1,
                total_pasos=7,
                paso_texto="Iniciando motor y reconocimiento CAM...",
            )
            if ctrl.modelo_activo_id != target_id or not ctrl.cliente.esta_disponible():
                ctrl.iniciar_motor(target_id)

            from guarida_manager.calibracion import CalibradorAdaptativoCAM

            hw = ctrl._obtener_hw()
            ver_llama = ""
            for h in GestorHerramientasBunker.verificar_todas_herramientas():
                if h.id == "llama-server":
                    ver_llama = str(h.version or "")
                    break

            ctrl._consola(f"[{target_id}] Iniciando Calibración Adaptativa CAM (modo='{modo}')...", "TESTS")

            def _on_prog(msg_fase: str, paso_num: int, total_pasos: int) -> None:
                ctrl._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=paso_num,
                    total_pasos=total_pasos,
                    paso_texto=msg_fase,
                )

            cal = CalibradorAdaptativoCAM(cliente=ctrl.cliente)
            ficha = cal.ejecutar_calibracion(
                modelo_id=target_id,
                modo=modo,
                hash_hardware=hw.hash_hardware,
                version_backend=ver_llama,
                callback_progreso=_on_prog,
            )
            ctrl.cache.guardar_preferencia(f"{PREF_PREFIJO_CAM_FICHA}{target_id}_{hw.hash_hardware}", ficha)
            ctrl._catalogo_cache = None
            ctrl._registrar_metrica_global_modelo(target_id, cam=ficha)

            perfiles = ficha.get("perfiles_descubiertos") or {}
            lim = ficha.get("limites_detectados") or {}
            hold_pct = (ficha.get("validacion_holdout") or {}).get("holdout_score_pct")
            ctrl._consola(
                f"[{target_id}] CAM completado: Precisión T={perfiles.get('precision', {}).get('temperature')} "
                f"({perfiles.get('precision', {}).get('prompt_nombre')}), "
                f"Punto dulce T={lim.get('punto_dulce')}, "
                f"Hold-out={hold_pct}%.",
                "TESTS",
            )
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="ok",
                paso=7,
                total_pasos=7,
                paso_texto=f"CAM listo (Punto dulce T={lim.get('punto_dulce')})",
                precision_pct=hold_pct,
            )
            ctrl._registrar_tiempo_proceso(target_id, "cam", t_inicio_cam, exito=True)
            return {"ok": True, "ficha": ficha}
        except Exception as exc:
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="error",
                paso=1,
                total_pasos=7,
                paso_texto="Error en CAM",
                error=str(exc),
            )
            ctrl._consola(f"[{target_id}] Error en CAM: {exc}", "ERROR")
            if not en_segundo_plano:
                raise
            return {"ok": False, "error": str(exc)}

    if en_segundo_plano:
        ctrl._actualizar_progreso_calibracion(
            modelo_id=target_id,
            nombre=nombre_mod,
            estado="en_cola",
            paso=0,
            total_pasos=7,
            paso_texto="En cola para calibración CAM...",
        )
        encolar_trabajo_calibracion(ctrl, target_id, _ejecutar, nombre_trabajo=nombre_mod)
        return {"ok": True, "en_cola": True, "modelo_id": target_id}

    return _ejecutar()


def calibrar_precision_lote_ctrl(
    ctrl: Any,
    modelos_ids: Optional[list[str]] = None,
    en_segundo_plano: bool = True,
    nivel: str = "quick",
    modo_evaluacion: str = "auto",
) -> dict[str, Any]:
    """Ejecuta los tests de precisión en lote con progreso vivo y tolerancia a fallos individuales."""
    if modelos_ids is not None:
        objetivo = [str(m) for m in modelos_ids if str(m).strip()]
    else:
        locales = menu_actions.obtener_modelos_locales(ctrl.cache)
        objetivo = [
            m["id"]
            for m in locales
            if (CatalogoModelos.obtener_modelo(m["id"]) is None)
            or (CatalogoModelos.obtener_modelo(m["id"]).categoria != "embedding")
        ]

    objetivo = list(dict.fromkeys(objetivo))
    if not objetivo:
        return {"ok": True, "iniciado": False, "modelos": []}

    for idx, mid in enumerate(objetivo):
        mod_def = CatalogoModelos.obtener_modelo(mid)
        ctrl._actualizar_progreso_calibracion(
            modelo_id=mid,
            nombre=mod_def.nombre_legible if mod_def else mid,
            estado="en_cola",
            paso=0,
            total_pasos=4,
            paso_texto="En cola...",
            reiniciar_si_inactivo=(idx == 0),
        )

    ctrl._consola(
        f"Encolando {len(objetivo)} modelo(s) para tests de precisión Fase 4: {', '.join(objetivo)}",
        "TESTS",
    )

    def _lote() -> list[dict[str, Any]]:
        resultados: list[dict[str, Any]] = []
        for mid in objetivo:
            try:
                resultados.append(
                    ctrl.calibrar_precision_modelo_activo(
                        modelo_id=mid,
                        nivel=nivel,
                        modo_evaluacion=modo_evaluacion,
                    )
                )
            except Exception as exc:
                ctrl._consola(
                    f"Modelo '{mid}' omitido por error en test: {ctrl._traducir_error_modelo(exc)}",
                    "ERROR",
                )
        return resultados

    if en_segundo_plano:
        encolar_trabajo_calibracion(ctrl, objetivo[0], _lote, nombre_trabajo=f"Lote precisión ({len(objetivo)})")
        return {"ok": True, "iniciado": True, "modelos": objetivo}
    res_sync = _lote()
    return {"ok": True, "iniciado": False, "modelos": objetivo, "resultados": res_sync}


def actualizar_progreso_calibracion_ctrl(
    ctrl: Any,
    modelo_id: str,
    nombre: str,
    estado: str,
    paso: int,
    total_pasos: int,
    paso_texto: str,
    precision_pct: Optional[float] = None,
    score_general: Optional[float] = None,
    tg_mediana: Optional[float] = None,
    error: Optional[str] = None,
    reiniciar_si_inactivo: bool = False,
) -> None:
    """Actualiza el estado en vivo y el historial persistente de la cola de calibración."""
    from guarida_manager.telemetry import MonitorTelemetriaHardware

    ahora = time.monotonic()
    hora_str = time.strftime("%H:%M:%S")
    historial_a_guardar: Optional[list[dict[str, Any]]] = None
    entrada_hist_pendiente: Optional[dict[str, Any]] = None

    with ctrl._lock_calibracion:
        if reiniciar_si_inactivo:
            hay_activos = (
                any(
                    t.get("estado") in ("probando", "en_cola")
                    for t in ctrl._calibracion_trabajos.values()
                )
                or int(getattr(ctrl, "_calibracion_pendientes_fifo", 0) or 0) > 0
            )
            if not hay_activos:
                ctrl._calibracion_trabajos.clear()
                ctrl._calibracion_lote_inicio_ts = ahora
                ctrl._calibracion_lote_inicio_hora = hora_str
                ctrl._calibracion_lote_pausa_base_s = MonitorTelemetriaHardware.obtener_segundos_pausa_termica()
                ctrl._calibracion_eventos.clear()
                _limpiar_cancelacion(ctrl)

        if ctrl._calibracion_lote_inicio_ts is None:
            ctrl._calibracion_lote_inicio_ts = ahora
            ctrl._calibracion_lote_inicio_hora = hora_str
            ctrl._calibracion_lote_pausa_base_s = MonitorTelemetriaHardware.obtener_segundos_pausa_termica()

        auto_ctx = ctrl._auto_contexto.get(modelo_id)
        es_subetapa_auto = bool(auto_ctx and nombre != auto_ctx.get("nombre"))
        if es_subetapa_auto and auto_ctx is not None:
            nombre = str(auto_ctx["nombre"])
            if estado == "ok" or (estado == "error" and auto_ctx.get("tolerar_error_subetapa")):
                estado = "probando"
                error = None

        prev = ctrl._calibracion_trabajos.get(modelo_id)
        if prev:
            orden = prev.get("orden", 0)
            iniciado_ts = prev.get("iniciado_ts")
            inicio_hora = prev.get("inicio_hora") or hora_str
            pausa_base_s = float(prev.get("pausa_termica_base_s") or 0.0)
            eventos_job = list(prev.get("eventos_job") or [])
            hist_reg = bool(prev.get("historial_registrado"))
        else:
            ctrl._calibracion_orden += 1
            orden = ctrl._calibracion_orden
            iniciado_ts = None
            inicio_hora = hora_str
            pausa_base_s = MonitorTelemetriaHardware.obtener_segundos_pausa_termica()
            eventos_job = []
            hist_reg = False

        if estado == "probando" and (iniciado_ts is None or (prev and prev.get("estado") == "en_cola")):
            iniciado_ts = ahora
            inicio_hora = hora_str
            pausa_base_s = MonitorTelemetriaHardware.obtener_segundos_pausa_termica()
            hist_reg = False

        dur_job: Optional[float] = None
        if estado in ("ok", "error") and iniciado_ts is not None:
            pausa_job_s = max(0.0, MonitorTelemetriaHardware.obtener_segundos_pausa_termica() - pausa_base_s)
            dur_job = round(max(1.0, (ahora - float(iniciado_ts)) - pausa_job_s), 1)
            if estado == "ok":
                ctrl._calibracion_duraciones_ok.append(dur_job)
                if len(ctrl._calibracion_duraciones_ok) > 12:
                    ctrl._calibracion_duraciones_ok = ctrl._calibracion_duraciones_ok[-12:]

        if paso_texto:
            ultimo = ctrl._calibracion_eventos[-1] if ctrl._calibracion_eventos else ""
            linea_ev = f"[{hora_str}] {paso_texto}"
            if not ultimo.endswith(paso_texto):
                ctrl._calibracion_eventos.append(linea_ev)
            if not eventos_job or not eventos_job[-1].endswith(paso_texto):
                eventos_job.append(linea_ev)
                if len(eventos_job) > 40:
                    eventos_job = eventos_job[-40:]

        etapa_actual = int(auto_ctx["etapa_actual"]) if auto_ctx else None
        total_etapas = int(auto_ctx["total_etapas"]) if auto_ctx else None
        etapa_nombre = str(auto_ctx.get("etapa_nombre") or "") if auto_ctx else None

        if estado == "ok":
            pct = 100.0
        elif auto_ctx and total_etapas and total_etapas > 1 and etapa_actual:
            sub_frac = min(1.0, max(0.0, paso / max(1, total_pasos)))
            pct = round(min(99.5, ((etapa_actual - 1 + sub_frac) / total_etapas) * 100.0), 1)
        else:
            pct = round((paso / max(1, total_pasos)) * 100.0, 1)
        es_nuevo_terminal = estado in ("ok", "error") and (
            not hist_reg
            or (prev and (prev.get("estado") != estado or prev.get("nombre") != (nombre or modelo_id)))
        )
        if es_nuevo_terminal:
            hist_reg = True
            nom_low = str(nombre or modelo_id).lower()
            tipo_proc = (
                "auto_v2"
                if "auto v2" in nom_low
                else (
                    "auto_3_en_1"
                    if "auto 3-en-1" in nom_low
                    else ("barrido" if ("barrido" in nom_low or "sweep" in nom_low) else ("cam" if "cam" in nom_low else "precision"))
                )
            )
            entrada_hist_pendiente = {
                "id": f"{modelo_id}_{int(time.time())}",
                "modelo_id": modelo_id,
                "nombre": nombre or modelo_id,
                "tipo_proceso": tipo_proc,
                "estado": estado,
                "fecha_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "inicio_hora": inicio_hora,
                "fin_hora": hora_str,
                "duracion_s": dur_job,
                "pasos_totales": int(total_pasos),
                "paso_texto": paso_texto,
                "precision_pct": precision_pct,
                "score_general": score_general,
                "tg_mediana": tg_mediana,
                "error": error,
                "eventos": list(eventos_job),
                "configuracion_ganadora": {},
            }

        ctrl._calibracion_trabajos[modelo_id] = {
            "modelo_id": modelo_id,
            "nombre": nombre or modelo_id,
            "estado": estado,
            "paso": int(paso),
            "total_pasos": int(total_pasos),
            "etapa_actual": etapa_actual,
            "total_etapas": total_etapas,
            "etapa_nombre": etapa_nombre,
            "pct": pct,
            "paso_texto": paso_texto,
            "precision_pct": precision_pct,
            "score_general": score_general,
            "tg_mediana": tg_mediana,
            "error": error,
            "orden": orden,
            "iniciado_ts": iniciado_ts,
            "inicio_hora": inicio_hora,
            "pausa_termica_base_s": pausa_base_s,
            "eventos_job": eventos_job,
            "historial_registrado": hist_reg,
        }

    if entrada_hist_pendiente is not None:
        entrada_hist_pendiente["configuracion_ganadora"] = ctrl._construir_resumen_config_ganadora(modelo_id)
        with ctrl._lock_calibracion:
            ctrl._calibracion_historial.append(entrada_hist_pendiente)
            if len(ctrl._calibracion_historial) > 30:
                ctrl._calibracion_historial = ctrl._calibracion_historial[-30:]
            historial_a_guardar = list(ctrl._calibracion_historial)
        if historial_a_guardar is not None:
            try:
                ctrl.cache.guardar_preferencia("calibracion_historial_cola", historial_a_guardar)
            except Exception as _exc_ign:
                logger.debug("Excepcion controlada en calibracion.py: %s", _exc_ign)


def evaluar_matriz_b2_ctrl(
    ctrl: Any,
    embeddings_ids: Optional[list[str]] = None,
    generativos_ids: Optional[list[str]] = None,
    split: str = "TEST",
    modalidad: str = "STANDARD",
    categoria_norma: Optional[str] = None,
    recuperar_fn: Optional[Any] = None,
    generar_fn: Optional[Any] = None,
    cliente_disponible_fn: Optional[Any] = None,
) -> dict[str, Any]:
    """Ejecuta la bateria B2 (matriz Embedding x Generativo sobre Ground-Truth, ADR-031)."""
    from guarida_manager.evaluacion import EvaluadorIntegralGuarIdA

    embs = list(embeddings_ids or [ctrl.motor_emb_id or "bge-m3-q4"])
    gens = list(generativos_ids or [ctrl.modelo_activo_id or "local"])
    hw = ctrl._obtener_hw()

    def _rec_defecto(_emb_id: str, caso: Any) -> dict[str, Any]:
        import math as _math
        from guarida_manager.indice_hibrido import IndiceBM25

        docs = list(getattr(caso, "documentos", None) or [])
        if not docs:
            return {"archivos": [], "contexto": "", "relevancia_pct": 0.0, "modo_recuperacion": "vacio"}
        pregunta = str(getattr(caso, "pregunta", "") or getattr(caso, "consulta", "") or "")
        esperados = {
            str(x).strip()
            for x in (getattr(caso, "archivos_esperados", None) or getattr(caso, "evidencias_esperadas", None) or [])
            if str(x).strip()
        }
        fn_emb = (
            ctrl._obtener_funcion_embedding_activa()
            if hasattr(ctrl, "_obtener_funcion_embedding_activa")
            else None
        )
        top_k = max(1, min(3, len(docs)))
        puntuados: list[tuple[int, float]] = []
        modo_rec = "bm25_real"
        if fn_emb is not None and pregunta:
            q_vec = fn_emb(pregunta)
            if q_vec:
                norm_q = _math.sqrt(sum(x * x for x in q_vec)) or 1.0
                for idx_d, d in enumerate(docs):
                    d_vec = fn_emb(str(d.get("contenido") or ""))
                    if d_vec and len(d_vec) == len(q_vec):
                        norm_d = _math.sqrt(sum(x * x for x in d_vec)) or 1.0
                        cos = sum(a * b for a, b in zip(q_vec, d_vec)) / (norm_q * norm_d)
                        puntuados.append((idx_d, cos))
                if puntuados:
                    puntuados.sort(key=lambda item: item[1], reverse=True)
                    modo_rec = "embedding_real"
        if not puntuados:
            textos_d = [f"{d.get('archivo', '')}\n{d.get('contenido', '')}" for d in docs]
            puntuados = IndiceBM25(textos_d).consultar(pregunta, top_k=top_k)
        seleccionados = [docs[idx_d] for idx_d, _sc in puntuados[:top_k]]
        archivos = [str(d.get("archivo") or "") for d in seleccionados if d.get("archivo")]
        ctx = "\n\n".join(f"[{d.get('archivo')}]:\n{d.get('contenido', '')}" for d in seleccionados)
        if esperados:
            aciertos = len(esperados.intersection(set(archivos)))
            relevancia = round((aciertos / len(esperados)) * 100.0, 1)
        else:
            relevancia = round((len(seleccionados) / max(1, len(docs))) * 100.0, 1) if puntuados else 0.0
        return {
            "archivos": archivos,
            "contexto": ctx,
            "relevancia_pct": relevancia,
            "modo_recuperacion": modo_rec,
        }

    def _gen_defecto(_gen_id: str, contexto: str, pregunta: str, _caso: Any) -> str:
        cli_ok = bool(cliente_disponible_fn(ctrl.cliente)) if callable(cliente_disponible_fn) else False
        if not cli_ok:
            raise RuntimeError("El motor generativo no esta disponible para evaluar B2.")
        resp = ctrl.cliente.completar_chat(
            mensajes=[
                {
                    "role": "system",
                    "content": (
                        "Responde unicamente usando el contexto proporcionado. "
                        "Si falta informacion o hay contradiccion, indicalo explicitamente sin inventar."
                    ),
                },
                {"role": "user", "content": f"Contexto:\n{contexto}\n\nPregunta: {pregunta}"},
            ],
            temperatura=0.1,
            max_tokens=220,
        )
        choices = resp.get("choices") or []
        return str(choices[0].get("message", {}).get("content", "")) if choices else ""

    ev = EvaluadorIntegralGuarIdA()
    informe = ev.ejecutar_b2_combinaciones(
        embeddings_ids=embs,
        generativos_ids=gens,
        recuperar_fn=recuperar_fn or _rec_defecto,
        generar_fn=generar_fn or _gen_defecto,
        split=split,
        modalidad=modalidad,
        categoria_norma=categoria_norma,
    )
    clave_b2 = f"evaluacion_b2_{hw.hash_hardware}"
    previo = ctrl.cache.obtener_preferencia(clave_b2, {}) or {}
    resultados_por_par: dict[str, dict[str, Any]] = {}
    for item in previo.get("resultados", []) if isinstance(previo, dict) else []:
        if isinstance(item, dict) and item.get("generativo_id") and item.get("embedding_id"):
            resultados_por_par[f"{item['generativo_id']}::{item['embedding_id']}"] = item
    nuevos_items = informe.get("resultados", []) if isinstance(informe, dict) else []
    for item in nuevos_items:
        if isinstance(item, dict) and item.get("generativo_id") and item.get("embedding_id"):
            resultados_por_par[f"{item['generativo_id']}::{item['embedding_id']}"] = item
    persistido = {
        **(informe if isinstance(informe, dict) else {}),
        "resultados": list(resultados_por_par.values()),
    }
    ctrl.cache.guardar_preferencia(clave_b2, persistido)
    return {"ok": True, "informe": persistido, "resultados": persistido["resultados"]}


def evaluar_funcional_b4_ctrl(
    ctrl: Any,
    modelo_id: Optional[str] = None,
    modalidad: str = "STANDARD",
    categoria_norma: Optional[str] = None,
    generar_parche_fn: Optional[Any] = None,
    cliente_disponible_fn: Optional[Any] = None,
) -> dict[str, Any]:
    """Ejecuta la bateria B4 (proyectos multiarchivo en entorno aislado, ADR-031)."""
    from guarida_manager.evaluacion import EvaluadorIntegralGuarIdA
    from guarida_manager.json_estandar import importar_json_tolerante

    target_id = str(modelo_id or ctrl.modelo_activo_id or "").strip()
    if not target_id:
        raise ValueError("No hay ningún modelo activo para evaluar en B4.")
    cli_ok = bool(cliente_disponible_fn(ctrl.cliente)) if callable(cliente_disponible_fn) else False
    if generar_parche_fn is None and (ctrl.modelo_activo_id != target_id or not cli_ok):
        ctrl.iniciar_motor(target_id)

    hw = ctrl._obtener_hw()

    def _parche_modelo(proj: Any, diag: str) -> list[dict[str, str]]:
        archivos_txt = "\n\n".join(
            f"--- {ruta} ---\n{cont}" for ruta, cont in proj.archivos_iniciales.items()
        )
        resp = ctrl.cliente.completar_chat(
            mensajes=[
                {
                    "role": "system",
                    "content": (
                        "Devuelve UNICAMENTE un JSON valido con una lista de objetos "
                        "[{\"ruta\": \"...\", \"contenido\": \"...\"}] para corregir el proyecto."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Tarea: {proj.tarea}\n\nFallo tests:\n{diag}\n\nArchivos:\n{archivos_txt}",
                },
            ],
            temperatura=0.1,
            max_tokens=800,
        )
        choices = resp.get("choices") or []
        raw = str(choices[0].get("message", {}).get("content", "")) if choices else ""
        imp = importar_json_tolerante(raw)
        datos = imp.datos if getattr(imp, "ok", False) else []
        return datos if isinstance(datos, list) else []

    ev = EvaluadorIntegralGuarIdA()
    informe = ev.ejecutar_b4_funcional(
        generar_parche_fn=generar_parche_fn or _parche_modelo,
        modalidad=modalidad,
        categoria_norma=categoria_norma,
    )
    ctrl.cache.guardar_preferencia(f"evaluacion_b4_{target_id}_{hw.hash_hardware}", informe)
    return {"ok": True, "informe": informe}


def construir_resumen_config_ganadora_ctrl(ctrl: Any, modelo_id: str) -> dict[str, Any]:
    """Construye un resumen compacto de la configuracion ganadora (hardware + CAM) para un modelo."""
    resumen: dict[str, Any] = {}
    try:
        hw = ctrl._obtener_hw()
        opt = ctrl.cache.obtener_configuracion_optima(modelo_id, hw.hash_hardware)
        if opt:
            resumen["hardware"] = {
                "n_gpu_layers": opt.get("n_gpu_layers"),
                "ctx_size": opt.get("ctx_size"),
                "kv_cache_tipo": opt.get("kv_cache_tipo"),
                "batch_size": opt.get("batch_size"),
                "ubatch_size": opt.get("ubatch_size"),
                "flash_attn": opt.get("flash_attn"),
                "threads": opt.get("threads"),
                "tok_s_medido": opt.get("tok_s_medido"),
                "precision_pct": opt.get("precision_pct"),
                "score_general": opt.get("score_general"),
            }
        cam = ctrl.cache.obtener_preferencia(
            f"{PREF_PREFIJO_CAM_FICHA}{modelo_id}_{hw.hash_hardware}", None
        )
        if isinstance(cam, dict):
            perfiles = cam.get("perfiles_descubiertos") or {}
            lim = cam.get("limites_detectados") or {}
            resumen["cam"] = {
                "punto_dulce": lim.get("punto_dulce"),
                "limite_fiabilidad": lim.get("limite_fiabilidad"),
                "limite_coherencia": lim.get("limite_coherencia"),
                "mejor_sampling": cam.get("mejor_sampling"),
                "estrategia_ganadora": (cam.get("estrategias_razonamiento") or {}).get(
                    "estrategia_ganadora"
                ),
                "prompt_precision": (perfiles.get("precision") or {}).get("prompt_nombre"),
                "temps_categoria": {
                    k: (v.get("temperature") if isinstance(v, dict) else None)
                    for k, v in perfiles.items()
                },
            }
    except Exception as _exc_ign:
        logger.debug("Excepcion controlada en calibracion.py: %s", _exc_ign)
    return resumen


def obtener_progreso_calibracion_ctrl(ctrl: Any) -> dict[str, Any]:
    """Devuelve el progreso en vivo de los tests de precisión en Fase 4 y su tiempo restante."""
    from dataclasses import asdict
    from guarida_manager.telemetry import MonitorTelemetriaHardware

    ahora = time.monotonic()
    with ctrl._lock_calibracion:
        crudos = sorted(
            (dict(v) for v in ctrl._calibracion_trabajos.values()),
            key=lambda x: x.get("orden", 0),
        )
        lote_inicio = ctrl._calibracion_lote_inicio_ts
        lote_inicio_hora = ctrl._calibracion_lote_inicio_hora
        lote_pausa_base_s = float(ctrl._calibracion_lote_pausa_base_s or 0.0)
        dur_ok = list(ctrl._calibracion_duraciones_ok)
        eventos_cal = list(ctrl._calibracion_eventos)
        historial_cal = list(reversed(ctrl._calibracion_historial))[:20]
        pendientes_fifo = int(getattr(ctrl, "_calibracion_pendientes_fifo", 0) or 0)
        auto_activos = {
            str(k): dict(v)
            for k, v in (getattr(ctrl, "_auto_contexto", None) or {}).items()
            if isinstance(v, dict)
        }
        cancelando = _cancelacion_solicitada(ctrl)

    def _estimar_dur(tipo_p: str, mid_t: str, tam_gb: float) -> Optional[float]:
        hw_t = ctrl._obtener_hw()
        return ctrl.cache.estimar_duracion_calibracion(
            tipo_proceso=tipo_p,
            hash_hardware=hw_t.hash_hardware,
            modelo_id=mid_t,
            tamano_gb=tam_gb,
        )

    activa, payload = construir_resumen_progreso_calibracion(
        crudos=crudos,
        lote_inicio=lote_inicio,
        lote_inicio_hora=lote_inicio_hora,
        lote_pausa_base_s=lote_pausa_base_s,
        dur_ok=dur_ok,
        eventos_cal=eventos_cal,
        historial_cal=historial_cal,
        ahora=ahora,
        estado_pausa=MonitorTelemetriaHardware.pausa_termica_en_curso(),
        pausa_total_ahora=MonitorTelemetriaHardware.obtener_segundos_pausa_termica(),
        estimar_duracion_fn=_estimar_dur,
    )
    if not activa and not cancelando and (pendientes_fifo > 0 or bool(auto_activos)):
        activa = True
        payload["activa"] = True
        res = payload.get("resumen")
        if isinstance(res, dict):
            res["pendientes"] = max(1, int(res.get("pendientes") or 0), pendientes_fifo)
            if res.get("actual") is None:
                trabajos_pub = payload.get("trabajos") or []
                candidato = None
                for mid_auto in auto_activos:
                    candidato = next((t for t in trabajos_pub if t.get("modelo_id") == mid_auto), None)
                    if candidato is not None:
                        break
                if candidato is None and trabajos_pub:
                    candidato = trabajos_pub[-1]
                if candidato is not None:
                    actual_trans = dict(candidato)
                    actual_trans["estado"] = "probando"
                    actual_trans["error"] = None
                    mid_cand = str(actual_trans.get("modelo_id") or "")
                    ctx_cand = auto_activos.get(mid_cand)
                    if ctx_cand:
                        actual_trans["nombre"] = str(ctx_cand.get("nombre") or actual_trans.get("nombre") or mid_cand)
                        actual_trans["etapa_actual"] = int(
                            ctx_cand.get("etapa_actual") or actual_trans.get("etapa_actual") or 1
                        )
                        actual_trans["total_etapas"] = int(
                            ctx_cand.get("total_etapas") or actual_trans.get("total_etapas") or 1
                        )
                        actual_trans["etapa_nombre"] = str(ctx_cand.get("etapa_nombre") or "")
                        actual_trans["paso_texto"] = str(
                            ctx_cand.get("etapa_nombre") or "Cambiando a la siguiente fase..."
                        )
                    else:
                        actual_trans["paso_texto"] = "Cambiando a la siguiente fase en cola..."
                    res["actual"] = actual_trans
                elif auto_activos:
                    mid_auto, ctx_auto = next(iter(auto_activos.items()))
                    tot_et_a = max(1, int(ctx_auto.get("total_etapas") or 1))
                    res["actual"] = {
                        "modelo_id": mid_auto,
                        "nombre": str(ctx_auto.get("nombre") or mid_auto),
                        "estado": "probando",
                        "paso": 1,
                        "total_pasos": tot_et_a,
                        "etapa_actual": int(ctx_auto.get("etapa_actual") or 1),
                        "total_etapas": tot_et_a,
                        "etapa_nombre": str(ctx_auto.get("etapa_nombre") or ""),
                        "pct": 5.0,
                        "paso_texto": str(ctx_auto.get("etapa_nombre") or "Preparando siguiente fase..."),
                        "precision_pct": None,
                        "score_general": None,
                        "tg_mediana": None,
                        "error": None,
                    }
            if int(res.get("total_modelos") or 0) <= 0:
                res["total_modelos"] = max(1, pendientes_fifo, len(auto_activos))
    if activa and (ctrl._tel_progreso_cache is None or (ahora - ctrl._tel_progreso_cache_ts) >= 2.0):
        try:
            tel_obj = MonitorTelemetriaHardware.capturar_metricas()
            ctrl._tel_progreso_cache = asdict(tel_obj)
            ctrl._tel_progreso_cache_ts = ahora
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en calibracion.py: %s", _exc_ign)
    payload["telemetria"] = ctrl._tel_progreso_cache if activa else None
    return payload


def evaluar_agentico_b3_ctrl(
    ctrl: Any,
    modelo_id: Optional[str] = None,
    capa: str = "integracion",
    modalidad: str = "STANDARD",
    cliente_disponible_fn: Optional[Any] = None,
) -> dict[str, Any]:
    """Ejecuta la bateria B3 (Benchmark de Capacidades Agenticas BCA-01..10, ADR-031)."""
    from guarida_manager.evaluacion import EvaluadorIntegralGuarIdA

    target_id = str(modelo_id or ctrl.modelo_activo_id or "").strip()
    if not target_id:
        raise ValueError("No hay ningún modelo activo para evaluar en B3 (BCA).")
    cli_ok = bool(cliente_disponible_fn(ctrl.cliente)) if callable(cliente_disponible_fn) else False
    if ctrl.modelo_activo_id != target_id or not cli_ok:
        ctrl.iniciar_motor(target_id)

    hw = ctrl._obtener_hw()

    def _invocar_agente(sys_prompt: str, user_prompt: str) -> str:
        resp = ctrl.cliente.completar_chat(
            mensajes=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperatura=0.1,
            max_tokens=260,
        )
        choices = resp.get("choices") or []
        return str(choices[0].get("message", {}).get("content", "")) if choices else ""

    ev = EvaluadorIntegralGuarIdA()
    informe = ev.ejecutar_b3_agentico(
        invocar_agente_fn=_invocar_agente,
        capa=capa,
        modalidad=modalidad,
    )
    ctrl.cache.guardar_preferencia(f"evaluacion_b3_{target_id}_{hw.hash_hardware}", informe)
    return {"ok": True, "informe": informe}
