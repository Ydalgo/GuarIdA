# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio de telemetria rapida y estado consolidado del sistema para `web/server.py`."""

from __future__ import annotations

from dataclasses import asdict
import os
import shutil
from typing import Any, Optional

import psutil

from guarida_manager import menu_actions
from guarida_manager.chat import obtener_parejas_recomendadas
from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.hardware import recomendar_motores_por_hardware
from guarida_manager.motor_contexto_hibrido import determinar_perfil_hardware_rag
from guarida_manager.telemetry import MetricasTelemetria


def capturar_telemetria_rapida(hw: Any) -> MetricasTelemetria:
    """Captura telemetría del sistema sin invocar subprocesos externos en cada sondeo."""
    cpu = psutil.cpu_percent(interval=None)
    vm = psutil.virtual_memory()
    ram_usada = (vm.total - vm.available) / (1024 ** 3)
    ram_total = vm.total / (1024 ** 3)
    ram_pct = vm.percent

    vram_total = hw.gtt_disponible_gb if hw.tiene_aceleracion_gpu else 0.0
    vram_usada = min(vram_total, ram_usada * 0.4) if vram_total > 0 else 0.0

    temp: Optional[float] = None
    try:
        if hasattr(psutil, "sensors_temperatures"):
            temps = psutil.sensors_temperatures()
            if temps:
                for entradas in temps.values():
                    for entrada in entradas:
                        if entrada.current and entrada.current > 0:
                            temp = float(entrada.current)
                            break
                    if temp is not None:
                        break
    except Exception:
        temp = None

    try:
        du = shutil.disk_usage(os.getcwd())
        disco_total = du.total / (1024 ** 3)
        disco_usado = du.used / (1024 ** 3)
        disco_libre = du.free / (1024 ** 3)
        disco_pct = (du.used / du.total * 100.0) if du.total > 0 else 0.0
    except Exception:
        disco_total = disco_usado = disco_libre = disco_pct = 0.0

    return MetricasTelemetria(
        cpu_pct=round(cpu, 1),
        ram_usada_gb=round(ram_usada, 2),
        ram_total_gb=round(ram_total, 2),
        ram_pct=round(ram_pct, 1),
        vram_usada_gb=round(vram_usada, 2),
        vram_total_gb=round(vram_total, 2),
        temperatura_c=temp,
        es_critica=temp is not None and temp >= 82.0,
        disco_usado_gb=round(disco_usado, 1),
        disco_total_gb=round(disco_total, 1),
        disco_pct=round(disco_pct, 1),
        disco_libre_gb=round(disco_libre, 1),
        gpu_nombre=hw.nombre_gpu_principal or "CPU",
        gpu_tipo=hw.tipo_gpu_principal or "CPU",
        nucleos_cpu=f"{hw.nucleos_fisicos}C / {hw.nucleos_logicos}T",
    )


def obtener_estado_sistema_ctrl(
    ctrl: Any,
    cliente_disponible_fn: Optional[Any] = None,
) -> dict[str, Any]:
    """Devuelve el estado consolidado de hardware, telemetría, motor, parejas y privacidad."""
    hw = ctrl._obtener_hw()
    tel = ctrl._capturar_telemetria_rapida(hw)
    tier = menu_actions.estimar_conjunto_modelos_optimo(hw)
    estado_srv = dict(ctrl.gestor_server.obtener_estado())
    estado_srv["disponible_http"] = (
        bool(cliente_disponible_fn(ctrl.cliente)) if callable(cliente_disponible_fn) else False
    )
    estado_srv["base_url"] = getattr(ctrl.cliente, "base_url", None)
    estado_srv["modelo_activo_id"] = ctrl.modelo_activo_id
    estado_srv["motor_emb_id"] = ctrl.motor_emb_id
    estado_srv["llama_server_instalado"] = bool(
        GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
    )
    if ctrl._parejas_cache is None:
        ctrl._parejas_cache = obtener_parejas_recomendadas(ctrl.cache)

    return {
        "hardware": {
            "modelo_cpu": hw.modelo_cpu,
            "nucleos_fisicos": hw.nucleos_fisicos,
            "nucleos_logicos": hw.nucleos_logicos,
            "ram_total_gb": round(hw.ram_total_gb, 2),
            "tiene_aceleracion_gpu": hw.tiene_aceleracion_gpu,
            "nombre_gpu_principal": hw.nombre_gpu_principal,
            "tipo_gpu_principal": hw.tipo_gpu_principal,
            "gtt_disponible_gb": round(hw.gtt_disponible_gb, 2),
            "memoria_extrema_forzable_gb": round(hw.memoria_extrema_forzable_gb, 2),
            "hash_hardware": hw.hash_hardware,
        },
        "telemetria": asdict(tel),
        "tier": tier,
        "motores_recomendados": recomendar_motores_por_hardware(hw),
        "servidor": estado_srv,
        "parejas_recomendadas": ctrl._parejas_cache,
        "modelos_locales": menu_actions.obtener_modelos_locales(ctrl.cache),
        "mantenimiento": ctrl._ultimo_mantenimiento,
        "actualizaciones": ctrl._ultimas_actualizaciones,
        "privacidad": {
            "modo": ctrl.proyectos.sanitizador.modo,
            "eventos_hmac": len(ctrl.proyectos.sanitizador.historial_auditoria),
        },
        "bunker": ctrl.obtener_estado_bunker(),
        "cierre_inactividad_activo": ctrl.obtener_cierre_inactividad_activo(),
        "perfil_rag": determinar_perfil_hardware_rag(hw).a_dict(),
    }
