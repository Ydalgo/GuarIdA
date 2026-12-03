import os
import shutil
from pathlib import Path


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


def resolver_directorio_raiz_guarida() -> Path:
    """Resuelve la carpeta de datos de GuarIdA (env > modo portable > ~/.guarida)."""
    env_home = os.environ.get("GUARIDA_HOME", "").strip()
    if env_home:
        return Path(env_home).expanduser().resolve()

    raiz_proyecto = _resolver_raiz_proyecto()
    if _es_modo_portable(raiz_proyecto):
        return raiz_proyecto / "datos"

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
    """Resuelve binarios/ en raiz portable (o bajo GUARIDA_HOME/~/.guarida) migrando datos/bin."""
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


DIRECTORIO_RAIZ_GUARIDA = resolver_directorio_raiz_guarida()
DIRECTORIO_BINARIOS = resolver_directorio_binarios_guarida(DIRECTORIO_RAIZ_GUARIDA)
DIRECTORIO_BINARIOS_CPU = DIRECTORIO_BINARIOS / "cpu"
DIRECTORIO_BINARIOS_GPU = DIRECTORIO_BINARIOS / "gpu"
DIRECTORIO_HERRAMIENTAS = DIRECTORIO_BINARIOS / "tools"
DIRECTORIO_MODELOS = DIRECTORIO_RAIZ_GUARIDA / "models"
DIRECTORIO_LOGS = DIRECTORIO_RAIZ_GUARIDA / "logs"
DIRECTORIO_TELEMETRIA_LOGS = DIRECTORIO_LOGS / "telemetria"
DIRECTORIO_CACHE_PROYECTOS = DIRECTORIO_RAIZ_GUARIDA / "cache_proyectos"
RUTA_LOG_PREDETERMINADA = DIRECTORIO_LOGS / "guarida.log"
RUTA_DB_CONFIG_PREDETERMINADA = DIRECTORIO_RAIZ_GUARIDA / "config.db"
RUTA_DB_SESIONES_PREDETERMINADA = DIRECTORIO_RAIZ_GUARIDA / "sesiones_chat.db"
RUTA_DB_PROYECTOS_PREDETERMINADA = DIRECTORIO_RAIZ_GUARIDA / "proyecto_grafo.db"
RUTA_BASE_DATOS_PREDETERMINADA = RUTA_DB_CONFIG_PREDETERMINADA
RUTA_CONFIG_PREDETERMINADA = DIRECTORIO_RAIZ_GUARIDA / "config.json"
