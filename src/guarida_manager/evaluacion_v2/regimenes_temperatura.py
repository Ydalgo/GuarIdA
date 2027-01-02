# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Regimenes de temperatura, busqueda direccional unimodal con poda multi-fidelidad y sonda creativa.

Implementa:
1. Reparto de las 26 especialidades v2 en 3 regimenes de temperatura (A: Precision, B: Equilibrado, C: Creativo).
2. Busqueda direccional desde T_prior (+1/-1/+2/-2) con Successive Halving (filtro canario de 1 semilla
   + confirmacion multi-semilla) y poda temprana al detectar acantilados de degradacion.
3. Sonda creativa determinista que combina calidad estructural y diversidad lexica entre semillas.
"""

from __future__ import annotations

import random
import re
from typing import Any, Callable, Optional

REGIMEN_PRECISION = "precision"
REGIMEN_EQUILIBRADO = "equilibrado"
REGIMEN_CREATIVO = "creativo"

MIN_P_ESTABILIZADOR = 0.05

ESCALA_REGIMEN_PRECISION: tuple[float, ...] = (0.0, 0.1, 0.2, 0.4, 0.7, 1.0)
ESCALA_REGIMEN_EQUILIBRADO: tuple[float, ...] = (0.0, 0.1, 0.2, 0.4, 0.6)
ESCALA_REGIMEN_CREATIVO: tuple[float, ...] = (0.3, 0.5, 0.7, 0.9, 1.1)

ESPECIALIDADES_REGIMEN_PRECISION: frozenset[str] = frozenset(
    {
        "extraccion_estructurada",
        "tool_calling_json",
        "codigo_parches",
        "rag_citas",
        "abstencion_incertidumbre",
        "mucho_contexto",
        "seguridad_revisor",
        "obediencia_prompt",
        "rapido_triage",
        "validador_decisiones",
        "internet",
    }
)

ESPECIALIDADES_REGIMEN_EQUILIBRADO: frozenset[str] = frozenset(
    {
        "resumenes",
        "memoria_multiturno",
        "orquestador",
        "multilingue",
        "redaccion_tecnica",
    }
)

_OBJETOS_CREATIVOS = (
    "brújula de latón",
    "reloj de arena",
    "llave oxidada",
    "farol de aceite",
    "cuaderno de campo",
    "mapa náutico",
    "prisma de cristal",
    "telégrafo antiguo",
)
_ESCENARIOS_CREATIVOS = (
    "un faro cubierto de niebla",
    "una biblioteca subterránea",
    "un tren nocturno detenido",
    "un observatorio en la montaña",
    "un taller de relojería",
    "un puerto al amanecer",
)
_PALABRAS_PROHIBIDAS = ("mágico", "increíble", "imposible", "asombroso", "eterno", "misterioso")

EvaluarSeedsFn = Callable[[float, list[int]], dict[str, Any]]
InvocarChatCreativoFn = Callable[[list[dict[str, str]], float, int], str]


def clasificar_regimen_especialidad(especialidad: str) -> str:
    """Asigna cada especialidad v2 a su regimen de temperatura canonico (A, B o C)."""
    esp = str(especialidad or "").strip().lower()
    if esp in ESPECIALIDADES_REGIMEN_PRECISION:
        return REGIMEN_PRECISION
    if esp in ESPECIALIDADES_REGIMEN_EQUILIBRADO:
        return REGIMEN_EQUILIBRADO
    return REGIMEN_CREATIVO


def resolver_temperatura_y_min_p_especialidad(
    especialidad: str,
    *,
    cam: Optional[dict[str, Any]] = None,
    temperatura_explicita: Optional[float] = None,
) -> tuple[float, Optional[float], str]:
    """Devuelve `(temperatura, min_p, regimen)` usando CAM v2 y estabilizacion `min_p` en T>=0.35."""
    regimen = clasificar_regimen_especialidad(especialidad)
    if temperatura_explicita is not None:
        t_val = round(max(0.0, float(temperatura_explicita)), 2)
        min_p = MIN_P_ESTABILIZADOR if (t_val >= 0.35 or regimen == REGIMEN_CREATIVO) else None
        return t_val, min_p, regimen

    cam_d = cam if isinstance(cam, dict) else {}
    if regimen == REGIMEN_PRECISION:
        t_val = float(cam_d.get("temperatura_precision", 0.0) or 0.0)
    elif regimen == REGIMEN_EQUILIBRADO:
        t_val = float(
            cam_d.get("temperatura_equilibrada")
            if cam_d.get("temperatura_equilibrada") is not None
            else 0.2
        )
    else:
        t_val = float(
            cam_d.get("temperatura_creativa")
            if cam_d.get("temperatura_creativa") is not None
            else 0.7
        )
    t_val = round(max(0.0, t_val), 2)
    min_p = MIN_P_ESTABILIZADOR if (t_val >= 0.35 or regimen == REGIMEN_CREATIVO) else None
    return t_val, min_p, regimen


def calcular_temperatura_rescate(temperatura_actual: float, regimen: str) -> Optional[float]:
    """Devuelve el escalon inmediatamente inferior para rescate adaptativo ante score anomalo."""
    escala = (
        ESCALA_REGIMEN_CREATIVO
        if regimen == REGIMEN_CREATIVO
        else (ESCALA_REGIMEN_EQUILIBRADO if regimen == REGIMEN_EQUILIBRADO else ESCALA_REGIMEN_PRECISION)
    )
    menores = [t for t in escala if t < (float(temperatura_actual) - 1e-6)]
    if menores:
        return float(menores[-1])
    if float(temperatura_actual) > 0.0:
        return 0.0
    return None


def _combinar_resultados_rondas(r1: dict[str, Any], r2: dict[str, Any]) -> dict[str, Any]:
    """Agrega resultados de ronda canario (n1 semillas) y confirmacion (n2 semillas)."""
    n1 = max(1, int(r1.get("n_seeds") or 1))
    n2 = max(1, int(r2.get("n_seeds") or 1))
    nt = n1 + n2
    pass_k = ((float(r1.get("estabilidad_pass_k") or 0.0) * n1) + (float(r2.get("estabilidad_pass_k") or 0.0) * n2)) / nt
    criticos = int(r1.get("fallos_criticos") or 0) + int(r2.get("fallos_criticos") or 0)
    casos_por_seed = max(1, int(r1.get("casos_por_seed") or 3))

    combinado = dict(r2)
    textos_r1 = r1.get("_textos_muestra")
    textos_r2 = r2.get("_textos_muestra")
    if isinstance(textos_r1, list) and isinstance(textos_r2, list) and (len(textos_r1) + len(textos_r2)) >= 2:
        # Sonda creativa: medir diversidad lexica REAL comparando todas las semillas juntas
        cal1 = float(r1.get("calidad_estructural") or r1.get("score_bruto") or 0.0)
        cal2 = float(r2.get("calidad_estructural") or r2.get("score_bruto") or 0.0)
        cal_media = ((cal1 * n1) + (cal2 * n2)) / nt
        diversidad = _diversidad_entre_textos([str(t) for t in (textos_r1 + textos_r2)])
        bruto = cal_media * (0.65 + 0.35 * (diversidad / 100.0))
        penal = min(35.0, (criticos / max(1, nt)) * 40.0)
        fiable = max(0.0, (bruto * (0.5 + 0.5 * (pass_k / 100.0))) - penal)
        combinado["calidad_estructural"] = round(cal_media, 2)
        combinado["diversidad_pct"] = round(diversidad, 2)
    else:
        bruto = ((float(r1.get("score_bruto") or 0.0) * n1) + (float(r2.get("score_bruto") or 0.0) * n2)) / nt
        penal = min(35.0, (criticos / max(1, nt * casos_por_seed)) * 50.0)
        fiable = max(0.0, (bruto * (0.5 + 0.5 * (pass_k / 100.0))) - penal)

    combinado.pop("_textos_muestra", None)
    combinado.update(
        {
            "temperatura": float(r1.get("temperatura", r2.get("temperatura", 0.0))),
            "score_bruto": round(bruto, 2),
            "estabilidad_pass_k": round(pass_k, 2),
            "score_fiable": round(fiable, 2),
            "fallos_criticos": criticos,
            "n_seeds": nt,
            "podada_en_ronda_1": False,
        }
    )
    return combinado


def buscar_optimo_direccional_temperatura(
    *,
    escala: tuple[float, ...],
    t_prior: float,
    evaluar_fn: EvaluarSeedsFn,
    seeds: list[int],
    umbral_colapso: float = 40.0,
    umbral_caida_acantilado: float = 15.0,
    umbral_mejora_min: float = 1.0,
    preferir_menor_en_empate: bool = True,
    progreso_cb: Optional[Callable[[str], None]] = None,
    etiqueta: str = "Técnica",
    cancel_fn: Optional[Callable[[], bool]] = None,
) -> dict[str, Any]:
    """Busqueda unimodal direccional desde `t_prior` con Successive Halving y poda por acantilado."""
    ordenada = tuple(sorted({round(float(t), 2) for t in escala}))
    if not ordenada:
        raise ValueError("La escala de temperaturas no puede estar vacia.")
    semillas = list(seeds) if seeds else [501, 602]
    cache_pts: dict[float, dict[str, Any]] = {}
    orden_eval: list[float] = []
    podadas: dict[float, str] = {}
    evals_semilla = 0

    def _emitir(msg: str) -> None:
        if progreso_cb is not None:
            progreso_cb(msg)

    def _registrar_poda(temps_podadas: list[float], motivo: str) -> None:
        nuevas = [t for t in temps_podadas if t not in podadas and t not in cache_pts]
        for t in nuevas:
            podadas[t] = motivo
        if nuevas:
            lista_t = ", ".join(f"T={t:.1f}" for t in nuevas)
            _emitir(f"CAM {etiqueta} · poda temprana ({lista_t}): {motivo}")

    def _evaluar_multifidelidad(t: float) -> dict[str, Any]:
        nonlocal evals_semilla
        if t in cache_pts:
            return cache_pts[t]
        orden_eval.append(t)
        # Ronda 1: filtro canario de 1 semilla
        _emitir(f"CAM {etiqueta} · probando T={t:.1f} (semilla canario 1/{len(semillas)})...")
        r1 = evaluar_fn(t, [semillas[0]])
        evals_semilla += 1
        sc1 = float(r1.get("score_fiable") or 0.0)
        crit1 = int(r1.get("fallos_criticos") or 0)
        if len(semillas) == 1 or sc1 < umbral_colapso or crit1 >= 2 or (cancel_fn and cancel_fn()):
            pt = dict(r1)
            pt["podada_en_ronda_1"] = len(semillas) > 1
            cache_pts[t] = pt
            motivo_c = "colapso/críticos en canario" if len(semillas) > 1 else "evaluada"
            _emitir(f"CAM {etiqueta} · T={t:.1f} → {sc1:.1f}% ({motivo_c})")
            return pt
        # Ronda 2: confirmacion con el resto de semillas
        _emitir(
            f"CAM {etiqueta} · T={t:.1f} superó canario ({sc1:.1f}%), confirmando con {len(semillas) - 1} semilla(s)..."
        )
        r2 = evaluar_fn(t, semillas[1:])
        evals_semilla += len(semillas[1:])
        pt = _combinar_resultados_rondas(r1, r2)
        cache_pts[t] = pt
        _emitir(
            f"CAM {etiqueta} · T={t:.1f} confirmada → fiable={pt['score_fiable']:.1f}% "
            f"(pass^k={pt['estabilidad_pass_k']:.0f}%)"
        )
        return pt

    def _es_colapso(pt: dict[str, Any]) -> bool:
        return bool(pt.get("podada_en_ronda_1")) or float(pt.get("score_fiable") or 0.0) < umbral_colapso

    idx_base = min(range(len(ordenada)), key=lambda i: abs(ordenada[i] - float(t_prior)))
    pt_base = _evaluar_multifidelidad(ordenada[idx_base])
    mejor_sc = float(pt_base.get("score_fiable") or 0.0)

    if _es_colapso(pt_base):
        # Si el prior ya colapsa, podar todo T > t_prior y descender hasta encontrar zona estable
        _registrar_poda(
            [ordenada[j] for j in range(idx_base + 1, len(ordenada))],
            f"podada por colapso en T={ordenada[idx_base]:.1f}",
        )
        estable_encontrada = False
        for j in range(idx_base - 1, -1, -1):
            if cancel_fn and cancel_fn():
                break
            pt_j = _evaluar_multifidelidad(ordenada[j])
            sc_j = float(pt_j.get("score_fiable") or 0.0)
            if sc_j > mejor_sc:
                mejor_sc = sc_j
            if not _es_colapso(pt_j):
                if estable_encontrada and sc_j < (mejor_sc - umbral_mejora_min):
                    _registrar_poda(
                        [ordenada[k] for k in range(j - 1, -1, -1)],
                        f"podada tras techo estable en T={ordenada[j + 1]:.1f}",
                    )
                    break
                estable_encontrada = True
    else:
        # Prior sano: explorar +1 arriba y -1 abajo, siguiendo solo la rama prometedora
        sc_arriba: Optional[float] = None
        if idx_base + 1 < len(ordenada) and not (cancel_fn and cancel_fn()):
            pt_up = _evaluar_multifidelidad(ordenada[idx_base + 1])
            sc_arriba = float(pt_up.get("score_fiable") or 0.0)
            mejor_sc = max(mejor_sc, sc_arriba)
            if _es_colapso(pt_up) or (mejor_sc - sc_arriba) >= umbral_caida_acantilado:
                _registrar_poda(
                    [ordenada[j] for j in range(idx_base + 2, len(ordenada))],
                    f"podada por acantilado en T={ordenada[idx_base + 1]:.1f}",
                )
            else:
                # Seguir subiendo (+2, +3...) mientras no caiga ni colapse
                for j in range(idx_base + 2, len(ordenada)):
                    if cancel_fn and cancel_fn():
                        break
                    pt_j = _evaluar_multifidelidad(ordenada[j])
                    sc_j = float(pt_j.get("score_fiable") or 0.0)
                    if _es_colapso(pt_j) or (mejor_sc - sc_j) >= umbral_caida_acantilado:
                        _registrar_poda(
                            [ordenada[k] for k in range(j + 1, len(ordenada))],
                            f"podada por acantilado en T={ordenada[j]:.1f}",
                        )
                        break
                    mejor_sc = max(mejor_sc, sc_j)

        if idx_base - 1 >= 0 and not (cancel_fn and cancel_fn()):
            pt_dn = _evaluar_multifidelidad(ordenada[idx_base - 1])
            sc_dn = float(pt_dn.get("score_fiable") or 0.0)
            sc_base = float(pt_base.get("score_fiable") or 0.0)
            mejor_sc = max(mejor_sc, sc_dn)
            continuar_abajo = (
                sc_dn >= (sc_base - umbral_mejora_min)
                if preferir_menor_en_empate
                else sc_dn >= (sc_base + umbral_mejora_min)
            )
            if continuar_abajo:
                for j in range(idx_base - 2, -1, -1):
                    if cancel_fn and cancel_fn():
                        break
                    pt_j = _evaluar_multifidelidad(ordenada[j])
                    sc_j = float(pt_j.get("score_fiable") or 0.0)
                    if sc_j < (mejor_sc - umbral_mejora_min):
                        _registrar_poda(
                            [ordenada[k] for k in range(j - 1, -1, -1)],
                            f"podada al empeorar por debajo de T={ordenada[j]:.1f}",
                        )
                        break
                    mejor_sc = max(mejor_sc, sc_j)
            else:
                _registrar_poda(
                    [ordenada[j] for j in range(idx_base - 2, -1, -1)],
                    f"podada sin mejora al bajar en T={ordenada[idx_base - 1]:.1f}",
                )

    puntos = [
        {k: v for k, v in cache_pts[t].items() if not str(k).startswith("_")}
        for t in sorted(cache_pts.keys())
    ]
    # Nunca elegir un punto podado en ronda canario si existe al menos un punto confirmado
    confirmados = [p for p in puntos if not p.get("podada_en_ronda_1")]
    candidatos_ganador = confirmados if confirmados else puntos
    mejor = max(
        candidatos_ganador,
        key=lambda p: (
            float(p.get("score_fiable") or 0.0),
            -float(p.get("temperatura") or 0.0) if preferir_menor_en_empate else float(p.get("temperatura") or 0.0),
        ),
    )
    scores_all = [float(p.get("score_fiable") or 0.0) for p in puntos]
    rango_scores = (max(scores_all) - min(scores_all)) if len(scores_all) >= 2 else 0.0
    diferencia_demostrada = bool(confirmados) and (rango_scores > 2.0 or bool(podadas))
    max_evals = len(ordenada) * len(semillas)
    ahorro_pct = round(max(0.0, (1.0 - (evals_semilla / max(1, max_evals))) * 100.0), 1)
    return {
        "curva": {
            f"{t:.1f}": {k: v for k, v in cache_pts[t].items() if not str(k).startswith("_")}
            for t in sorted(cache_pts.keys())
        },
        "puntos": puntos,
        "confirmados": confirmados,
        "mejor": mejor,
        "diferencia_demostrada": diferencia_demostrada,
        "evaluadas": orden_eval,
        "podadas": {f"{t:.1f}": mot for t, mot in sorted(podadas.items())},
        "evals_semilla": evals_semilla,
        "max_evals_rejilla": max_evals,
        "ahorro_llamadas_pct": ahorro_pct,
    }


def _tokens_contenido(texto: str) -> list[str]:
    return [w for w in re.findall(r"[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]{3,}", (texto or "").lower())]


def _ratio_repeticion_3gramas(tokens: list[str]) -> float:
    if len(tokens) < 6:
        return 0.0
    tri = [tuple(tokens[i : i + 3]) for i in range(len(tokens) - 2)]
    unicos = len(set(tri))
    return max(0.0, 1.0 - (unicos / max(1, len(tri))))


def _diversidad_entre_textos(textos: list[str]) -> float:
    """Devuelve diversidad lexica [0..100] comparando pares de salidas (distancia Jaccard)."""
    if len(textos) < 2:
        return 75.0
    sets = [set(_tokens_contenido(t)) for t in textos]
    dists: list[float] = []
    for i in range(len(sets)):
        for j in range(i + 1, len(sets)):
            union = sets[i] | sets[j]
            if not union:
                dists.append(0.0)
            else:
                dists.append(1.0 - (len(sets[i] & sets[j]) / len(union)))
    media = sum(dists) / max(1, len(dists))
    # 0.0 (clon identico) -> 20 pts; >= 0.45 (variedad sana) -> 100 pts
    return round(min(100.0, 20.0 + (media / 0.45) * 80.0), 1)


def evaluar_sonda_creativa_cam(
    invocar: InvocarChatCreativoFn,
    temperatura: float,
    seeds: list[int],
    *,
    tema_seed: int | None = None,
) -> dict[str, Any]:
    """Evalua creatividad controlada: calidad estructural (coherencia/restricciones) x diversidad."""
    textos: list[str] = []
    calidades: list[float] = []
    ok_n = 0
    criticos = 0
    seed_tema_fija = int(tema_seed if tema_seed is not None else (seeds[0] if seeds else 501))
    rng_tema = random.Random(seed_tema_fija + 73)
    obj = rng_tema.choice(_OBJETOS_CREATIVOS)
    esc = rng_tema.choice(_ESCENARIOS_CREATIVOS)
    prohib = rng_tema.choice(_PALABRAS_PROHIBIDAS)
    matices = ("tono melancólico", "tono irónico y ágil", "tono periodístico cercano")
    for s in seeds:
        rng = random.Random(int(s) + 73)
        matiz = matices[int(s) % len(matices)]
        msgs = [
            {
                "role": "system",
                "content": (
                    "Escribe un microrrelato original de 2 a 4 frases en español claro. "
                    f"Debe incluir '{obj}' y '{esc}', y NO usar la palabra '{prohib}'. "
                    "Devuelve solo el texto del relato, sin encabezados ni listas."
                ),
            },
            {"role": "user", "content": f"Redacta una variante nueva con {matiz} (semilla narrativa {rng.randint(10, 99)})."},
        ]
        salida = re.sub(r"<think>.*?</think>", "", str(invocar(msgs, temperatura, 120) or ""), flags=re.DOTALL | re.IGNORECASE).strip()
        textos.append(salida)
        toks = _tokens_contenido(salida)
        palabras = len(salida.split())
        rep_ratio = _ratio_repeticion_3gramas(toks)
        low = salida.lower()
        tiene_obj = obj.split()[0].lower() in low
        tiene_esc = esc.split()[-1].lower() in low
        viola_prohib = prohib.lower() in low
        bucle_deg = rep_ratio > 0.30 or palabras < 15 or palabras > 140
        cal = 0.0
        if palabras >= 15:
            cal += 30.0
        if tiene_obj:
            cal += 25.0
        if tiene_esc:
            cal += 25.0
        if not viola_prohib:
            cal += 20.0
        if rep_ratio > 0.30:
            cal = max(0.0, cal - 45.0)
        elif palabras > 140:
            cal = max(0.0, cal - 20.0)
        es_crit = bucle_deg or viola_prohib or cal < 50.0
        if es_crit:
            criticos += 1
        elif cal >= 75.0:
            ok_n += 1
        calidades.append(cal)

    cal_media = sum(calidades) / max(1, len(calidades))
    diversidad = _diversidad_entre_textos(textos)
    # Coherencia manda: si calidad es 0, score es 0; diversidad modula entre 0.65 y 1.00
    score_bruto = round(cal_media * (0.65 + 0.35 * (diversidad / 100.0)), 2)
    pass_k = round((ok_n / max(1, len(seeds))) * 100.0, 2)
    penal = min(35.0, (criticos / max(1, len(seeds))) * 40.0)
    fiable = round(max(0.0, (score_bruto * (0.5 + 0.5 * (pass_k / 100.0))) - penal), 2)
    return {
        "temperatura": float(temperatura),
        "score_bruto": score_bruto,
        "calidad_estructural": round(cal_media, 2),
        "diversidad_pct": diversidad,
        "estabilidad_pass_k": pass_k,
        "score_fiable": fiable,
        "fallos_criticos": criticos,
        "n_seeds": len(seeds),
        "casos_por_seed": 1,
        "_textos_muestra": textos,
    }
