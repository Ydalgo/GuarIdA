# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Asistente automatico simplificado para usuarios noveles (configuracion + worker + OpenCode)."""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import shutil
import threading
import time
from pathlib import Path
from typing import Any, Optional

from guarida_manager import menu_actions
from guarida_manager.cache import GestorCache
from guarida_manager.downloader.models import CatalogoModelos, DescargadorModelos
from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.hardware import obtener_informacion_hardware
from guarida_manager.inference_server.gates import (
    MODOS_SERVIDOR,
    guardar_perfil_servidor,
    obtener_perfil_servidor,
    seleccionar_mejor_por_ranking,
)
from guarida_manager.inference_server.redaccion import (
    PROMPT_REDACCION_HUMANA,
    PROMPT_REFERENCIA_RESUMEN,
    resolver_temperaturas_redaccion,
)
from guarida_manager.opencode_integrator import (
    detectar_instalacion_opencode,
    resolver_ruta_config_global_opencode,
    sincronizar_perfiles_opencode,
)


def _espacio_libre_gb(ruta: Path) -> Optional[float]:
    try:
        uso = shutil.disk_usage(str(ruta))
        return round(uso.free / (1024**3), 1)
    except Exception:
        return None


def _estado_progreso_inicial() -> dict[str, Any]:
    return {
        "estado": "inactivo",
        "paso": 0,
        "total_pasos": 5,
        "porcentaje": 0,
        "mensaje_simple": "Pulsa el botón verde para preparar tu ordenador automáticamente.",
        "consejo_actual": "",
        "error": None,
        "resultado": None,
    }


def generar_consejos_novato(
    hw: Any,
    *,
    tiene_motor: bool,
    hay_modelo_local: bool,
    perfil_configurado: bool,
    opencode_instalado: bool,
    opencode_conectado: bool,
    worker_activo: bool,
    espacio_libre_gb: Optional[float] = None,
) -> list[dict[str, str]]:
    """Genera consejos claros en espanol cotidiano sin jerga tecnica."""
    consejos: list[dict[str, str]] = []
    ram_gb = float(getattr(hw, "ram_total_gb", 0.0) or 0.0)
    tiene_gpu = bool(getattr(hw, "tiene_aceleracion_gpu", False))
    tipo_gpu = str(getattr(hw, "tipo_gpu_principal", "") or "").lower()

    if ram_gb > 0 and ram_gb < 8.0:
        consejos.append(
            {
                "nivel": "aviso",
                "titulo": "Poca memoria disponible",
                "detalle": (
                    f"Tu equipo tiene {ram_gb:.0f} GB de memoria. Cierra el navegador con muchas "
                    "pestañas o programas pesados antes de usar la IA para que no vaya lento."
                ),
            }
        )
    elif ram_gb >= 16.0:
        consejos.append(
            {
                "nivel": "ok",
                "titulo": "Buena memoria para trabajar cómodo",
                "detalle": (
                    f"Tu ordenador tiene {ram_gb:.0f} GB de memoria. Podrás usar un asistente "
                    "inteligente fluido sin problemas."
                ),
            }
        )

    if tiene_gpu and "integrada" not in tipo_gpu and "cpu" not in tipo_gpu:
        consejos.append(
            {
                "nivel": "ok",
                "titulo": "Tarjeta gráfica detectada",
                "detalle": "Tu equipo acelerará las respuestas automáticamente usando la tarjeta gráfica.",
            }
        )
    else:
        consejos.append(
            {
                "nivel": "consejo",
                "titulo": "Modo de respuesta ligera",
                "detalle": (
                    "Como tu equipo usa el procesador principal, elegiremos automáticamente un "
                    "asistente compacto para que responda rápido y sin bloqueos."
                ),
            }
        )

    if espacio_libre_gb is not None and espacio_libre_gb < 8.0:
        consejos.append(
            {
                "nivel": "aviso",
                "titulo": "Espacio justo en el disco",
                "detalle": (
                    f"Quedan {espacio_libre_gb:.1f} GB libres. Si ves un fallo al descargar, "
                    "libera algo de espacio borrando archivos que no necesites."
                ),
            }
        )

    if not tiene_motor or not hay_modelo_local or not perfil_configurado:
        consejos.append(
            {
                "nivel": "consejo",
                "titulo": "Un solo clic para dejarlo todo listo",
                "detalle": (
                    "Pulsa 'Configurar automáticamente'. GuarIdA descargará lo necesario, "
                    "ajustará la velocidad óptima para tu PC y guardará la configuración."
                ),
            }
        )
    elif not worker_activo:
        consejos.append(
            {
                "nivel": "ok",
                "titulo": "Configuración guardada y lista",
                "detalle": (
                    "Tu asistente ya está afinado para este PC. Pulsa 'Encender servicio' "
                    "cuando quieras usarlo desde OpenCode u otro programa."
                ),
            }
        )
    else:
        consejos.append(
            {
                "nivel": "ok",
                "titulo": "Servicio encendido y funcionando",
                "detalle": (
                    "Ya puedes abrir OpenCode o tu programa favorito y empezar a trabajar "
                    "sin hacer nada más."
                ),
            }
        )

    if not opencode_instalado:
        consejos.append(
            {
                "nivel": "consejo",
                "titulo": "Si usas otro programa distinto a OpenCode",
                "detalle": (
                    "No pasa nada si aún no tienes OpenCode. Al terminar te mostraremos la "
                    "dirección local para pegarla en cualquier programa compatible."
                ),
            }
        )
    elif not opencode_conectado:
        consejos.append(
            {
                "nivel": "consejo",
                "titulo": "OpenCode detectado en tu PC",
                "detalle": (
                    "Al finalizar la configuración automática conectaremos OpenCode por ti "
                    "para que no tengas que editar archivos a mano."
                ),
            }
        )

    consejos.append(
        {
            "nivel": "consejo",
            "titulo": "Modo Redacción y libros de 300 páginas",
            "detalle": (
                "Si eliges 'Escribir, resumir y libros largos', GuarIdA calibra la temperatura "
                "para sonar humano y divide los libros por capítulos para no perder el hilo."
            ),
        }
    )

    return consejos


def _resolver_base_url_ctrl(ctrl: Any) -> str:
    host = getattr(getattr(ctrl, "gestor_server", None), "host", None) or "127.0.0.1"
    port = getattr(getattr(ctrl, "gestor_server", None), "port", None) or 8083
    cfg = getattr(getattr(ctrl, "gestor_server", None), "config", None)
    if cfg is not None:
        host = getattr(cfg, "host", host) or host
        port = getattr(cfg, "port", port) or port
    if not isinstance(host, str) or not host.strip() or host == "0.0.0.0":
        host = "127.0.0.1"
    if not isinstance(port, int) or isinstance(port, bool) or port <= 0:
        port = 8083
    return f"http://{host}:{port}/v1"


def seleccionar_modelo_automatico(
    ctrl: Any, objetivo: str = "codigo"
) -> tuple[Optional[str], Optional[str], float]:
    """Elige el mejor modelo generativo para el equipo del usuario sin pedir decisiones."""
    hw = ctrl._obtener_hw()
    ram_disp = max(2.0, float(getattr(hw, "ram_total_gb", 8.0) or 8.0) - 2.0)
    obj = (objetivo or "codigo").strip().lower()

    locales = [
        m
        for m in menu_actions.obtener_modelos_locales(ctrl.cache)
        if m.get("categoria") != "embedding"
    ]
    perfil = obtener_perfil_servidor(ctrl.cache)
    modos = perfil.get("modos") if isinstance(perfil.get("modos"), dict) else {}
    if perfil.get("objetivo", "codigo") == obj:
        for clave in ("guarida-potente", "guarida-chat", "guarida-rapido"):
            cfg = modos.get(clave) if isinstance(modos.get(clave), dict) else None
            mid_cfg = str((cfg or {}).get("modelo_id") or "").strip()
            if mid_cfg:
                match_loc = next((m for m in locales if m.get("id") == mid_cfg), None)
                if match_loc:
                    return (
                        mid_cfg,
                        str(match_loc.get("nombre_legible") or mid_cfg),
                        float(match_loc.get("tamano_gb") or 2.0),
                    )

    if locales:
        compatibles = [m for m in locales if float(m.get("tamano_gb") or 0.0) <= ram_disp]
        pool = compatibles or locales
        if obj == "redaccion":
            escritores = [
                m
                for m in pool
                if m.get("categoria") == "redaccion"
                or getattr(CatalogoModelos.obtener_modelo(str(m.get("id") or "")), "es_escritor", False)
            ]
            if escritores:
                pool = escritores
        elegido = sorted(
            pool,
            key=lambda m: float(m.get("tamano_gb") or 0.0),
            reverse=True,
        )[0]
        return (
            str(elegido["id"]),
            str(elegido.get("nombre_legible") or elegido["id"]),
            float(elegido.get("tamano_gb") or 2.0),
        )

    rec = ctrl.obtener_recomendaciones_por_hardware(objetivo=obj)
    candidatos = list(rec.get("recomendado") or []) + list(rec.get("por_debajo") or [])
    for item in candidatos:
        if item.get("categoria") == "embedding":
            continue
        return (
            str(item["id"]),
            str(item.get("nombre_legible") or item["id"]),
            float(item.get("tamano_gb") or 2.0),
        )

    for mod in CatalogoModelos.MODELOS.values():
        if mod.categoria != "embedding" and mod.tamano_gb <= ram_disp:
            return mod.id, mod.nombre_legible, float(mod.tamano_gb)

    return None, None, 0.0


def _detectar_opencode_seguro() -> Any:
    try:
        return detectar_instalacion_opencode()
    except Exception:
        from types import SimpleNamespace

        return SimpleNamespace(
            instalado=False,
            ruta_binario=None,
            version=None,
            ruta_config_global=resolver_ruta_config_global_opencode(),
            config_global_existe=False,
            esquema_detectado="v1",
            modelo_actual_config=None,
        )


def obtener_estado_facil(ctrl: Any) -> dict[str, Any]:
    """Devuelve el estado completo y comprensible para la pantalla facil."""
    hw = ctrl._obtener_hw()
    ram_gb = float(getattr(hw, "ram_total_gb", 0.0) or 0.0)
    tiene_gpu = bool(getattr(hw, "tiene_aceleracion_gpu", False))
    tipo_gpu = str(getattr(hw, "tipo_gpu_principal", "") or "").lower()
    gpu_dedicada = tiene_gpu and "integrada" not in tipo_gpu and "cpu" not in tipo_gpu

    tiene_motor = bool(GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server"))
    locales = [
        m
        for m in menu_actions.obtener_modelos_locales(ctrl.cache)
        if m.get("categoria") != "embedding"
    ]
    perfil = obtener_perfil_servidor(ctrl.cache)
    modos = perfil.get("modos") if isinstance(perfil.get("modos"), dict) else {}
    modelo_cfg = None
    for clave in ("guarida-potente", "guarida-chat", "guarida-rapido"):
        cfg = modos.get(clave) if isinstance(modos.get(clave), dict) else None
        if cfg and cfg.get("modelo_id"):
            mid = str(cfg["modelo_id"])
            mod_cat = CatalogoModelos.obtener_modelo(mid)
            modelo_cfg = {
                "id": mid,
                "nombre": str(cfg.get("nombre_legible") or (mod_cat.nombre_legible if mod_cat else mid)),
            }
            break

    est_oc = _detectar_opencode_seguro()
    opencode_conectado = bool(
        est_oc.config_global_existe
        and est_oc.modelo_actual_config
        and est_oc.modelo_actual_config.startswith("guarida/")
    )
    worker_activo = bool(getattr(ctrl, "gestor_server", None) and ctrl.gestor_server.esta_activo())
    base_url = _resolver_base_url_ctrl(ctrl)
    progreso = dict(getattr(ctrl, "_progreso_facil", None) or _estado_progreso_inicial())

    rutas = ctrl.obtener_rutas_sistema()
    espacio_gb = _espacio_libre_gb(Path(rutas.get("modelos_dir") or "."))

    consejos = generar_consejos_novato(
        hw,
        tiene_motor=tiene_motor,
        hay_modelo_local=bool(locales),
        perfil_configurado=bool(modelo_cfg),
        opencode_instalado=est_oc.instalado,
        opencode_conectado=opencode_conectado,
        worker_activo=worker_activo,
        espacio_libre_gb=espacio_gb,
    )

    if progreso.get("estado") == "en_curso":
        estado_general = "en_curso"
    elif worker_activo:
        estado_general = "worker_activo"
    elif modelo_cfg and tiene_motor and locales:
        estado_general = "listo"
    else:
        estado_general = "pendiente"

    desc_pc = (
        f"Ordenador con {ram_gb:.0f} GB de memoria y tarjeta gráfica dedicada"
        if gpu_dedicada
        else f"Ordenador con {ram_gb:.0f} GB de memoria"
    )

    from guarida_manager.os_optimizer import diagnosticar_gpu_y_tdr

    return {
        "estado_general": estado_general,
        "objetivo_configurado": str(perfil.get("objetivo") or "codigo"),
        "os_tuning": diagnosticar_gpu_y_tdr(),
        "resumen_pc": {
            "memoria_gb": round(ram_gb, 1),
            "tiene_grafica_dedicada": gpu_dedicada,
            "espacio_libre_gb": espacio_gb,
            "descripcion_simple": desc_pc,
        },
        "tiene_motor": tiene_motor,
        "worker_activo": worker_activo,
        "base_url": base_url,
        "modelo_configurado": modelo_cfg,
        "opencode": {
            "instalado": est_oc.instalado,
            "conectado": opencode_conectado,
            "modelo_actual": est_oc.modelo_actual_config,
            "ruta_config": str(est_oc.ruta_config_global),
        },
        "consejos": consejos,
        "progreso": progreso,
    }


def _construir_perfil_automatico(
    ctrl: Any,
    modelo_id: str,
    nombre_legible: str,
    tamano_gb: float,
    auto_res: Optional[dict[str, Any]] = None,
    objetivo: str = "codigo",
) -> dict[str, Any]:
    hw = ctrl._obtener_hw()
    ram_total = float(getattr(hw, "ram_total_gb", 16.0) or 16.0)
    hash_hw = str(getattr(hw, "hash_hardware", "") or "")
    af = (ctrl.cache.obtener_configuracion_optima(modelo_id, hash_hw) if hash_hw else None) or {}
    sweep = (auto_res or {}).get("sweep") or {}
    prec = (auto_res or {}).get("precision") or {}
    cam = (auto_res or {}).get("cam") or {}

    ctx_size = int(sweep.get("ctx_size") or af.get("ctx_size") or 4096)
    kv_type = str(sweep.get("kv_cache_type") or af.get("kv_cache_type") or "f16")
    tok_s = float(sweep.get("tok_s_medido") or prec.get("tok_s") or 18.0)
    temp_cam = float(cam.get("temperatura") or 0.3)
    es_redaccion = (objetivo or "codigo").strip().lower() == "redaccion"
    temps_red = resolver_temperaturas_redaccion(ctrl.cache, modelo_id, hash_hw or None)

    base_url = _resolver_base_url_ctrl(ctrl)
    mejor_potente = seleccionar_mejor_por_ranking(
        ctrl.cache, "guarida-potente", hash_hardware=hash_hw or None, ram_total_gb=ram_total
    )
    mejor_chat = seleccionar_mejor_por_ranking(
        ctrl.cache, "guarida-chat", hash_hardware=hash_hw or None, ram_total_gb=ram_total
    )
    mejor_rapido = seleccionar_mejor_por_ranking(
        ctrl.cache, "guarida-rapido", hash_hardware=hash_hw or None, ram_total_gb=ram_total
    )

    def _modo_desde(
        candidato: Optional[dict[str, Any]],
        temp_def: float,
        sys_prompt: str = "",
    ) -> dict[str, Any]:
        mid = str((candidato or {}).get("modelo_id") or modelo_id)
        nom = str((candidato or {}).get("nombre_legible") or nombre_legible or mid)
        modo_dict: dict[str, Any] = {
            "modelo_id": mid,
            "nombre_legible": nom,
            "tamano_gb": float((candidato or {}).get("tamano_gb") or tamano_gb),
            "ctx_size": int((candidato or {}).get("ctx_size") or ctx_size),
            "kv_cache_type": str((candidato or {}).get("kv_cache_type") or kv_type),
            "temperature": temp_def,
            "tok_s": float((candidato or {}).get("tok_s") or tok_s),
            "backend_url": base_url,
            "hibrido_autorizado": False,
        }
        if es_redaccion:
            modo_dict["top_p"] = temps_red["top_p"]
            modo_dict["min_p"] = temps_red["min_p"]
            modo_dict["repeat_penalty"] = temps_red["repeat_penalty"]
            if sys_prompt:
                modo_dict["system_prompt"] = sys_prompt
        return modo_dict

    return {
        "objetivo": "redaccion" if es_redaccion else "codigo",
        "modo_continuidad_libros": es_redaccion,
        "cierre_inactividad": False,
        "sin_spa": True,
        "sin_embeddings_salvo_rag": True,
        "modos": {
            "guarida-potente": _modo_desde(
                mejor_potente,
                temps_red["temperatura_redaccion"] if es_redaccion else round(min(0.4, temp_cam), 2),
                PROMPT_REDACCION_HUMANA if es_redaccion else "",
            ),
            "guarida-chat": _modo_desde(
                mejor_chat,
                temps_red["temperatura_redaccion"] if es_redaccion else 0.65,
                PROMPT_REDACCION_HUMANA if es_redaccion else "",
            ),
            "guarida-rapido": _modo_desde(
                mejor_rapido,
                temps_red["temperatura_referencia"] if es_redaccion else round(min(0.3, temp_cam), 2),
                PROMPT_REFERENCIA_RESUMEN if es_redaccion else "",
            ),
        },
    }


def ejecutar_auto_configuracion_facil(
    ctrl: Any,
    *,
    objetivo: str = "codigo",
    sincronizar_opencode: bool = True,
    en_segundo_plano: bool = True,
) -> dict[str, Any]:
    """Ejecuta de principio a fin la configuracion automatica para usuarios noveles."""

    def _actualizar(
        paso: int,
        pct: int,
        mensaje: str,
        consejo: str = "",
        estado: str = "en_curso",
        error: Optional[str] = None,
        resultado: Optional[dict[str, Any]] = None,
    ) -> None:
        ctrl._progreso_facil = {
            "estado": estado,
            "paso": paso,
            "total_pasos": 5,
            "porcentaje": pct,
            "mensaje_simple": mensaje,
            "consejo_actual": consejo,
            "error": error,
            "resultado": resultado,
        }

    def _correr() -> dict[str, Any]:
        try:
            _actualizar(
                1,
                15,
                "Analizando tu ordenador y eligiendo el mejor asistente...",
                "No toques nada, estamos midiendo tu memoria para elegir un asistente compatible.",
            )
            modelo_id, nombre_leg, tamano_gb = seleccionar_modelo_automatico(ctrl, objetivo=objetivo)
            if not modelo_id:
                raise ValueError(
                    "No encontramos un modelo adecuado para la memoria disponible en este equipo."
                )

            _actualizar(
                2,
                30,
                "Comprobando el motor de ejecución local...",
                "Si falta algún componente básico intentaremos prepararlo automáticamente.",
            )
            tiene_motor = bool(GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server"))
            if not tiene_motor:
                if not getattr(ctrl, "modo_bunker_cerrado", True):
                    try:
                        ctrl.actualizar_llama_server()
                    except Exception as _exc_ign:
                        _log_exc.debug("Excepcion controlada en inference_server/easy_setup.py: %s", _exc_ign)
                tiene_motor = bool(GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server"))

            _actualizar(
                3,
                50,
                f"Preparando el asistente '{nombre_leg}'...",
                "Si es la primera vez, se descargará una única vez y quedará guardado en tu PC.",
            )
            locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}
            if modelo_id not in locales:
                DescargadorModelos(gestor_cache=ctrl.cache).descargar_modelo(
                    modelo_id, permitir_inseguro=False
                )
                locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}

            mod_local = locales.get(modelo_id)
            if not mod_local:
                raise ValueError(f"No se pudo preparar el asistente '{nombre_leg}' en disco.")

            _actualizar(
                4,
                75,
                f"Afinando '{nombre_leg}' automáticamente para tu ordenador...",
                "Ajustamos la velocidad y la precisión sin que tengas que tocar ningún número.",
            )
            ruta_m = Path(mod_local["ruta_local"])
            menu_actions.afinar_modelo_automatico(ctrl.cache, modelo_id, ruta_m)

            auto_res: Optional[dict[str, Any]] = None
            if tiene_motor:
                try:
                    auto_res = ctrl.ejecutar_auto_completo_modelo(
                        modelo_id=modelo_id,
                        perfil="rapido",
                        nivel="quick",
                        modo_evaluacion="auto",
                        modo_cam="rapido",
                        en_segundo_plano=False,
                    )
                except Exception:
                    auto_res = None

            _actualizar(
                5,
                92,
                "Guardando tu configuración y conectando programas...",
                "Casi listo: el worker usará automáticamente esta configuración al encenderse.",
            )
            perfil = _construir_perfil_automatico(
                ctrl,
                modelo_id,
                nombre_leg or modelo_id,
                tamano_gb,
                auto_res=auto_res,
                objetivo=objetivo,
            )
            guardar_perfil_servidor(ctrl.cache, perfil)
            ctrl.cache.guardar_preferencia("modelo_activo", modelo_id)
            ctrl.modelo_activo_id = modelo_id

            opencode_res = None
            if sincronizar_opencode:
                est_oc = _detectar_opencode_seguro()
                if est_oc.instalado:
                    opencode_res = sincronizar_perfiles_opencode(
                        resolver_ruta_config_global_opencode(),
                        perfil["modos"],
                        base_url=_resolver_base_url_ctrl(ctrl),
                    )

            res_final = {
                "ok": True,
                "modelo_id": modelo_id,
                "nombre_modelo": nombre_leg or modelo_id,
                "base_url": _resolver_base_url_ctrl(ctrl),
                "opencode_sincronizado": bool(opencode_res and opencode_res.get("ok")),
                "perfil": perfil,
            }
            _actualizar(
                5,
                100,
                "¡Todo listo! Tu asistente quedó configurado automáticamente.",
                "Pulsa 'Encender servicio' y abre OpenCode o tu programa favorito.",
                estado="ok",
                resultado=res_final,
            )
            return res_final
        except Exception as exc:
            _actualizar(
                0,
                0,
                "No se pudo completar la configuración automática.",
                "Revisa el aviso mostrado abajo y vuelve a intentarlo.",
                estado="error",
                error=str(exc),
            )
            if not en_segundo_plano:
                raise
            return {"ok": False, "error": str(exc)}

    _actualizar(
        1,
        5,
        "Iniciando configuración automática...",
        "Esto solo tarda unos momentos.",
    )
    if en_segundo_plano:
        threading.Thread(target=_correr, daemon=True).start()
        return {"ok": True, "iniciado": True}
    return _correr()


def resolver_modelo_para_worker(cache: GestorCache, solo_modo: Optional[str] = None) -> Optional[str]:
    """Obtiene el modelo_id configurado en perfil_servidor o en modelo_activo."""
    perfil = obtener_perfil_servidor(cache)
    modos = perfil.get("modos") if isinstance(perfil.get("modos"), dict) else {}
    if solo_modo and solo_modo in MODOS_SERVIDOR:
        cfg = modos.get(solo_modo)
        if isinstance(cfg, dict) and cfg.get("modelo_id"):
            return str(cfg["modelo_id"]).strip()

    for clave in ("guarida-potente", "guarida-chat", "guarida-rapido"):
        cfg = modos.get(clave)
        if isinstance(cfg, dict) and cfg.get("modelo_id"):
            return str(cfg["modelo_id"]).strip()

    pref = cache.obtener_preferencia("modelo_activo", None)
    if isinstance(pref, str) and pref.strip():
        return pref.strip()
    return None


def lanzar_worker_inferencia(ctrl: Any) -> dict[str, Any]:
    """Arranca el motor local usando exactamente la configuracion guardada por el asistente."""
    mid = resolver_modelo_para_worker(ctrl.cache)
    if not mid:
        mid, _, _ = seleccionar_modelo_automatico(ctrl)
    if not mid:
        raise ValueError(
            "Todavía no hay ningún asistente configurado. Pulsa primero 'Configurar automáticamente'."
        )
    ctrl.configurar_cierre_inactividad(False)
    srv = ctrl.iniciar_motor(modelo_id=mid)
    mod_cat = CatalogoModelos.obtener_modelo(mid)
    return {
        "ok": True,
        "activo": True,
        "modelo_id": mid,
        "nombre_modelo": mod_cat.nombre_legible if mod_cat else mid,
        "base_url": _resolver_base_url_ctrl(ctrl),
        "servidor": srv,
    }


def detener_worker_inferencia(ctrl: Any) -> dict[str, Any]:
    """Detiene el worker de inferencia activo."""
    srv = ctrl.detener_motor()
    return {"ok": True, "activo": False, "servidor": srv}


def ejecutar_worker_cli_desde_perfil(
    cache: GestorCache,
    *,
    host: str = "127.0.0.1",
    port: int = 8083,
    solo_modo: Optional[str] = None,
) -> int:
    """Arranca llama-server en modo headless usando la configuracion guardada en config.db."""
    from guarida_manager.engine import GestorLlamaServer, LlamaServerConfig

    mid = resolver_modelo_para_worker(cache, solo_modo=solo_modo)
    if not mid:
        print("[GuarIdA] No hay ningun modelo configurado todavia.")
        print("[GuarIdA] Abre 'Iniciar_Asistente_Facil.bat' (o 'guarida web --facil') primero.")
        return 1

    locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(cache)}
    mod_reg = locales.get(mid)
    if not mod_reg:
        print(f"[GuarIdA] El modelo configurado '{mid}' no se encuentra en disco.")
        return 1

    binario = GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
    if not binario:
        print("[GuarIdA] No se encontro 'llama-server'. Ejecuta el Asistente Facil para prepararlo.")
        return 1

    ruta_m = Path(mod_reg["ruta_local"])
    menu_actions.afinar_modelo_automatico(cache, mid, ruta_m)
    cfg = LlamaServerConfig.desde_afinamiento(
        modelo_path=ruta_m,
        modelo_id=mid,
        binario_path=binario,
        gestor_cache=cache,
    )
    cfg.host = host
    cfg.port = int(port)
    hw = obtener_informacion_hardware()
    if hasattr(cfg, "aplicar_optimizaciones_seguras"):
        cfg.aplicar_optimizaciones_seguras(
            getattr(hw, "nucleos_logicos", None),
            ram_libre_gb=getattr(hw, "ram_libre_gb", None),
            desactivar_razonamiento_rapido=True,
        )

    gestor = GestorLlamaServer()
    gestor.iniciar_servidor(cfg)
    print(f"[GuarIdA Worker] Listo en http://{host}:{int(port)}/v1 | Modelo: {mid}")
    print("[GuarIdA Worker] Ya puedes usar OpenCode u otro software compatible. Pulsa Ctrl+C para detener.")
    try:
        while gestor.esta_activo():
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[GuarIdA Worker] Deteniendo servicio...")
    finally:
        gestor.detener_servidor()
    return 0
