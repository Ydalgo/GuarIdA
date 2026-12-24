# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servidor HTTP local autoalojado para GuarIdA (100% offline, sin dependencias externas)."""

import hashlib
import hmac
import ipaddress
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser
from collections import deque
from dataclasses import asdict, is_dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Optional

import psutil

from guarida_manager import (
    DIRECTORIO_LOGS,
    DIRECTORIO_RAIZ_GUARIDA,
    guardar_rutas_personalizadas,
    menu_actions,
    obtener_rutas_configuradas,
)
from guarida_manager.cache import GestorCache
from guarida_manager.contexto_adaptativo import (
    ControladorPresupuestoContexto,
    EstadoCacheSesion,
)
from guarida_manager.chat import (
    ClienteTensoresChat,
    _es_error_bind_puerto,
    _esperar_servidor_chat,
    _leer_log_desde,
    _sincronizar_puerto,
    _tamano_archivo_seguro,
    calcular_metricas_interaccion,
    ensamblar_mensajes_cache_aware,
    estimar_tokens_rapido,
    extraer_hechos_declarativos,
    obtener_parejas_recomendadas,
)
from guarida_manager.comparator import ComparadorModelosHardware
from guarida_manager.security import (
    ROL_ADMIN,
    GestorAutenticacionWeb,
    autorizar_ruta,
    es_ip_loopback,
    es_peticion_externa,
    es_peticion_https,
    es_proxy_local_confiable,
    validar_origen_csrf,
)
from guarida_manager.telemetry import MonitorTelemetriaHardware
from guarida_manager.web.routes import agents as routes_agents
from guarida_manager.web.routes import analytics as routes_analytics
from guarida_manager.web.routes import auth as routes_auth
from guarida_manager.web.routes import easy as routes_easy
from guarida_manager.web.routes import integrations as routes_integrations
from guarida_manager.web.routes import memory as routes_memory
from guarida_manager.web.routes import models as routes_models
from guarida_manager.web.routes import msda as routes_msda
from guarida_manager.web.routes import projects as routes_projects
from guarida_manager.web.routes import worker as routes_worker

_ROUTERS_HTTP = (
    routes_auth,
    routes_easy,
    routes_agents,
    routes_analytics,
    routes_models,
    routes_projects,
    routes_memory,
    routes_integrations,
    routes_worker,
    routes_msda,
)
_ROUTERS_DELETE = (routes_projects, routes_memory)
from guarida_manager.coordinador_cpu import CoordinadorCPU
from guarida_manager.execution import SandboxEjecucion
from guarida_manager.orquestador_agentes import OrquestadorMultiAgente, resolver_git_ejecutable
from guarida_manager.opencode_integrator import (
    detectar_instalacion_opencode,
    sincronizar_config_opencode,
)
from guarida_manager.downloader.models import (
    CatalogoModelos,
    DescargadorModelos,
    limpiar_archivos_modelos_danados,
)
from guarida_manager.downloader.compliance import (
    EstadoCumplimiento,
    GestorCumplimientoNormativo,
    RegionNormativa,
)
from guarida_manager.downloader.binaries import GestorBinariosLlama
from guarida_manager.downloader.core import DescargaCanceladaError
from guarida_manager.downloader.self_updater import GestorActualizacionGuarida
from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.engine import ClienteLlamaOffline, GestorLlamaServer, LlamaServerConfig, es_error_vulkan_device_lost
from guarida_manager.engine.server import asegurar_puerto_disponible, puerto_esta_disponible
from guarida_manager.acciones_so import GestorAccionesSO
from guarida_manager.hardware import obtener_informacion_hardware, recomendar_motores_por_hardware
from guarida_manager.arnes_modelo import (
    ejecutar_herramienta_arnes,
    extraer_llamadas_herramienta_universal,
    pre_inferencia_zero_turn,
    verificar_anclas_respuesta,
)
from guarida_manager.motor_contexto_hibrido import (
    calcular_prevision_capacidad_hardware,
    determinar_perfil_hardware_rag,
)
from guarida_manager.busqueda_web import buscar_en_internet
from guarida_manager.apoyo_clinico import (
    GestorApoyoClinico,
    analizar_lenguaje_y_emocion,
    extraer_llamada_herramienta_clinica,
    instrucciones_herramientas_clinicas_para_prompt,
)
from guarida_manager.contribucion_comunitaria import (
    MENSAJE_TRANSPARENCIA_COMUNIDAD,
    construir_paquete_contribucion,
    enviar_contribucion_comunitaria as enviar_contribucion_comunidad,
    generar_url_issue_github,
)
from guarida_manager.json_estandar import (
    exportar_json_estandar,
    importar_json_tolerante,
    instruccion_salida_json_compacta,
)
from guarida_manager.logger import inicializar_logging, obtener_logger
from guarida_manager.proyectos import GestorProyectos
from guarida_manager.rag_especialidades import GestorRagsEspecialidad
from guarida_manager.reporte_fallos import guardar_reporte_usuario, listar_reportes_usuario
from guarida_manager.integracion_gtm import (
    configurar_gtm_automatico,
    ejecutar_comando_gtm,
    es_comando_remoto_github,
    obtener_estado_gtm,
)
from guarida_manager.telemetry import MetricasTelemetria, MonitorTelemetriaHardware
from guarida_manager.web.tunnel import GestorTunelRemoto

logger = obtener_logger("web")
_CONSOLA_LOCK = threading.Lock()

DIRECTORIO_STATIC = Path(__file__).resolve().parent / "static"

TEMPERATURA_BASE_CALIBRADA = 0.2
PROMPT_MADRE_DEFECTO = (
    "Eres un asistente de inteligencia artificial preciso y técnico que corre 100% en local "
    "dentro del entorno bunkerizado GuarIdA. Responde en perfecto español de forma concisa y útil."
)

IDIOMAS_SOPORTADOS: dict[str, dict[str, Any]] = {
    "es": {
        "nombre": "Español (España · UE)",
        "region_defecto": "ES_EU",
        "prompt_idioma": "Responde en perfecto español de España de forma concisa y útil.",
        "tokens_lang": ("es", "multiling"),
    },
    "es-us": {
        "nombre": "Español (EE.UU. · Global)",
        "region_defecto": "GLOBAL",
        "prompt_idioma": "Responde en español claro y natural (EE.UU.) de forma concisa y útil.",
        "tokens_lang": ("es", "multiling"),
    },
    "en": {
        "nombre": "English (UE · EU AI Act)",
        "region_defecto": "ES_EU",
        "prompt_idioma": "Respond in clear, concise English.",
        "tokens_lang": ("en", "multiling"),
    },
    "en-gb": {
        "nombre": "English (UK · Reino Unido)",
        "region_defecto": "UK",
        "prompt_idioma": "Respond in clear, concise British English.",
        "tokens_lang": ("en", "multiling"),
    },
    "en-us": {
        "nombre": "English (EE.UU. · Global)",
        "region_defecto": "GLOBAL",
        "prompt_idioma": "Respond in clear, concise American English.",
        "tokens_lang": ("en", "multiling"),
    },
    "sv": {
        "nombre": "Svenska (Suecia · UE)",
        "region_defecto": "ES_EU",
        "prompt_idioma": "Svara på tydlig och koncis svenska.",
        "tokens_lang": ("sv", "multiling"),
    },
    "fr": {
        "nombre": "Français (UE)",
        "region_defecto": "ES_EU",
        "prompt_idioma": "Réponds en français clair et concis.",
        "tokens_lang": ("fr", "multiling"),
    },
    "de": {
        "nombre": "Deutsch (UE)",
        "region_defecto": "ES_EU",
        "prompt_idioma": "Antworte auf klarem und präzisem Deutsch.",
        "tokens_lang": ("de", "multiling"),
    },
    "pt": {
        "nombre": "Português (UE)",
        "region_defecto": "ES_EU",
        "prompt_idioma": "Responde em português claro e conciso.",
        "tokens_lang": ("pt", "multiling"),
    },
}

_MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}


def _cliente_disponible(cli: Any) -> bool:
    """Comprueba disponibilidad tanto para ClienteLlamaOffline como para ClienteTensoresChat."""
    try:
        return bool(cli.esta_disponible(timeout=0.15))
    except TypeError:
        return bool(cli.esta_disponible())
    except Exception:
        return False


def _serializar_json(valor: Any) -> Any:
    if is_dataclass(valor):
        return asdict(valor)
    if isinstance(valor, Path):
        return str(valor)
    if isinstance(valor, dict):
        return {k: _serializar_json(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_serializar_json(v) for v in valor]
    return valor


class ControladorWebGuarida:
    """Orquestador de estado, proyectos, modelos, memoria e inferencia para la UI web."""

    def __init__(
        self,
        gestor_cache: Optional[GestorCache] = None,
        gestor_server: Optional[GestorLlamaServer] = None,
        cliente: Optional[Any] = None,
        gestor_clinico: Optional[GestorApoyoClinico] = None,
        gestor_rag_especialidades: Optional[GestorRagsEspecialidad] = None,
        gestor_acciones_so: Optional[GestorAccionesSO] = None,
    ) -> None:
        self.cache = gestor_cache or GestorCache()
        self.gestor_server = gestor_server or GestorLlamaServer(gestor_cache=self.cache)
        host = getattr(self.gestor_server, "host", None) or "127.0.0.1"
        port = getattr(self.gestor_server, "port", None) or 8083
        self.cliente: Any = cliente or ClienteLlamaOffline(host=host, port=port, timeout=300.0)
        self.proyectos = GestorProyectos(gestor_cache=self.cache)
        self.modelo_activo_id: Optional[str] = None
        self.motor_emb_id: str = "bge-m3-q4"
        self._lock_motor = threading.Lock()
        self._hw_info: Optional[Any] = None
        self._parejas_cache: Optional[list[dict[str, Any]]] = None
        self._catalogo_cache: Optional[list[dict[str, Any]]] = None
        self._temp_cache: tuple[float, Optional[float]] = (0.0, None)
        self._lock_web = threading.Lock()
        self.cliente_web_conectado: bool = False
        self.ultimo_latido_web: float = 0.0
        self.cierre_pendiente_ts: Optional[float] = None
        self.evento_cierre_web = threading.Event()
        self.pendiente_reinicio_completo: bool = False
        self._callback_shutdown: Optional[Callable[[], None]] = None
        self.peticiones_activas: int = 0
        self.gestor_tunel = GestorTunelRemoto()
        self._auth = GestorAutenticacionWeb(lock=self._lock_web)
        self._secreto_cookie = self._auth.secreto_cookie
        self.puerto_web_activo: Optional[int] = None
        self._controlador_contexto = ControladorPresupuestoContexto()
        self._estados_cache_sesion: dict[str, EstadoCacheSesion] = {}
        self._slots_restaurados: set[str] = set()
        self._precision_desglose_cache: dict[str, dict[str, Any]] = {}
        self._lock_descargas = threading.Lock()
        self._descargas_activas: dict[str, dict[str, Any]] = {}
        self._descargas_en_ejecucion: set[str] = set()
        self._descargas_canceladas: set[str] = set()
        self._orden_descarga = 0
        self._lote_descarga_inicio_ts: Optional[float] = None
        self._lock_calibracion = threading.Lock()
        self._lock_ejecucion_calibracion = threading.RLock()
        self._calibracion_trabajos: dict[str, dict[str, Any]] = {}
        self._auto_contexto: dict[str, dict[str, Any]] = {}
        self._calibracion_orden = 0
        self._calibracion_lote_inicio_ts: Optional[float] = None
        self._calibracion_lote_inicio_hora: Optional[str] = None
        self._calibracion_lote_pausa_base_s: float = 0.0
        self._calibracion_duraciones_ok: list[float] = []
        self._calibracion_eventos: deque[str] = deque(maxlen=20)
        try:
            hist_raw = self.cache.obtener_preferencia("calibracion_historial_cola", [])
            self._calibracion_historial: list[dict[str, Any]] = (
                list(hist_raw)[-30:] if isinstance(hist_raw, list) else []
            )
        except Exception:
            self._calibracion_historial = []
        self._tel_progreso_cache_ts: float = 0.0
        self._tel_progreso_cache: Optional[dict[str, Any]] = None
        self._token_acceso_lan: str = self._auth.token_acceso_lan
        self.expuesto_en_red: bool = False
        self._auth_fallos_por_ip: dict[str, list[float]] = self._auth.fallos_por_ip
        self._ultimo_mantenimiento: Optional[dict[str, Any]] = None
        try:
            upd_raw = self.cache.obtener_preferencia("ultimas_actualizaciones_sistema", None)
            self._ultimas_actualizaciones: Optional[dict[str, Any]] = (
                dict(upd_raw) if isinstance(upd_raw, dict) else None
            )
        except Exception:
            self._ultimas_actualizaciones = None
        self.coordinador_cpu = CoordinadorCPU()
        self.orquestador_agentes = OrquestadorMultiAgente(coordinador=self.coordinador_cpu)
        from guarida_manager.worker.service import WorkerService

        self.worker_service = WorkerService(
            db_path=self.cache.ruta_db_config.parent / "worker.db"
        )
        from guarida_manager.msda import MotorMSDA, PuenteIntegracionMSDA

        self.motor_msda = MotorMSDA(
            ruta_db=self.cache.ruta_db_config.parent / "msda.db",
            queue_store=self.worker_service.store,
        )
        self.motor_msda.inicializar(aplicar_seeds=True)
        self.puente_msda = PuenteIntegracionMSDA(
            self.motor_msda, queue_store=self.worker_service.store
        )
        self.apoyo_clinico = gestor_clinico or GestorApoyoClinico()
        self.modo_clinico_activo: bool = False
        self.rag_especialidades = gestor_rag_especialidades or GestorRagsEspecialidad(
            gestor_proyectos=self.proyectos
        )
        self.acciones_so = gestor_acciones_so or GestorAccionesSO(
            resolvedor_proyecto=self.proyectos.obtener_proyecto
        )
        pref_bunker = self.cache.obtener_preferencia("modo_bunker", None)
        if pref_bunker in ("abierto", False):
            self.modo_bunker_cerrado = False
        elif pref_bunker in ("cerrado", True):
            self.modo_bunker_cerrado = True
        else:
            env_off = os.environ.get("GUARIDA_MODO_OFFLINE", "").strip()
            self.modo_bunker_cerrado = env_off != "0"

    @staticmethod
    def _consola(msg: str, categoria: str = "INFO") -> None:
        """Registra actividad en guarida.log y la muestra en la consola viva si está disponible."""
        cat = (categoria or "INFO").strip().upper()
        if cat == "ERROR":
            logger.error(msg)
        else:
            logger.info(f"[{cat}] {msg}")
        if sys.stdout:
            hora = time.strftime("%H:%M:%S")
            linea = f"[{hora}] [GuarIdA][{cat}] {msg}"
            with _CONSOLA_LOCK:
                try:
                    print(linea, flush=True)
                except UnicodeEncodeError:
                    print(linea.encode("ascii", "replace").decode("ascii"), flush=True)

    def _token_tunel_activo(self) -> Optional[str]:
        tok_tunel = self.gestor_tunel.obtener_token_interno()
        if tok_tunel:
            return str(tok_tunel)
        if self.expuesto_en_red:
            return self._token_acceso_lan
        return None

    def permite_intento_auth(self, ip_origen: str, max_fallos: int = 10, ventana_s: float = 60.0) -> bool:
        """Limita intentos fallidos de autenticacion por IP (proteccion fuerza bruta)."""
        return self._auth.permite_intento_auth(ip_origen, max_fallos=max_fallos, ventana_s=ventana_s)

    def registrar_resultado_auth(self, ip_origen: str, exito: bool) -> None:
        self._auth.registrar_resultado_auth(ip_origen, exito)

    def permite_intento_bearer(self, ip_origen: str, max_fallos: int = 12, ventana_s: float = 60.0) -> bool:
        """Limita intentos fallidos de Bearer por IP sin afectar cookies HMAC legitimas."""
        return self._auth.permite_intento_bearer(ip_origen, max_fallos=max_fallos, ventana_s=ventana_s)

    def registrar_resultado_bearer(self, ip_origen: str, exito: bool) -> None:
        self._auth.registrar_resultado_bearer(ip_origen, exito)

    def firma_cookie_remota(self, token: str, rol: Optional[str] = None) -> str:
        return self._auth.firma_cookie_remota(token, rol=rol)

    def emitir_token_sesion(self, rol: str = "operador") -> str:
        return self._auth.emitir_token_sesion(rol=rol)

    def resolver_rol_token(self, token_candidato: str) -> Optional[str]:
        return self._auth.resolver_rol_token(token_candidato, self._token_tunel_activo())

    def resolver_rol_cookie(self, firma_candidata: str) -> Optional[str]:
        return self._auth.resolver_rol_cookie(firma_candidata, self._token_tunel_activo())

    def validar_token_remoto(self, token_candidato: str) -> bool:
        return self._auth.validar_token(token_candidato, self._token_tunel_activo())

    def validar_cookie_remota(self, firma_candidata: str) -> bool:
        return self._auth.validar_cookie(firma_candidata, self._token_tunel_activo())

    def obtener_estado_bunker(self) -> dict[str, Any]:
        """Devuelve el estado actual del Modo Búnker (cerrado/offline por defecto u abierto)."""
        cerrado = bool(self.modo_bunker_cerrado)
        return {
            "cerrado": cerrado,
            "abierto": not cerrado,
            "modo": "cerrado" if cerrado else "abierto",
            "etiqueta": (
                "Búnker cerrado (100% Offline)"
                if cerrado
                else "Búnker abierto (Desarrollo / Red)"
            ),
            "offline_forzado": cerrado,
        }

    def configurar_modo_bunker(
        self,
        cerrado: Optional[bool] = None,
        modo: Optional[str] = None,
    ) -> dict[str, Any]:
        """Activa o abre opcionalmente el Modo Búnker, persistiendo la preferencia."""
        if modo is not None and str(modo).strip():
            m = str(modo).strip().lower()
            if m in ("cerrado", "offline", "bunker", "1", "true"):
                nuevo_cerrado = True
            elif m in ("abierto", "desarrollo", "online", "dev", "0", "false"):
                nuevo_cerrado = False
            else:
                raise ValueError(f"Modo de búnker no válido: '{modo}'. Usa 'cerrado' o 'abierto'.")
        elif cerrado is not None:
            nuevo_cerrado = bool(cerrado)
        else:
            nuevo_cerrado = not bool(self.modo_bunker_cerrado)

        self.modo_bunker_cerrado = nuevo_cerrado
        self.cache.guardar_preferencia("modo_bunker", "cerrado" if nuevo_cerrado else "abierto")
        os.environ["GUARIDA_MODO_OFFLINE"] = "1" if nuevo_cerrado else "0"

        if nuevo_cerrado:
            if self.gestor_tunel.estado().get("activo"):
                self.detener_tunel_remoto()
            self._consola("Modo Búnker CERRADO (aislamiento 100% offline activo).", "SISTEMA")
        else:
            self._consola(
                "Modo Búnker ABIERTO (modo desarrollo/red habilitado). Recuerda cerrarlo al terminar.",
                "SISTEMA",
            )
            self.iniciar_comprobacion_actualizaciones_asincrona()
            self.iniciar_sincronizacion_catalogo_asincrona()
        return self.obtener_estado_bunker()

    def iniciar_sincronizacion_catalogo_asincrona(self) -> bool:
        """Lanza en segundo plano la verificacion de URLs y hashes SHA-256 del catalogo."""
        if self.modo_bunker_cerrado:
            return False
        if getattr(self, "_sync_catalogo_en_curso", False):
            return False
        self._sync_catalogo_en_curso = True

        def _worker() -> None:
            try:
                self._consola(
                    "Sincronizando URLs y hashes SHA-256 del catálogo en SQLite...",
                    "DESCARGA",
                )
                res = DescargadorModelos.sincronizar_catalogo_online(gestor_cache=self.cache)
                self._invalidar_caches_modelos()
                self._consola(
                    f"Catálogo verificado: {res['modelos_verificados']} modelo(s) "
                    f"({res['modelos_corregidos']} ruta(s) corregida(s)), "
                    f"{res['herramientas_verificadas']} herramienta(s).",
                    "DESCARGA",
                )
            except Exception as exc:
                self._consola(f"Error al sincronizar catálogo online: {exc}", "ERROR")
            finally:
                self._sync_catalogo_en_curso = False

        threading.Thread(target=_worker, daemon=True).start()
        return True

    def buscar_modelos_remotos(
        self,
        query: str = "",
        repositorio: str = "todos",
        cuantizacion: str = "",
        tamano_max_gb: Optional[float] = None,
        tarea: str = "todos",
        solo_compatibles: bool = True,
    ) -> dict[str, Any]:
        """Busca modelos nuevos en Hugging Face, Ollama y ModelScope (requiere Modo Bunker abierto)."""
        if self.modo_bunker_cerrado:
            raise ValueError(
                "El Modo Búnker está cerrado (100% offline). Ábrelo temporalmente para buscar modelos nuevos en repositorios externos."
            )
        from guarida_manager.downloader.search import BuscadorModelosRemotos

        return BuscadorModelosRemotos.buscar_modelos(
            query=query,
            repositorio=repositorio,
            cuantizacion=cuantizacion,
            tamano_max_gb=tamano_max_gb,
            tarea=tarea,
            solo_compatibles=solo_compatibles,
            hardware=self._obtener_hw(),
        )

    def importar_modelo_gguf_local(
        self,
        ruta_origen: str,
        nombre_legible: str = "",
        categoria: str = "chat",
        copiar: bool = True,
    ) -> dict[str, Any]:
        """Valida e importa manualmente un archivo .gguf descargado en el equipo al catálogo local."""
        import re
        import shutil
        from guarida_manager.downloader.models import validar_integridad_gguf_estricta
        from guarida_manager import (
            resolver_directorio_embeddings_guarida,
            resolver_directorio_modelos_guarida,
        )

        raw_ruta = str(ruta_origen or "").strip().strip('"').strip("'")
        if not raw_ruta:
            raise ValueError("Debes indicar o seleccionar la ruta del archivo .gguf.")
        src = Path(raw_ruta).expanduser()
        if not src.exists() or not src.is_file():
            raise ValueError(f"No se encontró el archivo '{raw_ruta}'.")
        if src.suffix.lower() != ".gguf":
            raise ValueError("Solo se admiten archivos con extensión .gguf.")

        nombre_arch = src.name
        nombre_low = nombre_arch.lower()
        if nombre_low.startswith(("mmproj", "imatrix", "mtp-", "dflash")):
            raise ValueError(
                f"'{nombre_arch}' es un archivo auxiliar (mmproj/imatrix/mtp/dflash) y no puede importarse como modelo independiente."
            )

        es_valido, motivo = validar_integridad_gguf_estricta(src)
        if not es_valido:
            raise ValueError(f"El archivo .gguf no es válido o está incompleto: {motivo}")

        cat_norm = str(categoria or "chat").strip().lower()
        if cat_norm not in ("chat", "coder", "reasoning", "redaccion", "uncensored", "embedding", "clinico", "vision"):
            cat_norm = "chat"

        dir_destino_mod = (
            resolver_directorio_embeddings_guarida()
            if cat_norm == "embedding"
            else resolver_directorio_modelos_guarida()
        )
        dir_destino_mod.mkdir(parents=True, exist_ok=True)
        src_res = src.resolve()
        dir_mods_res = dir_destino_mod.resolve()
        ya_en_bunker = src_res.parent == dir_mods_res

        if copiar and not ya_en_bunker:
            destino = dir_mods_res / nombre_arch
            tam_bytes = src_res.stat().st_size
            libre_bytes = shutil.disk_usage(dir_mods_res).free
            if libre_bytes < tam_bytes + 100 * 1024 * 1024:
                raise ValueError(
                    f"Espacio insuficiente en '{dir_mods_res}': disponibles {libre_bytes / (1024**3):.2f} GB, "
                    f"necesarios {(tam_bytes / (1024**3)) + 0.1:.2f} GB. Desmarca 'Copiar a datos/models/' para vincularlo sin duplicar."
                )
            if destino.exists() and destino.resolve() != src_res:
                slug_extra = re.sub(r"[^a-z0-9_-]+", "-", src.stem.lower()).strip("-") or "modelo"
                destino = dir_mods_res / f"{slug_extra}_{int(time.time())}.gguf"
            shutil.copy2(src_res, destino)
            ruta_final = destino.resolve()
        else:
            ruta_final = src_res

        slug = re.sub(r"[^a-z0-9._-]+", "-", src.stem.lower()).strip("-.") or "modelo-gguf"
        mod_id = slug if slug.startswith("local-") else f"local-{slug}"
        if mod_id in CatalogoModelos.MODELOS:
            mod_existente = CatalogoModelos.MODELOS[mod_id]
            if Path(getattr(mod_existente, "filename", "")).name != ruta_final.name:
                mod_id = f"{mod_id}-{int(time.time()) % 10000}"

        tam_mb = round(ruta_final.stat().st_size / (1024.0 * 1024.0), 2)
        tam_gb = round(tam_mb / 1024.0, 2)
        nombre_final = str(nombre_legible or "").strip() or src.stem

        with self.cache.sesion() as conn:
            conn.execute(
                """
                INSERT INTO modelos (id, repo_hf, filename, ruta_local, estado)
                VALUES (?, ?, ?, ?, 'descargado')
                ON CONFLICT(id) DO UPDATE SET
                    ruta_local = excluded.ruta_local,
                    filename = excluded.filename,
                    estado = 'descargado',
                    motivo_descarte = NULL;
                """,
                (mod_id, f"local/{nombre_final}", ruta_final.name, str(ruta_final)),
            )

        locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(self.cache)}
        self._hidratar_modelos_locales_en_catalogo(locales)
        if mod_id in CatalogoModelos.MODELOS:
            from dataclasses import replace
            CatalogoModelos.MODELOS[mod_id] = replace(
                CatalogoModelos.MODELOS[mod_id],
                nombre_legible=nombre_final,
                categoria=cat_norm,
                tamano_gb=tam_gb or 0.1,
            )
        self._invalidar_caches_modelos()
        self._consola(f"Modelo GGUF '{mod_id}' ({tam_gb:.2f} GB) importado desde {ruta_final}", "DESCARGA")
        return {
            "id": mod_id,
            "nombre_legible": nombre_final,
            "categoria": cat_norm,
            "ruta_local": str(ruta_final),
            "tamano_gb": tam_gb,
        }

    def registrar_modelo_remoto(self, item: dict[str, Any]) -> dict[str, Any]:
        """Registra en el catalogo local y SQLite un modelo descubierto en el buscador remoto."""
        from guarida_manager.downloader.search import BuscadorModelosRemotos

        nuevo = BuscadorModelosRemotos.registrar_modelo_en_catalogo(item, gestor_cache=self.cache)
        self._invalidar_caches_modelos()
        self._consola(f"Modelo '{nuevo.id}' ({nuevo.repo_hf}) añadido al catálogo local.", "DESCARGA")
        return {"id": nuevo.id, "nombre_legible": nuevo.nombre_legible, "repo_hf": nuevo.repo_hf}

    def estado_tunel_remoto(self) -> dict[str, Any]:
        return self.gestor_tunel.estado()

    def iniciar_tunel_remoto(self, puerto: Optional[int] = None) -> dict[str, Any]:
        if self.modo_bunker_cerrado:
            raise ValueError(
                "El Modo Búnker está cerrado (100% offline). Ábrelo temporalmente desde la barra superior o Fase 7 para abrir un túnel remoto."
            )
        puerto_objetivo = puerto or self.puerto_web_activo or 8080
        self._consola(f"Abriendo túnel HTTPS remoto hacia 127.0.0.1:{puerto_objetivo}...", "TUNEL")
        info = self.gestor_tunel.iniciar(puerto_local=int(puerto_objetivo))
        self._consola(f"Túnel HTTPS activo en {info.get('url_publica')}", "TUNEL")
        return info

    def detener_tunel_remoto(self) -> dict[str, Any]:
        self._consola("Cerrando túnel HTTPS remoto...", "TUNEL")
        return self.gestor_tunel.detener()

    def _resolver_datos_opencode(
        self,
        modelo_id: Optional[str] = None,
        proyecto_id: Optional[str] = None,
        destino: str = "global",
    ) -> tuple[str, Optional[str], str, Optional[str], Optional[int], Path]:
        mid = str(modelo_id or self.modelo_activo_id or "").strip()
        catalogo = self.listar_catalogo_modelos()
        if not mid:
            primero = next((m for m in catalogo if m.get("en_disco") and m.get("categoria") != "embedding"), None)
            if primero:
                mid = str(primero["id"])
        nombre_leg = mid
        for m in catalogo:
            if m.get("id") == mid:
                nombre_leg = str(m.get("nombre_legible") or mid)
                break

        host = getattr(self.cliente, "host", None) or getattr(self.gestor_server, "host", None)
        port = getattr(self.cliente, "port", None) or getattr(self.gestor_server, "port", None)
        cfg_srv = getattr(self.gestor_server, "config", None)
        if cfg_srv is not None:
            host = getattr(cfg_srv, "host", host) or host
            port = getattr(cfg_srv, "port", port) or port
        if not isinstance(host, str) or not host.strip() or host == "0.0.0.0":
            host = "127.0.0.1"
        if not isinstance(port, int) or isinstance(port, bool) or port <= 0:
            port = 8083
        base_url = f"http://{host}:{port}/v1"
        raw_key = getattr(self.cliente, "api_key", None) or (getattr(cfg_srv, "api_key", None) if cfg_srv else None)
        api_key = raw_key if isinstance(raw_key, str) else None
        raw_ctx = getattr(cfg_srv, "ctx_size", None) if cfg_srv else None
        ctx_size = raw_ctx if isinstance(raw_ctx, int) and not isinstance(raw_ctx, bool) else None

        est_global = detectar_instalacion_opencode()
        ruta_cfg = est_global.ruta_config_global
        if str(destino or "").strip().lower() == "proyecto" and proyecto_id:
            proy = next((p for p in self.listar_proyectos() if str(p.get("id")) == str(proyecto_id)), None)
            if not proy:
                raise ValueError(f"Proyecto '{proyecto_id}' no encontrado para configurar OpenCode.")
            ruta_cfg = Path(str(proy["ruta_directorio"])) / "opencode.json"

        return mid, nombre_leg, base_url, api_key, ctx_size, ruta_cfg

    def estado_opencode(self, proyecto_id: Optional[str] = None) -> dict[str, Any]:
        est = detectar_instalacion_opencode()
        mid, nombre_leg, base_url, _, ctx_size, ruta_proj = self._resolver_datos_opencode(
            proyecto_id=proyecto_id,
            destino="proyecto" if proyecto_id else "global",
        )
        return {
            "instalado": est.instalado,
            "ruta_binario": est.ruta_binario,
            "version": est.version,
            "ruta_config_global": str(est.ruta_config_global),
            "config_global_existe": est.config_global_existe,
            "ruta_config_proyecto": str(ruta_proj) if proyecto_id else None,
            "esquema_detectado": est.esquema_detectado,
            "modelo_actual_config": est.modelo_actual_config,
            "modelo_guarida_activo": mid or None,
            "nombre_modelo_activo": nombre_leg or None,
            "base_url": base_url,
            "ctx_size": ctx_size,
        }

    def sincronizar_opencode(
        self,
        destino: str = "global",
        proyecto_id: Optional[str] = None,
        modelo_id: Optional[str] = None,
        version_esquema: Optional[str] = None,
    ) -> dict[str, Any]:
        if str(destino or "").strip().lower() == "proyecto" and not proyecto_id:
            raise ValueError("Selecciona primero un proyecto activo para generar 'opencode.json' en su carpeta.")
        mid, nombre_leg, base_url, api_key, ctx_size, ruta_cfg = self._resolver_datos_opencode(
            modelo_id=modelo_id,
            proyecto_id=proyecto_id,
            destino=destino,
        )
        if not mid:
            raise ValueError("Descarga o activa al menos un modelo generativo en GuarIdA antes de sincronizar OpenCode.")
        res = sincronizar_config_opencode(
            ruta_config=ruta_cfg,
            modelo_id=mid,
            nombre_modelo=nombre_leg,
            base_url=base_url,
            api_key=api_key,
            activar_como_modelo=True,
            version_esquema=version_esquema if version_esquema in ("v1", "v2") else None,
            ctx_size=ctx_size,
            hacer_backup=True,
        )
        self._consola(
            f"OpenCode sincronizado ({res['esquema']}) -> {res['modelo_opencode']} en {res['ruta_config']}",
            "SISTEMA",
        )
        return res

    def estado_coordinador_cpu(self) -> dict[str, Any]:
        return self.coordinador_cpu.estado(self.listar_catalogo_modelos())

    def enrutar_con_coordinador_cpu(
        self,
        consulta: str,
        proyecto_id: Optional[str] = None,
        tiene_imagen: bool = False,
    ) -> dict[str, Any]:
        txt = str(consulta or "").strip()
        if not txt:
            raise ValueError("Introduce una consulta para probar el enrutamiento del Coordinador CPU.")
        decision, msg = self.coordinador_cpu.enrutar_y_construir_mensaje(
            consulta=txt,
            tiene_proyecto=bool(proyecto_id),
            tiene_imagen=bool(tiene_imagen),
        )
        return {
            "decision": asdict(decision),
            "mensaje_inter_modelo": asdict(msg),
            "estado_coordinador": self.estado_coordinador_cpu(),
        }

    def estado_orquestador_agentes(self) -> dict[str, Any]:
        ruta_git = resolver_git_ejecutable()
        return {
            "git_disponible": bool(ruta_git),
            "ruta_git": ruta_git,
            "coordinador": self.estado_coordinador_cpu(),
            "proyectos_disponibles": len(self.listar_proyectos()),
        }

    def obtener_trazas_agentes(self, trace_id: Optional[str] = None, limite: int = 20) -> dict[str, Any]:
        from guarida_manager.telemetry import TRAZADOR_AGENTES

        if trace_id:
            traza = TRAZADOR_AGENTES.obtener_traza(trace_id)
            return {"traza": traza, "encontrada": traza is not None}
        trazas = TRAZADOR_AGENTES.listar_trazas(limite=limite)
        return {"trazas": trazas, "total": len(trazas)}

    def ejecutar_orquestador_agentes(
        self,
        tarea: str,
        proyecto_id: Optional[str] = None,
        cambios_propuestos: Optional[list[dict[str, str]]] = None,
        comando_test: Optional[list[str]] = None,
        max_iteraciones: int = 2,
    ) -> dict[str, Any]:
        proys = self.listar_proyectos()
        proy = None
        if proyecto_id:
            proy = next((p for p in proys if str(p.get("id")) == str(proyecto_id)), None)
        elif proys:
            proy = proys[0]
        if not proy:
            raise ValueError("Indexa o selecciona primero un proyecto en Fase 8 para ejecutar el Orquestador Multi-Agente.")

        raiz_repo = Path(str(proy["ruta_directorio"]))
        self._consola(f"Iniciando ciclo Multi-Agente en worktree aislado sobre '{proy['nombre']}'...", "MOTOR")

        def _generar_parche(desc_tarea: str, iteracion: int, feedback: Optional[str]) -> list[dict[str, str]]:
            if isinstance(cambios_propuestos, list) and cambios_propuestos:
                return cambios_propuestos
            if not self.modelo_activo_id:
                raise ValueError("Activa un modelo Coder/Chat en Fase 8 o envía un parche propuesto.")
            prompt_sys = (
                "Eres el rol CODER de GuarIdA. "
                + instruccion_salida_json_compacta(
                    {"cambios": [{"archivo": "ruta/relativa.py", "contenido": "..."}]}
                )
            )
            prompt_usr = f"Tarea: {desc_tarea}\nIteración: {iteracion}\nFeedback previo: {feedback or 'Ninguno'}"
            resp = self.cliente.completar_chat(
                [{"role": "system", "content": prompt_sys}, {"role": "user", "content": prompt_usr}],
                temperatura=0.1,
                max_tokens=2048,
            )
            texto = (resp.get("choices") or [{}])[0].get("message", {}).get("content", "")
            res_parche = importar_json_tolerante(texto, campos_requeridos=["cambios"])
            if not res_parche.ok or not isinstance(res_parche.datos, dict):
                raise ValueError(
                    f"Salida JSON del rol CODER inválida: {'; '.join(res_parche.errores)}"
                )
            return list(res_parche.datos.get("cambios") or [])

        res = self.orquestador_agentes.ejecutar_ciclo(
            repo_origen=raiz_repo,
            tarea=tarea,
            generar_parche_fn=_generar_parche,
            comando_test=comando_test,
            max_iteraciones=max_iteraciones,
        )
        self._consola(
            f"Ciclo Multi-Agente finalizado: {res.estado} ({res.iteraciones} iter., {len(res.archivos_modificados)} archivo(s))",
            "MOTOR",
        )
        return asdict(res)

    def reiniciar_monitor_cierre(self) -> None:
        """Reinicia el estado de presencia del navegador para vigilar el cierre de la web."""
        with self._lock_web:
            self.evento_cierre_web.clear()
            self.cliente_web_conectado = False
            self.cierre_pendiente_ts = None
            self.ultimo_latido_web = time.monotonic()

    def registrar_latido_web(self) -> None:
        """Registra actividad del navegador y cancela cierres transitorios por recarga."""
        with self._lock_web:
            self.cliente_web_conectado = True
            self.ultimo_latido_web = time.monotonic()
            self.cierre_pendiente_ts = None

    def solicitar_cierre_web(self, motivo: str = "tab_closed") -> dict[str, Any]:
        """Procesa una señal de cierre manual o de cierre/recarga de pestaña del navegador."""
        if motivo == "manual":
            self._consola("Cierre manual solicitado desde el navegador.", "SISTEMA")
        else:
            logger.debug(f"Señal '{motivo}' recibida; esperando gracia de reconexión antes de cerrar.")
        with self._lock_web:
            if motivo == "manual":
                self.evento_cierre_web.set()
            else:
                self.cierre_pendiente_ts = time.monotonic()
        return {"ok": True, "motivo": motivo}

    def solicitar_reinicio_aplicacion(self, tipo: str = "completo") -> dict[str, Any]:
        """Solicita recarga de interfaz web o reinicio completo del proceso GuarIdA."""
        tipo_norm = str(tipo or "completo").strip().lower()
        if tipo_norm not in ("interfaz", "completo", "ninguno"):
            raise ValueError(f"Tipo de reinicio invalido: '{tipo}'. Use 'interfaz', 'completo' o 'ninguno'.")
        if tipo_norm == "ninguno":
            return {
                "ok": True,
                "tipo_reinicio": "ninguno",
                "accion": "ninguna",
                "mensaje": "No se requiere reinicio.",
            }
        if tipo_norm == "interfaz":
            self._consola("Recarga de interfaz web solicitada tras actualizacion.", "SISTEMA")
            return {
                "ok": True,
                "tipo_reinicio": "interfaz",
                "accion": "recargar_ui",
                "mensaje": "Recargando la interfaz web de GuarIdA...",
            }
        self._consola("Reinicio completo de GuarIdA solicitado. Relanzando aplicacion...", "SISTEMA")
        with self._lock_web:
            self.pendiente_reinicio_completo = True
            self.evento_cierre_web.set()
            cb = self._callback_shutdown
        if cb is not None:
            threading.Timer(0.35, cb).start()
        return {
            "ok": True,
            "tipo_reinicio": "completo",
            "accion": "reiniciar_app",
            "mensaje": "Reiniciando GuarIdA completamente para aplicar la actualizacion...",
        }

    def obtener_cierre_inactividad_activo(self) -> bool:
        """Indica si GuarIdA debe cerrarse automáticamente tras un periodo prolongado de inactividad."""
        val = self.cache.obtener_preferencia("cierre_inactividad_activo", True)
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            return val.strip().lower() not in ("0", "false", "no", "off")
        return bool(val)

    def configurar_cierre_inactividad(self, activo: bool) -> dict[str, Any]:
        """Activa o desactiva el cierre automático por inactividad (útil para modelos lentos o tareas largas)."""
        estado = bool(activo)
        self.cache.guardar_preferencia("cierre_inactividad_activo", estado)
        self._consola(
            f"Cierre automático por inactividad: {'activado (30 min)' if estado else 'desactivado (permanece abierto)'}.",
            "CONFIG",
        )
        return {"ok": True, "cierre_inactividad_activo": estado}

    def debe_finalizar_por_cierre_web(
        self,
        gracia_beacon_s: float = 8.0,
        timeout_inactividad_s: float = 1800.0,
    ) -> bool:
        """Indica si la sesión web se cerró y procede detener la aplicación."""
        with self._lock_descargas:
            hay_descarga = any(
                d.get("estado") == "descargando" for d in self._descargas_activas.values()
            )
        with self._lock_calibracion:
            hay_calibracion = any(
                t.get("estado") in ("probando", "en_cola")
                for t in self._calibracion_trabajos.values()
            )
        cierre_inact = self.obtener_cierre_inactividad_activo()
        with self._lock_web:
            if self.evento_cierre_web.is_set():
                return True
            if self.peticiones_activas > 0 or hay_descarga or hay_calibracion:
                return False
            ahora = time.monotonic()
            if (
                self.cierre_pendiente_ts is not None
                and (ahora - self.cierre_pendiente_ts) >= gracia_beacon_s
            ):
                self.evento_cierre_web.set()
                return True
            if (
                cierre_inact
                and self.cliente_web_conectado
                and (ahora - self.ultimo_latido_web) >= timeout_inactividad_s
            ):
                self.evento_cierre_web.set()
                return True
            return False

    def _obtener_hw(self) -> Any:
        if self._hw_info is None:
            self._hw_info = obtener_informacion_hardware()
        return self._hw_info

    def _invalidar_caches_modelos(self) -> None:
        self._parejas_cache = None
        self._catalogo_cache = None
        self._props_ctx_cache = None

    def _obtener_info_contexto_modelo(
        self, est_srv: dict[str, Any]
    ) -> tuple[int, Optional[int]]:
        """Obtiene la ventana de contexto activa del servidor y el límite nativo si `/props` lo expone."""
        ctx_activo = int(est_srv.get("ctx_size") or 4096)
        cache_key = (self.modelo_activo_id, est_srv.get("pid"), ctx_activo)
        cached = getattr(self, "_props_ctx_cache", None)
        if isinstance(cached, tuple) and len(cached) == 2 and cached[0] == cache_key:
            return cached[1]

        ctx_nativo: Optional[int] = None
        if hasattr(self.cliente, "obtener_props"):
            try:
                props = self.cliente.obtener_props(timeout=1.5)
                if isinstance(props, dict):
                    dgs = props.get("default_generation_settings")
                    if isinstance(dgs, dict):
                        n_ctx_dgs = dgs.get("n_ctx")
                        if isinstance(n_ctx_dgs, int) and n_ctx_dgs > 0:
                            ctx_activo = n_ctx_dgs
                    for cand in (
                        props.get("n_ctx_train"),
                        props.get("model_n_ctx_train"),
                        dgs.get("n_ctx_train") if isinstance(dgs, dict) else None,
                    ):
                        if isinstance(cand, int) and cand > 0:
                            ctx_nativo = cand
                            break
            except Exception:
                pass

        res = (ctx_activo, ctx_nativo)
        self._props_ctx_cache = (cache_key, res)
        return res

    def _obtener_precision_modelo_activo(
        self, modelo_id: Optional[str], fuentes_turno: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Obtiene la precisión calibrada del modelo activo, su desglose y avisos de ajuste fino."""
        precision_pct: Optional[float] = None
        score_general: Optional[float] = None
        desglose_db: Optional[dict[str, Any]] = None

        if modelo_id:
            try:
                hw = self._obtener_hw()
                opt = self.cache.obtener_configuracion_optima(modelo_id, hw.hash_hardware)
                if isinstance(opt, dict):
                    if opt.get("precision_pct") is not None:
                        precision_pct = float(opt["precision_pct"])
                    if opt.get("score_general") is not None:
                        score_general = float(opt["score_general"])
                    if opt.get("precision_desglose_json"):
                        try:
                            parsed = json.loads(opt["precision_desglose_json"])
                            if isinstance(parsed, dict):
                                desglose_db = parsed
                        except Exception:
                            pass
            except Exception:
                opt = None

            if precision_pct is None:
                try:
                    hw_prec = self._obtener_hw()
                    with self.cache.sesion() as conn:
                        fila = conn.execute(
                            """
                            SELECT bc.precision_pct
                            FROM bench_configs bc
                            JOIN bench_sesiones bs ON bc.sesion_id = bs.id
                            WHERE bs.modelo_id = ? AND bs.hash_hardware = ? AND bc.estado = 'ok' AND bc.precision_pct IS NOT NULL
                            ORDER BY bc.score DESC
                            LIMIT 1;
                            """,
                            (modelo_id, hw_prec.hash_hardware),
                        ).fetchone()
                        if fila and fila["precision_pct"] is not None:
                            precision_pct = float(fila["precision_pct"])
                except Exception:
                    pass

        ajuste = self.obtener_ajuste_fino()
        top_rel = fuentes_turno[0].get("relevancia") if fuentes_turno else None
        desglose_cache = getattr(self, "_precision_desglose_cache", {})
        desglose = desglose_db or (desglose_cache.get(modelo_id) if modelo_id else None)
        return {
            "modelo_pct": round(float(precision_pct), 1) if precision_pct is not None else None,
            "score_general": round(float(score_general), 1) if score_general is not None else None,
            "calibrada": precision_pct is not None,
            "modelo_id": modelo_id,
            "fuentes_citadas": len(fuentes_turno),
            "top_relevancia_rag": round(float(top_rel), 2) if isinstance(top_rel, (int, float)) else None,
            "desglose": desglose,
            "ajuste_fino_modificado": bool(ajuste.get("modificado_manual")),
            "aviso_precision": ajuste.get("aviso_precision") or "",
        }

    def _capturar_telemetria_rapida(self, hw: Any) -> MetricasTelemetria:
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

    def ejecutar_mantenimiento_inicio(
        self, directorio_modelos: Optional[Path] = None
    ) -> dict[str, Any]:
        """Limpia archivos .gguf dañados/truncados y .part huérfanos al iniciar GuarIdA."""
        res = limpiar_archivos_modelos_danados(
            directorio_modelos=directorio_modelos,
            gestor_cache=self.cache,
            limpiar_part=True,
            callback_log=lambda m: self._consola(m, "MANTENIMIENTO"),
        )
        self._ultimo_mantenimiento = res
        n_elim = len(res.get("eliminados") or [])
        n_part = len(res.get("part_eliminados") or [])
        if n_elim > 0 or n_part > 0:
            self._invalidar_caches_modelos()
            self._consola(
                f"Mantenimiento automático: eliminados {n_elim} modelo(s) dañado(s) y "
                f"{n_part} temporal(es) .part ({res.get('mb_liberados_total', 0):.1f} MB liberados).",
                "MANTENIMIENTO",
            )
        else:
            self._consola(
                f"Mantenimiento automático: {res.get('revisados', 0)} modelo(s) GGUF verificados (todos íntegros).",
                "MANTENIMIENTO",
            )
        return res

    def obtener_estado_sistema(self) -> dict[str, Any]:
        """Devuelve el estado consolidado de hardware, telemetría, motor, parejas y privacidad."""
        hw = self._obtener_hw()
        tel = self._capturar_telemetria_rapida(hw)
        tier = menu_actions.estimar_conjunto_modelos_optimo(hw)
        estado_srv = dict(self.gestor_server.obtener_estado())
        estado_srv["disponible_http"] = _cliente_disponible(self.cliente)
        estado_srv["base_url"] = getattr(self.cliente, "base_url", None)
        estado_srv["modelo_activo_id"] = self.modelo_activo_id
        estado_srv["motor_emb_id"] = self.motor_emb_id
        estado_srv["llama_server_instalado"] = bool(
            GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
        )
        if self._parejas_cache is None:
            self._parejas_cache = obtener_parejas_recomendadas(self.cache)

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
            "parejas_recomendadas": self._parejas_cache,
            "modelos_locales": menu_actions.obtener_modelos_locales(self.cache),
            "mantenimiento": self._ultimo_mantenimiento,
            "actualizaciones": self._ultimas_actualizaciones,
            "privacidad": {
                "modo": self.proyectos.sanitizador.modo,
                "eventos_hmac": len(self.proyectos.sanitizador.historial_auditoria),
            },
            "bunker": self.obtener_estado_bunker(),
            "cierre_inactividad_activo": self.obtener_cierre_inactividad_activo(),
            "perfil_rag": determinar_perfil_hardware_rag(hw).a_dict(),
        }

    def comprobar_actualizaciones_sistema(
        self,
        fetch_json: Optional[Callable[[str, float], dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        """Comprueba actualizaciones online de llama-server y herramientas instaladas."""
        if self.modo_bunker_cerrado and fetch_json is None:
            return {
                "herramientas": [],
                "comprobado": False,
                "motivo": "bunker_cerrado",
                "hay_actualizacion": False,
            }
        res = GestorHerramientasBunker.comprobar_actualizaciones_herramientas(
            timeout_s=4.0,
            fetch_json=fetch_json,
        )
        res_guarida = GestorActualizacionGuarida.comprobar_actualizacion(
            timeout_s=4.0,
            fetch_json=fetch_json,
        )
        res["guarida"] = res_guarida
        if res_guarida.get("hay_actualizacion"):
            res["hay_actualizacion"] = True
            self._consola(
                f"Actualizacion disponible para GuarIdA: "
                f"{res_guarida.get('version_actual')} -> {res_guarida.get('version_remota')} "
                f"({len(res_guarida.get('archivos_cambiados') or [])} archivo(s) nuevos/modificados)",
                "SISTEMA",
            )
        self._ultimas_actualizaciones = res
        try:
            self.cache.guardar_preferencia("ultimas_actualizaciones_sistema", res)
        except Exception:
            pass
        for h in res.get("herramientas") or []:
            if h.get("hay_actualizacion"):
                self._consola(
                    f"Actualizacion disponible para '{h['herramienta']}': "
                    f"{h.get('version_actual')} -> {h.get('version_remota')} ({h.get('url_release')})",
                    "SISTEMA",
                )
        novedades = res.get("novedades_tecnologicas") or []
        if novedades:
            resumen_rad = ", ".join(f"{n['nombre']} ({n['idea_ref']})" for n in novedades[:4])
            self._consola(
                f"Radar tecnologico online ({len(novedades)}): {resumen_rad}.",
                "SISTEMA",
            )
        return res

    def iniciar_comprobacion_actualizaciones_asincrona(self) -> None:
        """Lanza en segundo plano la comprobacion de actualizaciones al arrancar en modo online."""
        if self.modo_bunker_cerrado or os.environ.get("GUARIDA_MODO_OFFLINE", "").strip() == "1":
            return
        threading.Thread(
            target=self.comprobar_actualizaciones_sistema,
            daemon=True,
            name="guarida-update-check",
        ).start()

    def actualizar_guarida(self) -> dict[str, Any]:
        """Aplica una actualizacion incremental de GuarIdA desde GitHub (solo archivos nuevos/modificados)."""
        if self.modo_bunker_cerrado:
            raise ValueError(
                "El Modo Búnker está cerrado (100% offline). Ábrelo temporalmente desde la barra superior o Fase 7 para actualizar GuarIdA."
            )
        res = GestorActualizacionGuarida.aplicar_actualizacion()
        if res.get("actualizado"):
            tipo_r = str(res.get("tipo_reinicio") or "completo")
            if tipo_r == "interfaz":
                aviso_r = "Solo cambio la interfaz: recarga automatica de la ventana."
            elif tipo_r == "ninguno":
                aviso_r = "Solo documentacion/metadatos: no requiere reinicio."
            else:
                aviso_r = "Requiere reinicio completo de GuarIdA."
            self._consola(
                f"GuarIdA actualizado a '{res.get('version_nueva')}' "
                f"({len(res.get('archivos_actualizados') or [])} archivo(s) nuevos/modificados). {aviso_r}",
                "SISTEMA",
            )
        else:
            self._consola(res.get("mensaje") or "GuarIdA ya esta actualizado.", "SISTEMA")
        self._ultimas_actualizaciones = self.comprobar_actualizaciones_sistema()
        return res

    def _liberar_binarios_llama_en_uso(self) -> Optional[str]:
        """Detiene el servidor llama.cpp activo y procesos residuales en binarios/ para liberar DLLs en Windows."""
        modelo_previo: Optional[str] = None
        if self.gestor_server.esta_activo():
            modelo_previo = self.modelo_activo_id
            self._consola("Deteniendo llama-server activo antes de actualizar binarios...", "SISTEMA")
            try:
                self.gestor_server.detener_servidor()
            except Exception:
                pass
        else:
            try:
                self.gestor_server.terminar_procesos_huerfanos("llama-server")
            except Exception:
                pass
        try:
            raiz_bin = os.path.normcase(str((DIRECTORIO_RAIZ_GUARIDA / "binarios").resolve()))
            procs_objetivo = []
            for proc in psutil.process_iter(["pid", "name", "exe"]):
                try:
                    exe_path = str(proc.info.get("exe") or "")
                    nombre_p = str(proc.info.get("name") or "").lower()
                    en_binarios = bool(
                        exe_path and os.path.normcase(str(Path(exe_path).resolve())).startswith(raiz_bin)
                    )
                    if en_binarios or nombre_p.startswith("llama-"):
                        proc.terminate()
                        procs_objetivo.append(proc)
                except Exception:
                    continue
            if procs_objetivo:
                _, vivos = psutil.wait_procs(procs_objetivo, timeout=3.0)
                for proc in vivos:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                if vivos:
                    psutil.wait_procs(vivos, timeout=2.0)
                time.sleep(0.5)
        except Exception:
            pass
        return modelo_previo

    def actualizar_llama_server(
        self,
        build_tag: Optional[str] = None,
        sha256_esperado: Optional[str] = None,
    ) -> dict[str, Any]:
        """Actualiza el binario de llama-server a la ultima release verificada o a un tag concreto."""
        if self.modo_bunker_cerrado:
            raise ValueError(
                "El Modo Búnker está cerrado (100% offline). Ábrelo temporalmente desde la barra superior o Fase 7 para actualizar llama-server."
            )
        tag = str(build_tag or "").strip()
        sha = sha256_esperado
        if not tag:
            comp = self.comprobar_actualizaciones_sistema()
            llama_info = next(
                (h for h in (comp.get("herramientas") or []) if h.get("herramienta") == "llama-server"),
                None,
            )
            if not llama_info or not llama_info.get("version_remota"):
                raise ValueError("No se pudo obtener la ultima version remota de llama-server.")
            tag = str(llama_info["version_remota"])
            sha = sha or llama_info.get("sha256_remoto")
        modelo_previo = self._liberar_binarios_llama_en_uso()
        try:
            res = GestorBinariosLlama.actualizar_con_validacion_y_rollback(
                build_tag=tag,
                sha256_esperado=sha,
                gestor_cache=self.cache,
                callback_progreso=lambda msg, pct: self._consola(f"[{pct:.0f}%] {msg}", "SISTEMA"),
            )
        finally:
            if modelo_previo:
                try:
                    self.iniciar_motor(modelo_previo)
                except Exception as exc_rec:
                    self._consola(
                        f"Aviso: no se pudo reiniciar automáticamente '{modelo_previo}' tras actualizar: {exc_rec}",
                        "SISTEMA",
                    )
        if res.get("promovida"):
            self._consola(
                f"llama-server actualizado a '{res.get('version_nueva')}' "
                f"(flags nuevos: {len(res.get('flags_nuevos') or [])}, "
                f"reafinamiento: {'recomendado' if res.get('requiere_reafinamiento') else 'no requerido'})",
                "SISTEMA",
            )
            try:
                self.comprobar_actualizaciones_sistema()
            except Exception:
                pass
        else:
            self._consola(
                f"Actualizacion de llama-server revertida (rollback={res.get('rollback_ejecutado')}): "
                f"{res.get('motivo_rollback')}",
                "ERROR",
            )
        return res

    def _hidratar_modelos_locales_en_catalogo(self, locales: dict[str, dict[str, Any]]) -> None:
        """Rehidrata en CatalogoModelos.MODELOS los modelos remotos/personalizados presentes en disco/SQLite."""
        from guarida_manager.downloader.models import DefinicionModeloCatalogo

        for mid, loc in locales.items():
            if mid in CatalogoModelos.MODELOS:
                continue
            repo_hf = str(loc.get("repo_hf") or "local").strip()
            ruta_local = str(loc.get("ruta_local") or "").strip()
            filename = str(loc.get("filename") or (Path(ruta_local).name if ruta_local else mid)).strip()
            tam_mb = float(loc.get("tamano_mb") or 0.0)
            tam_gb = round(tam_mb / 1024.0, 2) if tam_mb > 0 else 1.0
            low = f"{mid} {repo_hf} {filename}".lower()
            es_uncensored = any(k in low for k in ("uncensored", "abliterated", "heretic", "dolphin"))
            if self._es_modelo_embedding(mid):
                cat = "embedding"
            elif es_uncensored:
                cat = "uncensored"
            elif "coder" in low:
                cat = "coder"
            else:
                cat = "chat"
            cuant = "Q4_K_M"
            for q_tok in ("Q8_0", "Q6_K", "Q5_K_M", "Q5_K_S", "Q4_K_M", "Q4_K_S", "Q3_K_M", "Q2_K"):
                if q_tok.lower() in low:
                    cuant = q_tok
                    break
            nombre_base = repo_hf.split("/")[-1] if "/" in repo_hf else filename.rsplit(".", 1)[0]
            CatalogoModelos.MODELOS[mid] = DefinicionModeloCatalogo(
                id=mid,
                nombre_legible=f"{nombre_base} ({cuant})",
                categoria=cat,
                cuantizacion=cuant,
                idiomas_destacados="multilingüe",
                repo_hf=repo_hf,
                filename=filename,
                tamano_gb=tam_gb,
                ram_minima_gb=round(tam_gb + 1.5, 2),
                ram_recomendada_gb=round(tam_gb + 3.0, 2),
                licencia="Desconocida",
                training_summary_url=None,
                copyright_compliant=True,
                es_sin_censura=es_uncensored,
                descripcion=f"Modelo local importado ({repo_hf}).",
                formato="safetensors" if filename.lower().endswith(".safetensors") else "gguf",
            )

    def listar_catalogo_modelos(self) -> list[dict[str, Any]]:
        """Lista todos los modelos del catálogo con evaluación hardware, cumplimiento legal y afinamiento."""
        if self._catalogo_cache is not None:
            return self._catalogo_cache
        from guarida_manager.tuning.scoring import EvaluadorScoring
        hw = self._obtener_hw()
        loc_cfg = self.obtener_config_idioma_normativa()
        region_str = loc_cfg["region_normativa"]
        locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(self.cache)}
        self._hidratar_modelos_locales_en_catalogo(locales)
        with self.cache.sesion() as conn:
            filas_reg = conn.execute(
                "SELECT id, repo_hf, filename, estado, motivo_descarte FROM modelos;"
            ).fetchall()
        estados_reg = {r["id"]: dict(r) for r in filas_reg}
        descartados_remotos = {
            mid: reg
            for mid, reg in estados_reg.items()
            if mid not in locales
            and (
                str(reg.get("estado") or "").lower() in ("descartado", "archivado", "archivado_sin_archivo")
                or bool(str(reg.get("motivo_descarte") or "").strip())
            )
        }
        if descartados_remotos:
            self._hidratar_modelos_locales_en_catalogo(descartados_remotos)
        catalogo = []
        for mod in list(CatalogoModelos.MODELOS.values()):
            ev = ComparadorModelosHardware.evaluar_modelo_completo(
                mod.id, mod.tamano_gb, hw, self.cache
            )
            viable_hw, motivo_inviable = ComparadorModelosHardware.evaluar_viabilidad_hardware(
                mod.tamano_gb, hw
            )
            opt = self.cache.obtener_configuracion_optima(mod.id, hw.hash_hardware)
            loc = locales.get(mod.id)
            reg_m = estados_reg.get(mod.id) or {}
            es_descartado = (
                loc is None
                and (
                    str(reg_m.get("estado") or "").lower() in ("descartado", "archivado", "archivado_sin_archivo")
                    or bool(str(reg_m.get("motivo_descarte") or "").strip())
                )
            )
            cump = self._evaluar_cumplimiento_modelo(mod, region_str)
            desglose_opt = (
                json.loads(opt["precision_desglose_json"])
                if opt and opt.get("precision_desglose_json")
                else None
            )
            perfil_cap = (
                EvaluadorScoring.construir_perfil_capacidades(
                    desglose_opt,
                    score_general=opt.get("score_general"),
                    tok_s=opt.get("tok_s_medido"),
                    ttft_ms=(desglose_opt or {}).get("ttft_p50_ms"),
                )
                if opt
                else None
            )
            extra_args_opt = None
            if opt and opt.get("extra_args_json"):
                try:
                    extra_args_opt = json.loads(opt["extra_args_json"])
                except Exception:
                    extra_args_opt = None
            with self._lock_calibracion:
                hist_mod = [
                    dict(h)
                    for h in reversed(self._calibracion_historial)
                    if h.get("modelo_id") == mod.id
                ][:10]
            esp_res = self._obtener_resumen_especialidades_modelo(mod.id)
            score_gen_opt = opt.get("score_general") if opt else None
            score_gen_base = score_gen_opt
            pilares_globales = None
            if opt and mod.categoria != "embedding":
                try:
                    from guarida_manager.comun.metricas import calcular_pilares_globales

                    pilares_globales = calcular_pilares_globales(
                        desglose_precision=desglose_opt,
                        especialidades_scores=(esp_res or {}).get("especialidades_scores"),
                        tok_s_medido=opt.get("tok_s_medido"),
                    )
                    n_pil = sum(
                        1
                        for k in ("fiabilidad_obediencia", "estructura_decision", "viabilidad_operativa")
                        if pilares_globales.get(k) is not None
                    )
                    if n_pil >= 2 and pilares_globales.get("score_3pilares") is not None:
                        score_gen_opt = pilares_globales["score_3pilares"]
                except Exception as exc_pil:
                    logger.debug(f"No se pudieron calcular pilares globales para '{mod.id}': {exc_pil}")
                    pilares_globales = None
            catalogo.append(
                {
                    "id": mod.id,
                    "nombre_legible": mod.nombre_legible,
                    "categoria": mod.categoria,
                    "cuantizacion": mod.cuantizacion,
                    "formato": getattr(mod, "formato", "gguf"),
                    "tamano_gb": mod.tamano_gb,
                    "idiomas_destacados": mod.idiomas_destacados,
                    "es_sin_censura": bool(mod.es_sin_censura),
                    "cumplimiento": cump,
                    "descripcion": mod.descripcion,
                    "en_disco": loc is not None,
                    "descartado": es_descartado,
                    "motivo_descarte": str(reg_m.get("motivo_descarte") or ""),
                    "ruta_local": loc.get("ruta_local", "") if loc else "",
                    "tamano_mb": loc.get("tamano_mb") if loc else None,
                    "tok_s_estimado": ev.tok_s_estimado,
                    "es_medido_real": ev.es_medido_real,
                    "clasificacion_chat": ev.clasificacion_chat,
                    "clasificacion_coding": ev.clasificacion_coding,
                    "estrategia_vram": ev.estrategia_vram,
                    "vram_requerida_4k_gb": ev.vram_requerida_4k_gb,
                    "viable_hardware": bool(viable_hw),
                    "motivo_inviable": motivo_inviable,
                    "perfil_capacidades": perfil_cap,
                    "cam_ficha": self.cache.obtener_preferencia(
                        f"cam_ficha_{mod.id}_{hw.hash_hardware}", None
                    ),
                    "especialidades_resumen": esp_res,
                    "pilares_globales": pilares_globales,
                    "afinamiento_historial": hist_mod,
                    "afinamiento": (
                        {
                            "n_gpu_layers": opt.get("n_gpu_layers", 0),
                            "ctx_size": opt.get("ctx_size", 4096),
                            "batch_size": opt.get("batch_size", 512),
                            "ubatch_size": opt.get("ubatch_size"),
                            "kv_cache_tipo": opt.get("kv_cache_tipo", "f16"),
                            "flash_attn": opt.get("flash_attn"),
                            "extra_args": extra_args_opt,
                            "tok_s_medido": opt.get("tok_s_medido", 0.0),
                            "gtt_pico_mb": opt.get("gtt_pico_mb"),
                            "threads": opt.get("threads"),
                            "fecha_afinamiento": opt.get("fecha_afinamiento"),
                            "nota": opt.get("motivo_descarte_o_nota"),
                            "precision_pct": opt.get("precision_pct"),
                            "score_general": score_gen_opt,
                            "score_general_base": score_gen_base,
                            "precision_desglose": desglose_opt,
                        }
                        if opt
                        else None
                    ),
                }
            )
        self._catalogo_cache = catalogo
        return catalogo

    def seleccionar_mejor_modelo_tarea(self, tarea: str = "general") -> dict[str, Any]:
        """Selecciona el mejor modelo local disponible segun su perfil de capacidades para la tarea."""
        from guarida_manager.tuning.scoring import EvaluadorScoring

        catalogo = self.listar_catalogo_modelos()
        locales_gen = [m for m in catalogo if m.get("en_disco") and m.get("categoria") != "embedding"]
        elegido = EvaluadorScoring.seleccionar_modelo_por_tarea(locales_gen, tarea=tarea)
        return {
            "tarea": str(tarea or "general").strip().lower(),
            "modelo_recomendado": elegido,
            "total_evaluados": len(locales_gen),
        }

    def redetectar_hardware(self) -> dict[str, Any]:
        """Fuerza una nueva detección completa de CPU, RAM, GPU/GTT y disco."""
        self._consola("Redetectando hardware local (CPU, RAM, GPU/GTT)...", "HARDWARE")
        self._hw_info = None
        self._invalidar_caches_modelos()
        est = self.obtener_estado_sistema()
        hw = est.get("hardware") or {}
        self._consola(
            f"Hardware detectado: {hw.get('nombre_gpu_principal', 'CPU')} · "
            f"{hw.get('ram_total_gb', 0):.1f} GB RAM · {hw.get('gtt_disponible_gb', 0):.1f} GB VRAM/GTT",
            "HARDWARE",
        )
        return est

    def obtener_config_idioma_normativa(self) -> dict[str, Any]:
        """Devuelve el idioma activo, región normativa aplicable (EU AI Act / Global) y opciones."""
        raw_lang = str(self.cache.obtener_preferencia("idioma_ui", "es") or "es").lower()
        idioma = raw_lang if raw_lang in IDIOMAS_SOPORTADOS else "es"
        info_lang = IDIOMAS_SOPORTADOS[idioma]

        raw_reg = self.cache.obtener_preferencia("region_normativa", None)
        region_str = str(raw_reg or info_lang["region_defecto"]).upper()
        if region_str not in ("ES_EU", "UK", "GLOBAL"):
            region_str = info_lang["region_defecto"]

        if region_str == "ES_EU":
            normativa_desc = "Reglamento (UE) 2024/1689 (EU AI Act) + Directiva Copyright (UE) 2019/790"
        elif region_str == "UK":
            normativa_desc = "Marco de Regulación IA de Reino Unido (DSIT) + UK GDPR"
        else:
            normativa_desc = "Estándar EE.UU. / Internacional (NIST AI RMF · sin restricciones territoriales UE)"
        return {
            "idioma": idioma,
            "nombre_idioma": info_lang["nombre"],
            "prompt_idioma": info_lang["prompt_idioma"],
            "tokens_lang": list(info_lang["tokens_lang"]),
            "region_normativa": region_str,
            "normativa_descripcion": normativa_desc,
            "idiomas_disponibles": [
                {"id": k, "nombre": v["nombre"], "region_defecto": v["region_defecto"]}
                for k, v in IDIOMAS_SOPORTADOS.items()
            ],
        }

    def guardar_config_idioma_normativa(
        self,
        idioma: Optional[str] = None,
        region_normativa: Optional[str] = None,
    ) -> dict[str, Any]:
        """Actualiza idioma de interfaz/LLM y normativa legal aplicable."""
        if idioma is not None:
            lang = str(idioma).strip().lower()
            if lang not in IDIOMAS_SOPORTADOS:
                raise ValueError(f"Idioma no soportado: '{idioma}'.")
            self.cache.guardar_preferencia("idioma_ui", lang)
            if region_normativa is None:
                self.cache.guardar_preferencia(
                    "region_normativa", IDIOMAS_SOPORTADOS[lang]["region_defecto"]
                )
        if region_normativa is not None:
            reg = str(region_normativa).strip().upper()
            if reg not in ("ES_EU", "UK", "GLOBAL"):
                raise ValueError("Región normativa inválida; usa 'ES_EU', 'UK' o 'GLOBAL'.")
            self.cache.guardar_preferencia("region_normativa", reg)

        self._invalidar_caches_modelos()
        cfg = self.obtener_config_idioma_normativa()
        self._consola(
            f"Idioma actualizado a '{cfg['nombre_idioma']}' · Normativa: {cfg['region_normativa']}",
            "CONFIG",
        )
        return cfg

    @staticmethod
    def _evaluar_cumplimiento_modelo(mod: Any, region_str: str) -> dict[str, Any]:
        if region_str == "GLOBAL":
            region_enum = RegionNormativa.GLOBAL
        elif region_str == "UK":
            region_enum = RegionNormativa.UK
        else:
            region_enum = RegionNormativa.ES_EU
        ev = GestorCumplimientoNormativo.evaluar_modelo(
            modelo_id=mod.id,
            licencia=mod.licencia,
            training_summary_url=mod.training_summary_url,
            copyright_compliant=mod.copyright_compliant,
            es_sin_censura=mod.es_sin_censura,
            region=region_enum,
        )
        return {
            "estado": ev.estado.value,
            "normativa": ev.normativa_aplicable,
            "licencia": ev.licencia,
            "resumen_legal": ev.resumen_legal,
            "es_sin_censura": bool(mod.es_sin_censura),
            "region": region_enum.value,
        }

    @staticmethod
    def _es_modelo_safetensors(modelo_id: str, ruta_local: Optional[str] = None) -> bool:
        """Indica si un modelo usa pesos nativos Safetensors/PyTorch en lugar de GGUF."""
        if "safetensors" in str(modelo_id or "").lower():
            return True
        if ruta_local:
            p = Path(ruta_local)
            if p.suffix.lower() in (".safetensors", ".bin", ".pt") or p.is_dir():
                return True
        return False

    def ejecutar_barrido_real_modelo(
        self,
        modelo_id: str,
        perfil: str = "rapido",
        en_segundo_plano: bool = False,
    ) -> dict[str, Any]:
        """Ejecuta un barrido empirico real con BuscadorAfinamientoEtapas sobre llama.cpp."""
        target_id = str(modelo_id or "").strip()
        if not target_id:
            raise ValueError("Se requiere 'modelo_id' para el barrido hardware.")
        locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(self.cache)}
        mod_loc = locales.get(target_id)
        if not mod_loc:
            raise ValueError(f"El modelo '{target_id}' no está descargado en disco.")
        if self._es_modelo_safetensors(target_id, mod_loc.get("ruta_local")):
            raise ValueError(
                f"El modelo '{target_id}' usa formato Safetensors nativo (PyTorch) y no requiere barrido llama.cpp; ejecuta 'Tests Precisión' y 'Calibrar CAM'."
            )

        mod_def = CatalogoModelos.obtener_modelo(target_id)
        nombre_mod = f"Barrido · {mod_def.nombre_legible if mod_def else target_id}"

        def _ejecutar_barrido() -> dict[str, Any]:
            t_inicio_barrido = time.monotonic()
            try:
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=1,
                    total_pasos=6,
                    paso_texto="Etapa 0/5: Descubriendo capacidades de llama-server...",
                )
                from guarida_manager.tuning.buscador import BuscadorAfinamientoEtapas
                from guarida_manager.tuning.capacidades import DescubridorCapacidades
                from guarida_manager.tuning.perfiles import GestorPerfilesTuning
                from guarida_manager.tuning.scoring import EvaluadorScoring

                binario = GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
                if not binario:
                    raise RuntimeError("No se encontró 'llama-server'. Descárgalo en Fase 3.")

                if self.gestor_server.esta_activo():
                    self.gestor_server.detener_servidor()

                def _on_sweep_prog(linea: str, pct: float) -> None:
                    pct_val = float(pct or 0.0)
                    pct_norm = pct_val if pct_val <= 1.0 else (pct_val / 100.0)
                    pct_norm = max(0.0, min(1.0, pct_norm))
                    paso_est = max(1, min(6, int(pct_norm * 5) + 1))
                    self._actualizar_progreso_calibracion(
                        modelo_id=target_id,
                        nombre=nombre_mod,
                        estado="probando",
                        paso=paso_est,
                        total_pasos=6,
                        paso_texto=str(linea or "Probando configuración..."),
                    )

                caps = DescubridorCapacidades.descubrir(Path(binario), gestor_cache=self.cache)
                perfil_obj = GestorPerfilesTuning.obtener_perfil_barrido(perfil)
                buscador = BuscadorAfinamientoEtapas(
                    modelo_path=Path(mod_loc["ruta_local"]),
                    modelo_id=target_id,
                    capacidades=caps,
                    perfil_barrido=perfil_obj,
                    gestor_cache=self.cache,
                    callback_progreso=_on_sweep_prog,
                )
                self._consola(f"[{target_id}] Iniciando barrido empírico real llama.cpp (perfil='{perfil}')...", "TUNING")
                res_opt = buscador.ejecutar_barrido_completo()
                self._invalidar_caches_modelos()
                if res_opt is None:
                    detalle_err = getattr(buscador, "ultimo_error_resumen", None) or (
                        buscador.baseline_resultado.error_resumen
                        if getattr(buscador, "baseline_resultado", None) is not None
                        else None
                    )
                    if detalle_err:
                        raise RuntimeError(
                            f"No se encontró ninguna configuración válida en el barrido para '{target_id}': {detalle_err}"
                        )
                    raise RuntimeError(f"No se encontró ninguna configuración válida en el barrido para '{target_id}'.")

                args_opt = dict(res_opt.args or {})
                ngl = int(args_opt.get("n_gpu_layers") or 0)
                ctx = int(args_opt.get("ctx_size") or 2048)
                kv = str(args_opt.get("kv_cache_tipo") or args_opt.get("cache_type_k") or "f16")
                batch = int(args_opt.get("batch_size") or 512)
                fa = args_opt.get("flash_attn")
                flags_extra = list(args_opt.get("flags_extra") or [])
                metricas_opt = EvaluadorScoring.extraer_metricas_resumen(res_opt.ejecuciones_crudo or [])
                tok_s = float(metricas_opt.get("tg_mediana") or 0.0)
                self._registrar_metrica_global_modelo(
                    target_id,
                    barrido={
                        "n_gpu_layers": ngl,
                        "ctx_size": ctx,
                        "kv_cache_tipo": kv,
                        "batch_size": batch,
                        "flash_attn": fa,
                        "flags_extra": flags_extra,
                        "tok_s_medido": tok_s,
                    },
                )
                self._consola(
                    f"[{target_id}] Barrido real completado: ngl={ngl}, ctx={ctx}, KV={kv}, {tok_s:.1f} tok/s.",
                    "TUNING",
                )
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="ok",
                    paso=6,
                    total_pasos=6,
                    paso_texto=f"Barrido listo: ngl={ngl}, ctx={ctx}, KV={kv}, {tok_s:.1f} tok/s",
                    tg_mediana=tok_s,
                )
                self._registrar_tiempo_proceso(target_id, "barrido", t_inicio_barrido, exito=True)
                return {
                    "ok": True,
                    "modelo_id": target_id,
                    "n_gpu_layers": ngl,
                    "ctx_size": ctx,
                    "kv_cache_tipo": kv,
                    "tok_s_medido": tok_s,
                }
            except Exception as exc:
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="error",
                    paso=1,
                    total_pasos=6,
                    paso_texto="Error en barrido llama.cpp",
                    error=str(exc),
                )
                self._consola(f"[{target_id}] Error en barrido llama.cpp: {exc}", "ERROR")
                if not en_segundo_plano:
                    raise
                return {"ok": False, "error": str(exc)}

        if en_segundo_plano:
            self._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="en_cola",
                paso=0,
                total_pasos=6,
                paso_texto="En cola para barrido empírico llama.cpp...",
            )
            threading.Thread(target=_ejecutar_barrido, daemon=True).start()
            return {"ok": True, "en_cola": True, "modelo_id": target_id}

        return _ejecutar_barrido()

    def afinar_modelos(self, modelo_id: Optional[str] = None) -> list[dict[str, Any]]:
        """Auto-afina un modelo concreto o todos los modelos presentes en disco."""
        if modelo_id:
            self._consola(f"Auto-afinando parámetros hardware para '{modelo_id}'...", "TESTS")
            locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(self.cache)}
            ruta_loc = Path(locales[modelo_id]["ruta_local"]) if modelo_id in locales else None
            reg = menu_actions.afinar_modelo_automatico(
                self.cache, modelo_id, ruta_local=ruta_loc, forzar=True
            )
            self._invalidar_caches_modelos()
            self._consola(f"Afinamiento completado para '{modelo_id}'.", "TESTS")
            return [asdict(reg)]
        self._consola("Auto-afinando parámetros hardware de todos los modelos en disco...", "TESTS")
        regs = menu_actions.afinar_todos_automatico(self.cache, forzar=True)
        self._invalidar_caches_modelos()
        self._consola(f"Afinamiento completado ({len(regs)} modelo(s)).", "TESTS")
        return [asdict(r) for r in regs]

    @staticmethod
    def _traducir_error_modelo(exc: Exception) -> str:
        """Convierte errores técnicos de llama-server/GGUF en mensajes claros."""
        raw = str(exc)
        low = raw.lower()
        if "corrupted or incomplete" in low or "not within the file bounds" in low:
            return "Archivo .gguf incompleto o dañado; descárgalo de nuevo en la Fase 3."
        if "unknown model architecture" in low:
            import re
            m_arch = re.search(r"unknown model architecture:\s*['\"]?([a-zA-Z0-9_\-\.]+)", raw, re.IGNORECASE)
            arch = m_arch.group(1) if m_arch else "nueva"
            return (
                f"Tu versión actual de llama-server no soporta la arquitectura '{arch}'. "
                "Abre el búnker y actualiza llama-server en Fase 3, o usa pesos Safetensors."
            )
        if es_error_vulkan_device_lost(raw):
            return (
                "Error de controlador Vulkan (ErrorDeviceLost): la GPU perdió el dispositivo durante la inferencia "
                "(timeout TDR o saturación de memoria). Usa modo seguro CPU (-ngl 0 -dev none) o reduce las capas GPU."
            )
        return raw.splitlines()[0][:180] if raw else "Error desconocido en calibración."

    def _reiniciar_motor_modo_seguro_cpu(
        self,
        modelo_id: str,
        motivo: str,
        cfg: Optional[LlamaServerConfig] = None,
        ruta_log_srv: Optional[Path] = None,
        intentos_carga: int = 60,
        persistir_cache: bool = False,
    ) -> bool:
        """Reinicia llama-server en modo seguro CPU puro (-ngl 0 -dev none --no-repack -nkvo)."""
        cfg_obj = cfg or getattr(self.gestor_server, "config_activa", None)
        if cfg_obj is None:
            return False
        if hasattr(cfg_obj, "esta_en_modo_seguro_cpu") and cfg_obj.esta_en_modo_seguro_cpu():
            return False

        self._consola(
            f"{motivo}; reintentando en modo seguro CPU puro (-dev none --no-repack)...",
            "MOTOR",
        )
        self.gestor_server.detener_servidor()
        time.sleep(0.5)
        host_cfg = cfg_obj.host if isinstance(getattr(cfg_obj, "host", None), str) else "127.0.0.1"
        port_cfg = (
            cfg_obj.port
            if isinstance(getattr(cfg_obj, "port", None), int) and not isinstance(cfg_obj.port, bool)
            else 8083
        )
        port_cfg = asegurar_puerto_disponible(host_cfg, port_cfg)
        _sincronizar_puerto(cfg_obj, self.cliente, host_cfg, port_cfg)
        if hasattr(cfg_obj, "aplicar_modo_seguro_cpu"):
            cfg_obj.aplicar_modo_seguro_cpu()
        ruta_log = ruta_log_srv or (DIRECTORIO_LOGS / "llama-server.log")
        self.gestor_server.iniciar_servidor(cfg_obj, ruta_log=ruta_log)
        arranco_ok = _esperar_servidor_chat(
            self.gestor_server, self.cliente, intentos=intentos_carga
        )
        if arranco_ok and persistir_cache and modelo_id:
            try:
                from datetime import datetime, timezone
                from guarida_manager.cache import ConfiguracionOptimaRegistro

                hw = self._obtener_hw()
                self.cache.guardar_configuracion_optima(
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
            except Exception:
                pass
        return arranco_ok

    def _completar_chat_con_recuperacion_vulkan(self, **kwargs: Any) -> dict[str, Any]:
        """Ejecuta completar_chat con recuperación automática a CPU si Vulkan pierde el dispositivo."""
        try:
            return self.cliente.completar_chat(**kwargs)
        except Exception as exc:
            if (
                es_error_vulkan_device_lost(exc)
                and self._reiniciar_motor_modo_seguro_cpu(
                    self.modelo_activo_id or "",
                    motivo=f"ErrorDeviceLost en Vulkan para '{self.modelo_activo_id or 'modelo'}' durante chat",
                    persistir_cache=True,
                )
            ):
                return self.cliente.completar_chat(**kwargs)
            raise

    def _construir_resumen_config_ganadora(self, modelo_id: str) -> dict[str, Any]:
        """Construye un resumen compacto de la configuracion ganadora (hardware + CAM) para un modelo."""
        resumen: dict[str, Any] = {}
        try:
            hw = self._obtener_hw()
            opt = self.cache.obtener_configuracion_optima(modelo_id, hw.hash_hardware)
            if opt:
                resumen["hardware"] = {
                    "n_gpu_layers": opt.get("n_gpu_layers"),
                    "ctx_size": opt.get("ctx_size"),
                    "kv_cache_tipo": opt.get("kv_cache_tipo"),
                    "batch_size": opt.get("batch_size"),
                    "ubatch_size": opt.get("ubatch_size"),
                    "flash_attn": opt.get("flash_attn"),
                    "threads": opt.get("threads"),
                    "tok_s_medido": opt.get("tok_s_medido"),
                    "precision_pct": opt.get("precision_pct"),
                    "score_general": opt.get("score_general"),
                }
            cam = self.cache.obtener_preferencia(f"cam_ficha_{modelo_id}_{hw.hash_hardware}", None)
            if isinstance(cam, dict):
                perfiles = cam.get("perfiles_descubiertos") or {}
                lim = cam.get("limites_detectados") or {}
                resumen["cam"] = {
                    "punto_dulce": lim.get("punto_dulce"),
                    "limite_fiabilidad": lim.get("limite_fiabilidad"),
                    "limite_coherencia": lim.get("limite_coherencia"),
                    "mejor_sampling": cam.get("mejor_sampling"),
                    "estrategia_ganadora": (cam.get("estrategias_razonamiento") or {}).get("estrategia_ganadora"),
                    "prompt_precision": (perfiles.get("precision") or {}).get("prompt_nombre"),
                    "temps_categoria": {
                        k: (v.get("temperature") if isinstance(v, dict) else None)
                        for k, v in perfiles.items()
                    },
                }
        except Exception:
            pass
        return resumen

    def _actualizar_progreso_calibracion(
        self,
        modelo_id: str,
        nombre: str,
        estado: str,
        paso: int,
        total_pasos: int,
        paso_texto: str,
        precision_pct: Optional[float] = None,
        score_general: Optional[float] = None,
        tg_mediana: Optional[float] = None,
        error: Optional[str] = None,
        reiniciar_si_inactivo: bool = False,
    ) -> None:
        ahora = time.monotonic()
        hora_str = time.strftime("%H:%M:%S")
        historial_a_guardar: Optional[list[dict[str, Any]]] = None
        entrada_hist_pendiente: Optional[dict[str, Any]] = None

        with self._lock_calibracion:
            if reiniciar_si_inactivo:
                hay_activos = any(
                    t.get("estado") in ("probando", "en_cola")
                    for t in self._calibracion_trabajos.values()
                )
                if not hay_activos:
                    self._calibracion_trabajos.clear()
                    self._calibracion_lote_inicio_ts = ahora
                    self._calibracion_lote_inicio_hora = hora_str
                    self._calibracion_lote_pausa_base_s = MonitorTelemetriaHardware.obtener_segundos_pausa_termica()
                    self._calibracion_eventos.clear()

            if self._calibracion_lote_inicio_ts is None:
                self._calibracion_lote_inicio_ts = ahora
                self._calibracion_lote_inicio_hora = hora_str
                self._calibracion_lote_pausa_base_s = MonitorTelemetriaHardware.obtener_segundos_pausa_termica()

            auto_ctx = self._auto_contexto.get(modelo_id)
            es_subetapa_auto = bool(auto_ctx and nombre != auto_ctx.get("nombre"))
            if es_subetapa_auto and auto_ctx is not None:
                nombre = str(auto_ctx["nombre"])
                if estado == "ok":
                    estado = "probando"

            prev = self._calibracion_trabajos.get(modelo_id)
            if prev:
                orden = prev.get("orden", 0)
                iniciado_ts = prev.get("iniciado_ts")
                inicio_hora = prev.get("inicio_hora") or hora_str
                pausa_base_s = float(prev.get("pausa_termica_base_s") or 0.0)
                eventos_job = list(prev.get("eventos_job") or [])
                hist_reg = bool(prev.get("historial_registrado"))
            else:
                self._calibracion_orden += 1
                orden = self._calibracion_orden
                iniciado_ts = None
                inicio_hora = hora_str
                pausa_base_s = MonitorTelemetriaHardware.obtener_segundos_pausa_termica()
                eventos_job = []
                hist_reg = False

            if estado == "probando" and (iniciado_ts is None or (prev and prev.get("estado") == "en_cola")):
                iniciado_ts = ahora
                inicio_hora = hora_str
                pausa_base_s = MonitorTelemetriaHardware.obtener_segundos_pausa_termica()
                hist_reg = False

            dur_job: Optional[float] = None
            if estado in ("ok", "error") and iniciado_ts is not None:
                pausa_job_s = max(0.0, MonitorTelemetriaHardware.obtener_segundos_pausa_termica() - pausa_base_s)
                dur_job = round(max(1.0, (ahora - float(iniciado_ts)) - pausa_job_s), 1)
                if estado == "ok":
                    self._calibracion_duraciones_ok.append(dur_job)
                    if len(self._calibracion_duraciones_ok) > 12:
                        self._calibracion_duraciones_ok = self._calibracion_duraciones_ok[-12:]

            if paso_texto:
                ultimo = self._calibracion_eventos[-1] if self._calibracion_eventos else ""
                linea_ev = f"[{hora_str}] {paso_texto}"
                if not ultimo.endswith(paso_texto):
                    self._calibracion_eventos.append(linea_ev)
                if not eventos_job or not eventos_job[-1].endswith(paso_texto):
                    eventos_job.append(linea_ev)
                    if len(eventos_job) > 40:
                        eventos_job = eventos_job[-40:]

            etapa_actual = int(auto_ctx["etapa_actual"]) if auto_ctx else None
            total_etapas = int(auto_ctx["total_etapas"]) if auto_ctx else None
            etapa_nombre = str(auto_ctx.get("etapa_nombre") or "") if auto_ctx else None

            if estado == "ok":
                pct = 100.0
            elif auto_ctx and total_etapas and total_etapas > 1 and etapa_actual:
                sub_frac = min(1.0, max(0.0, paso / max(1, total_pasos)))
                pct = round(min(99.5, ((etapa_actual - 1 + sub_frac) / total_etapas) * 100.0), 1)
            else:
                pct = round((paso / max(1, total_pasos)) * 100.0, 1)
            es_nuevo_terminal = estado in ("ok", "error") and (
                not hist_reg
                or (prev and (prev.get("estado") != estado or prev.get("nombre") != (nombre or modelo_id)))
            )
            if es_nuevo_terminal:
                hist_reg = True
                nom_low = str(nombre or modelo_id).lower()
                tipo_proc = (
                    "auto_3_en_1"
                    if "auto 3-en-1" in nom_low
                    else ("barrido" if ("barrido" in nom_low or "sweep" in nom_low) else ("cam" if "cam" in nom_low else "precision"))
                )
                entrada_hist_pendiente = {
                    "id": f"{modelo_id}_{int(time.time())}",
                    "modelo_id": modelo_id,
                    "nombre": nombre or modelo_id,
                    "tipo_proceso": tipo_proc,
                    "estado": estado,
                    "fecha_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "inicio_hora": inicio_hora,
                    "fin_hora": hora_str,
                    "duracion_s": dur_job,
                    "pasos_totales": int(total_pasos),
                    "paso_texto": paso_texto,
                    "precision_pct": precision_pct,
                    "score_general": score_general,
                    "tg_mediana": tg_mediana,
                    "error": error,
                    "eventos": list(eventos_job),
                    "configuracion_ganadora": {},
                }

            self._calibracion_trabajos[modelo_id] = {
                "modelo_id": modelo_id,
                "nombre": nombre or modelo_id,
                "estado": estado,
                "paso": int(paso),
                "total_pasos": int(total_pasos),
                "etapa_actual": etapa_actual,
                "total_etapas": total_etapas,
                "etapa_nombre": etapa_nombre,
                "pct": pct,
                "paso_texto": paso_texto,
                "precision_pct": precision_pct,
                "score_general": score_general,
                "tg_mediana": tg_mediana,
                "error": error,
                "orden": orden,
                "iniciado_ts": iniciado_ts,
                "inicio_hora": inicio_hora,
                "pausa_termica_base_s": pausa_base_s,
                "eventos_job": eventos_job,
                "historial_registrado": hist_reg,
            }

        if entrada_hist_pendiente is not None:
            entrada_hist_pendiente["configuracion_ganadora"] = self._construir_resumen_config_ganadora(modelo_id)
            with self._lock_calibracion:
                self._calibracion_historial.append(entrada_hist_pendiente)
                if len(self._calibracion_historial) > 30:
                    self._calibracion_historial = self._calibracion_historial[-30:]
                historial_a_guardar = list(self._calibracion_historial)
            if historial_a_guardar is not None:
                try:
                    self.cache.guardar_preferencia("calibracion_historial_cola", historial_a_guardar)
                except Exception:
                    pass

    def obtener_progreso_calibracion(self) -> dict[str, Any]:
        """Devuelve el progreso en vivo de los tests de precisión en Fase 4 y su tiempo restante."""
        ahora = time.monotonic()
        with self._lock_calibracion:
            crudos = sorted(
                (dict(v) for v in self._calibracion_trabajos.values()),
                key=lambda x: x.get("orden", 0),
            )
            lote_inicio = self._calibracion_lote_inicio_ts
            lote_inicio_hora = self._calibracion_lote_inicio_hora
            lote_pausa_base_s = float(self._calibracion_lote_pausa_base_s or 0.0)
            dur_ok = list(self._calibracion_duraciones_ok)
            eventos_cal = list(self._calibracion_eventos)
            historial_cal = list(reversed(self._calibracion_historial))[:20]

        trabajos = [
            {
                "modelo_id": t["modelo_id"],
                "nombre": t.get("nombre") or t["modelo_id"],
                "estado": t["estado"],
                "paso": t["paso"],
                "total_pasos": t["total_pasos"],
                "etapa_actual": t.get("etapa_actual"),
                "total_etapas": t.get("total_etapas"),
                "etapa_nombre": t.get("etapa_nombre"),
                "pct": t["pct"],
                "paso_texto": t["paso_texto"],
                "precision_pct": t.get("precision_pct"),
                "score_general": t.get("score_general"),
                "tg_mediana": t.get("tg_mediana"),
                "error": t.get("error"),
            }
            for t in crudos
        ]
        activa = any(t["estado"] in ("probando", "en_cola") for t in trabajos)
        actual_raw = next((t for t in crudos if t["estado"] == "probando"), None)
        if actual_raw is None:
            actual_raw = next((t for t in crudos if t["estado"] == "en_cola"), None)

        en_cola = sum(1 for t in trabajos if t["estado"] == "en_cola")
        pendientes = sum(1 for t in trabajos if t["estado"] in ("probando", "en_cola"))
        completados = sum(1 for t in trabajos if t["estado"] == "ok")
        errores = sum(1 for t in trabajos if t["estado"] == "error")
        total_modelos = len(trabajos)

        pasos_totales = 0.0
        pasos_hechos = 0.0
        for t, t_raw in zip(trabajos, crudos):
            tot_et = int(t.get("total_etapas") or 0)
            if tot_et > 1:
                pasos_totales += float(tot_et)
                if t["estado"] in ("ok", "error"):
                    pasos_hechos += float(tot_et)
                elif t["estado"] == "probando":
                    et_act = max(1, int(t.get("etapa_actual") or 1))
                    tot_sub = max(1, int(t["total_pasos"]))
                    sub_base = max(0.0, float(t["paso"] - 1)) / tot_sub
                    ini_t = t_raw.get("iniciado_ts")
                    elapsed_t = max(0.0, ahora - float(ini_t)) if ini_t else 0.0
                    frac_intra = min(0.85 / tot_sub, (elapsed_t / 600.0) * (1.0 / tot_sub)) if elapsed_t >= 1.0 else 0.0
                    pasos_hechos += min(float(tot_et) - 0.05, float(et_act - 1) + sub_base + frac_intra)
            else:
                tot_t = max(1, t["total_pasos"])
                pasos_totales += float(tot_t)
                if t["estado"] in ("ok", "error"):
                    pasos_hechos += float(tot_t)
                elif t["estado"] == "probando":
                    hechos_base = max(0, t["paso"] - 1)
                    ini_t = t_raw.get("iniciado_ts")
                    elapsed_t = max(0.0, ahora - float(ini_t)) if ini_t else 0.0
                    dur_paso_est = (sum(dur_ok) / len(dur_ok) / tot_t) if dur_ok else (180.0 if "Auto" in t["nombre"] else 90.0)
                    frac_intra = min(0.85, elapsed_t / max(30.0, dur_paso_est)) if elapsed_t >= 1.0 else 0.0
                    pasos_hechos += min(float(tot_t) - 0.05, hechos_base + frac_intra)
        pct_global = round(min(100.0, (pasos_hechos / pasos_totales) * 100.0), 1) if pasos_totales > 0 else 0.0

        def _estimacion_base_trabajo(trab: Optional[dict[str, Any]]) -> float:
            nom_t = str((trab or {}).get("nombre") or "").lower()
            mid_t = str((trab or {}).get("modelo_id") or "")
            tipo_p = "auto_3_en_1" if "auto 3-en-1" in nom_t else ("barrido" if ("barrido" in nom_t or "sweep" in nom_t) else ("cam" if "cam" in nom_t else "precision"))
            try:
                hw_t = self._obtener_hw()
                mod_def = CatalogoModelos.obtener_modelo(mid_t) if mid_t else None
                tam_gb = float(mod_def.tamano_gb) if mod_def else 0.0
                est_hist = self.cache.estimar_duracion_calibracion(
                    tipo_proceso=tipo_p,
                    hash_hardware=hw_t.hash_hardware,
                    modelo_id=mid_t,
                    tamano_gb=tam_gb,
                )
                if est_hist is not None and est_hist > 0:
                    return float(est_hist)
            except Exception:
                pass
            if dur_ok:
                return sum(dur_ok) / len(dur_ok)
            if "auto 3-en-1" in nom_t:
                return 900.0
            if "barrido" in nom_t or "sweep" in nom_t:
                return 600.0
            return 120.0

        estado_pausa = MonitorTelemetriaHardware.pausa_termica_en_curso()
        pausa_total_ahora = MonitorTelemetriaHardware.obtener_segundos_pausa_termica()
        lote_pausa_s = round(max(0.0, pausa_total_ahora - lote_pausa_base_s), 1) if lote_inicio else 0.0

        dur_media_modelo = _estimacion_base_trabajo(actual_raw)
        eta_actual_s: Optional[float] = None
        if actual_raw and actual_raw["estado"] == "probando":
            ini = actual_raw.get("iniciado_ts")
            pausa_job_base = float(actual_raw.get("pausa_termica_base_s") or 0.0)
            pausa_job_s = max(0.0, pausa_total_ahora - pausa_job_base)
            tot_et = int(actual_raw.get("total_etapas") or 0)
            paso_act = max(1, int(actual_raw.get("paso") or 1))
            tot_p = max(1, int(actual_raw.get("total_pasos") or 4))
            elapsed_act = max(0.0, (ahora - float(ini)) - pausa_job_s) if ini else 0.0
            if tot_et > 1:
                pct_act = max(0.0, min(99.5, float(actual_raw.get("pct") or 0.0)))
                if pct_act >= 5.0 and elapsed_act >= 5.0:
                    est_total_auto = elapsed_act / (pct_act / 100.0)
                    eta_actual_s = round(max(15.0, est_total_auto - elapsed_act), 1)
                else:
                    eta_actual_s = round(max(30.0, dur_media_modelo - elapsed_act), 1)
            elif paso_act > 1 and elapsed_act >= 1.0:
                sec_por_paso = elapsed_act / (paso_act - 1)
                eta_actual_s = round(max(5.0, (tot_p - (paso_act - 1)) * sec_por_paso), 1)
            elif elapsed_act >= dur_media_modelo * 0.85:
                # Si la etapa 1 supera la estimación inicial, extrapolamos por pasos restantes
                eta_actual_s = round(max(30.0, elapsed_act * max(1, tot_p - 1)), 1)
            else:
                eta_actual_s = round(max(15.0, dur_media_modelo - elapsed_act), 1)
        elif actual_raw:
            eta_actual_s = round(dur_media_modelo, 1)

        if not activa:
            eta_total_s: Optional[float] = 0.0 if trabajos else None
        else:
            eta_total_s = round((eta_actual_s or dur_media_modelo) + (en_cola * dur_media_modelo), 1)

        actual_pub = next((t for t in trabajos if t["modelo_id"] == actual_raw["modelo_id"]), None) if actual_raw else None
        transcurrido_s = round(max(0.0, (ahora - float(lote_inicio)) - lote_pausa_s), 1) if lote_inicio else 0.0
        hora_fin_est = (
            time.strftime("%H:%M:%S", time.localtime(time.time() + float(eta_total_s)))
            if activa and eta_total_s is not None
            else None
        )
        if activa and (self._tel_progreso_cache is None or (ahora - self._tel_progreso_cache_ts) >= 2.0):
            try:
                tel_obj = MonitorTelemetriaHardware.capturar_metricas()
                self._tel_progreso_cache = asdict(tel_obj)
                self._tel_progreso_cache_ts = ahora
            except Exception:
                pass

        return {
            "activa": activa,
            "trabajos": trabajos,
            "eventos": eventos_cal,
            "historial": historial_cal,
            "telemetria": self._tel_progreso_cache if activa else None,
            "resumen": {
                "actual": actual_pub,
                "en_cola": en_cola,
                "pendientes": pendientes,
                "completados": completados,
                "errores": errores,
                "total_modelos": total_modelos,
                "pct_global": pct_global,
                "eta_actual_s": eta_actual_s,
                "eta_total_s": eta_total_s,
                "transcurrido_s": transcurrido_s,
                "pausa_termica_activa": bool(estado_pausa.get("activa")),
                "pausa_termica_s": lote_pausa_s,
                "pausa_termica_temp_c": estado_pausa.get("temperatura_c"),
                "inicio_hora": lote_inicio_hora,
                "hora_fin_est": hora_fin_est,
            },
        }

    def _registrar_tiempo_proceso(
        self,
        modelo_id: str,
        tipo_proceso: str,
        t_inicio: float,
        exito: bool = True,
    ) -> None:
        """Persiste en SQLite la duracion real de una etapa o Auto 3-en-1."""
        try:
            dur = max(0.1, time.monotonic() - float(t_inicio))
            hw = self._obtener_hw()
            mod_def = CatalogoModelos.obtener_modelo(modelo_id)
            tam_gb = float(mod_def.tamano_gb) if mod_def else 0.0
            self.cache.registrar_tiempo_calibracion(
                modelo_id=modelo_id,
                hash_hardware=hw.hash_hardware,
                tipo_proceso=tipo_proceso,
                duracion_s=dur,
                tamano_gb=tam_gb,
                exito=exito,
            )
        except Exception:
            pass

    def obtener_hito_ia_secuencial(self, avanzar: bool = True) -> dict[str, Any]:
        """Devuelve el siguiente hito de la IA en espanol (si idioma=='es*') o ingles."""
        try:
            loc = self.obtener_config_idioma_normativa()
            idioma = str(loc.get("idioma") or "es")
        except Exception:
            idioma = "es"
        return self.cache.obtener_siguiente_hito_ia(idioma=idioma, avanzar=avanzar)

    def calibrar_adaptativo_cam(
        self,
        modelo_id: Optional[str] = None,
        modo: str = "rapido",
        en_segundo_plano: bool = False,
    ) -> dict[str, Any]:
        """Ejecuta Calibracion Adaptativa de Modelos (CAM, ADR-030) y persiste la ficha por hardware."""
        target_id = str(modelo_id or self.modelo_activo_id or "").strip()
        if not target_id:
            raise ValueError("No hay ningún modelo activo para calibrar con CAM.")

        mod_def = CatalogoModelos.obtener_modelo(target_id)
        nombre_mod = f"CAM · {mod_def.nombre_legible if mod_def else target_id}"

        def _ejecutar() -> dict[str, Any]:
            with self._lock_ejecucion_calibracion:
                return _ejecutar_interno()

        def _ejecutar_interno() -> dict[str, Any]:
            t_inicio_cam = time.monotonic()
            try:
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=1,
                    total_pasos=7,
                    paso_texto="Iniciando motor y reconocimiento CAM...",
                )
                if self.modelo_activo_id != target_id or not self.cliente.esta_disponible():
                    self.iniciar_motor(target_id)

                from guarida_manager.calibracion import CalibradorAdaptativoCAM

                hw = self._obtener_hw()
                ver_llama = ""
                for h in GestorHerramientasBunker.verificar_todas_herramientas():
                    if h.id == "llama-server":
                        ver_llama = str(h.version or "")
                        break

                self._consola(f"[{target_id}] Iniciando Calibración Adaptativa CAM (modo='{modo}')...", "TESTS")

                def _on_prog(msg_fase: str, paso_num: int, total_pasos: int) -> None:
                    self._actualizar_progreso_calibracion(
                        modelo_id=target_id,
                        nombre=nombre_mod,
                        estado="probando",
                        paso=paso_num,
                        total_pasos=total_pasos,
                        paso_texto=msg_fase,
                    )

                cal = CalibradorAdaptativoCAM(cliente=self.cliente)
                ficha = cal.ejecutar_calibracion(
                    modelo_id=target_id,
                    modo=modo,
                    hash_hardware=hw.hash_hardware,
                    version_backend=ver_llama,
                    callback_progreso=_on_prog,
                )
                self.cache.guardar_preferencia(f"cam_ficha_{target_id}_{hw.hash_hardware}", ficha)
                self._catalogo_cache = None
                self._registrar_metrica_global_modelo(target_id, cam=ficha)

                perfiles = ficha.get("perfiles_descubiertos") or {}
                lim = ficha.get("limites_detectados") or {}
                hold_pct = (ficha.get("validacion_holdout") or {}).get("holdout_score_pct")
                self._consola(
                    f"[{target_id}] CAM completado: Precisión T={perfiles.get('precision', {}).get('temperature')} "
                    f"({perfiles.get('precision', {}).get('prompt_nombre')}), "
                    f"Punto dulce T={lim.get('punto_dulce')}, "
                    f"Hold-out={hold_pct}%.",
                    "TESTS",
                )
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="ok",
                    paso=7,
                    total_pasos=7,
                    paso_texto=f"CAM listo (Punto dulce T={lim.get('punto_dulce')})",
                    precision_pct=hold_pct,
                )
                self._registrar_tiempo_proceso(target_id, "cam", t_inicio_cam, exito=True)
                return {"ok": True, "ficha": ficha}
            except Exception as exc:
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="error",
                    paso=1,
                    total_pasos=7,
                    paso_texto="Error en CAM",
                    error=str(exc),
                )
                self._consola(f"[{target_id}] Error en CAM: {exc}", "ERROR")
                if not en_segundo_plano:
                    raise
                return {"ok": False, "error": str(exc)}

        if en_segundo_plano:
            self._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="en_cola",
                paso=0,
                total_pasos=7,
                paso_texto="En cola para calibración CAM...",
            )
            threading.Thread(target=_ejecutar, daemon=True).start()
            return {"ok": True, "en_cola": True, "modelo_id": target_id}

        return _ejecutar()

    def evaluar_especialidades_modelo(
        self,
        modelo_id: Optional[str] = None,
        capa: str = "rapida",
        en_segundo_plano: bool = False,
        temperaturas: Optional[list[float]] = None,
    ) -> dict[str, Any]:
        """Evalua las 16 especialidades (IDEA-101) y persiste el historico en SQLite con temperatura y config_hw."""
        target_id = str(modelo_id or self.modelo_activo_id or "").strip()
        if not target_id:
            raise ValueError("No hay ningún modelo activo para evaluar especialidades.")
        capa_norm = "profunda" if str(capa or "rapida").strip().lower() == "profunda" else "rapida"
        if temperaturas:
            lista_temps = [round(float(t), 2) for t in temperaturas]
        elif capa_norm == "profunda":
            lista_temps = [0.0, 0.1, 0.25, 0.4]
        else:
            lista_temps = [0.1]

        mod_def = CatalogoModelos.obtener_modelo(target_id)
        nombre_mod = f"16 Especialidades · {mod_def.nombre_legible if mod_def else target_id}"

        def _ejecutar() -> dict[str, Any]:
            with self._lock_ejecucion_calibracion:
                return _ejecutar_interno()

        def _ejecutar_interno() -> dict[str, Any]:
            t_inicio = time.monotonic()
            try:
                from guarida_manager.evaluacion.especialidades import (
                    ESPECIALIDADES_MODELO,
                    AlmacenMetricasEspecialidades,
                    EvaluadorEspecialidades,
                )

                total_pasos = len(ESPECIALIDADES_MODELO) * len(lista_temps)
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=0,
                    total_pasos=total_pasos,
                    paso_texto="Iniciando motor para test de 16 Especialidades...",
                )
                if self.modelo_activo_id != target_id or not self.cliente.esta_disponible():
                    self.iniciar_motor(target_id)

                hw = self._obtener_hw()
                opt_row = None
                try:
                    with self.cache.sesion() as conn:
                        r = conn.execute(
                            "SELECT n_gpu_layers, ctx_size, batch_size, kv_cache_tipo, tok_s_medido "
                            "FROM configuraciones_optimas WHERE modelo_id = ? AND hash_hardware = ? LIMIT 1;",
                            (target_id, hw.hash_hardware),
                        ).fetchone()
                        if r:
                            opt_row = dict(r)
                except Exception:
                    opt_row = None
                config_hw = {
                    "hash_hardware": hw.hash_hardware,
                    "ngl": (opt_row or {}).get("n_gpu_layers"),
                    "ctx_size": (opt_row or {}).get("ctx_size"),
                    "batch_size": (opt_row or {}).get("batch_size"),
                    "kv_cache_tipo": (opt_row or {}).get("kv_cache_tipo"),
                    "tok_s_barrido": (opt_row or {}).get("tok_s_medido"),
                }

                def _crear_invocar(temp_val: float):
                    from guarida_manager.comun.invocacion_llm import invocar_modelo_texto

                    return lambda ps, pu, mt: invocar_modelo_texto(
                        self.cliente, ps, pu, temperatura=temp_val, max_tokens=mt
                    )

                almacen = getattr(self, "_almacen_especialidades", None)
                if almacen is None:
                    almacen = AlmacenMetricasEspecialidades()
                    self._almacen_especialidades = almacen
                evaluador = EvaluadorEspecialidades(almacen=almacen)

                resultados: dict[str, dict[str, Any]] = {}
                paso_idx = 0
                for temp_val in lista_temps:
                    inv_fn = _crear_invocar(temp_val)
                    for esp_id, def_esp in ESPECIALIDADES_MODELO.items():
                        paso_idx += 1
                        self._actualizar_progreso_calibracion(
                            modelo_id=target_id,
                            nombre=nombre_mod,
                            estado="probando",
                            paso=paso_idx,
                            total_pasos=total_pasos,
                            paso_texto=f"T={temp_val:.2f} · {def_esp.nombre} ({paso_idx}/{total_pasos})...",
                        )
                        res_esp = evaluador.evaluar_especialidad(
                            modelo_id=target_id,
                            especialidad=esp_id,
                            invocar_fn=inv_fn,
                            capa=capa_norm,
                            persistir=True,
                            temperatura=temp_val,
                            config_hw=config_hw,
                        )
                        prev = resultados.get(esp_id)
                        if prev is None or (res_esp.score, res_esp.fiabilidad, res_esp.eficiencia) > (
                            prev["score"], prev["fiabilidad"], prev["eficiencia"]
                        ):
                            resultados[esp_id] = res_esp.to_dict()

                scores = [r["score"] for r in resultados.values()]
                score_global = round(sum(scores) / max(len(scores), 1), 1)
                perfil = almacen.obtener_perfil_modelo(target_id)
                self.cache.guardar_preferencia(f"especialidades_resumen_{target_id}", {
                    "modelo_id": target_id,
                    "capa": capa_norm,
                    "score_global": score_global,
                    "especialidades_evaluadas": perfil["especialidades_evaluadas"],
                    "especialidades_totales": perfil["especialidades_totales"],
                    "mejores_especialidades": perfil["mejores_especialidades"],
                    "especialidades_scores": {
                        k: float(v["score"])
                        for k, v in (perfil.get("radar") or {}).items()
                        if isinstance(v, dict) and v.get("score") is not None
                    },
                    "especialidades_latencias": {
                        k: float(v["latencia_s"])
                        for k, v in (perfil.get("radar") or {}).items()
                        if isinstance(v, dict) and v.get("latencia_s") is not None
                    },
                    "especialidades_tok_s": {
                        k: float(v["tokens_por_seg"])
                        for k, v in (perfil.get("radar") or {}).items()
                        if isinstance(v, dict) and v.get("tokens_por_seg") is not None
                    },
                    "especialidades_temps": {
                        k: float(v["temperatura"])
                        for k, v in (perfil.get("radar") or {}).items()
                        if isinstance(v, dict) and v.get("temperatura") is not None
                    },
                })
                self._catalogo_cache = None
                self._consola(
                    f"[{target_id}] 16 Especialidades ({capa_norm}) completadas: "
                    f"Score global={score_global}% | Top={', '.join(perfil['mejores_especialidades'])}.",
                    "TESTS",
                )
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="ok",
                    paso=total_esp,
                    total_pasos=total_esp,
                    paso_texto=f"16 Especialidades listas (Score global {score_global}%)",
                    precision_pct=score_global,
                )
                self._registrar_tiempo_proceso(target_id, "especialidades_16", t_inicio, exito=True)
                return {
                    "ok": True,
                    "modelo_id": target_id,
                    "capa": capa_norm,
                    "score_global": score_global,
                    "perfil": perfil,
                    "resultados": resultados,
                }
            except Exception as exc:
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="error",
                    paso=0,
                    total_pasos=16,
                    paso_texto="Error en 16 Especialidades",
                    error=str(exc),
                )
                self._consola(f"[{target_id}] Error en 16 Especialidades: {exc}", "ERROR")
                if not en_segundo_plano:
                    raise
                return {"ok": False, "error": str(exc)}

        if en_segundo_plano:
            self._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="en_cola",
                paso=0,
                total_pasos=16,
                paso_texto="En cola para test de 16 Especialidades...",
            )
            threading.Thread(target=_ejecutar, daemon=True).start()
            return {"ok": True, "en_cola": True, "modelo_id": target_id}

        return _ejecutar()

    def _obtener_resumen_especialidades_modelo(self, modelo_id: str) -> Optional[dict[str, Any]]:
        """Devuelve el resumen cacheado o desde SQLite de las 16 especialidades de un modelo."""
        res = self.cache.obtener_preferencia(f"especialidades_resumen_{modelo_id}", None)
        if (
            isinstance(res, dict)
            and res.get("especialidades_evaluadas")
            and isinstance(res.get("especialidades_scores"), dict)
            and isinstance(res.get("especialidades_latencias"), dict)
            and isinstance(res.get("especialidades_tok_s"), dict)
            and isinstance(res.get("especialidades_temps"), dict)
        ):
            return res
        try:
            from guarida_manager.evaluacion.especialidades import AlmacenMetricasEspecialidades

            almacen = getattr(self, "_almacen_especialidades", None)
            if almacen is None:
                almacen = AlmacenMetricasEspecialidades()
                self._almacen_especialidades = almacen
            perfil = almacen.obtener_perfil_modelo(modelo_id)
            if perfil.get("especialidades_evaluadas", 0) > 0:
                scores_map = {
                    k: float(v["score"])
                    for k, v in (perfil.get("radar") or {}).items()
                    if isinstance(v, dict) and v.get("score") is not None
                }
                lat_map = {
                    k: float(v["latencia_s"])
                    for k, v in (perfil.get("radar") or {}).items()
                    if isinstance(v, dict) and v.get("latencia_s") is not None
                }
                tok_map = {
                    k: float(v["tokens_por_seg"])
                    for k, v in (perfil.get("radar") or {}).items()
                    if isinstance(v, dict) and v.get("tokens_por_seg") is not None
                }
                temp_map = {
                    k: float(v["temperatura"])
                    for k, v in (perfil.get("radar") or {}).items()
                    if isinstance(v, dict) and v.get("temperatura") is not None
                }
                resumen = {
                    "modelo_id": modelo_id,
                    "score_global": perfil["score_global"],
                    "especialidades_evaluadas": perfil["especialidades_evaluadas"],
                    "especialidades_totales": perfil["especialidades_totales"],
                    "mejores_especialidades": perfil["mejores_especialidades"],
                    "especialidades_scores": scores_map,
                    "especialidades_latencias": lat_map,
                    "especialidades_tok_s": tok_map,
                    "especialidades_temps": temp_map,
                }
                self.cache.guardar_preferencia(f"especialidades_resumen_{modelo_id}", resumen)
                return resumen
        except Exception:
            pass
        return None

    def _es_modelo_embedding(self, modelo_id: str) -> bool:
        """Determina si un modelo pertenece a la categoria de embeddings."""
        mod_def = CatalogoModelos.obtener_modelo(modelo_id)
        if mod_def is not None:
            return mod_def.categoria == "embedding"
        low = str(modelo_id or "").lower()
        return any(tok in low for tok in ("embed", "bge-", "bge_", "minilm", "jina", "snowflake"))

    def ejecutar_auto_completo_modelo(
        self,
        modelo_id: str,
        perfil: str = "rapido",
        nivel: str = "quick",
        modo_evaluacion: str = "auto",
        modo_cam: str = "rapido",
        en_segundo_plano: bool = False,
    ) -> dict[str, Any]:
        """Ejecuta en orden optimo: 1) Barrido llama.cpp -> 2) Tests (y 3) CAM en generativos)."""
        target_id = str(modelo_id or "").strip()
        if not target_id:
            raise ValueError("Se requiere 'modelo_id' para la calibración automática completa.")

        es_embedding = self._es_modelo_embedding(target_id)
        mod_def = CatalogoModelos.obtener_modelo(target_id)
        etiqueta_auto = "Auto 2-en-1" if es_embedding else "Auto 4-en-1"
        nombre_mod = f"{etiqueta_auto} · {mod_def.nombre_legible if mod_def else target_id}"

        def _ejecutar_auto() -> dict[str, Any]:
            with self._lock_ejecucion_calibracion:
                return _ejecutar_auto_interno()

        def _ejecutar_auto_interno() -> dict[str, Any]:
            t_inicio_auto = time.monotonic()
            total_etapas = 2 if es_embedding else 4
            try:
                locales_auto = {m["id"]: m for m in menu_actions.obtener_modelos_locales(self.cache)}
                ruta_auto = (locales_auto.get(target_id) or {}).get("ruta_local")
                es_tensores_auto = self._es_modelo_safetensors(target_id, ruta_auto)
                if es_embedding:
                    self._consola(f"[{target_id}] Iniciando Auto completo embedding (1. Barrido -> 2. Tests RAG)...", "TESTS")
                else:
                    self._consola(f"[{target_id}] Iniciando Auto completo (1. Barrido -> 2. Tests -> 3. CAM -> 4. 16 Especialidades)...", "TESTS")
                if es_tensores_auto:
                    self._consola(
                        f"[{target_id}] Modelo Safetensors nativo detectado: omitiendo barrido llama.cpp.",
                        "TESTS",
                    )
                    res_sweep = {"ok": True, "omitido_safetensors": True, "tok_s_medido": None}
                else:
                    with self._lock_calibracion:
                        self._auto_contexto[target_id] = {
                            "nombre": nombre_mod,
                            "etapa_actual": 1,
                            "total_etapas": total_etapas,
                            "etapa_nombre": f"Fase 1/{total_etapas} · Barrido Hardware",
                        }
                    self._actualizar_progreso_calibracion(
                        modelo_id=target_id,
                        nombre=nombre_mod,
                        estado="probando",
                        paso=1,
                        total_pasos=6,
                        paso_texto=f"Fase 1/{total_etapas}: Barrido empírico llama.cpp (ngl, ctx, KV)...",
                        reiniciar_si_inactivo=not en_segundo_plano,
                    )
                    res_sweep = self.ejecutar_barrido_real_modelo(
                        modelo_id=target_id,
                        perfil=perfil,
                        en_segundo_plano=False,
                    )

                if es_embedding:
                    with self._lock_calibracion:
                        self._auto_contexto[target_id] = {
                            "nombre": nombre_mod,
                            "etapa_actual": 2,
                            "total_etapas": 2,
                            "etapa_nombre": "Fase 2/2 · Tests de Embedding",
                        }
                    self._actualizar_progreso_calibracion(
                        modelo_id=target_id,
                        nombre=nombre_mod,
                        estado="probando",
                        paso=1,
                        total_pasos=3,
                        paso_texto="Fase 2/2: Tests RAG de Embedding (Top-1, Recall@3, MRR)...",
                    )
                    res_emb = self.calibrar_embedding(modelo_id=target_id, nivel=nivel)
                    prec_pct = res_emb.get("precision_pct")
                    emb_por_s = res_emb.get("emb_por_s")
                    with self._lock_calibracion:
                        self._auto_contexto.pop(target_id, None)
                    self._actualizar_progreso_calibracion(
                        modelo_id=target_id,
                        nombre=nombre_mod,
                        estado="ok",
                        paso=2,
                        total_pasos=2,
                        paso_texto="Auto 2-en-1 completado (Barrido + Tests Embedding)",
                        precision_pct=prec_pct,
                        tg_mediana=emb_por_s,
                    )
                    self._consola(f"[{target_id}] Auto completo 2-en-1 embedding finalizado correctamente.", "TESTS")
                    self._registrar_tiempo_proceso(target_id, "auto_2_en_1_embedding", t_inicio_auto, exito=True)
                    return {
                        "ok": True,
                        "modelo_id": target_id,
                        "tipo": "embedding",
                        "sweep": res_sweep,
                        "embedding": res_emb,
                    }

                with self._lock_calibracion:
                    self._auto_contexto[target_id] = {
                        "nombre": nombre_mod,
                        "etapa_actual": 2,
                        "total_etapas": 4,
                        "etapa_nombre": "Fase 2/4 · Tests de Precisión",
                    }
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=1,
                    total_pasos=4,
                    paso_texto="Fase 2/4: Tests de Precisión (JSON, código AST, factual)...",
                )
                res_prec = self.calibrar_precision_modelo_activo(
                    modelo_id=target_id,
                    nivel=nivel,
                    modo_evaluacion=modo_evaluacion,
                )

                with self._lock_calibracion:
                    self._auto_contexto[target_id] = {
                        "nombre": nombre_mod,
                        "etapa_actual": 3,
                        "total_etapas": 4,
                        "etapa_nombre": "Fase 3/4 · Calibración CAM",
                    }
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=1,
                    total_pasos=7,
                    paso_texto="Fase 3/4: Calibración Adaptativa CAM (temperatura, prompt, perfiles)...",
                )
                res_cam = self.calibrar_adaptativo_cam(
                    modelo_id=target_id,
                    modo=modo_cam,
                    en_segundo_plano=False,
                )

                from guarida_manager.comun.metricas import resolver_nivel_evaluacion

                cfg_nivel_esp = resolver_nivel_evaluacion(nivel)
                capa_esp = cfg_nivel_esp["capa_especialidades"]
                temps_esp = cfg_nivel_esp["temperaturas"]
                with self._lock_calibracion:
                    self._auto_contexto[target_id] = {
                        "nombre": nombre_mod,
                        "etapa_actual": 4,
                        "total_etapas": 4,
                        "etapa_nombre": "Fase 4/4 · 16 Especialidades",
                    }
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=1,
                    total_pasos=16 * len(temps_esp),
                    paso_texto=f"Fase 4/4: Evaluando 16 Especialidades ({capa_esp}, {len(temps_esp)} temp.)...",
                )
                res_esp = self.evaluar_especialidades_modelo(
                    modelo_id=target_id,
                    capa=capa_esp,
                    en_segundo_plano=False,
                    temperaturas=temps_esp,
                )

                prec_pct = res_prec.get("precision_pct")
                tok_s = res_sweep.get("tok_s_medido")
                with self._lock_calibracion:
                    self._auto_contexto.pop(target_id, None)
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="ok",
                    paso=4,
                    total_pasos=4,
                    paso_texto=f"Auto 4-en-1 completado (Barrido + Precisión + CAM + Especialidades {res_esp.get('score_global', 0)}%)",
                    precision_pct=prec_pct,
                    tg_mediana=tok_s,
                )
                self._consola(f"[{target_id}] Auto completo 4-en-1 finalizado correctamente.", "TESTS")
                self._registrar_tiempo_proceso(target_id, "auto_4_en_1", t_inicio_auto, exito=True)
                return {
                    "ok": True,
                    "modelo_id": target_id,
                    "sweep": res_sweep,
                    "precision": res_prec,
                    "cam": res_cam,
                    "especialidades": res_esp,
                }
            except Exception as exc:
                with self._lock_calibracion:
                    self._auto_contexto.pop(target_id, None)
                self._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="error",
                    paso=1,
                    total_pasos=total_etapas,
                    paso_texto=f"Error en {etiqueta_auto}",
                    error=str(exc),
                )
                self._consola(f"[{target_id}] Error en {etiqueta_auto}: {exc}", "ERROR")
                if not en_segundo_plano:
                    raise
                return {"ok": False, "error": str(exc)}

        if en_segundo_plano:
            total_etapas = 2 if es_embedding else 4
            with self._lock_calibracion:
                self._auto_contexto[target_id] = {
                    "nombre": nombre_mod,
                    "etapa_actual": 1,
                    "total_etapas": total_etapas,
                    "etapa_nombre": f"Fase 1/{total_etapas} · Barrido Hardware",
                }
            self._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="en_cola",
                paso=0,
                total_pasos=6,
                paso_texto=(
                    "En cola para Auto 2-en-1 (Barrido -> Tests Embedding)..."
                    if es_embedding
                    else "En cola para Auto 4-en-1 (Barrido -> Tests -> CAM -> 16 Especialidades)..."
                ),
            )
            threading.Thread(target=_ejecutar_auto, daemon=True).start()
            return {"ok": True, "en_cola": True, "modelo_id": target_id}

        return _ejecutar_auto()

    def _registrar_metrica_global_modelo(
        self,
        modelo_id: str,
        barrido: Optional[dict[str, Any]] = None,
        precision: Optional[dict[str, Any]] = None,
        cam: Optional[dict[str, Any]] = None,
    ) -> None:
        """Registra o fusiona metricas tecnicas globales por modelo/hardware en SQLite."""
        try:
            import platform as _plat

            hw = self._obtener_hw()
            mod_def = CatalogoModelos.obtener_modelo(modelo_id)
            nombre = mod_def.nombre_legible if mod_def else modelo_id
            so_txt = f"{_plat.system()} {_plat.release()} ({_plat.machine()})"
            self.cache.guardar_metrica_global_modelo(
                modelo_id=modelo_id,
                hash_hardware=hw.hash_hardware,
                nombre_legible=nombre,
                sistema_operativo=so_txt,
                cpu_modelo=hw.modelo_cpu,
                ram_total_gb=hw.ram_total_gb,
                gpu_nombre=hw.nombre_gpu_principal,
                vram_gtt_gb=hw.gtt_disponible_gb,
                barrido=barrido,
                precision=precision,
                cam=cam,
            )
        except Exception:
            pass

    def exportar_metricas_publicas_github(
        self,
        ruta_salida: Optional[Path | str] = None,
    ) -> dict[str, Any]:
        """Genera la pagina Markdown publica de benchmarks en docs/BENCHMARKS/README.md."""
        destino = (
            Path(ruta_salida)
            if ruta_salida
            else Path(__file__).resolve().parents[3] / "docs" / "BENCHMARKS" / "README.md"
        )
        destino.parent.mkdir(parents=True, exist_ok=True)
        registros = self.cache.listar_metricas_globales()
        md = self.cache.generar_markdown_metricas_globales(registros)
        destino.write_text(md, encoding="utf-8")
        self._consola(f"Pagina publica de benchmarks actualizada: {len(registros)} registro(s).", "TESTS")
        return {"ok": True, "total_registros": len(registros), "ruta": str(destino), "markdown": md}

    def resolver_perfil_cam_turno(
        self,
        modelo_id: Optional[str],
        consulta: str,
        modo_clinico: bool = False,
        tiene_proyecto: bool = False,
    ) -> dict[str, Any]:
        """Resuelve el perfil CAM optimo para una consulta verificando vigencia de hardware y backend."""
        from guarida_manager.calibracion import GestorPerfilesCAM

        target_id = str(modelo_id or self.modelo_activo_id or "").strip()
        hw = self._obtener_hw()
        ver_llama = ""
        for h in GestorHerramientasBunker.verificar_todas_herramientas():
            if h.id == "llama-server":
                ver_llama = str(h.version or "")
                break
        ficha = (
            self.cache.obtener_preferencia(f"cam_ficha_{target_id}_{hw.hash_hardware}", None)
            if target_id
            else None
        )
        return GestorPerfilesCAM.resolver_configuracion_tarea(
            ficha_cam=ficha,
            consulta=consulta,
            modelo_id=target_id or None,
            version_backend=ver_llama or None,
            hash_hardware=hw.hash_hardware,
            modo_clinico=modo_clinico,
            tiene_proyecto=tiene_proyecto,
        )

    def evaluar_matriz_b2(
        self,
        embeddings_ids: Optional[list[str]] = None,
        generativos_ids: Optional[list[str]] = None,
        split: str = "TEST",
        modalidad: str = "STANDARD",
        categoria_norma: Optional[str] = None,
        recuperar_fn: Optional[Any] = None,
        generar_fn: Optional[Any] = None,
    ) -> dict[str, Any]:
        """Ejecuta la bateria B2 (matriz Embedding x Generativo sobre Ground-Truth, ADR-031)."""
        from guarida_manager.evaluacion import EvaluadorIntegralGuarIdA

        embs = list(embeddings_ids or [self.motor_emb_id or "bge-m3-q4"])
        gens = list(generativos_ids or [self.modelo_activo_id or "local"])
        hw = self._obtener_hw()

        def _rec_defecto(_emb_id: str, caso: Any) -> dict[str, Any]:
            docs = caso.documentos or []
            archivos = [str(d.get("archivo") or "") for d in docs if d.get("archivo")]
            ctx = "\n\n".join(f"[{d.get('archivo')}]:\n{d.get('contenido', '')}" for d in docs)
            return {"archivos": archivos, "contexto": ctx, "relevancia_pct": 100.0}

        def _gen_defecto(_gen_id: str, contexto: str, pregunta: str, _caso: Any) -> str:
            if not _cliente_disponible(self.cliente):
                raise RuntimeError("El motor generativo no esta disponible para evaluar B2.")
            resp = self.cliente.completar_chat(
                mensajes=[
                    {
                        "role": "system",
                        "content": (
                            "Responde unicamente usando el contexto proporcionado. "
                            "Si falta informacion o hay contradiccion, indicalo explicitamente sin inventar."
                        ),
                    },
                    {"role": "user", "content": f"Contexto:\n{contexto}\n\nPregunta: {pregunta}"},
                ],
                temperatura=0.1,
                max_tokens=220,
            )
            choices = resp.get("choices") or []
            return str(choices[0].get("message", {}).get("content", "")) if choices else ""

        ev = EvaluadorIntegralGuarIdA()
        informe = ev.ejecutar_b2_combinaciones(
            embeddings_ids=embs,
            generativos_ids=gens,
            recuperar_fn=recuperar_fn or _rec_defecto,
            generar_fn=generar_fn or _gen_defecto,
            split=split,
            modalidad=modalidad,
            categoria_norma=categoria_norma,
        )
        self.cache.guardar_preferencia(f"evaluacion_b2_{hw.hash_hardware}", informe)
        return {"ok": True, "informe": informe}

    def evaluar_agentico_b3(
        self,
        modelo_id: Optional[str] = None,
        capa: str = "integracion",
        modalidad: str = "STANDARD",
    ) -> dict[str, Any]:
        """Ejecuta la bateria B3 (Benchmark de Capacidades Agenticas BCA-01..10, ADR-031)."""
        from guarida_manager.evaluacion import EvaluadorIntegralGuarIdA

        target_id = str(modelo_id or self.modelo_activo_id or "").strip()
        if not target_id:
            raise ValueError("No hay ningún modelo activo para evaluar en B3 (BCA).")
        if self.modelo_activo_id != target_id or not _cliente_disponible(self.cliente):
            self.iniciar_motor(target_id)

        hw = self._obtener_hw()

        def _invocar_agente(sys_prompt: str, user_prompt: str) -> str:
            resp = self.cliente.completar_chat(
                mensajes=[
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperatura=0.1,
                max_tokens=260,
            )
            choices = resp.get("choices") or []
            return str(choices[0].get("message", {}).get("content", "")) if choices else ""

        ev = EvaluadorIntegralGuarIdA()
        informe = ev.ejecutar_b3_agentico(
            invocar_agente_fn=_invocar_agente,
            capa=capa,
            modalidad=modalidad,
        )
        self.cache.guardar_preferencia(f"evaluacion_b3_{target_id}_{hw.hash_hardware}", informe)
        return {"ok": True, "informe": informe}

    def evaluar_funcional_b4(
        self,
        modelo_id: Optional[str] = None,
        modalidad: str = "STANDARD",
        categoria_norma: Optional[str] = None,
        generar_parche_fn: Optional[Any] = None,
    ) -> dict[str, Any]:
        """Ejecuta la bateria B4 (proyectos multiarchivo en entorno aislado, ADR-031)."""
        from guarida_manager.evaluacion import EvaluadorIntegralGuarIdA
        from guarida_manager.json_estandar import importar_json_tolerante

        target_id = str(modelo_id or self.modelo_activo_id or "").strip()
        if not target_id:
            raise ValueError("No hay ningún modelo activo para evaluar en B4.")
        if generar_parche_fn is None and (self.modelo_activo_id != target_id or not _cliente_disponible(self.cliente)):
            self.iniciar_motor(target_id)

        hw = self._obtener_hw()

        def _parche_modelo(proj: Any, diag: str) -> list[dict[str, str]]:
            archivos_txt = "\n\n".join(
                f"--- {ruta} ---\n{cont}" for ruta, cont in proj.archivos_iniciales.items()
            )
            resp = self.cliente.completar_chat(
                mensajes=[
                    {
                        "role": "system",
                        "content": (
                            "Devuelve UNICAMENTE un JSON valido con una lista de objetos "
                            "[{\"ruta\": \"...\", \"contenido\": \"...\"}] para corregir el proyecto."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Tarea: {proj.tarea}\n\nFallo tests:\n{diag}\n\nArchivos:\n{archivos_txt}",
                    },
                ],
                temperatura=0.1,
                max_tokens=800,
            )
            choices = resp.get("choices") or []
            raw = str(choices[0].get("message", {}).get("content", "")) if choices else ""
            imp = importar_json_tolerante(raw)
            datos = imp.datos if getattr(imp, "ok", False) else []
            return datos if isinstance(datos, list) else []

        ev = EvaluadorIntegralGuarIdA()
        informe = ev.ejecutar_b4_funcional(
            generar_parche_fn=generar_parche_fn or _parche_modelo,
            modalidad=modalidad,
            categoria_norma=categoria_norma,
        )
        self.cache.guardar_preferencia(f"evaluacion_b4_{target_id}_{hw.hash_hardware}", informe)
        return {"ok": True, "informe": informe}

    def evaluar_servicios_bca_s(
        self,
        modelo_id: Optional[str] = None,
        modalidad: str = "STANDARD",
    ) -> dict[str, Any]:
        """Ejecuta el benchmark BCA-S (gestion de servicios sobre SIL en sandbox, ADR-032)."""
        from guarida_manager.evaluacion import EvaluadorIntegralGuarIdA

        target_id = str(modelo_id or self.modelo_activo_id or "").strip()
        if not target_id:
            raise ValueError("No hay ningún modelo activo para evaluar en BCA-S.")
        if self.modelo_activo_id != target_id or not _cliente_disponible(self.cliente):
            self.iniciar_motor(target_id)

        hw = self._obtener_hw()

        def _invocar(sys_p: str, user_p: str) -> str:
            resp = self.cliente.completar_chat(
                mensajes=[
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": user_p},
                ],
                temperatura=0.1,
                max_tokens=320,
            )
            choices = resp.get("choices") or []
            return str(choices[0].get("message", {}).get("content", "")) if choices else ""

        ev = EvaluadorIntegralGuarIdA()
        informe = ev.ejecutar_b3_servicios(invocar_agente_fn=_invocar, modalidad=modalidad)
        self.cache.guardar_preferencia(f"evaluacion_bca_s_{target_id}_{hw.hash_hardware}", informe)
        return {"ok": True, "informe": informe}

    def calibrar_precision_modelo_activo(
        self,
        modelo_id: Optional[str] = None,
        nivel: str = "quick",
        modo_evaluacion: str = "auto",
    ) -> dict[str, Any]:
        """Ejecuta una calibración de precisión (JSON, código AST/clínico y factual) con niveles y dimensiones."""
        target_id = str(modelo_id or self.modelo_activo_id or "").strip()
        if not target_id:
            raise ValueError("No hay ningún modelo activo para calibrar.")

        from guarida_manager.comun.metricas import resolver_nivel_evaluacion

        cfg_nivel = resolver_nivel_evaluacion(nivel)
        nivel_norm = cfg_nivel["nivel"]
        reps = cfg_nivel["reps"]

        mod_def = CatalogoModelos.obtener_modelo(target_id)
        nombre_mod = mod_def.nombre_legible if mod_def else target_id
        self._consola(f"Iniciando tests de precisión para '{target_id}'...", "TESTS")
        self._actualizar_progreso_calibracion(
            modelo_id=target_id,
            nombre=nombre_mod,
            estado="probando",
            paso=1,
            total_pasos=4,
            paso_texto="1/4 Carga: Arrancando motor llama-server...",
            reiniciar_si_inactivo=True,
        )

        try:
            if self.modelo_activo_id != target_id or not self.cliente.esta_disponible():
                self.iniciar_motor(target_id)

            from guarida_manager.tuning.bateria import BateriaEstresLlama
            from guarida_manager.tuning.perfiles import PerfilBateria
            from guarida_manager.tuning.scoring import EvaluadorScoring

            perfil = PerfilBateria(
                nombre=f"calibracion_{nivel_norm}_web",
                descripcion="Calibración multidimensional de precisión (JSON, código AST/clínico y fidelidad factual)",
                repeticiones_min=reps,
                repeticiones_max=reps,
                calentamientos_descartados=0,
                enfriamiento_segundos=0.0,
                timeout_por_peticion_s=45.0,
            )
            bateria = BateriaEstresLlama(cliente=self.cliente, perfil=perfil)
            modo_norm = str(modo_evaluacion or "auto").strip().lower()
            es_clinico = (modo_norm == "clinico") or (
                modo_norm == "auto" and mod_def is not None and mod_def.categoria == "clinico"
            )

            def _ejecutar_bateria_precision() -> list[dict[str, Any]]:
                res_ejec: list[dict[str, Any]] = []
                self._actualizar_progreso_calibracion(
                    target_id, nombre_mod, "probando", 2, 4, "2/4 JSON: Formato JSON estructurado..."
                )
                self._consola(f"[{target_id}] Escenario 1/3: Formato JSON estructurado...", "TESTS")
                res_ejec.extend(bateria.ejecutar_escenario_calidad())
                if es_clinico:
                    self._actualizar_progreso_calibracion(
                        target_id, nombre_mod, "probando", 3, 4, "3/4 Clínico: Razonamiento clínico y enfoque conductual..."
                    )
                    self._consola(f"[{target_id}] Escenario 2/3: Razonamiento clinico diferencial...", "TESTS")
                    res_ejec.extend(bateria.ejecutar_escenario_razonamiento_clinico())
                else:
                    self._actualizar_progreso_calibracion(
                        target_id, nombre_mod, "probando", 3, 4, "3/4 Código AST: Edición y ejecución..."
                    )
                    self._consola(f"[{target_id}] Escenario 2/3: Edición de código AST...", "TESTS")
                    res_ejec.extend(bateria.ejecutar_escenario_edicion_codigo())
                self._actualizar_progreso_calibracion(
                    target_id, nombre_mod, "probando", 4, 4, "4/4 Factual: Fidelidad factual, instrucciones y herramientas..."
                )
                self._consola(f"[{target_id}] Escenario 3/3: Fidelidad factual...", "TESTS")
                res_ejec.extend(bateria.ejecutar_escenario_precision_factual())

                if hasattr(bateria, "ejecutar_escenario_instrucciones_razonamiento"):
                    res_inst = bateria.ejecutar_escenario_instrucciones_razonamiento()
                    if isinstance(res_inst, list):
                        res_ejec.extend(res_inst)
                if hasattr(bateria, "ejecutar_escenario_herramientas"):
                    res_tools = bateria.ejecutar_escenario_herramientas()
                    if isinstance(res_tools, list):
                        res_ejec.extend(res_tools)
                return res_ejec

            ejecuciones: list[dict[str, Any]] = []
            for intento in range(2):
                try:
                    ejecuciones = _ejecutar_bateria_precision()
                except Exception as exc_bat:
                    if (
                        intento == 0
                        and es_error_vulkan_device_lost(exc_bat)
                        and self._reiniciar_motor_modo_seguro_cpu(
                            target_id,
                            motivo=f"ErrorDeviceLost en Vulkan para '{target_id}' durante calibración",
                            persistir_cache=True,
                        )
                    ):
                        continue
                    raise
                if (
                    intento == 0
                    and any(es_error_vulkan_device_lost(e.get("error", "")) for e in ejecuciones)
                    and self._reiniciar_motor_modo_seguro_cpu(
                        target_id,
                        motivo=f"ErrorDeviceLost en Vulkan para '{target_id}' durante calibración",
                        persistir_cache=True,
                    )
                ):
                    continue
                break

            resumen = EvaluadorScoring.extraer_metricas_resumen(ejecuciones)
            precision_pct = round(float(resumen.get("precision_pct", 0.0)), 1)
            desglose = dict(resumen.get("precision_desglose") or {})

            tg_stats = resumen.get("tg_stats") or {}
            ttft_stats = resumen.get("ttft_stats") or {}
            tg_mediana = float(
                tg_stats.get("mediana")
                or resumen.get("tg_mediana")
                or 0.0
            )
            tg_p95 = float(tg_stats.get("p95") or tg_mediana)
            ttft_ms = float(
                ttft_stats.get("mediana")
                or resumen.get("ttft_ms")
                or 1000.0
            )
            ttft_p95 = float(ttft_stats.get("p95") or ttft_ms)
            tam_mod = float(mod_def.tamano_gb) if mod_def else 0.0
            dims = EvaluadorScoring.calcular_dimensiones_generativas(
                precision_pct=precision_pct,
                tg_mediana=tg_mediana,
                ttft_ms=ttft_ms,
                tamano_gb=tam_mod,
                ttft_p95_ms=ttft_p95,
            )
            score_general = float(dims["score_general"])
            desglose.update({
                "calidad_pct": dims["calidad_pct"],
                "rendimiento_pct": dims["rendimiento_pct"],
                "eficiencia_pct": dims["eficiencia_pct"],
                "umbral_calidad_ok": dims["umbral_calidad_ok"],
                "tg_p50": round(tg_mediana, 2),
                "tg_p95": round(tg_p95, 2),
                "ttft_p50_ms": round(ttft_ms, 1),
                "ttft_p95_ms": round(ttft_p95, 1),
                "nivel_benchmark": nivel_norm,
                "version_benchmark": "2.0",
            })
            desglose_json = json.dumps(desglose, ensure_ascii=False)
        except Exception as exc:
            msg_err = self._traducir_error_modelo(exc)
            self._actualizar_progreso_calibracion(
                target_id,
                nombre_mod,
                "error",
                0,
                4,
                msg_err,
                error=msg_err,
            )
            raise

        hw = self._obtener_hw()
        tg_val = round(tg_mediana, 2)
        necesita_afinado = False
        with self.cache.sesion() as conn:
            cur = conn.execute(
                """
                UPDATE configuraciones_optimas
                SET precision_pct = ?, precision_desglose_json = ?, score_general = ?,
                    tok_s_medido = CASE WHEN ? > 0 THEN ? ELSE tok_s_medido END
                WHERE modelo_id = ? AND hash_hardware = ?;
                """,
                (precision_pct, desglose_json, score_general, tg_val, tg_val, target_id, hw.hash_hardware),
            )
            necesita_afinado = cur.rowcount == 0

        if necesita_afinado:
            try:
                menu_actions.afinar_modelo_automatico(self.cache, target_id, forzar=False)
            except Exception:
                pass

        with self.cache.sesion() as conn:
            if necesita_afinado:
                conn.execute(
                    """
                    UPDATE configuraciones_optimas
                    SET precision_pct = ?, precision_desglose_json = ?, score_general = ?,
                        tok_s_medido = CASE WHEN ? > 0 THEN ? ELSE tok_s_medido END
                    WHERE modelo_id = ? AND hash_hardware = ?;
                    """,
                    (precision_pct, desglose_json, score_general, tg_val, tg_val, target_id, hw.hash_hardware),
                )

            # Registrar también en bench_sesiones / bench_configs para que Fase 5 (Informes) tenga datos reales
            try:
                from datetime import datetime, timezone

                ahora_iso = datetime.now(timezone.utc).isoformat()
                ses_id = f"cal_{uuid.uuid4().hex[:8]}"
                cfg_id = f"{ses_id}_cfg"
                conn.execute(
                    "INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, ?, ?);",
                    (target_id, "local", f"{target_id}.gguf", "", "descargado"),
                )
                conn.execute(
                    """
                    INSERT INTO bench_sesiones (
                        id, modelo_id, sha256_modelo, hash_hardware, sha256_binario,
                        version_build, hash_perfil_barrido, hash_perfil_bateria,
                        objetivo, estado, inicio, fin
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        ses_id, target_id, "calibracion_web", hw.hash_hardware, "llama-server",
                        "b12823", "web_rapida", "web_rapida",
                        "precision", "completada", ahora_iso, ahora_iso,
                    ),
                )
                args_cfg = json.dumps({"n_gpu_layers": 33, "ctx_size": 8192, "kv_cache_tipo": "f16", "spec_type": "ngram-simple"})
                conn.execute(
                    """
                    INSERT INTO bench_configs (
                        id, sesion_id, hash_config, args_json, etapa, estado,
                        ram_pico_mb, vram_pico_mb, score, precision_pct
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (cfg_id, ses_id, uuid.uuid4().hex[:12], args_cfg, "fase4_precision", "ok", 0.0, 0.0, score_general, precision_pct),
                )
                for ej in ejecuciones:
                    conn.execute(
                        """
                        INSERT INTO bench_ejecuciones (
                            config_id, escenario, rep, es_calentamiento,
                            prompt_n, predicted_n, pp_tok_s, tg_tok_s,
                            ttft_ms, latencia_total_ms, exito, calidad_pct,
                            temperatura_c, pausa_termica_s
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            cfg_id,
                            str(ej.get("escenario") or "calidad"),
                            int(ej.get("rep") or 1),
                            int(ej.get("es_calentamiento") or 0),
                            int(ej.get("prompt_n") or 0),
                            int(ej.get("predicted_n") or 0),
                            float(ej.get("pp_tok_s") or 0.0),
                            float(ej.get("tg_tok_s") or 0.0),
                            float(ej.get("ttft_ms") or 0.0),
                            float(ej.get("latencia_total_ms") or 0.0),
                            int(ej.get("exito", 1)),
                            float(ej.get("calidad_pct") or precision_pct),
                            ej.get("temperatura_c"),
                            float(ej.get("pausa_termica_s") or 0.0),
                        ),
                    )
            except Exception:
                pass

        self._precision_desglose_cache[target_id] = desglose
        self._catalogo_cache = None
        self._registrar_metrica_global_modelo(
            target_id,
            precision={
                "precision_pct": precision_pct,
                "score_general": score_general,
                "tg_mediana": tg_val,
                "desglose": desglose,
            },
        )
        if hasattr(self.cliente, "borrar_slot"):
            try:
                self.cliente.borrar_slot(0)
            except Exception:
                pass

        self._actualizar_progreso_calibracion(
            modelo_id=target_id,
            nombre=nombre_mod,
            estado="ok",
            paso=4,
            total_pasos=4,
            paso_texto=f"Tests de precisión completados ({precision_pct:.1f}%)",
            precision_pct=precision_pct,
            score_general=score_general,
            tg_mediana=round(tg_mediana, 2),
        )
        self._consola(
            f"Calibración '{target_id}' lista: Precisión {precision_pct:.1f}% · "
            f"Score {score_general:.1f}/100 · Velocidad {tg_mediana:.1f} tok/s",
            "TESTS",
        )
        return {
            "ok": True,
            "modelo_id": target_id,
            "precision_pct": precision_pct,
            "score_general": score_general,
            "desglose": desglose,
            "tg_mediana": round(tg_mediana, 2),
        }

    def calibrar_precision_lote(
        self,
        modelos_ids: Optional[list[str]] = None,
        en_segundo_plano: bool = True,
        nivel: str = "quick",
        modo_evaluacion: str = "auto",
    ) -> dict[str, Any]:
        """Ejecuta los tests de precisión en lote con progreso vivo y tolerancia a fallos individuales."""
        if modelos_ids is not None:
            objetivo = [str(m) for m in modelos_ids if str(m).strip()]
        else:
            locales = menu_actions.obtener_modelos_locales(self.cache)
            objetivo = [
                m["id"]
                for m in locales
                if (CatalogoModelos.obtener_modelo(m["id"]) is None)
                or (CatalogoModelos.obtener_modelo(m["id"]).categoria != "embedding")
            ]

        objetivo = list(dict.fromkeys(objetivo))
        if not objetivo:
            return {"ok": True, "iniciado": False, "modelos": []}

        for idx, mid in enumerate(objetivo):
            mod_def = CatalogoModelos.obtener_modelo(mid)
            self._actualizar_progreso_calibracion(
                modelo_id=mid,
                nombre=mod_def.nombre_legible if mod_def else mid,
                estado="en_cola",
                paso=0,
                total_pasos=4,
                paso_texto="En cola...",
                reiniciar_si_inactivo=(idx == 0),
            )

        self._consola(
            f"Encolando {len(objetivo)} modelo(s) para tests de precisión Fase 4: {', '.join(objetivo)}",
            "TESTS",
        )

        def _lote() -> list[dict[str, Any]]:
            resultados: list[dict[str, Any]] = []
            for mid in objetivo:
                try:
                    resultados.append(
                        self.calibrar_precision_modelo_activo(
                            modelo_id=mid,
                            nivel=nivel,
                            modo_evaluacion=modo_evaluacion,
                        )
                    )
                except Exception as exc:
                    self._consola(
                        f"Modelo '{mid}' omitido por error en test: {self._traducir_error_modelo(exc)}",
                        "ERROR",
                    )
            return resultados

        if en_segundo_plano:
            threading.Thread(target=_lote, daemon=True).start()
            return {"ok": True, "iniciado": True, "modelos": objetivo}
        res_sync = _lote()
        return {"ok": True, "iniciado": False, "modelos": objetivo, "resultados": res_sync}

    def _actualizar_ganadores_embedding(self) -> dict[str, Any]:
        """Calcula y persiste los embeddings ganadores (global, idioma y código AST)."""
        locales = {
            m["id"]
            for m in menu_actions.obtener_modelos_locales(self.cache)
            if (CatalogoModelos.obtener_modelo(m["id"]) is not None and CatalogoModelos.obtener_modelo(m["id"]).categoria == "embedding")
            or any(tok in m["id"].lower() for tok in ("embed", "bge-", "minilm"))
        }
        if not locales:
            locales = {
                mid
                for mid, mod in list(CatalogoModelos.MODELOS.items())
                if mod.categoria == "embedding"
            }

        hw = self._obtener_hw()
        candidatos: list[dict[str, Any]] = []
        with self.cache.sesion() as conn:
            filas = conn.execute(
                """
                SELECT modelo_id, tok_s_medido, precision_pct, score_general, precision_desglose_json
                FROM configuraciones_optimas
                WHERE hash_hardware = ? AND precision_desglose_json IS NOT NULL;
                """,
                (hw.hash_hardware,),
            ).fetchall()

        locales_map = {m["id"]: m for m in menu_actions.obtener_modelos_locales(self.cache)}
        vistos: dict[str, dict[str, Any]] = {}
        for f in filas:
            mid = str(f["modelo_id"])
            if mid not in locales:
                continue
            try:
                desg = json.loads(f["precision_desglose_json"] or "{}")
            except Exception:
                desg = {}
            if desg.get("tipo") != "embedding":
                continue
            mod_def = CatalogoModelos.obtener_modelo(mid)
            tam_mb = float((locales_map.get(mid) or {}).get("tamano_mb") or 0.0)
            tam_gb = round(tam_mb / 1024.0, 2) if tam_mb > 0 else float(mod_def.tamano_gb if mod_def else 0.5)
            emb_s = float(desg.get("emb_por_s") or f["tok_s_medido"] or 0.0)
            lat_p95 = float(desg.get("latencia_p95_ms") or desg.get("latencia_ms") or 0.0)
            vel_score = float(desg.get("rendimiento_pct") or (100.0 * (emb_s / (emb_s + 15.0)) if emb_s > 0 else 0.0))
            lat_score = (100.0 * (250.0 / (lat_p95 + 250.0))) if lat_p95 > 0 else vel_score
            tam_score = float(desg.get("eficiencia_pct") or max(30.0, min(100.0, 100.0 - (tam_gb * 20.0))))
            agilidad_pct = round((0.50 * vel_score) + (0.25 * lat_score) + (0.25 * tam_score), 1)
            entry = {
                "modelo_id": mid,
                "nombre": mod_def.nombre_legible if mod_def else mid,
                "score_general": float(f["score_general"] or 0.0),
                "precision_pct": float(f["precision_pct"] or 0.0),
                "idioma_pct": float(desg.get("idioma_pct") or 0.0),
                "codigo_pct": float(desg.get("codigo_pct") or 0.0),
                "top1_pct": float(desg.get("top1_pct") or 0.0),
                "recall3_pct": float(desg.get("recall3_pct") or 0.0),
                "recall5_pct": float(desg.get("recall5_pct") or 0.0),
                "mrr_pct": float(desg.get("mrr_pct") or 0.0),
                "ndcg5_pct": float(desg.get("ndcg5_pct") or 0.0),
                "robustez_pct": float(desg.get("robustez_pct") or 0.0),
                "margen_coseno": float(desg.get("margen_coseno") or 0.0),
                "emb_por_s": emb_s,
                "latencia_p95_ms": round(lat_p95, 1),
                "tamano_gb": tam_gb,
                "agilidad_pct": agilidad_pct,
            }
            prev = vistos.get(mid)
            if prev is None or entry["score_general"] > prev["score_general"]:
                vistos[mid] = entry

        candidatos = list(vistos.values())
        if not candidatos:
            res = {
                "global": None,
                "idioma": None,
                "codigo": None,
                "por_metrica": {},
                "conservar_ids": {},
                "total_evaluados": 0,
            }
            self.cache.guardar_preferencia("emb_ganadores", res)
            return res

        g_global = max(candidatos, key=lambda x: (x["precision_pct"], x["mrr_pct"], x["score_general"], x["agilidad_pct"]))
        g_idioma = max(candidatos, key=lambda x: (x["idioma_pct"], x["score_general"], x["agilidad_pct"]))
        g_codigo = max(candidatos, key=lambda x: (x["codigo_pct"], x["score_general"], x["agilidad_pct"]))

        max_margen = max((max(0.0, float(c["margen_coseno"])) for c in candidatos), default=0.0)
        metricas_def = [
            ("top1", "Top-1", "top1_pct", False),
            ("recall3", "Recall@3", "recall3_pct", False),
            ("mrr", "MRR", "mrr_pct", False),
            ("idioma", "Idioma", "idioma_pct", False),
            ("recall5", "Recall@5", "recall5_pct", False),
            ("ndcg5", "nDCG@5", "ndcg5_pct", False),
            ("robustez", "Robustez", "robustez_pct", False),
            ("margen_coseno", "Margen coseno", "margen_coseno", True),
            ("codigo", "Código AST", "codigo_pct", False),
        ]
        por_metrica: dict[str, Any] = {}
        conservar_map: dict[str, dict[str, Any]] = {}

        def _touch_conservar(cand: dict[str, Any]) -> dict[str, Any]:
            mid = cand["modelo_id"]
            if mid not in conservar_map:
                conservar_map[mid] = {
                    "modelo_id": mid,
                    "nombre": cand["nombre"],
                    "agilidad_pct": cand["agilidad_pct"],
                    "emb_por_s": cand["emb_por_s"],
                    "calidad_wins": [],
                    "rapido_wins": [],
                }
            return conservar_map[mid]

        for m_key, m_label, field, is_coseno in metricas_def:
            best_q = max(
                candidatos,
                key=lambda x: (float(x[field]), x["score_general"], x["agilidad_pct"]),
            )
            def _rapido_score(c: dict[str, Any]) -> float:
                raw_v = max(0.0, float(c[field]))
                q_norm = ((raw_v / max_margen) * 100.0) if (is_coseno and max_margen > 0) else min(100.0, raw_v)
                if q_norm <= 0 or c["agilidad_pct"] <= 0:
                    return 0.0
                return round((q_norm ** 0.60) * (c["agilidad_pct"] ** 0.40), 1)

            best_fast = max(
                candidatos,
                key=lambda x: (_rapido_score(x), float(x[field]), x["agilidad_pct"]),
            )
            fast_score = _rapido_score(best_fast)
            _touch_conservar(best_q)["calidad_wins"].append(m_label)
            _touch_conservar(best_fast)["rapido_wins"].append(m_label)
            por_metrica[m_key] = {
                "label": m_label,
                "mejor_calidad": {
                    "modelo_id": best_q["modelo_id"],
                    "nombre": best_q["nombre"],
                    "valor": best_q[field],
                    "agilidad_pct": best_q["agilidad_pct"],
                    "emb_por_s": best_q["emb_por_s"],
                },
                "rapido_bueno": {
                    "modelo_id": best_fast["modelo_id"],
                    "nombre": best_fast["nombre"],
                    "valor": best_fast[field],
                    "score_rapido_bueno": fast_score,
                    "agilidad_pct": best_fast["agilidad_pct"],
                    "emb_por_s": best_fast["emb_por_s"],
                },
            }

        self.motor_emb_id = g_global["modelo_id"]
        res = {
            "global": g_global,
            "idioma": g_idioma,
            "codigo": g_codigo,
            "por_metrica": por_metrica,
            "conservar_ids": conservar_map,
            "total_evaluados": len(candidatos),
        }
        self.cache.guardar_preferencia("emb_ganadores", res)
        return res

    def obtener_ganadores_embedding(self) -> dict[str, Any]:
        """Devuelve los ganadores de embeddings almacenados en preferencias."""
        val = self.cache.obtener_preferencia("emb_ganadores", None)
        if isinstance(val, dict):
            return val
        return {"global": None, "idioma": None, "codigo": None, "total_evaluados": 0}

    def calibrar_embedding(self, modelo_id: str, nivel: str = "quick") -> dict[str, Any]:
        """Evalúa un motor de embeddings (Recall@1/3/5, MRR, nDCG@5, robustez y velocidad) y actualiza ganadores."""
        target_id = str(modelo_id or "").strip()
        if not target_id:
            raise ValueError("Se requiere 'modelo_id' del embedding.")
        nivel_norm = str(nivel or "quick").strip().lower()

        mod_def = CatalogoModelos.obtener_modelo(target_id)
        nombre_mod = mod_def.nombre_legible if mod_def else target_id
        self._consola(f"Iniciando tests RAG de embedding para '{target_id}'...", "TESTS")
        self._actualizar_progreso_calibracion(
            modelo_id=target_id,
            nombre=nombre_mod,
            estado="probando",
            paso=1,
            total_pasos=3,
            paso_texto="Arrancando llama-server --embedding...",
            reiniciar_si_inactivo=True,
        )

        try:
            if self.modelo_activo_id != target_id or not self.cliente.esta_disponible():
                self.iniciar_motor(target_id)

            from guarida_manager.tuning.bateria import BateriaEstresLlama

            loc_cfg = self.obtener_config_idioma_normativa()
            self._actualizar_progreso_calibracion(
                target_id, nombre_mod, "probando", 2, 3, "Vectorizando corpus (Idioma + Código AST)..."
            )
            bateria = BateriaEstresLlama(cliente=self.cliente)
            tam_emb = float(mod_def.tamano_gb) if mod_def else 0.0
            res_emb = bateria.ejecutar_escenario_embedding_rag(
                idioma=loc_cfg["idioma"],
                nivel=nivel_norm,
                tamano_modelo_gb=tam_emb,
            )
            self._actualizar_progreso_calibracion(
                target_id, nombre_mod, "probando", 3, 3, "Calculando Top-1, Recall@3, MRR y ganador..."
            )
        except Exception as exc:
            msg_err = self._traducir_error_modelo(exc)
            self._actualizar_progreso_calibracion(
                target_id, nombre_mod, "error", 0, 3, msg_err, error=msg_err
            )
            raise

        precision_pct = float(res_emb["precision_pct"])
        score_general = float(res_emb["score_general"])
        emb_por_s = float(res_emb["emb_por_s"])
        desglose = {
            "tipo": "embedding",
            "top1_pct": res_emb["top1_pct"],
            "recall1_pct": res_emb.get("recall1_pct", res_emb["top1_pct"]),
            "recall3_pct": res_emb["recall3_pct"],
            "recall5_pct": res_emb.get("recall5_pct", res_emb["recall3_pct"]),
            "mrr_pct": res_emb["mrr_pct"],
            "ndcg5_pct": res_emb.get("ndcg5_pct", res_emb["mrr_pct"]),
            "robustez_pct": res_emb.get("robustez_pct", res_emb["mrr_pct"]),
            "idioma_pct": res_emb["idioma_pct"],
            "codigo_pct": res_emb["codigo_pct"],
            "idioma_lat_ms": res_emb.get("idioma_lat_ms"),
            "idioma_frag_s": res_emb.get("idioma_frag_s"),
            "idioma_tok_s": res_emb.get("idioma_tok_s"),
            "codigo_lat_ms": res_emb.get("codigo_lat_ms"),
            "codigo_frag_s": res_emb.get("codigo_frag_s"),
            "codigo_tok_s": res_emb.get("codigo_tok_s"),
            "robustez_lat_ms": res_emb.get("robustez_lat_ms"),
            "robustez_frag_s": res_emb.get("robustez_frag_s"),
            "robustez_tok_s": res_emb.get("robustez_tok_s"),
            "tok_s_medio": res_emb.get("tok_s_medio"),
            "calidad_pct": res_emb.get("calidad_pct", precision_pct),
            "rendimiento_pct": res_emb.get("rendimiento_pct", 0.0),
            "eficiencia_pct": res_emb.get("eficiencia_pct", 85.0),
            "margen_coseno": res_emb["margen_coseno"],
            "emb_por_s": emb_por_s,
            "latencia_ms": res_emb["latencia_ms"],
            "latencia_p50_ms": res_emb.get("latencia_p50_ms", res_emb["latencia_ms"]),
            "latencia_p95_ms": res_emb.get("latencia_p95_ms", res_emb["latencia_ms"]),
            "dimensiones": res_emb["dimensiones"],
            "muestras": res_emb["muestras"],
            "docs_evaluados": res_emb.get("docs_evaluados", 0),
            "nivel_benchmark": res_emb.get("nivel_benchmark", nivel_norm),
            "version_benchmark": "2.0",
        }
        desglose_json = json.dumps(desglose, ensure_ascii=False)

        hw = self._obtener_hw()
        necesita_afinado = False
        with self.cache.sesion() as conn:
            cur = conn.execute(
                """
                UPDATE configuraciones_optimas
                SET precision_pct = ?, precision_desglose_json = ?, score_general = ?,
                    tok_s_medido = CASE WHEN ? > 0 THEN ? ELSE tok_s_medido END
                WHERE modelo_id = ? AND hash_hardware = ?;
                """,
                (precision_pct, desglose_json, score_general, emb_por_s, emb_por_s, target_id, hw.hash_hardware),
            )
            necesita_afinado = cur.rowcount == 0

        if necesita_afinado:
            try:
                menu_actions.afinar_modelo_automatico(self.cache, target_id, forzar=False)
            except Exception:
                pass

        with self.cache.sesion() as conn:
            if necesita_afinado:
                conn.execute(
                    """
                    UPDATE configuraciones_optimas
                    SET precision_pct = ?, precision_desglose_json = ?, score_general = ?,
                        tok_s_medido = CASE WHEN ? > 0 THEN ? ELSE tok_s_medido END
                    WHERE modelo_id = ? AND hash_hardware = ?;
                    """,
                    (precision_pct, desglose_json, score_general, emb_por_s, emb_por_s, target_id, hw.hash_hardware),
                )

            try:
                from datetime import datetime, timezone

                ahora_iso = datetime.now(timezone.utc).isoformat()
                ses_id = f"emb_{uuid.uuid4().hex[:8]}"
                cfg_id = f"{ses_id}_cfg"
                conn.execute(
                    "INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, ?, ?);",
                    (target_id, "local", f"{target_id}.gguf", "", "descargado"),
                )
                conn.execute(
                    """
                    INSERT INTO bench_sesiones (
                        id, modelo_id, sha256_modelo, hash_hardware, sha256_binario,
                        version_build, hash_perfil_barrido, hash_perfil_bateria,
                        objetivo, estado, inicio, fin
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        ses_id, target_id, "embedding_rag_web", hw.hash_hardware, "llama-server",
                        "b12823", "web_embedding", "web_embedding",
                        "embedding", "completada", ahora_iso, ahora_iso,
                    ),
                )
                args_cfg = json.dumps({"embedding": True, "ctx_size": 2048, "batch_size": 512})
                conn.execute(
                    """
                    INSERT INTO bench_configs (
                        id, sesion_id, hash_config, args_json, etapa, estado,
                        ram_pico_mb, vram_pico_mb, score, precision_pct
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (cfg_id, ses_id, uuid.uuid4().hex[:12], args_cfg, "fase4_embedding", "ok", 0.0, 0.0, score_general, precision_pct),
                )
                conn.execute(
                    """
                    INSERT INTO bench_ejecuciones (
                        config_id, escenario, rep, es_calentamiento,
                        prompt_n, predicted_n, pp_tok_s, tg_tok_s,
                        ttft_ms, latencia_total_ms, exito, calidad_pct
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        cfg_id, "embedding", 1, 0,
                        int(res_emb["muestras"]), int(res_emb["dimensiones"]),
                        emb_por_s, emb_por_s,
                        float(res_emb["latencia_ms"]), float(res_emb["latencia_ms"]),
                        1, precision_pct,
                    ),
                )
            except Exception:
                pass

        self._precision_desglose_cache[target_id] = desglose
        self._catalogo_cache = None
        self._registrar_metrica_global_modelo(
            target_id,
            precision={
                "precision_pct": precision_pct,
                "score_general": score_general,
                "tg_mediana": round(emb_por_s, 2),
                "desglose": desglose,
            },
        )
        ganadores = self._actualizar_ganadores_embedding()

        self._actualizar_progreso_calibracion(
            modelo_id=target_id,
            nombre=nombre_mod,
            estado="ok",
            paso=3,
            total_pasos=3,
            paso_texto="Completado",
            precision_pct=precision_pct,
            score_general=score_general,
            tg_mediana=emb_por_s,
        )
        self._consola(
            f"Embedding '{target_id}' listo: Top-1 {res_emb['top1_pct']:.0f}% · "
            f"Recall@3 {res_emb['recall3_pct']:.0f}% · MRR {res_emb['mrr_pct']:.0f}% · "
            f"Score {score_general:.1f}/100 · {emb_por_s:.1f} frag/s",
            "TESTS",
        )
        return {
            "ok": True,
            "modelo_id": target_id,
            "precision_pct": precision_pct,
            "score_general": score_general,
            "desglose": desglose,
            "emb_por_s": emb_por_s,
            "ganadores": ganadores,
        }

    def calibrar_embeddings_lote(
        self,
        modelos_ids: Optional[list[str]] = None,
        en_segundo_plano: bool = True,
        auto: bool = False,
        nivel: str = "quick",
        perfil: str = "rapido",
    ) -> dict[str, Any]:
        """Ejecuta los tests RAG (o Auto 2-en-1: Barrido + Tests RAG) de los embeddings en disco."""
        if modelos_ids is not None:
            objetivo = [str(m) for m in modelos_ids if str(m).strip()]
        else:
            locales = menu_actions.obtener_modelos_locales(self.cache)
            objetivo = [
                m["id"]
                for m in locales
                if self._es_modelo_embedding(m["id"])
            ]

        objetivo = list(dict.fromkeys(objetivo))
        if not objetivo:
            return {"ok": True, "iniciado": False, "modelos": []}

        for idx, mid in enumerate(objetivo):
            mod_def = CatalogoModelos.obtener_modelo(mid)
            nombre_base = mod_def.nombre_legible if mod_def else mid
            self._actualizar_progreso_calibracion(
                modelo_id=mid,
                nombre=f"Auto 2-en-1 · {nombre_base}" if auto else nombre_base,
                estado="en_cola",
                paso=0,
                total_pasos=6 if auto else 3,
                paso_texto="En cola para Auto 2-en-1 (Barrido -> Tests Embedding)..." if auto else "En cola...",
                reiniciar_si_inactivo=(idx == 0),
            )

        modo_desc = "Auto 2-en-1 (Barrido -> Tests RAG)" if auto else "tests RAG"
        self._consola(
            f"Encolando {len(objetivo)} embedding(s) para {modo_desc} Fase 4: {', '.join(objetivo)}",
            "TESTS",
        )

        def _lote() -> list[dict[str, Any]]:
            resultados: list[dict[str, Any]] = []
            for mid in objetivo:
                try:
                    if auto:
                        res_auto = self.ejecutar_auto_completo_modelo(
                            modelo_id=mid,
                            perfil=perfil,
                            nivel=nivel,
                            en_segundo_plano=False,
                        )
                        emb_res = res_auto.get("embedding") if isinstance(res_auto, dict) else None
                        if isinstance(emb_res, dict):
                            emb_res = dict(emb_res)
                            emb_res["sweep"] = res_auto.get("sweep")
                            resultados.append(emb_res)
                        else:
                            resultados.append(res_auto)
                    else:
                        resultados.append(self.calibrar_embedding(modelo_id=mid, nivel=nivel))
                except Exception as exc:
                    self._consola(
                        f"Embedding '{mid}' omitido por error en test: {self._traducir_error_modelo(exc)}",
                        "ERROR",
                    )
            return resultados

        if en_segundo_plano:
            threading.Thread(target=_lote, daemon=True).start()
            return {"ok": True, "iniciado": True, "auto": auto, "modelos": objetivo}
        res_sync = _lote()
        return {
            "ok": True,
            "iniciado": False,
            "auto": auto,
            "modelos": objetivo,
            "resultados": res_sync,
            "ganadores": self.obtener_ganadores_embedding(),
        }

    def obtener_ajuste_fino(self) -> dict[str, Any]:
        """Devuelve temperatura, prompt madre y preferencias del flujo con aviso si difieren de la base calibrada."""
        try:
            temp_raw = self.cache.obtener_preferencia("ajuste_temperatura", TEMPERATURA_BASE_CALIBRADA)
            temperatura = max(0.0, min(1.5, float(temp_raw)))
        except Exception:
            temperatura = TEMPERATURA_BASE_CALIBRADA
        loc_cfg = self.obtener_config_idioma_normativa()
        prompt_base = (
            "Eres un asistente de inteligencia artificial preciso y técnico que corre 100% en local "
            f"dentro del entorno bunkerizado GuarIdA. {loc_cfg['prompt_idioma']}"
        )
        prompt_raw = self.cache.obtener_preferencia("ajuste_prompt_madre", None)
        prompt_madre = str(prompt_raw).strip() if prompt_raw else prompt_base
        objetivo_uso = str(self.cache.obtener_preferencia("objetivo_uso", "equilibrado") or "equilibrado")
        pre_sel = self.cache.obtener_preferencia("modelos_preseleccionados", [])
        if not isinstance(pre_sel, list):
            pre_sel = []

        modificado_manual = (
            abs(temperatura - TEMPERATURA_BASE_CALIBRADA) > 0.01
            or (bool(prompt_raw) and prompt_madre != PROMPT_MADRE_DEFECTO and prompt_madre != prompt_base)
        )
        aviso = (
            "Has modificado la temperatura o el prompt madre manualmente; la precisión real en chat puede variar respecto a la calibrada en Fase 4."
            if modificado_manual
            else ""
        )
        return {
            "temperatura": round(temperatura, 2),
            "prompt_madre": prompt_madre,
            "temperatura_base": TEMPERATURA_BASE_CALIBRADA,
            "prompt_madre_base": PROMPT_MADRE_DEFECTO,
            "objetivo_uso": objetivo_uso,
            "modelos_preseleccionados": pre_sel,
            "modificado_manual": modificado_manual,
            "aviso_precision": aviso,
        }

    def guardar_ajuste_fino(
        self,
        temperatura: Optional[float] = None,
        prompt_madre: Optional[str] = None,
        objetivo_uso: Optional[str] = None,
        modelos_preseleccionados: Optional[list[str]] = None,
        restaurar_defecto: bool = False,
    ) -> dict[str, Any]:
        """Persiste ajustes finos manuales o restaura la base calibrada."""
        if restaurar_defecto:
            self.cache.guardar_preferencia("ajuste_temperatura", TEMPERATURA_BASE_CALIBRADA)
            self.cache.guardar_preferencia("ajuste_prompt_madre", PROMPT_MADRE_DEFECTO)
            self._consola("Ajuste fino restaurado a valores base calibrados.", "CONFIG")
        else:
            if temperatura is not None:
                temp_val = max(0.0, min(1.5, float(temperatura)))
                self.cache.guardar_preferencia("ajuste_temperatura", round(temp_val, 2))
                self._consola(f"Temperatura del modelo ajustada a {round(temp_val, 2)}.", "CONFIG")
            if prompt_madre is not None:
                pm_val = str(prompt_madre).strip() or PROMPT_MADRE_DEFECTO
                self.cache.guardar_preferencia("ajuste_prompt_madre", pm_val)
                self._consola("Prompt madre actualizado manualmente.", "CONFIG")
        if objetivo_uso is not None:
            obj_clean = str(objetivo_uso).strip() or "equilibrado"
            self.cache.guardar_preferencia("objetivo_uso", obj_clean)
            self._consola(f"Objetivo de uso actualizado a '{obj_clean}'.", "CONFIG")
        if modelos_preseleccionados is not None:
            lista_sel = [str(m) for m in modelos_preseleccionados if str(m).strip()]
            self.cache.guardar_preferencia("modelos_preseleccionados", lista_sel)
            resumen_sel = ", ".join(lista_sel) if lista_sel else "ninguno"
            self._consola(
                f"Selección Fase 2 guardada ({len(lista_sel)} modelo(s)): {resumen_sel}",
                "CONFIG",
            )
            self._asegurar_rag_clinico_si_aplica(lista_sel)
        return self.obtener_ajuste_fino()

    def _asegurar_rag_clinico_si_aplica(self, modelos_ids: list[str]) -> None:
        """Aprovisiona automaticamente el RAG curado de psicologia/psiquiatria si se elige un modelo clinico."""
        tiene_clinico = any(
            (m := CatalogoModelos.obtener_modelo(mid)) is not None and m.categoria == "clinico"
            for mid in modelos_ids
        )
        if not tiene_clinico:
            return
        self.modo_clinico_activo = True
        try:
            docs_existentes = self.rag_especialidades.listar_documentos("psicologia_psiquiatria")
            if not docs_existentes:
                self.aprovisionar_rag_especialidad("psicologia_psiquiatria")
        except Exception as exc:
            self._consola(f"Aviso al auto-aprovisionar RAG clinico: {exc}", "RAG")

    def obtener_recomendaciones_por_hardware(
        self, objetivo: str = "equilibrado"
    ) -> dict[str, Any]:
        """Clasifica modelos en Por debajo, Recomendado y Por encima con Qwen3, sin censura, idioma y cumplimiento."""
        hw = self._obtener_hw()
        loc_cfg = self.obtener_config_idioma_normativa()
        region_str = loc_cfg["region_normativa"]
        tokens_lang = [t.lower() for t in loc_cfg["tokens_lang"]]
        locales = {m["id"] for m in menu_actions.obtener_modelos_locales(self.cache)}
        vram_util = (
            float(hw.gtt_disponible_gb)
            if hw.tiene_aceleracion_gpu and hw.gtt_disponible_gb > 0
            else float(hw.ram_total_gb) * 0.5
        )
        techo_recomendado_gb = min(max(3.5, vram_util * 0.65), 7.5)
        obj = (objetivo or "equilibrado").strip().lower()

        por_debajo: list[dict[str, Any]] = []
        recomendado: list[dict[str, Any]] = []
        por_encima: list[dict[str, Any]] = []
        todos_items: list[dict[str, Any]] = []
        embeddings_conformes: list[dict[str, Any]] = []

        for mod in list(CatalogoModelos.MODELOS.values()):
            ev = ComparadorModelosHardware.evaluar_modelo_completo(
                mod.id, mod.tamano_gb, hw, self.cache
            )
            cump = self._evaluar_cumplimiento_modelo(mod, region_str)
            idiomas_low = (mod.idiomas_destacados or "").lower()
            soporta_idioma = any(tok in idiomas_low for tok in tokens_lang)

            item = {
                "id": mod.id,
                "nombre_legible": mod.nombre_legible,
                "categoria": mod.categoria,
                "tamano_gb": mod.tamano_gb,
                "cuantizacion": mod.cuantizacion,
                "idiomas_destacados": mod.idiomas_destacados,
                "soporta_idioma": soporta_idioma,
                "es_sin_censura": bool(mod.es_sin_censura),
                "cumplimiento": cump,
                "descripcion": mod.descripcion,
                "tok_s_estimado": ev.tok_s_estimado,
                "estrategia_vram": ev.estrategia_vram,
                "vram_requerida_4k_gb": ev.vram_requerida_4k_gb,
                "en_disco": mod.id in locales,
            }

            if mod.categoria == "embedding":
                if cump["estado"] == EstadoCumplimiento.CONFORME.value:
                    embeddings_conformes.append(item)
                continue

            prioridad = 0.0
            if soporta_idioma:
                prioridad += 2.0
            if obj == "codigo" and mod.categoria == "coder":
                prioridad += 2.0
            elif obj == "redaccion" and (mod.categoria == "redaccion" or getattr(mod, "es_escritor", False)):
                prioridad += 3.0
            elif obj == "redaccion" and mod.categoria == "chat":
                prioridad += 1.0
            elif obj == "clinico" and mod.categoria == "clinico":
                prioridad += 3.0
            elif obj in ("chat", "documentos") and mod.categoria == "chat":
                prioridad += 2.0
            elif obj == "equilibrado" and mod.categoria in ("chat", "coder"):
                prioridad += 1.5
            if "qwen3" in mod.id.lower():
                prioridad += 1.5
            item["_prio"] = prioridad
            todos_items.append(item)

            if ev.estrategia_vram in ("OFFLOAD_PARCIAL", "CPU_PURO") or ev.vram_requerida_4k_gb > vram_util or mod.tamano_gb > techo_recomendado_gb:
                por_encima.append(item)
            elif mod.tamano_gb <= 2.1 and ev.estrategia_vram == "GPU_COMPLETO":
                por_debajo.append(item)
            else:
                recomendado.append(item)

        def _ordenar(lista: list[dict[str, Any]], desc_tam: bool = False, limite: int = 5) -> list[dict[str, Any]]:
            lista.sort(
                key=lambda x: (-x["_prio"], -x["tamano_gb"] if desc_tam else x["tamano_gb"], -x["tok_s_estimado"])
            )
            return lista[:limite]

        res_debajo = _ordenar(por_debajo, desc_tam=True, limite=4)
        res_rec = _ordenar(recomendado, desc_tam=False, limite=5)
        res_encima = _ordenar(por_encima, desc_tam=False, limite=4)

        # Garantizar al menos 1 Qwen3 destacado en Recomendado si encaja en el equipo
        if not any("qwen3" in x["id"].lower() for x in res_rec):
            qwen3_cands = [x for x in todos_items if "qwen3" in x["id"].lower() and x["tamano_gb"] <= techo_recomendado_gb]
            if qwen3_cands:
                qwen3_cands.sort(key=lambda x: x["tamano_gb"])
                res_rec.insert(0, qwen3_cands[0])

        # Garantizar al menos 1 modelo sin censura visible en Recomendado/Por debajo
        sin_censura_all = [x for x in todos_items if x["es_sin_censura"]]
        if sin_censura_all and not any(x["es_sin_censura"] for x in (res_debajo + res_rec + res_encima)):
            res_rec.append(sin_censura_all[0])

        for grupo in (res_debajo, res_rec, res_encima):
            for x in grupo:
                x.pop("_prio", None)

        return {
            "objetivo": obj,
            "idioma": loc_cfg["idioma"],
            "region_normativa": region_str,
            "normativa_descripcion": loc_cfg["normativa_descripcion"],
            "vram_util_gb": round(vram_util, 1),
            "hardware_resumen": f"{hw.nombre_gpu_principal} ({hw.tipo_gpu_principal}) · {hw.ram_total_gb:.0f} GB RAM · {vram_util:.1f} GB VRAM/GTT",
            "por_debajo": res_debajo,
            "recomendado": res_rec,
            "por_encima": res_encima,
            "sin_censura_disponibles": [x["id"] for x in sin_censura_all],
            "modelo_coordinador_ligero": {
                "id": "qwen2.5-0.5b-chat-q4",
                "nombre": "Qwen2.5 0.5B (Coordinador Ultraligero)",
                "rol": "Comunicación rápida con el usuario y enrutamiento a modelos especialistas (Chat, Coder, Visión/OCR, Audio, Imagen).",
            },
            "embeddings_conformes": embeddings_conformes,
        }

    def archivar_modelo_descartado(
        self, modelo_id: str, motivo: str = ""
    ) -> dict[str, Any]:
        """Guarda métricas/configuración en SQLite y elimina el .gguf del disco para liberar espacio."""
        mid = str(modelo_id or "").strip()
        if not mid:
            raise ValueError("Se requiere 'modelo_id'.")

        if self.modelo_activo_id == mid:
            self.detener_motor()

        locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(self.cache)}
        mb_liberados = 0.0
        ruta_loc = ""
        if mid in locales:
            ruta_loc = str(locales[mid].get("ruta_local") or "")
            mb_liberados = float(locales[mid].get("tamano_mb") or 0.0)
            if not self.cache.obtener_modelo(mid):
                from guarida_manager.cache import ModeloRegistro

                def_m = CatalogoModelos.obtener_modelo(mid)
                self.cache.guardar_modelo(
                    ModeloRegistro(
                        id=mid,
                        repo_hf=def_m.repo_hf if def_m else "local",
                        filename=def_m.filename if def_m else Path(ruta_loc).name,
                        ruta_local=ruta_loc,
                        estado="descargado",
                        motivo_descarte=motivo or None,
                    )
                )

        if motivo and self.cache.obtener_modelo(mid):
            with self.cache.sesion() as conn:
                conn.execute("UPDATE modelos SET motivo_descarte = ? WHERE id = ?;", (motivo, mid))

        ok = DescargadorModelos(gestor_cache=self.cache).archivar_modelo_sin_archivo(mid)
        if not ok and ruta_loc:
            p = Path(ruta_loc)
            if p.is_file():
                try:
                    p.unlink()
                    ok = True
                except OSError:
                    pass

        self._invalidar_caches_modelos()
        self._consola(
            f"Modelo '{mid}' archivado en SQLite ({round(mb_liberados, 1)} MB liberados del disco).",
            "LIMPIEZA",
        )
        return {
            "ok": bool(ok),
            "modelo_id": mid,
            "mb_liberados": round(mb_liberados, 1),
            "estado": "archivado_sin_archivo",
        }

    def seleccionar_ruta_nativa(self, modo: str = "folder") -> dict[str, Any]:
        """Abre el explorador nativo de Windows (carpeta, archivos o modelo .gguf) sin ventana de consola."""
        modo_norm = (modo or "folder").strip().lower()
        if modo_norm not in ("folder", "files", "gguf"):
            raise ValueError("Modo inválido; usa 'folder', 'files' o 'gguf'.")
        if os.name != "nt":
            raise RuntimeError("El selector gráfico nativo solo está disponible en Windows.")

        etiqueta_modo = "modelo .gguf" if modo_norm == "gguf" else ("archivos" if modo_norm == "files" else "carpeta")
        self._consola(f"Abriendo selector nativo de {etiqueta_modo}...", "SISTEMA")
        if modo_norm == "folder":
            ps_script = (
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$f = New-Object System.Windows.Forms.Form; $f.TopMost = $true; $f.StartPosition = 'Manual'; $f.Location = New-Object System.Drawing.Point(-32000,-32000); $f.ShowInTaskbar = $false; "
                "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
                "$d.Description = 'Selecciona la carpeta de tu proyecto o documentos'; "
                "$d.ShowNewFolderButton = $true; "
                "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.SelectedPath }; "
                "$f.Dispose()"
            )
        elif modo_norm == "gguf":
            ps_script = (
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$f = New-Object System.Windows.Forms.Form; $f.TopMost = $true; $f.StartPosition = 'Manual'; $f.Location = New-Object System.Drawing.Point(-32000,-32000); $f.ShowInTaskbar = $false; "
                "$d = New-Object System.Windows.Forms.OpenFileDialog; "
                "$d.Title = 'Selecciona un modelo GGUF descargado (.gguf)'; "
                "$d.Multiselect = $false; "
                "$d.Filter = 'Modelos GGUF (*.gguf)|*.gguf|Todos los archivos|*.*'; "
                "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.FileName }; "
                "$f.Dispose()"
            )
        else:
            ps_script = (
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$f = New-Object System.Windows.Forms.Form; $f.TopMost = $true; $f.StartPosition = 'Manual'; $f.Location = New-Object System.Drawing.Point(-32000,-32000); $f.ShowInTaskbar = $false; "
                "$d = New-Object System.Windows.Forms.OpenFileDialog; "
                "$d.Title = 'Selecciona uno o varios archivos para tu proyecto'; "
                "$d.Multiselect = $true; "
                "$d.Filter = 'Documentos y Código|*.py;*.js;*.ts;*.md;*.txt;*.pdf;*.docx;*.json;*.yaml;*.yml;*.sql;*.html;*.css|Todos los archivos|*.*'; "
                "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { $d.FileNames | ForEach-Object { Write-Output $_ } }; "
                "$f.Dispose()"
            )

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-STA", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            creationflags=creationflags,
        )
        lineas = [l.strip() for l in (proc.stdout or "").splitlines() if l.strip()]
        if not lineas:
            self._consola("Selección de ruta cancelada por el usuario.", "SISTEMA")
            return {"ok": False, "cancelado": True}

        if modo_norm in ("folder", "gguf"):
            ruta = lineas[0]
            self._consola(f"{'Archivo GGUF' if modo_norm == 'gguf' else 'Carpeta'} seleccionado: {ruta}", "SISTEMA")
            return {
                "ok": True,
                "modo": modo_norm,
                "ruta": ruta,
                "nombre_sugerido": (Path(ruta).stem if modo_norm == "gguf" else Path(ruta).name) or "Modelo",
            }

        archivos_validos = [Path(p) for p in lineas if Path(p).is_file()]
        if not archivos_validos:
            return {"ok": False, "cancelado": True}

        base_name = archivos_validos[0].stem if len(archivos_validos) == 1 else f"Archivos_{len(archivos_validos)}"
        slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in base_name)[:32] or "coleccion"
        dest_dir = DIRECTORIO_RAIZ_GUARIDA / "colecciones" / f"{slug}_{uuid.uuid4().hex[:6]}"
        dest_dir.mkdir(parents=True, exist_ok=True)
        copiados: list[str] = []
        for src in archivos_validos:
            dst = dest_dir / src.name
            shutil.copy2(src, dst)
            copiados.append(src.name)

        return {
            "ok": True,
            "modo": "files",
            "ruta": str(dest_dir),
            "archivos": copiados,
            "archivos_rutas": [str(dest_dir / n) for n in copiados],
            "nombre_sugerido": archivos_validos[0].stem if len(archivos_validos) == 1 else f"Colección ({len(copiados)} archivos)",
        }

    def obtener_libro_fases(self) -> dict[str, Any]:
        """Devuelve el estado del libro secuencial de 5 fases con bloqueos y resúmenes reales."""
        hw = self._obtener_hw()
        persistido = self.cache.obtener_estado_fases()
        ajuste = self.obtener_ajuste_fino()
        todos_locales = menu_actions.obtener_modelos_locales(self.cache)
        locales = [
            m for m in todos_locales
            if CatalogoModelos.obtener_modelo(m["id"]) is None
            or CatalogoModelos.obtener_modelo(m["id"]).categoria != "embedding"
        ]
        embeddings_locales = [
            m for m in todos_locales
            if CatalogoModelos.obtener_modelo(m["id"]) is not None
            and CatalogoModelos.obtener_modelo(m["id"]).categoria == "embedding"
        ]
        llama_ok = bool(GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server"))
        calibrados = []
        for m in locales:
            opt = self.cache.obtener_configuracion_optima(m["id"], hw.hash_hardware)
            if opt and opt.get("precision_pct") is not None:
                calibrados.append(m["id"])

        resumen_modelos = f"{len(locales)} gen." + (
            f" + {len(embeddings_locales)} emb." if embeddings_locales else ""
        )
        definiciones = [
            (1, "Hardware y Descargas", "Analiza tu hardware, instala llama-server y descarga los modelos recomendados.", llama_ok and len(locales) >= 1, "Instala llama-server y descarga al menos 1 modelo generativo.", f"{hw.nombre_gpu_principal} · {resumen_modelos} en disco"),
            (2, "Afinamiento y Tests", "Mide velocidad, contexto y precisión desglosada (Auto 3 en 1).", len(calibrados) >= 1, "Ejecuta los tests de precisión en al menos 1 modelo descargado.", f"{len(calibrados)} modelo(s) calibrado(s)"),
            (3, "Bunkerizado", "Verifica modo 100% offline, privacidad RGPD y acceso remoto.", True, "", f"{'Búnker cerrado' if self.modo_bunker_cerrado else 'Búnker abierto'} · Privacidad: {self.proyectos.sanitizador.modo}"),
            (4, "Chat y Entorno IDE", "Chatea en local con tus archivos y explora el grafo AST de dependencias.", True, "", f"{len(self.proyectos.listar_proyectos())} proyecto(s) · Grafo AST listo"),
            (5, "Agentes, Memoria y Descartes", "Memoria inmutable, roles, Worker, OAuth2 y limpieza/descartes de disco.", True, "", f"{resumen_modelos} en disco · Roles y memoria"),
        ]

        max_contigua = 0
        for num, _, _, _, _, _ in definiciones:
            if persistido.get(num, {}).get("completada"):
                max_contigua = num
            else:
                break
        fase_actual = min(5, max_contigua + 1)

        fases_out: list[dict[str, Any]] = []
        for num, titulo, desc, req_ok, motivo_bloq, resumen_vivo in definiciones:
            reg = persistido.get(num, {})
            comp = bool(reg.get("completada"))
            desbloqueada = num <= fase_actual
            fases_out.append(
                {
                    "num": num,
                    "titulo": titulo,
                    "descripcion": desc,
                    "completada": comp,
                    "desbloqueada": desbloqueada,
                    "es_actual": num == fase_actual,
                    "requisitos_ok": bool(req_ok),
                    "motivo_bloqueo": "" if req_ok else motivo_bloq,
                    "resumen": reg.get("resumen") or (resumen_vivo if comp or num <= fase_actual else ""),
                    "resumen_vivo": resumen_vivo,
                    "datos": reg.get("datos") or {},
                }
            )

        return {
            "fases": fases_out,
            "fase_actual": fase_actual,
            "completadas_count": sum(1 for f in fases_out if f["completada"]),
            "total_fases": 5,
        }

    def completar_fase_libro(
        self,
        fase_num: int,
        resumen: Optional[str] = None,
        datos: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Marca una fase del libro como completada validando orden secuencial y requisitos."""
        num = int(fase_num)
        if num < 1 or num > 5:
            raise ValueError("Número de fase inválido (debe estar entre 1 y 5).")

        estado = self.obtener_libro_fases()
        if num > 1:
            prev = estado["fases"][num - 2]
            if not prev["completada"]:
                raise ValueError(f"Debes completar primero la Fase {num - 1} ({prev['titulo']}) antes de avanzar.")

        actual = estado["fases"][num - 1]
        if not actual["requisitos_ok"]:
            raise ValueError(actual["motivo_bloqueo"] or f"Faltan requisitos para completar la Fase {num}.")

        resumen_final = (resumen or "").strip() or actual["resumen_vivo"] or f"Fase {num} completada"
        self.cache.guardar_estado_fase(num, True, resumen=resumen_final, datos=datos or {})
        self._consola(f"Fase {num} completada ({actual['titulo']}) · {resumen_final}", "FASE")
        return self.obtener_libro_fases()

    def listar_herramientas_bunker(self) -> list[dict[str, Any]]:
        """Devuelve el estado de todas las herramientas del búnker (llama-server, git, ripgrep, cloudflared)."""
        estados = GestorHerramientasBunker.verificar_todas_herramientas()
        return [
            {
                "id": e.id,
                "nombre": e.nombre,
                "instalada": bool(e.instalada),
                "es_critica": bool(e.es_critica),
                "ruta": str(e.ruta) if e.ruta else None,
                "version": e.version,
                "descripcion": e.descripcion,
            }
            for e in estados
        ]

    def descargar_herramienta_bunker(self, herramienta_id: str, forzar: bool = False) -> dict[str, Any]:
        """Descarga y despliega una herramienta concreta o todas las faltantes ('all')."""
        hid = str(herramienta_id or "").strip()
        if not hid:
            raise ValueError("Se requiere 'herramienta_id'.")
        if hid in ("llama-server", "all"):
            self._liberar_binarios_llama_en_uso()

        def _make_cb(tool_name: str, disp_name: str):
            ultimo_pct = [-15.0]

            def _cb(msg: str, pct: float) -> None:
                p = round(float(pct or 0.0), 1)
                desc_mb, tot_mb = self._extraer_mb_progreso(msg)
                self._registrar_trabajo_descarga(
                    job_id=tool_name,
                    nombre=disp_name,
                    tipo="herramienta",
                    estado="descargando",
                    pct=p,
                    mensaje=str(msg or ""),
                    tamano_total_mb=tot_mb,
                    descargado_mb=desc_mb,
                )
                if p - ultimo_pct[0] >= 15.0 or p >= 100.0:
                    ultimo_pct[0] = p
                    self._consola(f"Herramienta [{tool_name}] {p:.0f}% · {msg}", "DESCARGA")

            return _cb

        if hid == "all":
            self._consola("Comprobando y descargando herramientas del búnker...", "DESCARGA")
            faltantes = [est for est in GestorHerramientasBunker.verificar_todas_herramientas() if not est.instalada]
            for idx, est in enumerate(faltantes):
                self._registrar_trabajo_descarga(
                    job_id=est.id,
                    nombre=est.nombre,
                    tipo="herramienta",
                    estado="en_cola",
                    pct=0.0,
                    mensaje="En cola...",
                    reiniciar_si_inactivo=(idx == 0),
                )
            descargadas: list[str] = []
            for est in faltantes:
                self._consola(f"Descargando herramienta '{est.id}'...", "DESCARGA")
                self._registrar_trabajo_descarga(
                    job_id=est.id,
                    nombre=est.nombre,
                    tipo="herramienta",
                    estado="descargando",
                    pct=0.0,
                    mensaje="Conectando...",
                )
                try:
                    ruta_t = GestorHerramientasBunker.descargar_y_desplegar(
                        est.id,
                        callback_progreso=_make_cb(est.id, est.nombre),
                        gestor_cache=self.cache,
                    )
                    if est.id == "github-token-manager":
                        try:
                            configurar_gtm_automatico()
                        except Exception:
                            pass
                    self._registrar_trabajo_descarga(
                        job_id=est.id,
                        nombre=est.nombre,
                        tipo="herramienta",
                        estado="ok",
                        pct=100.0,
                        mensaje="Lista en búnker",
                    )
                    self._consola(f"Herramienta '{est.id}' lista en {ruta_t}", "DESCARGA")
                    descargadas.append(est.id)
                except Exception as exc:
                    self._registrar_trabajo_descarga(
                        job_id=est.id,
                        nombre=est.nombre,
                        tipo="herramienta",
                        estado="error",
                        pct=0.0,
                        mensaje=str(exc),
                    )
                    self._consola(f"Error descargando herramienta '{est.id}': {exc}", "ERROR")
                    if est.es_critica:
                        raise
            return {
                "ok": True,
                "herramienta_id": "all",
                "descargadas": descargadas,
                "herramientas": self.listar_herramientas_bunker(),
            }
        herr_def = GestorHerramientasBunker.HERRAMIENTAS.get(hid)
        disp_h = herr_def.nombre if herr_def else hid
        self._consola(f"Descargando herramienta '{hid}'...", "DESCARGA")
        self._registrar_trabajo_descarga(
            job_id=hid,
            nombre=disp_h,
            tipo="herramienta",
            estado="descargando",
            pct=0.0,
            mensaje="Conectando...",
            reiniciar_si_inactivo=True,
        )
        try:
            ruta = GestorHerramientasBunker.descargar_y_desplegar(
                hid,
                callback_progreso=_make_cb(hid, disp_h),
                gestor_cache=self.cache,
                forzar=forzar,
            )
            self._registrar_trabajo_descarga(
                job_id=hid,
                nombre=disp_h,
                tipo="herramienta",
                estado="ok",
                pct=100.0,
                mensaje="Lista en búnker",
            )
            self._consola(f"Herramienta '{hid}' lista en {ruta}", "DESCARGA")
            if not self.modo_bunker_cerrado:
                try:
                    self._ultimas_actualizaciones = self.comprobar_actualizaciones_sistema()
                except Exception:
                    self._ultimas_actualizaciones = None
            else:
                self._ultimas_actualizaciones = None
            return {
                "ok": True,
                "herramienta_id": hid,
                "ruta_local": str(ruta),
                "herramientas": self.listar_herramientas_bunker(),
            }
        except Exception as exc:
            self._registrar_trabajo_descarga(
                job_id=hid,
                nombre=disp_h,
                tipo="herramienta",
                estado="error",
                pct=0.0,
                mensaje=str(exc),
            )
            self._consola(f"Error descargando herramienta '{hid}': {exc}", "ERROR")
            raise

    @staticmethod
    def _extraer_mb_progreso(msg: str) -> tuple[Optional[float], Optional[float]]:
        """Extrae (descargado_mb, total_mb) de mensajes tipo '120.5/2500.0 MB'."""
        texto = str(msg or "")
        m_pair = re.search(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*MB", texto, re.IGNORECASE)
        if m_pair:
            return round(float(m_pair.group(1)), 1), round(float(m_pair.group(2)), 1)
        m_one = re.search(r"(\d+(?:\.\d+)?)\s*MB", texto, re.IGNORECASE)
        if m_one:
            return round(float(m_one.group(1)), 1), None
        return None, None

    def _registrar_trabajo_descarga(
        self,
        job_id: str,
        nombre: str,
        tipo: str,
        estado: str,
        pct: float,
        mensaje: str,
        tamano_total_mb: Optional[float] = None,
        descargado_mb: Optional[float] = None,
        reiniciar_si_inactivo: bool = False,
    ) -> None:
        ahora = time.monotonic()
        with self._lock_descargas:
            if reiniciar_si_inactivo:
                hay_activos = any(
                    t.get("estado") in ("descargando", "en_cola")
                    for t in self._descargas_activas.values()
                )
                if not hay_activos:
                    self._descargas_activas.clear()
                    self._lote_descarga_inicio_ts = ahora

            if self._lote_descarga_inicio_ts is None:
                self._lote_descarga_inicio_ts = ahora

            prev = self._descargas_activas.get(job_id)
            if prev:
                orden = prev.get("orden", 0)
                iniciado_ts = prev.get("iniciado_ts")
            else:
                self._orden_descarga += 1
                orden = self._orden_descarga
                iniciado_ts = None

            if estado == "descargando" and iniciado_ts is None:
                iniciado_ts = ahora
            elif estado == "descargando" and prev and prev.get("estado") == "en_cola":
                iniciado_ts = ahora

            total_mb = float(tamano_total_mb or 0.0)
            if total_mb <= 0.0 and prev:
                total_mb = float(prev.get("tamano_total_mb") or 0.0)
            if total_mb <= 0.0 and tipo == "modelo":
                mod_def = CatalogoModelos.obtener_modelo(job_id)
                if mod_def and mod_def.tamano_gb > 0:
                    total_mb = round(float(mod_def.tamano_gb) * 1024.0, 1)

            pct_limpio = round(max(0.0, min(100.0, float(pct or 0.0))), 1)
            if estado == "ok":
                pct_limpio = 100.0
                desc_mb = round(total_mb, 1) if total_mb > 0 else float(prev.get("descargado_mb") or 0.0 if prev else 0.0)
            elif descargado_mb is not None:
                desc_mb = round(float(descargado_mb), 1)
            elif total_mb > 0 and pct_limpio > 0:
                desc_mb = round(total_mb * (pct_limpio / 100.0), 1)
            else:
                desc_mb = float(prev.get("descargado_mb") or 0.0) if prev else 0.0

            vel_mb_s = float(prev.get("velocidad_mb_s") or 0.0) if prev else 0.0
            if estado == "descargando" and iniciado_ts is not None and desc_mb > 0:
                elapsed = max(0.0, ahora - float(iniciado_ts))
                if elapsed >= 0.3:
                    vel_mb_s = round(desc_mb / elapsed, 2)

            eta_s: Optional[float] = None
            if estado == "ok":
                eta_s = 0.0
            elif estado == "descargando" and total_mb > desc_mb and vel_mb_s > 0.01:
                eta_s = round((total_mb - desc_mb) / vel_mb_s, 1)

            self._descargas_activas[job_id] = {
                "modelo_id": job_id,
                "nombre": nombre or job_id,
                "tipo": tipo,
                "estado": estado,
                "pct": pct_limpio,
                "mensaje": str(mensaje or ""),
                "descargado_mb": desc_mb,
                "tamano_total_mb": round(total_mb, 1),
                "velocidad_mb_s": vel_mb_s,
                "eta_segundos": eta_s,
                "orden": orden,
                "iniciado_ts": iniciado_ts,
            }

    def obtener_progreso_descargas(self) -> dict[str, Any]:
        """Devuelve el progreso en vivo de las descargas de modelos/herramientas y su ETA."""
        with self._lock_descargas:
            crudos = sorted(
                (dict(v) for v in self._descargas_activas.values()),
                key=lambda x: x.get("orden", 0),
            )
            lote_inicio = self._lote_descarga_inicio_ts

        trabajos = [
            {
                "modelo_id": t["modelo_id"],
                "nombre": t.get("nombre") or t["modelo_id"],
                "tipo": t.get("tipo") or "modelo",
                "estado": t["estado"],
                "pct": t["pct"],
                "mensaje": t["mensaje"],
                "descargado_mb": round(float(t.get("descargado_mb") or 0.0), 1),
                "tamano_total_mb": round(float(t.get("tamano_total_mb") or 0.0), 1),
                "velocidad_mb_s": round(float(t.get("velocidad_mb_s") or 0.0), 2),
                "eta_segundos": t.get("eta_segundos"),
            }
            for t in crudos
        ]
        activas = any(t["estado"] in ("descargando", "en_cola") for t in trabajos)
        actual = next((t for t in trabajos if t["estado"] == "descargando"), None)
        if actual is None:
            actual = next((t for t in trabajos if t["estado"] == "en_cola"), None)

        en_cola = sum(1 for t in trabajos if t["estado"] == "en_cola")
        pendientes = sum(1 for t in trabajos if t["estado"] in ("descargando", "en_cola"))
        completadas = sum(1 for t in trabajos if t["estado"] == "ok")
        errores = sum(1 for t in trabajos if t["estado"] == "error")
        descargado_total_mb = round(sum(t["descargado_mb"] for t in trabajos), 1)
        total_mb = round(sum(t["tamano_total_mb"] for t in trabajos), 1)

        if total_mb > 0:
            pct_global = round(min(100.0, (descargado_total_mb / total_mb) * 100.0), 1)
        elif trabajos:
            pct_global = round(sum(t["pct"] for t in trabajos) / len(trabajos), 1)
        else:
            pct_global = 0.0

        vel_ref = float(actual["velocidad_mb_s"]) if actual else 0.0
        if vel_ref <= 0.01 and lote_inicio is not None and descargado_total_mb > 0:
            elapsed_lote = max(0.0, time.monotonic() - float(lote_inicio))
            if elapsed_lote >= 0.3:
                vel_ref = round(descargado_total_mb / elapsed_lote, 2)

        eta_actual_s = actual["eta_segundos"] if actual else None
        if not activas:
            eta_total_s: Optional[float] = 0.0 if trabajos else None
        elif total_mb > descargado_total_mb and vel_ref > 0.01:
            eta_total_s = round((total_mb - descargado_total_mb) / vel_ref, 1)
        else:
            eta_total_s = None

        return {
            "activas": activas,
            "trabajos": trabajos,
            "resumen": {
                "actual": actual,
                "en_cola": en_cola,
                "pendientes": pendientes,
                "completadas": completadas,
                "errores": errores,
                "total_trabajos": len(trabajos),
                "descargado_mb": descargado_total_mb,
                "total_mb": total_mb,
                "pct_global": pct_global,
                "velocidad_mb_s": round(vel_ref, 2),
                "eta_actual_s": eta_actual_s,
                "eta_total_s": eta_total_s,
            },
        }

    def _ejecutar_descarga_modelo_sync(self, modelo_id: str) -> dict[str, Any]:
        loc_cfg = self.obtener_config_idioma_normativa()
        reg_s = loc_cfg["region_normativa"]
        if reg_s == "GLOBAL":
            region_enum = RegionNormativa.GLOBAL
        elif reg_s == "UK":
            region_enum = RegionNormativa.UK
        else:
            region_enum = RegionNormativa.ES_EU
        ultimo_pct_log = [-10.0]
        mod_def = CatalogoModelos.obtener_modelo(modelo_id)
        nombre_mod = mod_def.nombre_legible if mod_def else modelo_id

        with self._lock_descargas:
            if modelo_id in self._descargas_en_ejecucion:
                self._consola(
                    f"Descarga de '{modelo_id}' ya está en curso; omitiendo duplicado.",
                    "DESCARGA",
                )
                return {"ok": True, "modelo_id": modelo_id, "duplicada": True}
            self._descargas_en_ejecucion.add(modelo_id)

        def _cb(msg: str, pct: float) -> None:
            p = round(float(pct or 0.0), 1)
            desc_mb, tot_mb = self._extraer_mb_progreso(msg)
            self._registrar_trabajo_descarga(
                job_id=modelo_id,
                nombre=nombre_mod,
                tipo="modelo",
                estado="descargando",
                pct=p,
                mensaje=str(msg or ""),
                tamano_total_mb=tot_mb,
                descargado_mb=desc_mb,
            )
            if p - ultimo_pct_log[0] >= 10.0 or p >= 100.0:
                ultimo_pct_log[0] = p
                self._consola(f"Descarga [{modelo_id}] {p:.0f}% · {msg}", "DESCARGA")

        cancelado_antes = False
        with self._lock_descargas:
            if modelo_id in self._descargas_canceladas:
                self._descargas_canceladas.discard(modelo_id)
                self._descargas_en_ejecucion.discard(modelo_id)
                cancelado_antes = True
        if cancelado_antes:
            self._registrar_trabajo_descarga(
                job_id=modelo_id,
                nombre=nombre_mod,
                tipo="modelo",
                estado="cancelado",
                pct=0.0,
                mensaje="Cancelado por el usuario",
            )
            return {"ok": False, "cancelado": True, "modelo_id": modelo_id}

        self._consola(f"Iniciando descarga de '{modelo_id}' ({region_enum.value})...", "DESCARGA")
        self._registrar_trabajo_descarga(
            job_id=modelo_id,
            nombre=nombre_mod,
            tipo="modelo",
            estado="descargando",
            pct=0.0,
            mensaje="Conectando...",
            reiniciar_si_inactivo=True,
        )
        try:
            dm = DescargadorModelos(gestor_cache=self.cache)
            cancel_fn = lambda: modelo_id in self._descargas_canceladas
            try:
                ruta = dm.descargar_modelo(
                    modelo_id,
                    region=region_enum,
                    callback_progreso=_cb,
                    permitir_inseguro=False,
                    debe_cancelar=cancel_fn,
                )
            except TypeError:
                ruta = dm.descargar_modelo(
                    modelo_id,
                    region=region_enum,
                    callback_progreso=_cb,
                    permitir_inseguro=False,
                )
            self._consola(f"Calculando parámetros óptimos para '{modelo_id}'...", "TESTS")
            reg = menu_actions.afinar_modelo_automatico(
                self.cache, modelo_id, ruta_local=ruta, forzar=False
            )
            self._invalidar_caches_modelos()
            self._registrar_trabajo_descarga(
                job_id=modelo_id,
                nombre=nombre_mod,
                tipo="modelo",
                estado="ok",
                pct=100.0,
                mensaje="Completado en disco",
            )
            self._consola(f"Modelo '{modelo_id}' descargado y listo en {ruta}", "DESCARGA")
            return {
                "ok": True,
                "modelo_id": modelo_id,
                "ruta_local": str(ruta),
                "afinamiento": asdict(reg),
            }
        except DescargaCanceladaError as exc:
            self._registrar_trabajo_descarga(
                job_id=modelo_id,
                nombre=nombre_mod,
                tipo="modelo",
                estado="cancelado",
                pct=0.0,
                mensaje="Cancelado por el usuario",
            )
            self._consola(f"Descarga cancelada por el usuario: '{modelo_id}'", "DESCARGA")
            return {"ok": False, "cancelado": True, "modelo_id": modelo_id, "mensaje": str(exc)}
        except Exception as exc:
            self._registrar_trabajo_descarga(
                job_id=modelo_id,
                nombre=nombre_mod,
                tipo="modelo",
                estado="error",
                pct=0.0,
                mensaje=str(exc),
            )
            self._consola(f"Error descargando '{modelo_id}': {exc}", "ERROR")
            raise
        finally:
            with self._lock_descargas:
                self._descargas_en_ejecucion.discard(modelo_id)
                self._descargas_canceladas.discard(modelo_id)

    def cancelar_descarga(self, modelo_id: str) -> dict[str, Any]:
        """Solicita la cancelacion inmediata de una descarga en cola o en ejecucion."""
        mid = str(modelo_id or "").strip()
        if not mid:
            raise ValueError("Se requiere 'modelo_id' para cancelar la descarga.")
        with self._lock_descargas:
            job = self._descargas_activas.get(mid)
            if not job:
                return {"ok": False, "modelo_id": mid, "motivo": "no_encontrada"}
            self._descargas_canceladas.add(mid)
            estado_prev = job.get("estado")
            if estado_prev in ("en_cola", "descargando"):
                job["estado"] = "cancelado"
                job["mensaje"] = "Cancelado por el usuario"
                job["actualizado_ts"] = time.time()
        self._consola(f"Cancelacion solicitada para descarga '{mid}' (previo={estado_prev}).", "DESCARGA")
        return {"ok": True, "modelo_id": mid, "estado": "cancelado"}

    def descargar_modelo(self, modelo_id: str, en_segundo_plano: bool = False) -> dict[str, Any]:
        """Descarga un modelo del catálogo (síncrono o en segundo plano con progreso vivo)."""
        if not modelo_id:
            raise ValueError("Se requiere 'modelo_id'.")
        if en_segundo_plano:
            with self._lock_descargas:
                prev = self._descargas_activas.get(modelo_id)
                if (
                    modelo_id in self._descargas_en_ejecucion
                    or (prev and prev.get("estado") in ("descargando", "en_cola"))
                ):
                    return {"ok": True, "iniciado": True, "modelo_id": modelo_id, "duplicada": True}
            mod_def = CatalogoModelos.obtener_modelo(modelo_id)
            self._registrar_trabajo_descarga(
                job_id=modelo_id,
                nombre=mod_def.nombre_legible if mod_def else modelo_id,
                tipo="modelo",
                estado="en_cola",
                pct=0.0,
                mensaje="En cola...",
                reiniciar_si_inactivo=True,
            )

            def _worker() -> None:
                try:
                    self._ejecutar_descarga_modelo_sync(modelo_id)
                except Exception:
                    pass

            threading.Thread(target=_worker, daemon=True).start()
            return {"ok": True, "iniciado": True, "modelo_id": modelo_id}
        return self._ejecutar_descarga_modelo_sync(modelo_id)

    def descargar_embeddings_conformes(self, en_segundo_plano: bool = False) -> dict[str, Any]:
        """Descarga todos los modelos de embeddings conformes con la normativa de la región activa."""
        loc_cfg = self.obtener_config_idioma_normativa()
        region_str = loc_cfg["region_normativa"]
        conformes = [
            mod.id
            for mod in list(CatalogoModelos.MODELOS.values())
            if mod.categoria == "embedding"
            and self._evaluar_cumplimiento_modelo(mod, region_str)["estado"] == EstadoCumplimiento.CONFORME.value
        ]

        def _lote() -> list[str]:
            ok_ids: list[str] = []
            for mid in conformes:
                try:
                    self._ejecutar_descarga_modelo_sync(mid)
                    ok_ids.append(mid)
                except Exception:
                    pass
            return ok_ids

        if en_segundo_plano:
            with self._lock_descargas:
                ya_activos = {
                    mid
                    for mid, job in self._descargas_activas.items()
                    if job.get("estado") in ("descargando", "en_cola")
                } | set(self._descargas_en_ejecucion)
            conformes = [mid for mid in conformes if mid not in ya_activos]
            if not conformes:
                return {
                    "ok": True,
                    "iniciado": False,
                    "region": region_str,
                    "modelos": [],
                }
            self._consola(
                f"Encolando {len(conformes)} embedding(s) conformes ({region_str}): {', '.join(conformes)}",
                "DESCARGA",
            )
            for idx, mid in enumerate(conformes):
                mod_def = CatalogoModelos.obtener_modelo(mid)
                self._registrar_trabajo_descarga(
                    job_id=mid,
                    nombre=mod_def.nombre_legible if mod_def else mid,
                    tipo="modelo",
                    estado="en_cola",
                    pct=0.0,
                    mensaje="En cola...",
                    reiniciar_si_inactivo=(idx == 0),
                )
            threading.Thread(target=_lote, daemon=True).start()
            return {
                "ok": True,
                "iniciado": True,
                "region": region_str,
                "modelos": conformes,
            }
        descargados = _lote()
        return {
            "ok": True,
            "iniciado": False,
            "region": region_str,
            "modelos": descargados,
        }

    def descargar_modelos_seleccionados(
        self,
        modelos_ids: Optional[list[str]] = None,
        en_segundo_plano: bool = False,
    ) -> dict[str, Any]:
        """Descarga únicamente los modelos seleccionados que aún no están en disco."""
        if modelos_ids is not None:
            objetivo = [str(m) for m in modelos_ids if str(m) in CatalogoModelos.MODELOS]
        else:
            af = self.obtener_ajuste_fino()
            objetivo = [
                str(m)
                for m in (af.get("modelos_preseleccionados") or [])
                if str(m) in CatalogoModelos.MODELOS
            ]

        locales_ids = {m["id"] for m in menu_actions.obtener_modelos_locales(self.cache)}
        with self._lock_descargas:
            ya_activos = {
                mid
                for mid, job in self._descargas_activas.items()
                if job.get("estado") in ("descargando", "en_cola")
            } | set(self._descargas_en_ejecucion)
        pendientes = [
            mid
            for mid in dict.fromkeys(objetivo)
            if mid not in locales_ids and mid not in ya_activos
        ]

        if not pendientes:
            self._consola("Todos los modelos seleccionados ya están en disco.", "DESCARGA")
            return {
                "ok": True,
                "iniciado": False,
                "modelos": [],
                "omitidos_en_disco": [mid for mid in dict.fromkeys(objetivo) if mid in locales_ids],
                "mensaje": "Todos los modelos seleccionados ya están en disco.",
            }

        self._consola(
            f"Encolando {len(pendientes)} modelo(s) seleccionado(s) para descarga: {', '.join(pendientes)}",
            "DESCARGA",
        )

        def _lote() -> list[str]:
            ok_ids: list[str] = []
            for mid in pendientes:
                try:
                    self._ejecutar_descarga_modelo_sync(mid)
                    ok_ids.append(mid)
                except Exception:
                    pass
            return ok_ids

        if en_segundo_plano:
            for idx, mid in enumerate(pendientes):
                mod_def = CatalogoModelos.obtener_modelo(mid)
                self._registrar_trabajo_descarga(
                    job_id=mid,
                    nombre=mod_def.nombre_legible if mod_def else mid,
                    tipo="modelo",
                    estado="en_cola",
                    pct=0.0,
                    mensaje="En cola...",
                    reiniciar_si_inactivo=(idx == 0),
                )
            threading.Thread(target=_lote, daemon=True).start()
            return {
                "ok": True,
                "iniciado": True,
                "modelos": pendientes,
            }
        descargados = _lote()
        return {
            "ok": True,
            "iniciado": False,
            "modelos": descargados,
        }

    def iniciar_motor(
        self,
        modelo_id: str,
        motor_emb_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Descarga si falta y arranca llama-server (o motor PyTorch/Safetensors) para el modelo."""
        if not modelo_id:
            raise ValueError("Se requiere 'modelo_id'.")

        with self._lock_motor:
            self._consola(f"Preparando motor de inferencia para '{modelo_id}'...", "MOTOR")
            try:
                from guarida_manager.os_optimizer import liberar_memoria_previa_carga

                liberar_memoria_previa_carga()
            except Exception:
                pass
            self._asegurar_rag_clinico_si_aplica([modelo_id])
            locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(self.cache)}
            if modelo_id not in locales:
                self._consola(f"Modelo '{modelo_id}' no está en disco; descargando...", "DESCARGA")
                DescargadorModelos(gestor_cache=self.cache).descargar_modelo(
                    modelo_id, permitir_inseguro=False
                )
                locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(self.cache)}

            mod_reg = locales.get(modelo_id)
            if not mod_reg:
                raise ValueError(f"Modelo '{modelo_id}' no disponible en disco.")

            ruta_m = Path(mod_reg["ruta_local"])
            es_tensores = (
                ruta_m.suffix.lower() in (".safetensors", ".bin", ".pt")
                or ruta_m.is_dir()
                or "safetensors" in modelo_id.lower()
            )

            if es_tensores:
                if self.gestor_server.esta_activo():
                    self.gestor_server.detener_servidor()
                cli_tensores = ClienteTensoresChat(ruta_m, modelo_id)
                cli_tensores.cargar()
                self.cliente = cli_tensores
            else:
                binario = GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server")
                if not binario:
                    raise RuntimeError(
                        "No se encontró el binario 'llama-server'. Descárgalo primero desde el búnker."
                    )

                if hasattr(self.cliente, "liberar_memoria"):
                    try:
                        self.cliente.liberar_memoria()
                    except Exception:
                        pass
                    self.cliente = ClienteLlamaOffline(timeout=300.0)

                if self.gestor_server.esta_activo():
                    self.gestor_server.detener_servidor()
                    time.sleep(0.5)

                menu_actions.afinar_modelo_automatico(self.cache, modelo_id, ruta_m)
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
                    gestor_cache=self.cache,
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
                    hw_info = self._obtener_hw()
                    if hasattr(cfg, "aplicar_optimizaciones_seguras"):
                        cfg.aplicar_optimizaciones_seguras(
                            getattr(hw_info, "nucleos_logicos", None),
                            ram_libre_gb=getattr(hw_info, "ram_libre_gb", None),
                            desactivar_razonamiento_rapido=True,
                        )
                host_cfg = cfg.host if isinstance(getattr(cfg, "host", None), str) else "127.0.0.1"
                port_cfg = (
                    cfg.port
                    if isinstance(getattr(cfg, "port", None), int) and not isinstance(cfg.port, bool)
                    else 8083
                )
                if not puerto_esta_disponible(host_cfg, port_cfg):
                    self.gestor_server.terminar_procesos_huerfanos("llama-server")
                    time.sleep(0.3)
                    port_cfg = asegurar_puerto_disponible(host_cfg, port_cfg)
                _sincronizar_puerto(cfg, self.cliente, host_cfg, port_cfg)
                self.cliente.api_key = clave_api

                try:
                    tam_modelo_gb = Path(ruta_m).stat().st_size / (1024**3)
                except OSError:
                    tam_modelo_gb = 0.0
                # Margen amplio para modelos grandes (ej. 22B ~13 GB en CPU/fallback): 15s base + 9s/GB (tope 300s).
                intentos_carga = max(60, min(600, int(tam_modelo_gb * 18) + 30))

                ruta_log_srv = DIRECTORIO_LOGS / "llama-server.log"
                offset_log = _tamano_archivo_seguro(ruta_log_srv)
                self._consola(
                    f"Arrancando llama-server ({host_cfg}:{port_cfg}) · GPU layers={cfg.n_gpu_layers} · ctx={cfg.ctx_size} · KV={cfg.kv_cache_type}",
                    "MOTOR",
                )
                self.gestor_server.iniciar_servidor(cfg, ruta_log=ruta_log_srv)
                arranco_ok = _esperar_servidor_chat(
                    self.gestor_server, self.cliente, intentos=intentos_carga
                )

                if not arranco_ok:
                    detalle_intento = _leer_log_desde(ruta_log_srv, offset_log)
                    if _es_error_bind_puerto(detalle_intento):
                        self._consola(f"Puerto {port_cfg} ocupado; reintentando en puerto alternativo...", "MOTOR")
                        self.gestor_server.detener_servidor()
                        time.sleep(0.3)
                        port_cfg = asegurar_puerto_disponible(
                            host_cfg, port_cfg + 1, excluir={port_cfg}
                        )
                        _sincronizar_puerto(cfg, self.cliente, host_cfg, port_cfg)
                        offset_log = _tamano_archivo_seguro(ruta_log_srv)
                        self.gestor_server.iniciar_servidor(cfg, ruta_log=ruta_log_srv)
                        arranco_ok = _esperar_servidor_chat(
                            self.gestor_server, self.cliente, intentos=intentos_carga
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
                    arranco_ok = self._reiniciar_motor_modo_seguro_cpu(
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
                    poll_code = self.gestor_server.proceso.poll() if self.gestor_server.proceso else None
                    code = poll_code if poll_code is not None else "Timeout"
                    self.gestor_server.detener_servidor()
                    self._consola(
                        f"No se pudo iniciar llama-server para '{modelo_id}' (código {code}).",
                        "ERROR",
                    )
                    raise RuntimeError(
                        f"No se pudo iniciar llama-server para '{modelo_id}' (código {code}). {detalle_err}"
                    )

            self.modelo_activo_id = modelo_id
            if motor_emb_id:
                self.motor_emb_id = motor_emb_id
            self._invalidar_caches_modelos()
            self._consola(f"Motor listo y escuchando para '{modelo_id}'.", "MOTOR")

        return self.obtener_estado_sistema()["servidor"]

    def detener_motor(self) -> dict[str, Any]:
        """Detiene el servidor de inferencia activo."""
        with self._lock_motor:
            prev_mod = self.modelo_activo_id
            if prev_mod or self.gestor_server.esta_activo():
                self._consola(f"Deteniendo motor local ({prev_mod or 'llama-server'})...", "MOTOR")
            if hasattr(self.cliente, "liberar_memoria"):
                try:
                    self.cliente.liberar_memoria()
                except Exception:
                    pass
                self.cliente = ClienteLlamaOffline(timeout=300.0)
            self.gestor_server.detener_servidor()
            self.modelo_activo_id = None
            self._invalidar_caches_modelos()
        return self.obtener_estado_sistema()["servidor"]

    def listar_proyectos(self) -> list[dict[str, Any]]:
        """Lista los proyectos registrados con sus contadores de documentos y sesiones."""
        proyectos = self.proyectos.listar_proyectos()
        salida = []
        for p in proyectos:
            item = dict(p)
            item["documentos_count"] = len(self.cache.listar_documentos_proyecto(p["id"]))
            item["sesiones_count"] = len(self.proyectos.listar_sesiones(proyecto_id=p["id"]))
            salida.append(item)
        return salida

    def crear_proyecto(
        self,
        nombre: str,
        ruta_directorio: str,
        descripcion: str = "",
    ) -> dict[str, Any]:
        """Crea un proyecto local y ejecuta la indexación AST/RAG inicial."""
        nombre_limpio = (nombre or "").strip()
        ruta_limpia = (ruta_directorio or "").strip().strip('"')
        if not nombre_limpio or not ruta_limpia:
            raise ValueError("El nombre y la ruta de carpeta son obligatorios.")
        ruta_p = Path(ruta_limpia)
        if not ruta_p.is_dir():
            raise ValueError(f"La ruta no existe o no es una carpeta válida: {ruta_limpia}")
        reg = self.proyectos.crear_proyecto(nombre_limpio, ruta_p, descripcion)
        self._consola(f"Indexando proyecto '{nombre_limpio}' ({ruta_p})...", "RAG")
        resumen = self.proyectos.escanear_e_indexar_proyecto(
            reg.id, modelo_emb_id=self.motor_emb_id
        )
        self._consola(
            f"Proyecto '{nombre_limpio}' indexado: {resumen.get('archivos_procesados', 0)} archivo(s), "
            f"{resumen.get('fragmentos_totales', resumen.get('chunks', 0))} fragmentos.",
            "RAG",
        )
        return {"proyecto": asdict(reg), "indexacion": resumen}

    def indexar_proyecto(self, proyecto_id: str) -> dict[str, Any]:
        """Reindexa un proyecto existente de forma incremental."""
        if not proyecto_id:
            raise ValueError("Se requiere 'proyecto_id'.")
        self._consola(f"Reindexando proyecto '{proyecto_id}' (AST + RAG)...", "RAG")
        resumen = self.proyectos.escanear_e_indexar_proyecto(
            proyecto_id, modelo_emb_id=self.motor_emb_id
        )
        self._consola(
            f"Reindexación completada para '{proyecto_id}': {resumen.get('archivos_procesados', 0)} archivo(s).",
            "RAG",
        )
        return resumen

    def eliminar_proyecto(self, proyecto_id: str) -> bool:
        if not proyecto_id:
            raise ValueError("Se requiere 'proyecto_id'.")
        ok = self.proyectos.eliminar_proyecto(proyecto_id)
        self._consola(f"Proyecto '{proyecto_id}' eliminado.", "RAG")
        return ok

    def crear_proyecto_desde_archivos(
        self,
        nombre: str,
        archivos: list[str],
        descripcion: str = "",
    ) -> dict[str, Any]:
        nombre_limpio = (nombre or "").strip() or "Cuaderno"
        if not archivos:
            raise ValueError("Se requiere al menos un archivo.")
        res = self.proyectos.crear_proyecto_desde_archivos(
            nombre=nombre_limpio,
            rutas_archivos=archivos,
            descripcion=descripcion,
            modelo_emb_id=self.motor_emb_id or "",
        )
        reg = res["proyecto"]
        self._consola(
            f"Cuaderno '{reg.nombre}' creado con {len(archivos)} archivo(s).",
            "RAG",
        )
        return {"proyecto": asdict(reg), "indexacion": res["indexacion"]}

    def agregar_archivos_proyecto(
        self,
        proyecto_id: str,
        archivos: list[str],
    ) -> dict[str, Any]:
        if not proyecto_id or not archivos:
            raise ValueError("Se requieren 'proyecto_id' y 'archivos'.")
        res = self.proyectos.agregar_archivos_a_proyecto(
            proyecto_id=proyecto_id,
            rutas_archivos=archivos,
            modelo_emb_id=self.motor_emb_id or "",
        )
        self._consola(
            f"Añadido(s) {res['archivos_anadidos']} archivo(s) al cuaderno '{proyecto_id}'.",
            "RAG",
        )
        return res

    def eliminar_archivo_proyecto(self, proyecto_id: str, ruta_relativa: str) -> dict[str, Any]:
        if not proyecto_id or not ruta_relativa:
            raise ValueError("Se requieren 'proyecto_id' y 'ruta_relativa'.")
        res = self.proyectos.eliminar_archivo_de_proyecto(proyecto_id, ruta_relativa)
        self._consola(f"Archivo '{ruta_relativa}' eliminado del cuaderno '{proyecto_id}'.", "RAG")
        return res

    def guardar_rag_proyecto(
        self,
        proyecto_id: str,
        nombre_archivo: Optional[str] = None,
    ) -> dict[str, Any]:
        if not proyecto_id:
            raise ValueError("Se requiere 'proyecto_id'.")
        res = self.proyectos.guardar_rag_indexado(proyecto_id, nombre_archivo=nombre_archivo)
        self._consola(
            f"RAG '{res['nombre']}' guardado con indexación en '{res['archivo']}'.",
            "RAG",
        )
        return res

    def obtener_rutas_sistema(self) -> dict[str, Any]:
        return obtener_rutas_configuradas()

    def configurar_rutas_sistema(
        self,
        datos_dir: Optional[str] = None,
        modelos_dir: Optional[str] = None,
        embeddings_dir: Optional[str] = None,
        binarios_dir: Optional[str] = None,
        restaurar_defecto: bool = False,
    ) -> dict[str, Any]:
        res = guardar_rutas_personalizadas(
            datos_dir=datos_dir,
            modelos_dir=modelos_dir,
            embeddings_dir=embeddings_dir,
            binarios_dir=binarios_dir,
            restaurar_defecto=restaurar_defecto,
        )
        self._consola(
            f"Rutas personalizadas actualizadas (datos={res.get('datos_dir')}, modelos={res.get('modelos_dir')}, embeddings={res.get('embeddings_dir')}).",
            "CONFIG",
        )
        return res

    def mover_carpeta_modelos(
        self,
        alcance: str = "todos",
        destino_dir: str = "",
        mover_archivos: bool = True,
    ) -> dict[str, Any]:
        from guarida_manager.services.model_storage import mover_almacenamiento_modelos

        ids_en_uso: set[str] = set()
        srv_actual = getattr(self, "servidor", None)
        if srv_actual is not None:
            for attr in ("modelo_id", "motor_emb_id"):
                val = getattr(srv_actual, attr, None)
                if val:
                    ids_en_uso.add(str(val))
        mod_activo = getattr(self, "modelo_activo_id", None)
        if mod_activo:
            ids_en_uso.add(str(mod_activo))

        def _detener_si_corresponde() -> bool:
            try:
                estado = self.detener_motor()
                return bool(estado is not None)
            except Exception:
                return False

        res = mover_almacenamiento_modelos(
            gestor_cache=self.cache,
            alcance=alcance,
            destino_dir=destino_dir,
            mover_archivos=mover_archivos,
            detener_motor_callback=_detener_si_corresponde if ids_en_uso else None,
            ids_en_uso=ids_en_uso,
        )
        self._consola(
            f"Almacenamiento de modelos actualizado (alcance={res.get('alcance')}, destino={res.get('destino_dir')}, movidos={len(res.get('movidos') or [])}, db={res.get('cascada', {}).get('db_modelos_actualizados', 0)}).",
            "CONFIG",
        )
        return res

    def obtener_estado_gtm(self) -> dict[str, Any]:
        return obtener_estado_gtm()

    def configurar_gtm(
        self,
        directorio_proyecto: Optional[str] = None,
        perfil: Optional[str] = None,
    ) -> dict[str, Any]:
        res = configurar_gtm_automatico(
            directorio_proyecto=directorio_proyecto,
            perfil=perfil,
        )
        self._consola("GitHub Token Manager configurado en el búnker.", "SISTEMA")
        return res

    def obtener_prevision_capacidad_proyecto(
        self,
        proyecto_id: Optional[str] = None,
        archivos_seleccionados: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Calcula la prevision de capacidad RAG del equipo para el proyecto/seleccion actual (IDEA-078)."""
        hw = self._obtener_hw()
        docs: list[dict[str, Any]] = []
        if proyecto_id:
            try:
                docs = self.proyectos.listar_documentos_proyecto(proyecto_id)
                if archivos_seleccionados is not None:
                    sel = {str(a).replace("\\", "/") for a in archivos_seleccionados}
                    docs = [d for d in docs if str(d.get("ruta_relativa") or "").replace("\\", "/") in sel]
            except Exception:
                docs = []
        estado_srv = self.gestor_server.obtener_estado()
        ctx_srv = estado_srv.get("ctx_size")
        return calcular_prevision_capacidad_hardware(hw, docs, ctx_size=ctx_srv)

    def consultar_asistente_fases(self, consulta: str) -> dict[str, Any]:
        """Asistente copiloto en CPU (IDEA-077) para guiar y proponer acciones sobre las 10 fases."""
        hw = self._obtener_hw()
        catalogo = self.listar_catalogo_modelos()
        fases = self.obtener_libro_fases()
        estados_herr = GestorHerramientasBunker.verificar_todas_herramientas()
        herramientas = [
            {
                "id": h.id,
                "nombre": h.nombre,
                "instalada": bool(h.instalada),
                "version": str(h.version or ""),
            }
            for h in estados_herr
        ]
        llama_ver = ""
        for h in herramientas:
            if h.get("id") == "llama-server":
                llama_ver = h["version"]
                break
        cli_activo = (
            self.cliente
            if self.cliente is not None and getattr(self.cliente, "esta_disponible", lambda: False)()
            else None
        )
        return self.coordinador_cpu.asistente_fases_lenguaje_natural(
            consulta=consulta,
            hw_info=hw,
            modelos_catalogo=catalogo,
            fases_info=fases,
            privacidad_modo=self.proyectos.sanitizador.modo,
            bunker_cerrado=self.modo_bunker_cerrado,
            cliente_cpu=cli_activo,
            estado_sistema={
                "llama_version": llama_ver,
                "actualizaciones": getattr(self, "_ultimas_actualizaciones", None) or {},
                "herramientas": herramientas,
                "modelo_activo": self.modelo_activo_id,
            },
        )

    def consultar_internet(
        self,
        consulta: str,
        autorizado: bool = False,
        permitir_fuentes_no_verificadas: bool = False,
        fetcher: Optional[Callable[[str, float], str]] = None,
    ) -> dict[str, Any]:
        """Consulta informacion actualizada en internet solo si el bunker esta abierto y hay autorizacion."""
        if self.modo_bunker_cerrado:
            raise ValueError("No se puede consultar a internet mientras el Modo Búnker esté activo.")
        if not autorizado:
            raise ValueError("La consulta a internet requiere autorización o solicitud explícita del usuario.")
        res = buscar_en_internet(
            consulta,
            max_resultados=6,
            permitir_fuentes_no_verificadas=permitir_fuentes_no_verificadas,
            fetcher=fetcher,
        )
        self._consola(
            f"Consulta a internet autorizada: '{consulta[:50]}' ({res.get('total', 0)} resultado(s), verificadas={'no' if permitir_fuentes_no_verificadas else 'si'}).",
            "WEB",
        )
        return res

    def ejecutar_gtm(
        self,
        args_comando: list[str],
        directorio_proyecto: Optional[str] = None,
        revoke_after: bool = False,
    ) -> dict[str, Any]:
        if self.modo_bunker_cerrado and es_comando_remoto_github(args_comando):
            raise ValueError(
                "El Modo Búnker está cerrado (100% offline). Ábrelo temporalmente para operar con GitHub vía GTM."
            )
        return ejecutar_comando_gtm(
            args_comando=args_comando,
            directorio_proyecto=directorio_proyecto,
            revoke_after=revoke_after,
        )

    def listar_reportes_usuario(self) -> list[dict[str, Any]]:
        return listar_reportes_usuario()

    def crear_reporte_usuario(
        self,
        tipo: str,
        titulo: str,
        descripcion: str,
        pasos_reproducir: str = "",
        capturas: Optional[list[dict[str, str]]] = None,
        incluir_contexto_tecnico: bool = True,
    ) -> dict[str, Any]:
        ctx_tecnico: Optional[dict[str, Any]] = None
        if incluir_contexto_tecnico:
            try:
                hw = self._obtener_hw()
                ctx_tecnico = {
                    "so": platform.system(),
                    "modelo_activo": self.modelo_activo_id or "ninguno",
                    "motor_emb": self.motor_emb_id or "ninguno",
                    "cpu": hw.nombre_cpu,
                    "ram_gb": round(hw.ram_total_gb, 1),
                    "gpu": hw.nombre_gpu or "CPU",
                }
            except Exception:
                ctx_tecnico = {"modelo_activo": self.modelo_activo_id or "ninguno"}

        reg = guardar_reporte_usuario(
            tipo=tipo,
            titulo=titulo,
            descripcion=descripcion,
            pasos_reproducir=pasos_reproducir,
            capturas=capturas,
            contexto_sistema=ctx_tecnico,
        )
        self._consola(
            f"Reporte [{reg['tipo']}] guardado ({reg['id']}, {len(reg['capturas'])} captura(s)).",
            "SISTEMA",
        )
        return reg

    def listar_rags_guardados(self) -> list[dict[str, Any]]:
        return self.proyectos.listar_rags_guardados()

    def cargar_rag_guardado(
        self,
        ruta_o_archivo: str,
        nuevo_nombre: Optional[str] = None,
    ) -> dict[str, Any]:
        if not ruta_o_archivo:
            raise ValueError("Se requiere 'archivo' o 'ruta'.")
        res = self.proyectos.cargar_rag_indexado(ruta_o_archivo, nuevo_nombre=nuevo_nombre)
        self._consola(
            f"RAG '{res['proyecto']['nombre']}' cargado ({res['documentos_count']} docs, {res['chunks_count']} fragmentos).",
            "RAG",
        )
        return res

    def obtener_archivos_y_grafo_proyecto(
        self,
        proyecto_id: str,
        semilla: Optional[str] = None,
    ) -> dict[str, Any]:
        """Devuelve documentos indexados, nodos/aristas del grafo AST y expansión multihop opcional."""
        if not self.proyectos.obtener_proyecto(proyecto_id):
            raise ValueError(f"Proyecto '{proyecto_id}' no encontrado.")
        documentos = self.cache.listar_documentos_proyecto(proyecto_id)
        with self.cache.sesion_proyectos() as conn:
            nodos = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM nodos_ast_grafo
                    WHERE proyecto_id = ?
                    ORDER BY ruta_archivo ASC, linea_inicio ASC
                    LIMIT 200;
                    """,
                    (proyecto_id,),
                ).fetchall()
            ]
            relaciones = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM relaciones_ast_grafo WHERE proyecto_id = ? LIMIT 300;",
                    (proyecto_id,),
                ).fetchall()
            ]
        expansion = (
            self.cache.expandir_dependencias_ast_recursivo(
                proyecto_id, [semilla], max_profundidad=2
            )
            if semilla
            else []
        )
        return {
            "proyecto_id": proyecto_id,
            "documentos": documentos,
            "nodos_ast": nodos,
            "relaciones_ast": relaciones,
            "expansion": expansion,
        }

    def listar_sesiones(self, proyecto_id: Optional[str] = None) -> list[dict[str, Any]]:
        return self.proyectos.listar_sesiones(proyecto_id=proyecto_id or None)

    def crear_sesion(
        self,
        modelo_id: Optional[str] = None,
        proyecto_id: Optional[str] = None,
        titulo: str = "",
    ) -> dict[str, Any]:
        mod_id = modelo_id or self.modelo_activo_id
        if not mod_id:
            parejas = obtener_parejas_recomendadas(self.cache)
            mod_id = parejas[0]["modelo_gen_id"] if parejas else "qwen2.5-3b-chat-q4"
        reg = self.proyectos.crear_sesion(
            modelo_id=mod_id,
            titulo=titulo,
            proyecto_id=proyecto_id or None,
        )
        return asdict(reg)

    def eliminar_sesion(self, sesion_id: str) -> bool:
        if not sesion_id:
            raise ValueError("Se requiere 'sesion_id'.")
        return self.cache.eliminar_sesion_chat(sesion_id)

    def obtener_mensajes_sesion(self, sesion_id: str) -> list[dict[str, Any]]:
        if not sesion_id:
            raise ValueError("Se requiere 'sesion_id'.")
        msgs = self.proyectos.obtener_historial_sesion(sesion_id)
        resultado = []
        for m in msgs:
            item = dict(m)
            fuentes = []
            raw_f = item.get("fuentes_ast_json")
            if raw_f:
                try:
                    parsed = json.loads(raw_f)
                    if isinstance(parsed, list):
                        fuentes = parsed
                except Exception:
                    pass
            item["fuentes"] = fuentes
            resultado.append(item)
        return resultado

    def obtener_memoria(
        self,
        proyecto_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
        incluir_superseded: bool = False,
    ) -> list[dict[str, Any]]:
        pid = proyecto_id or None
        sid = sesion_id or None
        if incluir_superseded:
            return self.proyectos.obtener_auditoria_hechos(proyecto_id=pid, sesion_id=sid)
        return self.proyectos.obtener_hechos_activos(proyecto_id=pid, sesion_id=sid)

    def registrar_memoria(
        self,
        sujeto: str,
        predicado: str,
        objeto: str,
        proyecto_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
    ) -> dict[str, Any]:
        hecho_id = self.proyectos.registrar_hecho(
            sujeto,
            predicado,
            objeto,
            proyecto_id=proyecto_id or None,
            sesion_id=sesion_id or None,
            origen_tipo="web",
        )
        self._consola(f"Memoria declarativa guardada: {sujeto} {predicado} {objeto}", "MEMORIA")
        return {"id": hecho_id, "sujeto": sujeto, "predicado": predicado, "objeto": objeto}

    def configurar_privacidad(self, modo: str) -> dict[str, Any]:
        self.proyectos.configurar_modo_privacidad(modo)
        self._consola(f"Modo de privacidad actualizado a '{self.proyectos.sanitizador.modo}'.", "PRIVACIDAD")
        return {
            "modo": self.proyectos.sanitizador.modo,
            "eventos_hmac": len(self.proyectos.sanitizador.historial_auditoria),
        }

    def analizar_patron_clinico(self, texto: str) -> dict[str, Any]:
        """Analiza lenguaje, estado emocional y alertas clinicas sin persistir sesion."""
        if not texto or not texto.strip():
            raise ValueError("Se requiere 'texto' para el analisis clinico.")
        san = self.apoyo_clinico.sanitizador.sanitizar_texto(texto, origen="web_clinica_rapida")
        res = analizar_lenguaje_y_emocion(san.texto_sanitizado)
        return {
            "analisis": res.a_dict(),
            "redacciones_rgpd": san.total_redacciones,
        }

    def registrar_sesion_clinica(
        self,
        paciente_id: str,
        texto_sesion: str,
        peticion_profesional: Optional[dict[str, Any]] = None,
        alias_clinico: Optional[str] = None,
        usar_modelo: bool = False,
        observacion_multimodal: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Registra sesion clinica pseudonimizada y genera informe completo autonomo."""
        cb_modelo = None
        if usar_modelo and _cliente_disponible(self.cliente):
            def _consultar_modelo_clinico(prompt_clinico: str) -> str:
                resp = self.cliente.completar_chat(
                    mensajes=[
                        {"role": "system", "content": "Asistente clinico offline de apoyo a psicologos y psiquiatras."},
                        {"role": "user", "content": prompt_clinico},
                    ],
                    temperatura=0.2,
                    max_tokens=1024,
                    timeout=300.0,
                )
                choices = resp.get("choices", [])
                return choices[0].get("message", {}).get("content", "") if choices else ""
            cb_modelo = _consultar_modelo_clinico

        informe = self.apoyo_clinico.registrar_y_analizar_sesion(
            paciente_id=paciente_id,
            texto_sesion=texto_sesion,
            peticion_profesional=peticion_profesional,
            alias_clinico=alias_clinico,
            callback_modelo=cb_modelo,
            observacion_multimodal=observacion_multimodal,
        )
        resumen = informe["resumen_sesion"]
        self._consola(
            f"Sesion clinica #{resumen['numero_sesion']} registrada para '{resumen['paciente_id']}' "
            f"(riesgo={resumen['nivel_riesgo']})",
            "CLINICA",
        )
        return informe

    def listar_pacientes_clinicos(self) -> list[dict[str, Any]]:
        return self.apoyo_clinico.listar_pacientes()

    def obtener_historial_clinico(self, paciente_id: str) -> list[dict[str, Any]]:
        return self.apoyo_clinico.obtener_historial_paciente(paciente_id)

    def configurar_modo_clinico(self, activo: bool) -> dict[str, Any]:
        self.modo_clinico_activo = bool(activo)
        estado = "activado" if self.modo_clinico_activo else "desactivado"
        self._consola(f"Modo clinico autonomo {estado}.", "CLINICA")
        return {"modo_clinico": self.modo_clinico_activo}

    def listar_especialidades_rag(self) -> list[dict[str, Any]]:
        return self.rag_especialidades.listar_especialidades()

    def listar_documentos_rag_especialidad(self, especialidad: str) -> list[dict[str, Any]]:
        return self.rag_especialidades.listar_documentos(especialidad)

    def aprovisionar_rag_especialidad(self, especialidad: str, pais: str = "ALL") -> dict[str, Any]:
        res = self.rag_especialidades.aprovisionar_especialidad(especialidad=especialidad, pais=pais)
        self._consola(
            f"RAG de especialidad '{especialidad}' aprovisionado ({res['documentos_conservados']} doc(s) conservados).",
            "RAG",
        )
        return res

    def cambiar_estado_documento_rag_especialidad(self, doc_id: str, estado: str) -> dict[str, Any]:
        return self.rag_especialidades.cambiar_estado_documento(doc_id=doc_id, estado=estado)

    def borrar_documento_rag_especialidad(self, doc_id: str) -> dict[str, Any]:
        return self.rag_especialidades.borrar_documento(doc_id=doc_id)

    def incorporar_documento_propio_rag_especialidad(
        self, especialidad: str, titulo: str, contenido: str, pais: str = "ALL"
    ) -> dict[str, Any]:
        return self.rag_especialidades.incorporar_documento_propio(
            especialidad=especialidad, titulo=titulo, contenido=contenido, pais=pais
        )

    def previsualizar_contribucion_comunitaria(self) -> dict[str, Any]:
        """Devuelve el payload exacto anonimo y mensaje transparente antes de enviar."""
        hw = self._obtener_hw()
        paquete = construir_paquete_contribucion(gestor_cache=self.cache, hw=hw)
        return {
            "mensaje_transparencia": MENSAJE_TRANSPARENCIA_COMUNIDAD,
            "url_github_issue": generar_url_issue_github(paquete),
            "paquete": paquete,
        }

    def enviar_contribucion_comunitaria(
        self,
        consentimiento: bool,
        url_colector: Optional[str] = None,
    ) -> dict[str, Any]:
        """Exporta y envia metricas anonimas tras consentimiento explicito."""
        hw = self._obtener_hw()
        res = enviar_contribucion_comunidad(
            gestor_cache=self.cache,
            consentimiento_explicito=bool(consentimiento),
            hw=hw,
            url_colector=url_colector,
        )
        self._consola(
            f"Contribucion comunitaria anonima exportada en {res['archivo_exportado']}",
            "SISTEMA",
        )
        return res

    def solicitar_accion_so(
        self,
        accion: str,
        objetivo: str,
        motivo: str = "",
        proyecto_id: Optional[str] = None,
        editor: str = "vscode",
        elevado: bool = False,
    ) -> dict[str, Any]:
        sol = self.acciones_so.solicitar_accion(
            accion=accion,
            objetivo=objetivo,
            motivo=motivo,
            proyecto_id=proyecto_id,
            editor=editor,
            elevado=elevado,
        )
        etiqueta_elev = " [ELEVADO: requiere autorizacion SO]" if sol.get("elevado") else ""
        self._consola(
            f"Permiso SO solicitado [{sol['solicitud_id']}]: {sol['accion']} -> {sol['objetivo']}{etiqueta_elev} (pendiente)",
            "SEGURIDAD",
        )
        return sol

    def _despachar_herramienta_chat(
        self,
        nombre_tool: str,
        args_tool: Optional[dict[str, Any]],
        ruta_proyecto_activa: Optional[Path] = None,
        proyecto_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Despacha herramientas del Arnes o solicitudes de permiso SO emitidas por el modelo en chat."""
        args = dict(args_tool or {})
        if nombre_tool in ("guarida_ejecutar_comando_so", "ejecutar_comando_so"):
            return self.solicitar_accion_so(
                accion="ejecutar_comando",
                objetivo=str(args.get("comando") or args.get("objetivo") or ""),
                motivo=str(args.get("motivo") or "Solicitado por el modelo desde el chat."),
                proyecto_id=args.get("proyecto_id") or proyecto_id,
                elevado=bool(args.get("elevado", False)),
            )
        if nombre_tool == "guarida_solicitar_accion_so":
            return self.solicitar_accion_so(
                accion=str(args.get("accion") or ""),
                objetivo=str(args.get("objetivo") or ""),
                motivo=str(args.get("motivo") or "Solicitado por el modelo desde el chat."),
                proyecto_id=args.get("proyecto_id") or proyecto_id,
                editor=str(args.get("editor") or "vscode"),
                elevado=bool(args.get("elevado", False)),
            )
        return ejecutar_herramienta_arnes(
            nombre_tool,
            args,
            raiz_proyecto=ruta_proyecto_activa,
        )

    def listar_solicitudes_so(self, solo_pendientes: bool = False) -> list[dict[str, Any]]:
        return self.acciones_so.listar_solicitudes(solo_pendientes=solo_pendientes)

    def resolver_solicitud_so(self, solicitud_id: str, aprobado: bool) -> dict[str, Any]:
        res = self.acciones_so.resolver_solicitud(solicitud_id=solicitud_id, aprobado=aprobado)
        self._consola(
            f"Solicitud SO [{solicitud_id}] resuelta: estado={res['estado']} ({res.get('detalle_resultado', '')})",
            "SEGURIDAD",
        )
        return res

    def _es_contexto_clinico_activo(self, modelo_id: Optional[str] = None) -> bool:
        if self.modo_clinico_activo:
            return True
        mid = modelo_id or self.modelo_activo_id
        if mid:
            mod = CatalogoModelos.obtener_modelo(mid)
            if mod is not None and mod.categoria == "clinico":
                return True
        return False

    def _asegurar_sesion_chat(
        self,
        sesion_id: Optional[str],
        proyecto_id: Optional[str],
        proy_activo: Optional[dict[str, Any]],
        modelo_id: Optional[str],
    ) -> str:
        if sesion_id:
            existente = self.proyectos.obtener_sesion(sesion_id)
            if existente:
                return str(existente["id"])
        mod_id = modelo_id or self.modelo_activo_id
        if not mod_id:
            parejas = obtener_parejas_recomendadas(self.cache)
            mod_id = parejas[0]["modelo_gen_id"] if parejas else "qwen2.5-3b-chat-q4"
        titulo = f"Chat con {mod_id}"
        if proy_activo:
            titulo += f" [{proy_activo['nombre']}]"
        reg = self.proyectos.crear_sesion(
            modelo_id=mod_id,
            titulo=titulo,
            proyecto_id=proyecto_id,
        )
        return reg.id

    def _ejecutar_comando_chat(
        self,
        msg: str,
        sesion_id_activa: str,
        proy_activo: Optional[dict[str, Any]],
        proyecto_id: Optional[str],
    ) -> Optional[dict[str, Any]]:
        msg_lower = msg.lower()
        if msg_lower in ("/ficheros", "/archivos", "/files"):
            if proy_activo:
                docs = self.cache.listar_documentos_proyecto(proy_activo["id"])
                if docs:
                    lineas = [
                        f"**Ficheros indexados en '{proy_activo['nombre']}' ({len(docs)} archivos):**"
                    ]
                    for d in docs:
                        lineas.append(
                            f"- `{d['ruta_relativa']}` [{d['tipo_documento']}] ({d['nodos_ast_count']} fragmentos)"
                        )
                    resp_txt = "\n".join(lineas)
                else:
                    resp_txt = f"No hay archivos indexados en el proyecto '{proy_activo['nombre']}'."
            else:
                resp_txt = "No hay ningún proyecto activo asociado a esta sesión de chat."
            return {
                "sesion_id": sesion_id_activa,
                "respuesta": resp_txt,
                "comando": True,
                "fuentes": [],
                "metricas": None,
                "hechos_detectados": [],
                "redacciones_privacidad": 0,
            }

        if msg_lower.startswith("/remember") or msg_lower.startswith("/recordar"):
            cuerpo = msg.split(None, 1)[1].strip() if len(msg.split(None, 1)) > 1 else ""
            partes = [p.strip() for p in cuerpo.split("|")]
            if len(partes) == 3 and all(partes):
                hecho_id = self.proyectos.registrar_hecho(
                    partes[0],
                    partes[1],
                    partes[2],
                    proyecto_id=proyecto_id,
                    sesion_id=sesion_id_activa,
                    origen_tipo="comando",
                )
                return {
                    "sesion_id": sesion_id_activa,
                    "respuesta": f"[OK] Hecho registrado en memoria inmutable (#{hecho_id}): `{partes[0]} | {partes[1]} | {partes[2]}`",
                    "comando": True,
                    "fuentes": [],
                    "metricas": None,
                    "hechos_detectados": [
                        {"id": hecho_id, "sujeto": partes[0], "predicado": partes[1], "objeto": partes[2]}
                    ],
                    "redacciones_privacidad": 0,
                }
            return {
                "sesion_id": sesion_id_activa,
                "respuesta": "Uso: `/remember <sujeto> | <predicado> | <objeto>`",
                "comando": True,
                "fuentes": [],
                "metricas": None,
                "hechos_detectados": [],
                "redacciones_privacidad": 0,
            }

        if (
            msg_lower == "/recall"
            or msg_lower.startswith("/recall ")
            or msg_lower == "/memoria"
            or msg_lower.startswith("/memoria ")
        ):
            tokens_cmd = msg_lower.split()
            incluir_todo = len(tokens_cmd) > 1 and tokens_cmd[1] in (
                "all",
                "todo",
                "historico",
                "histórico",
            )
            hechos = self.obtener_memoria(
                proyecto_id=proyecto_id,
                sesion_id=sesion_id_activa,
                incluir_superseded=incluir_todo,
            )
            if not hechos:
                resp_txt = "No hay hechos registrados en la memoria de esta sesión/proyecto."
            else:
                titulo = (
                    "AUDITORÍA COMPLETA DE MEMORIA"
                    if incluir_todo
                    else "MEMORIA DECLARATIVA ACTIVA"
                )
                lineas = [f"**[{titulo}] ({len(hechos)} hechos):**"]
                for h in hechos:
                    etiqueta = (
                        f"[SUPERSEDED -> #{h.get('sustituido_por_id')}]"
                        if h.get("estado") == "superseded"
                        else "[ACTIVO]"
                    )
                    sha_corta = str(h.get("sha_origen", ""))[:8]
                    lineas.append(
                        f"- `#{h['id']}` {etiqueta} `{h['sujeto']} | {h['predicado']} | {h['objeto']}` (sha:{sha_corta})"
                    )
                resp_txt = "\n".join(lineas)
            return {
                "sesion_id": sesion_id_activa,
                "respuesta": resp_txt,
                "comando": True,
                "fuentes": [],
                "metricas": None,
                "hechos_detectados": [],
                "redacciones_privacidad": 0,
            }

        if msg_lower == "/rgpd" or msg_lower.startswith("/rgpd "):
            arg = msg_lower.split(None, 1)[1].strip() if len(msg_lower.split(None, 1)) > 1 else "status"
            if arg in ("on", "estricto", "rgpd_estricto", "1", "true"):
                priv = self.configurar_privacidad("rgpd_estricto")
                resp_txt = "[OK] Modo de privacidad: `rgpd_estricto` (anonimización irreversible + auditoría HMAC)."
            elif arg in ("off", "estandar", "estándar", "0", "false"):
                priv = self.configurar_privacidad("estandar")
                resp_txt = "[OK] Modo de privacidad: `estandar` (bloques `<private>` y secretos explícitos)."
            else:
                priv = {
                    "modo": self.proyectos.sanitizador.modo,
                    "eventos_hmac": len(self.proyectos.sanitizador.historial_auditoria),
                }
                resp_txt = (
                    f"[Privacidad] Modo activo: `{priv['modo']}` | "
                    f"Eventos HMAC registrados en sesión: {priv['eventos_hmac']}"
                )
            return {
                "sesion_id": sesion_id_activa,
                "respuesta": resp_txt,
                "comando": True,
                "fuentes": [],
                "metricas": None,
                "hechos_detectados": [],
                "redacciones_privacidad": 0,
                "privacidad": priv,
            }

        if msg_lower == "/clinica" or msg_lower.startswith("/clinica "):
            cuerpo = msg[len("/clinica"):].strip()
            cuerpo_low = cuerpo.lower()
            if cuerpo_low in ("modo", "modo status"):
                est = "ON" if self._es_contexto_clinico_activo() else "OFF"
                resp_txt = f"[Modo Clinico] Estado actual: `{est}` (usa `/clinica modo on` o `/clinica modo off`)."
            elif cuerpo_low in ("modo on", "modo 1", "modo true"):
                self.configurar_modo_clinico(True)
                resp_txt = "[OK] Modo clinico activado: el modelo conoce y puede invocar herramientas clinicas autonomamente."
            elif cuerpo_low in ("modo off", "modo 0", "modo false"):
                self.configurar_modo_clinico(False)
                resp_txt = "[OK] Modo clinico desactivado."
            elif not cuerpo:
                resp_txt = (
                    "Uso: `/clinica <texto de sesion>` o `/clinica <paciente_id> | <texto de sesion>`. "
                    "Analiza patrones de lenguaje, estado emocional, sugiere hipotesis orientativas, "
                    "camino de diagnostico diferencial y plan conductual basado en evidencia."
                )
            elif "|" in cuerpo:
                pid_raw, txt_raw = cuerpo.split("|", 1)
                informe = self.registrar_sesion_clinica(
                    paciente_id=pid_raw.strip(),
                    texto_sesion=txt_raw.strip(),
                    usar_modelo=_cliente_disponible(self.cliente),
                )
                resp_txt = informe["informe_markdown"]
            else:
                res_clin = self.analizar_patron_clinico(cuerpo)
                a = res_clin["analisis"]
                resp_txt = (
                    f"**[Analisis Clinico Rapido]**\n"
                    f"- Emocion predominante: `{a['emocion_predominante']}` "
                    f"(valencia={a['valencia_afectiva']:+.2f}, activacion={a['activacion_emocional']:.2f})\n"
                    f"- Nivel de riesgo: `{a['nivel_riesgo'].upper()}`\n"
                    f"- Absolutismos: {a['marcadores_cognitivos']['pensamiento_dicotomico_absolutismos']} | "
                    f"Rumiacion: {a['marcadores_cognitivos']['indicadores_rumiacion']}\n"
                    f"- Alertas: {', '.join(a['alertas_seguridad']) if a['alertas_seguridad'] else 'Ninguna'}"
                )
            return {
                "sesion_id": sesion_id_activa,
                "respuesta": resp_txt,
                "comando": True,
                "fuentes": [],
                "metricas": None,
                "hechos_detectados": [],
                "redacciones_privacidad": 0,
            }

        return None

    def _preparar_turno_chat(
        self,
        mensaje: str,
        sesion_id: Optional[str] = None,
        proyecto_id: Optional[str] = None,
        modelo_id: Optional[str] = None,
        motor_emb_id: Optional[str] = None,
        archivos_seleccionados: Optional[list[str]] = None,
        modo_rag: Optional[str] = None,
        autorizar_internet: bool = False,
        permitir_fuentes_no_verificadas: bool = False,
    ) -> dict[str, Any]:
        """Prepara contexto RAG/M3/M4, memoria L1 y mensajes para un turno (síncrono o streaming)."""
        msg = (mensaje or "").strip()
        if not msg:
            raise ValueError("El mensaje no puede estar vacío.")

        msg_low = msg.lower()
        solicita_web_cmd = msg_low.startswith("/web ") or msg_low.startswith("/internet ")
        solicita_web_natural = bool(
            re.search(
                r"\b(?:busca(?:r)?|consulta(?:r)?|investiga(?:r)?)\s+(?:en\s+)?internet\b|https?://",
                msg_low,
            )
        )
        solicita_web = solicita_web_cmd or solicita_web_natural
        if solicita_web_cmd:
            consulta_web = msg.split(" ", 1)[1].strip()
            msg = consulta_web or msg
        else:
            consulta_web = re.sub(
                r"^(?:busca(?:r)?|consulta(?:r)?|investiga(?:r)?)\s+(?:en\s+)?internet\s*(?:sobre|de|la|el)?\s*",
                "",
                msg,
                flags=re.IGNORECASE,
            ).strip() or msg

        if (autorizar_internet or solicita_web) and self.modo_bunker_cerrado:
            raise ValueError(
                "No se puede consultar a internet mientras el Modo Búnker esté activo. Ábrelo primero si deseas autorizar la consulta."
            )

        proy_id = proyecto_id or None
        proy_activo = self.proyectos.obtener_proyecto(proy_id) if proy_id else None
        sesion_id_activa = self._asegurar_sesion_chat(
            sesion_id=sesion_id,
            proyecto_id=proy_id,
            proy_activo=proy_activo,
            modelo_id=modelo_id,
        )

        res_cmd = self._ejecutar_comando_chat(msg, sesion_id_activa, proy_activo, proy_id)
        if res_cmd is not None:
            return {"comando_resultado": res_cmd}

        if motor_emb_id:
            self.motor_emb_id = motor_emb_id

        modelo_objetivo = modelo_id or self.modelo_activo_id
        huerfano_sin_clave = (
            isinstance(self.cliente, ClienteLlamaOffline)
            and not getattr(self.cliente, "api_key", None)
            and not self.gestor_server.esta_activo()
        )
        necesita_arranque = (
            not _cliente_disponible(self.cliente)
            or huerfano_sin_clave
            or bool(modelo_id and self.modelo_activo_id and modelo_id != self.modelo_activo_id)
        )
        if necesita_arranque:
            if not modelo_objetivo:
                parejas = obtener_parejas_recomendadas(self.cache)
                modelo_objetivo = parejas[0]["modelo_gen_id"] if parejas else "qwen2.5-3b-chat-q4"
            self.iniciar_motor(modelo_objetivo, motor_emb_id=motor_emb_id)

        if sesion_id_activa not in self._slots_restaurados and hasattr(self.cliente, "restaurar_slot"):
            ruta_slot = DIRECTORIO_RAIZ_GUARIDA / "kv_slots" / f"slot_{sesion_id_activa}.bin"
            if ruta_slot.is_file():
                try:
                    self.cliente.restaurar_slot(0, ruta_slot.name)
                except Exception:
                    pass
            self._slots_restaurados.add(sesion_id_activa)

        redacciones_privacidad = 0
        if self.proyectos.sanitizador.necesita_sanitizacion(msg):
            res_san = self.proyectos.sanitizador.sanitizar_texto(
                msg, origen=f"web:{sesion_id_activa}"
            )
            if res_san.total_redacciones > 0:
                msg = res_san.texto_sanitizado
                redacciones_privacidad = res_san.total_redacciones

        hechos_detectados: list[dict[str, Any]] = []
        for subj, pred, obj in extraer_hechos_declarativos(msg):
            sha_msg = hashlib.sha256(msg.encode("utf-8")).hexdigest()
            hid = self.proyectos.registrar_hecho(
                subj,
                pred,
                obj,
                proyecto_id=proy_id,
                sesion_id=sesion_id_activa,
                origen_tipo="chat",
                sha_origen=sha_msg,
            )
            hechos_detectados.append(
                {"id": hid, "sujeto": subj, "predicado": pred, "objeto": obj}
            )

        ajuste_fino = self.obtener_ajuste_fino()
        prompt_sistema = ajuste_fino["prompt_madre"]
        modo_clinico_turno = self._es_contexto_clinico_activo(modelo_objetivo)
        cam_perfil = self.resolver_perfil_cam_turno(
            modelo_objetivo,
            msg,
            modo_clinico=modo_clinico_turno,
            tiene_proyecto=bool(proy_activo),
        )
        temperatura_turno = float(ajuste_fino.get("temperatura", TEMPERATURA_BASE_CALIBRADA))
        if cam_perfil.get("aplicado") and not ajuste_fino.get("modificado_manual"):
            temperatura_turno = float(cam_perfil.get("temperature", temperatura_turno))
            prompt_cam = str(cam_perfil.get("prompt_texto") or "").strip()
            if prompt_cam:
                loc_cfg = self.obtener_config_idioma_normativa()
                prompt_sistema = f"{prompt_cam} {loc_cfg['prompt_idioma']}".strip()
        if modo_clinico_turno:
            prompt_sistema += instrucciones_herramientas_clinicas_para_prompt()
        historial_previo = self.proyectos.obtener_historial_sesion(sesion_id_activa)

        fuentes_turno: list[dict[str, Any]] = []
        datos_rag_turno: Optional[dict[str, Any]] = None
        prompt_usuario_final = msg
        try:
            est_srv = self.gestor_server.obtener_estado() or {}
        except Exception:
            est_srv = {}
        ctx_srv, ctx_nativo_modelo = self._obtener_info_contexto_modelo(est_srv)
        tokens_proyecto_total = 0
        tokens_archivos_consultados = 0
        tokens_ahorrados_ast = 0
        tokens_ahorrados_dedup_kv = 0
        tokens_ctx_enviado = 0
        max_tokens_turno = 1024
        estado_cache = self._estados_cache_sesion.setdefault(
            sesion_id_activa, EstadoCacheSesion(session_id=sesion_id_activa)
        )

        seleccion_archivos: Optional[list[str]] = None
        if archivos_seleccionados is not None:
            seleccion_archivos = [
                str(a).strip() for a in archivos_seleccionados if str(a).strip()
            ]
        modo_rag_norm = str(modo_rag or "exclusivo").strip().lower()
        if modo_rag_norm not in ("exclusivo", "complementario", "general"):
            modo_rag_norm = "exclusivo"
        if seleccion_archivos is not None and len(seleccion_archivos) == 0:
            modo_rag_norm = "general"
        rag_desactivado_por_seleccion = modo_rag_norm == "general"

        if proy_activo:
            if (
                proy_activo["id"] not in self.proyectos._chunks_texto
                and proy_activo["id"] not in self.proyectos._arboles_codigo
            ):
                self.proyectos.escanear_e_indexar_proyecto(
                    proy_activo["id"], modelo_emb_id=self.motor_emb_id
                )

            docs_idx = self.cache.listar_documentos_proyecto(proy_activo["id"])
            tokens_proyecto_total = sum(int(d.get("n_tokens_est") or 0) for d in docs_idx)
            if not rag_desactivado_por_seleccion:
                if docs_idx:
                    if modo_rag_norm == "complementario":
                        prompt_sistema += (
                            f"\n\n[PROYECTO ACTIVO]: '{proy_activo['nombre']}' (MODO COMPLEMENTARIO / ORIENTATIVO).\n"
                            "DIRECTIVAS DE USO COMPLEMENTARIO DE DOCUMENTACIÓN:\n"
                            "1. Toma los fragmentos en [Contexto del Repositorio/Documentación] como orientación y referencia prioritaria para tu respuesta.\n"
                            "2. NO te limites exclusivamente a esos fragmentos: puedes completar y enriquecer tu respuesta con tu conocimiento general cuando la documentación no cubra algún aspecto.\n"
                            "3. Distingue con claridad qué información procede de los documentos consultados y qué parte aporta tu conocimiento general.\n"
                            "4. Siempre que uses datos de los fragmentos, cita la referencia completa (nombre del documento o archivo, ruta, líneas/páginas, artículos o secciones exactas).\n"
                            "5. Para listar los archivos indexados del proyecto, indícale al usuario que use el comando '/ficheros'."
                        )
                    else:
                        prompt_sistema += (
                            f"\n\n[PROYECTO ACTIVO]: '{proy_activo['nombre']}'.\n"
                            "DIRECTIVAS ESTRICTAS DE RESPUESTA Y FIDELIDAD DOCUMENTAL:\n"
                            "1. Responde ÚNICAMENTE basándote en la información explícita de los fragmentos en [Contexto del Repositorio/Documentación].\n"
                            "2. Si la información no aparece en los fragmentos citados, responde con total sinceridad: "
                            "'No consta en los fragmentos disponibles del documento consultado'.\n"
                            "3. NUNCA inventes requisitos, normativas, excepciones ni nombres de documentos o archivos que no se indiquen explícitamente en el contexto.\n"
                            "4. Cita siempre la referencia completa que sustenta tu respuesta (nombre del documento o archivo, ruta, líneas/páginas, artículos o secciones exactas).\n"
                            "5. Para listar los archivos indexados del proyecto, indícale al usuario que use el comando '/ficheros'."
                        )

                consulta_rag = msg
                if len(historial_previo) >= 2 and len(msg.split()) < 15:
                    previos_usr = [m["contenido"] for m in historial_previo if m["rol"] == "user"]
                    if previos_usr:
                        consulta_rag = f"{previos_usr[-1]} {msg}"

                t_busq_0 = time.perf_counter()
                tokens_hist_est = sum(
                    estimar_tokens_rapido(m.get("contenido", "")) for m in historial_previo
                )
                decision_rag = self._controlador_contexto.evaluar_presupuesto(
                    consulta_rag,
                    ctx_disponible_tokens=ctx_srv,
                    tokens_historial_est=tokens_hist_est,
                )
                decision_ruta = self.proyectos.enrutador.decidir(
                    consulta=msg,
                    modo="codigo",
                    historial_turnos=len(historial_previo) // 2,
                )
                max_tokens_turno = max(384, min(1024, decision_ruta.max_tokens))
                top_k_turno = min(decision_rag.top_k_sugerido, decision_ruta.top_k_sugerido)

                res_m3 = self.proyectos.verificar_cambios_y_prefetch_proyecto(
                    proy_activo["id"],
                    msg,
                    presupuesto_tokens=decision_rag.presupuesto_tokens_rag,
                )
                hit_jit = res_m3.get("hit_jit")
                usar_hit_jit = bool(hit_jit and hit_jit.get("contexto"))
                if usar_hit_jit and seleccion_archivos is not None:
                    seleccion_norm = {a.replace("\\", "/") for a in seleccion_archivos}
                    fuentes_jit = hit_jit.get("fuentes") or []
                    usar_hit_jit = bool(fuentes_jit) and all(
                        str(f.get("archivo", "")).replace("\\", "/") in seleccion_norm
                        for f in fuentes_jit
                    )
                if usar_hit_jit:
                    ctx_doc = str(hit_jit["contexto"])
                    fuentes_turno = list(hit_jit.get("fuentes") or [])
                else:
                    ctx_doc, fuentes_turno = self.proyectos.buscar_contexto_hibrido(
                        proyecto_id=proy_activo["id"],
                        consulta=consulta_rag,
                        top_k=top_k_turno,
                        presupuesto_tokens=decision_rag.presupuesto_tokens_rag,
                        decision_presupuesto=decision_rag,
                        archivos_seleccionados=seleccion_archivos,
                    )
                t_busq_1 = time.perf_counter()

                t_ctx_0 = time.perf_counter()
                tokens_ctx = 0
                tokens_ctx_antes_kv = estimar_tokens_rapido(ctx_doc) if ctx_doc else 0
                if ctx_doc:
                    ctx_doc, _omitidos_kv = estado_cache.filtrar_rag_ya_en_kv(ctx_doc)
                if ctx_doc:
                    prompt_usuario_final = (
                        f"{msg}\n\n[Contexto del Repositorio/Documentación]:\n{ctx_doc}"
                    )
                    tokens_ctx = estimar_tokens_rapido(ctx_doc)
                tokens_ctx_enviado = tokens_ctx
                tokens_ahorrados_dedup_kv = max(0, tokens_ctx_antes_kv - tokens_ctx)
                t_ctx_1 = time.perf_counter()

                n_fragmentos = len(self.proyectos._chunks_texto.get(proy_activo["id"], []))
                ficheros_consultados = list(
                    dict.fromkeys(f.get("archivo", "") for f in fuentes_turno if f.get("archivo"))
                )
                ficheros_set = set(ficheros_consultados)
                tokens_archivos_consultados = sum(
                    int(d.get("n_tokens_est") or 0)
                    for d in docs_idx
                    if d.get("ruta_relativa") in ficheros_set
                )
                if tokens_archivos_consultados > tokens_ctx_antes_kv:
                    tokens_ahorrados_ast = tokens_archivos_consultados - tokens_ctx_antes_kv
                elif docs_idx and tokens_proyecto_total > tokens_ctx_antes_kv:
                    tokens_ahorrados_ast = tokens_proyecto_total - tokens_ctx_antes_kv
                else:
                    tokens_ahorrados_ast = 0
                datos_rag_turno = {
                    "tiempo_busqueda_ms": (t_busq_1 - t_busq_0) * 1000.0,
                    "fragmentos_evaluados": n_fragmentos,
                    "fragmentos_citados": len(fuentes_turno),
                    "top_score": fuentes_turno[0].get("relevancia") if fuentes_turno else None,
                    "tiempo_contexto_ms": (t_ctx_1 - t_ctx_0) * 1000.0,
                    "tokens_contexto": tokens_ctx,
                    "chars_contexto": len(ctx_doc) if ctx_doc else 0,
                    "ficheros_consultados": ficheros_consultados,
                    "complejidad_rag": decision_rag.complejidad,
                    "presupuesto_tokens_rag": decision_rag.presupuesto_tokens_rag,
                }

        if proy_activo is None and modo_clinico_turno and len(msg.split()) >= 4:
            try:
                self._asegurar_rag_clinico_si_aplica([modelo_objetivo] if modelo_objetivo else [])
                res_esp = self.rag_especialidades.consultar_rag_especialidad(
                    especialidad="psicologia_psiquiatria",
                    consulta=msg,
                    top_k=2,
                )
                fuentes_esp = [
                    f for f in (res_esp.get("fuentes") or [])
                    if float(f.get("relevancia") or 0.0) >= 0.25
                ]
                ctx_esp = str(res_esp.get("contexto") or "").strip()
                if fuentes_esp and ctx_esp:
                    if len(ctx_esp) > 1200:
                        ctx_esp = ctx_esp[:1200].rsplit("\n", 1)[0] + "\n..."
                    fuentes_turno = fuentes_esp
                    prompt_usuario_final = (
                        f"{msg}\n\n[Referencia Clinica Breve]:\n{ctx_esp}"
                    )
                    tokens_ctx_enviado = estimar_tokens_rapido(ctx_esp)
            except Exception:
                pass

        ctx_doc_verificacion = (
            ctx_doc if (proy_activo is not None and "ctx_doc" in locals() and ctx_doc) else ""
        )
        ruta_proy_activa = (
            (proy_activo.get("ruta_raiz") or proy_activo.get("ruta_directorio") or proy_activo.get("ruta"))
            if proy_activo
            else None
        )
        zero_turn = pre_inferencia_zero_turn(msg, raiz_proyecto=ruta_proy_activa)
        if zero_turn.get("activo") and zero_turn.get("contexto_inyectado"):
            prompt_usuario_final = (
                f"{prompt_usuario_final}\n\n[Datos Verificados Pre-Inferencia]:\n{zero_turn['contexto_inyectado']}"
            )

        if (autorizar_internet or solicita_web) and not self.modo_bunker_cerrado:
            res_web = self.consultar_internet(
                consulta_web,
                autorizado=True,
                permitir_fuentes_no_verificadas=permitir_fuentes_no_verificadas,
            )
            if res_web.get("requiere_confirmacion_insegura"):
                doms = ", ".join(res_web.get("dominios_no_verificados") or [])
                riesgos_md = "\n".join(f"- {r}" for r in (res_web.get("riesgos") or []))
                return {
                    "comando_resultado": {
                        "sesion_id": sesion_id_activa,
                        "respuesta": (
                            f"**Aviso de seguridad y contraste de fuentes:** no se encontraron fuentes oficiales o verificadas para esta consulta.\n\n"
                            f"Dominios externos detectados: `{doms}`\n\n"
                            f"**Riesgos de consultar fuentes no verificadas:**\n{riesgos_md}\n\n"
                            "¿Deseas autorizar igualmente la búsqueda en estas fuentes no verificadas?"
                        ),
                        "comando": True,
                        "fuentes": [],
                        "metricas": None,
                        "hechos_detectados": [],
                        "redacciones_privacidad": 0,
                        "requiere_confirmacion_web_insegura": True,
                        "consulta_web_original": mensaje,
                        "dominios_no_verificados": res_web.get("dominios_no_verificados") or [],
                        "riesgos_web": res_web.get("riesgos") or [],
                    }
                }
            if res_web.get("contexto"):
                prompt_usuario_final = (
                    f"{prompt_usuario_final}\n\n"
                    "[Información Actualizada de Internet (autorizada por el usuario)]:\n"
                    "Usa estos datos reales obtenidos ahora mismo de internet para responder directamente con la información completa "
                    "(tablas, posiciones, cifras o hechos). No invites al usuario a consultar enlaces externos por su cuenta si los datos figuran abajo.\n\n"
                    f"{res_web['contexto']}"
                )
                fuentes_turno.extend(res_web.get("fuentes") or [])

        ctx_memoria = self.proyectos.formatear_contexto_memoria_canonica(
            proyecto_id=proy_id, sesion_id=sesion_id_activa
        )
        estado_cache.registrar_prefijo(prompt_sistema, ctx_memoria)
        tokens_extra = max(1, (len(prompt_sistema) + len(ctx_memoria) + len(prompt_usuario_final)) // 3)
        estado_cache.compactar_si_necesario(tokens_extra_est=tokens_extra, ctx_size=ctx_srv)

        historial_convertido = [
            {"role": m["rol"], "content": m["contenido"]} for m in historial_previo
        ]
        historial_kv = estado_cache.obtener_historial_kv()
        historial_envio = (
            historial_kv
            if historial_kv and len(historial_kv) == len(historial_convertido)
            else historial_convertido
        )
        mensajes_envio = ensamblar_mensajes_cache_aware(
            prompt_sistema=prompt_sistema,
            ctx_memoria=ctx_memoria,
            historial_previo=historial_envio,
            prompt_usuario_final=prompt_usuario_final,
        )
        # Modelos basados en Mistral v0.1 (ej. BioMistral-7B) no soportan rol 'system' en su chat_template
        if modelo_objetivo and "mistral" in modelo_objetivo.lower() and mensajes_envio:
            sys_parts = [m["content"] for m in mensajes_envio if m.get("role") == "system"]
            sin_sys = [dict(m) for m in mensajes_envio if m.get("role") != "system"]
            if sys_parts and sin_sys and sin_sys[0].get("role") == "user":
                sin_sys[0]["content"] = "\n\n".join(sys_parts) + "\n\n" + sin_sys[0]["content"]
                mensajes_envio = sin_sys

        return {
            "comando_resultado": None,
            "msg": msg,
            "sesion_id_activa": sesion_id_activa,
            "mensajes_envio": mensajes_envio,
            "max_tokens": max_tokens_turno,
            "tokens_msg": estimar_tokens_rapido(msg),
            "prompt_usuario_final": prompt_usuario_final,
            "ctx_srv": ctx_srv,
            "ctx_nativo_modelo": ctx_nativo_modelo,
            "modelo_activo_id": self.modelo_activo_id or modelo_id,
            "tokens_proyecto_total": tokens_proyecto_total,
            "tokens_archivos_consultados": tokens_archivos_consultados,
            "tokens_ahorrados_ast": tokens_ahorrados_ast,
            "tokens_ahorrados_dedup_kv": tokens_ahorrados_dedup_kv,
            "tokens_ctx_enviado": tokens_ctx_enviado,
            "estado_cache": estado_cache,
            "fuentes_turno": fuentes_turno,
            "datos_rag_turno": datos_rag_turno,
            "hechos_detectados": hechos_detectados,
            "redacciones_privacidad": redacciones_privacidad,
            "modo_clinico": modo_clinico_turno,
            "modo_rag": modo_rag_norm if "modo_rag_norm" in locals() else "general",
            "ruta_proyecto_activa": ruta_proy_activa,
            "ctx_doc_verificacion": ctx_doc_verificacion,
            "arnes_zero_turn": zero_turn.get("herramientas") or [],
            "temperatura_turno": temperatura_turno,
            "cam_perfil": cam_perfil,
        }

    def _finalizar_turno_chat(
        self,
        prep: dict[str, Any],
        contenido_asistente: str,
        resp: dict[str, Any],
        tiempo_total_s: float,
        ttft_s: Optional[float] = None,
    ) -> dict[str, Any]:
        """Calcula métricas, registra en BD/KV-cache y persiste el slot en disco si procede."""
        metricas = calcular_metricas_interaccion(
            tokens_mensaje=prep["tokens_msg"],
            respuesta_api=resp,
            tiempo_total_s=tiempo_total_s,
            cliente=self.cliente,
            contenido_salida=contenido_asistente,
            metricas_rag=prep["datos_rag_turno"],
        )
        enviado = int(metricas.get("tokens_enviados_realmente") or 0)
        salida = int(metricas.get("tokens_generados") or 0)
        reutilizado_kv = min(enviado, max(0, int(metricas.get("tokens_cache_kv") or 0)))
        ahorrado_ast = max(0, int(prep.get("tokens_ahorrados_ast") or 0))
        ahorrado_dedup_kv = max(0, int(prep.get("tokens_ahorrados_dedup_kv") or 0))
        ahorrado_total = ahorrado_ast + ahorrado_dedup_kv + reutilizado_kv
        sin_ahorro = enviado + ahorrado_ast + ahorrado_dedup_kv
        ahorro_pct = round((ahorrado_total / sin_ahorro) * 100.0, 1) if sin_ahorro > 0 else 0.0

        ctx_real = max(1, int(prep.get("ctx_srv") or 4096))
        ocupado = enviado + salida
        uso_pct = round(min(100.0, (ocupado / ctx_real) * 100.0), 1)
        libre = max(0, ctx_real - ocupado)

        ttft_eff = ttft_s
        if ttft_eff is None and metricas.get("prompt_ms"):
            try:
                ttft_eff = float(metricas["prompt_ms"]) / 1000.0
            except (TypeError, ValueError):
                ttft_eff = None

        metricas["ttft_s"] = round(ttft_eff, 2) if ttft_eff is not None else None
        metricas["modelo_id"] = prep.get("modelo_activo_id")
        metricas["precision"] = self._obtener_precision_modelo_activo(
            prep.get("modelo_activo_id"), prep["fuentes_turno"]
        )
        metricas["contexto"] = {
            "enviado_tokens": enviado,
            "salida_tokens": salida,
            "mensaje_tokens": int(metricas.get("tokens_mensaje") or 0),
            "rag_tokens": int(prep.get("tokens_ctx_enviado") or 0),
            "ahorrado_tokens": ahorrado_total,
            "ahorro_pct": ahorro_pct,
            "ahorrado_ast_tokens": ahorrado_ast,
            "ahorrado_dedup_kv_tokens": ahorrado_dedup_kv,
            "reutilizado_kv_tokens": reutilizado_kv,
            "sin_ahorro_tokens": sin_ahorro,
            "proyecto_total_tokens": int(prep.get("tokens_proyecto_total") or 0),
            "archivos_consultados_tokens": int(prep.get("tokens_archivos_consultados") or 0),
            "ventana_real_modelo_tokens": ctx_real,
            "ctx_nativo_modelo_tokens": prep.get("ctx_nativo_modelo"),
            "ocupado_tokens": ocupado,
            "libre_tokens": libre,
            "uso_pct": uso_pct,
        }
        estado_cache = prep["estado_cache"]
        estado_cache.registrar_telemetria_turno(
            prompt_tokens=metricas.get("tokens_enviados_realmente", 0),
            cache_n=metricas.get("tokens_cache_kv"),
            prompt_eval_n=metricas.get("prompt_eval_tokens"),
        )
        estado_cache.registrar_turno_kv(
            prompt_usuario_enviado=prep["prompt_usuario_final"],
            respuesta_asistente=contenido_asistente,
            msg_usuario_limpio=prep["msg"],
            ctx_size=prep["ctx_srv"],
        )

        sesion_id_activa = prep["sesion_id_activa"]
        self.proyectos.registrar_mensaje(
            sesion_id=sesion_id_activa,
            rol="user",
            contenido=prep["msg"],
            tokens_prompt=metricas["tokens_mensaje"],
        )
        self.proyectos.registrar_mensaje(
            sesion_id=sesion_id_activa,
            rol="assistant",
            contenido=contenido_asistente,
            fuentes=prep["fuentes_turno"] if prep["fuentes_turno"] else None,
            tokens_generados=metricas["tokens_generados"],
        )
        if hasattr(self.cliente, "guardar_slot"):
            try:
                self.cliente.guardar_slot(0, f"slot_{sesion_id_activa}.bin")
            except Exception:
                pass

        verificacion_arnes: Optional[dict[str, Any]] = None
        if prep.get("fuentes_turno") and prep.get("ctx_doc_verificacion"):
            archivos_validos = [
                str(f.get("archivo") or "")
                for f in prep["fuentes_turno"]
                if f.get("archivo")
            ]
            verificacion_arnes = verificar_anclas_respuesta(
                contenido_asistente,
                prep["ctx_doc_verificacion"],
                archivos_validos=archivos_validos,
            )
            metricas["verificacion_arnes"] = verificacion_arnes
        if prep.get("arnes_zero_turn"):
            metricas["arnes_zero_turn"] = prep["arnes_zero_turn"]

        self._consola(
            f"Respuesta lista ({metricas.get('tokens_generados', 0)} tok · "
            f"{metricas.get('tg_tok_s', 0):.1f} tok/s · {metricas.get('latencia_s', 0):.2f}s · "
            f"enviado={metricas.get('tokens_enviados_realmente', 0)} tok · "
            f"ahorrado={metricas.get('tokens_ahorrados_real', 0)} tok)",
            "CHAT",
        )
        return {
            "sesion_id": sesion_id_activa,
            "respuesta": contenido_asistente,
            "fuentes": prep["fuentes_turno"],
            "metricas": _serializar_json(metricas),
            "cache_sesion": estado_cache.a_dict(),
            "hechos_detectados": prep["hechos_detectados"],
            "redacciones_privacidad": prep["redacciones_privacidad"],
            "verificacion_arnes": verificacion_arnes,
            "cam_perfil": prep.get("cam_perfil"),
            "solicitudes_so_pendientes": self.listar_solicitudes_so(solo_pendientes=True),
            "comando": False,
        }

    def _ejecutar_turno_hibrido_cam(
        self,
        prep: dict[str, Any],
        segmentos_hib: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], str]:
        """Resuelve cada segmento de una consulta hibrida con su temperatura optima y reunifica la respuesta."""
        mensajes_base = list(prep["mensajes_envio"])
        respuestas_parciales: list[dict[str, Any]] = []
        ultimo_resp: dict[str, Any] = {}
        max_tok_seg = max(256, int(prep["max_tokens"]) // max(1, len(segmentos_hib)))

        self._consola(
            f"Consulta híbrida CAM detectada ({len(segmentos_hib)} segmentos): "
            + ", ".join(f"{s['categoria']}@T={s['temperature']}" for s in segmentos_hib),
            "CHAT",
        )
        for seg in segmentos_hib:
            mensajes_seg = [dict(m) for m in mensajes_base]
            if mensajes_seg and mensajes_seg[-1].get("role") == "user":
                mensajes_seg[-1]["content"] = seg["texto"]
            if seg.get("prompt_texto") and mensajes_seg and mensajes_seg[0].get("role") == "system":
                mensajes_seg[0]["content"] = f"{seg['prompt_texto']}\n\n{mensajes_seg[0]['content']}"
            r_seg = self.cliente.completar_chat(
                mensajes=mensajes_seg,
                temperatura=float(seg.get("temperature", 0.3)),
                max_tokens=max_tok_seg,
                timeout=300.0,
                id_slot=0,
                cache_prompt=True,
            )
            ultimo_resp = r_seg
            el = r_seg.get("choices", [])
            txt_seg = (el[0].get("message", {}).get("content", "") if el else "").strip()
            respuestas_parciales.append({
                "categoria": seg["categoria"],
                "etiqueta": seg.get("etiqueta") or seg["categoria"],
                "temperature": seg.get("temperature"),
                "contenido": txt_seg,
            })

        bloques_validos = [p for p in respuestas_parciales if p["contenido"]]
        if len(bloques_validos) <= 1:
            return ultimo_resp, (bloques_validos[0]["contenido"] if bloques_validos else "")

        resumen_bloques = "\n\n".join(
            f"### Parte {i + 1} ({p['etiqueta']}, T={p['temperature']})\n{p['contenido']}"
            for i, p in enumerate(bloques_validos)
        )
        try:
            r_sint = self.cliente.completar_chat(
                mensajes=[
                    {
                        "role": "system",
                        "content": "Integra y unifica las respuestas parciales en una sola respuesta coherente, ordenada y con buen formato, sin perder datos ni código.",
                    },
                    {
                        "role": "user",
                        "content": f"Consulta original:\n{prep['msg']}\n\nRespuestas parciales a integrar:\n{resumen_bloques}",
                    },
                ],
                temperatura=0.25,
                max_tokens=prep["max_tokens"],
                timeout=300.0,
                id_slot=0,
                cache_prompt=False,
            )
            el_s = r_sint.get("choices", [])
            txt_s = (el_s[0].get("message", {}).get("content", "") if el_s else "").strip()
            if txt_s:
                return r_sint, txt_s
        except Exception:
            pass
        return ultimo_resp, resumen_bloques

    def procesar_turno_chat(
        self,
        mensaje: str,
        sesion_id: Optional[str] = None,
        proyecto_id: Optional[str] = None,
        modelo_id: Optional[str] = None,
        motor_emb_id: Optional[str] = None,
        archivos_seleccionados: Optional[list[str]] = None,
        modo_rag: Optional[str] = None,
        autorizar_internet: bool = False,
        permitir_fuentes_no_verificadas: bool = False,
    ) -> dict[str, Any]:
        """Procesa un comando o turno conversacional con RAG local, memoria declarativa y métricas."""
        prep = self._preparar_turno_chat(
            mensaje=mensaje,
            sesion_id=sesion_id,
            proyecto_id=proyecto_id,
            modelo_id=modelo_id,
            motor_emb_id=motor_emb_id,
            archivos_seleccionados=archivos_seleccionados,
            modo_rag=modo_rag,
            autorizar_internet=autorizar_internet,
            permitir_fuentes_no_verificadas=permitir_fuentes_no_verificadas,
        )
        if prep["comando_resultado"] is not None:
            return prep["comando_resultado"]

        t_inicio = time.perf_counter()
        temp_turno = float(
            prep.get("temperatura_turno", self.obtener_ajuste_fino().get("temperatura", TEMPERATURA_BASE_CALIBRADA))
        )
        cam_perfil = prep.get("cam_perfil") or {}
        segmentos_hib = cam_perfil.get("segmentos_hibridos") or []
        es_hibrida_activa = (
            bool(cam_perfil.get("aplicado"))
            and bool(cam_perfil.get("es_hibrida"))
            and len(segmentos_hib) >= 2
            and not prep.get("modo_clinico")
            and not bool(self.obtener_ajuste_fino().get("modificado_manual"))
        )
        if es_hibrida_activa:
            resp, contenido_asistente = self._ejecutar_turno_hibrido_cam(prep, segmentos_hib)
        else:
            self._consola(
                f"Consultando modelo '{self.modelo_activo_id or 'local'}' "
                f"(mensajes={len(prep['mensajes_envio'])}, RAG={len(prep['fuentes_turno'])} fuentes, temp={temp_turno:.2f})...",
                "CHAT",
            )
            resp = self._completar_chat_con_recuperacion_vulkan(
                mensajes=prep["mensajes_envio"],
                temperatura=temp_turno,
                max_tokens=prep["max_tokens"],
                timeout=300.0,
                id_slot=0,
                cache_prompt=True,
            )
            elecciones = resp.get("choices", [])
            contenido_asistente = (
                elecciones[0].get("message", {}).get("content", "") if elecciones else ""
            )

        # Bucle autonomo de herramientas clinicas (hasta 2 rondas)
        if prep.get("modo_clinico"):
            mensajes_loop = list(prep["mensajes_envio"])
            for _ in range(2):
                llamada = extraer_llamada_herramienta_clinica(contenido_asistente)
                if not llamada:
                    break
                nom_tool, args_tool = llamada
                self._consola(f"Modelo invoco herramienta clinica '{nom_tool}'...", "CLINICA")
                try:
                    res_tool = self.apoyo_clinico.ejecutar_herramienta_clinica(nom_tool, args_tool)
                    obs_txt = exportar_json_estandar(res_tool, compacto=True)
                except Exception as exc_tool:
                    obs_txt = exportar_json_estandar({"error": str(exc_tool)}, compacto=True)
                mensajes_loop.append({"role": "assistant", "content": contenido_asistente})
                mensajes_loop.append(
                    {
                        "role": "user",
                        "content": f"[RESULTADO HERRAMIENTA {nom_tool}]:\n{obs_txt}\n\nElabora ahora la respuesta clinica completa para el profesional.",
                    }
                )
                resp = self.cliente.completar_chat(
                    mensajes=mensajes_loop,
                    temperatura=temp_turno,
                    max_tokens=prep["max_tokens"],
                    timeout=300.0,
                    id_slot=0,
                    cache_prompt=True,
                )
                elecciones = resp.get("choices", [])
                contenido_asistente = (
                    elecciones[0].get("message", {}).get("content", "") if elecciones else ""
                )

        # Bucle autonomo universal del Arnes Cognitivo (IDEA-079, max 2 rondas)
        else:
            mensajes_loop = list(prep["mensajes_envio"])
            for _ in range(2):
                llamadas = extraer_llamadas_herramienta_universal(contenido_asistente)
                if not llamadas:
                    break
                resultados_ronda: list[dict[str, Any]] = []
                for ll in llamadas[:3]:
                    try:
                        res_ll = self._despachar_herramienta_chat(
                            ll["name"],
                            ll.get("arguments"),
                            ruta_proyecto_activa=prep["ruta_proyecto_activa"],
                            proyecto_id=prep.get("proyecto_id"),
                        )
                        resultados_ronda.append({"tool": ll["name"], "ok": True, "data": res_ll})
                    except Exception as exc_ll:
                        resultados_ronda.append({"tool": ll["name"], "ok": False, "error": str(exc_ll)})
                obs_compacto = exportar_json_estandar(resultados_ronda, compacto=True)
                mensajes_loop.append({"role": "assistant", "content": contenido_asistente})
                mensajes_loop.append({
                    "role": "user",
                    "content": f"[RESULTADO ARNES]:\n{obs_compacto}\n\nResponde de forma directa usando estos datos verificados.",
                })
                resp = self.cliente.completar_chat(
                    mensajes=mensajes_loop,
                    temperatura=temp_turno,
                    max_tokens=prep["max_tokens"],
                    timeout=300.0,
                    id_slot=0,
                    cache_prompt=True,
                )
                elecciones = resp.get("choices", [])
                contenido_asistente = (
                    elecciones[0].get("message", {}).get("content", "") if elecciones else ""
                )

        tiempo_total_s = time.perf_counter() - t_inicio
        return self._finalizar_turno_chat(prep, contenido_asistente, resp, tiempo_total_s)

    def procesar_turno_chat_stream(
        self,
        mensaje: str,
        sesion_id: Optional[str] = None,
        proyecto_id: Optional[str] = None,
        modelo_id: Optional[str] = None,
        motor_emb_id: Optional[str] = None,
        archivos_seleccionados: Optional[list[str]] = None,
        modo_rag: Optional[str] = None,
        autorizar_internet: bool = False,
        permitir_fuentes_no_verificadas: bool = False,
    ):
        """Genera eventos SSE (`delta` y `fin`) para el turno conversacional web."""
        prep = self._preparar_turno_chat(
            mensaje=mensaje,
            sesion_id=sesion_id,
            proyecto_id=proyecto_id,
            modelo_id=modelo_id,
            motor_emb_id=motor_emb_id,
            archivos_seleccionados=archivos_seleccionados,
            modo_rag=modo_rag,
            autorizar_internet=autorizar_internet,
            permitir_fuentes_no_verificadas=permitir_fuentes_no_verificadas,
        )
        if prep["comando_resultado"] is not None:
            yield {"tipo": "fin", "payload": prep["comando_resultado"]}
            return

        t_inicio = time.perf_counter()
        temp_turno = float(
            prep.get("temperatura_turno", self.obtener_ajuste_fino().get("temperatura", TEMPERATURA_BASE_CALIBRADA))
        )
        self._consola(
            f"Consultando en streaming '{self.modelo_activo_id or 'local'}' "
            f"(mensajes={len(prep['mensajes_envio'])}, RAG={len(prep['fuentes_turno'])} fuentes, temp={temp_turno:.2f})...",
            "CHAT",
        )
        resp: dict[str, Any] = {}
        contenido_asistente = ""
        emitio_delta = False
        ttft_s: Optional[float] = None

        if hasattr(self.cliente, "completar_chat_stream"):
            try:
                for ev in self.cliente.completar_chat_stream(
                    mensajes=prep["mensajes_envio"],
                    temperatura=temp_turno,
                    max_tokens=prep["max_tokens"],
                    timeout=300.0,
                    id_slot=0,
                    cache_prompt=True,
                ):
                    if ev.get("tipo") == "delta":
                        frag = str(ev.get("texto") or "")
                        if frag:
                            if ttft_s is None:
                                ttft_s = time.perf_counter() - t_inicio
                            emitio_delta = True
                            yield {"tipo": "delta", "texto": frag}
                    elif ev.get("tipo") == "fin":
                        resp = ev.get("respuesta") or {}
                        contenido_asistente = str(ev.get("contenido") or "")
            except Exception:
                if emitio_delta:
                    raise

        if not resp and not emitio_delta:
            resp = self._completar_chat_con_recuperacion_vulkan(
                mensajes=prep["mensajes_envio"],
                temperatura=temp_turno,
                max_tokens=prep["max_tokens"],
                timeout=300.0,
                id_slot=0,
                cache_prompt=True,
            )
            elecciones = resp.get("choices", [])
            contenido_asistente = (
                elecciones[0].get("message", {}).get("content", "") if elecciones else ""
            )
            if contenido_asistente:
                if ttft_s is None:
                    ttft_s = time.perf_counter() - t_inicio
                yield {"tipo": "delta", "texto": contenido_asistente}

        # Bucle autonomo universal del Arnes Cognitivo (IDEA-079, max 2 rondas)
        else:
            mensajes_loop = list(prep["mensajes_envio"])
            for _ in range(2):
                llamadas = extraer_llamadas_herramienta_universal(contenido_asistente)
                if not llamadas:
                    break
                resultados_ronda: list[dict[str, Any]] = []
                for ll in llamadas[:3]:
                    try:
                        res_ll = self._despachar_herramienta_chat(
                            ll["name"],
                            ll.get("arguments"),
                            ruta_proyecto_activa=prep["ruta_proyecto_activa"],
                            proyecto_id=prep.get("proyecto_id"),
                        )
                        resultados_ronda.append({"tool": ll["name"], "ok": True, "data": res_ll})
                    except Exception as exc_ll:
                        resultados_ronda.append({"tool": ll["name"], "ok": False, "error": str(exc_ll)})
                obs_compacto = exportar_json_estandar(resultados_ronda, compacto=True)
                mensajes_loop.append({"role": "assistant", "content": contenido_asistente})
                mensajes_loop.append({
                    "role": "user",
                    "content": f"[RESULTADO ARNES]:\n{obs_compacto}\n\nResponde de forma directa usando estos datos verificados.",
                })
                resp = self.cliente.completar_chat(
                    mensajes=mensajes_loop,
                    temperatura=temp_turno,
                    max_tokens=prep["max_tokens"],
                    timeout=300.0,
                    id_slot=0,
                    cache_prompt=True,
                )
                elecciones = resp.get("choices", [])
                contenido_asistente = (
                    elecciones[0].get("message", {}).get("content", "") if elecciones else ""
                )

        tiempo_total_s = time.perf_counter() - t_inicio
        payload = self._finalizar_turno_chat(
            prep, contenido_asistente, resp, tiempo_total_s, ttft_s=ttft_s
        )
        yield {"tipo": "fin", "payload": payload}

    def obtener_analitica_laboratorio(
        self,
        modelo_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Devuelve métricas globales de afinamiento, precisión, frentes de Pareto y contexto del búnker."""
        from guarida_manager.tuning.informes import GeneradorInformesTuning

        hw = self._obtener_hw()
        gen = GeneradorInformesTuning(gestor_cache=self.cache)
        analitica = gen.obtener_analitica_global(
            modelo_id=modelo_id or None,
            sesion_id=sesion_id or None,
            hw=hw,
        )

        total_proy = len(self.listar_proyectos())
        total_docs = 0
        total_nodos = 0
        with self.cache.sesion_proyectos() as conn:
            try:
                total_docs = int(conn.execute("SELECT COUNT(*) FROM documentos_proyecto;").fetchone()[0])
                total_nodos = int(conn.execute("SELECT COUNT(*) FROM nodos_ast;").fetchone()[0])
            except Exception:
                pass
        hechos_activos = len(self.proyectos.obtener_hechos_activos())

        analitica["estado_bunker"] = {
            "cpu": getattr(hw, "modelo_cpu", "") or getattr(hw, "cpu_nombre", "CPU local"),
            "ram_gb": round(float(getattr(hw, "ram_total_gb", 0.0) or 0.0), 1),
            "gpu": getattr(hw, "nombre_gpu_principal", "") or getattr(hw, "tipo_gpu_principal", "Integrada / CPU"),
            "gtt_gb": round(float(getattr(hw, "gtt_disponible_gb", 0.0) or 0.0), 1),
            "proyectos": total_proy,
            "documentos": total_docs,
            "nodos_ast": total_nodos,
            "hechos_memoria": hechos_activos,
            "modelo_activo": self.modelo_activo_id,
            "servidor_activo": bool(self.gestor_server.esta_activo() or _cliente_disponible(self.cliente)),
        }

        comp_bd = analitica.get("comparativa_ast")
        if comp_bd:
            analitica["comparativa_ast_efectiva"] = {**comp_bd, "origen": "medido_equipo"}
        else:
            analitica["comparativa_ast_efectiva"] = {
                "prompt_tokens_baseline": 8285,
                "prompt_tokens_arbol": 4444,
                "ahorro_tokens_pct": 46.4,
                "latencia_baseline_ms": 126260.0,
                "latencia_arbol_ms": 79850.0,
                "speedup_x": 1.58,
                "cache_hit_baseline_pct": 26.9,
                "cache_hit_arbol_pct": 54.1,
                "calidad_baseline_pct": 82.0,
                "calidad_arbol_pct": 94.0,
                "origen": "referencia_adr0015",
            }
        return analitica

    def generar_html_informe_sesion(self, sesion_id: Optional[str] = None) -> str:
        """Genera el informe HTML autocontenido (imprimible a PDF) para la sesión indicada o la última."""
        from guarida_manager.tuning.informes import GeneradorInformesTuning

        sid = sesion_id or None
        if not sid:
            with self.cache.sesion() as conn:
                fila = conn.execute("SELECT id FROM bench_sesiones ORDER BY inicio DESC LIMIT 1;").fetchone()
                if fila:
                    sid = str(fila["id"])
        gen = GeneradorInformesTuning(gestor_cache=self.cache)
        return gen.generar_html_informe_visual(sid or "", hw=self._obtener_hw())

    def ejecutar_demo_ast(self, proyecto_id: Optional[str] = None) -> dict[str, Any]:
        """Ejecuta una comparativa AST en vivo (si hay motor) o simulación determinista offline."""
        from guarida_manager.arbol_nodos import ArbolNodosCodigo
        from guarida_manager.tuning.bateria import BateriaEstresLlama
        from guarida_manager.tuning.perfiles import PerfilBateria

        if _cliente_disponible(self.cliente):
            perfil_demo = PerfilBateria(
                nombre="demo",
                descripcion="Demo interactiva AST",
                repeticiones_min=1,
                repeticiones_max=1,
                calentamientos_descartados=0,
                enfriamiento_segundos=0.0,
            )
            res = BateriaEstresLlama(self.cliente, perfil=perfil_demo).ejecutar_escenario_arbol_nodos()
            if res and isinstance(res[0].get("comparativa"), dict):
                return {
                    **res[0]["comparativa"],
                    "origen": "demo_en_vivo",
                }

        codigo_muestra = (
            "class MonitorIntegridadArchivos:\n"
            "    def __init__(self, raiz: str):\n"
            "        self.raiz = raiz\n\n"
            "    def escanear(self, ext: str = '.gguf') -> list:\n"
            "        return [self.raiz]\n\n"
            "class GestorBovedaCriptografica:\n"
            "    def derivar_clave_maestra(self, passphrase: str, salt_hex: str) -> bytes:\n"
            "        '''Aplica SHAKE-256 para derivar clave simetrica de 256 bits.'''\n"
            "        import hashlib\n"
            "        return hashlib.shake_256(passphrase.encode() + bytes.fromhex(salt_hex)).digest(32)\n\n"
            "    def sellar_boveda(self, payload: bytes) -> dict:\n"
            "        return {'estado': 'sellado', 'longitud': len(payload)}\n"
        )
        archivo_nombre = "boveda.py"
        consulta = "¿Qué función hash utiliza derivar_clave_maestra y cuántos bytes genera?"

        if proyecto_id:
            docs = self.cache.listar_documentos_proyecto(proyecto_id)
            py_doc = next((d for d in docs if str(d.get("ruta_relativa", "")).endswith(".py")), None)
            if py_doc:
                ruta_p = Path(py_doc["ruta_absoluta"])
                if ruta_p.is_file():
                    try:
                        codigo_muestra = ruta_p.read_text(encoding="utf-8", errors="replace")[:12000]
                        archivo_nombre = str(py_doc["ruta_relativa"])
                    except Exception:
                        pass

        arbol = ArbolNodosCodigo()
        arbol.construir_desde_codigo_python(codigo_muestra, ruta_archivo=archivo_nombre)
        tokens_completo = max(1, estimar_tokens_rapido(codigo_muestra))

        vocab = ["derivar", "clave", "maestra", "shake", "256", "hash", "digest", "bytes", "def", "class"]
        def _vec(txt: str) -> list[float]:
            low = txt.lower()
            v = [float(low.count(w)) for w in vocab]
            if sum(v) == 0.0:
                v[0] = 0.01
            return v

        arbol.indexar_embeddings(_vec)
        nodos_rec = arbol.buscar_nodos_relevantes(_vec(consulta), top_k=1, consulta_texto=consulta)
        if nodos_rec:
            nodo_sel = nodos_rec[0][0]
            msg = arbol.generar_mensaje_inter_modelo(consulta, nodos_rec)
            ctx_ast = str(msg.payload.get("contexto_sintactico") or nodo_sel.firma)
            tokens_ast = max(1, estimar_tokens_rapido(ctx_ast))
            nodo_id = nodo_sel.id_nodo
        else:
            tokens_ast = max(1, tokens_completo // 3)
            nodo_id = f"{archivo_nombre}::raiz"

        ahorro = max(0.0, round(((tokens_completo - tokens_ast) / tokens_completo) * 100.0, 1))
        ratio_x = round(tokens_completo / max(1, tokens_ast), 2)
        return {
            "prompt_tokens_baseline": tokens_completo,
            "prompt_tokens_arbol": tokens_ast,
            "ahorro_tokens_pct": ahorro,
            "ratio_compresion_x": ratio_x,
            "nodos_totales": len(arbol.nodos),
            "nodo_recuperado": nodo_id,
            "archivo_analizado": archivo_nombre,
            "calidad_baseline_pct": 82.0,
            "calidad_arbol_pct": 94.0,
            "origen": "simulacion_ast_offline",
        }


class ManejadorHTTPGuarida(BaseHTTPRequestHandler):
    """Manejador HTTP/JSON offline para la aplicación web GuarIdA."""

    server_version = "GuarIdA-Web/1.0"
    timeout = 15

    @property
    def controlador(self) -> ControladorWebGuarida:
        return self.server.controlador  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:
        logger.debug("HTTP %s - " + format, self.address_string(), *args)

    def _enviar_bytes(
        self,
        codigo: int,
        content_type: str,
        datos: bytes,
        cabeceras_extra: Optional[list[tuple[str, str]]] = None,
    ) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:",
        )
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        self.send_header("Cache-Control", "no-store")
        if cabeceras_extra:
            for k, v in cabeceras_extra:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(datos)

    def _enviar_json(
        self,
        codigo: int,
        payload: Any,
        cabeceras_extra: Optional[list[tuple[str, str]]] = None,
    ) -> None:
        cuerpo = json.dumps(_serializar_json(payload), ensure_ascii=False).encode("utf-8")
        self._enviar_bytes(codigo, "application/json; charset=utf-8", cuerpo, cabeceras_extra=cabeceras_extra)

    def _es_peticion_loopback_real(self) -> bool:
        """Comprueba la IP real del socket TCP mediante ipaddress (no la cabecera Host)."""
        return es_ip_loopback(self.client_address)

    def _es_proxy_local_confiable(self) -> bool:
        """Solo confia en cabeceras reenviadas cuando llegan por loopback con tunel activo."""
        return es_proxy_local_confiable(self.client_address, self.controlador.gestor_tunel.esta_activo())

    def _es_peticion_externa(self) -> bool:
        """Detecta si la petición llega desde fuera de loopback real o atravesando proxy/túnel."""
        return es_peticion_externa(self.client_address, self.headers)

    def _es_peticion_https(self) -> bool:
        return es_peticion_https(self.client_address, self.headers, self.controlador.gestor_tunel.esta_activo())

    def _validar_origen_csrf(self) -> bool:
        """Bloquea peticiones mutadoras cross-site mediante Sec-Fetch-Site y Origin/Referer."""
        usa_cookie = bool(self._leer_cookie("guarida_auth")) and not (self.headers.get("Authorization") or "").strip()
        return validar_origen_csrf(
            self.headers,
            proxy_local_confiable=self._es_proxy_local_confiable(),
            requerir_origen_en_cookie=usa_cookie,
        )

    def _construir_cookie_auth(self, firma: str) -> str:
        return GestorAutenticacionWeb.construir_cookie_auth(firma, self._es_peticion_https())

    def _leer_cookie(self, nombre: str) -> Optional[str]:
        return GestorAutenticacionWeb.leer_cookie(self.headers, nombre)

    def _resolver_autenticacion_y_rol(
        self,
        qs: dict[str, list[str]],
        permitir_qs: bool = False,
    ) -> tuple[bool, Optional[str], str]:
        """Verifica acceso externo/LAN y devuelve (autenticado, cookie_nueva, rol_sesion)."""
        ctrl = self.controlador
        self._auth_rate_limited = False
        if not self._es_peticion_externa():
            if not (
                SandboxEjecucion.hay_sandbox_sin_red_activo()
                and self.command in ("POST", "PUT", "DELETE", "PATCH")
            ):
                return True, None, ROL_ADMIN

        ip_cli = str((self.client_address or ("",))[0] or "")
        auth_hdr = self.headers.get("Authorization") or ""
        if auth_hdr.lower().startswith("bearer "):
            if not ctrl.permite_intento_bearer(ip_cli):
                self._auth_rate_limited = True
                return False, None, ""
            rol_hdr = ctrl.resolver_rol_token(auth_hdr[7:])
            if rol_hdr:
                ctrl.registrar_resultado_bearer(ip_cli, True)
                return True, None, rol_hdr
            ctrl.registrar_resultado_bearer(ip_cli, False)
            if not ctrl.permite_intento_bearer(ip_cli):
                self._auth_rate_limited = True
            return False, None, ""

        cookie_val = self._leer_cookie("guarida_auth") or ""
        rol_cookie = ctrl.resolver_rol_cookie(cookie_val) if cookie_val else None
        if rol_cookie:
            return True, None, rol_cookie

        if not ctrl.permite_intento_auth(ip_cli):
            self._auth_rate_limited = True
            return False, None, ""

        if permitir_qs:
            code_qs = (qs.get("code") or [""])[0]
            if code_qs:
                tok_canje = ctrl.gestor_tunel.canjear_codigo_unico(code_qs)
                if tok_canje:
                    ctrl.registrar_resultado_auth(ip_cli, True)
                    return True, ctrl.firma_cookie_remota(tok_canje, rol=ROL_ADMIN), ROL_ADMIN
            token_qs = (qs.get("token") or [""])[0]
            rol_qs = ctrl.resolver_rol_token(token_qs) if token_qs else None
            if rol_qs:
                ctrl.registrar_resultado_auth(ip_cli, True)
                return True, ctrl.firma_cookie_remota(token_qs, rol=rol_qs), rol_qs

        return False, None, ""

    def _esta_autenticado(self, qs: dict[str, list[str]]) -> tuple[bool, Optional[str]]:
        """Compatibilidad: verifica acceso remoto o LAN sin permitir token en query API."""
        auth, cookie_nueva, _ = self._resolver_autenticacion_y_rol(qs, permitir_qs=False)
        return auth, cookie_nueva

    def _servir_login_remoto(self) -> None:
        html = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GuarIdA — Acceso Remoto</title>
<style>
  body{margin:0;font-family:system-ui,sans-serif;background:#0f1419;color:#e6edf3;display:flex;min-height:100vh;align-items:center;justify-content:center}
  .card{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:28px;max-width:380px;width:90%}
  h1{font-size:1.25rem;margin:0 0 8px}
  p{font-size:.9rem;color:#8b949e;margin:0 0 18px}
  input{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:8px;border:1px solid #30363d;background:#0d1117;color:#e6edf3;font-size:1rem;margin-bottom:12px}
  button{width:100%;padding:10px;border:0;border-radius:8px;background:#238636;color:#fff;font-weight:600;cursor:pointer;font-size:1rem}
  button:hover{background:#2ea043}
  .err{color:#f85149;font-size:.85rem;margin-top:10px;min-height:1.1em}
</style>
</head>
<body>
<div class="card">
  <h1>GuarIdA — Acceso Remoto</h1>
  <p>Introduce el código de acceso mostrado en el equipo local.</p>
  <form id="f">
    <input id="tok" type="password" placeholder="Código de acceso" autocomplete="off" required>
    <button type="submit">Entrar</button>
  </form>
  <div id="err" class="err"></div>
</div>
<script>
document.getElementById('f').addEventListener('submit', async (e) => {
  e.preventDefault();
  const err = document.getElementById('err');
  err.textContent = '';
  const r = await fetch('/api/auth/login', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({token: document.getElementById('tok').value.trim()})
  });
  if (r.ok) { location.href = '/'; }
  else { const d = await r.json().catch(() => ({})); err.textContent = d.error || 'Código incorrecto'; }
});
</script>
</body>
</html>"""
        self._enviar_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html.encode("utf-8"))

    def _leer_json_body(self, max_bytes: int = 2_000_000) -> dict[str, Any]:
        try:
            longitud = int(self.headers.get("Content-Length") or "0")
        except ValueError as exc:
            raise ValueError("Content-Length inválido.") from exc
        if longitud <= 0:
            return {}
        if longitud > max_bytes:
            raise ValueError("Cuerpo JSON demasiado grande.")
        crudo = self.rfile.read(longitud).decode("utf-8", errors="replace")
        if not crudo.strip():
            return {}
        try:
            datos = json.loads(crudo)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON inválido: {exc}") from exc
        if not isinstance(datos, dict):
            raise ValueError("El cuerpo JSON debe ser un objeto.")
        return datos

    def _servir_estatico(self, ruta_rel: str) -> None:
        if ruta_rel in ("/facil", "/facil/", "/setup", "/setup/"):
            nombre = "facil.html"
        elif ruta_rel in ("", "/"):
            nombre = "index.html"
        else:
            nombre = ruta_rel.lstrip("/")
        if "\\" in nombre or ".." in nombre.split("/"):
            self._enviar_json(HTTPStatus.NOT_FOUND, {"error": "Recurso no encontrado"})
            return
        raiz_static = DIRECTORIO_STATIC.resolve()
        archivo = (raiz_static / nombre).resolve()
        if not archivo.is_file() or raiz_static not in archivo.parents:
            self._enviar_json(HTTPStatus.NOT_FOUND, {"error": "Recurso no encontrado"})
            return
        mime = _MIME_TYPES.get(archivo.suffix.lower(), "application/octet-stream")
        self._enviar_bytes(HTTPStatus.OK, mime, archivo.read_bytes())

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        ruta = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        ctrl = self.controlador

        with ctrl._lock_web:
            ctrl.peticiones_activas += 1
        try:
            autenticado, cookie_nueva, rol_sesion = self._resolver_autenticacion_y_rol(
                qs,
                permitir_qs=(ruta == "/"),
            )
            if cookie_nueva and ruta == "/":
                self.send_response(HTTPStatus.FOUND)
                self.send_header(
                    "Set-Cookie",
                    self._construir_cookie_auth(cookie_nueva),
                )
                self.send_header("Location", "/")
                self.end_headers()
                return

            if not autenticado:
                if getattr(self, "_auth_rate_limited", False):
                    self._enviar_json(
                        HTTPStatus.TOO_MANY_REQUESTS,
                        {"error": "Demasiados intentos fallidos de autenticacion. Espera unos segundos."},
                    )
                elif ruta.startswith("/api/"):
                    self._enviar_json(
                        HTTPStatus.UNAUTHORIZED,
                        {"error": "Acceso remoto protegido. Se requiere código de acceso."},
                    )
                else:
                    self._servir_login_remoto()
                return

            if ruta in (
                "/",
                "/facil",
                "/setup",
                "/app.js",
                "/facil.js",
                "/styles.css",
                "/facil.css",
                "/api/status",
                "/api/easy/status",
                "/api/easy/progress",
            ):
                ctrl.registrar_latido_web()

            if not ruta.startswith("/api/"):
                self._servir_estatico(ruta)
                return

            for router in _ROUTERS_HTTP:
                if router.manejar_get(self, ruta, qs):
                    return
            self._enviar_json(HTTPStatus.NOT_FOUND, {"error": f"Endpoint no encontrado: {ruta}"})
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            return
        except (ValueError, FileNotFoundError) as exc:
            self._enviar_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:
            logger.error(f"Error en GET {ruta}: {exc}", exc_info=True)
            try:
                self._enviar_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                pass
        finally:
            with ctrl._lock_web:
                ctrl.peticiones_activas = max(0, ctrl.peticiones_activas - 1)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        ruta = parsed.path
        ctrl = self.controlador

        with ctrl._lock_web:
            ctrl.peticiones_activas += 1
        try:
            def _drenar_si_pequeno() -> None:
                try:
                    cl = int(self.headers.get("Content-Length") or 0)
                    if 0 < cl <= 4096:
                        self.rfile.read(cl)
                except Exception:
                    pass

            if not self._validar_origen_csrf():
                _drenar_si_pequeno()
                self._enviar_json(
                    HTTPStatus.FORBIDDEN,
                    {"error": "Origen CSRF no autorizado."},
                )
                return

            if ruta == "/api/auth/login":
                routes_auth.manejar_login_post(self, _drenar_si_pequeno)
                return

            autenticado, _, rol_sesion = self._resolver_autenticacion_y_rol({}, permitir_qs=False)
            if not autenticado:
                _drenar_si_pequeno()
                if getattr(self, "_auth_rate_limited", False):
                    self._enviar_json(
                        HTTPStatus.TOO_MANY_REQUESTS,
                        {"error": "Demasiados intentos fallidos de autenticacion. Espera unos segundos."},
                    )
                else:
                    self._enviar_json(
                        HTTPStatus.UNAUTHORIZED,
                        {"error": "Acceso remoto protegido. Se requiere código de acceso."},
                    )
                return

            if not autorizar_ruta("POST", ruta, rol_sesion):
                _drenar_si_pequeno()
                self._enviar_json(
                    HTTPStatus.FORBIDDEN,
                    {"error": f"Permiso insuficiente para el rol '{rol_sesion}' en {ruta}."},
                )
                return

            body = self._leer_json_body(max_bytes=12_000_000 if ruta == "/api/feedback" else 2_000_000)

            for router in _ROUTERS_HTTP:
                if router.manejar_post(self, ruta, body):
                    return
            self._enviar_json(HTTPStatus.NOT_FOUND, {"error": f"Endpoint no encontrado: {ruta}"})
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            return
        except (ValueError, FileNotFoundError) as exc:
            self._enviar_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:
            ctrl._consola(f"Error en POST {ruta}: {exc}", "ERROR")
            logger.error(f"Error en POST {ruta}: {exc}", exc_info=True)
            try:
                self._enviar_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                pass
        finally:
            with ctrl._lock_web:
                ctrl.peticiones_activas = max(0, ctrl.peticiones_activas - 1)

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        ruta = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        ctrl = self.controlador

        try:
            if not self._validar_origen_csrf():
                self._enviar_json(
                    HTTPStatus.FORBIDDEN,
                    {"error": "Origen CSRF no autorizado."},
                )
                return
            autenticado, _, rol_sesion = self._resolver_autenticacion_y_rol(qs, permitir_qs=False)
            if not autenticado:
                if getattr(self, "_auth_rate_limited", False):
                    self._enviar_json(
                        HTTPStatus.TOO_MANY_REQUESTS,
                        {"error": "Demasiados intentos fallidos de autenticacion. Espera unos segundos."},
                    )
                else:
                    self._enviar_json(
                        HTTPStatus.UNAUTHORIZED,
                        {"error": "Acceso remoto protegido. Se requiere código de acceso."},
                    )
                return
            if not autorizar_ruta("DELETE", ruta, rol_sesion):
                self._enviar_json(
                    HTTPStatus.FORBIDDEN,
                    {"error": f"Permiso insuficiente para el rol '{rol_sesion}' en DELETE {ruta}."},
                )
                return
            body = self._leer_json_body()
            for router in _ROUTERS_DELETE:
                if router.manejar_delete(self, ruta, qs, body):
                    return
            self._enviar_json(HTTPStatus.NOT_FOUND, {"error": f"Endpoint no encontrado: {ruta}"})
        except (ValueError, FileNotFoundError) as exc:
            self._enviar_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:
            ctrl._consola(f"Error en DELETE {ruta}: {exc}", "ERROR")
            logger.error(f"Error en DELETE {ruta}: {exc}", exc_info=True)
            self._enviar_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})


class ServidorWebGuarida(ThreadingHTTPServer):
    """Servidor HTTP multihilo local para alojar la UI y API de GuarIdA."""

    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(
        self,
        server_address: tuple[str, int],
        controlador: Optional[ControladorWebGuarida] = None,
        max_conexiones_concurrentes: int = 64,
    ) -> None:
        self.controlador = controlador or ControladorWebGuarida()
        self._semaforo_conexiones = threading.BoundedSemaphore(max(4, int(max_conexiones_concurrentes)))
        super().__init__(server_address, ManejadorHTTPGuarida)

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self._semaforo_conexiones.acquire(timeout=0.5):
            self.close_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._semaforo_conexiones.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._semaforo_conexiones.release()


_SERVIDOR_WEB_BG: Optional[ServidorWebGuarida] = None
_WEB_BG_LOCK = threading.Lock()


def crear_servidor_web(
    host: str = "127.0.0.1",
    port: int = 8080,
    controlador: Optional[ControladorWebGuarida] = None,
) -> ServidorWebGuarida:
    """Construye una instancia lista de ServidorWebGuarida en un puerto libre."""
    puerto_final = 0 if port == 0 else asegurar_puerto_disponible(host, port)
    ctrl = controlador or ControladorWebGuarida()
    srv = ServidorWebGuarida((host, puerto_final), ctrl)
    ctrl.puerto_web_activo = int(srv.server_address[1])
    return srv


def asegurar_servidor_web_en_segundo_plano(
    host: str = "127.0.0.1",
    port: int = 8080,
    gestor_cache: Optional[GestorCache] = None,
) -> str:
    """Garantiza que la web de GuarIdA esté escuchando en segundo plano y devuelve su URL."""
    global _SERVIDOR_WEB_BG
    with _WEB_BG_LOCK:
        if _SERVIDOR_WEB_BG is not None:
            puerto_activo = int(_SERVIDOR_WEB_BG.server_address[1])
            return f"http://{host}:{puerto_activo}"
        if not puerto_esta_disponible(host, port):
            return f"http://{host}:{port}"
        ctrl = ControladorWebGuarida(gestor_cache=gestor_cache)
        srv = crear_servidor_web(host=host, port=port, controlador=ctrl)
        _SERVIDOR_WEB_BG = srv
        hilo = threading.Thread(target=srv.serve_forever, daemon=True)
        hilo.start()
        puerto_real = int(srv.server_address[1])
        return f"http://{host}:{puerto_real}"


def _registrar_resumen_arranque(ctrl: ControladorWebGuarida) -> None:
    """Ejecuta el mantenimiento inicial y muestra hardware, idioma, normativa y modelos sanos."""
    try:
        ctrl.ejecutar_mantenimiento_inicio()
    except Exception:
        pass
    try:
        est = ctrl.obtener_estado_sistema()
        hw = est.get("hardware") or {}
        loc = ctrl.obtener_config_idioma_normativa()
        locales = menu_actions.obtener_modelos_locales(ctrl.cache)
        ctrl._consola(
            f"Equipo: {hw.get('nombre_gpu_principal', 'CPU')} · "
            f"{hw.get('ram_total_gb', 0):.1f} GB RAM · "
            f"{hw.get('gtt_disponible_gb', 0):.1f} GB VRAM/GTT",
            "SISTEMA",
        )
        ctrl._consola(
            f"Idioma: {loc.get('nombre_idioma')} · Normativa: {loc.get('region_normativa')} · "
            f"Modelos en disco: {len(locales)}",
            "SISTEMA",
        )
    except Exception:
        pass


def ejecutar_web_hasta_cierre(
    host: str = "127.0.0.1",
    port: int = 8080,
    abrir_navegador: bool = True,
    minimizar_consola: bool = True,
    gestor_cache: Optional[GestorCache] = None,
    ruta_inicial: str = "/",
) -> None:
    """Mantiene GuarIdA en segundo plano sirviendo la web hasta que se cierre en el navegador."""
    global _SERVIDOR_WEB_BG
    inicializar_logging()
    url = asegurar_servidor_web_en_segundo_plano(
        host=host, port=port, gestor_cache=gestor_cache
    )
    with _WEB_BG_LOCK:
        srv = _SERVIDOR_WEB_BG
        if srv is None:
            puerto_alt = asegurar_puerto_disponible(host, port + 1, excluir={port})
            ctrl = ControladorWebGuarida(gestor_cache=gestor_cache)
            srv = crear_servidor_web(host=host, port=puerto_alt, controlador=ctrl)
            _SERVIDOR_WEB_BG = srv
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            url = f"http://{host}:{int(srv.server_address[1])}"

    srv.controlador.reiniciar_monitor_cierre()
    logger.info(f"Interfaz Web Autoalojada activa en: {url} (cierre automático al cerrar navegador)")
    if sys.stdout:
        print("=" * 75, flush=True)
        print("  GUARIDA // CONSOLA EN VIVO & INTERFAZ WEB", flush=True)
        print("=" * 75, flush=True)
        print(f"  URL local soberana:  {url}", flush=True)
        print("  Estado:              100% offline / loopback local", flush=True)
        print("  Cierre mutuo:        Cerrar la web cierra esta consola (y viceversa)", flush=True)
        print("=" * 75, flush=True)
    _registrar_resumen_arranque(srv.controlador)

    if abrir_navegador:
        sufijo = ruta_inicial if ruta_inicial.startswith("/") else f"/{ruta_inicial}"
        webbrowser.open(url if sufijo == "/" else f"{url}{sufijo}")

    try:
        while not srv.controlador.debe_finalizar_por_cierre_web():
            time.sleep(0.4)
    except KeyboardInterrupt:
        if sys.stdout:
            print("\n[GuarIdA] Cierre solicitado desde consola. Deteniendo motor y servidor...", flush=True)
    finally:
        srv.controlador._consola("Cerrando túnel, motor local y servidor web...", "SISTEMA")
        try:
            srv.controlador.detener_tunel_remoto()
        except Exception:
            pass
        try:
            srv.controlador.detener_motor()
        except Exception:
            pass
        with _WEB_BG_LOCK:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
            if _SERVIDOR_WEB_BG is srv:
                _SERVIDOR_WEB_BG = None
        if getattr(srv.controlador, "pendiente_reinicio_completo", False):
            _relanzar_proceso_guarida()


def iniciar_servidor_web(
    host: str = "127.0.0.1",
    port: int = 8080,
    abrir_navegador: bool = True,
    gestor_cache: Optional[GestorCache] = None,
    remoto: bool = False,
    ruta_inicial: str = "/",
) -> None:
    """Arranca el servidor web autoalojado de GuarIdA y abre opcionalmente el navegador."""
    inicializar_logging()
    try:
        from guarida_manager.os_optimizer import diagnosticar_gpu_y_tdr, optimizar_proceso_actual

        optimizar_proceso_actual(activar_timer_1ms=True, plan_alto_rendimiento=False)
        tdr_info = diagnosticar_gpu_y_tdr()
        if tdr_info.get("tdr_bajo_para_ia"):
            print(
                f"  [AVISO GPU] TdrDelay={tdr_info.get('tdr_delay_s')}s en Windows (<10s puede causar ErrorDeviceLost en Vulkan con prompts largos).",
                flush=True,
            )
        if tdr_info.get("soportado") and not tdr_info.get("planes_energia_configurados"):
            print(
                "  [AVISO ENERGIA] Planes 'GuarIdA Turbo' / 'GuarIdA Enfriamiento' no creados aun (opcional en Fase 1 -> Optimizar Windows).",
                flush=True,
            )
    except Exception:
        pass
    ctrl = ControladorWebGuarida(gestor_cache=gestor_cache)
    ctrl.expuesto_en_red = host not in ("127.0.0.1", "localhost", "::1")
    ctrl.iniciar_comprobacion_actualizaciones_asincrona()
    servidor = crear_servidor_web(host=host, port=port, controlador=ctrl)
    ctrl._callback_shutdown = servidor.shutdown
    puerto_real = int(servidor.server_address[1])
    url = f"http://127.0.0.1:{puerto_real}" if host == "0.0.0.0" else f"http://{host}:{puerto_real}"
    ip_lan = None
    if host == "0.0.0.0":
        import socket

        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                ip_lan = s.getsockname()[0]
        except Exception:
            ip_lan = None

    print("=" * 75, flush=True)
    print("  GUARIDA // INTERFAZ WEB AUTOALOJADA (ESTILO ANTIGRAVITY IDE)", flush=True)
    print("=" * 75, flush=True)
    print(f"  URL local soberana:  {url}", flush=True)
    if ip_lan:
        tok_lan_mask = f"{ctrl._token_acceso_lan[:4]}****" if ctrl._token_acceso_lan else "****"
        print(f"  URL red local (LAN): http://{ip_lan}:{puerto_real}", flush=True)
        print(f"  Código acceso LAN:   {tok_lan_mask} (usa /api/auth/login)", flush=True)
    print(
        "  Modo:                "
        + ("Servicio LAN (0.0.0.0)" if host == "0.0.0.0" else "100% offline / loopback local"),
        flush=True,
    )
    if remoto:
        print("  Iniciando túnel HTTPS (cloudflared)...", flush=True)
        try:
            info_tunel = ctrl.iniciar_tunel_remoto(puerto=puerto_real)
            print(f"  URL pública HTTPS:   {info_tunel['url_publica']}", flush=True)
            print(f"  Código de acceso:    {info_tunel['token_acceso']}", flush=True)
            if info_tunel.get("enlace_un_uso"):
                print(f"  Enlace un solo uso:  {info_tunel['enlace_un_uso']}", flush=True)
        except Exception as exc:
            print(f"  [AVISO] No se pudo abrir el túnel remoto: {exc}", flush=True)
    print("  Detener servidor:    Ctrl+C", flush=True)
    print("=" * 75, flush=True)
    _registrar_resumen_arranque(ctrl)

    if abrir_navegador:
        sufijo = ruta_inicial if ruta_inicial.startswith("/") else f"/{ruta_inicial}"
        destino_nav = url if sufijo == "/" else f"{url}{sufijo}"
        threading.Timer(0.6, lambda: webbrowser.open(destino_nav)).start()

    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nDeteniendo servidor web GuarIdA...")
    finally:
        try:
            ctrl.detener_tunel_remoto()
        except Exception:
            pass
        try:
            ctrl.detener_motor()
        except Exception:
            pass
        servidor.server_close()
        if getattr(ctrl, "pendiente_reinicio_completo", False):
            _relanzar_proceso_guarida()


def _relanzar_proceso_guarida() -> None:
    """Relanza el proceso actual de GuarIdA en segundo plano sin abrir otra pestaña."""
    import subprocess as _sp

    args = [sys.executable, *sys.argv]
    if "--no-browser" not in args:
        args.append("--no-browser")
    cwd = str(DIRECTORIO_RAIZ_GUARIDA)
    kwargs: dict[str, Any] = {"cwd": cwd, "close_fds": True}
    if os.name == "nt":
        flags = getattr(_sp, "DETACHED_PROCESS", 0x00000008) | getattr(_sp, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        kwargs["creationflags"] = flags
    else:
        kwargs["start_new_session"] = True
    try:
        _sp.Popen(args, **kwargs)
    except Exception as exc:
        logger.error(f"No se pudo relanzar GuarIdA automaticamente: {exc}")
