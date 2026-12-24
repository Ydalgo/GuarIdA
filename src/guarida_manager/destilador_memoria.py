# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Módulo M2 de ADR 0015: Async Memory Distillation (ficha_l1 + historial_fichas)."""

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import hashlib
import threading
from typing import Any, Optional


class DestiladorMemoriaL1:
    """Consolida `hechos_proyecto` activos en fichas L1 compactas y versionadas sin bloquear P0."""

    def __init__(self, umbral_hechos: int = 5) -> None:
        self.umbral_hechos = max(1, int(umbral_hechos))
        self._lock_global = threading.Lock()
        self._locks_ambito: dict[str, threading.Lock] = {}
        self._hilos_activos: list[threading.Thread] = []
        self._colas_asociadas: list[Any] = []

    @staticmethod
    def calcular_ambito(proyecto_id: Optional[str] = None, sesion_id: Optional[str] = None) -> str:
        if proyecto_id is not None:
            return f"proy:{proyecto_id}"
        if sesion_id is not None:
            return f"ses:{sesion_id}"
        return "global"

    @staticmethod
    def calcular_hash_hechos(hechos: list[dict[str, Any]]) -> str:
        if not hechos:
            return ""
        tuplas = sorted(
            (
                str(h.get("sujeto", "")).strip().lower(),
                str(h.get("predicado", "")).strip().lower(),
                str(h.get("objeto", "")).strip(),
            )
            for h in hechos
        )
        crudo = "\n".join(f"{s}|{p}|{o}" for s, p, o in tuplas)
        return hashlib.sha256(crudo.encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def destilar_hechos_a_ficha(
        hechos: list[dict[str, Any]],
        nombre_proyecto: str = "",
        version: Optional[int] = None,
        max_tokens: int = 384,
    ) -> str:
        if not hechos:
            return ""
        agrupado: dict[str, list[tuple[str, str]]] = {}
        vistos_por_suj: dict[str, set[tuple[str, str]]] = {}
        for h in hechos:
            suj = " ".join(str(h.get("sujeto", "")).split())
            pred = " ".join(str(h.get("predicado", "")).split())
            obj = " ".join(str(h.get("objeto", "")).split())
            if not suj or not pred or not obj:
                continue
            if len(obj) > 120:
                obj = obj[:119].rstrip() + "…"
            clave_dedup = (pred.lower(), obj.lower())
            vistos = vistos_por_suj.setdefault(suj, set())
            if clave_dedup in vistos:
                continue
            vistos.add(clave_dedup)
            agrupado.setdefault(suj, []).append((pred, obj))

        if not agrupado:
            return ""

        cabecera = "[Ficha L1 | Memoria Consolidada"
        if version is not None:
            cabecera += f" v{version}"
        cabecera += "]:"
        lineas = [cabecera]
        if nombre_proyecto:
            lineas.append(f"proyecto: {nombre_proyecto}")

        max_chars = max(120, int(max_tokens) * 4)
        total_chars = sum(len(l) + 1 for l in lineas)
        omitidos = 0

        for suj in sorted(agrupado.keys(), key=lambda x: x.lower()):
            pares = "; ".join(f"{pred}={obj}" for pred, obj in agrupado[suj])
            linea = f"{suj}: {pares}"
            if total_chars + len(linea) + 1 > max_chars and len(lineas) > (2 if nombre_proyecto else 1):
                omitidos += len(agrupado[suj])
                continue
            lineas.append(linea)
            total_chars += len(linea) + 1

        if omitidos > 0:
            lineas.append(f"(+{omitidos} hechos omitidos por presupuesto)")
        return "\n".join(lineas)

    def _obtener_lock_ambito(self, ambito: str) -> threading.Lock:
        with self._lock_global:
            if ambito not in self._locks_ambito:
                self._locks_ambito[ambito] = threading.Lock()
            return self._locks_ambito[ambito]

    def consolidar_sincrono(
        self,
        gestor_cache: Any,
        proyecto_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
        nombre_proyecto: str = "",
        motivo: str = "manual",
    ) -> Optional[dict[str, Any]]:
        ambito = self.calcular_ambito(proyecto_id=proyecto_id, sesion_id=sesion_id)
        lock = self._obtener_lock_ambito(ambito)
        with lock:
            hechos = gestor_cache.listar_hechos_memoria(
                proyecto_id=proyecto_id,
                sesion_id=sesion_id,
                incluir_superseded=False,
            )
            if not hechos:
                return None

            hash_hechos = self.calcular_hash_hechos(hechos)
            activa = gestor_cache.obtener_ficha_l1_activa(ambito)
            if activa and activa.get("hash_hechos") == hash_hechos:
                return activa

            prox_version = (int(activa["version"]) + 1) if activa else 1
            contenido_l1 = self.destilar_hechos_a_ficha(
                hechos,
                nombre_proyecto=nombre_proyecto,
                version=prox_version,
            )
            return gestor_cache.guardar_ficha_l1(
                ambito_clave=ambito,
                contenido_l1=contenido_l1,
                hash_hechos=hash_hechos,
                num_hechos=len(hechos),
                proyecto_id=proyecto_id,
                sesion_id=sesion_id,
                motivo=motivo,
            )

    def consolidar_en_segundo_plano(
        self,
        gestor_cache: Any,
        proyecto_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
        nombre_proyecto: str = "",
        motivo: str = "umbral_hechos",
        cola_prioridades: Optional[Any] = None,
    ) -> Any:
        def _worker() -> None:
            try:
                self.consolidar_sincrono(
                    gestor_cache=gestor_cache,
                    proyecto_id=proyecto_id,
                    sesion_id=sesion_id,
                    nombre_proyecto=nombre_proyecto,
                    motivo=motivo,
                )
            except Exception as _exc_ign:
                _log_exc.debug("Excepcion controlada en destilador_memoria.py: %s", _exc_ign)

        if cola_prioridades is not None:
            from guarida_manager.cola_contexto import PrioridadTrabajo

            ambito = self.calcular_ambito(proyecto_id=proyecto_id, sesion_id=sesion_id)
            with self._lock_global:
                if cola_prioridades not in self._colas_asociadas:
                    self._colas_asociadas.append(cola_prioridades)
            cola_prioridades.encolar(
                PrioridadTrabajo.P4_CONSOLIDACION_MEMORIA,
                f"consolidar_ficha_l1:{ambito}",
                _worker,
                clave_dedup=f"ficha_l1:{ambito}",
            )
            return cola_prioridades

        hilo = threading.Thread(target=_worker, daemon=True, name=f"ficha-l1-{motivo}")
        with self._lock_global:
            self._hilos_activos = [t for t in self._hilos_activos if t.is_alive()]
            self._hilos_activos.append(hilo)
        hilo.start()
        return hilo

    def esperar_pendientes(self, timeout: float = 2.0) -> None:
        with self._lock_global:
            hilos = list(self._hilos_activos)
            colas = list(self._colas_asociadas)
        for h in hilos:
            if h.is_alive():
                h.join(timeout=timeout)
        for c in colas:
            if hasattr(c, "drenar"):
                c.drenar(timeout=timeout)


class MemoriaMulticapaAgnostica:
    """Almacena memoria episodica, semantica y procedimental independiente del modelo (ADR-057)."""

    CAPAS_VALIDAS = ("episodica", "semantica", "procedimental")

    def __init__(self) -> None:
        self._registros: dict[str, list[dict[str, Any]]] = {c: [] for c in self.CAPAS_VALIDAS}

    def registrar(
        self,
        capa: str,
        clave: str,
        contenido: dict[str, Any],
        *,
        modelo_origen: str = "",
        confianza: float = 1.0,
    ) -> dict[str, Any]:
        from guarida_manager.security.recovery_integrity import VerificadorIntegridadDatos

        if capa not in self.CAPAS_VALIDAS:
            raise ValueError(f"Capa de memoria invalida '{capa}'. Validas: {self.CAPAS_VALIDAS}")
        entrada = {
            "capa": capa,
            "clave": str(clave),
            "contenido": dict(contenido),
            "modelo_origen": str(modelo_origen),
            "confianza": round(float(confianza), 3),
        }
        entrada["sha256"] = VerificadorIntegridadDatos.firmar_registro(entrada)
        self._registros[capa].append(entrada)
        return entrada

    def consultar(self, capa: str, *, verificar_integridad: bool = True) -> list[dict[str, Any]]:
        from guarida_manager.security.recovery_integrity import VerificadorIntegridadDatos

        if capa not in self.CAPAS_VALIDAS:
            raise ValueError(f"Capa de memoria invalida '{capa}'.")
        salida: list[dict[str, Any]] = []
        for item in self._registros[capa]:
            if verificar_integridad:
                cuerpo = {k: v for k, v in item.items() if k != "sha256"}
                VerificadorIntegridadDatos.verificar_registro(cuerpo, item.get("sha256", ""))
            salida.append(dict(item))
        return salida
