# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio de reubicacion y actualizacion en cascada de carpetas de modelos."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager import (
    guardar_rutas_personalizadas,
    obtener_rutas_configuradas,
    resolver_directorio_embeddings_guarida,
    resolver_directorio_modelos_guarida,
)
from guarida_manager.cache import GestorCache
from guarida_manager.downloader.models import CatalogoModelos

ALCANCES_VALIDOS = ("todos", "embeddings", "generativos")

_PISTAS_EMBEDDING = (
    "bge-",
    "nomic-embed",
    "embedding",
    "e5-",
    "gte-",
    "jina-embed",
    "arctic-embed",
    "mxbai-embed",
    "embed-",
    "all-minilm",
    "snowflake-arctic-embed",
)


def es_modelo_embedding(modelo_id: str, filename: str = "") -> bool:
    """Determina si un modelo pertenece a la categoria embedding."""
    mid = str(modelo_id or "").strip()
    m_def = CatalogoModelos.obtener_modelo(mid)
    if m_def is not None:
        return str(m_def.categoria or "").strip().lower() == "embedding"

    mid_low = mid.lower()
    fn_low = str(filename or "").strip().lower()
    for pista in _PISTAS_EMBEDDING:
        if pista in mid_low or pista in fn_low:
            return True
    return False


def _coincide_alcance(modelo_id: str, filename: str, alcance: str) -> bool:
    if alcance == "todos":
        return True
    es_emb = es_modelo_embedding(modelo_id, filename)
    if alcance == "embeddings":
        return es_emb
    if alcance == "generativos":
        return not es_emb
    return False


def _tamano_bytes(ruta: Path) -> int:
    if ruta.is_file():
        return ruta.stat().st_size
    if ruta.is_dir():
        total = 0
        for p in ruta.rglob("*"):
            if p.is_file():
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
        return total
    return 0


def _mismo_volumen(origen: Path, destino: Path) -> bool:
    try:
        return origen.resolve().anchor.lower() == destino.resolve().anchor.lower() and (
            origen.stat().st_dev == destino.stat().st_dev
        )
    except OSError:
        return False


def mover_almacenamiento_modelos(
    gestor_cache: GestorCache,
    alcance: str,
    destino_dir: str | Path,
    *,
    mover_archivos: bool = True,
    detener_motor_callback: Optional[Callable[[], bool]] = None,
    ids_en_uso: Optional[set[str]] = None,
) -> dict[str, Any]:
    """Reubica modelos (todos, solo embeddings o solo generativos) y actualiza en cascada.

    Acciones en cascada:
    1. Valida destino, permisos de escritura y espacio libre (si hay copia entre volumenes).
    2. Detiene el motor activo si algun modelo en uso va a moverse (evita bloqueos en Windows).
    3. Mueve los archivos fisicos (registrados en SQLite y huerfanos de catalogo en origen).
    4. Actualiza ``modelos.ruta_local`` en SQLite de forma transaccional.
    5. Actualiza ``rutas.json``, variables de entorno (``GUARIDA_MODELS_DIR`` /
       ``GUARIDA_EMBEDDINGS_DIR``) y constantes de modulo en caliente.
    """
    alc = str(alcance or "todos").strip().lower()
    if alc not in ALCANCES_VALIDOS:
        raise ValueError(f"Alcance no valido '{alcance}'. Valores permitidos: {', '.join(ALCANCES_VALIDOS)}.")

    raw_dest = str(destino_dir or "").strip().strip('"').strip("'")
    if not raw_dest:
        raise ValueError("Debes indicar una carpeta de destino valida.")

    destino = Path(raw_dest).expanduser().resolve()
    if destino.exists() and not destino.is_dir():
        raise ValueError(f"La ruta de destino no es una carpeta: '{destino}'.")
    destino.mkdir(parents=True, exist_ok=True)

    dir_modelos_actual = resolver_directorio_modelos_guarida().resolve()
    dir_embeddings_actual = resolver_directorio_embeddings_guarida(dir_modelos=dir_modelos_actual).resolve()
    origen_ref = dir_embeddings_actual if alc == "embeddings" else dir_modelos_actual

    with gestor_cache.sesion() as conn:
        filas = conn.execute(
            "SELECT id, repo_hf, filename, ruta_local, estado FROM modelos WHERE ruta_local != '';"
        ).fetchall()

    candidatos_db: list[dict[str, Any]] = []
    rutas_conocidas: set[Path] = set()
    for f in filas:
        d = dict(f)
        ruta_str = str(d.get("ruta_local") or "").strip()
        if not ruta_str:
            continue
        p = Path(ruta_str)
        if not p.exists():
            continue
        if _coincide_alcance(str(d["id"]), str(d.get("filename") or p.name), alc):
            candidatos_db.append({**d, "_path": p.resolve()})
            rutas_conocidas.add(p.resolve())

    # Detectar tambien archivos GGUF del catalogo en las carpetas actuales que aun no esten en SQLite
    directorios_origen: list[Path] = []
    if alc == "embeddings":
        directorios_origen.append(dir_embeddings_actual)
        if dir_modelos_actual != dir_embeddings_actual:
            directorios_origen.append(dir_modelos_actual)
    elif alc == "generativos":
        directorios_origen.append(dir_modelos_actual)
    else:
        directorios_origen.append(dir_modelos_actual)
        if dir_embeddings_actual != dir_modelos_actual:
            directorios_origen.append(dir_embeddings_actual)

    por_filename = {m.filename.lower(): m for m in CatalogoModelos.MODELOS.values()}
    huerfanos_catalogo: list[tuple[Any, Path]] = []
    for d_org in directorios_origen:
        if not d_org.exists() or not d_org.is_dir():
            continue
        for arch in sorted(d_org.glob("*.gguf")):
            if not arch.is_file():
                continue
            arch_res = arch.resolve()
            if arch_res in rutas_conocidas:
                continue
            m_def = por_filename.get(arch.name.lower())
            mid_cand = m_def.id if m_def is not None else arch.stem
            if _coincide_alcance(mid_cand, arch.name, alc):
                huerfanos_catalogo.append((m_def, arch_res))
                rutas_conocidas.add(arch_res)

    # Estimar espacio requerido si hay movimientos entre volumenes distintos
    bytes_copia = 0
    if mover_archivos:
        for item in candidatos_db:
            src_p: Path = item["_path"]
            dst_p = destino / src_p.name
            if src_p.resolve() != dst_p.resolve() and not _mismo_volumen(src_p, destino):
                bytes_copia += _tamano_bytes(src_p)
        for _m_def, arch_p in huerfanos_catalogo:
            dst_p = destino / arch_p.name
            if arch_p.resolve() != dst_p.resolve() and not _mismo_volumen(arch_p, destino):
                bytes_copia += _tamano_bytes(arch_p)

    espacio_libre_bytes = shutil.disk_usage(destino).free
    if mover_archivos and bytes_copia > 0:
        margen = 64 * 1024 * 1024
        if espacio_libre_bytes < bytes_copia + margen:
            req_gb = bytes_copia / (1024**3)
            lib_gb = espacio_libre_bytes / (1024**3)
            raise ValueError(
                f"Espacio insuficiente en '{destino}': se necesitan {req_gb:.2f} GB (+ margen) "
                f"y solo hay {lib_gb:.2f} GB libres."
            )

    # Si algun modelo a mover esta cargado en el motor, detenerlo primero
    servidor_detenido = False
    if mover_archivos and detener_motor_callback is not None:
        ids_cand = {str(x["id"]) for x in candidatos_db}
        en_uso = ids_en_uso or set()
        if not en_uso or bool(ids_cand & en_uso):
            servidor_detenido = bool(detener_motor_callback())

    movidos: list[dict[str, Any]] = []
    omitidos: list[dict[str, Any]] = []
    errores: list[dict[str, Any]] = []
    updates_db: list[tuple[str, str]] = []
    inserts_huerfanos: list[tuple[Any, str]] = []

    if mover_archivos:
        for item in candidatos_db:
            mid = str(item["id"])
            src_p = item["_path"]
            dst_p = (destino / src_p.name).resolve()
            tam_mb = round(_tamano_bytes(src_p) / (1024**2), 2)

            if src_p.resolve() == dst_p:
                omitidos.append(
                    {"id": mid, "archivo": src_p.name, "motivo": "Ya estaba en la carpeta destino."}
                )
                continue

            try:
                if dst_p.exists():
                    tam_dst = _tamano_bytes(dst_p)
                    tam_src = _tamano_bytes(src_p)
                    if tam_dst == tam_src and src_p.is_file() and dst_p.is_file():
                        # Ya existe una copia identica en destino: actualizar BD y no sobrescribir
                        updates_db.append((str(dst_p), mid))
                        omitidos.append(
                            {
                                "id": mid,
                                "archivo": src_p.name,
                                "motivo": "Ya existia en destino con el mismo tamano; ruta actualizada.",
                            }
                        )
                        continue
                    errores.append(
                        {
                            "id": mid,
                            "archivo": src_p.name,
                            "error": f"Conflicto: ya existe un archivo distinto en '{dst_p}'.",
                        }
                    )
                    continue

                shutil.move(str(src_p), str(dst_p))
                updates_db.append((str(dst_p), mid))
                movidos.append(
                    {
                        "id": mid,
                        "archivo": src_p.name,
                        "origen": str(src_p),
                        "destino": str(dst_p),
                        "tamano_mb": tam_mb,
                    }
                )
            except OSError as exc:
                errores.append({"id": mid, "archivo": src_p.name, "error": str(exc)})

        for m_def, arch_p in huerfanos_catalogo:
            dst_p = (destino / arch_p.name).resolve()
            if arch_p.resolve() == dst_p:
                continue
            try:
                if dst_p.exists():
                    omitidos.append(
                        {
                            "id": m_def.id if m_def else arch_p.stem,
                            "archivo": arch_p.name,
                            "motivo": "Archivo existente en destino; omitido.",
                        }
                    )
                    continue
                tam_mb = round(_tamano_bytes(arch_p) / (1024**2), 2)
                shutil.move(str(arch_p), str(dst_p))
                if m_def is not None:
                    inserts_huerfanos.append((m_def, str(dst_p)))
                movidos.append(
                    {
                        "id": m_def.id if m_def else arch_p.stem,
                        "archivo": arch_p.name,
                        "origen": str(arch_p),
                        "destino": str(dst_p),
                        "tamano_mb": tam_mb,
                    }
                )
            except OSError as exc:
                errores.append(
                    {"id": m_def.id if m_def else arch_p.stem, "archivo": arch_p.name, "error": str(exc)}
                )

    # Actualizacion en cascada en SQLite
    db_actualizados = 0
    if updates_db or inserts_huerfanos:
        with gestor_cache.sesion() as conn:
            for nueva_ruta, mid in updates_db:
                cur = conn.execute(
                    "UPDATE modelos SET ruta_local = ? WHERE id = ?;",
                    (nueva_ruta, mid),
                )
                db_actualizados += int(cur.rowcount or 0)
            for m_def, nueva_ruta in inserts_huerfanos:
                conn.execute(
                    """
                    INSERT INTO modelos (id, repo_hf, filename, ruta_local, estado, license, training_summary_url)
                    VALUES (?, ?, ?, ?, 'descargado', ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        ruta_local = excluded.ruta_local,
                        estado = CASE WHEN modelos.estado = 'archivado_sin_archivo' THEN modelos.estado ELSE 'descargado' END;
                    """,
                    (
                        m_def.id,
                        m_def.repo_hf,
                        m_def.filename,
                        nueva_ruta,
                        m_def.licencia,
                        m_def.training_summary_url,
                    ),
                )
                db_actualizados += 1

    # Actualizacion en cascada de rutas.json, variables de entorno y constantes en caliente
    rutas_actuales = obtener_rutas_configuradas()
    personalizadas = dict(rutas_actuales.get("personalizadas") or {})
    if alc == "todos":
        nuevas_rutas = guardar_rutas_personalizadas(
            modelos_dir=str(destino),
            embeddings_dir="",
        )
    elif alc == "embeddings":
        nuevas_rutas = guardar_rutas_personalizadas(
            embeddings_dir=str(destino),
        )
    else:  # generativos
        # Si embeddings no estaba separado todavia, fijarlo en el origen para que no se mueva con los generativos
        emb_override = str(personalizadas.get("embeddings_dir") or "").strip()
        if not emb_override:
            emb_override = str(dir_modelos_actual)
        nuevas_rutas = guardar_rutas_personalizadas(
            modelos_dir=str(destino),
            embeddings_dir=emb_override,
        )

    espacio_libre_final_gb = round(shutil.disk_usage(destino).free / (1024**3), 2)
    return {
        "ok": len(errores) == 0,
        "alcance": alc,
        "mover_archivos": mover_archivos,
        "origen_dir": str(origen_ref),
        "destino_dir": str(destino),
        "movidos": movidos,
        "omitidos": omitidos,
        "errores": errores,
        "servidor_detenido": servidor_detenido,
        "espacio_libre_destino_gb": espacio_libre_final_gb,
        "rutas": nuevas_rutas,
        "cascada": {
            "db_modelos_actualizados": db_actualizados,
            "rutas_json_actualizado": True,
            "variables_entorno_actualizadas": True,
            "config_en_caliente_actualizada": True,
        },
    }
