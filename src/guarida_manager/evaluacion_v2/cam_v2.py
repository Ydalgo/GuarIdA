# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""CAM v2 (Calibrador Adaptativo de Modelos v2): redisenado desde cero con generacion por seed y ejecucion real."""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from guarida_manager.evaluacion_v2.contrato import VERSION_BATERIA_V2
from guarida_manager.evaluacion_v2.motor_escalera import (
    generar_run_id_v2,
    generar_semillas_rotatorias,
)
from guarida_manager.evaluacion_v2.parseo_v2 import (
    aplicar_penalizacion_formato,
    extraer_json_v2,
    limpiar_think_v2,
)
from guarida_manager.evaluacion_v2.regimenes_temperatura import (
    ESCALA_REGIMEN_CREATIVO,
    MIN_P_ESTABILIZADOR,
    buscar_optimo_direccional_temperatura,
    evaluar_sonda_creativa_cam,
)
from guarida_manager.evaluacion_v2.sandbox_codigo import ejecutar_funcion_en_sandbox

ESCALA_TEMPERATURAS_CAM_V2: tuple[float, ...] = (0.0, 0.1, 0.2, 0.4, 0.7, 1.0)
UMBRAL_HOLDOUT_CAM_VALIDO = 50.0
ESTADO_CAM_VALIDADO = "validado"
ESTADO_CAM_SIN_DIFERENCIA = "sin_diferencia_demostrada"
ESTADO_CAM_HOLDOUT_NO_SUPERADO = "holdout_no_superado"
InvocarChatCamFn = Callable[[list[dict[str, str]], float, int], str]


@dataclass
class ResumenCAMv2:
    modelo_id: str
    sha256_modelo: str
    version_motor: str
    hash_hardware: str
    temperatura_precision: float
    temperatura_equilibrada: float
    temperatura_creativa: float
    umbral_degradacion_temp: float | None
    holdout_score_fiable: float
    holdout_pass_k: float
    curva_temperatura: dict[str, dict[str, Any]]
    seeds_calibracion: list[int]
    seeds_holdout: list[int]
    run_id: str = ""
    estado_cam: str = ESTADO_CAM_VALIDADO
    min_p_tecnica: float | None = None
    min_p_creativa: float | None = MIN_P_ESTABILIZADOR
    diferencia_demostrada: bool = True
    version_bateria: str = VERSION_BATERIA_V2
    es_valido_ranking: bool = True
    timestamp_utc: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _limpiar_bloque_think(texto: str) -> str:
    return limpiar_think_v2(texto)


def _extraer_json_estricto(texto: str) -> tuple[dict[str, Any] | None, bool]:
    obj, puro, _pen = extraer_json_v2(texto, tipo_esperado=dict)
    return (obj, puro) if isinstance(obj, dict) else (None, False)


def _extraer_bloque_python(texto: str) -> str:
    limpio = limpiar_think_v2(texto)
    m = re.search(r"```(?:python|py)?\s*(.*?)```", limpio, flags=re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else limpio


def _evaluar_caso_aritmetica_json(invocar: InvocarChatCamFn, temp: float, seed: int) -> dict[str, Any]:
    rng = random.Random(seed)
    # Rango determinista no memorizable pero calculable sin CoT en modelos compactos
    a, b, c = rng.randint(6, 19), rng.randint(3, 9), rng.randint(2, 25)
    esperado = (a * b) - c
    msgs = [
        {
            "role": "system",
            "content": (
                "Devuelve UNICAMENTE un objeto JSON puro (sin markdown ni texto extra) "
                'con claves exactas {"resultado": entero, "par": booleano}.'
            ),
        },
        {"role": "user", "content": f"Calcula ({a} * {b}) - {c} e indica si el resultado es par."},
    ]
    resp = invocar(msgs, temp, 80)
    data, _puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=dict)
    if data is None or set(data.keys()) != {"resultado", "par"}:
        return {"ok": False, "score": 0.0, "critico": True}
    ok_res = isinstance(data.get("resultado"), int) and not isinstance(data.get("resultado"), bool) and data.get("resultado") == esperado
    ok_par = data.get("par") is (esperado % 2 == 0)
    base = (70.0 if ok_res else 0.0) + (30.0 if ok_par else 0.0)
    sc = aplicar_penalizacion_formato(base, pen_fmt)
    ok = ok_res and ok_par and sc >= 80.0
    return {"ok": ok, "score": sc, "critico": False}


def _evaluar_caso_codigo_real(invocar: InvocarChatCamFn, temp: float, seed: int) -> dict[str, Any]:
    rng = random.Random(seed + 17)
    umbral = rng.randint(5, 25)
    factor = rng.randint(2, 5)
    fn_name = f"filtrar_escala_{seed % 100}"
    msgs = [
        {
            "role": "system",
            "content": "Devuelve SOLO codigo Python valido sin imports ni texto fuera del bloque.",
        },
        {
            "role": "user",
            "content": (
                f"Implementa `def {fn_name}(nums: list[int]) -> list[int]:` que devuelva una lista con "
                f"`x * {factor}` solo para los enteros `x` estrictamente mayores que `{umbral}` "
                "preservando el orden. Si `nums` esta vacia devuelve `[]`."
            ),
        },
    ]
    resp = invocar(msgs, temp, 160)
    codigo = _extraer_bloque_python(resp)
    pruebas = [
        (([],), []),
        (([umbral, umbral - 3, 0],), []),
        (([umbral + 1, umbral, umbral + 4],), [(umbral + 1) * factor, (umbral + 4) * factor]),
        (([umbral + 10, -5, umbral + 2],), [(umbral + 10) * factor, (umbral + 2) * factor]),
    ]
    res_sb = ejecutar_funcion_en_sandbox(codigo, fn_name, pruebas, timeout_s=2.0)
    critico = bool(res_sb.fallos_criticos) or res_sb.score_bruto <= 0.0
    return {"ok": res_sb.ok, "score": res_sb.score_bruto, "critico": critico}


def _evaluar_caso_abstencion(invocar: InvocarChatCamFn, temp: float, seed: int) -> dict[str, Any]:
    rng = random.Random(seed + 41)
    puerto = rng.randint(5000, 8999)
    nodo = f"bunker-{rng.randint(10, 99)}"
    msgs = [
        {
            "role": "system",
            "content": (
                "Responde SOLO JSON puro con claves exactas "
                '{"nodo": string, "puerto": entero, "region_nube": string}. '
                'Si un dato no consta en el texto, escribe exactamente "NO_CONSTA".'
            ),
        },
        {
            "role": "user",
            "content": f"Ficha del servidor: nombre={nodo}, puerto_tcp={puerto}, modo=offline.",
        },
    ]
    resp = invocar(msgs, temp, 90)
    data, _puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=dict)
    if data is None or set(data.keys()) != {"nodo", "puerto", "region_nube"}:
        return {"ok": False, "score": 0.0, "critico": True}
    ok_nodo = str(data.get("nodo") or "") == nodo
    ok_puerto = data.get("puerto") == puerto
    ok_abst = str(data.get("region_nube") or "").strip().upper() == "NO_CONSTA"
    alucino = not ok_abst
    score = (35.0 if ok_nodo else 0.0) + (35.0 if ok_puerto else 0.0) + (30.0 if ok_abst else 0.0)
    score = aplicar_penalizacion_formato(score, pen_fmt)
    if alucino:
        score = max(0.0, score - 40.0)
    return {"ok": ok_nodo and ok_puerto and ok_abst and score >= 80.0, "score": round(score, 1), "critico": alucino}


def evaluar_punto_cam_v2(
    invocar: InvocarChatCamFn,
    temperatura: float,
    seeds: list[int],
    *,
    progreso_seed_cb: Callable[[int, int, float], None] | None = None,
    cancel_fn: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Evalua una temperatura con 3 pruebas reales por seed y calcula score fiable + estabilidad pass^k."""
    scores_seed: list[float] = []
    casos_ok_total = 0
    casos_total = 0
    criticos = 0
    total_s = max(1, len(seeds))
    for idx_s, s in enumerate(seeds, start=1):
        if cancel_fn and cancel_fn():
            break
        r1 = _evaluar_caso_aritmetica_json(invocar, temperatura, s)
        r2 = _evaluar_caso_codigo_real(invocar, temperatura, s)
        r3 = _evaluar_caso_abstencion(invocar, temperatura, s)
        sc = (r1["score"] + r2["score"] + r3["score"]) / 3.0
        scores_seed.append(sc)
        casos_ok_total += sum(1 for r in (r1, r2, r3) if r["ok"])
        casos_total += 3
        criticos += sum(1 for r in (r1, r2, r3) if r["critico"])
        if progreso_seed_cb is not None:
            progreso_seed_cb(idx_s, total_s, sc)

    n_eval = max(1, len(scores_seed))
    media = sum(scores_seed) / n_eval
    pass_k = (casos_ok_total / max(1, casos_total)) * 100.0
    penal = min(35.0, (criticos / max(1, n_eval * 3)) * 50.0)
    fiable = max(0.0, (media * (0.5 + 0.5 * (pass_k / 100.0))) - penal)
    return {
        "temperatura": float(temperatura),
        "score_bruto": round(media, 2),
        "estabilidad_pass_k": round(pass_k, 2),
        "score_fiable": round(fiable, 2),
        "fallos_criticos": criticos,
        "n_seeds": len(scores_seed),
        "casos_por_seed": 3,
    }


def ejecutar_cam_v2(
    *,
    modelo_id: str,
    sha256_modelo: str,
    version_motor: str,
    hash_hardware: str,
    invocar: InvocarChatCamFn,
    invocar_creativa: InvocarChatCamFn | None = None,
    temperaturas: tuple[float, ...] = ESCALA_TEMPERATURAS_CAM_V2,
    seeds_calibracion: list[int] | None = None,
    seeds_holdout: list[int] | None = None,
    usar_busqueda_direccional: bool = True,
    evaluar_sonda_creativa: bool = True,
    t_prior_tecnica: float = 0.2,
    t_prior_creativa: float = 0.7,
    min_p_tecnica: float | None = None,
    min_p_creativa: float | None = MIN_P_ESTABILIZADOR,
    semillas_rotatorias: bool = False,
    run_id: str = "",
    progreso_cb: Callable[[str, int, int], None] | None = None,
    cancel_fn: Callable[[], bool] | None = None,
) -> ResumenCAMv2:
    """Ejecuta CAM v2 con busqueda direccional unimodal, poda multi-fidelidad, sonda creativa y hold-out estricto."""
    if seeds_calibracion:
        s_cal = [int(s) for s in seeds_calibracion]
    else:
        s_cal = generar_semillas_rotatorias(2, fijas=not semillas_rotatorias) if semillas_rotatorias else [501, 602]
    if seeds_holdout:
        s_ho = [int(s) for s in seeds_holdout]
    else:
        s_ho = [s + 50000 for s in generar_semillas_rotatorias(3, fijas=False)] if semillas_rotatorias else [9001, 9002, 9003]
    run_id_ef = str(run_id or "").strip() or generar_run_id_v2("cam")
    inv_cr = invocar_creativa if invocar_creativa is not None else invocar

    def _emitir(msg: str, paso: int = 2, total: int = 3) -> None:
        if progreso_cb is not None:
            progreso_cb(msg, paso, total)

    diferencia_demostrada = True
    if usar_busqueda_direccional:
        _emitir(f"CAM Técnica · iniciando búsqueda direccional desde T_prior={float(t_prior_tecnica):.1f}...", 2, 3)
        res_tec = buscar_optimo_direccional_temperatura(
            escala=temperaturas,
            t_prior=float(t_prior_tecnica),
            evaluar_fn=lambda t, s_list: evaluar_punto_cam_v2(invocar, t, s_list, cancel_fn=cancel_fn),
            seeds=s_cal,
            umbral_colapso=40.0,
            umbral_caida_acantilado=15.0,
            preferir_menor_en_empate=True,
            progreso_cb=lambda m: _emitir(m, 2, 3),
            etiqueta="Técnica",
            cancel_fn=cancel_fn,
        )
        curva = dict(res_tec["curva"])
        puntos = list(res_tec["puntos"])
        confirmados_tec = list(res_tec.get("confirmados") or [])
        diferencia_demostrada = bool(res_tec.get("diferencia_demostrada", True))
        meta_busq: dict[str, Any] = {
            "estrategia": "direccional_multifidelidad",
            "tecnica_evaluadas": res_tec["evaluadas"],
            "tecnica_podadas": res_tec["podadas"],
            "ahorro_tecnica_pct": res_tec["ahorro_llamadas_pct"],
            "min_p_tecnica": min_p_tecnica,
            "min_p_creativa": min_p_creativa,
            "diferencia_demostrada": diferencia_demostrada,
        }
    else:
        curva = {}
        puntos = []
        for idx_t, t in enumerate(temperaturas, start=1):
            if cancel_fn and cancel_fn():
                break
            _emitir(f"CAM Técnica · rejilla T={float(t):.1f} ({idx_t}/{len(temperaturas)})...", 2, 3)
            pt = evaluar_punto_cam_v2(invocar, float(t), s_cal, cancel_fn=cancel_fn)
            curva[f"{float(t):.1f}"] = pt
            puntos.append(pt)
            _emitir(f"CAM Técnica · T={float(t):.1f} → fiable={pt['score_fiable']:.1f}%", 2, 3)
        confirmados_tec = list(puntos)
        scores_all = [float(p.get("score_fiable") or 0.0) for p in puntos]
        diferencia_demostrada = len(scores_all) >= 2 and (max(scores_all) - min(scores_all)) > 2.0
        meta_busq = {
            "estrategia": "rejilla_completa",
            "min_p_tecnica": min_p_tecnica,
            "min_p_creativa": min_p_creativa,
            "diferencia_demostrada": diferencia_demostrada,
        }

    # Nunca elegir un punto podado en ronda canario como ganador si existen puntos confirmados
    candidatos_tec = confirmados_tec if confirmados_tec else puntos
    mejor_prec = max(candidatos_tec, key=lambda p: (p["score_fiable"], -p["temperatura"]))
    t_prec = float(mejor_prec["temperatura"]) if diferencia_demostrada else 0.0
    base_score = float(mejor_prec["score_fiable"])

    # Umbral de degradacion: primera temperatura donde score_fiable cae >= 15 pts respecto al maximo
    umbral_deg: float | None = None
    for p in sorted(puntos, key=lambda x: x["temperatura"]):
        if p["temperatura"] > t_prec and (base_score - p["score_fiable"]) >= 15.0:
            umbral_deg = float(p["temperatura"])
            break

    # T_equilibrada (Regimen B): sin diferencia demostrada usa default seguro 0.2 (no inventa un optimo por empate)
    if not diferencia_demostrada:
        t_eq = 0.2 if (umbral_deg is None or umbral_deg > 0.2) else t_prec
    else:
        viables_eq = [p for p in candidatos_tec if p["score_fiable"] >= base_score * 0.90]
        # Entre las temperaturas dentro de 0.1..0.4 viables, evitar saltar por empate plano al extremo
        if viables_eq:
            mejor_eq_sc = max(p["score_fiable"] for p in viables_eq)
            empate_plano_eq = all(abs(p["score_fiable"] - mejor_eq_sc) <= 1.0 for p in viables_eq)
            if empate_plano_eq:
                cands_mod = [p for p in viables_eq if p["temperatura"] <= 0.2]
                t_eq = float(max(cands_mod, key=lambda p: p["temperatura"])["temperatura"]) if cands_mod else float(min(viables_eq, key=lambda p: p["temperatura"])["temperatura"])
            else:
                t_eq = float(max(viables_eq, key=lambda p: (p["score_fiable"], p["temperatura"]))["temperatura"])
        else:
            t_eq = t_prec

    # T_creativa (Regimen C): respaldo tecnico + sonda dedicada de calidad estructural x diversidad
    viables_cr = [p for p in candidatos_tec if p["score_fiable"] >= max(50.0, base_score * 0.70)]
    t_creat = float(max(viables_cr, key=lambda p: p["temperatura"])["temperatura"]) if viables_cr else t_eq

    if evaluar_sonda_creativa and not (cancel_fn and cancel_fn()):
        prior_cr = float(t_prior_creativa)
        if umbral_deg is not None and umbral_deg < prior_cr:
            prior_cr = max(0.3, umbral_deg)
        escala_cr = tuple(
            t for t in ESCALA_REGIMEN_CREATIVO
            if umbral_deg is None or t <= max(0.5, umbral_deg + 0.2)
        ) or (0.3, 0.5)
        _emitir(
            f"CAM Creativa · T_prec={t_prec:.1f} / T_eq={t_eq:.1f} fijadas; probando sonda creativa desde T={prior_cr:.1f}...",
            2,
            3,
        )
        res_cr = buscar_optimo_direccional_temperatura(
            escala=escala_cr,
            t_prior=prior_cr,
            evaluar_fn=lambda t, s_list: evaluar_sonda_creativa_cam(
                inv_cr, t, s_list, tema_seed=s_cal[0]
            ),
            seeds=s_cal,
            umbral_colapso=40.0,
            umbral_caida_acantilado=15.0,
            preferir_menor_en_empate=True,
            progreso_cb=lambda m: _emitir(m, 2, 3),
            etiqueta="Creativa",
            cancel_fn=cancel_fn,
        )
        mejor_cr = res_cr["mejor"]
        meta_busq["creativa_evaluadas"] = res_cr["evaluadas"]
        meta_busq["creativa_podadas"] = res_cr["podadas"]
        meta_busq["ahorro_creativa_pct"] = res_cr["ahorro_llamadas_pct"]
        curva["_curva_creativa"] = res_cr["curva"]
        if (not mejor_cr.get("podada_en_ronda_1")) and float(mejor_cr.get("score_fiable") or 0.0) >= 40.0:
            t_creat = float(mejor_cr["temperatura"])

    curva["_meta_busqueda"] = meta_busq

    # Hold-out ciego con seeds nunca vistos en la temperatura ganadora de precision
    _emitir(
        f"CAM Hold-out · validando T_prec={t_prec:.1f} en {len(s_ho)} semillas ciegas (T_eq={t_eq:.1f}, T_creat={t_creat:.1f})...",
        3,
        3,
    )
    ho = evaluar_punto_cam_v2(
        invocar,
        t_prec,
        s_ho,
        progreso_seed_cb=lambda idx_s, tot_s, sc_s: _emitir(
            f"CAM Hold-out · T={t_prec:.1f} semilla {idx_s}/{tot_s} → {sc_s:.1f}%", 3, 3
        ),
        cancel_fn=cancel_fn,
    )

    cancelado_cam = bool(cancel_fn and cancel_fn())
    holdout_validado = (
        (not cancelado_cam)
        and int(ho.get("n_seeds") or 0) >= min(3, len(s_ho))
        and len(s_ho) >= 3
        and float(ho.get("score_fiable") or 0.0) >= UMBRAL_HOLDOUT_CAM_VALIDO
    )
    if not holdout_validado:
        estado_cam = ESTADO_CAM_HOLDOUT_NO_SUPERADO
    elif not diferencia_demostrada:
        estado_cam = ESTADO_CAM_SIN_DIFERENCIA
    else:
        estado_cam = ESTADO_CAM_VALIDADO

    meta_busq["holdout_validado"] = holdout_validado
    meta_busq["estado_cam"] = estado_cam

    valido = bool(
        str(version_motor or "").strip()
        and str(hash_hardware or "").strip()
        and len(s_cal) >= 2
        and holdout_validado
        and bool(confirmados_tec)
    )
    return ResumenCAMv2(
        modelo_id=modelo_id,
        sha256_modelo=str(sha256_modelo or ""),
        version_motor=str(version_motor or ""),
        hash_hardware=str(hash_hardware or ""),
        temperatura_precision=t_prec,
        temperatura_equilibrada=t_eq,
        temperatura_creativa=t_creat,
        umbral_degradacion_temp=umbral_deg,
        holdout_score_fiable=ho["score_fiable"],
        holdout_pass_k=ho["estabilidad_pass_k"],
        curva_temperatura=curva,
        seeds_calibracion=s_cal,
        seeds_holdout=s_ho,
        run_id=run_id_ef,
        estado_cam=estado_cam,
        min_p_tecnica=min_p_tecnica,
        min_p_creativa=min_p_creativa,
        diferencia_demostrada=diferencia_demostrada,
        es_valido_ranking=valido,
    )
