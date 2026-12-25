# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Fuente unica de verdad de constantes, puertos, timeouts y claves de GuarIdA (Fase U1 / IDEA-102).

Los valores sensibles (tokens, claves API) NUNCA se guardan aqui ni en el repositorio.
Para overrides locales no sensibles se admite un archivo `.env` (ignorado en Git)
documentado en `.env.example`.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

# --- Lectura opcional de overrides locales desde .env (sin dependencias externas) ---

def _cargar_dotenv_opcional(ruta_env: Path | None = None) -> dict[str, str]:
    """Lee pares CLAVE=VALOR de `.env` sin sobrescribir variables ya definidas en el entorno."""
    valores: dict[str, str] = {}
    ruta = ruta_env or (Path(__file__).resolve().parents[3] / ".env")
    if not ruta.is_file():
        return valores
    try:
        for linea_raw in ruta.read_text(encoding="utf-8", errors="ignore").splitlines():
            linea = linea_raw.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            clave, valor = linea.split("=", 1)
            clave = clave.strip()
            valor = valor.strip().strip('"').strip("'")
            if clave:
                valores[clave] = valor
                os.environ.setdefault(clave, valor)
    except OSError:
        return {}
    return valores


_cargar_dotenv_opcional()


def _env_int(nombre: str, defecto: int) -> int:
    try:
        return int(os.environ.get(nombre, str(defecto)).strip())
    except (TypeError, ValueError):
        return defecto


def _env_float(nombre: str, defecto: float) -> float:
    try:
        return float(os.environ.get(nombre, str(defecto)).strip())
    except (TypeError, ValueError):
        return defecto


# --- Red y puertos por defecto ---
HOST_LOCAL: str = os.environ.get("GUARIDA_HOST", "127.0.0.1").strip() or "127.0.0.1"
PUERTO_WEB_DEFECTO: int = _env_int("GUARIDA_PORT_WEB", 8080)
PUERTO_LLAMA_DEFECTO: int = _env_int("GUARIDA_PORT_LLAMA", 8083)

# --- Proteccion termica de silicio ---
TEMP_CRITICA_C: float = _env_float("GUARIDA_TEMP_CRITICA_C", 82.0)
TEMP_REANUDACION_C: float = _env_float("GUARIDA_TEMP_REANUDACION_C", 68.0)

# --- Timeouts estandar (segundos) ---
TIMEOUT_HTTP_CORTO_S: float = _env_float("GUARIDA_TIMEOUT_HTTP_CORTO_S", 10.0)
TIMEOUT_HTTP_ESTANDAR_S: float = _env_float("GUARIDA_TIMEOUT_HTTP_ESTANDAR_S", 30.0)
TIMEOUT_HTTP_INFERENCIA_S: float = _env_float("GUARIDA_TIMEOUT_HTTP_INFERENCIA_S", 300.0)
TIMEOUT_SUBPROCESO_CORTO_S: float = _env_float("GUARIDA_TIMEOUT_SUBPROCESO_CORTO_S", 30.0)

# --- Intervalos de polling UI (milisegundos) ---
POLL_DESCARGAS_MS: int = _env_int("GUARIDA_POLL_DESCARGAS_MS", 1000)
POLL_CALIBRACION_MS: int = _env_int("GUARIDA_POLL_CALIBRACION_MS", 1200)
POLL_RECONEXION_MS: int = _env_int("GUARIDA_POLL_RECONEXION_MS", 750)

# --- Umbrales de velocidad generativa (tok/s) ---
UMBRALES_VELOCIDAD_GEN_TOK_S: dict[str, float] = {
    "muy_lento_max": 2.0,
    "lento_max": 5.0,
    "aceptable_max": 10.0,
    "bueno_max": 20.0,
    "muy_bueno_max": 40.0,
}

# --- Claves canonicas de preferencias en SQLite ---
PREF_EMB_GANADORES = "emb_ganadores"
PREF_AJUSTE_TEMPERATURA = "ajuste_temperatura"
PREF_AJUSTE_PROMPT_MADRE = "ajuste_prompt_madre"
PREF_PREFIJO_ESP_RESUMEN = "especialidades_resumen_"
PREF_PREFIJO_CAM_FICHA = "cam_ficha_"

# --- Niveles de evaluacion (espejo publico para UI) ---
NIVELES_EVALUACION_IDS: tuple[str, ...] = ("quick", "standard", "deep")


def exportar_constantes_ui() -> dict[str, Any]:
    """Devuelve un subconjunto seguro (sin secretos ni rutas privadas) para el frontend."""
    return {
        "host_local": HOST_LOCAL,
        "puerto_web_defecto": PUERTO_WEB_DEFECTO,
        "puerto_llama_defecto": PUERTO_LLAMA_DEFECTO,
        "temp_critica_c": TEMP_CRITICA_C,
        "temp_reanudacion_c": TEMP_REANUDACION_C,
        "poll_descargas_ms": POLL_DESCARGAS_MS,
        "poll_calibracion_ms": POLL_CALIBRACION_MS,
        "poll_reconexion_ms": POLL_RECONEXION_MS,
        "umbrales_velocidad_gen_tok_s": dict(UMBRALES_VELOCIDAD_GEN_TOK_S),
        "niveles_evaluacion": list(NIVELES_EVALUACION_IDS),
    }
