# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Resolvedor DAG de dependencias con deteccion de ciclos, hardware e integridad SHA-256."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


class CicloDependenciasError(ValueError):
    """Se lanza cuando una nueva arista introduce un ciclo en el DAG de MSDA."""


@dataclass(frozen=True)
class NodoDependencia:
    """Nodo evaluable dentro del grafo de dependencias de GuarIdA."""

    nodo_id: str
    tipo: str  # "hardware" | "binario" | "paquete" | "modelo" | "pack_rag" | "perfil" | "plantilla"
    nombre: str
    requiere_ram_gb: float = 0.0
    sha256_esperado: Optional[str] = None
    habilitado: bool = True
    metadatos: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AristaDependencia:
    """Relacion dirigida: origen_id requiere a destino_id."""

    origen_id: str
    destino_id: str
    tipo_relacion: str = "requiere"
    es_opcional: bool = False


@dataclass(frozen=True)
class EvaluacionDependencia:
    """Resultado determinista de evaluacion DAG para un nodo objetivo."""

    nodo_id: str
    estado: str  # "LISTO" | "BLOQUEADO_HARDWARE" | "FALTA_DEPENDENCIA" | "HASH_INVALIDO" | "DESHABILITADO"
    motivos: list[str]
    orden_resolucion: list[str]
    faltantes: list[str]
    opcionales_faltantes: list[str]


class DependenciasMSDA:
    """Grafo dirigido aciclico (DAG) para validar prerequisitos de activacion."""

    def __init__(
        self,
        nodos: Optional[dict[str, NodoDependencia]] = None,
        aristas: Optional[list[AristaDependencia]] = None,
    ) -> None:
        self._nodos: dict[str, NodoDependencia] = dict(nodos or {})
        self._adyacencia: dict[str, list[AristaDependencia]] = {}
        for arista in aristas or []:
            self.agregar_arista(arista)

    def registrar_nodo(self, nodo: NodoDependencia) -> None:
        self._nodos[nodo.nodo_id] = nodo
        self._adyacencia.setdefault(nodo.nodo_id, [])

    def agregar_arista(self, arista: AristaDependencia) -> None:
        if arista.origen_id == arista.destino_id:
            raise CicloDependenciasError(
                f"Autodependencia circular detectada en '{arista.origen_id}'."
            )
        actuales = self._adyacencia.setdefault(arista.origen_id, [])
        if any(a.destino_id == arista.destino_id for a in actuales):
            return

        # Verificar si destino_id ya alcanza a origen_id (lo que formaria un ciclo)
        if self._alcanza(arista.destino_id, arista.origen_id):
            raise CicloDependenciasError(
                f"La dependencia '{arista.origen_id}' -> '{arista.destino_id}' introduce un ciclo."
            )
        actuales.append(arista)

    def _alcanza(self, inicio: str, objetivo: str) -> bool:
        visitados: set[str] = set()
        pila = [inicio]
        while pila:
            actual = pila.pop()
            if actual == objetivo:
                return True
            if actual in visitados:
                continue
            visitados.add(actual)
            for arista in self._adyacencia.get(actual, []):
                pila.append(arista.destino_id)
        return False

    def orden_topologico(self, nodo_id: str) -> list[str]:
        """Devuelve los nodos en orden de activacion (dependencias antes que dependientes)."""
        estado_visita: dict[str, int] = {}  # 1=visitando, 2=visitado
        orden: list[str] = []

        def _dfs(actual: str) -> None:
            marca = estado_visita.get(actual, 0)
            if marca == 1:
                raise CicloDependenciasError(f"Ciclo detectado en nodo '{actual}'.")
            if marca == 2:
                return
            estado_visita[actual] = 1
            for arista in self._adyacencia.get(actual, []):
                _dfs(arista.destino_id)
            estado_visita[actual] = 2
            orden.append(actual)

        _dfs(nodo_id)
        return orden

    def evaluar(
        self,
        nodo_id: str,
        *,
        ram_disponible_gb: Optional[float] = None,
        disponibles: Optional[set[str]] = None,
        hashes_actuales: Optional[dict[str, str]] = None,
        deshabilitados: Optional[set[str]] = None,
    ) -> EvaluacionDependencia:
        """Evalua un nodo y toda su cadena de dependencias contra el estado runtime."""
        if nodo_id not in self._nodos:
            return EvaluacionDependencia(
                nodo_id=nodo_id,
                estado="FALTA_DEPENDENCIA",
                motivos=[f"Nodo '{nodo_id}' no registrado en el grafo MSDA."],
                orden_resolucion=[],
                faltantes=[nodo_id],
                opcionales_faltantes=[],
            )

        orden = self.orden_topologico(nodo_id)
        conj_disponibles = disponibles if disponibles is not None else set(self._nodos.keys())
        mapa_hashes = hashes_actuales or {}
        conj_deshab = deshabilitados or set()

        # Identificar qué nodos son opcionales respecto al subgrafo de nodo_id
        opcionales_en_ruta: set[str] = set()
        criticos_en_ruta: set[str] = {nodo_id}
        pila = [nodo_id]
        visitados: set[str] = set()
        while pila:
            actual = pila.pop()
            if actual in visitados:
                continue
            visitados.add(actual)
            for arista in self._adyacencia.get(actual, []):
                if arista.es_opcional or actual in opcionales_en_ruta:
                    if arista.destino_id not in criticos_en_ruta:
                        opcionales_en_ruta.add(arista.destino_id)
                else:
                    criticos_en_ruta.add(arista.destino_id)
                    opcionales_en_ruta.discard(arista.destino_id)
                pila.append(arista.destino_id)

        motivos: list[str] = []
        faltantes: list[str] = []
        opcionales_faltantes: list[str] = []
        estado_final = "LISTO"

        def _escalar_estado(nuevo: str) -> None:
            nonlocal estado_final
            prioridad = {
                "LISTO": 0,
                "DESHABILITADO": 1,
                "HASH_INVALIDO": 2,
                "BLOQUEADO_HARDWARE": 3,
                "FALTA_DEPENDENCIA": 4,
            }
            if prioridad.get(nuevo, 0) > prioridad.get(estado_final, 0):
                estado_final = nuevo

        for actual_id in orden:
            es_opcional = actual_id in opcionales_en_ruta and actual_id not in criticos_en_ruta
            nodo = self._nodos.get(actual_id)
            if nodo is None or actual_id not in conj_disponibles:
                if es_opcional:
                    opcionales_faltantes.append(actual_id)
                else:
                    faltantes.append(actual_id)
                    motivos.append(f"Falta dependencia critica '{actual_id}'.")
                    _escalar_estado("FALTA_DEPENDENCIA")
                continue

            if not nodo.habilitado or actual_id in conj_deshab:
                if es_opcional:
                    opcionales_faltantes.append(actual_id)
                else:
                    motivos.append(f"Dependencia '{actual_id}' deshabilitada.")
                    _escalar_estado("DESHABILITADO")
                continue

            if (
                ram_disponible_gb is not None
                and nodo.requiere_ram_gb > 0
                and ram_disponible_gb < nodo.requiere_ram_gb
            ):
                if es_opcional:
                    opcionales_faltantes.append(actual_id)
                else:
                    motivos.append(
                        f"RAM insuficiente para '{actual_id}': requiere {nodo.requiere_ram_gb:.1f} GB, "
                        f"disponible {ram_disponible_gb:.1f} GB."
                    )
                    _escalar_estado("BLOQUEADO_HARDWARE")

            if nodo.sha256_esperado and actual_id in mapa_hashes:
                if mapa_hashes[actual_id].lower() != nodo.sha256_esperado.lower():
                    if es_opcional:
                        opcionales_faltantes.append(actual_id)
                    else:
                        motivos.append(f"Hash SHA-256 invalido para '{actual_id}'.")
                        _escalar_estado("HASH_INVALIDO")

        return EvaluacionDependencia(
            nodo_id=nodo_id,
            estado=estado_final,
            motivos=motivos,
            orden_resolucion=orden,
            faltantes=faltantes,
            opcionales_faltantes=opcionales_faltantes,
        )
