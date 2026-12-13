# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Motor central MSDA: persistencia SQLite, plantillas, dependencias DAG y sincronizacion."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Generator, Optional

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.msda.dependencies import (
    AristaDependencia,
    DependenciasMSDA,
    EvaluacionDependencia,
    NodoDependencia,
)
from guarida_manager.msda.sync import AutomatizadorMSDA, EventoMSDA, ReglaAutomatizacion, SincronizadorMSDA
from guarida_manager.msda.templates import MotorPlantillasMSDA, PlantillaMSDA, calcular_sha256_texto

RUTA_DB_MSDA_PREDETERMINADA = DIRECTORIO_RAIZ_GUARIDA / "msda.db"


def _ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_json_canonico(datos: dict[str, Any]) -> str:
    payload = json.dumps(datos, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class MotorMSDA:
    """Orquestador de la capa dinamica BD + Plantillas, DAG de dependencias y sincronizacion."""

    def __init__(
        self,
        ruta_db: Optional[Path] = None,
        queue_store: Optional[Any] = None,
    ) -> None:
        self.ruta_db = Path(ruta_db) if ruta_db is not None else RUTA_DB_MSDA_PREDETERMINADA
        self.sincronizador = SincronizadorMSDA()
        self.automatizador = AutomatizadorMSDA(queue_store=queue_store)
        self._inicializado = False
        self._conn_lote: Optional[sqlite3.Connection] = None

    @contextmanager
    def lote(self) -> Generator[None, None, None]:
        """Agrupa multiples operaciones en una unica transaccion SQLite."""
        if self._conn_lote is not None:
            yield
            return
        self.ruta_db.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.ruta_db), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
        except sqlite3.OperationalError:
            pass
        conn.execute("PRAGMA foreign_keys = ON;")
        self._conn_lote = conn
        try:
            yield
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            self._conn_lote = None
            conn.close()

    @contextmanager
    def _sesion(self) -> Generator[sqlite3.Connection, None, None]:
        if self._conn_lote is not None:
            yield self._conn_lote
            return
        self.ruta_db.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.ruta_db), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def inicializar(self, aplicar_seeds: bool = True) -> None:
        """Crea el esquema SQLite de MSDA, carga reglas y aplica seeds base si procede."""
        with self._sesion() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS msda_catalogos (
                    categoria TEXT NOT NULL,
                    item_id TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    datos_json TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    protegido INTEGER NOT NULL DEFAULT 0,
                    habilitado INTEGER NOT NULL DEFAULT 1,
                    actualizado_en TEXT NOT NULL,
                    PRIMARY KEY (categoria, item_id)
                );

                CREATE TABLE IF NOT EXISTS msda_plantillas (
                    plantilla_id TEXT PRIMARY KEY,
                    categoria TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    contenido TEXT NOT NULL,
                    variables_json TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    protegido INTEGER NOT NULL DEFAULT 0,
                    actualizado_en TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS msda_nodos_dep (
                    nodo_id TEXT PRIMARY KEY,
                    tipo TEXT NOT NULL,
                    nombre TEXT NOT NULL,
                    requiere_ram_gb REAL NOT NULL DEFAULT 0.0,
                    sha256_esperado TEXT,
                    habilitado INTEGER NOT NULL DEFAULT 1,
                    metadatos_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS msda_aristas_dep (
                    origen_id TEXT NOT NULL,
                    destino_id TEXT NOT NULL,
                    tipo_relacion TEXT NOT NULL DEFAULT 'requiere',
                    es_opcional INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (origen_id, destino_id)
                );

                CREATE TABLE IF NOT EXISTS msda_reglas_auto (
                    regla_id TEXT PRIMARY KEY,
                    evento_patron TEXT NOT NULL,
                    accion TEXT NOT NULL,
                    parametros_json TEXT NOT NULL DEFAULT '{}',
                    prioridad INTEGER NOT NULL DEFAULT 10,
                    habilitada INTEGER NOT NULL DEFAULT 1,
                    actualizado_en TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS msda_eventos_sync (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    evento_id TEXT NOT NULL UNIQUE,
                    tipo_evento TEXT NOT NULL,
                    entidad_tipo TEXT NOT NULL,
                    entidad_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    creado_en TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS msda_seed_meta (
                    bloque_id TEXT PRIMARY KEY,
                    version_seed INTEGER NOT NULL,
                    sha256_seed TEXT NOT NULL,
                    aplicado_en TEXT NOT NULL
                );
                """
            )

        self._cargar_reglas_en_memoria()
        self._inicializado = True
        if aplicar_seeds:
            from guarida_manager.msda.seed import aplicar_seeds_base

            aplicar_seeds_base(self)

    def _asegurar_inicializado(self) -> None:
        if not self._inicializado:
            self.inicializar(aplicar_seeds=False)

    # ------------------------------------------------------------------
    # Catalogos dinamicos
    # ------------------------------------------------------------------
    def registrar_item_catalogo(
        self,
        categoria: str,
        item_id: str,
        datos: dict[str, Any],
        *,
        protegido: bool = False,
        habilitado: bool = True,
        emitir_sync: bool = True,
    ) -> dict[str, Any]:
        self._asegurar_inicializado()
        sha = _hash_json_canonico(datos)
        ahora = _ahora_iso()
        datos_json = json.dumps(datos, ensure_ascii=False, sort_keys=True)

        with self._sesion() as conn:
            fila = conn.execute(
                "SELECT version FROM msda_catalogos WHERE categoria = ? AND item_id = ?",
                (categoria, item_id),
            ).fetchone()
            nueva_version = (int(fila["version"]) + 1) if fila else 1
            conn.execute(
                """
                INSERT INTO msda_catalogos
                    (categoria, item_id, version, datos_json, sha256, protegido, habilitado, actualizado_en)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(categoria, item_id) DO UPDATE SET
                    version = excluded.version,
                    datos_json = excluded.datos_json,
                    sha256 = excluded.sha256,
                    protegido = excluded.protegido,
                    habilitado = excluded.habilitado,
                    actualizado_en = excluded.actualizado_en
                """,
                (
                    categoria,
                    item_id,
                    nueva_version,
                    datos_json,
                    sha,
                    1 if protegido else 0,
                    1 if habilitado else 0,
                    ahora,
                ),
            )

        if emitir_sync:
            self.emitir_evento(
                "catalogo.actualizado",
                "catalogo",
                f"{categoria}:{item_id}",
                version=nueva_version,
                payload={"categoria": categoria, "item_id": item_id, "sha256": sha},
            )
        return {
            "categoria": categoria,
            "item_id": item_id,
            "version": nueva_version,
            "sha256": sha,
            "datos": datos,
        }

    def obtener_item_catalogo(
        self,
        categoria: str,
        item_id: str,
        *,
        verificar_integridad: bool = True,
    ) -> Optional[dict[str, Any]]:
        self._asegurar_inicializado()
        with self._sesion() as conn:
            fila = conn.execute(
                "SELECT * FROM msda_catalogos WHERE categoria = ? AND item_id = ?",
                (categoria, item_id),
            ).fetchone()
        if not fila:
            return None
        datos = json.loads(fila["datos_json"])
        if verificar_integridad and _hash_json_canonico(datos) != fila["sha256"]:
            raise ValueError(
                f"Integridad SHA-256 comprometida en catalogo '{categoria}:{item_id}'."
            )
        return {
            "categoria": fila["categoria"],
            "item_id": fila["item_id"],
            "version": int(fila["version"]),
            "sha256": fila["sha256"],
            "protegido": bool(fila["protegido"]),
            "habilitado": bool(fila["habilitado"]),
            "datos": datos,
            "actualizado_en": fila["actualizado_en"],
        }

    def listar_catalogo(
        self,
        categoria: str,
        *,
        solo_habilitados: bool = True,
        verificar_integridad: bool = True,
    ) -> list[dict[str, Any]]:
        self._asegurar_inicializado()
        query = "SELECT * FROM msda_catalogos WHERE categoria = ?"
        if solo_habilitados:
            query += " AND habilitado = 1"
        query += " ORDER BY item_id ASC"
        with self._sesion() as conn:
            filas = conn.execute(query, (categoria,)).fetchall()
        salida: list[dict[str, Any]] = []
        for fila in filas:
            datos = json.loads(fila["datos_json"])
            if verificar_integridad and _hash_json_canonico(datos) != fila["sha256"]:
                raise ValueError(
                    f"Integridad SHA-256 comprometida en catalogo '{categoria}:{fila['item_id']}'."
                )
            salida.append(
                {
                    "categoria": fila["categoria"],
                    "item_id": fila["item_id"],
                    "version": int(fila["version"]),
                    "sha256": fila["sha256"],
                    "protegido": bool(fila["protegido"]),
                    "habilitado": bool(fila["habilitado"]),
                    "datos": datos,
                    "actualizado_en": fila["actualizado_en"],
                }
            )
        return salida

    # ------------------------------------------------------------------
    # Plantillas seguras
    # ------------------------------------------------------------------
    def registrar_plantilla(
        self,
        plantilla_id: str,
        categoria: str,
        contenido: str,
        *,
        variables_requeridas: Optional[list[str] | tuple[str, ...]] = None,
        valores_defecto: Optional[dict[str, Any]] = None,
        tipos_variables: Optional[dict[str, str]] = None,
        protegido: bool = False,
        emitir_sync: bool = True,
    ) -> PlantillaMSDA:
        self._asegurar_inicializado()
        MotorPlantillasMSDA.validar_esquema(contenido, variables_requeridas, tipos_variables)
        esquema = {
            "variables_requeridas": list(variables_requeridas or ()),
            "valores_defecto": dict(valores_defecto or {}),
            "tipos_variables": dict(tipos_variables or {}),
        }
        sha = calcular_sha256_texto(
            contenido + "|" + json.dumps(esquema, sort_keys=True, ensure_ascii=False)
        )
        ahora = _ahora_iso()

        with self._sesion() as conn:
            fila = conn.execute(
                "SELECT version FROM msda_plantillas WHERE plantilla_id = ?",
                (plantilla_id,),
            ).fetchone()
            nueva_version = (int(fila["version"]) + 1) if fila else 1
            conn.execute(
                """
                INSERT INTO msda_plantillas
                    (plantilla_id, categoria, version, contenido, variables_json, sha256, protegido, actualizado_en)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(plantilla_id) DO UPDATE SET
                    categoria = excluded.categoria,
                    version = excluded.version,
                    contenido = excluded.contenido,
                    variables_json = excluded.variables_json,
                    sha256 = excluded.sha256,
                    protegido = excluded.protegido,
                    actualizado_en = excluded.actualizado_en
                """,
                (
                    plantilla_id,
                    categoria,
                    nueva_version,
                    contenido,
                    json.dumps(esquema, ensure_ascii=False, sort_keys=True),
                    sha,
                    1 if protegido else 0,
                    ahora,
                ),
            )

        if emitir_sync:
            self.emitir_evento(
                "plantilla.actualizada",
                "plantilla",
                plantilla_id,
                version=nueva_version,
                payload={"categoria": categoria, "sha256": sha},
            )
        return PlantillaMSDA(
            plantilla_id=plantilla_id,
            categoria=categoria,
            version=nueva_version,
            contenido=contenido,
            variables_requeridas=tuple(esquema["variables_requeridas"]),
            valores_defecto=esquema["valores_defecto"],
            tipos_variables=esquema["tipos_variables"],
            sha256=sha,
            protegido=protegido,
        )

    def obtener_plantilla(self, plantilla_id: str) -> Optional[PlantillaMSDA]:
        self._asegurar_inicializado()
        with self._sesion() as conn:
            fila = conn.execute(
                "SELECT * FROM msda_plantillas WHERE plantilla_id = ?",
                (plantilla_id,),
            ).fetchone()
        if not fila:
            return None
        esquema = json.loads(fila["variables_json"])
        return PlantillaMSDA(
            plantilla_id=fila["plantilla_id"],
            categoria=fila["categoria"],
            version=int(fila["version"]),
            contenido=fila["contenido"],
            variables_requeridas=tuple(esquema.get("variables_requeridas") or ()),
            valores_defecto=dict(esquema.get("valores_defecto") or {}),
            tipos_variables=dict(esquema.get("tipos_variables") or {}),
            sha256=fila["sha256"],
            protegido=bool(fila["protegido"]),
        )

    def renderizar_plantilla(
        self,
        plantilla_id: str,
        contexto: Optional[dict[str, Any]] = None,
        *,
        estricto: bool = True,
    ) -> str:
        tpl = self.obtener_plantilla(plantilla_id)
        if tpl is None:
            raise KeyError(f"Plantilla '{plantilla_id}' no encontrada en MSDA.")
        return MotorPlantillasMSDA.renderizar(
            tpl.contenido,
            contexto,
            variables_requeridas=tpl.variables_requeridas,
            valores_defecto=tpl.valores_defecto,
            tipos_variables=tpl.tipos_variables,
            estricto=estricto,
        )

    # ------------------------------------------------------------------
    # Grafo DAG de dependencias
    # ------------------------------------------------------------------
    def _construir_grafo_desde_db(self) -> DependenciasMSDA:
        with self._sesion() as conn:
            filas_nodos = conn.execute("SELECT * FROM msda_nodos_dep").fetchall()
            filas_aristas = conn.execute("SELECT * FROM msda_aristas_dep").fetchall()

        nodos: dict[str, NodoDependencia] = {}
        for f in filas_nodos:
            nodos[f["nodo_id"]] = NodoDependencia(
                nodo_id=f["nodo_id"],
                tipo=f["tipo"],
                nombre=f["nombre"],
                requiere_ram_gb=float(f["requiere_ram_gb"]),
                sha256_esperado=f["sha256_esperado"],
                habilitado=bool(f["habilitado"]),
                metadatos=json.loads(f["metadatos_json"] or "{}"),
            )
        aristas = [
            AristaDependencia(
                origen_id=f["origen_id"],
                destino_id=f["destino_id"],
                tipo_relacion=f["tipo_relacion"],
                es_opcional=bool(f["es_opcional"]),
            )
            for f in filas_aristas
        ]
        return DependenciasMSDA(nodos=nodos, aristas=aristas)

    def registrar_nodo_dependencia(self, nodo: NodoDependencia) -> None:
        self._asegurar_inicializado()
        with self._sesion() as conn:
            conn.execute(
                """
                INSERT INTO msda_nodos_dep
                    (nodo_id, tipo, nombre, requiere_ram_gb, sha256_esperado, habilitado, metadatos_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(nodo_id) DO UPDATE SET
                    tipo = excluded.tipo,
                    nombre = excluded.nombre,
                    requiere_ram_gb = excluded.requiere_ram_gb,
                    sha256_esperado = excluded.sha256_esperado,
                    habilitado = excluded.habilitado,
                    metadatos_json = excluded.metadatos_json
                """,
                (
                    nodo.nodo_id,
                    nodo.tipo,
                    nodo.nombre,
                    float(nodo.requiere_ram_gb),
                    nodo.sha256_esperado,
                    1 if nodo.habilitado else 0,
                    json.dumps(nodo.metadatos, ensure_ascii=False, sort_keys=True),
                ),
            )

    def agregar_dependencia(
        self,
        origen_id: str,
        destino_id: str,
        *,
        tipo_relacion: str = "requiere",
        es_opcional: bool = False,
    ) -> None:
        self._asegurar_inicializado()
        grafo = self._construir_grafo_desde_db()
        grafo.agregar_arista(
            AristaDependencia(
                origen_id=origen_id,
                destino_id=destino_id,
                tipo_relacion=tipo_relacion,
                es_opcional=es_opcional,
            )
        )
        with self._sesion() as conn:
            conn.execute(
                """
                INSERT INTO msda_aristas_dep (origen_id, destino_id, tipo_relacion, es_opcional)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(origen_id, destino_id) DO UPDATE SET
                    tipo_relacion = excluded.tipo_relacion,
                    es_opcional = excluded.es_opcional
                """,
                (origen_id, destino_id, tipo_relacion, 1 if es_opcional else 0),
            )

    def evaluar_dependencias(
        self,
        nodo_id: str,
        *,
        ram_disponible_gb: Optional[float] = None,
        disponibles: Optional[set[str]] = None,
        hashes_actuales: Optional[dict[str, str]] = None,
        deshabilitados: Optional[set[str]] = None,
    ) -> EvaluacionDependencia:
        self._asegurar_inicializado()
        grafo = self._construir_grafo_desde_db()
        return grafo.evaluar(
            nodo_id,
            ram_disponible_gb=ram_disponible_gb,
            disponibles=disponibles,
            hashes_actuales=hashes_actuales,
            deshabilitados=deshabilitados,
        )

    # ------------------------------------------------------------------
    # Sincronizacion, automatizacion y seeds
    # ------------------------------------------------------------------
    def _cargar_reglas_en_memoria(self) -> None:
        with self._sesion() as conn:
            filas = conn.execute("SELECT * FROM msda_reglas_auto").fetchall()
        for f in filas:
            self.automatizador.registrar_regla(
                ReglaAutomatizacion(
                    regla_id=f["regla_id"],
                    evento_patron=f["evento_patron"],
                    accion=f["accion"],
                    parametros=json.loads(f["parametros_json"] or "{}"),
                    prioridad=int(f["prioridad"]),
                    habilitada=bool(f["habilitada"]),
                )
            )

    def registrar_regla_automatizacion(self, regla: ReglaAutomatizacion) -> None:
        self._asegurar_inicializado()
        with self._sesion() as conn:
            conn.execute(
                """
                INSERT INTO msda_reglas_auto
                    (regla_id, evento_patron, accion, parametros_json, prioridad, habilitada, actualizado_en)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(regla_id) DO UPDATE SET
                    evento_patron = excluded.evento_patron,
                    accion = excluded.accion,
                    parametros_json = excluded.parametros_json,
                    prioridad = excluded.prioridad,
                    habilitada = excluded.habilitada,
                    actualizado_en = excluded.actualizado_en
                """,
                (
                    regla.regla_id,
                    regla.evento_patron,
                    regla.accion,
                    json.dumps(regla.parametros, ensure_ascii=False, sort_keys=True),
                    regla.prioridad,
                    1 if regla.habilitada else 0,
                    _ahora_iso(),
                ),
            )
        self.automatizador.registrar_regla(regla)

    def emitir_evento(
        self,
        tipo_evento: str,
        entidad_tipo: str,
        entidad_id: str,
        *,
        version: int = 1,
        payload: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        self._asegurar_inicializado()
        evento = EventoMSDA(
            evento_id=f"evt_{uuid.uuid4().hex[:12]}",
            tipo_evento=tipo_evento,
            entidad_tipo=entidad_tipo,
            entidad_id=entidad_id,
            version=version,
            payload=dict(payload or {}),
            creado_en=_ahora_iso(),
        )
        with self._sesion() as conn:
            conn.execute(
                """
                INSERT INTO msda_eventos_sync
                    (evento_id, tipo_evento, entidad_tipo, entidad_id, version, payload_json, creado_en)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evento.evento_id,
                    evento.tipo_evento,
                    evento.entidad_tipo,
                    evento.entidad_id,
                    evento.version,
                    json.dumps(evento.payload, ensure_ascii=False, sort_keys=True),
                    evento.creado_en,
                ),
            )
        notificados = self.sincronizador.propagar(evento)
        acciones = self.automatizador.evaluar_evento(evento)
        return {
            "evento_id": evento.evento_id,
            "notificados": notificados,
            "acciones_automatizacion": acciones,
        }

    def seed_ya_aplicado(self, bloque_id: str, version_seed: int, sha256_seed: str) -> bool:
        self._asegurar_inicializado()
        with self._sesion() as conn:
            fila = conn.execute(
                "SELECT version_seed, sha256_seed FROM msda_seed_meta WHERE bloque_id = ?",
                (bloque_id,),
            ).fetchone()
        if not fila:
            return False
        return int(fila["version_seed"]) >= version_seed and fila["sha256_seed"] == sha256_seed

    def marcar_seed_aplicado(self, bloque_id: str, version_seed: int, sha256_seed: str) -> None:
        self._asegurar_inicializado()
        with self._sesion() as conn:
            conn.execute(
                """
                INSERT INTO msda_seed_meta (bloque_id, version_seed, sha256_seed, aplicado_en)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(bloque_id) DO UPDATE SET
                    version_seed = excluded.version_seed,
                    sha256_seed = excluded.sha256_seed,
                    aplicado_en = excluded.aplicado_en
                """,
                (bloque_id, version_seed, sha256_seed, _ahora_iso()),
            )

    def estado_salud(self) -> dict[str, Any]:
        self._asegurar_inicializado()
        with self._sesion() as conn:
            catalogos = conn.execute("SELECT COUNT(*) FROM msda_catalogos").fetchone()[0]
            plantillas = conn.execute("SELECT COUNT(*) FROM msda_plantillas").fetchone()[0]
            nodos = conn.execute("SELECT COUNT(*) FROM msda_nodos_dep").fetchone()[0]
            reglas = conn.execute("SELECT COUNT(*) FROM msda_reglas_auto").fetchone()[0]
            eventos = conn.execute("SELECT COUNT(*) FROM msda_eventos_sync").fetchone()[0]
        return {
            "ruta_db": str(self.ruta_db),
            "catalogos": int(catalogos),
            "plantillas": int(plantillas),
            "nodos_dependencia": int(nodos),
            "reglas_automatizacion": int(reglas),
            "eventos_sync": int(eventos),
        }
