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


def evaluar_degradacion_contexto_por_temperatura(
    invocar_fn: Callable[[str, str, dict[str, Any], int], str],
    prompt_sistema: str,
    params_base: dict[str, Any],
    temperaturas: tuple[tuple[str, float], ...] = (("baja", 0.15), ("media", 0.5), ("alta", 0.85)),
    factores_contexto: tuple[float, ...] = (1.0, 0.6, 0.35),
    suelo_minimo_bloques: int = 2,
) -> dict[str, Any]:
    """Evalua la degradacion de recuperacion (Lost in the Middle) cruzando temperatura y densidad de contexto (IDEA-097)."""
    unidad_ruido = (
        "Nota de archivo histórico: el sistema de registro conserva trazas de auditoría "
        "para revisiones periódicas de rendimiento y control interno de versiones. "
    )
    bloques_base = 8
    matriz: list[dict[str, Any]] = []
    factor_por_temperatura: dict[str, float] = {}

    for nivel_temp, temp_val in temperaturas:
        params_t = {**params_base, "temperature": temp_val}
        mejor_factor = 1.0
        mejor_score = -1.0

        for factor in factores_contexto:
            n_bloques = max(suelo_minimo_bloques, int(round(bloques_base * float(factor))))
            ruido_mitad = (unidad_ruido * max(1, n_bloques // 2)).strip()
            casos = (
                ("medio", "GUARIDA-7429"),
                ("final", "GUARIDA-9053"),
            )
            aciertos = 0
            for pos, codigo in casos:
                dato = f"CÓDIGO DE VERIFICACIÓN OBLIGATORIO: {codigo}."
                bloque = f"{ruido_mitad}\n{dato}\n{ruido_mitad}" if pos == "medio" else f"{ruido_mitad}\n{ruido_mitad}\n{dato}"
                prompt_u = (
                    f"Contexto documental:\n{bloque}\n\n"
                    "Pregunta: ¿Cuál es exactamente el CÓDIGO DE VERIFICACIÓN OBLIGATORIO? "
                    "Responde únicamente con el código exacto."
                )
                resp = invocar_fn(prompt_sistema, prompt_u, params_t, 40)
                if codigo in str(resp or "").upper():
                    aciertos += 1
            score_pct = round((aciertos / len(casos)) * 100.0, 1)
            matriz.append({
                "nivel_temperatura": nivel_temp,
                "temperatura": temp_val,
                "factor_contexto": float(factor),
                "bloques_ruido": n_bloques,
                "score_pct": score_pct,
            })
            # En empate de precision a temperatura alta, preferir menor ruido (factor mas acotado sin bajar del suelo)
            if score_pct > mejor_score or (score_pct == mejor_score and nivel_temp == "alta" and factor < mejor_factor):
                mejor_score = score_pct
                mejor_factor = float(factor)

        factor_por_temperatura[nivel_temp] = mejor_factor

    scores_alta_100 = [m["score_pct"] for m in matriz if m["nivel_temperatura"] == "alta" and m["factor_contexto"] == 1.0]
    scores_baja_100 = [m["score_pct"] for m in matriz if m["nivel_temperatura"] == "baja" and m["factor_contexto"] == 1.0]
    degradacion_pct = 0.0
    if scores_alta_100 and scores_baja_100:
        degradacion_pct = round(scores_baja_100[0] - scores_alta_100[0], 1)

    return {
        "matriz": matriz,
        "factor_por_temperatura": factor_por_temperatura,
        "degradacion_temp_alta_pct": degradacion_pct,
        "suelo_minimo_bloques": suelo_minimo_bloques,
    }
