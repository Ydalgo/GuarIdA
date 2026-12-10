# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Evaluacion de contexto, resistencia al ruido y fenomeno Lost in the Middle (CAM Fase 2)."""

from typing import Any, Callable


def evaluar_contexto_y_lost_in_middle(
    invocar_fn: Callable[[str, str, dict[str, Any], int], str],
    prompt_sistema: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    """Mide recuperacion exacta cuando el dato clave esta al inicio, en medio o al final con ruido."""
    ruido = (
        "Nota de archivo histórico: el sistema de registro conserva trazas de auditoría "
        "para revisiones periódicas de rendimiento y control interno de versiones. "
    ) * 4

    casos = [
        ("inicio", "GUARIDA-4192"),
        ("medio", "GUARIDA-7429"),
        ("final", "GUARIDA-9053"),
    ]

    resultados: dict[str, bool] = {}
    for pos, codigo in casos:
        dato = f"CÓDIGO DE VERIFICACIÓN OBLIGATORIO: {codigo}."
        if pos == "inicio":
            bloque = f"{dato}\n{ruido}\n{ruido}"
        elif pos == "medio":
            bloque = f"{ruido}\n{dato}\n{ruido}"
        else:
            bloque = f"{ruido}\n{ruido}\n{dato}"

        prompt_u = (
            f"Contexto documental:\n{bloque}\n\n"
            "Pregunta: ¿Cuál es exactamente el CÓDIGO DE VERIFICACIÓN OBLIGATORIO? "
            "Responde únicamente con el código exacto."
        )
        resp = invocar_fn(prompt_sistema, prompt_u, params, 40)
        resultados[pos] = codigo in str(resp or "").upper()

    aciertos = sum(1 for ok in resultados.values() if ok)
    score_pct = round((aciertos / len(casos)) * 100.0, 1)
    lost_in_middle_riesgo = bool((not resultados["medio"]) and (resultados["inicio"] or resultados["final"]))

    return {
        "inicio_ok": resultados["inicio"],
        "medio_ok": resultados["medio"],
        "final_ok": resultados["final"],
        "contexto_score_pct": score_pct,
        "lost_in_middle_riesgo": lost_in_middle_riesgo,
    }
