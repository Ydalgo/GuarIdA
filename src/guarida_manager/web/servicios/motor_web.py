# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Arranque y gestion del motor de inferencia local para `web/server.py`."""

from __future__ import annotations

import logging
import secrets
import time
from pathlib import Path
from typing import Any, Optional

from guarida_manager import DIRECTORIO_LOGS, menu_actions
from guarida_manager.comun.constantes import PUERTO_LLAMA_DEFECTO
from guarida_manager.chat import (
    ClienteTensoresChat,
    _es_error_bind_puerto,
    _esperar_servidor_chat,
    _leer_log_desde,
    _sincronizar_puerto,
    _tamano_archivo_seguro,
)
from guarida_manager.downloader.models import CatalogoModelos, DescargadorModelos
from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.engine.client import ClienteLlamaOffline
from guarida_manager.engine.server import (
    LlamaServerConfig,
    asegurar_puerto_disponible,
    es_error_vulkan_device_lost,
    puerto_esta_disponible,
)

logger = logging.getLogger("guarida.web.motor_web")


def iniciar_motor_ctrl(
    ctrl: Any,
    modelo_id: str,
    motor_emb_id: Optional[str] = None,
) -> dict[str, Any]:
    """Descarga si falta y arranca llama-server (o motor PyTorch/Safetensors) para el modelo."""
    if not modelo_id:
        raise ValueError("Se requiere 'modelo_id'.")

    with ctrl._lock_motor:
        if ctrl.modelo_activo_id and ctrl.modelo_activo_id != modelo_id:
            if hasattr(ctrl, "_estados_cache_sesion") and isinstance(ctrl._estados_cache_sesion, dict):
                ctrl._estados_cache_sesion.clear()
        ctrl._consola(f"Preparando motor de inferencia para '{modelo_id}'...", "MOTOR")
        try:
            from guarida_manager.os_optimizer import liberar_memoria_previa_carga

            liberar_memoria_previa_carga()
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en web/servicios/motor_web.py: %s", _exc_ign)
        ctrl._asegurar_rag_clinico_si_aplica([modelo_id])
        locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}
        if modelo_id not in locales:
            ctrl._consola(f"Modelo '{modelo_id}' no está en disco; descargando...", "DESCARGA")
            DescargadorModelos(gestor_cache=ctrl.cache).descargar_modelo(
                modelo_id, permitir_inseguro=False
            )
            locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}

        mod_reg = locales.get(modelo_id)
        if not mod_reg:
            raise ValueError(f"Modelo '{modelo_id}' no disponible en disco.")

        ruta_m = Path(mod_reg["ruta_local"])
        # Verificacion preventiva por cabecera GGUF / formato: evita lanzar ASR/Difusion/OCR/mllama/ONNX en llama-server
        if ruta_m.suffix.lower() == ".onnx":
            raise ValueError(
                f"El modelo '{modelo_id}' está en formato ONNX (.onnx) y aún no tiene runner ONNX Runtime integrado; no puede ejecutarse con llama-server."
            )
        try:
            from guarida_manager.motores.clasificador_gguf import clasificar_modelo_preventivo

            clasif = clasificar_modelo_preventivo(
                modelo_id,
                ruta_local=str(ruta_m) if ruta_m.is_file() else None,
            )
            if not clasif.get("compatible_llama_server", True):
                motor_req = clasif.get("motor_requerido") or "motor especializado"
                motivo_c = clasif.get("motivo_incompatibilidad") or "arquitectura incompatible con llama-server"
                raise ValueError(
                    f"El modelo '{modelo_id}' requiere '{motor_req}' ({motivo_c}). Descarga/configura su motor dedicado antes de iniciarlo."
                )
        except ValueError:
            raise
        except Exception as _exc_cl:
            logger.debug("Clasificacion preventiva omitida para '%s': %s", modelo_id, _exc_cl)

        es_tensores = (
            ruta_m.suffix.lower() in (".safetensors", ".bin", ".pt")
            or ruta_m.is_dir()
            or "safetensors" in modelo_id.lower()
        )

        if es_tensores:
            if ctrl.gestor_server.esta_activo():
                ctrl.gestor_server.detener_servidor()
            cli_tensores = ClienteTensoresChat(ruta_m, modelo_id)
            cli_tensores.cargar()
            ctrl.cliente = cli_tensores
        else:
            binario = GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
            if not binario:
                raise RuntimeError(
                    "No se encontró el binario 'llama-server'. Descárgalo primero desde el búnker."
                )

            if hasattr(ctrl.cliente, "liberar_memoria"):
                try:
                    ctrl.cliente.liberar_memoria()
                except Exception as _exc_ign:
                    logger.debug("Excepcion controlada en web/servicios/motor_web.py: %s", _exc_ign)
                ctrl.cliente = ClienteLlamaOffline(timeout=300.0)

            if ctrl.gestor_server.esta_activo():
                ctrl.gestor_server.detener_servidor()
                time.sleep(0.5)

            menu_actions.afinar_modelo_automatico(ctrl.cache, modelo_id, ruta_m)
            clave_api = secrets.token_urlsafe(32)
            mod_cat = CatalogoModelos.obtener_modelo(modelo_id)
            es_embedding = bool(
                (mod_cat and mod_cat.categoria == "embedding")
                or any(tok in modelo_id.lower() for tok in ("embed", "bge-", "minilm"))
            )
            cfg = LlamaServerConfig.desde_afinamiento(
                modelo_path=ruta_m,
                modelo_id=modelo_id,
                binario_path=binario,
                gestor_cache=ctrl.cache,
                api_key=clave_api,
            )
            if es_embedding:
                cfg = LlamaServerConfig(
                    modelo_path=ruta_m,
                    binario_path=binario,
                    host=cfg.host,
                    port=cfg.port,
                    n_gpu_layers=cfg.n_gpu_layers,
                    ctx_size=max(2048, int(getattr(cfg, "ctx_size", 2048) or 2048)),
                    batch_size=max(512, int(getattr(cfg, "batch_size", 512) or 512)),
                    ubatch_size=max(512, int(getattr(cfg, "ubatch_size", 512) or 512)),
                    threads=int(getattr(cfg, "threads", 4) or 4),
                    embedding=True,
                    api_key=clave_api,
                    cache_reuse=None,
                    spec_type=None,
                )
            else:
                # Auto-emparejar proyector visual --mmproj si existe junto al GGUF para modelos VL
                if ruta_m.is_file() and getattr(cfg, "mmproj_path", None) is None:
                    stem_low = ruta_m.stem.lower()
                    for cand_mm in sorted(ruta_m.parent.glob("*mmproj*.gguf")):
                        mm_low = cand_mm.stem.lower()
                        if stem_low.split("-")[0] in mm_low or modelo_id.lower().split("-")[0] in mm_low:
                            cfg.mmproj_path = str(cand_mm)
                            break
                hw_info = ctrl._obtener_hw()
                if hasattr(cfg, "aplicar_optimizaciones_seguras"):
                    cfg.aplicar_optimizaciones_seguras(
                        getattr(hw_info, "nucleos_logicos", None),
                        ram_libre_gb=getattr(hw_info, "ram_libre_gb", None),
                        desactivar_razonamiento_rapido=False,
                    )
            host_cfg = cfg.host if isinstance(getattr(cfg, "host", None), str) else "127.0.0.1"
            port_cfg = (
                cfg.port
                if isinstance(getattr(cfg, "port", None), int) and not isinstance(cfg.port, bool)
                else PUERTO_LLAMA_DEFECTO
            )
            if not puerto_esta_disponible(host_cfg, port_cfg):
                ctrl.gestor_server.terminar_procesos_huerfanos("llama-server")
                time.sleep(0.3)
                port_cfg = asegurar_puerto_disponible(host_cfg, port_cfg)
            _sincronizar_puerto(cfg, ctrl.cliente, host_cfg, port_cfg)
            ctrl.cliente.api_key = clave_api

            try:
                tam_modelo_gb = Path(ruta_m).stat().st_size / (1024**3)
            except OSError:
                tam_modelo_gb = 0.0
            # Margen amplio para modelos grandes (ej. 22B ~13 GB en CPU/fallback): 15s base + 9s/GB (tope 300s).
            intentos_carga = max(60, min(600, int(tam_modelo_gb * 18) + 30))

            ruta_log_srv = DIRECTORIO_LOGS / "llama-server.log"
            offset_log = _tamano_archivo_seguro(ruta_log_srv)
            ctrl._consola(
                f"Arrancando llama-server ({host_cfg}:{port_cfg}) · GPU layers={cfg.n_gpu_layers} · ctx={cfg.ctx_size} · KV={cfg.kv_cache_type}",
                "MOTOR",
            )
            ctrl.gestor_server.iniciar_servidor(cfg, ruta_log=ruta_log_srv)
            arranco_ok = _esperar_servidor_chat(
                ctrl.gestor_server, ctrl.cliente, intentos=intentos_carga
            )

            if not arranco_ok:
                detalle_intento = _leer_log_desde(ruta_log_srv, offset_log)
                if _es_error_bind_puerto(detalle_intento):
                    ctrl._consola(f"Puerto {port_cfg} ocupado; reintentando en puerto alternativo...", "MOTOR")
                    ctrl.gestor_server.detener_servidor()
                    time.sleep(0.3)
                    port_cfg = asegurar_puerto_disponible(
                        host_cfg, port_cfg + 1, excluir={port_cfg}
                    )
                    _sincronizar_puerto(cfg, ctrl.cliente, host_cfg, port_cfg)
                    offset_log = _tamano_archivo_seguro(ruta_log_srv)
                    ctrl.gestor_server.iniciar_servidor(cfg, ruta_log=ruta_log_srv)
                    arranco_ok = _esperar_servidor_chat(
                        ctrl.gestor_server, ctrl.cliente, intentos=intentos_carga
                    )

            if (
                not arranco_ok
                and (
                    (
                        isinstance(getattr(cfg, "n_gpu_layers", None), int)
                        and not isinstance(cfg.n_gpu_layers, bool)
                        and cfg.n_gpu_layers > 0
                    )
                    or any(
                        k in (detalle_intento or "").lower()
                        for k in ("vulkan_host", "cpu_repack", "unable to allocate")
                    )
                    or es_error_vulkan_device_lost(detalle_intento)
                )
            ):
                offset_log = _tamano_archivo_seguro(ruta_log_srv)
                arranco_ok = ctrl._reiniciar_motor_modo_seguro_cpu(
                    modelo_id,
                    motivo=f"Fallo en modo GPU/Vulkan para '{modelo_id}'",
                    cfg=cfg,
                    ruta_log_srv=ruta_log_srv,
                    intentos_carga=intentos_carga,
                    persistir_cache=False,
                )

            if not arranco_ok:
                detalle_err = (
                    _leer_log_desde(ruta_log_srv, offset_log)
                    or _leer_log_desde(ruta_log_srv, 0)
                )
                poll_code = ctrl.gestor_server.proceso.poll() if ctrl.gestor_server.proceso else None
                code = poll_code if poll_code is not None else "Timeout"
                ctrl.gestor_server.detener_servidor()
                ctrl._consola(
                    f"No se pudo iniciar llama-server para '{modelo_id}' (código {code}).",
                    "ERROR",
                )
                raise RuntimeError(
                    f"No se pudo iniciar llama-server para '{modelo_id}' (código {code}). {detalle_err}"
                )

        ctrl.modelo_activo_id = modelo_id
        if motor_emb_id:
            ctrl.motor_emb_id = motor_emb_id
        ctrl._invalidar_caches_modelos()
        ctrl._consola(f"Motor listo y escuchando para '{modelo_id}'.", "MOTOR")

    return ctrl.obtener_estado_sistema()["servidor"]


def reiniciar_motor_modo_seguro_cpu_ctrl(
    ctrl: Any,
    modelo_id: str,
    motivo: str,
    cfg: Optional[LlamaServerConfig] = None,
    ruta_log_srv: Optional[Path] = None,
    intentos_carga: int = 60,
    persistir_cache: bool = False,
) -> bool:
    """Reinicia llama-server en modo seguro CPU puro (-ngl 0 -dev none --no-repack -nkvo)."""
    import json
    from datetime import datetime, timezone

    cfg_obj = cfg or getattr(ctrl.gestor_server, "config_activa", None)
    if cfg_obj is None:
        return False
    if hasattr(cfg_obj, "esta_en_modo_seguro_cpu") and cfg_obj.esta_en_modo_seguro_cpu():
        return False

    ctrl._consola(
        f"{motivo}; reintentando en modo seguro CPU puro (-dev none --no-repack)...",
        "MOTOR",
    )
    ctrl.gestor_server.detener_servidor()
    time.sleep(0.5)
    host_cfg = cfg_obj.host if isinstance(getattr(cfg_obj, "host", None), str) else "127.0.0.1"
    port_cfg = (
        cfg_obj.port
        if isinstance(getattr(cfg_obj, "port", None), int) and not isinstance(cfg_obj.port, bool)
        else PUERTO_LLAMA_DEFECTO
    )
    port_cfg = asegurar_puerto_disponible(host_cfg, port_cfg)
    _sincronizar_puerto(cfg_obj, ctrl.cliente, host_cfg, port_cfg)
    if hasattr(cfg_obj, "aplicar_modo_seguro_cpu"):
        cfg_obj.aplicar_modo_seguro_cpu()
    ruta_log = ruta_log_srv or (DIRECTORIO_LOGS / "llama-server.log")
    ctrl.gestor_server.iniciar_servidor(cfg_obj, ruta_log=ruta_log)
    arranco_ok = _esperar_servidor_chat(
        ctrl.gestor_server, ctrl.cliente, intentos=intentos_carga
    )
    if arranco_ok and persistir_cache and modelo_id:
        try:
            from guarida_manager.cache import ConfiguracionOptimaRegistro

            hw = ctrl._obtener_hw()
            ctrl.cache.guardar_configuracion_optima(
                ConfiguracionOptimaRegistro(
                    modelo_id=modelo_id,
                    hash_hardware=hw.hash_hardware,
                    n_gpu_layers=0,
                    ctx_size=int(getattr(cfg_obj, "ctx_size", 2048) or 2048),
                    batch_size=int(getattr(cfg_obj, "batch_size", 256) or 256),
                    kv_cache_tipo=str(getattr(cfg_obj, "kv_cache_type", "f16") or "f16"),
                    tok_s_medido=0.0,
                    gtt_pico_mb=0.0,
                    fecha_afinamiento=datetime.now(timezone.utc).isoformat(),
                    motivo_descarte_o_nota="Fallback automatico a modo seguro CPU tras ErrorDeviceLost en Vulkan",
                    es_recomendada=True,
                    threads=getattr(cfg_obj, "threads", None),
                    ubatch_size=getattr(cfg_obj, "ubatch_size", None),
                    flash_attn=0,
                    extra_args_json=json.dumps(list(getattr(cfg_obj, "extra_args", []) or [])),
                )
            )
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en motor_web.py: %s", _exc_ign)
    return arranco_ok
