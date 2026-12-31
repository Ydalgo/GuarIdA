# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import hashlib
import sqlite3
import zlib
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator, Optional

try:
    import zstandard as zstd

    _TIENE_ZSTD = True
except ImportError:
    zstd = None  # type: ignore
    _TIENE_ZSTD = False

from guarida_manager.logger import obtener_logger
from guarida_manager import (
    RUTA_BASE_DATOS_PREDETERMINADA,
    RUTA_DB_CONFIG_PREDETERMINADA,
    RUTA_DB_PROYECTOS_PREDETERMINADA,
    RUTA_DB_SESIONES_PREDETERMINADA,
)


_logger_cache = obtener_logger("cache")


def _comprimir_contenido_mensaje(texto: str) -> tuple[str, bytes, str]:
    """Comprime el cuerpo de un mensaje usando zstd (o zlib) y devuelve (algoritmo, blob, sha256)."""
    datos_crudos = texto.encode("utf-8")
    digest = hashlib.sha256(datos_crudos).hexdigest()
    if _TIENE_ZSTD and zstd is not None:
        compresor = zstd.ZstdCompressor(level=3)
        return "zstd", compresor.compress(datos_crudos), digest
    return "zlib", zlib.compress(datos_crudos, level=6), digest


def _descomprimir_contenido_mensaje(compresion: str, datos: bytes) -> str:
    """Descomprime el cuerpo de un mensaje almacenado en contenido_mensajes."""
    if not datos:
        return ""
    if compresion == "zstd":
        if not _TIENE_ZSTD or zstd is None:
            raise RuntimeError("Se requiere el paquete 'zstandard' para leer mensajes comprimidos con zstd.")
        descompresor = zstd.ZstdDecompressor()
        return descompresor.decompress(datos).decode("utf-8")
    if compresion == "zlib":
        return zlib.decompress(datos).decode("utf-8")
    if compresion == "none":
        return datos.decode("utf-8")
    raise ValueError(f"Algoritmo de compresión no soportado: {compresion}")


@dataclass(frozen=True)
class ModeloRegistro:
    id: str
    repo_hf: str
    filename: str
    ruta_local: str
    estado: str
    motivo_descarte: Optional[str] = None
    license: Optional[str] = None
    training_summary_url: Optional[str] = None


@dataclass(frozen=True)
class BenchmarkRegistro:
    modelo_id: str
    hash_hardware: str
    binario_usado: str
    n_gpu_layers: int
    ctx_size: int
    tok_s: float
    gtt_pico_mb: float
    exito_tool_calling: bool
    id: Optional[int] = None


@dataclass(frozen=True)
class ModuloRegistro:
    nombre: str
    fecha: str


@dataclass(frozen=True)
class ProyectoRegistro:
    id: str
    nombre: str
    descripcion: str
    ruta_directorio: str
    fecha_creacion: str


@dataclass(frozen=True)
class DocumentoProyectoRegistro:
    id: Optional[int]
    proyecto_id: str
    ruta_relativa: str
    ruta_absoluta: str
    tipo_documento: str
    sha256: str
    nodos_ast_count: int
    n_tokens_est: int
    fecha_indexacion: str


@dataclass(frozen=True)
class SesionChatRegistro:
    id: str
    proyecto_id: Optional[str]
    modelo_id: str
    titulo: str
    fecha_creacion: str
    fecha_actualizacion: str


@dataclass(frozen=True)
class MensajeChatRegistro:
    id: Optional[int]
    sesion_id: str
    rol: str
    contenido: str
    tokens_prompt: int
    tokens_generados: int
    fuentes_ast_json: Optional[str]
    fecha: str


@dataclass(frozen=True)
class HechoMemoriaRegistro:
    sujeto: str
    predicado: str
    objeto: str
    proyecto_id: Optional[str] = None
    sesion_id: Optional[str] = None
    mensaje_id: Optional[int] = None
    origen_tipo: str = "chat"
    sha_origen: Optional[str] = None
    estado: str = "activo"
    sustituido_por_id: Optional[int] = None
    fecha_creacion: Optional[str] = None
    fecha_superseded: Optional[str] = None
    id: Optional[int] = None


@dataclass(frozen=True)
class ConfiguracionOptimaRegistro:
    modelo_id: str
    hash_hardware: str
    n_gpu_layers: int
    ctx_size: int
    batch_size: int
    kv_cache_tipo: str
    tok_s_medido: float
    gtt_pico_mb: float
    fecha_afinamiento: str
    motivo_descarte_o_nota: Optional[str] = None
    es_recomendada: bool = True
    threads: Optional[int] = None
    ubatch_size: Optional[int] = None
    flash_attn: Optional[int] = None
    extra_args_json: Optional[str] = None
    precision_pct: Optional[float] = None


class GestorCache:
    def __init__(
        self,
        ruta_base_datos: Optional[Path | str] = None,
        ruta_db_sesiones: Optional[Path | str] = None,
        ruta_db_proyectos: Optional[Path | str] = None,
    ) -> None:
        if ruta_base_datos is None:
            self.ruta_db_config = RUTA_DB_CONFIG_PREDETERMINADA
            self.ruta_db = self.ruta_db_config
            self.ruta_db_sesiones = (
                Path(ruta_db_sesiones) if ruta_db_sesiones else RUTA_DB_SESIONES_PREDETERMINADA
            )
            self.ruta_db_proyectos = (
                Path(ruta_db_proyectos) if ruta_db_proyectos else RUTA_DB_PROYECTOS_PREDETERMINADA
            )
        else:
            ruta_base = Path(ruta_base_datos)
            if ruta_base.suffix == "":
                self.ruta_db_config = ruta_base / "config.db"
                base_dir = ruta_base
                prefijo = ""
            else:
                self.ruta_db_config = ruta_base
                base_dir = ruta_base.parent
                prefijo = "" if ruta_base.name in ("config.db", "guarida.db") else f"{ruta_base.stem}_"
            self.ruta_db = self.ruta_db_config
            self.ruta_db_sesiones = (
                Path(ruta_db_sesiones) if ruta_db_sesiones else (base_dir / f"{prefijo}sesiones_chat.db")
            )
            self.ruta_db_proyectos = (
                Path(ruta_db_proyectos) if ruta_db_proyectos else (base_dir / f"{prefijo}proyecto_grafo.db")
            )

        self.ruta_db_config.parent.mkdir(parents=True, exist_ok=True)
        self.ruta_db_sesiones.parent.mkdir(parents=True, exist_ok=True)
        self.ruta_db_proyectos.parent.mkdir(parents=True, exist_ok=True)
        self.inicializar_tablas()

    @contextmanager
    def _abrir_sesion_sqlite(self, ruta_archivo: Path) -> Generator[sqlite3.Connection, None, None]:
        conexion = sqlite3.connect(str(ruta_archivo), timeout=30.0)
        try:
            conexion.row_factory = sqlite3.Row
            conexion.execute("PRAGMA foreign_keys = ON;")
            try:
                conexion.execute("PRAGMA journal_mode = WAL;")
            except sqlite3.OperationalError:
                # Si el disco esta lleno o en solo lectura, evitar abortar lecturas por WAL
                pass
            yield conexion
            conexion.commit()
        finally:
            conexion.close()

    @contextmanager
    def sesion(self) -> Generator[sqlite3.Connection, None, None]:
        with self._abrir_sesion_sqlite(self.ruta_db_config) as conexion:
            yield conexion

    @contextmanager
    def sesion_config(self) -> Generator[sqlite3.Connection, None, None]:
        with self._abrir_sesion_sqlite(self.ruta_db_config) as conexion:
            yield conexion

    @contextmanager
    def sesion_proyectos(self) -> Generator[sqlite3.Connection, None, None]:
        with self._abrir_sesion_sqlite(self.ruta_db_proyectos) as conexion:
            yield conexion

    @contextmanager
    def sesion_chat(self) -> Generator[sqlite3.Connection, None, None]:
        with self._abrir_sesion_sqlite(self.ruta_db_sesiones) as conexion:
            yield conexion

    def inicializar_tablas(self) -> None:
        with self.sesion_config() as conexion:
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS modelos (
                    id TEXT PRIMARY KEY,
                    repo_hf TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    ruta_local TEXT NOT NULL,
                    estado TEXT NOT NULL,
                    motivo_descarte TEXT,
                    license TEXT,
                    training_summary_url TEXT
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS benchmarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    modelo_id TEXT NOT NULL,
                    hash_hardware TEXT NOT NULL,
                    binario_usado TEXT NOT NULL,
                    n_gpu_layers INTEGER NOT NULL,
                    ctx_size INTEGER NOT NULL,
                    tok_s REAL NOT NULL,
                    gtt_pico_mb REAL NOT NULL,
                    exito_tool_calling INTEGER NOT NULL,
                    FOREIGN KEY (modelo_id) REFERENCES modelos(id) ON DELETE CASCADE
                );
                """
            )
            conexion.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_benchmarks_lookup
                ON benchmarks(modelo_id, hash_hardware);
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS modulos_instalados (
                    nombre TEXT PRIMARY KEY,
                    fecha TEXT NOT NULL
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS configuraciones_optimas (
                    modelo_id TEXT NOT NULL,
                    hash_hardware TEXT NOT NULL,
                    n_gpu_layers INTEGER NOT NULL,
                    ctx_size INTEGER NOT NULL,
                    batch_size INTEGER NOT NULL,
                    kv_cache_tipo TEXT NOT NULL,
                    tok_s_medido REAL NOT NULL,
                    gtt_pico_mb REAL NOT NULL,
                    fecha_afinamiento TEXT NOT NULL,
                    motivo_descarte_o_nota TEXT,
                    es_recomendada INTEGER NOT NULL DEFAULT 1,
                    PRIMARY KEY (modelo_id, hash_hardware),
                    FOREIGN KEY (modelo_id) REFERENCES modelos(id) ON DELETE CASCADE
                );
                """
            )
            conexion.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_config_optima_lookup
                ON configuraciones_optimas(modelo_id, hash_hardware);
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS capacidades_binario (
                    sha256_binario TEXT PRIMARY KEY,
                    version_build TEXT NOT NULL,
                    flags_json TEXT NOT NULL,
                    dispositivos_json TEXT NOT NULL,
                    capacidades_completas_json TEXT NOT NULL,
                    fecha TEXT NOT NULL
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS bench_sesiones (
                    id TEXT PRIMARY KEY,
                    modelo_id TEXT NOT NULL,
                    sha256_modelo TEXT NOT NULL,
                    hash_hardware TEXT NOT NULL,
                    sha256_binario TEXT NOT NULL,
                    version_build TEXT NOT NULL,
                    hash_perfil_barrido TEXT NOT NULL,
                    hash_perfil_bateria TEXT NOT NULL,
                    objetivo TEXT NOT NULL,
                    estado TEXT NOT NULL,
                    inicio TEXT NOT NULL,
                    fin TEXT,
                    FOREIGN KEY (modelo_id) REFERENCES modelos(id) ON DELETE CASCADE
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS bench_configs (
                    id TEXT PRIMARY KEY,
                    sesion_id TEXT NOT NULL,
                    hash_config TEXT NOT NULL,
                    args_json TEXT NOT NULL,
                    etapa TEXT NOT NULL,
                    estado TEXT NOT NULL,
                    error_resumen TEXT,
                    mem_modelo_mb REAL DEFAULT 0.0,
                    mem_kv_mb REAL DEFAULT 0.0,
                    mem_compute_mb REAL DEFAULT 0.0,
                    ram_pico_mb REAL DEFAULT 0.0,
                    vram_pico_mb REAL DEFAULT 0.0,
                    gtt_pico_mb REAL DEFAULT 0.0,
                    score REAL DEFAULT 0.0,
                    FOREIGN KEY (sesion_id) REFERENCES bench_sesiones(id) ON DELETE CASCADE
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS bench_ejecuciones (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    config_id TEXT NOT NULL,
                    escenario TEXT NOT NULL,
                    rep INTEGER NOT NULL,
                    es_calentamiento INTEGER NOT NULL DEFAULT 0,
                    prompt_n INTEGER NOT NULL DEFAULT 0,
                    predicted_n INTEGER NOT NULL DEFAULT 0,
                    pp_tok_s REAL NOT NULL DEFAULT 0.0,
                    tg_tok_s REAL NOT NULL DEFAULT 0.0,
                    ttft_ms REAL NOT NULL DEFAULT 0.0,
                    latencia_total_ms REAL NOT NULL DEFAULT 0.0,
                    exito INTEGER NOT NULL DEFAULT 1,
                    calidad_pct REAL DEFAULT 100.0,
                    temperatura_c REAL,
                    pausa_termica_s REAL DEFAULT 0.0,
                    FOREIGN KEY (config_id) REFERENCES bench_configs(id) ON DELETE CASCADE
                );
                """
            )
            # Migración idempotente de columnas para configuraciones_optimas y tablas de tuning
            try:
                cols_ej = [row[1] for row in conexion.execute("PRAGMA table_info(bench_ejecuciones);").fetchall()]
                if "temperatura_c" not in cols_ej:
                    conexion.execute("ALTER TABLE bench_ejecuciones ADD COLUMN temperatura_c REAL;")
                if "pausa_termica_s" not in cols_ej:
                    conexion.execute("ALTER TABLE bench_ejecuciones ADD COLUMN pausa_termica_s REAL DEFAULT 0.0;")
                cols = [row[1] for row in conexion.execute("PRAGMA table_info(configuraciones_optimas);").fetchall()]
                if "threads" not in cols:
                    conexion.execute("ALTER TABLE configuraciones_optimas ADD COLUMN threads INTEGER;")
                if "ubatch_size" not in cols:
                    conexion.execute("ALTER TABLE configuraciones_optimas ADD COLUMN ubatch_size INTEGER;")
                if "flash_attn" not in cols:
                    conexion.execute("ALTER TABLE configuraciones_optimas ADD COLUMN flash_attn INTEGER;")
                if "extra_args_json" not in cols:
                    conexion.execute("ALTER TABLE configuraciones_optimas ADD COLUMN extra_args_json TEXT;")
                if "precision_pct" not in cols:
                    conexion.execute("ALTER TABLE configuraciones_optimas ADD COLUMN precision_pct REAL;")
                if "precision_desglose_json" not in cols:
                    conexion.execute("ALTER TABLE configuraciones_optimas ADD COLUMN precision_desglose_json TEXT;")
                if "score_general" not in cols:
                    conexion.execute("ALTER TABLE configuraciones_optimas ADD COLUMN score_general REAL;")

                conexion.execute(
                    """
                    CREATE TABLE IF NOT EXISTS estado_fases_libro (
                        fase_num INTEGER PRIMARY KEY,
                        completada INTEGER NOT NULL DEFAULT 0,
                        resumen TEXT DEFAULT '',
                        datos_json TEXT DEFAULT '{}',
                        fecha_actualizacion TEXT NOT NULL
                    );
                    """
                )
                conexion.execute(
                    """
                    CREATE TABLE IF NOT EXISTS preferencias_bunker (
                        clave TEXT PRIMARY KEY,
                        valor TEXT NOT NULL,
                        fecha_actualizacion TEXT NOT NULL
                    );
                    """
                )
                conexion.execute(
                    """
                    CREATE TABLE IF NOT EXISTS metricas_globales_modelos (
                        modelo_id TEXT NOT NULL,
                        hash_hardware TEXT NOT NULL,
                        nombre_legible TEXT NOT NULL DEFAULT '',
                        sistema_operativo TEXT NOT NULL DEFAULT '',
                        cpu_modelo TEXT NOT NULL DEFAULT '',
                        ram_total_gb REAL NOT NULL DEFAULT 0.0,
                        gpu_nombre TEXT NOT NULL DEFAULT '',
                        vram_gtt_gb REAL NOT NULL DEFAULT 0.0,
                        barrido_json TEXT NOT NULL DEFAULT '{}',
                        precision_json TEXT NOT NULL DEFAULT '{}',
                        cam_json TEXT NOT NULL DEFAULT '{}',
                        fecha_actualizacion TEXT NOT NULL,
                        PRIMARY KEY (modelo_id, hash_hardware)
                    );
                    """
                )
                conexion.execute(
                    """
                    CREATE TABLE IF NOT EXISTS tiempos_calibracion (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        modelo_id TEXT NOT NULL,
                        hash_hardware TEXT NOT NULL,
                        tipo_proceso TEXT NOT NULL,
                        tamano_gb REAL NOT NULL DEFAULT 0.0,
                        parametros_b REAL NOT NULL DEFAULT 0.0,
                        duracion_s REAL NOT NULL,
                        exito INTEGER NOT NULL DEFAULT 1,
                        fecha TEXT NOT NULL
                    );
                    """
                )
                conexion.execute(
                    """
                    CREATE TABLE IF NOT EXISTS hitos_ia (
                        id INTEGER PRIMARY KEY,
                        anio INTEGER NOT NULL,
                        titulo_es TEXT NOT NULL,
                        descripcion_es TEXT NOT NULL,
                        titulo_en TEXT NOT NULL,
                        descripcion_en TEXT NOT NULL
                    );
                    """
                )
                conexion.execute(
                    """
                    CREATE TABLE IF NOT EXISTS catalogo_verificado (
                        tipo TEXT NOT NULL,
                        id TEXT NOT NULL,
                        url_verificada TEXT NOT NULL,
                        sha256_verificado TEXT,
                        repo_origen TEXT,
                        filename TEXT,
                        estado_http INTEGER,
                        actualizado_en TEXT NOT NULL,
                        PRIMARY KEY (tipo, id)
                    );
                    """
                )

                cols_bc = [row[1] for row in conexion.execute("PRAGMA table_info(bench_configs);").fetchall()]
                if "precision_pct" not in cols_bc:
                    conexion.execute("ALTER TABLE bench_configs ADD COLUMN precision_pct REAL DEFAULT 100.0;")

                cols_be = [row[1] for row in conexion.execute("PRAGMA table_info(bench_ejecuciones);").fetchall()]
                if "detalles_json" not in cols_be:
                    conexion.execute("ALTER TABLE bench_ejecuciones ADD COLUMN detalles_json TEXT;")
            except Exception as _exc_ign:
                _logger_cache.debug("Excepcion controlada en cache.py: %s", _exc_ign)

        with self.sesion_proyectos() as conexion:
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS proyectos (
                    id TEXT PRIMARY KEY,
                    nombre TEXT NOT NULL,
                    descripcion TEXT NOT NULL,
                    ruta_directorio TEXT NOT NULL,
                    fecha_creacion TEXT NOT NULL
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS documentos_proyecto (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    proyecto_id TEXT NOT NULL,
                    ruta_relativa TEXT NOT NULL,
                    ruta_absoluta TEXT NOT NULL,
                    tipo_documento TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    nodos_ast_count INTEGER DEFAULT 0,
                    n_tokens_est INTEGER DEFAULT 0,
                    fecha_indexacion TEXT NOT NULL,
                    FOREIGN KEY (proyecto_id) REFERENCES proyectos(id) ON DELETE CASCADE
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS embeddings_cache (
                    clave TEXT PRIMARY KEY,
                    modelo_emb_id TEXT NOT NULL,
                    dimensiones INTEGER NOT NULL,
                    vector BLOB NOT NULL,
                    fecha TEXT NOT NULL
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS nodos_ast_grafo (
                    id_nodo TEXT NOT NULL,
                    proyecto_id TEXT NOT NULL,
                    tipo TEXT NOT NULL,
                    nombre TEXT NOT NULL,
                    ruta_archivo TEXT NOT NULL,
                    linea_inicio INTEGER NOT NULL,
                    linea_fin INTEGER NOT NULL,
                    resumen_sintactico TEXT DEFAULT '',
                    PRIMARY KEY (proyecto_id, id_nodo),
                    FOREIGN KEY (proyecto_id) REFERENCES proyectos(id) ON DELETE CASCADE
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS relaciones_ast_grafo (
                    proyecto_id TEXT NOT NULL,
                    origen_id TEXT NOT NULL,
                    destino_id TEXT NOT NULL,
                    tipo_relacion TEXT NOT NULL,
                    PRIMARY KEY (proyecto_id, origen_id, destino_id, tipo_relacion),
                    FOREIGN KEY (proyecto_id) REFERENCES proyectos(id) ON DELETE CASCADE
                );
                """
            )
            conexion.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_rel_ast_origen
                ON relaciones_ast_grafo(proyecto_id, origen_id, tipo_relacion);
                """
            )
            conexion.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_rel_ast_destino
                ON relaciones_ast_grafo(proyecto_id, destino_id, tipo_relacion);
                """
            )

        with self.sesion_chat() as conexion:
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS sesiones_chat (
                    id TEXT PRIMARY KEY,
                    proyecto_id TEXT,
                    modelo_id TEXT NOT NULL,
                    titulo TEXT NOT NULL,
                    fecha_creacion TEXT NOT NULL,
                    fecha_actualizacion TEXT NOT NULL
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS mensajes_chat (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sesion_id TEXT NOT NULL,
                    rol TEXT NOT NULL,
                    contenido TEXT NOT NULL DEFAULT '',
                    tokens_prompt INTEGER DEFAULT 0,
                    tokens_generados INTEGER DEFAULT 0,
                    fuentes_ast_json TEXT,
                    fecha TEXT NOT NULL,
                    FOREIGN KEY (sesion_id) REFERENCES sesiones_chat(id) ON DELETE CASCADE
                );
                """
            )
            conexion.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_mensajes_chat_sesion
                ON mensajes_chat(sesion_id);
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS contenido_mensajes (
                    mensaje_id INTEGER PRIMARY KEY,
                    hash_sha256 TEXT NOT NULL,
                    compresion TEXT NOT NULL,
                    datos_contenido BLOB NOT NULL,
                    FOREIGN KEY (mensaje_id) REFERENCES mensajes_chat(id) ON DELETE CASCADE
                );
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS hechos_memoria (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    proyecto_id TEXT,
                    sesion_id TEXT,
                    mensaje_id INTEGER,
                    sujeto TEXT NOT NULL,
                    predicado TEXT NOT NULL,
                    objeto TEXT NOT NULL,
                    origen_tipo TEXT NOT NULL DEFAULT 'chat',
                    sha_origen TEXT NOT NULL,
                    estado TEXT NOT NULL DEFAULT 'activo',
                    sustituido_por_id INTEGER,
                    fecha_creacion TEXT NOT NULL,
                    fecha_superseded TEXT,
                    FOREIGN KEY (sustituido_por_id) REFERENCES hechos_memoria(id) ON DELETE SET NULL
                );
                """
            )
            conexion.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_hechos_memoria_lookup
                ON hechos_memoria(proyecto_id, sesion_id, estado, sujeto, predicado);
                """
            )
            conexion.execute(
                """
                CREATE TABLE IF NOT EXISTS fichas_l1 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ambito_clave TEXT NOT NULL,
                    proyecto_id TEXT,
                    sesion_id TEXT,
                    version INTEGER NOT NULL,
                    hash_hechos TEXT NOT NULL,
                    contenido_l1 TEXT NOT NULL,
                    num_hechos INTEGER NOT NULL DEFAULT 0,
                    motivo TEXT NOT NULL DEFAULT 'manual',
                    es_activa INTEGER NOT NULL DEFAULT 1,
                    fecha_creacion TEXT NOT NULL
                );
                """
            )
            conexion.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_fichas_l1_ambito
                ON fichas_l1(ambito_clave, es_activa, version DESC);
                """
            )

        self._migrar_desde_guarida_db_legacy()

    def _migrar_desde_guarida_db_legacy(self) -> None:
        """Migra de forma idempotente registros desde ~/.guarida/guarida.db hacia las bases segregadas."""
        if self.ruta_db_config.name != "config.db":
            return
        ruta_legacy = self.ruta_db_config.parent / "guarida.db"
        if not ruta_legacy.exists() or not ruta_legacy.is_file():
            return

        conn_legacy: Optional[sqlite3.Connection] = None
        try:
            conn_legacy = sqlite3.connect(
                f"{ruta_legacy.resolve().as_uri()}?mode=ro", uri=True, timeout=10.0
            )
            conn_legacy.row_factory = sqlite3.Row
            tablas_legacy = {
                row[0]
                for row in conn_legacy.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table';"
                ).fetchall()
            }

            def _copiar_grupo(sesion_ctx: Any, tablas: tuple[str, ...]) -> None:
                presentes = [t for t in tablas if t in tablas_legacy]
                if not presentes:
                    return
                with sesion_ctx() as conn_dest:
                    for tabla in presentes:
                        try:
                            cols_orig = [
                                r[1]
                                for r in conn_legacy.execute(f"PRAGMA table_info({tabla});").fetchall()
                            ]
                            cols_dest = [
                                r[1]
                                for r in conn_dest.execute(f"PRAGMA table_info({tabla});").fetchall()
                            ]
                            comunes = [c for c in cols_orig if c in cols_dest]
                            if not comunes:
                                continue
                            cols_sql = ", ".join(comunes)
                            placeholders = ", ".join("?" for _ in comunes)
                            filas = conn_legacy.execute(f"SELECT {cols_sql} FROM {tabla};").fetchall()
                            if filas:
                                conn_dest.executemany(
                                    f"INSERT OR IGNORE INTO {tabla} ({cols_sql}) VALUES ({placeholders});",
                                    [tuple(f[c] for c in comunes) for f in filas],
                                )
                        except Exception:
                            continue

            _copiar_grupo(
                self.sesion_config,
                (
                    "modelos",
                    "modulos_instalados",
                    "capacidades_binario",
                    "benchmarks",
                    "configuraciones_optimas",
                    "bench_sesiones",
                    "bench_configs",
                    "bench_ejecuciones",
                ),
            )
            _copiar_grupo(
                self.sesion_proyectos,
                ("proyectos", "documentos_proyecto", "embeddings_cache"),
            )
            _copiar_grupo(
                self.sesion_chat,
                ("sesiones_chat",),
            )
        except Exception as _exc_ign:
            _logger_cache.debug("Excepcion controlada en cache.py: %s", _exc_ign)
        finally:
            if conn_legacy is not None:
                try:
                    conn_legacy.close()
                except Exception as _exc_ign:
                    _logger_cache.debug("Excepcion controlada en cache.py: %s", _exc_ign)

    def guardar_modelo(self, modelo: ModeloRegistro) -> None:
        with self.sesion() as conexion:
            conexion.execute(
                """
                INSERT INTO modelos (
                    id, repo_hf, filename, ruta_local,
                    estado, motivo_descarte, license, training_summary_url
                )
                VALUES (:id, :repo_hf, :filename, :ruta_local, :estado, :motivo_descarte, :license, :training_summary_url)
                ON CONFLICT(id) DO UPDATE SET
                    repo_hf = excluded.repo_hf,
                    filename = excluded.filename,
                    ruta_local = excluded.ruta_local,
                    estado = excluded.estado,
                    motivo_descarte = excluded.motivo_descarte,
                    license = excluded.license,
                    training_summary_url = excluded.training_summary_url;
                """,
                asdict(modelo),
            )

    def obtener_modelo(self, modelo_id: str) -> Optional[dict[str, Any]]:
        with self.sesion() as conexion:
            cursor = conexion.execute(
                "SELECT * FROM modelos WHERE id = ?;",
                (modelo_id,),
            )
            fila = cursor.fetchone()
            if fila:
                return dict(fila)
            return None

    def listar_modelos(self, estado: Optional[str] = None) -> list[dict[str, Any]]:
        with self.sesion() as conexion:
            if estado:
                cursor = conexion.execute(
                    "SELECT * FROM modelos WHERE estado = ? ORDER BY id ASC;",
                    (estado,),
                )
            else:
                cursor = conexion.execute(
                    "SELECT * FROM modelos ORDER BY id ASC;"
                )
            return [dict(fila) for fila in cursor.fetchall()]

    def actualizar_estado_modelo(
        self, modelo_id: str, estado: str, motivo_descarte: Optional[str] = None
    ) -> None:
        with self.sesion() as conexion:
            conexion.execute(
                """
                UPDATE modelos
                SET estado = ?, motivo_descarte = ?
                WHERE id = ?;
                """,
                (estado, motivo_descarte, modelo_id),
            )

    def eliminar_modelo(self, modelo_id: str) -> bool:
        """Elimina el registro de un modelo de la base de datos."""
        with self.sesion() as conexion:
            cursor = conexion.execute("DELETE FROM modelos WHERE id = ?;", (modelo_id,))
            return cursor.rowcount > 0

    def guardar_benchmark(self, benchmark: BenchmarkRegistro) -> int:
        with self.sesion() as conexion:
            cursor = conexion.execute(
                """
                INSERT INTO benchmarks (
                    modelo_id, hash_hardware, binario_usado,
                    n_gpu_layers, ctx_size, tok_s, gtt_pico_mb, exito_tool_calling
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    benchmark.modelo_id,
                    benchmark.hash_hardware,
                    benchmark.binario_usado,
                    benchmark.n_gpu_layers,
                    benchmark.ctx_size,
                    benchmark.tok_s,
                    benchmark.gtt_pico_mb,
                    1 if benchmark.exito_tool_calling else 0,
                ),
            )
            return int(cursor.lastrowid)

    def obtener_benchmark(
        self, modelo_id: str, hash_hardware: str
    ) -> Optional[dict[str, Any]]:
        with self.sesion() as conexion:
            cursor = conexion.execute(
                """
                SELECT * FROM benchmarks
                WHERE modelo_id = ? AND hash_hardware = ?
                ORDER BY exito_tool_calling DESC, tok_s DESC
                LIMIT 1;
                """,
                (modelo_id, hash_hardware),
            )
            fila = cursor.fetchone()
            if fila:
                resultado = dict(fila)
                resultado["exito_tool_calling"] = bool(resultado["exito_tool_calling"])
                return resultado
            return None

    def listar_benchmarks_por_modelo(
        self, modelo_id: str, hash_hardware: Optional[str] = None
    ) -> list[dict[str, Any]]:
        with self.sesion() as conexion:
            if hash_hardware:
                cursor = conexion.execute(
                    """
                    SELECT * FROM benchmarks
                    WHERE modelo_id = ? AND hash_hardware = ?
                    ORDER BY id DESC;
                    """,
                    (modelo_id, hash_hardware),
                )
            else:
                cursor = conexion.execute(
                    """
                    SELECT * FROM benchmarks
                    WHERE modelo_id = ?
                    ORDER BY id DESC;
                    """,
                    (modelo_id,),
                )
            resultados = []
            for fila in cursor.fetchall():
                elemento = dict(fila)
                elemento["exito_tool_calling"] = bool(elemento["exito_tool_calling"])
                resultados.append(elemento)
            return resultados

    def guardar_configuracion_optima(self, config: ConfiguracionOptimaRegistro) -> None:
        with self.sesion() as conexion:
            conexion.execute(
                """
                INSERT INTO configuraciones_optimas (
                    modelo_id, hash_hardware, n_gpu_layers, ctx_size,
                    batch_size, kv_cache_tipo, tok_s_medido, gtt_pico_mb,
                    fecha_afinamiento, motivo_descarte_o_nota, es_recomendada,
                    threads, ubatch_size, flash_attn, extra_args_json, precision_pct
                )
                VALUES (
                    :modelo_id, :hash_hardware, :n_gpu_layers, :ctx_size,
                    :batch_size, :kv_cache_tipo, :tok_s_medido, :gtt_pico_mb,
                    :fecha_afinamiento, :motivo_descarte_o_nota, :es_recomendada,
                    :threads, :ubatch_size, :flash_attn, :extra_args_json, :precision_pct
                )
                ON CONFLICT(modelo_id, hash_hardware) DO UPDATE SET
                    n_gpu_layers = excluded.n_gpu_layers,
                    ctx_size = excluded.ctx_size,
                    batch_size = excluded.batch_size,
                    kv_cache_tipo = excluded.kv_cache_tipo,
                    tok_s_medido = excluded.tok_s_medido,
                    gtt_pico_mb = excluded.gtt_pico_mb,
                    fecha_afinamiento = excluded.fecha_afinamiento,
                    motivo_descarte_o_nota = excluded.motivo_descarte_o_nota,
                    es_recomendada = excluded.es_recomendada,
                    threads = excluded.threads,
                    ubatch_size = excluded.ubatch_size,
                    flash_attn = excluded.flash_attn,
                    extra_args_json = excluded.extra_args_json,
                    precision_pct = excluded.precision_pct;
                """,
                {
                    "modelo_id": config.modelo_id,
                    "hash_hardware": config.hash_hardware,
                    "n_gpu_layers": config.n_gpu_layers,
                    "ctx_size": config.ctx_size,
                    "batch_size": config.batch_size,
                    "kv_cache_tipo": config.kv_cache_tipo,
                    "tok_s_medido": config.tok_s_medido,
                    "gtt_pico_mb": config.gtt_pico_mb,
                    "fecha_afinamiento": config.fecha_afinamiento,
                    "motivo_descarte_o_nota": config.motivo_descarte_o_nota,
                    "es_recomendada": 1 if config.es_recomendada else 0,
                    "threads": config.threads,
                    "ubatch_size": config.ubatch_size,
                    "flash_attn": config.flash_attn,
                    "extra_args_json": config.extra_args_json,
                    "precision_pct": config.precision_pct,
                },
            )

    def obtener_configuracion_optima(
        self, modelo_id: str, hash_hardware: str
    ) -> Optional[dict[str, Any]]:
        import json

        with self.sesion() as conexion:
            cursor = conexion.execute(
                """
                SELECT * FROM configuraciones_optimas
                WHERE modelo_id = ? AND hash_hardware = ?;
                """,
                (modelo_id, hash_hardware),
            )
            fila = cursor.fetchone()
            if fila:
                resultado = dict(fila)
                resultado["es_recomendada"] = bool(resultado["es_recomendada"])
                resultado["origen_config"] = "configuraciones_optimas"
                return resultado

            # Fallback automático: buscar la mejor configuración probada en bench_configs PARA ESTE MISMO HARDWARE
            cursor_bench = conexion.execute(
                """
                SELECT bc.args_json, bc.score, bc.gtt_pico_mb, bc.precision_pct, bs.inicio
                FROM bench_configs bc
                JOIN bench_sesiones bs ON bc.sesion_id = bs.id
                WHERE bs.modelo_id = ? AND bs.hash_hardware = ? AND bc.estado = 'ok'
                ORDER BY bc.score DESC
                LIMIT 1;
                """,
                (modelo_id, hash_hardware),
            )
            fb = cursor_bench.fetchone()
            if fb and fb["args_json"]:
                try:
                    args = json.loads(fb["args_json"])
                    return {
                        "modelo_id": modelo_id,
                        "hash_hardware": hash_hardware,
                        "n_gpu_layers": args.get("n_gpu_layers", 0),
                        "ctx_size": args.get("ctx_size", 4096),
                        "batch_size": args.get("batch_size", 512),
                        "ubatch_size": args.get("ubatch_size", 512),
                        "threads": args.get("threads", 4),
                        "kv_cache_tipo": args.get("kv_cache_type") or args.get("kv_cache_tipo") or "f16",
                        "flash_attn": 1 if args.get("flash_attn") else 0,
                        "tok_s_medido": 0.0,
                        "gtt_pico_mb": fb["gtt_pico_mb"] or 0.0,
                        "precision_pct": fb["precision_pct"],
                        "motivo_descarte_o_nota": f"Mejor config de benchmark (Score: {fb['score']:.2f})",
                        "es_recomendada": True,
                        "origen_config": "bench_configs",
                    }
                except Exception as _exc_ign:
                    _logger_cache.debug("Excepcion controlada en cache.py: %s", _exc_ign)
            return None

    def listar_configuraciones_optimas(
        self, hash_hardware: Optional[str] = None
    ) -> list[dict[str, Any]]:
        with self.sesion() as conexion:
            if hash_hardware:
                cursor = conexion.execute(
                    """
                    SELECT co.*, m.filename, m.estado, m.license
                    FROM configuraciones_optimas co
                    LEFT JOIN modelos m ON co.modelo_id = m.id
                    WHERE co.hash_hardware = ?
                    ORDER BY co.es_recomendada DESC, co.tok_s_medido DESC;
                    """,
                    (hash_hardware,),
                )
            else:
                cursor = conexion.execute(
                    """
                    SELECT co.*, m.filename, m.estado, m.license
                    FROM configuraciones_optimas co
                    LEFT JOIN modelos m ON co.modelo_id = m.id
                    ORDER BY co.es_recomendada DESC, co.tok_s_medido DESC;
                    """
                )
            resultados = []
            for fila in cursor.fetchall():
                item = dict(fila)
                item["es_recomendada"] = bool(item["es_recomendada"])
                resultados.append(item)
            return resultados

    def registrar_modulo_instalado(self, nombre: str) -> None:
        marca_tiempo = datetime.now(timezone.utc).isoformat()
        with self.sesion() as conexion:
            conexion.execute(
                """
                INSERT INTO modulos_instalados (nombre, fecha)
                VALUES (?, ?)
                ON CONFLICT(nombre) DO UPDATE SET fecha = excluded.fecha;
                """,
                (nombre, marca_tiempo),
            )

    def verificar_modulo_instalado(self, nombre: str) -> bool:
        with self.sesion() as conexion:
            cursor = conexion.execute(
                "SELECT 1 FROM modulos_instalados WHERE nombre = ?;",
                (nombre,),
            )
            return cursor.fetchone() is not None

    def obtener_modulos_instalados(self) -> list[dict[str, Any]]:
        with self.sesion() as conexion:
            cursor = conexion.execute(
                "SELECT nombre, fecha FROM modulos_instalados ORDER BY nombre ASC;"
            )
            return [dict(fila) for fila in cursor.fetchall()]

    # --- Métodos para Proyectos y Documentos (NotebookLM Local / Repositorio) ---

    def guardar_proyecto(self, proyecto: ProyectoRegistro) -> None:
        with self.sesion_proyectos() as conexion:
            conexion.execute(
                """
                INSERT INTO proyectos (id, nombre, descripcion, ruta_directorio, fecha_creacion)
                VALUES (:id, :nombre, :descripcion, :ruta_directorio, :fecha_creacion)
                ON CONFLICT(id) DO UPDATE SET
                    nombre = excluded.nombre,
                    descripcion = excluded.descripcion,
                    ruta_directorio = excluded.ruta_directorio;
                """,
                asdict(proyecto),
            )

    def obtener_proyecto(self, proyecto_id: str) -> Optional[dict[str, Any]]:
        with self.sesion_proyectos() as conexion:
            cursor = conexion.execute(
                "SELECT * FROM proyectos WHERE id = ?;", (proyecto_id,)
            )
            fila = cursor.fetchone()
            return dict(fila) if fila else None

    def listar_proyectos(self) -> list[dict[str, Any]]:
        with self.sesion_proyectos() as conexion:
            cursor = conexion.execute(
                "SELECT * FROM proyectos ORDER BY fecha_creacion DESC;"
            )
            return [dict(fila) for fila in cursor.fetchall()]

    def eliminar_proyecto(self, proyecto_id: str) -> bool:
        with self.sesion_proyectos() as conexion:
            cursor = conexion.execute(
                "DELETE FROM proyectos WHERE id = ?;", (proyecto_id,)
            )
            eliminado = cursor.rowcount > 0
        if eliminado:
            with self.sesion_chat() as conexion_chat:
                conexion_chat.execute(
                    "UPDATE sesiones_chat SET proyecto_id = NULL WHERE proyecto_id = ?;",
                    (proyecto_id,),
                )
                conexion_chat.execute(
                    "UPDATE hechos_memoria SET proyecto_id = NULL WHERE proyecto_id = ?;",
                    (proyecto_id,),
                )
        return eliminado

    def guardar_documento_proyecto(self, doc: DocumentoProyectoRegistro) -> int:
        with self.sesion_proyectos() as conexion:
            cursor = conexion.execute(
                """
                INSERT INTO documentos_proyecto (
                    proyecto_id, ruta_relativa, ruta_absoluta, tipo_documento,
                    sha256, nodos_ast_count, n_tokens_est, fecha_indexacion
                )
                VALUES (
                    :proyecto_id, :ruta_relativa, :ruta_absoluta, :tipo_documento,
                    :sha256, :nodos_ast_count, :n_tokens_est, :fecha_indexacion
                );
                """,
                {
                    "proyecto_id": doc.proyecto_id,
                    "ruta_relativa": doc.ruta_relativa,
                    "ruta_absoluta": doc.ruta_absoluta,
                    "tipo_documento": doc.tipo_documento,
                    "sha256": doc.sha256,
                    "nodos_ast_count": doc.nodos_ast_count,
                    "n_tokens_est": doc.n_tokens_est,
                    "fecha_indexacion": doc.fecha_indexacion,
                },
            )
            return cursor.lastrowid or 0

    def listar_documentos_proyecto(self, proyecto_id: str) -> list[dict[str, Any]]:
        with self.sesion_proyectos() as conexion:
            cursor = conexion.execute(
                "SELECT * FROM documentos_proyecto WHERE proyecto_id = ? ORDER BY ruta_relativa ASC;",
                (proyecto_id,),
            )
            return [dict(fila) for fila in cursor.fetchall()]

    def eliminar_documentos_proyecto(self, proyecto_id: str) -> None:
        with self.sesion_proyectos() as conexion:
            conexion.execute("DELETE FROM documentos_proyecto WHERE proyecto_id = ?;", (proyecto_id,))

    def eliminar_documento_proyecto(self, proyecto_id: str, ruta_relativa: str) -> bool:
        """Elimina un documento especifico del proyecto y sus nodos/aristas AST asociados."""
        ruta_norm = (ruta_relativa or "").strip()
        ruta_alt = ruta_norm.replace("/", "\\") if "/" in ruta_norm else ruta_norm.replace("\\", "/")
        with self.sesion_proyectos() as conexion:
            cur = conexion.execute(
                "DELETE FROM documentos_proyecto WHERE proyecto_id = ? AND ruta_relativa IN (?, ?);",
                (proyecto_id, ruta_norm, ruta_alt),
            )
            nodos_ids = [
                r[0]
                for r in conexion.execute(
                    "SELECT id_nodo FROM nodos_ast_grafo WHERE proyecto_id = ? AND ruta_archivo IN (?, ?);",
                    (proyecto_id, ruta_norm, ruta_alt),
                ).fetchall()
            ]
            if nodos_ids:
                ph = ", ".join("?" for _ in nodos_ids)
                conexion.execute(
                    f"DELETE FROM relaciones_ast_grafo WHERE proyecto_id = ? AND (origen_id IN ({ph}) OR destino_id IN ({ph}));",
                    [proyecto_id, *nodos_ids, *nodos_ids],
                )
                conexion.execute(
                    f"DELETE FROM nodos_ast_grafo WHERE proyecto_id = ? AND id_nodo IN ({ph});",
                    [proyecto_id, *nodos_ids],
                )
            return cur.rowcount > 0

    # --- Caché persistente de embeddings (indexación incremental) ---

    def guardar_embedding(self, clave: str, modelo_emb_id: str, vector: list[float]) -> None:
        import array

        datos = array.array("f", vector).tobytes()
        with self.sesion_proyectos() as conexion:
            conexion.execute(
                """
                INSERT INTO embeddings_cache (clave, modelo_emb_id, dimensiones, vector, fecha)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(clave) DO UPDATE SET
                    vector = excluded.vector,
                    dimensiones = excluded.dimensiones,
                    fecha = excluded.fecha;
                """,
                (clave, modelo_emb_id, len(vector), datos, datetime.now(timezone.utc).isoformat()),
            )

    def obtener_embedding(self, clave: str) -> Optional[list[float]]:
        import array

        with self.sesion_proyectos() as conexion:
            fila = conexion.execute(
                "SELECT dimensiones, vector FROM embeddings_cache WHERE clave = ?;", (clave,)
            ).fetchone()
        if not fila:
            return None
        arr = array.array("f")
        arr.frombytes(fila["vector"])
        if len(arr) != fila["dimensiones"]:
            return None
        return arr.tolist()

    def limpiar_embeddings_modelo(self, modelo_emb_id: str) -> int:
        with self.sesion_proyectos() as conexion:
            cur = conexion.execute(
                "DELETE FROM embeddings_cache WHERE modelo_emb_id = ?;", (modelo_emb_id,)
            )
            return cur.rowcount

    def obtener_documentos_hash(self, proyecto_id: str) -> dict[str, str]:
        """Mapa ruta_relativa -> sha256 de los documentos indexados previamente."""
        return {d["ruta_relativa"]: d["sha256"] for d in self.listar_documentos_proyecto(proyecto_id)}

    # --- Métodos para Sesiones y Mensajes de Chat ---

    def guardar_sesion_chat(self, sesion: SesionChatRegistro) -> None:
        with self.sesion_chat() as conexion:
            conexion.execute(
                """
                INSERT INTO sesiones_chat (id, proyecto_id, modelo_id, titulo, fecha_creacion, fecha_actualizacion)
                VALUES (:id, :proyecto_id, :modelo_id, :titulo, :fecha_creacion, :fecha_actualizacion)
                ON CONFLICT(id) DO UPDATE SET
                    titulo = excluded.titulo,
                    fecha_actualizacion = excluded.fecha_actualizacion;
                """,
                asdict(sesion),
            )

    def obtener_sesion_chat(self, sesion_id: str) -> Optional[dict[str, Any]]:
        with self.sesion_chat() as conexion:
            cursor = conexion.execute(
                "SELECT * FROM sesiones_chat WHERE id = ?;", (sesion_id,)
            )
            fila = cursor.fetchone()
            return dict(fila) if fila else None

    def listar_sesiones_chat(self, proyecto_id: Optional[str] = None) -> list[dict[str, Any]]:
        with self.sesion_chat() as conexion:
            if proyecto_id:
                cursor = conexion.execute(
                    "SELECT * FROM sesiones_chat WHERE proyecto_id = ? ORDER BY fecha_actualizacion DESC;",
                    (proyecto_id,),
                )
            else:
                cursor = conexion.execute(
                    "SELECT * FROM sesiones_chat ORDER BY fecha_actualizacion DESC;"
                )
            return [dict(fila) for fila in cursor.fetchall()]

    def eliminar_sesion_chat(self, sesion_id: str) -> bool:
        with self.sesion_chat() as conexion:
            cursor = conexion.execute("DELETE FROM sesiones_chat WHERE id = ?;", (sesion_id,))
            return cursor.rowcount > 0

    def guardar_mensaje_chat(self, msg: MensajeChatRegistro) -> int:
        compresion, datos_contenido, hash_sha256 = _comprimir_contenido_mensaje(msg.contenido)
        with self.sesion_chat() as conexion:
            cursor = conexion.execute(
                """
                INSERT INTO mensajes_chat (
                    sesion_id, rol, contenido, tokens_prompt, tokens_generados, fuentes_ast_json, fecha
                )
                VALUES (:sesion_id, :rol, :contenido, :tokens_prompt, :tokens_generados, :fuentes_ast_json, :fecha);
                """,
                {
                    "sesion_id": msg.sesion_id,
                    "rol": msg.rol,
                    "contenido": "",
                    "tokens_prompt": msg.tokens_prompt,
                    "tokens_generados": msg.tokens_generados,
                    "fuentes_ast_json": msg.fuentes_ast_json,
                    "fecha": msg.fecha,
                },
            )
            mensaje_id = int(cursor.lastrowid or 0)
            conexion.execute(
                """
                INSERT INTO contenido_mensajes (mensaje_id, hash_sha256, compresion, datos_contenido)
                VALUES (?, ?, ?, ?);
                """,
                (mensaje_id, hash_sha256, compresion, datos_contenido),
            )
            # Actualizar fecha de la sesión
            conexion.execute(
                "UPDATE sesiones_chat SET fecha_actualizacion = ? WHERE id = ?;",
                (msg.fecha, msg.sesion_id),
            )
            return mensaje_id

    def obtener_mensajes_sesion(self, sesion_id: str) -> list[dict[str, Any]]:
        with self.sesion_chat() as conexion:
            cursor = conexion.execute(
                """
                SELECT
                    m.id,
                    m.sesion_id,
                    m.rol,
                    m.contenido,
                    m.tokens_prompt,
                    m.tokens_generados,
                    m.fuentes_ast_json,
                    m.fecha,
                    cm.hash_sha256,
                    cm.compresion,
                    cm.datos_contenido
                FROM mensajes_chat m
                LEFT JOIN contenido_mensajes cm ON m.id = cm.mensaje_id
                WHERE m.sesion_id = ?
                ORDER BY m.id ASC;
                """,
                (sesion_id,),
            )
            mensajes: list[dict[str, Any]] = []
            for fila in cursor.fetchall():
                item = dict(fila)
                datos = item.pop("datos_contenido", None)
                compresion = item.get("compresion")
                if datos is not None and compresion:
                    item["contenido"] = _descomprimir_contenido_mensaje(compresion, bytes(datos))
                mensajes.append(item)
            return mensajes

    def obtener_metadatos_mensajes_sesion(self, sesion_id: str) -> list[dict[str, Any]]:
        with self.sesion_chat() as conexion:
            cursor = conexion.execute(
                """
                SELECT
                    id,
                    sesion_id,
                    rol,
                    tokens_prompt,
                    tokens_generados,
                    fuentes_ast_json,
                    fecha
                FROM mensajes_chat
                WHERE sesion_id = ?
                ORDER BY id ASC;
                """,
                (sesion_id,),
            )
            return [dict(fila) for fila in cursor.fetchall()]

    # --- Memoria Declarativa Inmutable (Hechos Activos / Superseded) ---

    def registrar_hecho_memoria(self, hecho: HechoMemoriaRegistro) -> int:
        sujeto = hecho.sujeto.strip()
        predicado = hecho.predicado.strip()
        objeto = hecho.objeto.strip()
        if not sujeto or not predicado or not objeto:
            raise ValueError("El hecho de memoria requiere sujeto, predicado y objeto no vacíos.")

        fecha = hecho.fecha_creacion or datetime.now(timezone.utc).isoformat()
        sha = hecho.sha_origen or hashlib.sha256(
            f"{sujeto}|{predicado}|{objeto}".encode("utf-8")
        ).hexdigest()

        if hecho.proyecto_id is not None:
            ambito_sql = "proyecto_id = ?"
            ambito_params: list[Any] = [hecho.proyecto_id]
        elif hecho.sesion_id is not None:
            ambito_sql = "proyecto_id IS NULL AND sesion_id = ?"
            ambito_params = [hecho.sesion_id]
        else:
            ambito_sql = "proyecto_id IS NULL AND sesion_id IS NULL"
            ambito_params = []

        with self.sesion_chat() as conexion:
            filas_activas = conexion.execute(
                f"""
                SELECT id, objeto FROM hechos_memoria
                WHERE estado = 'activo'
                  AND LOWER(sujeto) = LOWER(?)
                  AND LOWER(predicado) = LOWER(?)
                  AND {ambito_sql}
                ORDER BY id ASC;
                """,
                (sujeto, predicado, *ambito_params),
            ).fetchall()

            for fila in filas_activas:
                if str(fila["objeto"]).strip() == objeto:
                    return int(fila["id"])

            cursor = conexion.execute(
                """
                INSERT INTO hechos_memoria (
                    proyecto_id, sesion_id, mensaje_id, sujeto, predicado, objeto,
                    origen_tipo, sha_origen, estado, sustituido_por_id, fecha_creacion, fecha_superseded
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'activo', NULL, ?, NULL);
                """,
                (
                    hecho.proyecto_id,
                    hecho.sesion_id,
                    hecho.mensaje_id,
                    sujeto,
                    predicado,
                    objeto,
                    hecho.origen_tipo,
                    sha,
                    fecha,
                ),
            )
            nuevo_id = int(cursor.lastrowid or 0)

            for fila in filas_activas:
                conexion.execute(
                    """
                    UPDATE hechos_memoria
                    SET estado = 'superseded',
                        sustituido_por_id = ?,
                        fecha_superseded = ?
                    WHERE id = ?;
                    """,
                    (nuevo_id, fecha, int(fila["id"])),
                )

            return nuevo_id

    def listar_hechos_memoria(
        self,
        proyecto_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
        incluir_superseded: bool = False,
    ) -> list[dict[str, Any]]:
        condiciones: list[str] = []
        params: list[Any] = []

        if proyecto_id is not None and sesion_id is not None:
            condiciones.append("(proyecto_id = ? OR (proyecto_id IS NULL AND sesion_id = ?))")
            params.extend([proyecto_id, sesion_id])
        elif proyecto_id is not None:
            condiciones.append("proyecto_id = ?")
            params.append(proyecto_id)
        elif sesion_id is not None:
            condiciones.append("sesion_id = ?")
            params.append(sesion_id)

        if not incluir_superseded:
            condiciones.append("estado = 'activo'")

        where_sql = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""
        with self.sesion_chat() as conexion:
            cursor = conexion.execute(
                f"SELECT * FROM hechos_memoria {where_sql} ORDER BY id ASC;",
                params,
            )
            return [dict(fila) for fila in cursor.fetchall()]

    def guardar_ficha_l1(
        self,
        ambito_clave: str,
        contenido_l1: str,
        hash_hechos: str,
        num_hechos: int,
        proyecto_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
        motivo: str = "manual",
    ) -> dict[str, Any]:
        fecha = datetime.now(timezone.utc).isoformat()
        with self.sesion_chat() as conexion:
            activa = conexion.execute(
                """
                SELECT * FROM fichas_l1
                WHERE ambito_clave = ? AND es_activa = 1
                ORDER BY version DESC LIMIT 1;
                """,
                (ambito_clave,),
            ).fetchone()
            if activa and str(activa["hash_hechos"]) == hash_hechos:
                return dict(activa)

            fila_max = conexion.execute(
                "SELECT COALESCE(MAX(version), 0) AS max_v FROM fichas_l1 WHERE ambito_clave = ?;",
                (ambito_clave,),
            ).fetchone()
            nueva_version = int(fila_max["max_v"] if fila_max else 0) + 1

            conexion.execute(
                "UPDATE fichas_l1 SET es_activa = 0 WHERE ambito_clave = ? AND es_activa = 1;",
                (ambito_clave,),
            )
            cursor = conexion.execute(
                """
                INSERT INTO fichas_l1 (
                    ambito_clave, proyecto_id, sesion_id, version, hash_hechos,
                    contenido_l1, num_hechos, motivo, es_activa, fecha_creacion
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?);
                """,
                (
                    ambito_clave,
                    proyecto_id,
                    sesion_id,
                    nueva_version,
                    hash_hechos,
                    contenido_l1,
                    int(num_hechos),
                    motivo,
                    fecha,
                ),
            )
            nuevo_id = int(cursor.lastrowid or 0)
            return {
                "id": nuevo_id,
                "ambito_clave": ambito_clave,
                "proyecto_id": proyecto_id,
                "sesion_id": sesion_id,
                "version": nueva_version,
                "hash_hechos": hash_hechos,
                "contenido_l1": contenido_l1,
                "num_hechos": int(num_hechos),
                "motivo": motivo,
                "es_activa": 1,
                "fecha_creacion": fecha,
            }

    def obtener_ficha_l1_activa(self, ambito_clave: str) -> Optional[dict[str, Any]]:
        with self.sesion_chat() as conexion:
            fila = conexion.execute(
                """
                SELECT * FROM fichas_l1
                WHERE ambito_clave = ? AND es_activa = 1
                ORDER BY version DESC LIMIT 1;
                """,
                (ambito_clave,),
            ).fetchone()
            return dict(fila) if fila else None

    def listar_historial_fichas_l1(
        self, ambito_clave: str, limite: int = 20
    ) -> list[dict[str, Any]]:
        with self.sesion_chat() as conexion:
            filas = conexion.execute(
                """
                SELECT * FROM fichas_l1
                WHERE ambito_clave = ?
                ORDER BY version DESC
                LIMIT ?;
                """,
                (ambito_clave, int(limite)),
            ).fetchall()
            return [dict(f) for f in filas]

    def obtener_historial_hecho(
        self,
        sujeto: str,
        predicado: Optional[str] = None,
        proyecto_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        condiciones = ["LOWER(sujeto) = LOWER(?)"]
        params: list[Any] = [sujeto.strip()]

        if predicado is not None:
            condiciones.append("LOWER(predicado) = LOWER(?)")
            params.append(predicado.strip())
        if proyecto_id is not None:
            condiciones.append("proyecto_id = ?")
            params.append(proyecto_id)

        with self.sesion_chat() as conexion:
            cursor = conexion.execute(
                f"SELECT * FROM hechos_memoria WHERE {' AND '.join(condiciones)} ORDER BY id ASC;",
                params,
            )
            return [dict(fila) for fila in cursor.fetchall()]

    # --- Grafo Relacional AST (proyecto_grafo.db + WITH RECURSIVE) ---

    def guardar_grafo_ast_proyecto(
        self,
        proyecto_id: str,
        nodos: list[dict[str, Any]],
        relaciones: list[tuple[str, str, str]],
    ) -> None:
        with self.sesion_proyectos() as conexion:
            conexion.execute(
                "DELETE FROM relaciones_ast_grafo WHERE proyecto_id = ?;", (proyecto_id,)
            )
            conexion.execute(
                "DELETE FROM nodos_ast_grafo WHERE proyecto_id = ?;", (proyecto_id,)
            )
            if nodos:
                conexion.executemany(
                    """
                    INSERT OR REPLACE INTO nodos_ast_grafo (
                        id_nodo, proyecto_id, tipo, nombre, ruta_archivo,
                        linea_inicio, linea_fin, resumen_sintactico
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    [
                        (
                            str(n["id_nodo"]),
                            proyecto_id,
                            str(n["tipo"]),
                            str(n["nombre"]),
                            str(n["ruta_archivo"]),
                            int(n["linea_inicio"]),
                            int(n["linea_fin"]),
                            str(n.get("resumen_sintactico", "")),
                        )
                        for n in nodos
                    ],
                )
            if relaciones:
                conexion.executemany(
                    """
                    INSERT OR IGNORE INTO relaciones_ast_grafo (
                        proyecto_id, origen_id, destino_id, tipo_relacion
                    )
                    VALUES (?, ?, ?, ?);
                    """,
                    [
                        (proyecto_id, str(orig), str(dest), str(tipo_rel))
                        for orig, dest, tipo_rel in relaciones
                    ],
                )

    def expandir_dependencias_ast_recursivo(
        self,
        proyecto_id: str,
        nodos_semilla: list[str],
        max_profundidad: int = 2,
        incluir_entrantes: bool = True,
        limite: int = 12,
    ) -> list[dict[str, Any]]:
        semillas = list(dict.fromkeys(str(s) for s in nodos_semilla if s))
        if not semillas:
            return []

        prof_tope = max(1, min(int(max_profundidad), 5))
        placeholders = ", ".join("?" for _ in semillas)
        base_selects = " UNION ALL ".join(
            "SELECT ? AS nodo_id, 0 AS profundidad, NULL AS tipo_relacion, '|' || ? || '|' AS visitados"
            for _ in semillas
        )
        params: list[Any] = []
        for s in semillas:
            params.extend([s, s])
        params.append(proyecto_id)
        params.append(prof_tope)
        params.append(1 if incluir_entrantes else 0)
        params.append(proyecto_id)
        params.extend(semillas)
        params.append(max(1, int(limite)))

        sql = f"""
            WITH RECURSIVE recorrido(nodo_id, profundidad, tipo_relacion, visitados) AS (
                {base_selects}
                UNION ALL
                SELECT
                    CASE
                        WHEN r.origen_id = rec.nodo_id THEN r.destino_id
                        ELSE r.origen_id
                    END AS siguiente_id,
                    rec.profundidad + 1,
                    r.tipo_relacion,
                    rec.visitados || (
                        CASE
                            WHEN r.origen_id = rec.nodo_id THEN r.destino_id
                            ELSE r.origen_id
                        END
                    ) || '|'
                FROM recorrido rec
                JOIN relaciones_ast_grafo r ON r.proyecto_id = ?
                WHERE rec.profundidad < ?
                  AND r.tipo_relacion IN ('LLAMA_A', 'HEREDA_DE', 'IMPORTA', 'CONTIENE')
                  AND (
                      r.origen_id = rec.nodo_id
                      OR (? = 1 AND r.destino_id = rec.nodo_id)
                  )
                  AND INSTR(
                      rec.visitados,
                      '|' || (
                          CASE WHEN r.origen_id = rec.nodo_id THEN r.destino_id ELSE r.origen_id END
                      ) || '|'
                  ) = 0
            )
            SELECT
                n.id_nodo,
                n.tipo,
                n.nombre,
                n.ruta_archivo,
                n.linea_inicio,
                n.linea_fin,
                n.resumen_sintactico,
                MIN(rec.profundidad) AS profundidad,
                GROUP_CONCAT(DISTINCT rec.tipo_relacion) AS relaciones
            FROM recorrido rec
            JOIN nodos_ast_grafo n
              ON n.proyecto_id = ? AND n.id_nodo = rec.nodo_id
            WHERE rec.profundidad >= 1
              AND n.id_nodo NOT IN ({placeholders})
            GROUP BY n.id_nodo, n.tipo, n.nombre, n.ruta_archivo, n.linea_inicio, n.linea_fin, n.resumen_sintactico
            ORDER BY profundidad ASC, n.ruta_archivo ASC, n.linea_inicio ASC
            LIMIT ?;
        """

        with self.sesion_proyectos() as conexion:
            cursor = conexion.execute(sql, params)
            return [dict(fila) for fila in cursor.fetchall()]

    def buscar_nodos_ast(
        self,
        proyecto_id: str,
        consulta: str,
        limite: int = 10,
    ) -> list[dict[str, Any]]:
        """Busca nodos AST en SQLite por coincidencia exacta o parcial de nombre o ruta."""
        q = (consulta or "").strip()
        if not q:
            return []
        patron = f"%{q}%"
        with self.sesion_proyectos() as conexion:
            filas = conexion.execute(
                """
                SELECT id_nodo, tipo, nombre, ruta_archivo, linea_inicio, linea_fin, resumen_sintactico
                FROM nodos_ast_grafo
                WHERE proyecto_id = ?
                  AND tipo != 'modulo'
                  AND (nombre LIKE ? COLLATE NOCASE OR ruta_archivo LIKE ? COLLATE NOCASE)
                ORDER BY
                    CASE WHEN LOWER(nombre) = LOWER(?) THEN 0 ELSE 1 END,
                    ruta_archivo ASC,
                    linea_inicio ASC
                LIMIT ?;
                """,
                (proyecto_id, patron, patron, q, max(1, int(limite))),
            ).fetchall()
            return [dict(f) for f in filas]

    def calcular_blast_radius(
        self,
        proyecto_id: str,
        nodos_semilla: list[str],
        max_profundidad: int = 3,
        limite: int = 50,
    ) -> dict[str, Any]:
        """Calcula el radio de afectacion transitivo (callers, importadores, subclases y tests)."""
        semillas = list(dict.fromkeys(str(s) for s in nodos_semilla if s))
        if not semillas:
            return {
                "semillas": [],
                "total_afectados": 0,
                "nivel_riesgo": "bajo",
                "modulos_afectados": [],
                "tests_afectados": [],
                "simbolos_afectados": [],
            }

        prof_tope = max(1, min(int(max_profundidad), 6))
        placeholders = ", ".join("?" for _ in semillas)
        base_selects = " UNION ALL ".join(
            "SELECT ? AS nodo_id, 0 AS profundidad, NULL AS tipo_relacion, '|' || ? || '|' AS visitados"
            for _ in semillas
        )
        params: list[Any] = []
        for s in semillas:
            params.extend([s, s])
        params.extend([proyecto_id, prof_tope, proyecto_id])
        params.extend(semillas)
        params.append(max(1, int(limite)))

        sql = f"""
            WITH RECURSIVE impacto(nodo_id, profundidad, tipo_relacion, visitados) AS (
                {base_selects}
                UNION ALL
                SELECT
                    r.origen_id AS siguiente_id,
                    imp.profundidad + 1,
                    r.tipo_relacion,
                    imp.visitados || r.origen_id || '|'
                FROM impacto imp
                JOIN relaciones_ast_grafo r ON r.proyecto_id = ?
                WHERE imp.profundidad < ?
                  AND r.destino_id = imp.nodo_id
                  AND r.tipo_relacion IN ('LLAMA_A', 'HEREDA_DE', 'IMPORTA', 'CONTIENE')
                  AND INSTR(imp.visitados, '|' || r.origen_id || '|') = 0
            )
            SELECT
                n.id_nodo,
                n.tipo,
                n.nombre,
                n.ruta_archivo,
                n.linea_inicio,
                n.linea_fin,
                n.resumen_sintactico,
                MIN(imp.profundidad) AS profundidad,
                GROUP_CONCAT(DISTINCT imp.tipo_relacion) AS relaciones
            FROM impacto imp
            JOIN nodos_ast_grafo n
              ON n.proyecto_id = ? AND n.id_nodo = imp.nodo_id
            WHERE imp.profundidad >= 1
              AND n.id_nodo NOT IN ({placeholders})
            GROUP BY n.id_nodo, n.tipo, n.nombre, n.ruta_archivo, n.linea_inicio, n.linea_fin, n.resumen_sintactico
            ORDER BY profundidad ASC, n.ruta_archivo ASC, n.linea_inicio ASC
            LIMIT ?;
        """

        with self.sesion_proyectos() as conexion:
            afectados = [dict(f) for f in conexion.execute(sql, params).fetchall()]

        modulos = sorted(
            {str(a["ruta_archivo"]).replace("\\", "/") for a in afectados if a.get("ruta_archivo")}
        )
        tests = [
            m for m in modulos
            if m.startswith("tests/")
            or "/tests/" in m
            or Path(m).name.startswith("test_")
        ]
        n_mods = len(modulos)
        nivel_riesgo = "alto" if n_mods >= 5 or len(afectados) >= 12 else ("medio" if n_mods >= 2 or len(afectados) >= 4 else "bajo")
        return {
            "semillas": semillas,
            "total_afectados": len(afectados),
            "nivel_riesgo": nivel_riesgo,
            "modulos_afectados": modulos,
            "tests_afectados": tests,
            "simbolos_afectados": afectados,
        }

    def detectar_codigo_muerto(
        self,
        proyecto_id: str,
        incluir_tests: bool = False,
        limite: int = 100,
    ) -> list[dict[str, Any]]:
        """Detecta simbolos (clases, funciones, metodos) sin referencias entrantes LLAMA_A/IMPORTA/HEREDA_DE."""
        with self.sesion_proyectos() as conexion:
            filas = conexion.execute(
                """
                SELECT n.id_nodo, n.tipo, n.nombre, n.ruta_archivo, n.linea_inicio, n.linea_fin, n.resumen_sintactico
                FROM nodos_ast_grafo n
                WHERE n.proyecto_id = ?
                  AND n.tipo IN ('clase', 'funcion', 'metodo')
                  AND n.nombre NOT LIKE '\\_\\_%\\_\\_' ESCAPE '\\'
                  AND NOT EXISTS (
                      SELECT 1
                      FROM relaciones_ast_grafo r
                      WHERE r.proyecto_id = n.proyecto_id
                        AND r.destino_id = n.id_nodo
                        AND r.tipo_relacion IN ('LLAMA_A', 'IMPORTA', 'HEREDA_DE')
                        AND r.origen_id != n.id_nodo
                  )
                ORDER BY n.ruta_archivo ASC, n.linea_inicio ASC
                LIMIT ?;
                """,
                (proyecto_id, max(1, int(limite) * 2)),
            ).fetchall()

        salida: list[dict[str, Any]] = []
        for f in filas:
            item = dict(f)
            ruta = str(item.get("ruta_archivo", "")).replace("\\", "/")
            es_test = ruta.startswith("tests/") or "/tests/" in ruta or Path(ruta).name.startswith("test_")
            if not incluir_tests and es_test:
                continue
            salida.append(item)
            if len(salida) >= limite:
                break
        return salida

    def detectar_ciclos_ast(
        self,
        proyecto_id: str,
        max_ciclos: int = 20,
    ) -> list[list[str]]:
        """Detecta ciclos de dependencias (IMPORTA, LLAMA_A, HEREDA_DE) en el grafo AST."""
        with self.sesion_proyectos() as conexion:
            aristas = conexion.execute(
                """
                SELECT origen_id, destino_id
                FROM relaciones_ast_grafo
                WHERE proyecto_id = ?
                  AND tipo_relacion IN ('IMPORTA', 'LLAMA_A', 'HEREDA_DE')
                  AND origen_id != destino_id;
                """,
                (proyecto_id,),
            ).fetchall()

        grafo: dict[str, list[str]] = {}
        for orig, dest in aristas:
            grafo.setdefault(str(orig), []).append(str(dest))

        estado: dict[str, int] = {}  # 0=no visitado, 1=en pila, 2=cerrado
        pila: list[str] = []
        ciclos: list[list[str]] = []
        vistos_norm: set[tuple[str, ...]] = set()

        def _dfs(nodo: str) -> None:
            if len(ciclos) >= max_ciclos:
                return
            estado[nodo] = 1
            pila.append(nodo)
            for nxt in grafo.get(nodo, []):
                if len(ciclos) >= max_ciclos:
                    break
                st = estado.get(nxt, 0)
                if st == 1 and nxt in pila:
                    idx = pila.index(nxt)
                    ciclo = pila[idx:] + [nxt]
                    clave = tuple(sorted(ciclo[:-1]))
                    if clave not in vistos_norm:
                        vistos_norm.add(clave)
                        ciclos.append(ciclo)
                elif st == 0:
                    _dfs(nxt)
            pila.pop()
            estado[nodo] = 2

        for nodo in list(grafo.keys()):
            if len(ciclos) >= max_ciclos:
                break
            if estado.get(nodo, 0) == 0:
                _dfs(nodo)
        return ciclos

    # --- Libro de 10 Fases y Preferencias del Búnker ---

    def obtener_estado_fases(self) -> dict[int, dict[str, Any]]:
        """Devuelve el estado persistido de las fases del libro indexado por número de fase."""
        import json

        with self.sesion() as conexion:
            filas = conexion.execute(
                "SELECT fase_num, completada, resumen, datos_json, fecha_actualizacion FROM estado_fases_libro ORDER BY fase_num ASC;"
            ).fetchall()
        salida: dict[int, dict[str, Any]] = {}
        for f in filas:
            try:
                datos = json.loads(f["datos_json"] or "{}")
            except Exception:
                datos = {}
            salida[int(f["fase_num"])] = {
                "fase_num": int(f["fase_num"]),
                "completada": bool(f["completada"]),
                "resumen": f["resumen"] or "",
                "datos": datos if isinstance(datos, dict) else {},
                "fecha_actualizacion": f["fecha_actualizacion"],
            }
        return salida

    def guardar_estado_fase(
        self,
        fase_num: int,
        completada: bool,
        resumen: str = "",
        datos: Optional[dict[str, Any]] = None,
    ) -> None:
        """Persiste o actualiza el estado de una fase del libro en SQLite."""
        import json

        ahora = datetime.now(timezone.utc).isoformat()
        datos_str = json.dumps(datos or {}, ensure_ascii=False)
        with self.sesion() as conexion:
            conexion.execute(
                """
                INSERT INTO estado_fases_libro (fase_num, completada, resumen, datos_json, fecha_actualizacion)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(fase_num) DO UPDATE SET
                    completada = excluded.completada,
                    resumen = excluded.resumen,
                    datos_json = excluded.datos_json,
                    fecha_actualizacion = excluded.fecha_actualizacion;
                """,
                (int(fase_num), 1 if completada else 0, str(resumen or ""), datos_str, ahora),
            )

    def obtener_preferencia(self, clave: str, defecto: Any = None) -> Any:
        """Lee una preferencia JSON persistida en `preferencias_bunker`."""
        import json

        with self.sesion() as conexion:
            fila = conexion.execute(
                "SELECT valor FROM preferencias_bunker WHERE clave = ?;",
                (str(clave),),
            ).fetchone()
        if not fila:
            return defecto
        try:
            return json.loads(fila["valor"])
        except Exception:
            return fila["valor"]

    def guardar_preferencia(self, clave: str, valor: Any) -> None:
        """Guarda o actualiza una preferencia JSON en `preferencias_bunker`."""
        import json

        ahora = datetime.now(timezone.utc).isoformat()
        val_str = json.dumps(valor, ensure_ascii=False)
        with self.sesion() as conexion:
            conexion.execute(
                """
                INSERT INTO preferencias_bunker (clave, valor, fecha_actualizacion)
                VALUES (?, ?, ?)
                ON CONFLICT(clave) DO UPDATE SET
                    valor = excluded.valor,
                    fecha_actualizacion = excluded.fecha_actualizacion;
                """,
                (str(clave), val_str, ahora),
            )

    def guardar_verificacion_catalogo(
        self,
        tipo: str,
        item_id: str,
        url_verificada: str,
        sha256_verificado: Optional[str] = None,
        repo_origen: Optional[str] = None,
        filename: Optional[str] = None,
        estado_http: int = 200,
    ) -> None:
        """Persiste en SQLite la URL verificada y el SHA-256 actualizado de un modelo o herramienta."""
        ahora = datetime.now(timezone.utc).isoformat()
        with self.sesion() as conexion:
            conexion.execute(
                """
                INSERT INTO catalogo_verificado (
                    tipo, id, url_verificada, sha256_verificado,
                    repo_origen, filename, estado_http, actualizado_en
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tipo, id) DO UPDATE SET
                    url_verificada = excluded.url_verificada,
                    sha256_verificado = COALESCE(excluded.sha256_verificado, catalogo_verificado.sha256_verificado),
                    repo_origen = COALESCE(excluded.repo_origen, catalogo_verificado.repo_origen),
                    filename = COALESCE(excluded.filename, catalogo_verificado.filename),
                    estado_http = excluded.estado_http,
                    actualizado_en = excluded.actualizado_en;
                """,
                (
                    str(tipo).strip(),
                    str(item_id).strip(),
                    str(url_verificada).strip(),
                    str(sha256_verificado).strip() if sha256_verificado else None,
                    str(repo_origen).strip() if repo_origen else None,
                    str(filename).strip() if filename else None,
                    int(estado_http),
                    ahora,
                ),
            )

    def obtener_verificacion_catalogo(self, tipo: str, item_id: str) -> Optional[dict[str, Any]]:
        """Recupera la verificacion de URL y SHA-256 almacenada para un modelo o herramienta."""
        with self.sesion() as conexion:
            fila = conexion.execute(
                """
                SELECT tipo, id, url_verificada, sha256_verificado, repo_origen, filename, estado_http, actualizado_en
                FROM catalogo_verificado
                WHERE tipo = ? AND id = ?;
                """,
                (str(tipo).strip(), str(item_id).strip()),
            ).fetchone()
            return dict(fila) if fila else None

    def listar_verificaciones_catalogo(self, tipo: Optional[str] = None) -> list[dict[str, Any]]:
        """Lista todas las entradas verificadas en catalogo_verificado."""
        with self.sesion() as conexion:
            if tipo:
                filas = conexion.execute(
                    """
                    SELECT tipo, id, url_verificada, sha256_verificado, repo_origen, filename, estado_http, actualizado_en
                    FROM catalogo_verificado
                    WHERE tipo = ?
                    ORDER BY id ASC;
                    """,
                    (str(tipo).strip(),),
                ).fetchall()
            else:
                filas = conexion.execute(
                    """
                    SELECT tipo, id, url_verificada, sha256_verificado, repo_origen, filename, estado_http, actualizado_en
                    FROM catalogo_verificado
                    ORDER BY tipo ASC, id ASC;
                    """
                ).fetchall()
            return [dict(f) for f in filas]

    def guardar_metrica_global_modelo(
        self,
        modelo_id: str,
        hash_hardware: str,
        nombre_legible: str = "",
        sistema_operativo: str = "",
        cpu_modelo: str = "",
        ram_total_gb: float = 0.0,
        gpu_nombre: str = "",
        vram_gtt_gb: float = 0.0,
        barrido: Optional[dict[str, Any]] = None,
        precision: Optional[dict[str, Any]] = None,
        cam: Optional[dict[str, Any]] = None,
    ) -> None:
        """Persiste o fusiona metricas globales de barrido, precision y CAM por modelo y hardware."""
        import json

        ahora = datetime.now(timezone.utc).isoformat()
        with self.sesion() as conexion:
            prev = conexion.execute(
                """
                SELECT barrido_json, precision_json, cam_json, nombre_legible
                FROM metricas_globales_modelos
                WHERE modelo_id = ? AND hash_hardware = ?;
                """,
                (str(modelo_id), str(hash_hardware)),
            ).fetchone()

            b_cur = json.loads(prev["barrido_json"]) if prev and prev["barrido_json"] else {}
            p_cur = json.loads(prev["precision_json"]) if prev and prev["precision_json"] else {}
            c_cur = json.loads(prev["cam_json"]) if prev and prev["cam_json"] else {}
            if isinstance(barrido, dict):
                b_cur.update(barrido)
            if isinstance(precision, dict):
                p_cur.update(precision)
            if isinstance(cam, dict):
                c_cur.update(cam)

            nom_final = str(nombre_legible or (prev["nombre_legible"] if prev else "") or modelo_id)
            conexion.execute(
                """
                INSERT INTO metricas_globales_modelos (
                    modelo_id, hash_hardware, nombre_legible, sistema_operativo,
                    cpu_modelo, ram_total_gb, gpu_nombre, vram_gtt_gb,
                    barrido_json, precision_json, cam_json, fecha_actualizacion
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(modelo_id, hash_hardware) DO UPDATE SET
                    nombre_legible = COALESCE(NULLIF(excluded.nombre_legible, ''), metricas_globales_modelos.nombre_legible),
                    sistema_operativo = COALESCE(NULLIF(excluded.sistema_operativo, ''), metricas_globales_modelos.sistema_operativo),
                    cpu_modelo = COALESCE(NULLIF(excluded.cpu_modelo, ''), metricas_globales_modelos.cpu_modelo),
                    ram_total_gb = CASE WHEN excluded.ram_total_gb > 0 THEN excluded.ram_total_gb ELSE metricas_globales_modelos.ram_total_gb END,
                    gpu_nombre = COALESCE(NULLIF(excluded.gpu_nombre, ''), metricas_globales_modelos.gpu_nombre),
                    vram_gtt_gb = CASE WHEN excluded.vram_gtt_gb > 0 THEN excluded.vram_gtt_gb ELSE metricas_globales_modelos.vram_gtt_gb END,
                    barrido_json = excluded.barrido_json,
                    precision_json = excluded.precision_json,
                    cam_json = excluded.cam_json,
                    fecha_actualizacion = excluded.fecha_actualizacion;
                """,
                (
                    str(modelo_id),
                    str(hash_hardware),
                    nom_final,
                    str(sistema_operativo or ""),
                    str(cpu_modelo or ""),
                    float(ram_total_gb or 0.0),
                    str(gpu_nombre or ""),
                    float(vram_gtt_gb or 0.0),
                    json.dumps(b_cur, ensure_ascii=False),
                    json.dumps(p_cur, ensure_ascii=False),
                    json.dumps(c_cur, ensure_ascii=False),
                    ahora,
                ),
            )

    def listar_metricas_globales(
        self,
        modelo_id: Optional[str] = None,
        hash_hardware: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Devuelve todas las metricas globales almacenadas ordenadas por fecha descendente."""
        import json

        clauses: list[str] = []
        params: list[Any] = []
        if modelo_id:
            clauses.append("modelo_id = ?")
            params.append(str(modelo_id))
        if hash_hardware:
            clauses.append("hash_hardware = ?")
            params.append(str(hash_hardware))
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.sesion() as conexion:
            filas = conexion.execute(
                f"SELECT * FROM metricas_globales_modelos {where_sql} ORDER BY fecha_actualizacion DESC;",
                tuple(params),
            ).fetchall()
        salida: list[dict[str, Any]] = []
        for f in filas:
            salida.append({
                "modelo_id": f["modelo_id"],
                "hash_hardware": f["hash_hardware"],
                "nombre_legible": f["nombre_legible"],
                "sistema_operativo": f["sistema_operativo"],
                "cpu_modelo": f["cpu_modelo"],
                "ram_total_gb": float(f["ram_total_gb"] or 0.0),
                "gpu_nombre": f["gpu_nombre"],
                "vram_gtt_gb": float(f["vram_gtt_gb"] or 0.0),
                "barrido": json.loads(f["barrido_json"] or "{}"),
                "precision": json.loads(f["precision_json"] or "{}"),
                "cam": json.loads(f["cam_json"] or "{}"),
                "fecha_actualizacion": f["fecha_actualizacion"],
            })
        return salida

    def generar_markdown_metricas_globales(
        self,
        registros: Optional[list[dict[str, Any]]] = None,
    ) -> str:
        """Genera una pagina Markdown compatible con GitHub con todas las metricas tecnicas verificadas."""
        datos = registros if registros is not None else self.listar_metricas_globales()
        lineas = [
            "# Benchmarks Publicos y Metricas Verificadas — GuarIdA",
            "",
            "> Registro publico de resultados reales por hardware, sistema operativo, barrido `llama.cpp`, tests de precision y Calibracion Adaptativa de Modelos (CAM). No contiene rutas locales, nombres de usuario ni credenciales.",
            "",
        ]
        if not datos:
            lineas.append("_Aun no hay metricas globales registradas._")
            return "\n".join(lineas) + "\n"

        # 1. Entornos de hardware registrados
        entornos: dict[str, dict[str, Any]] = {}
        for d in datos:
            hh = str(d.get("hash_hardware") or "")[:12]
            if hh and hh not in entornos:
                entornos[hh] = d
        lineas.extend([
            "## 1. Entornos de Hardware y Sistema Operativo",
            "",
            "| Hash HW | Sistema Operativo | CPU | RAM | GPU | VRAM/GTT |",
            "| :--- | :--- | :--- | ---: | :--- | ---: |",
        ])
        for hh, e in entornos.items():
            lineas.append(
                f"| `{hh}` | {e.get('sistema_operativo') or '--'} | {e.get('cpu_modelo') or '--'} | "
                f"{float(e.get('ram_total_gb') or 0):.1f} GB | {e.get('gpu_nombre') or 'CPU'} | "
                f"{float(e.get('vram_gtt_gb') or 0):.1f} GB |"
            )

        # 2. Barrido llama.cpp
        lineas.extend([
            "",
            "## 2. Barrido Empirico `llama.cpp` (`ngl`, `ctx`, `KV`, `batch`, `flags`)",
            "",
            "| Modelo | HW | ngl | ctx | KV | batch | FlashAttn | Flags extra | Velocidad |",
            "| :--- | :--- | ---: | ---: | :--- | ---: | :--- | :--- | ---: |",
        ])
        for d in datos:
            b = d.get("barrido") or {}
            if not b:
                continue
            hh = str(d.get("hash_hardware") or "")[:8]
            fa = b.get("flash_attn")
            fa_txt = "on" if fa is True else ("off" if fa is False else str(fa or "--"))
            flags = ", ".join(b.get("flags_extra") or []) or "--"
            tok_s = b.get("tok_s_medido")
            vel_txt = f"{float(tok_s):.1f} tok/s" if tok_s is not None and float(tok_s) > 0 else "--"
            lineas.append(
                f"| `{d['modelo_id']}` | `{hh}` | {b.get('n_gpu_layers', '--')} | {b.get('ctx_size', '--')} | "
                f"`{b.get('kv_cache_tipo', '--')}` | {b.get('batch_size', '--')} | {fa_txt} | `{flags}` | **{vel_txt}** |"
            )

        # 3. Tests de Precision
        lineas.extend([
            "",
            "## 3. Tests de Precision (`JSON`, `Codigo AST`, `Factual`, `Score`)",
            "",
            "| Modelo | HW | Precision | JSON | Codigo AST | Factual | Inst/Raz | Tools | TTFT P95 | Score |",
            "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        def _pct(val: Any) -> str:
            return f"{val}%" if val is not None else "--"

        for d in datos:
            p = d.get("precision") or {}
            if not p:
                continue
            hh = str(d.get("hash_hardware") or "")[:8]
            desg = p.get("desglose") or p
            ttft = desg.get("ttft_p95_ms")
            ttft_txt = f"{float(ttft):.0f} ms" if ttft else "--"
            sc = p.get("score_general")
            sc_txt = f"{float(sc):.1f}/100" if sc is not None else "--"
            lineas.append(
                f"| `{d['modelo_id']}` | `{hh}` | {_pct(p.get('precision_pct'))} | {_pct(desg.get('json_pct'))} | "
                f"{_pct(desg.get('codigo_pct'))} | {_pct(desg.get('factual_pct'))} | "
                f"{_pct(desg.get('instrucciones_pct'))} | {_pct(desg.get('herramientas_pct'))} | "
                f"{ttft_txt} | **{sc_txt}** |"
            )

        # 4. Calibracion Adaptativa CAM
        lineas.extend([
            "",
            "## 4. Calibracion Adaptativa de Modelos (CAM)",
            "",
            "| Modelo | HW | Precision (T / Prompt) | Equilibrado (T) | Creativo (T) | Exploracion (T) | Sampling | Limite Fiab. / Coher. | Hold-out | Contexto/LIM | Razonamiento | Seguridad |",
            "| :--- | :--- | :--- | ---: | ---: | ---: | :--- | :--- | ---: | ---: | :--- | ---: |",
        ])
        for d in datos:
            c = d.get("cam") or {}
            if not c:
                continue
            hh = str(d.get("hash_hardware") or "")[:8]
            perf = c.get("perfiles_descubiertos") or {}
            lim = c.get("limites_detectados") or {}
            samp = (c.get("mejor_sampling") or {}).get("nombre") or "--"
            hold = (c.get("validacion_holdout") or {}).get("holdout_score_pct", "--")
            ctx_m = c.get("contexto_memoria") or {}
            ctx_txt = f"{ctx_m.get('contexto_score_pct', '--')}% (LIM={'SI' if ctx_m.get('lost_in_middle_riesgo') else 'NO'})" if ctx_m else "--"
            raz = (c.get("estrategias_razonamiento") or {}).get("estrategia_ganadora") or "--"
            seg = (c.get("seguridad_fiabilidad") or {}).get("seguridad_score_pct", "--")
            p_prec = perf.get("precision") or {}
            lineas.append(
                f"| `{d['modelo_id']}` | `{hh}` | T={p_prec.get('temperature', '--')} ({p_prec.get('prompt_nombre', '--')}) | "
                f"{(perf.get('equilibrado') or {}).get('temperature', '--')} | "
                f"{(perf.get('creatividad') or {}).get('temperature', '--')} | "
                f"{(perf.get('exploracion') or {}).get('temperature', '--')} | "
                f"`{samp}` | {lim.get('limite_fiabilidad', '--')} / {lim.get('limite_coherencia', '--')} | "
                f"{hold}% | {ctx_txt} | `{raz}` | {seg}% |"
            )

        lineas.append("")
        return "\n".join(lineas)

    # ------------------------------------------------------------------
    # Tiempos historicos de calibracion y estimacion por modelo/tamano
    # ------------------------------------------------------------------

    def registrar_tiempo_calibracion(
        self,
        modelo_id: str,
        hash_hardware: str,
        tipo_proceso: str,
        duracion_s: float,
        tamano_gb: float = 0.0,
        parametros_b: float = 0.0,
        exito: bool = True,
    ) -> None:
        """Guarda la duracion real de una fase o Auto 3-en-1 para mejorar estimaciones futuras."""
        dur = round(max(0.1, float(duracion_s)), 2)
        ahora_iso = datetime.now(timezone.utc).isoformat()
        with self.sesion() as conn:
            conn.execute(
                """
                INSERT INTO tiempos_calibracion
                    (modelo_id, hash_hardware, tipo_proceso, tamano_gb, parametros_b, duracion_s, exito, fecha)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    str(modelo_id or ""),
                    str(hash_hardware or ""),
                    str(tipo_proceso or "general"),
                    float(tamano_gb or 0.0),
                    float(parametros_b or 0.0),
                    dur,
                    1 if exito else 0,
                    ahora_iso,
                ),
            )

    def estimar_duracion_calibracion(
        self,
        tipo_proceso: str,
        hash_hardware: str = "",
        modelo_id: str = "",
        tamano_gb: float = 0.0,
    ) -> Optional[float]:
        """Estima duracion en segundos usando historico del mismo modelo, tamano similar o tipo de proceso."""
        with self.sesion() as conn:
            if modelo_id and hash_hardware:
                rows = conn.execute(
                    """
                    SELECT duracion_s FROM tiempos_calibracion
                    WHERE tipo_proceso = ? AND modelo_id = ? AND hash_hardware = ? AND exito = 1
                    ORDER BY id DESC LIMIT 5;
                    """,
                    (tipo_proceso, modelo_id, hash_hardware),
                ).fetchall()
                if rows:
                    return round(sum(float(r[0]) for r in rows) / len(rows), 1)

            if hash_hardware:
                rows_hw = conn.execute(
                    """
                    SELECT duracion_s, tamano_gb FROM tiempos_calibracion
                    WHERE tipo_proceso = ? AND hash_hardware = ? AND exito = 1
                    ORDER BY id DESC LIMIT 20;
                    """,
                    (tipo_proceso, hash_hardware),
                ).fetchall()
                if rows_hw:
                    if tamano_gb and tamano_gb > 0:
                        ratios = [float(r[0]) / float(r[1]) for r in rows_hw if float(r[1] or 0.0) > 0.1]
                        if ratios:
                            media_s_por_gb = sum(ratios) / len(ratios)
                            return round(max(10.0, media_s_por_gb * float(tamano_gb)), 1)
                    return round(sum(float(r[0]) for r in rows_hw) / len(rows_hw), 1)

            rows_all = conn.execute(
                """
                SELECT duracion_s FROM tiempos_calibracion
                WHERE tipo_proceso = ? AND exito = 1
                ORDER BY id DESC LIMIT 20;
                """,
                (tipo_proceso,),
            ).fetchall()
            if rows_all:
                return round(sum(float(r[0]) for r in rows_all) / len(rows_all), 1)
        return None

    def resumen_tiempos_calibracion(self, hash_hardware: str = "") -> list[dict[str, Any]]:
        """Devuelve medias historicas agrupadas por tipo de proceso y modelo."""
        with self.sesion() as conn:
            if hash_hardware:
                filas = conn.execute(
                    """
                    SELECT tipo_proceso, modelo_id, ROUND(AVG(duracion_s), 1) AS media_s,
                           ROUND(AVG(tamano_gb), 2) AS tamano_gb, COUNT(*) AS muestras
                    FROM tiempos_calibracion
                    WHERE hash_hardware = ? AND exito = 1
                    GROUP BY tipo_proceso, modelo_id
                    ORDER BY MAX(id) DESC;
                    """,
                    (hash_hardware,),
                ).fetchall()
            else:
                filas = conn.execute(
                    """
                    SELECT tipo_proceso, modelo_id, ROUND(AVG(duracion_s), 1) AS media_s,
                           ROUND(AVG(tamano_gb), 2) AS tamano_gb, COUNT(*) AS muestras
                    FROM tiempos_calibracion
                    WHERE exito = 1
                    GROUP BY tipo_proceso, modelo_id
                    ORDER BY MAX(id) DESC;
                    """,
                ).fetchall()
            return [dict(f) for f in filas]

    # ------------------------------------------------------------------
    # Hitos de la Inteligencia Artificial (bilingue ES/EN secuencial)
    # ------------------------------------------------------------------

    _HITOS_IA_BASE: tuple[tuple[int, int, str, str, str, str], ...] = (
        (1, 1950, "Test de Turing", "Alan Turing propone en 'Computing Machinery and Intelligence' el criterio operacional para evaluar la inteligencia en máquinas.", "Turing Test", "Alan Turing proposes in 'Computing Machinery and Intelligence' an operational criterion for machine intelligence."),
        (2, 1956, "Conferencia de Dartmouth", "John McCarthy acuña el término 'Inteligencia Artificial' y nace oficialmente la disciplina como campo científico.", "Dartmouth Conference", "John McCarthy coins the term 'Artificial Intelligence', founding AI as a formal research field."),
        (3, 1958, "El Perceptrón", "Frank Rosenblatt presenta la primera red neuronal artificial entrenable para reconocimiento de patrones.", "The Perceptron", "Frank Rosenblatt introduces the first trainable artificial neural network for pattern recognition."),
        (4, 1966, "ELIZA", "Joseph Weizenbaum crea el primer sistema conversacional por reglas que simula una entrevista terapéutica.", "ELIZA", "Joseph Weizenbaum builds the first rule-based conversational program simulating a psychotherapist."),
        (5, 1986, "Retropropagación (Backpropagation)", "Rumelhart, Hinton y Williams popularizan el entrenamiento eficiente de redes neuronales multicapa.", "Backpropagation", "Rumelhart, Hinton, and Williams popularize efficient gradient-based training of multi-layer neural networks."),
        (6, 1997, "Deep Blue vence a Kasparov", "Por primera vez un sistema de búsqueda heurística derrota al campeón mundial vigente de ajedrez.", "Deep Blue defeats Kasparov", "A heuristic search computer defeats the reigning world chess champion in a regulation match."),
        (7, 2012, "AlexNet e ImageNet", "Las redes convolucionales profundas en GPU reducen drásticamente el error en visión artificial e inician la era del Deep Learning.", "AlexNet & ImageNet", "GPU-accelerated deep convolutional networks slash image classification error, sparking the modern Deep Learning era."),
        (8, 2014, "Redes Generativas Antagónicas (GAN)", "Ian Goodfellow introduce el aprendizaje adversarial entre generador y discriminador para síntesis realista.", "Generative Adversarial Networks (GAN)", "Ian Goodfellow introduces adversarial training between a generator and discriminator for realistic synthesis."),
        (9, 2016, "AlphaGo", "DeepMind combina redes profundas y búsqueda Monte Carlo para vencer al campeón mundial de Go.", "AlphaGo", "DeepMind combines deep neural networks with Monte Carlo tree search to defeat the world Go champion."),
        (10, 2017, "Arquitectura Transformer", "El artículo 'Attention Is All You Need' introduce la autoatención, base de todos los LLM modernos.", "Transformer Architecture", "The paper 'Attention Is All You Need' introduces self-attention, the foundation of all modern LLMs."),
        (11, 2018, "BERT y GPT-1", "El preentrenamiento autosupervisado bidireccional y autoregresivo transforma el procesamiento del lenguaje natural.", "BERT & GPT-1", "Self-supervised bidirectional and autoregressive pretraining transforms natural language processing."),
        (12, 2020, "GPT-3 y RAG", "Los modelos de 175B parámetros muestran aprendizaje few-shot y nace Retrieval-Augmented Generation para anclar hechos.", "GPT-3 & RAG", "175B-parameter models demonstrate few-shot learning while Retrieval-Augmented Generation grounds answers in documents."),
        (13, 2022, "Alineamiento RLHF e InstructGPT", "El ajuste con instrucciones y preferencia humana hace accesibles los asistentes conversacionales de propósito general.", "RLHF Alignment & InstructGPT", "Instruction tuning and human-preference alignment unlock general-purpose conversational assistants."),
        (14, 2023, "LLaMA, llama.cpp y GGUF", "Los modelos abiertos eficientes y la cuantización en CPU/GPU local democratizan la IA 100% privada sin nube.", "LLaMA, llama.cpp & GGUF", "Efficient open-weight models and local CPU/GPU quantization democratize 100% private offline AI."),
        (15, 2024, "Mixtures of Experts (MoE) y Long Context", "El enrutamiento disperso de expertos y ventanas de contexto amplias multiplican la eficiencia por token.", "Mixture of Experts & Long Context", "Sparse expert routing and extended context windows dramatically improve quality per compute unit."),
        (16, 2025, "Agentes Locales, MCP y Razonamiento", "Los modelos locales combinan herramientas estructuradas, grafos AST y verificación paso a paso en el propio equipo.", "Local Agents, MCP & Reasoning", "Local models combine structured tool use, AST graphs, and step-by-step verification directly on-device."),
    )

    def asegurar_hitos_ia(self) -> int:
        """Inserta o amplia los hitos historicos de la IA en SQLite hasta el catalogo completo (~2000)."""
        from guarida_manager.hitos_ia_data import HITOS_IA_CATALOGO

        catalogo = HITOS_IA_CATALOGO
        with self.sesion() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM hitos_ia;").fetchone()[0] or 0)
            if total < len(catalogo):
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO hitos_ia (id, anio, titulo_es, descripcion_es, titulo_en, descripcion_en)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    catalogo,
                )
                return len(catalogo)
            return total

    def obtener_siguiente_hito_ia(self, idioma: str = "es", avanzar: bool = True) -> dict[str, Any]:
        """Devuelve el siguiente hito secuencial en espanol (si idioma=='es*') o ingles y persiste la posicion."""
        total = self.asegurar_hitos_ia()
        es_espanol = str(idioma or "es").strip().lower().startswith("es")
        ultimo = self.obtener_preferencia("hitos_ia_ultimo_indice", 0)
        try:
            idx_actual = int(ultimo) % max(1, total)
        except (TypeError, ValueError):
            idx_actual = 0

        with self.sesion() as conn:
            filas = conn.execute(
                "SELECT id, anio, titulo_es, descripcion_es, titulo_en, descripcion_en FROM hitos_ia ORDER BY id ASC;"
            ).fetchall()

        if not filas:
            return {"id": 0, "anio": 1950, "titulo": "AI", "descripcion": "", "indice": 0, "total": 0, "idioma": "es" if es_espanol else "en"}

        fila = filas[idx_actual]
        if avanzar:
            siguiente = (idx_actual + 1) % len(filas)
            self.guardar_preferencia("hitos_ia_ultimo_indice", siguiente)

        return {
            "id": int(fila[0]),
            "anio": int(fila[1]),
            "titulo": str(fila[2] if es_espanol else fila[4]),
            "descripcion": str(fila[3] if es_espanol else fila[5]),
            "indice": idx_actual + 1,
            "total": len(filas),
            "idioma": "es" if es_espanol else "en",
        }


if __name__ == "__main__":
    gestor = GestorCache()
    print("=== GUARIDA: GESTOR DE CACHE (SQLITE) ===")
    print(f"Ruta Base de Datos: {gestor.ruta_db}")
    gestor.registrar_modulo_instalado("core")
    print("Modulo 'core' registrado con exito.")
    modulos = gestor.obtener_modulos_instalados()
    print(f"Modulos instalados: {modulos}")

