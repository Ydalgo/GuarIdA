# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Módulo M1 de ADR 0015: Adaptive Context Budget y Context Cache Awareness.

Implementa con librería estándar:
- Controlador determinista de presupuesto RAG (`512`–`6000` tokens según complejidad).
- Recorte y deduplicación de bloques RAG respetando el presupuesto.
- Poda de salidas de herramientas por categoría sin descartar datos de tarea activa.
- Estado lógico de caché KV por sesión (`EstadoCacheSesion`) con versionado independiente
  de Zona 1 (`prefix_version`) y Zona 2 (`l1_version`).
"""

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Optional

PRESUPUESTOS_RAG_TOKENS: dict[str, int] = {
    "baja": 512,
    "media": 1500,
    "alta": 3000,
    "muy_alta": 6000,
}

TOP_K_POR_COMPLEJIDAD: dict[str, int] = {
    "baja": 2,
    "media": 4,
    "alta": 6,
    "muy_alta": 8,
}

_ORDEN_COMPLEJIDAD = ("baja", "media", "alta", "muy_alta")
_MAX_DEPS_POR_COMPLEJIDAD: dict[str, int] = {
    "baja": 0,
    "media": 3,
    "alta": 6,
    "muy_alta": 8,
}

_INDICADORES_ALTOS = (
    "refactor", "arquitectura", "dependencia", "auditar", "comparar",
    "error", "traceback", "excepcion", "excepción", "repositorio",
    "migracion", "migración", "flujo", "modulo", "módulo", "grafo",
    "optimiz", "rendimiento", "seguridad", "debug", "depurar",
)
_INDICADORES_MUY_ALTOS = (
    "todo el proyecto", "todo el repositorio", "impacto completo",
    "rediseñar", "redisenar", "end-to-end", "extremo a extremo",
    "varios archivos", "multiples modulos", "múltiples módulos",
)
_RE_SIMBOLOS_CODIGO = re.compile(r"(\.[a-zA-Z0-9]{1,5}\b|[a-zA-Z]+_[a-zA-Z0-9_]+|\(\))")


@dataclass(frozen=True)
class DecisionPresupuestoContexto:
    complejidad: str
    presupuesto_tokens_rag: int
    top_k_sugerido: int
    incluir_grafo_multihop: bool
    max_dependencias_grafo: int
    motivo: str


@dataclass
class ElementoContexto:
    contenido: str
    categoria: str = "recuperable"  # "persistente" | "tarea_activa" | "recuperable" | "descartable"
    relevancia: float = 1.0
    clave_dedup: str = ""
    tokens_est: int = 0

    def __post_init__(self) -> None:
        if self.tokens_est <= 0 and self.contenido:
            self.tokens_est = max(1, len(self.contenido) // 4)


@dataclass
class EstadoCacheSesion:
    """Seguimiento lógico del prefijo cacheado en llama-server para una sesión (ADR 0015)."""

    session_id: str
    prefix_hash: str = ""
    prefix_version: int = 0
    l1_hash: str = ""
    l1_version: int = 0
    slot: int = 0
    reusable: bool = True
    last_context_tokens: int = 0
    ultimo_cache_n: int = 0
    ultimo_cache_hit_ratio: float = 0.0
    invalidaciones_prefijo: int = 0
    historial_kv: list[dict[str, str]] = field(default_factory=list, repr=False)
    huellas_rag_en_kv: set[str] = field(default_factory=set, repr=False)
    compactaciones_kv: int = 0
    bloques_rag_dedup_kv: int = 0
    _turnos_registrados: int = field(default=0, repr=False)

    @staticmethod
    def _hash_corto(texto: str) -> str:
        if not texto:
            return ""
        return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]

    def obtener_historial_kv(self) -> list[dict[str, str]]:
        """Devuelve el historial exacto ya evaluado en el slot KV sin mutar prefijos."""
        return [{"role": m["role"], "content": m["content"]} for m in self.historial_kv]

    def compactar_si_necesario(
        self,
        tokens_extra_est: int = 0,
        ctx_size: int = 4096,
        ratio_maximo: float = 0.72,
    ) -> bool:
        """Compacta y expulsa turnos antiguos de `historial_kv` si el total supera el margen seguro."""
        if len(self.historial_kv) <= 2:
            return False

        def _tokens_actuales() -> int:
            return sum(max(1, len(m.get("content", "")) // 3) for m in self.historial_kv)

        umbral = max(512, int(max(1024, int(ctx_size)) * ratio_maximo))
        extra = max(0, int(tokens_extra_est))
        if _tokens_actuales() + extra <= umbral:
            return False

        compactado = False
        for m in self.historial_kv[:-2]:
            if m.get("role") == "user" and "_limpio" in m and m["content"] != m["_limpio"]:
                m["content"] = m["_limpio"]
                compactado = True

        # Si no quedaban bloques RAG que compactar en turnos previos, expulsar pares antiguos para evitar desbordamiento HTTP 400
        if not compactado:
            while len(self.historial_kv) > 2 and (_tokens_actuales() + extra) > umbral:
                if (
                    len(self.historial_kv) >= 4
                    and self.historial_kv[0].get("role") == "user"
                    and self.historial_kv[1].get("role") == "assistant"
                ):
                    del self.historial_kv[:2]
                else:
                    self.historial_kv.pop(0)
                compactado = True

        if compactado:
            self.huellas_rag_en_kv.clear()
            self.compactaciones_kv += 1
        return compactado

    def filtrar_rag_ya_en_kv(self, ctx_rag: str) -> tuple[str, int]:
        """Omite bloques RAG ya presentes en turnos previos del slot KV actual."""
        if not ctx_rag or not ctx_rag.strip():
            return "", 0

        bloques = [b.strip() for b in ctx_rag.split("\n\n") if b.strip()]
        nuevos: list[str] = []
        cabeceras_pendientes: list[str] = []
        omitidos = 0

        for bloque in bloques:
            if bloque.startswith("[Contexto") and "\n" not in bloque and len(bloque) < 120:
                cabeceras_pendientes.append(bloque)
                continue
            huella = hashlib.sha256(bloque.encode("utf-8")).hexdigest()[:12]
            if huella in self.huellas_rag_en_kv:
                omitidos += 1
                self.bloques_rag_dedup_kv += 1
                continue
            self.huellas_rag_en_kv.add(huella)
            if cabeceras_pendientes:
                nuevos.extend(cabeceras_pendientes)
                cabeceras_pendientes.clear()
            nuevos.append(bloque)

        return "\n\n".join(nuevos), omitidos

    def registrar_turno_kv(
        self,
        prompt_usuario_enviado: str,
        respuesta_asistente: str,
        msg_usuario_limpio: str = "",
        ctx_size: int = 4096,
        ratio_compactacion: float = 0.65,
    ) -> bool:
        """Registra el turno exacto en `historial_kv` y compacta solo turnos antiguos si supera el umbral."""
        limpio = msg_usuario_limpio or prompt_usuario_enviado
        self.historial_kv.append(
            {
                "role": "user",
                "content": prompt_usuario_enviado,
                "_limpio": limpio,
            }
        )
        self.historial_kv.append(
            {
                "role": "assistant",
                "content": respuesta_asistente,
            }
        )

        return self.compactar_si_necesario(
            tokens_extra_est=0,
            ctx_size=ctx_size,
            ratio_maximo=ratio_compactacion,
        )

    def registrar_prefijo(self, prompt_sistema: str, ctx_memoria: str = "") -> dict[str, bool]:
        """Actualiza versiones independientes de Zona 1 (sistema) y Zona 2 (memoria L1)."""
        nuevo_pref_hash = self._hash_corto(prompt_sistema)
        nuevo_l1_hash = self._hash_corto(ctx_memoria)

        cambio_prefijo = nuevo_pref_hash != self.prefix_hash
        cambio_l1 = nuevo_l1_hash != self.l1_hash

        if cambio_prefijo:
            if self.prefix_version > 0:
                self.invalidaciones_prefijo += 1
            self.prefix_hash = nuevo_pref_hash
            self.prefix_version += 1

        if cambio_l1:
            self.l1_hash = nuevo_l1_hash
            self.l1_version += 1

        return {"cambio_prefijo": cambio_prefijo, "cambio_l1": cambio_l1}

    def registrar_telemetria_turno(
        self,
        prompt_tokens: int,
        cache_n: Optional[int] = None,
        prompt_eval_n: Optional[int] = None,
    ) -> None:
        self._turnos_registrados += 1
        self.last_context_tokens = max(0, int(prompt_tokens or 0))
        if cache_n is not None:
            c_n = max(0, int(cache_n))
            self.ultimo_cache_n = c_n
            eval_n = max(0, int(prompt_eval_n or 0))
            denom = c_n + eval_n if (c_n + eval_n) > 0 else max(1, self.last_context_tokens)
            self.ultimo_cache_hit_ratio = round(min(1.0, c_n / max(1, denom)), 4)

    def a_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "prefix_version": f"v{self.prefix_version}",
            "l1_version": f"v{self.l1_version}",
            "kv_cache": {
                "slot": self.slot,
                "reusable": self.reusable,
                "last_context_tokens": self.last_context_tokens,
                "ultimo_cache_n": self.ultimo_cache_n,
                "ultimo_cache_hit_ratio": self.ultimo_cache_hit_ratio,
                "invalidaciones_prefijo": self.invalidaciones_prefijo,
                "compactaciones_kv": self.compactaciones_kv,
                "bloques_rag_dedup_kv": self.bloques_rag_dedup_kv,
            },
        }


class ControladorPresupuestoContexto:
    """Controlador determinista M1 para asignar presupuesto RAG y podar contexto sin usar otro LLM."""

    @staticmethod
    def estimar_tokens(texto: str) -> int:
        if not texto:
            return 0
        return max(1, len(texto) // 4)

    def evaluar_presupuesto(
        self,
        consulta: str,
        ctx_disponible_tokens: int = 4096,
        tokens_historial_est: int = 0,
        n_archivos_mencionados: int = 0,
        baja_confianza_previa: bool = False,
    ) -> DecisionPresupuestoContexto:
        q = (consulta or "").strip()
        q_low = q.lower()
        palabras = len(q.split())
        simbolos = len(_RE_SIMBOLOS_CODIGO.findall(q))
        n_preguntas = q.count("?")

        puntos = 0
        if palabras >= 12:
            puntos += 1
        if palabras >= 28:
            puntos += 2
        if simbolos >= 1:
            puntos += 1
        if simbolos >= 3 or n_archivos_mencionados >= 2:
            puntos += 2
        if any(ind in q_low for ind in _INDICADORES_ALTOS):
            puntos += 2
        if any(ind in q_low for ind in _INDICADORES_MUY_ALTOS):
            puntos += 3
        if n_preguntas >= 2:
            puntos += 1

        if puntos <= 1:
            idx = 0  # baja
        elif puntos <= 3:
            idx = 1  # media
        elif puntos <= 6:
            idx = 2  # alta
        else:
            idx = 3  # muy_alta

        motivos = [f"puntos={puntos} (palabras={palabras}, simbolos={simbolos})"]
        if baja_confianza_previa and idx < len(_ORDEN_COMPLEJIDAD) - 1:
            idx += 1
            motivos.append("ampliado por baja confianza previa")

        complejidad = _ORDEN_COMPLEJIDAD[idx]
        presupuesto_objetivo = PRESUPUESTOS_RAG_TOKENS[complejidad]
        espacio_libre = max(256, int((ctx_disponible_tokens - max(0, tokens_historial_est)) * 0.55))
        presupuesto_final = min(presupuesto_objetivo, espacio_libre)
        if presupuesto_final < presupuesto_objetivo:
            motivos.append(f"acotado por ventana libre ({espacio_libre} tok)")

        max_deps = _MAX_DEPS_POR_COMPLEJIDAD[complejidad]
        return DecisionPresupuestoContexto(
            complejidad=complejidad,
            presupuesto_tokens_rag=presupuesto_final,
            top_k_sugerido=TOP_K_POR_COMPLEJIDAD[complejidad],
            incluir_grafo_multihop=max_deps > 0,
            max_dependencias_grafo=max_deps,
            motivo="; ".join(motivos),
        )

    def recortar_bloques_rag(
        self,
        bloques: list[dict[str, Any]],
        presupuesto_tokens: int,
        umbral_confianza_min: float = 0.0,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Deduplica y selecciona bloques RAG hasta agotar `presupuesto_tokens`."""
        if not bloques or presupuesto_tokens <= 0:
            return [], {"tokens_usados": 0, "descartados": len(bloques), "deduplicados": 0}

        unicos: list[dict[str, Any]] = []
        vistos: set[str] = set()
        deduplicados = 0
        for b in bloques:
            clave = str(b.get("clave") or "").strip()
            if clave and clave in vistos:
                deduplicados += 1
                continue
            if clave:
                vistos.add(clave)
            unicos.append(b)

        filtrados = [
            b for b in unicos if float(b.get("relevancia", 1.0)) >= umbral_confianza_min
        ]
        if not filtrados and unicos:
            filtrados = [unicos[0]]

        seleccionados: list[dict[str, Any]] = []
        tokens_usados = 0
        for b in filtrados:
            texto = str(b.get("texto") or "")
            tok = self.estimar_tokens(texto)
            if tokens_usados + tok <= presupuesto_tokens:
                seleccionados.append(b)
                tokens_usados += tok
            elif not seleccionados and presupuesto_tokens >= 32:
                # Garantiza al menos un fragmento truncado limpiamente al presupuesto
                max_chars = max(64, presupuesto_tokens * 4)
                copia = dict(b)
                copia["texto"] = texto[:max_chars].rstrip() + "\n[...recortado por presupuesto]"
                seleccionados.append(copia)
                tokens_usados += self.estimar_tokens(copia["texto"])
                break
            else:
                break

        return seleccionados, {
            "tokens_usados": tokens_usados,
            "descartados": max(0, len(filtrados) - len(seleccionados)),
            "deduplicados": deduplicados,
        }

    def podar_salidas_herramientas(
        self,
        elementos: list[ElementoContexto],
        presupuesto_tokens: int,
    ) -> list[ElementoContexto]:
        """Poda elementos descartables y recuperables sin eliminar `persistente` ni `tarea_activa`."""
        if not elementos or presupuesto_tokens <= 0:
            return [e for e in elementos if e.categoria in ("persistente", "tarea_activa")]

        total = sum(e.tokens_est for e in elementos)
        if total <= presupuesto_tokens:
            return list(elementos)

        conservar = [True] * len(elementos)

        # 1. Descartar primero categoría "descartable" (más antiguos primero)
        for idx, el in enumerate(elementos):
            if total <= presupuesto_tokens:
                break
            if el.categoria == "descartable":
                conservar[idx] = False
                total -= el.tokens_est

        # 2. Si aún excede, descartar "recuperable" por menor relevancia y mayor antigüedad
        if total > presupuesto_tokens:
            candidatos_rec = [
                (el.relevancia, idx)
                for idx, el in enumerate(elementos)
                if conservar[idx] and el.categoria == "recuperable"
            ]
            candidatos_rec.sort(key=lambda par: (par[0], par[1]))
            for _, idx in candidatos_rec:
                if total <= presupuesto_tokens:
                    break
                conservar[idx] = False
                total -= elementos[idx].tokens_est

        return [el for idx, el in enumerate(elementos) if conservar[idx]]


def calcular_factor_contexto_util_por_temperatura(
    temperatura: float,
    categoria: str = "general",
    perfil_cam: Optional[dict[str, Any]] = None,
    suelo_minimo: float = 0.35,
) -> float:
    """Determina el multiplicador de contexto util RAG/historial segun temperatura y calibracion CAM (IDEA-097)."""
    suelo = max(0.25, min(1.0, float(suelo_minimo)))
    temp = max(0.0, float(temperatura))
    nivel = "baja" if temp <= 0.25 else ("media" if temp <= 0.60 else "alta")

    if isinstance(perfil_cam, dict):
        mapa_cam = (
            perfil_cam.get("presupuesto_contexto_temperatura", {}).get("factor_por_temperatura")
            if "presupuesto_contexto_temperatura" in perfil_cam
            else perfil_cam.get("factor_por_temperatura")
        )
        if isinstance(mapa_cam, dict) and nivel in mapa_cam:
            return round(max(suelo, min(1.0, float(mapa_cam[nivel]))), 2)

    cat = (categoria or "general").strip().lower()
    if nivel == "baja":
        return 1.0
    if nivel == "media":
        return 1.0 if cat in ("codigo", "precision", "analisis", "rag") else 0.85
    # Temperatura alta (> 0.60): acotar ruido documental en tareas creativas/redaccion respetando el suelo
    factor_base = 0.75 if cat in ("codigo", "precision", "analisis", "rag") else 0.60
    return round(max(suelo, factor_base), 2)


def aplicar_presupuesto_adaptativo_por_temperatura(
    decision: DecisionPresupuestoContexto,
    temperatura: float,
    categoria: str = "general",
    perfil_cam: Optional[dict[str, Any]] = None,
    suelo_tokens_rag: int = 256,
    suelo_top_k: int = 2,
) -> DecisionPresupuestoContexto:
    """Ajusta el presupuesto RAG/top_k de una DecisionPresupuestoContexto sin recortar ctx_size del servidor (IDEA-097)."""
    factor = calcular_factor_contexto_util_por_temperatura(
        temperatura=temperatura,
        categoria=categoria,
        perfil_cam=perfil_cam,
    )
    if factor >= 0.999:
        return decision
    nuevo_presupuesto = max(suelo_tokens_rag, int(round(decision.presupuesto_tokens_rag * factor)))
    nuevo_top_k = max(suelo_top_k, int(round(decision.top_k_sugerido * factor)))
    return DecisionPresupuestoContexto(
        complejidad=decision.complejidad,
        presupuesto_tokens_rag=nuevo_presupuesto,
        top_k_sugerido=nuevo_top_k,
        incluir_grafo_multihop=decision.incluir_grafo_multihop,
        max_dependencias_grafo=decision.max_dependencias_grafo,
        motivo=f"{decision.motivo} | IDEA-097 factor_temp={factor:.2f} (T={temperatura:.2f})",
    )
