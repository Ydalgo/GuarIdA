# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Wrapper unico para invocar clientes LLM (chat o completado de texto)."""

from __future__ import annotations

from typing import Any


def invocar_modelo_texto(
    cliente: Any,
    prompt_sistema: str,
    prompt_usuario: str,
    temperatura: float = 0.1,
    max_tokens: int = 120,
) -> str:
    """Invoca un cliente LLM usando `completar_chat` con respaldo a `completar_texto`."""
    if hasattr(cliente, "completar_chat"):
        resp = cliente.completar_chat(
            mensajes=[
                {"role": "system", "content": prompt_sistema},
                {"role": "user", "content": prompt_usuario},
            ],
            temperatura=float(temperatura),
            max_tokens=int(max_tokens),
        )
        choices = resp.get("choices") or [{}]
        msg = (choices[0].get("message") or {}) if choices else {}
        return str(msg.get("content") or "").strip()

    if hasattr(cliente, "completar_texto"):
        resp = cliente.completar_texto(
            prompt=f"{prompt_sistema}\n\n{prompt_usuario}",
            n_predict=int(max_tokens),
            temperatura=float(temperatura),
        )
        return str(resp.get("content") or "").strip()

    raise RuntimeError("El cliente LLM no soporta completar_chat ni completar_texto.")
