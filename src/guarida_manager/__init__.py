# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import os
import shutil
from pathlib import Path
from typing import Any, Optional

__version__ = "0.2.10"


def _resolver_raiz_proyecto() -> Path:
    """Devuelve la raiz del repositorio o instalacion portable."""
    raiz_app = Path(__file__).resolve().parent.parent
    return raiz_app.parent if raiz_app.name in {"src", "app"} else raiz_app


def _es_modo_portable(raiz_proyecto: Path) -> bool:
    """Indica si el repositorio opera en modo portable local."""
    return (
        (raiz_proyecto / ".portable").exists()
        or (raiz_proyecto / "runtime").exists()
        or (raiz_proyecto / "datos").exists()
        or (raiz_proyecto / "binarios").exists()
    )


def _ruta_archivo_rutas_usuario() -> Path:
    """Ubicacion estable del archivo rutas.json por usuario (o junto al proyecto si es portable)."""
    env_home = os.environ.get("GUARIDA_HOME", "").strip()
    if env_home:
        return Path(env_home).expanduser().resolve() / "rutas.json"
    raiz_proyecto = _resolver_raiz_proyecto()
    if _es_modo_portable(raiz_proyecto) and _directorio_escribible(raiz_proyecto):
        return raiz_proyecto / "datos" / "rutas.json"
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app:
            return Path(local_app) / "GuarIdA" / "rutas.json"
    return Path.home() / ".guarida" / "rutas.json"


def _directorio_escribible(ruta: Path) -> bool:
    try:
        if ruta.exists():
            return os.access(ruta, os.W_OK)
        return os.access(ruta.parent, os.W_OK)
    except OSError:
        return False


def _leer_rutas_guardadas() -> dict[str, str]:
    arch = _ruta_archivo_rutas_usuario()
    if not arch.is_file():
        return {}
    try:
        raw = json.loads(arch.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def resolver_directorio_raiz_guarida() -> Path:
    """Resuelve la carpeta de datos de GuarIdA (env > rutas.json > modo portable > ~/.guarida)."""
    env_home = os.environ.get("GUARIDA_HOME", "").strip()
    if env_home:
        return Path(env_home).expanduser().resolve()

    guardadas = _leer_rutas_guardadas()
    if str(guardadas.get("datos_dir") or "").strip():
        return Path(str(guardadas["datos_dir"])).expanduser().resolve()

    raiz_proyecto = _resolver_raiz_proyecto()
    if _es_modo_portable(raiz_proyecto) and _directorio_escribible(raiz_proyecto):
        return raiz_proyecto / "datos"

    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app:
            return Path(local_app) / "GuarIdA"
    return Path.home() / ".guarida"


def migrar_binarios_legados(origen_legado: Path, destino_binarios: Path) -> bool:
    """Migra de forma segura el directorio heredado datos/bin hacia binarios/."""
    if not origen_legado.is_dir() or origen_legado.resolve() == destino_binarios.resolve():
        return False
    try:
        if not destino_binarios.exists():
            destino_binarios.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(origen_legado), str(destino_binarios))
            return True

        migrado = False
        for raiz_actual, dirs, archivos in os.walk(origen_legado):
            rel = Path(raiz_actual).relative_to(origen_legado)
            destino_actual = destino_binarios / rel
            destino_actual.mkdir(parents=True, exist_ok=True)
            for nombre in archivos:
                src_file = Path(raiz_actual) / nombre
                dst_file = destino_actual / nombre
                if not dst_file.exists():
                    shutil.move(str(src_file), str(dst_file))
                    migrado = True
        for raiz_actual, dirs, archivos in os.walk(origen_legado, topdown=False):
            p = Path(raiz_actual)
            try:
                if not any(p.iterdir()):
                    p.rmdir()
            except OSError:
                pass
        return migrado
    except OSError:
        return False


def resolver_directorio_binarios_guarida(
    raiz_datos: Path | None = None,
    migrar_legado: bool = True,
) -> Path:
    """Resuelve binarios/ (env > rutas.json > raiz portable > bajo datos)."""
    env_bin = os.environ.get("GUARIDA_BINARIOS_DIR", "").strip()
    if env_bin:
        return Path(env_bin).expanduser().resolve()

    guardadas = _leer_rutas_guardadas()
    if str(guardadas.get("binarios_dir") or "").strip():
        return Path(str(guardadas["binarios_dir"])).expanduser().resolve()

    raiz = raiz_datos or resolver_directorio_raiz_guarida()
    env_home = os.environ.get("GUARIDA_HOME", "").strip()
    raiz_proyecto = _resolver_raiz_proyecto()

    if not env_home and _es_modo_portable(raiz_proyecto) and raiz.resolve() == (raiz_proyecto / "datos").resolve():
        destino = raiz_proyecto / "binarios"
    else:
        destino = raiz / "binarios"

    if migrar_legado:
        migrar_binarios_legados(raiz / "bin", destino)

    return destino


def resolver_directorio_modelos_guarida(raiz_datos: Path | None = None) -> Path:
    """Resuelve la carpeta de modelos GGUF (env GUARIDA_MODELS_DIR > rutas.json > datos/models)."""
    env_mod = os.environ.get("GUARIDA_MODELS_DIR", "").strip()
    if env_mod:
        return Path(env_mod).expanduser().resolve()
    guardadas = _leer_rutas_guardadas()
    if str(guardadas.get("modelos_dir") or "").strip():
        return Path(str(guardadas["modelos_dir"])).expanduser().resolve()
    raiz = raiz_datos or resolver_directorio_raiz_guarida()
    return raiz / "models"


def resolver_directorio_embeddings_guarida(
    raiz_datos: Path | None = None,
    dir_modelos: Path | None = None,
) -> Path:
    """Resuelve la carpeta de modelos de embeddings (env GUARIDA_EMBEDDINGS_DIR > rutas.json > modelos_dir)."""
    env_emb = os.environ.get("GUARIDA_EMBEDDINGS_DIR", "").strip()
    if env_emb:
        return Path(env_emb).expanduser().resolve()
    guardadas = _leer_rutas_guardadas()
    if str(guardadas.get("embeddings_dir") or "").strip():
        return Path(str(guardadas["embeddings_dir"])).expanduser().resolve()
    return dir_modelos or resolver_directorio_modelos_guarida(raiz_datos)


def obtener_rutas_configuradas() -> dict[str, Any]:
    """Devuelve las rutas activas de datos, modelos, embeddings y binarios junto con la configuracion guardada."""
    raiz = resolver_directorio_raiz_guarida()
    modelos = resolver_directorio_modelos_guarida(raiz)
    embeddings = resolver_directorio_embeddings_guarida(raiz, modelos)
    binarios = resolver_directorio_binarios_guarida(raiz, migrar_legado=False)
    arch = _ruta_archivo_rutas_usuario()
    return {
        "datos_dir": str(raiz),
        "modelos_dir": str(modelos),
        "embeddings_dir": str(embeddings),
        "embeddings_separado": embeddings.resolve() != modelos.resolve(),
        "binarios_dir": str(binarios),
        "archivo_rutas": str(arch),
        "personalizadas": _leer_rutas_guardadas(),
        "modo_portable": _es_modo_portable(_resolver_raiz_proyecto()),
    }


def _sincronizar_constantes_rutas_en_caliente() -> None:
    """Actualiza las constantes de modulo de rutas en memoria tras cambios en caliente."""
    global DIRECTORIO_MODELOS, DIRECTORIO_EMBEDDINGS, DIRECTORIO_BINARIOS
    raiz = resolver_directorio_raiz_guarida()
    DIRECTORIO_MODELOS = resolver_directorio_modelos_guarida(raiz)
    DIRECTORIO_EMBEDDINGS = resolver_directorio_embeddings_guarida(raiz, DIRECTORIO_MODELOS)
    DIRECTORIO_BINARIOS = resolver_directorio_binarios_guarida(raiz, migrar_legado=False)


def guardar_rutas_personalizadas(
    datos_dir: Optional[str] = None,
    modelos_dir: Optional[str] = None,
    embeddings_dir: Optional[str] = None,
    binarios_dir: Optional[str] = None,
    restaurar_defecto: bool = False,
) -> dict[str, Any]:
    """Guarda rutas personalizadas en rutas.json y sincroniza variables de entorno."""
    arch = _ruta_archivo_rutas_usuario()
    if restaurar_defecto:
        for var in ("GUARIDA_HOME", "GUARIDA_MODELS_DIR", "GUARIDA_EMBEDDINGS_DIR", "GUARIDA_BINARIOS_DIR"):
            os.environ.pop(var, None)
        if arch.exists():
            arch.unlink()
        _sincronizar_constantes_rutas_en_caliente()
        return {**obtener_rutas_configuradas(), "requiere_reinicio": True}

    actual = _leer_rutas_guardadas()
    cambios: dict[str, Optional[str]] = {
        "datos_dir": datos_dir,
        "modelos_dir": modelos_dir,
        "embeddings_dir": embeddings_dir,
        "binarios_dir": binarios_dir,
    }
    env_map = {
        "datos_dir": "GUARIDA_HOME",
        "modelos_dir": "GUARIDA_MODELS_DIR",
        "embeddings_dir": "GUARIDA_EMBEDDINGS_DIR",
        "binarios_dir": "GUARIDA_BINARIOS_DIR",
    }
    for clave, raw_val in cambios.items():
        if raw_val is None:
            continue
        val = str(raw_val).strip()
        if val:
            p = Path(val).expanduser().resolve()
            p.mkdir(parents=True, exist_ok=True)
            actual[clave] = str(p)
        else:
            actual.pop(clave, None)
            os.environ.pop(env_map[clave], None)

    arch.parent.mkdir(parents=True, exist_ok=True)
    arch.write_text(json.dumps(actual, indent=2, ensure_ascii=False), encoding="utf-8")

    for clave, env_name in env_map.items():
        if actual.get(clave):
            os.environ[env_name] = actual[clave]

    _sincronizar_constantes_rutas_en_caliente()
    requiere_reinicio = datos_dir is not None and bool(str(datos_dir).strip()) or binarios_dir is not None and bool(str(binarios_dir).strip())
    return {**obtener_rutas_configuradas(), "requiere_reinicio": requiere_reinicio}


DIRECTORIO_RAIZ_GUARIDA = resolver_directorio_raiz_guarida()
DIRECTORIO_BINARIOS = resolver_directorio_binarios_guarida(DIRECTORIO_RAIZ_GUARIDA)
DIRECTORIO_BINARIOS_CPU = DIRECTORIO_BINARIOS / "cpu"
DIRECTORIO_BINARIOS_GPU = DIRECTORIO_BINARIOS / "gpu"
DIRECTORIO_HERRAMIENTAS = DIRECTORIO_BINARIOS / "tools"
DIRECTORIO_MODELOS = resolver_directorio_modelos_guarida(DIRECTORIO_RAIZ_GUARIDA)
DIRECTORIO_EMBEDDINGS = resolver_directorio_embeddings_guarida(DIRECTORIO_RAIZ_GUARIDA, DIRECTORIO_MODELOS)
DIRECTORIO_LOGS = DIRECTORIO_RAIZ_GUARIDA / "logs"
DIRECTORIO_TELEMETRIA_LOGS = DIRECTORIO_LOGS / "telemetria"
DIRECTORIO_CACHE_PROYECTOS = DIRECTORIO_RAIZ_GUARIDA / "cache_proyectos"
RUTA_LOG_PREDETERMINADA = DIRECTORIO_LOGS / "guarida.log"
RUTA_DB_CONFIG_PREDETERMINADA = DIRECTORIO_RAIZ_GUARIDA / "config.db"
RUTA_DB_SESIONES_PREDETERMINADA = DIRECTORIO_RAIZ_GUARIDA / "sesiones_chat.db"
RUTA_DB_PROYECTOS_PREDETERMINADA = DIRECTORIO_RAIZ_GUARIDA / "proyecto_grafo.db"
RUTA_BASE_DATOS_PREDETERMINADA = RUTA_DB_CONFIG_PREDETERMINADA
RUTA_CONFIG_PREDETERMINADA = DIRECTORIO_RAIZ_GUARIDA / "config.json"
