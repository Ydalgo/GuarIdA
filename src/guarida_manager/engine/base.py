# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Interfaz mínima desacoplada para motores de inferencia y telemetría normalizada (T16)."""

from dataclasses import dataclass
from typing import Any, Optional, Protocol, runtime_checkable

from guarida_manager.engine.client import ClienteLlamaOffline
from guarida_manager.engine.server import GestorLlamaServer, LlamaServerConfig


@dataclass(frozen=True)
class TimingsNormalizados:
    """Telemetría normalizada de prefill, decode y reutilización de caché KV."""

    prompt_n: int = 0
    prompt_ms: float = 0.0
    prompt_per_second: float = 0.0
    predicted_n: int = 0
    predicted_ms: float = 0.0
    predicted_per_second: float = 0.0
    cache_n: int = 0

    @property
    def cache_hit_ratio(self) -> float:
        total = self.cache_n + self.prompt_n
        if total <= 0:
            return 0.0
        return round(self.cache_n / total, 4)

    @classmethod
    def desde_respuesta(cls, respuesta_api: dict[str, Any]) -> "TimingsNormalizados":
        timings = respuesta_api.get("timings") if isinstance(respuesta_api, dict) else None
        if not isinstance(timings, dict):
            timings = {}
        return cls(
            prompt_n=int(timings.get("prompt_n") or 0),
            prompt_ms=float(timings.get("prompt_ms") or 0.0),
            prompt_per_second=float(timings.get("prompt_per_second") or 0.0),
            predicted_n=int(timings.get("predicted_n") or 0),
            predicted_ms=float(timings.get("predicted_ms") or 0.0),
            predicted_per_second=float(timings.get("predicted_per_second") or 0.0),
            cache_n=int(timings.get("cache_n") or 0),
        )


@runtime_checkable
class MotorInferencia(Protocol):
    """Puerto ligero de inferencia para desacoplar la capa de aplicación del runtime concreto."""

    def arrancar(self, config: Any) -> dict[str, Any]: ...

    def detener(self, timeout: float = 5.0) -> bool: ...

    def esta_activo(self) -> bool: ...

    def salud(self, timeout: Optional[float] = None) -> dict[str, Any]: ...

    def completar_chat(
        self,
        mensajes: list[dict[str, str]],
        temperatura: float = 0.2,
        max_tokens: int = 2048,
        id_slot: Optional[int] = None,
        cache_prompt: Optional[bool] = None,
        **kwargs: Any,
    ) -> dict[str, Any]: ...

    def completar_texto(
        self,
        prompt: str,
        n_predict: int = 512,
        temperatura: float = 0.2,
        **kwargs: Any,
    ) -> dict[str, Any]: ...

    def guardar_slot(self, id_slot: int, filename: str) -> dict[str, Any]: ...

    def restaurar_slot(self, id_slot: int, filename: str) -> dict[str, Any]: ...

    def borrar_slot(self, id_slot: int) -> dict[str, Any]: ...

    def props(self) -> dict[str, Any]: ...

    def tokenizar(self, contenido: str) -> list[int]: ...

    def calcular_embedding(self, contenido: str) -> list[float]: ...


class AdaptadorLlamaServer:
    """Adaptador por defecto sobre GestorLlamaServer + ClienteLlamaOffline."""

    def __init__(
        self,
        gestor: Optional[GestorLlamaServer] = None,
        cliente: Optional[ClienteLlamaOffline] = None,
    ):
        self.gestor = gestor or GestorLlamaServer()
        self._cliente_inyectado = cliente is not None
        self.cliente = cliente or ClienteLlamaOffline(host=self.gestor.host, port=self.gestor.port)

    def arrancar(self, config: LlamaServerConfig) -> dict[str, Any]:
        info = self.gestor.iniciar_servidor(config)
        if not self._cliente_inyectado:
            self.cliente = ClienteLlamaOffline(
                host=config.host,
                port=config.port,
                api_key=config.api_key,
            )
        return info

    def detener(self, timeout: float = 5.0) -> bool:
        return self.gestor.detener_servidor(timeout=timeout)

    def esta_activo(self) -> bool:
        return self.gestor.esta_activo()

    def salud(self, timeout: Optional[float] = None) -> dict[str, Any]:
        return self.cliente.obtener_salud(timeout=timeout)

    def completar_chat(
        self,
        mensajes: list[dict[str, str]],
        temperatura: float = 0.2,
        max_tokens: int = 2048,
        id_slot: Optional[int] = None,
        cache_prompt: Optional[bool] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        return self.cliente.completar_chat(
            mensajes=mensajes,
            temperatura=temperatura,
            max_tokens=max_tokens,
            id_slot=id_slot,
            cache_prompt=cache_prompt,
            **kwargs,
        )

    def completar_texto(
        self,
        prompt: str,
        n_predict: int = 512,
        temperatura: float = 0.2,
        **kwargs: Any,
    ) -> dict[str, Any]:
        return self.cliente.completar_texto(
            prompt=prompt,
            n_predict=n_predict,
            temperatura=temperatura,
            **kwargs,
        )

    def guardar_slot(self, id_slot: int, filename: str) -> dict[str, Any]:
        return self.cliente.guardar_slot(id_slot, filename)

    def restaurar_slot(self, id_slot: int, filename: str) -> dict[str, Any]:
        return self.cliente.restaurar_slot(id_slot, filename)

    def borrar_slot(self, id_slot: int) -> dict[str, Any]:
        return self.cliente.borrar_slot(id_slot)

    def props(self) -> dict[str, Any]:
        return self.cliente.obtener_props()

    def tokenizar(self, contenido: str) -> list[int]:
        return self.cliente.tokenizar(contenido)

    def calcular_embedding(self, contenido: str) -> list[float]:
        return self.cliente.calcular_embedding(contenido)

    @staticmethod
    def extraer_timings(respuesta_api: dict[str, Any]) -> TimingsNormalizados:
        return TimingsNormalizados.desde_respuesta(respuesta_api)
