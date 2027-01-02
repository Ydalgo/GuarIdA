# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Perfil permanente de hardware + motor (Nivel 1) reutilizable entre modelos y motores.

Separa los parametros que dependen exclusivamente del equipo y del binario
(backend ganador, hilos CPU, --poll, --load-mode, --repack, flags soportados/en cuarentena)
de los parametros especificos de cada modelo (ngl, KV cache, FA, batch, contexto, spec).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Optional

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA

logger = logging.getLogger("guarida.tuning.perfil_hw")

FASES_BARRIDO_LLAMA: tuple[tuple[int, str, str], ...] = (
    (1, "HW/Motor", "Perfil permanente de hardware y motor (hilos CPU, poll, modo de carga y flags)."),
    (2, "GPU (ngl)", "Reparto progresivo de capas GPU/VRAM (ngl y expertos MoE) con corte por OOM o caída de tok/s."),
    (3, "KV/FA", "FlashAttention, cuantización KV (K y V) y descarga KV a RAM (-nkvo) para equipos con poca VRAM."),
    (4, "Batch", "Tamaño de lote (batch/ubatch) progresivo para acelerar prefill y RAG sin agotar memoria."),
    (5, "Contexto", "Escalado progresivo de ventana de contexto (2048 -> 4096 -> ...) con parada temprana."),
    (6, "Flags/Valid.", "Validación real en llama-server, puerta de calidad y flags runtime (spec-type, cache-ram, reasoning)."),
)

_RE_FASE_TAG = re.compile(r"\[FASE\s+(\d+)\s*/\s*(\d+)\b", re.IGNORECASE)


def formatear_mensaje_fase(fase_idx: int, detalle: str, total_fases: int = 6) -> str:
    """Prefija un mensaje de progreso con la etiqueta canonica `[FASE X/6 · Nombre]`."""
    idx = max(1, min(int(total_fases), int(fase_idx)))
    nombre = next((n for i, n, _ in FASES_BARRIDO_LLAMA if i == idx), f"Fase {idx}")
    return f"[FASE {idx}/{int(total_fases)} · {nombre}] {detalle}"


def extraer_paso_desde_mensaje(linea: str, progreso: float, total_pasos: int = 6) -> int:
    """Extrae el numero real de paso desde `[FASE X/Y ...]` o usa respaldo acotado por progreso."""
    m = _RE_FASE_TAG.search(str(linea or ""))
    if m:
        paso = int(m.group(1))
        return max(1, min(int(total_pasos), paso))
    pct = float(progreso or 0.0)
    pct_norm = pct if pct <= 1.0 else (pct / 100.0)
    pct_norm = max(0.0, min(1.0, pct_norm))
    if pct_norm >= 0.99:
        return int(total_pasos)
    return max(1, min(int(total_pasos), int(pct_norm * int(total_pasos)) + 1))


@dataclass
class PerfilHardwareMotor:
    """Parametros globales permanentes para un par (hardware, motor, binario)."""

    motor_id: str
    hash_hardware: str
    sha256_binario: str
    version_motor: str
    backend_ganador: str = "cpu"
    threads_optimos: int = 4
    poll_optimo: Optional[int] = None
    load_mode_optimo: Optional[str] = None
    repack_optimo: bool = True
    flash_attn_preferido: Optional[bool] = None
    flags_soportados: list[str] = field(default_factory=list)
    flags_descartados: list[str] = field(default_factory=list)
    mediciones_hardware: list[dict[str, Any]] = field(default_factory=list)
    perfil_completo: bool = True
    parametros_calibrados: list[str] = field(default_factory=list)
    timestamp_utc: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def desde_dict(cls, datos: dict[str, Any]) -> "PerfilHardwareMotor":
        meds = list(datos.get("mediciones_hardware") or [])
        cal_raw = datos.get("parametros_calibrados")
        if isinstance(cal_raw, list):
            params_cal = [str(x) for x in cal_raw]
        else:
            params_cal = [str(m.get("parametro")) for m in meds if isinstance(m, dict) and m.get("parametro")]
        return cls(
            motor_id=str(datos.get("motor_id") or "llama-server"),
            hash_hardware=str(datos.get("hash_hardware") or "hw_local"),
            sha256_binario=str(datos.get("sha256_binario") or ""),
            version_motor=str(datos.get("version_motor") or ""),
            backend_ganador=str(datos.get("backend_ganador") or "cpu"),
            threads_optimos=max(1, int(datos.get("threads_optimos") or 4)),
            poll_optimo=(
                int(datos["poll_optimo"])
                if datos.get("poll_optimo") is not None
                else None
            ),
            load_mode_optimo=(
                str(datos["load_mode_optimo"]).strip()
                if datos.get("load_mode_optimo")
                else None
            ),
            repack_optimo=bool(datos.get("repack_optimo", True)),
            flash_attn_preferido=(
                bool(datos["flash_attn_preferido"])
                if datos.get("flash_attn_preferido") is not None
                else None
            ),
            flags_soportados=list(datos.get("flags_soportados") or []),
            flags_descartados=list(datos.get("flags_descartados") or []),
            mediciones_hardware=meds,
            perfil_completo=bool(datos.get("perfil_completo", True)),
            parametros_calibrados=params_cal,
            timestamp_utc=str(datos.get("timestamp_utc") or datetime.now(UTC).isoformat()),
        )


def _clave_pref_perfil_hw(motor_id: str, hash_hardware: str) -> str:
    return f"perfil_hw_motor_v2::{motor_id}::{hash_hardware}"


def _resolver_dir_datos_perfil(
    directorio_datos: Optional[Path | str],
    gestor_cache: Optional[Any],
) -> Optional[Path]:
    """Aisla la ruta de evaluacion_v2.db usando gestor_cache cuando existe (evita fugas desde mocks/tests)."""
    if directorio_datos is not None:
        return Path(directorio_datos)
    if gestor_cache is not None:
        ruta_db = getattr(gestor_cache, "ruta_db", None) or getattr(gestor_cache, "db_path", None)
        if ruta_db:
            try:
                p = Path(ruta_db)
                if p.parent and str(p.parent) not in ("", "."):
                    return p.parent
            except (TypeError, ValueError):
                return None
        return None
    return Path(DIRECTORIO_RAIZ_GUARIDA)


def cargar_perfil_hardware_motor(
    *,
    motor_id: str,
    hash_hardware: str,
    sha256_binario: str,
    gestor_cache: Optional[Any] = None,
    directorio_datos: Optional[Path | str] = None,
) -> Optional[PerfilHardwareMotor]:
    """Recupera el perfil permanente si coincide exactamente con (hardware, motor, sha256_binario)."""
    if not sha256_binario or not hash_hardware:
        return None

    # 1. Cache rapida en config.db (preferencias)
    if gestor_cache is not None and hasattr(gestor_cache, "obtener_preferencia"):
        try:
            raw = gestor_cache.obtener_preferencia(_clave_pref_perfil_hw(motor_id, hash_hardware), None)
            if isinstance(raw, dict) and str(raw.get("sha256_binario") or "") == sha256_binario:
                return PerfilHardwareMotor.desde_dict(raw)
        except Exception as exc_c:
            logger.debug("No se pudo leer perfil HW en cache (%s): %s", motor_id, exc_c)

    # 2. Tabla canonica v2_perfil_global_motor en evaluacion_v2.db
    try:
        from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2

        datos_dir = _resolver_dir_datos_perfil(directorio_datos, gestor_cache)
        if datos_dir is None:
            return None
        ruta_db = datos_dir / "evaluacion_v2.db"
        if not ruta_db.is_file():
            return None
        almacen = AlmacenEvaluacionV2(ruta_db)
        row = almacen.obtener_perfil_global_motor(sha256_binario, hash_hardware, motor_id=motor_id)
        if not row:
            return None
        med_raw = json.loads(row.get("mediciones_backends_json") or "[]")
        meta_hw: dict[str, Any] = {}
        mediciones: list[dict[str, Any]] = []
        if isinstance(med_raw, list):
            for item in med_raw:
                if isinstance(item, dict) and item.get("_tipo") == "parametros_hw_permanentes":
                    meta_hw = dict(item)
                elif isinstance(item, dict):
                    mediciones.append(item)
        if not meta_hw and motor_id == "llama-server":
            # Perfil sembrado solo por migracion/inspeccion de binario sin calibracion empirica HW aun
            return None
        return PerfilHardwareMotor(
            motor_id=motor_id,
            hash_hardware=hash_hardware,
            sha256_binario=sha256_binario,
            version_motor=str(row.get("version_motor") or ""),
            backend_ganador=str(row.get("backend_ganador") or "cpu"),
            threads_optimos=max(1, int(row.get("threads_optimos") or 4)),
            poll_optimo=(
                int(meta_hw["poll_optimo"])
                if meta_hw.get("poll_optimo") is not None
                else None
            ),
            load_mode_optimo=(
                str(meta_hw["load_mode_optimo"]).strip()
                if meta_hw.get("load_mode_optimo")
                else None
            ),
            repack_optimo=bool(meta_hw.get("repack_optimo", True)),
            flash_attn_preferido=(
                bool(meta_hw["flash_attn_preferido"])
                if meta_hw.get("flash_attn_preferido") is not None
                else None
            ),
            flags_soportados=list(json.loads(row.get("flags_soportados_json") or "[]")),
            flags_descartados=list(json.loads(row.get("flags_descartados_json") or "[]")),
            mediciones_hardware=mediciones,
            perfil_completo=bool(meta_hw.get("perfil_completo", row.get("perfil_completo", 1))),
            parametros_calibrados=list(
                meta_hw.get("parametros_calibrados")
                or [str(m.get("parametro")) for m in mediciones if isinstance(m, dict) and m.get("parametro")]
            ),
            timestamp_utc=str(row.get("timestamp_utc") or datetime.now(UTC).isoformat()),
        )
    except Exception as exc_db:
        logger.debug("No se pudo leer perfil global en evaluacion_v2.db (%s): %s", motor_id, exc_db)
        return None


def guardar_perfil_hardware_motor(
    perfil: PerfilHardwareMotor,
    *,
    gestor_cache: Optional[Any] = None,
    directorio_datos: Optional[Path | str] = None,
) -> None:
    """Persiste el perfil permanente en cache local y en `v2_perfil_global_motor`."""
    if gestor_cache is not None and hasattr(gestor_cache, "guardar_preferencia"):
        try:
            gestor_cache.guardar_preferencia(
                _clave_pref_perfil_hw(perfil.motor_id, perfil.hash_hardware),
                perfil.a_dict(),
            )
        except Exception as exc_c:
            logger.debug("No se pudo guardar perfil HW en cache (%s): %s", perfil.motor_id, exc_c)

    try:
        from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2

        datos_dir = _resolver_dir_datos_perfil(directorio_datos, gestor_cache)
        if datos_dir is None:
            return
        if not datos_dir.exists():
            datos_dir.mkdir(parents=True, exist_ok=True)
        almacen = AlmacenEvaluacionV2(datos_dir / "evaluacion_v2.db")
        mediciones_con_meta: list[dict[str, Any]] = [
            {
                "_tipo": "parametros_hw_permanentes",
                "poll_optimo": perfil.poll_optimo,
                "load_mode_optimo": perfil.load_mode_optimo,
                "repack_optimo": perfil.repack_optimo,
                "flash_attn_preferido": perfil.flash_attn_preferido,
                "perfil_completo": bool(perfil.perfil_completo),
                "parametros_calibrados": list(perfil.parametros_calibrados),
            },
            *list(perfil.mediciones_hardware),
        ]
        almacen.guardar_perfil_global_motor(
            sha256_binario=perfil.sha256_binario,
            hash_hardware=perfil.hash_hardware,
            motor_id=perfil.motor_id,
            version_motor=perfil.version_motor,
            backend_ganador=perfil.backend_ganador,
            threads_optimos=perfil.threads_optimos,
            flags_soportados=perfil.flags_soportados,
            flags_descartados=perfil.flags_descartados,
            mediciones_backends=mediciones_con_meta,
            timestamp_utc=perfil.timestamp_utc,
            perfil_completo=bool(perfil.perfil_completo),
        )
    except Exception as exc_db:
        logger.debug("No se pudo persistir perfil global en evaluacion_v2.db (%s): %s", perfil.motor_id, exc_db)
