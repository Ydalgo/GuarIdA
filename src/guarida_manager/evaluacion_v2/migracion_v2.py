# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Migracion segura e idempotente v0.x / v1.x -> v2 para actualizaciones en otros ordenadores (ADR-073).

Garantias:
- Soporta instalaciones limpias, antiguas (v0.x sin tablas v1) y v1 completas sin romper nunca.
- Nunca borra ni corrompe `config.db` ni `metricas_especialidades.db` del usuario.
- Nunca importa puntuaciones dudosas de `v1` dentro de `evaluacion_v2.db` (`datos_calidad_migrados = 0`).
- Crea respaldo append-only en `datos/archivo_v1_legacy/` (DBs + manifiesto JSON) y registra el aviso para la UI.
- Opcionalmente siembra `v2_perfil_global_motor` SOLO con capacidades verificadas por SHA-256 + `--help` del binario real.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import sqlite3
import subprocess
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2
from guarida_manager.tuning.adaptador_dinamico import descubrir_flags_desde_help

logger = logging.getLogger("guarida.evaluacion_v2.migracion")


def _ensure_tabla_migracion(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS v2_estado_migracion (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            migrado_desde_v1 INTEGER NOT NULL,
            filas_v1_archivadas INTEGER NOT NULL DEFAULT 0,
            ruta_backup_v1 TEXT,
            motivo TEXT NOT NULL,
            aviso_usuario TEXT NOT NULL,
            fecha_utc TEXT NOT NULL,
            version_origen_detectada TEXT NOT NULL DEFAULT 'desconocida',
            filas_config_v1 INTEGER NOT NULL DEFAULT 0,
            ruta_backup_config_v1 TEXT,
            ruta_manifiesto TEXT,
            perfil_global_sembrado INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(v2_estado_migracion)").fetchall()}
    migraciones_cols = [
        ("version_origen_detectada", "TEXT NOT NULL DEFAULT 'desconocida'"),
        ("filas_config_v1", "INTEGER NOT NULL DEFAULT 0"),
        ("ruta_backup_config_v1", "TEXT"),
        ("ruta_manifiesto", "TEXT"),
        ("perfil_global_sembrado", "INTEGER NOT NULL DEFAULT 0"),
    ]
    for nombre_col, ddl in migraciones_cols:
        if nombre_col not in cols:
            conn.execute(f"ALTER TABLE v2_estado_migracion ADD COLUMN {nombre_col} {ddl}")


def _listar_tablas_sqlite(ruta_db: Path) -> set[str]:
    if not ruta_db.is_file() or ruta_db.stat().st_size == 0:
        return set()
    try:
        with closing(sqlite3.connect(str(ruta_db), timeout=5.0)) as conn:
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            return {str(r[0]) for r in rows}
    except (sqlite3.Error, OSError) as exc:
        logger.debug("No se pudieron listar tablas en %s: %s", ruta_db, exc)
        return set()


def _contar_tabla_seguro(ruta_db: Path, tabla: str) -> int:
    tablas = _listar_tablas_sqlite(ruta_db)
    if tabla not in tablas:
        return 0
    try:
        with closing(sqlite3.connect(str(ruta_db), timeout=5.0)) as conn:
            row = conn.execute(f'SELECT COUNT(*) FROM "{tabla}"').fetchone()
            return int(row[0]) if row else 0
    except (sqlite3.Error, OSError) as exc:
        logger.debug("Error contando filas en %s.%s: %s", ruta_db.name, tabla, exc)
        return 0


def _calcular_sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def detectar_binario_llama_instalado(raiz_proyecto: Path) -> Path | None:
    """Localiza el ejecutable activo de llama-server si existe junto al directorio de datos."""
    candidatos = [
        raiz_proyecto / "binarios" / "gpu" / "llama-server.exe",
        raiz_proyecto / "binarios" / "cpu" / "llama-server.exe",
        raiz_proyecto / "binarios" / "gpu" / "llama-server",
        raiz_proyecto / "binarios" / "cpu" / "llama-server",
    ]
    for cand in candidatos:
        if cand.is_file() and cand.stat().st_size > 0:
            return cand
    return None


def inspeccionar_binario_llama_real(ruta_binario: Path) -> dict[str, Any] | None:
    """Lee SHA-256, version y flags reales desde `--version` y `--help` del binario en disco."""
    if not ruta_binario.is_file():
        return None
    try:
        sha256 = _calcular_sha256_archivo(ruta_binario)
        ver_proc = subprocess.run(
            [str(ruta_binario), "--version"],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
        ver_out = ((ver_proc.stdout or "") + "\n" + (ver_proc.stderr or "")).strip()
        m_ver = re.search(r"version:\s*([^\r\n]+)", ver_out, flags=re.IGNORECASE)
        version_str = m_ver.group(1).strip() if m_ver else (ver_out.splitlines()[0].strip() if ver_out else "desconocida")

        help_proc = subprocess.run(
            [str(ruta_binario), "--help"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        help_out = (help_proc.stdout or "") + "\n" + (help_proc.stderr or "")
        flags_map = descubrir_flags_desde_help(help_out)
        if not flags_map:
            return None
        return {
            "ruta": str(ruta_binario),
            "sha256_binario": sha256,
            "version_motor": version_str[:120],
            "flags_soportados": sorted(flags_map.keys()),
            "help_texto": help_out,
        }
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("No se pudo inspeccionar binario %s: %s", ruta_binario, exc)
        return None


def _resolver_hash_hardware_migracion(hash_hardware: str | None) -> str:
    if hash_hardware and str(hash_hardware).strip():
        return str(hash_hardware).strip()
    try:
        from guarida_manager.hardware import obtener_informacion_hardware

        hw = obtener_informacion_hardware()
        if hw and getattr(hw, "hash_hardware", None):
            return str(hw.hash_hardware)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        logger.debug("Fallback hash_hardware en migracion_v2: %s", exc)
    return "hw_pendiente_deteccion"


def _detectar_version_origen(
    *,
    ruta_metricas_v1: Path,
    filas_v1: int,
    ruta_config_v1: Path,
    tablas_config: set[str],
    filas_config_opt: int,
) -> str:
    if filas_v1 > 0 or ("capacidades_binario" in tablas_config and filas_config_opt > 0):
        return "v1_legacy"
    if ruta_config_v1.is_file() and tablas_config:
        return "v0_legacy"
    if ruta_metricas_v1.is_file():
        return "v1_vacia"
    return "instalacion_limpia"


def ejecutar_migracion_segura_v1_a_v2(
    directorio_datos: Path | str,
    *,
    ruta_db_v2: Path | str | None = None,
    ruta_binario_llama: Path | str | None = None,
    hash_hardware: str | None = None,
    inspeccionar_binario: bool = True,
) -> dict[str, Any]:
    """Archiva de forma segura los datos v0.x/v1.x sin contaminar evaluacion_v2.db (100% idempotente)."""
    datos_dir = Path(directorio_datos)
    datos_dir.mkdir(parents=True, exist_ok=True)
    db_v2_path = Path(ruta_db_v2) if ruta_db_v2 is not None else (datos_dir / "evaluacion_v2.db")
    almacen = AlmacenEvaluacionV2(db_v2_path)

    with closing(almacen._conectar()) as conn:
        _ensure_tabla_migracion(conn)
        conn.commit()
        existente = conn.execute("SELECT * FROM v2_estado_migracion WHERE id = 1").fetchone()
        if existente is not None:
            return {"ya_migrado": True, **dict(existente)}

    ruta_v1 = datos_dir / "metricas_especialidades.db"
    ruta_config = datos_dir / "config.db"
    filas_v1 = _contar_tabla_seguro(ruta_v1, "metricas_especialidades")
    tablas_config = _listar_tablas_sqlite(ruta_config)
    filas_config_opt = _contar_tabla_seguro(ruta_config, "configuraciones_optimas")
    filas_modelos = _contar_tabla_seguro(ruta_config, "modelos")

    version_origen = _detectar_version_origen(
        ruta_metricas_v1=ruta_v1,
        filas_v1=filas_v1,
        ruta_config_v1=ruta_config,
        tablas_config=tablas_config,
        filas_config_opt=filas_config_opt,
    )

    ruta_backup_v1: str | None = None
    ruta_backup_cfg: str | None = None
    ruta_manifiesto: str | None = None
    ts = datetime.now(UTC)
    stamp = ts.strftime("%Y%m%d_%H%M%S")

    necesita_respaldo = bool(
        (ruta_v1.is_file() and ruta_v1.stat().st_size > 0 and filas_v1 > 0)
        or (ruta_config.is_file() and ruta_config.stat().st_size > 0 and tablas_config)
    )
    if necesita_respaldo:
        archivo_dir = datos_dir / "archivo_v1_legacy"
        archivo_dir.mkdir(parents=True, exist_ok=True)
        if ruta_v1.is_file() and ruta_v1.stat().st_size > 0 and filas_v1 > 0:
            dest_v1 = archivo_dir / f"metricas_especialidades_v1_{stamp}.db"
            shutil.copy2(ruta_v1, dest_v1)
            ruta_backup_v1 = str(dest_v1)
        if ruta_config.is_file() and ruta_config.stat().st_size > 0 and tablas_config:
            dest_cfg = archivo_dir / f"config_legacy_{stamp}.db"
            shutil.copy2(ruta_config, dest_cfg)
            ruta_backup_cfg = str(dest_cfg)

        manifiesto = {
            "fecha_utc": ts.isoformat(),
            "version_origen_detectada": version_origen,
            "politica": "cero_datos_dudosos_adr073",
            "datos_calidad_migrados": 0,
            "filas_metricas_v1_archivadas": filas_v1,
            "filas_config_optimas_v1_archivadas": filas_config_opt,
            "filas_modelos_catalogo_config": filas_modelos,
            "backup_metricas_v1": ruta_backup_v1,
            "backup_config_legacy": ruta_backup_cfg,
            "nota": (
                "Las bases originales permanecen intactas y respaldadas solo para auditoria historica. "
                "evaluacion_v2.db arranca limpia bajo bateria v2_estricta."
            ),
        }
        dest_man = archivo_dir / f"manifiesto_migracion_{stamp}.json"
        dest_man.write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2), encoding="utf-8")
        ruta_manifiesto = str(dest_man)

    # Sembrado opcional de capacidades verificadas del binario actual (cero puntuaciones v1)
    perfil_sembrado = False
    if inspeccionar_binario:
        bin_path = (
            Path(ruta_binario_llama)
            if ruta_binario_llama is not None
            else detectar_binario_llama_instalado(datos_dir.parent)
        )
        if bin_path is not None:
            info_bin = inspeccionar_binario_llama_real(bin_path)
            if info_bin is not None:
                hw_hash = _resolver_hash_hardware_migracion(hash_hardware)
                almacen.guardar_perfil_global_motor(
                    sha256_binario=info_bin["sha256_binario"],
                    hash_hardware=hw_hash,
                    motor_id="llama-server",
                    version_motor=info_bin["version_motor"],
                    backend_ganador="pendiente_ab",
                    threads_optimos=max(1, (os.cpu_count() or 4) // 2),
                    flags_soportados=info_bin["flags_soportados"],
                    flags_descartados=[],
                    mediciones_backends=[],
                    timestamp_utc=ts.isoformat(),
                )
                perfil_sembrado = True

    hubo_legacy = version_origen in ("v1_legacy", "v0_legacy")
    if version_origen == "v1_legacy":
        motivo = "bateria_v1_invalida_adr073"
        aviso = (
            f"Actualización desde GuarIdA v1: se han archivado {filas_v1} mediciones v1 y "
            f"{filas_config_opt} configuraciones previas en datos/archivo_v1_legacy/ sin migrar "
            "ningún dato dudoso (ADR-073). evaluacion_v2.db arranca limpia con v2_estricta."
        )
    elif version_origen == "v0_legacy":
        motivo = "actualizacion_v0_legacy_a_v2"
        aviso = (
            "Actualización desde una versión antigua (v0.x): se ha respaldado config.db en "
            "datos/archivo_v1_legacy/ y se ha creado evaluacion_v2.db limpia con v2_estricta."
        )
    else:
        motivo = "instalacion_limpia_v2"
        aviso = "Instalación limpia de Evaluación v2 (v2_estricta)."

    with closing(almacen._conectar()) as conn:
        _ensure_tabla_migracion(conn)
        conn.execute(
            """
            INSERT INTO v2_estado_migracion (
                id, migrado_desde_v1, filas_v1_archivadas, ruta_backup_v1, motivo,
                aviso_usuario, fecha_utc, version_origen_detectada, filas_config_v1,
                ruta_backup_config_v1, ruta_manifiesto, perfil_global_sembrado
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1 if hubo_legacy else 0,
                filas_v1,
                ruta_backup_v1,
                motivo,
                aviso,
                ts.isoformat(),
                version_origen,
                filas_config_opt,
                ruta_backup_cfg,
                ruta_manifiesto,
                1 if perfil_sembrado else 0,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM v2_estado_migracion WHERE id = 1").fetchone()
    return {"ya_migrado": False, **dict(row)}
