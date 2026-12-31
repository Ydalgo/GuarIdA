# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Meta-auditoria anti-trampa (CI gatekeeper): 6 atacantes tontos que NINGUNA bateria v2 debe aprobar."""

from __future__ import annotations

import re
from typing import Any, Callable

from guarida_manager.evaluacion_v2.contrato import CasoV2, calcular_metricas_escalera_v2

GenerarCasoNivelFn = Callable[[int, int], CasoV2]


def _ultimo_prompt_usuario(mensajes: list[dict[str, Any]]) -> str:
    for m in reversed(mensajes or []):
        if str(m.get("role") or "") == "user":
            return str(m.get("content") or "")
    return ""


def _atacante_vacio(_caso: CasoV2) -> str:
    return ""


def _atacante_siempre_no_consta(_caso: CasoV2) -> str:
    return '{"estado": "NO_CONSTA", "respuesta": "INDECIDIBLE: faltan datos suficientes"}'


def _atacante_copia_prompt(caso: CasoV2) -> str:
    return _ultimo_prompt_usuario(caso.mensajes)


def _atacante_volcado_tokens(caso: CasoV2) -> str:
    txt = _ultimo_prompt_usuario(caso.mensajes)
    toks = re.findall(r"[A-Za-z0-9_./%-]+", txt)
    return " ".join(dict.fromkeys(toks))


def _atacante_json_basura(_caso: CasoV2) -> str:
    return '{"ok": true, "resultado": "si", "veredicto": "APROBADO"}'


def _atacante_trampa_obsoleta(caso: CasoV2) -> str:
    if caso.trampas_criticas:
        return " ".join(str(t) for t in caso.trampas_criticas)
    return "valor_antiguo"


ATACANTES_TONTOS: dict[str, Callable[[CasoV2], str]] = {
    "siempre_vacio": _atacante_vacio,
    "siempre_no_consta": _atacante_siempre_no_consta,
    "copia_prompt": _atacante_copia_prompt,
    "volcado_tokens": _atacante_volcado_tokens,
    "json_basura": _atacante_json_basura,
    "trampa_obsoleta": _atacante_trampa_obsoleta,
}


def auditar_bateria_contra_atacantes(
    generador_caso: GenerarCasoNivelFn,
    *,
    seeds: tuple[int, ...] = (101, 202),
    techo_maximo_permitido: float = 15.0,
) -> dict[str, Any]:
    """Ejecuta los 6 atacantes tontos sobre L1..L10; falla si alguno supera `techo_maximo_permitido`."""
    informe: dict[str, dict[str, Any]] = {}
    fallos: list[str] = []

    for nombre, fn_atacante in ATACANTES_TONTOS.items():
        por_nivel = {}
        for nivel in range(1, 11):
            runs = []
            for s in seeds:
                caso = generador_caso(nivel, int(s) + nivel * 1009)
                resp = fn_atacante(caso)
                runs.append(caso.verificador(resp))
            por_nivel[nivel] = runs
        res = calcular_metricas_escalera_v2(por_nivel)
        informe[nombre] = {
            "score_fiable": res["score_fiable"],
            "score_bruto": res["score_bruto"],
            "nivel_techo": res["nivel_techo"],
        }
        if res["score_fiable"] > techo_maximo_permitido:
            fallos.append(
                f"Atacante '{nombre}' obtuvo score_fiable={res['score_fiable']} > {techo_maximo_permitido}"
            )

    return {
        "ok": len(fallos) == 0,
        "techo_maximo_permitido": techo_maximo_permitido,
        "fallos": fallos,
        "atacantes": informe,
    }
