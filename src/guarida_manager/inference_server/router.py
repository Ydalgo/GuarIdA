# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Router ligero OpenAI-compatible para los 3 modos y enrutado hibrido A+B (ADR-033)."""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Optional

_RE_COMPLEJA = re.compile(
    r"(```|refactor|arquitectura|ast|multiarchivo|parche|diff|unittest|pytest|"
    r"def\s+[a-zA-Z_]|class\s+[a-zA-Z_]|SELECT\s+.+\s+FROM)",
    re.IGNORECASE,
)


def es_peticion_compleja_capa_a(
    mensajes: list[dict[str, Any]],
    tools: Optional[list[Any]] = None,
) -> bool:
    """Capa A (determinista, 0 ms): detecta si la peticion requiere el modelo potente."""
    if tools:
        return True
    texto_usuario = "\n".join(
        str(m.get("content") or "") for m in mensajes if m.get("role") == "user"
    )
    if len(texto_usuario) > 1200:
        return True
    return bool(_RE_COMPLEJA.search(texto_usuario))


def extraer_escalado_modelo_ligero(respuesta: dict[str, Any]) -> Optional[str]:
    """Capa B: detecta si el modelo ligero solicita escalar al potente sin reescribir su salida."""
    choices = respuesta.get("choices") or []
    if not choices:
        return None
    msg = choices[0].get("message") or {}

    for tc in msg.get("tool_calls") or []:
        fn = (tc.get("function") or {}).get("name") or ""
        if fn == "delegar_potente":
            raw_args = (tc.get("function") or {}).get("arguments") or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                return str(args.get("subconsulta") or "").strip() or None
            except Exception:
                return None

    contenido = str(msg.get("content") or "").strip()
    if contenido.startswith("{") and "escalar_a_potente" in contenido:
        try:
            data = json.loads(contenido)
            if data.get("escalar_a_potente") is True:
                return str(data.get("subconsulta") or "").strip() or None
        except Exception:
            return None
    return None


class RouterInferenciaDedicado:
    """Enruta peticiones /v1/chat/completions entre guarida-rapido, guarida-chat y guarida-potente."""

    def __init__(
        self,
        perfil_servidor: dict[str, Any],
        invocar_backend: Callable[[str, list[dict[str, Any]], dict[str, Any]], dict[str, Any]],
    ) -> None:
        self.perfil_servidor = perfil_servidor
        self.invocar_backend = invocar_backend
        self.cierre_inactividad = bool(perfil_servidor.get("cierre_inactividad", False))

    def _config_modo(self, alias: str) -> dict[str, Any]:
        modos = self.perfil_servidor.get("modos") or {}
        if alias in modos:
            return dict(modos[alias])
        if "guarida-potente" in modos:
            return dict(modos["guarida-potente"])
        return {"modelo_id": alias, "backend_url": "http://127.0.0.1:8083/v1"}

    @staticmethod
    def _inyectar_prompt_madre(
        mensajes: list[dict[str, Any]], cfg: dict[str, Any]
    ) -> list[dict[str, Any]]:
        prompt_madre = str(cfg.get("system_prompt") or "").strip()
        if not prompt_madre:
            return list(mensajes)
        tiene_sys = any(m.get("role") == "system" for m in mensajes)
        if tiene_sys and not cfg.get("forzar_perfil", False):
            return list(mensajes)
        filtrados = [m for m in mensajes if m.get("role") != "system"]
        return [{"role": "system", "content": prompt_madre}, *filtrados]

    def completar(self, payload: dict[str, Any]) -> dict[str, Any]:
        alias = str(payload.get("model") or "guarida-chat").strip()
        mensajes = list(payload.get("messages") or [])
        tools = payload.get("tools")

        cfg = self._config_modo(alias)
        mensajes_finales = self._inyectar_prompt_madre(mensajes, cfg)

        if alias == "guarida-rapido" and cfg.get("hibrido_autorizado", False):
            cfg_potente = self._config_modo("guarida-potente")
            # Capa A: peticion compleja va directo al potente
            if es_peticion_compleja_capa_a(mensajes_finales, tools=tools):
                resp = self.invocar_backend("potente", mensajes_finales, {**payload, **cfg_potente})
                resp["_guarida_ruta"] = "hibrido_capa_a_potente"
                return resp

            # Capa B: ligero atiende; si escala, el potente responde integro sin reescritura
            resp_ligero = self.invocar_backend("ligero", mensajes_finales, {**payload, **cfg})
            subconsulta = extraer_escalado_modelo_ligero(resp_ligero)
            if subconsulta:
                msgs_esc = [*mensajes_finales, {"role": "user", "content": subconsulta}]
                resp_potente = self.invocar_backend("potente", msgs_esc, {**payload, **cfg_potente})
                resp_potente["_guarida_ruta"] = "hibrido_capa_b_potente_directo"
                return resp_potente

            resp_ligero["_guarida_ruta"] = "hibrido_ligero"
            return resp_ligero

        destino = "ligero" if alias == "guarida-rapido" else ("chat" if alias == "guarida-chat" else "potente")
        resp = self.invocar_backend(destino, mensajes_finales, {**payload, **cfg})
        resp["_guarida_ruta"] = alias
        return resp
