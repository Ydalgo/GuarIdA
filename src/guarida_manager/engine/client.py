# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterator, Optional


class ErrorInferenciaOffline(Exception):
    """Excepcion base para errores de comunicacion con el motor local de inferencia."""
    pass


def _es_host_local(host: str, base_url: str) -> bool:
    """Determina si el destino apunta a loopback local para evitar proxies del sistema."""
    locales = {"127.0.0.1", "localhost", "::1"}
    if host.strip("[]").lower() in locales:
        return True
    try:
        parsed = urllib.parse.urlparse(base_url)
        return (parsed.hostname or "").strip("[]").lower() in locales
    except Exception:
        return False


class ClienteLlamaOffline:
    """Cliente HTTP offline para interactuar con llama-server usando exclusivamente la libreria estandar."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8083,
        timeout: float = 300.0,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.api_key = api_key
        if base_url:
            self.base_url = base_url.rstrip("/")
        else:
            self.base_url = f"http://{host}:{port}"

    def _abrir_peticion(self, peticion: urllib.request.Request, timeout: float) -> Any:
        """Abre una petición HTTP omitiendo proxies del sistema en loopback local."""
        urlopen_fn = urllib.request.urlopen
        if _es_host_local(self.host, self.base_url) and getattr(urlopen_fn, "__module__", "") == "urllib.request":
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            return opener.open(peticion, timeout=timeout)
        return urlopen_fn(peticion, timeout=timeout)

    def _solicitud_http(
        self,
        endpoint: str,
        metodo: str = "GET",
        datos: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        tiempo_espera = timeout or self.timeout

        cuerpo_bytes = None
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        if datos is not None:
            cuerpo_bytes = json.dumps(datos).encode("utf-8")
            headers["Content-Type"] = "application/json"

        peticion = urllib.request.Request(
            url,
            data=cuerpo_bytes,
            headers=headers,
            method=metodo,
        )

        try:
            with self._abrir_peticion(peticion, timeout=tiempo_espera) as respuesta:
                codigo = respuesta.getcode()
                cuerpo = respuesta.read().decode("utf-8")
                if not cuerpo.strip():
                    return {"status_code": codigo}
                try:
                    resultado = json.loads(cuerpo)
                    if isinstance(resultado, dict):
                        resultado.setdefault("status_code", codigo)
                    return resultado
                except json.JSONDecodeError:
                    return {"status_code": codigo, "raw_response": cuerpo}
        except urllib.error.HTTPError as e:
            cuerpo_err = ""
            try:
                cuerpo_err = e.read().decode("utf-8")
            except Exception as _exc_ign:
                _log_exc.debug("Excepcion controlada en engine/client.py: %s", _exc_ign)
            raise ErrorInferenciaOffline(f"Error HTTP {e.code} en {endpoint}: {cuerpo_err}") from e
        except urllib.error.URLError as e:
            raise ErrorInferenciaOffline(f"No se pudo conectar con el servidor local en {url}: {e.reason}") from e
        except TimeoutError as e:
            raise ErrorInferenciaOffline(f"Tiempo de espera agotado ({tiempo_espera}s) en {endpoint}") from e

    def esta_disponible(self, timeout: float = 2.0) -> bool:
        """Verifica de forma rapida si el servidor esta vivo y responde."""
        try:
            salud = self.obtener_salud(timeout=timeout)
            # En llama-server /health devuelve status: "ok" o "loading model" (HTTP 503)
            return salud.get("status") == "ok" or salud.get("status_code") == 200
        except Exception:
            return False

    def obtener_salud(self, timeout: Optional[float] = None) -> dict[str, Any]:
        """Consulta el endpoint /health del servidor."""
        return self._solicitud_http("/health", metodo="GET", timeout=timeout)

    def obtener_slots(self, timeout: Optional[float] = None) -> list[dict[str, Any]]:
        """Consulta el endpoint /slots para ver el estado de slots de contexto y memoria."""
        respuesta = self._solicitud_http("/slots", metodo="GET", timeout=timeout)
        if isinstance(respuesta, list):
            return respuesta
        # Si devuelve un envoltorio con lista
        return respuesta.get("slots", [])

    def completar_chat(
        self,
        mensajes: list[dict[str, str]],
        temperatura: float = 0.2,
        top_p: float = 0.95,
        max_tokens: int = 2048,
        stream: bool = False,
        json_mode: bool = False,
        stop: Optional[list[str]] = None,
        timeout: Optional[float] = None,
        id_slot: Optional[int] = None,
        cache_prompt: Optional[bool] = None,
        enable_thinking: Optional[bool] = None,
        min_p: Optional[float] = None,
    ) -> dict[str, Any]:
        """Genera una respuesta de chat usando el endpoint /v1/chat/completions compatible OpenAI."""
        payload: dict[str, Any] = {
            "messages": mensajes,
            "temperature": temperatura,
            "top_p": top_p,
            "max_tokens": max_tokens,
            "stream": stream,
        }
        if stop:
            payload["stop"] = stop
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if id_slot is not None:
            payload["id_slot"] = int(id_slot)
        if cache_prompt is not None:
            payload["cache_prompt"] = bool(cache_prompt)
        if enable_thinking is not None:
            payload["chat_template_kwargs"] = {"enable_thinking": bool(enable_thinking)}
        if min_p is not None:
            payload["min_p"] = float(min_p)

        return self._solicitud_http("/v1/chat/completions", metodo="POST", datos=payload, timeout=timeout)

    def completar_chat_stream(
        self,
        mensajes: list[dict[str, str]],
        temperatura: float = 0.2,
        top_p: float = 0.95,
        max_tokens: int = 2048,
        stop: Optional[list[str]] = None,
        timeout: Optional[float] = None,
        id_slot: Optional[int] = None,
        cache_prompt: Optional[bool] = None,
        min_p: Optional[float] = None,
    ) -> Iterator[dict[str, Any]]:
        """Genera una respuesta de chat en streaming SSE emitiendo eventos `delta` y `fin`."""
        payload: dict[str, Any] = {
            "messages": mensajes,
            "temperature": temperatura,
            "top_p": top_p,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if stop:
            payload["stop"] = stop
        if id_slot is not None:
            payload["id_slot"] = int(id_slot)
        if cache_prompt is not None:
            payload["cache_prompt"] = bool(cache_prompt)
        if min_p is not None:
            payload["min_p"] = float(min_p)

        url = f"{self.base_url}/v1/chat/completions"
        tiempo_espera = timeout or self.timeout
        headers = {
            "Accept": "text/event-stream",
            "Content-Type": "application/json",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        cuerpo_bytes = json.dumps(payload).encode("utf-8")
        peticion = urllib.request.Request(url, data=cuerpo_bytes, headers=headers, method="POST")

        partes: list[str] = []
        usage_final: dict[str, Any] = {}
        timings_final: dict[str, Any] = {}

        try:
            with self._abrir_peticion(peticion, timeout=tiempo_espera) as respuesta:
                for raw_line in respuesta:
                    linea = raw_line.decode("utf-8", errors="replace").strip()
                    if not linea or not linea.startswith("data:"):
                        continue
                    dato = linea[5:].strip()
                    if dato == "[DONE]":
                        break
                    try:
                        chunk = json.loads(dato)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(chunk.get("usage"), dict):
                        usage_final = chunk["usage"]
                    if isinstance(chunk.get("timings"), dict):
                        timings_final = chunk["timings"]
                    choices = chunk.get("choices") or []
                    if choices and isinstance(choices[0], dict):
                        delta = choices[0].get("delta") or {}
                        frag = delta.get("content")
                        if isinstance(frag, str) and frag:
                            partes.append(frag)
                            yield {"tipo": "delta", "texto": frag}
        except urllib.error.HTTPError as e:
            cuerpo_err = e.read().decode("utf-8", errors="replace")
            raise ErrorInferenciaOffline(f"Error HTTP {e.code} en /v1/chat/completions: {cuerpo_err}") from e
        except urllib.error.URLError as e:
            raise ErrorInferenciaOffline(f"No se pudo conectar con {url}: {e.reason}") from e

        texto_completo = "".join(partes)
        yield {
            "tipo": "fin",
            "contenido": texto_completo,
            "respuesta": {
                "choices": [{"message": {"role": "assistant", "content": texto_completo}}],
                "usage": usage_final,
                "timings": timings_final,
            },
        }

    def obtener_props(self, timeout: Optional[float] = None) -> dict[str, Any]:
        """Consulta el endpoint /props con metadatos y capacidades del servidor activo."""
        return self._solicitud_http("/props", metodo="GET", timeout=timeout)

    def guardar_slot(self, id_slot: int, filename: str, timeout: Optional[float] = None) -> dict[str, Any]:
        """Guarda en disco el estado KV del slot indicado (requiere --slot-save-path)."""
        return self._solicitud_http(
            f"/slots/{int(id_slot)}?action=save",
            metodo="POST",
            datos={"filename": filename},
            timeout=timeout,
        )

    def restaurar_slot(self, id_slot: int, filename: str, timeout: Optional[float] = None) -> dict[str, Any]:
        """Restaura desde disco el estado KV del slot indicado (requiere --slot-save-path)."""
        return self._solicitud_http(
            f"/slots/{int(id_slot)}?action=restore",
            metodo="POST",
            datos={"filename": filename},
            timeout=timeout,
        )

    def borrar_slot(self, id_slot: int, timeout: Optional[float] = None) -> dict[str, Any]:
        """Libera la caché KV del slot indicado."""
        return self._solicitud_http(
            f"/slots/{int(id_slot)}?action=erase",
            metodo="POST",
            datos={},
            timeout=timeout,
        )

    @staticmethod
    def extraer_timings(respuesta_api: dict[str, Any]) -> dict[str, Any]:
        """Normaliza los contadores de rendimiento y reutilización de caché KV desde `timings`."""
        timings = respuesta_api.get("timings")
        if not isinstance(timings, dict):
            timings = {}
        return {
            "cache_n": timings.get("cache_n"),
            "prompt_n": timings.get("prompt_n"),
            "prompt_ms": timings.get("prompt_ms"),
            "prompt_per_second": timings.get("prompt_per_second"),
            "predicted_n": timings.get("predicted_n"),
            "predicted_ms": timings.get("predicted_ms"),
            "predicted_per_second": timings.get("predicted_per_second"),
        }

    def completar_texto(
        self,
        prompt: str,
        n_predict: int = 512,
        temperatura: float = 0.2,
        top_p: float = 0.95,
        stop: Optional[list[str]] = None,
        cache_prompt: bool = False,
        seed: Optional[int] = None,
        ignore_eos: bool = False,
        stream: bool = False,
        timeout: Optional[float] = None,
        **extra_kwargs: Any,
    ) -> dict[str, Any]:
        """Genera completado de texto crudo mediante el endpoint nativo /completion de llama.cpp."""
        payload: dict[str, Any] = {
            "prompt": prompt,
            "n_predict": n_predict,
            "temperature": temperatura,
            "top_p": top_p,
            "cache_prompt": cache_prompt,
            "ignore_eos": ignore_eos,
            "stream": stream,
        }
        if seed is not None:
            payload["seed"] = seed
        if stop:
            payload["stop"] = stop
        payload.update(extra_kwargs)

        return self._solicitud_http("/completion", metodo="POST", datos=payload, timeout=timeout)

    def medir_ttft_streaming(
        self,
        prompt: str,
        seed: int = 42,
        timeout: float = 60.0,
    ) -> float:
        """Mide en milisegundos el tiempo hasta el primer token emitido (TTFT) mediante streaming."""
        import time

        url = f"{self.base_url}/completion"
        payload = {
            "prompt": prompt,
            "n_predict": 16,
            "temperature": 0.0,
            "cache_prompt": False,
            "seed": seed,
            "stream": True,
        }
        cuerpo = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        peticion = urllib.request.Request(url, data=cuerpo, headers=headers, method="POST")
        inicio = time.perf_counter()
        with self._abrir_peticion(peticion, timeout=timeout) as resp:
            for linea in resp:
                linea_str = linea.decode("utf-8", errors="replace").strip()
                if linea_str.startswith("data:"):
                    contenido_json = linea_str[5:].strip()
                    if contenido_json and contenido_json != "[DONE]":
                        ttft_ms = (time.perf_counter() - inicio) * 1000.0
                        return ttft_ms
        return (time.perf_counter() - inicio) * 1000.0

    def tokenizar(self, contenido: str) -> list[int]:
        """Convierte una cadena de texto a su lista exacta de IDs de tokens mediante /tokenize."""
        payload = {"content": contenido}
        res = self._solicitud_http("/tokenize", metodo="POST", datos=payload)
        tokens = res.get("tokens", [])
        return tokens

    def detokenizar(self, tokens: list[int]) -> str:
        """Reconstruye el texto original a partir de una lista de IDs de tokens mediante /detokenize."""
        payload = {"tokens": tokens}
        res = self._solicitud_http("/detokenize", metodo="POST", datos=payload)
        return res.get("content", "")

    def calcular_embedding(self, contenido: str) -> list[float]:
        """Genera el vector de embedding para una cadena de texto mediante /embedding."""
        def _aplanar(v: Any) -> list[float]:
            while isinstance(v, list) and v and isinstance(v[0], list):
                v = v[0]
            if isinstance(v, list):
                return [float(x) for x in v if isinstance(x, (int, float))]
            return []

        payload = {"content": contenido}
        res = self._solicitud_http("/embedding", metodo="POST", datos=payload)
        if isinstance(res, list):
            if not res:
                return []
            primer = res[0]
            if isinstance(primer, (int, float)):
                return _aplanar(res)
            if isinstance(primer, dict):
                return _aplanar(primer.get("embedding", []))
            if isinstance(primer, list):
                return _aplanar(primer)
            return []
        if isinstance(res, dict):
            if "embedding" in res:
                return _aplanar(res.get("embedding"))
            datos = res.get("data")
            if isinstance(datos, list) and datos and isinstance(datos[0], dict):
                return _aplanar(datos[0].get("embedding", []))
        return []
