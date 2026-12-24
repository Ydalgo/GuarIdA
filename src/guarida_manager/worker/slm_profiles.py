# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Perfiles SLM en CPU (Etapa 2 Local Worker): clasificador, extractor, resumidor y tool_caller."""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import json
import time
from dataclasses import asdict, dataclass
from typing import Any, Callable, Optional

from guarida_manager.hardware import obtener_informacion_hardware
from guarida_manager.json_estandar import importar_json_tolerante


@dataclass(frozen=True)
class PerfilSLMWorker:
    """Configuracion determinista de un perfil SLM ligero en CPU (Q4/Q5)."""

    perfil_id: str
    temperatura: float
    max_tokens: int
    umbral_confianza: float
    campos_requeridos: tuple[str, ...]
    system_prompt: str


PERFILES_SLM_WORKER: dict[str, PerfilSLMWorker] = {
    "clasificador": PerfilSLMWorker(
        perfil_id="clasificador",
        temperatura=0.1,
        max_tokens=256,
        umbral_confianza=0.65,
        campos_requeridos=("categoria", "confianza"),
        system_prompt=(
            "Eres un clasificador tecnico preciso en CPU. Responde UNICAMENTE con un objeto JSON "
            "con las claves: categoria (str), confianza (float 0..1) y motivo (str)."
        ),
    ),
    "extractor": PerfilSLMWorker(
        perfil_id="extractor",
        temperatura=0.1,
        max_tokens=512,
        umbral_confianza=0.65,
        campos_requeridos=("entidades", "confianza"),
        system_prompt=(
            "Eres un extractor estructurado. Responde UNICAMENTE con un objeto JSON "
            "con las claves: entidades (dict/list) y confianza (float 0..1)."
        ),
    ),
    "resumidor": PerfilSLMWorker(
        perfil_id="resumidor",
        temperatura=0.2,
        max_tokens=512,
        umbral_confianza=0.60,
        campos_requeridos=("resumen", "confianza"),
        system_prompt=(
            "Resume el contenido tecnico preservando hechos verificables. Responde UNICAMENTE "
            "con un objeto JSON con las claves: resumen (str), puntos_clave (list) y confianza (float 0..1)."
        ),
    ),
    "tool_caller": PerfilSLMWorker(
        perfil_id="tool_caller",
        temperatura=0.05,
        max_tokens=384,
        umbral_confianza=0.70,
        campos_requeridos=("herramienta", "argumentos", "confianza"),
        system_prompt=(
            "Selecciona la herramienta adecuada y sus argumentos exactos. Responde UNICAMENTE "
            "con un objeto JSON con las claves: herramienta (str), argumentos (dict) y confianza (float 0..1)."
        ),
    ),
}

MAPA_TAREA_A_PERFIL_SLM: dict[str, str] = {
    "slm_clasificar": "clasificador",
    "slm_extraer": "extractor",
    "slm_resumir": "resumidor",
    "slm_tool_call": "tool_caller",
}


class GestorSLMWorker:
    """Gestiona carga bajo demanda en CPU, validacion JSON, descarga por inactividad y escalado."""

    def __init__(
        self,
        *,
        infer_fn: Optional[Callable[[PerfilSLMWorker, str, dict[str, Any]], str]] = None,
        ram_minima_gb: float = 1.0,
        ttl_inactividad_s: float = 300.0,
    ) -> None:
        self._infer_fn = infer_fn
        self.ram_minima_gb = float(ram_minima_gb)
        self.ttl_inactividad_s = float(ttl_inactividad_s)
        self.modelo_cargado: Optional[str] = None
        self.ultimo_uso_ts: float = 0.0

    def _verificar_ram_disponible(self, ram_disponible_override: Optional[float] = None) -> tuple[bool, float]:
        if ram_disponible_override is not None:
            disp = float(ram_disponible_override)
        else:
            disp = float(obtener_informacion_hardware().ram_disponible_gb)
        return disp >= self.ram_minima_gb, disp

    def descargar_si_inactivo(self, ahora_ts: Optional[float] = None) -> bool:
        """Descarga el SLM residente si supero el TTL de inactividad."""
        if self.modelo_cargado is None:
            return False
        ts = float(ahora_ts) if ahora_ts is not None else time.time()
        if (ts - self.ultimo_uso_ts) >= self.ttl_inactividad_s:
            self.modelo_cargado = None
            return True
        return False

    @staticmethod
    def _parsear_json_slm(salida_raw: str) -> Optional[dict[str, Any]]:
        if not salida_raw or not str(salida_raw).strip():
            return None
        try:
            rep = importar_json_tolerante(str(salida_raw))
            if rep.valido and isinstance(rep.datos, dict):
                return rep.datos
        except Exception as _exc_ign:
            _log_exc.debug("Excepcion controlada en worker/slm_profiles.py: %s", _exc_ign)
        try:
            obj = json.loads(str(salida_raw))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None

    @staticmethod
    def construir_paquete_escalado(
        perfil: PerfilSLMWorker,
        motivo: str,
        entrada: str,
        *,
        confianza: float = 0.0,
        intento_parcial: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        return {
            "ok": False,
            "escalated": True,
            "reason": motivo,
            "paquete_contexto": {
                "perfil_intentado": perfil.perfil_id,
                "confianza_obtenida": round(float(confianza), 3),
                "umbral_requerido": perfil.umbral_confianza,
                "entrada_resumida": str(entrada)[:600],
                "intento_parcial": intento_parcial,
            },
        }

    def ejecutar_perfil(
        self,
        perfil_id: str,
        entrada: str,
        *,
        contexto: Optional[dict[str, Any]] = None,
        ram_disponible_gb: Optional[float] = None,
        modelo_id: str = "qwen2.5-0.5b-chat-q4",
    ) -> dict[str, Any]:
        if perfil_id not in PERFILES_SLM_WORKER:
            raise ValueError(f"Perfil SLM desconocido: '{perfil_id}'")
        perfil = PERFILES_SLM_WORKER[perfil_id]

        ok_ram, disp_gb = self._verificar_ram_disponible(ram_disponible_gb)
        if not ok_ram:
            return self.construir_paquete_escalado(
                perfil,
                f"RAM insuficiente para SLM en CPU ({disp_gb:.2f} GB < {self.ram_minima_gb:.2f} GB).",
                entrada,
            )

        if self._infer_fn is None:
            return self.construir_paquete_escalado(
                perfil,
                "No hay backend SLM/CoordinadorCPU conectado; escalando al agente principal.",
                entrada,
            )

        self.modelo_cargado = modelo_id
        self.ultimo_uso_ts = time.time()

        raw = self._infer_fn(perfil, entrada, dict(contexto or {}))
        datos = self._parsear_json_slm(raw)
        if datos is None:
            return self.construir_paquete_escalado(
                perfil,
                f"Salida SLM no es JSON valido para el perfil '{perfil_id}'.",
                entrada,
            )

        faltantes = [c for c in perfil.campos_requeridos if c not in datos]
        if faltantes:
            return self.construir_paquete_escalado(
                perfil,
                f"Faltan campos requeridos en salida SLM: {faltantes}.",
                entrada,
                intento_parcial=datos,
            )

        try:
            confianza = float(datos.get("confianza") or 0.0)
        except (TypeError, ValueError):
            confianza = 0.0

        if confianza < perfil.umbral_confianza:
            return self.construir_paquete_escalado(
                perfil,
                f"Confianza insuficiente ({confianza:.2f} < {perfil.umbral_confianza:.2f}); escalado al agente principal.",
                entrada,
                confianza=confianza,
                intento_parcial=datos,
            )

        return {
            "ok": True,
            "escalated": False,
            "perfil": asdict(perfil),
            "modelo_id": modelo_id,
            "confianza": round(confianza, 3),
            "datos": datos,
        }
