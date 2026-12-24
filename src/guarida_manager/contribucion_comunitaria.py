# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Modulo opt-in de contribucion comunitaria anonima (metricas de hardware, modelos y tuning).

Principios de diseno:
1. Opt-in estricto: nunca envia ni exporta datos sin accion y consentimiento explicito del usuario.
2. Transparencia total: el usuario puede inspeccionar el JSON exacto antes de enviarlo y auditar
   este mismo archivo fuente en el repositorio.
3. Cero datos personales (PII): excluye rutas locales, nombres de usuario/equipo, chats,
   proyectos, datos clinicos, IPs y secretos.
"""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import json
import os
import platform
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.cache import GestorCache
from guarida_manager.downloader.binaries import GestorBinariosLlama
from guarida_manager.hardware import InformacionHardware, obtener_informacion_hardware

REPO_GITHUB_COMUNIDAD = "ydalgo/GuarIdA"
ENV_URL_COLECTOR_COMUNIDAD = "GUARIDA_COMUNIDAD_URL"
DIRECTORIO_CONTRIBUCIONES = DIRECTORIO_RAIZ_GUARIDA / "contribuciones"

MENSAJE_TRANSPARENCIA_COMUNIDAD = (
    "Si lo deseas, puedes compartir de forma totalmente voluntaria y anonima las metricas de "
    "rendimiento de tu hardware y configuraciones optimas para ayudar a que GuarIdA sea mas rapido "
    "y universal. No se incluye ningun dato personal, ni rutas, ni chats, ni proyectos. "
    "Puedes revisar el payload exacto aqui abajo y auditar el codigo fuente en "
    "src/guarida_manager/contribucion_comunitaria.py."
)


def construir_paquete_contribucion(
    gestor_cache: GestorCache,
    hw: Optional[InformacionHardware] = None,
    version_llama: Optional[str] = None,
) -> dict[str, Any]:
    """Construye el payload JSON anonimo con hardware, modelos calibrados y puntuaciones."""
    info_hw = hw or obtener_informacion_hardware()

    hardware_anonimo = {
        "sistema_operativo": platform.system(),
        "arquitectura": platform.machine(),
        "modelo_cpu": info_hw.modelo_cpu,
        "nucleos_fisicos": info_hw.nucleos_fisicos,
        "nucleos_logicos": info_hw.nucleos_logicos,
        "ram_total_gb": round(float(info_hw.ram_total_gb), 2),
        "tiene_aceleracion_gpu": bool(info_hw.tiene_aceleracion_gpu),
        "nombre_gpu_principal": info_hw.nombre_gpu_principal,
        "tipo_gpu_principal": info_hw.tipo_gpu_principal,
        "gtt_disponible_gb": round(float(info_hw.gtt_disponible_gb), 2),
        "hash_hardware": info_hw.hash_hardware,
    }

    modelos_instalados: list[str] = []
    configs_optimas: list[dict[str, Any]] = []
    benchmarks_emb: list[dict[str, Any]] = []

    with gestor_cache.sesion_config() as conn:
        filas_mod = conn.execute(
            "SELECT id, estado FROM modelos WHERE estado IN ('descargado', 'en_disco', 'verificado');"
        ).fetchall()
        modelos_instalados = sorted({str(f["id"]) for f in filas_mod})

        filas_opt = conn.execute(
            """
            SELECT modelo_id, n_gpu_layers, ctx_size, batch_size, kv_cache_tipo, tok_s_medido,
                   gtt_pico_mb, precision_pct, es_recomendada, threads, ubatch_size,
                   flash_attn, extra_args_json
            FROM configuraciones_optimas
            WHERE hash_hardware = ? AND es_recomendada = 1
            ORDER BY tok_s_medido DESC;
            """,
            (info_hw.hash_hardware,),
        ).fetchall()
        for f in filas_opt:
            configs_optimas.append({
                "modelo_id": str(f["modelo_id"]),
                "n_gpu_layers": int(f["n_gpu_layers"]),
                "ctx_size": int(f["ctx_size"]),
                "batch_size": int(f["batch_size"]),
                "kv_cache_tipo": str(f["kv_cache_tipo"] or "f16"),
                "tok_s_medido": round(float(f["tok_s_medido"] or 0.0), 2),
                "gtt_pico_mb": round(float(f["gtt_pico_mb"] or 0.0), 2),
                "precision_pct": round(float(f["precision_pct"]), 2) if f["precision_pct"] is not None else None,
                "threads": f["threads"],
                "ubatch_size": f["ubatch_size"],
                "flash_attn": f["flash_attn"],
                "extra_args": json.loads(f["extra_args_json"]) if f["extra_args_json"] else [],
            })

        try:
            filas_emb = conn.execute(
                """
                SELECT modelo_id, top1_pct, recall3_pct, mrr_pct, score_global, frag_s
                FROM benchmarks_embeddings
                WHERE hash_hardware = ?
                ORDER BY score_global DESC;
                """,
                (info_hw.hash_hardware,),
            ).fetchall()
            for e in filas_emb:
                benchmarks_emb.append({
                    "modelo_id": str(e["modelo_id"]),
                    "top1_pct": round(float(e["top1_pct"] or 0.0), 2),
                    "recall3_pct": round(float(e["recall3_pct"] or 0.0), 2),
                    "mrr_pct": round(float(e["mrr_pct"] or 0.0), 2),
                    "score_global": round(float(e["score_global"] or 0.0), 2),
                    "frag_s": round(float(e["frag_s"] or 0.0), 2),
                })
        except Exception as _exc_ign:
            _log_exc.debug("Excepcion controlada en contribucion_comunitaria.py: %s", _exc_ign)

    return {
        "esquema": "guarida-community-telemetry-v1",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "version_llama": version_llama or GestorBinariosLlama.BUILD_PREDETERMINADO,
        "hardware": hardware_anonimo,
        "modelos_instalados_ids": modelos_instalados,
        "configuraciones_optimas": configs_optimas,
        "benchmarks_embeddings": benchmarks_emb,
        "garantia_privacidad": {
            "sin_datos_personales": True,
            "sin_rutas_locales": True,
            "sin_chats_ni_proyectos": True,
            "codigo_auditable": "src/guarida_manager/contribucion_comunitaria.py",
        },
    }


def generar_url_issue_github(paquete: dict[str, Any], repo: str = REPO_GITHUB_COMUNIDAD) -> str:
    """Genera un enlace pre-rellenado de GitHub Issue para compartir metricas sin servidor propio."""
    hw = paquete.get("hardware", {})
    titulo = (
        f"[Comunidad] Metricas {hw.get('tipo_gpu_principal', 'CPU')} · "
        f"{hw.get('nombre_gpu_principal', hw.get('modelo_cpu', 'Hardware'))}"
    )
    cuerpo = (
        "### Contribucion voluntaria y anonima de metricas GuarIdA\n\n"
        "```json\n"
        f"{json.dumps(paquete, ensure_ascii=False, indent=2)}\n"
        "```\n"
    )
    qs = urllib.parse.urlencode({"title": titulo[:120], "body": cuerpo[:5500]})
    return f"https://github.com/{repo}/issues/new?{qs}"


def enviar_contribucion_comunitaria(
    gestor_cache: GestorCache,
    consentimiento_explicito: bool,
    hw: Optional[InformacionHardware] = None,
    url_colector: Optional[str] = None,
    directorio_export: Optional[Path] = None,
    sender_http: Optional[Callable[[str, dict[str, Any]], int]] = None,
) -> dict[str, Any]:
    """Exporta y opcionalmente envia el paquete anonimo tras consentimiento explicito del usuario."""
    if not consentimiento_explicito:
        raise ValueError("Se requiere consentimiento explicito del usuario para compartir metricas.")

    paquete = construir_paquete_contribucion(gestor_cache=gestor_cache, hw=hw)
    dir_out = Path(directorio_export) if directorio_export else DIRECTORIO_CONTRIBUCIONES
    dir_out.mkdir(parents=True, exist_ok=True)
    hw_hash = str(paquete["hardware"].get("hash_hardware") or "anon")[:12]
    archivo_out = dir_out / f"contribucion_{hw_hash}.json"
    archivo_out.write_text(json.dumps(paquete, ensure_ascii=False, indent=2), encoding="utf-8")

    destino_url = (url_colector or os.environ.get(ENV_URL_COLECTOR_COMUNIDAD, "")).strip()
    enviado_http = False
    codigo_http: Optional[int] = None
    error_http: Optional[str] = None

    if destino_url:
        if not destino_url.startswith("https://"):
            raise ValueError("El endpoint comunitario debe usar HTTPS.")

        def _post_json(u: str, payload: dict[str, Any]) -> int:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                u,
                data=data,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "GuarIdA-Community-OptIn/1.0",
                },
            )
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                return int(resp.status)

        try:
            codigo_http = (sender_http or _post_json)(destino_url, paquete)
            enviado_http = 200 <= codigo_http < 300
        except Exception as exc:
            error_http = str(exc)

    return {
        "ok": True,
        "archivo_exportado": str(archivo_out),
        "enviado_http": enviado_http,
        "codigo_http": codigo_http,
        "error_http": error_http,
        "url_github_issue": generar_url_issue_github(paquete),
        "paquete": paquete,
    }
