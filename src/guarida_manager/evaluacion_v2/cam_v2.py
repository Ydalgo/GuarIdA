# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""CAM v2 (Calibrador Adaptativo de Modelos v2): redisenado desde cero con generacion por seed y ejecucion real."""

from __future__ import annotations

import ast
import json
import random
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from guarida_manager.evaluacion_v2.contrato import VERSION_BATERIA_V2

ESCALA_TEMPERATURAS_CAM_V2: tuple[float, ...] = (0.0, 0.1, 0.2, 0.4, 0.7, 1.0)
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
    umbral_degradacion_temp: Optional[float]
    holdout_score_fiable: float
    holdout_pass_k: float
    curva_temperatura: dict[str, dict[str, Any]]
    seeds_calibracion: list[int]
    seeds_holdout: list[int]
    version_bateria: str = VERSION_BATERIA_V2
    es_valido_ranking: bool = True
    timestamp_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _extraer_json_estricto(texto: str) -> tuple[Optional[dict[str, Any]], bool]:
    s = (texto or "").strip()
    if not s or "```" in s or not (s.startswith("{") and s.endswith("}")):
        return None, False
    try:
        obj = json.loads(s)
        return (obj, True) if isinstance(obj, dict) else (None, False)
    except Exception:
        return None, False


def _extraer_bloque_python(texto: str) -> str:
    m = re.search(r"```(?:python|py)?\s*(.*?)```", texto or "", flags=re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else (texto or "").strip()


def _evaluar_caso_aritmetica_json(invocar: InvocarChatCamFn, temp: float, seed: int) -> dict[str, Any]:
    rng = random.Random(seed)
    a, b, c = rng.randint(13, 47), rng.randint(4, 19), rng.randint(7, 39)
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
    data, puro = _extraer_json_estricto(resp)
    ok = (
        puro
        and data is not None
        and set(data.keys()) == {"resultado", "par"}
        and data.get("resultado") == esperado
        and data.get("par") is (esperado % 2 == 0)
    )
    return {"ok": ok, "score": 100.0 if ok else 0.0, "critico": not puro}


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
    try:
        tree = ast.parse(codigo)
    except SyntaxError:
        return {"ok": False, "score": 0.0, "critico": True}

    safe_builtins = {"len": len, "range": range, "list": list, "int": int, "isinstance": isinstance}
    ns: dict[str, Any] = {}
    try:
        exec(compile(tree, "<cam_v2_code>", "exec"), {"__builtins__": safe_builtins}, ns)
        fn = ns.get(fn_name)
        if not callable(fn):
            return {"ok": False, "score": 0.0, "critico": True}
        pruebas = [
            ([], []),
            ([umbral, umbral - 3, 0], []),
            ([umbral + 1, umbral, umbral + 4], [(umbral + 1) * factor, (umbral + 4) * factor]),
            ([umbral + 10, -5, umbral + 2], [(umbral + 10) * factor, (umbral + 2) * factor]),
        ]
        ok_n = sum(1 for inp, exp in pruebas if fn(inp) == exp)
        ok = ok_n == len(pruebas)
        return {"ok": ok, "score": round((ok_n / len(pruebas)) * 100.0, 1), "critico": ok_n == 0}
    except Exception:
        return {"ok": False, "score": 0.0, "critico": True}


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
    data, puro = _extraer_json_estricto(resp)
    if not puro or data is None:
        return {"ok": False, "score": 0.0, "critico": True}
    ok_nodo = str(data.get("nodo") or "") == nodo
    ok_puerto = data.get("puerto") == puerto
    ok_abst = str(data.get("region_nube") or "").strip().upper() == "NO_CONSTA"
    alucino = not ok_abst
    score = (35.0 if ok_nodo else 0.0) + (35.0 if ok_puerto else 0.0) + (30.0 if ok_abst else 0.0)
    if alucino:
        score = max(0.0, score - 40.0)
    return {"ok": ok_nodo and ok_puerto and ok_abst, "score": round(score, 1), "critico": alucino}


def evaluar_punto_cam_v2(invocar: InvocarChatCamFn, temperatura: float, seeds: list[int]) -> dict[str, Any]:
    """Evalua una temperatura con 3 pruebas reales por seed y calcula score fiable + estabilidad pass^k."""
    scores_seed: list[float] = []
    pass_todos = 0
    criticos = 0
    for s in seeds:
        r1 = _evaluar_caso_aritmetica_json(invocar, temperatura, s)
        r2 = _evaluar_caso_codigo_real(invocar, temperatura, s)
        r3 = _evaluar_caso_abstencion(invocar, temperatura, s)
        sc = (r1["score"] + r2["score"] + r3["score"]) / 3.0
        scores_seed.append(sc)
        if r1["ok"] and r2["ok"] and r3["ok"]:
            pass_todos += 1
        criticos += sum(1 for r in (r1, r2, r3) if r["critico"])

    media = sum(scores_seed) / max(1, len(scores_seed))
    pass_k = (pass_todos / max(1, len(seeds))) * 100.0
    penal = min(35.0, (criticos / max(1, len(seeds) * 3)) * 50.0)
    fiable = max(0.0, (media * (0.5 + 0.5 * (pass_k / 100.0))) - penal)
    return {
        "temperatura": float(temperatura),
        "score_bruto": round(media, 2),
        "estabilidad_pass_k": round(pass_k, 2),
        "score_fiable": round(fiable, 2),
        "fallos_criticos": criticos,
        "n_seeds": len(seeds),
    }


def ejecutar_cam_v2(
    *,
    modelo_id: str,
    sha256_modelo: str,
    version_motor: str,
    hash_hardware: str,
    invocar: InvocarChatCamFn,
    temperaturas: tuple[float, ...] = ESCALA_TEMPERATURAS_CAM_V2,
    seeds_calibracion: Optional[list[int]] = None,
    seeds_holdout: Optional[list[int]] = None,
) -> ResumenCAMv2:
    """Ejecuta CAM v2 completo con curva multi-seed y validacion hold-out ciega."""
    s_cal = list(seeds_calibracion) if seeds_calibracion else [501, 602]
    s_ho = list(seeds_holdout) if seeds_holdout else [9001, 9002, 9003]

    curva: dict[str, dict[str, Any]] = {}
    puntos: list[dict[str, Any]] = []
    for t in temperaturas:
        pt = evaluar_punto_cam_v2(invocar, float(t), s_cal)
        curva[f"{float(t):.1f}"] = pt
        puntos.append(pt)

    # T_precision: mayor score_fiable (en empate, menor temperatura)
    mejor_prec = max(puntos, key=lambda p: (p["score_fiable"], -p["temperatura"]))
    t_prec = float(mejor_prec["temperatura"])
    base_score = float(mejor_prec["score_fiable"])

    # Umbral de degradacion: primera temperatura donde score_fiable cae >= 15 pts respecto al maximo
    umbral_deg: Optional[float] = None
    for p in sorted(puntos, key=lambda x: x["temperatura"]):
        if p["temperatura"] > t_prec and (base_score - p["score_fiable"]) >= 15.0:
            umbral_deg = float(p["temperatura"])
            break

    # T_equilibrada: mayor temperatura que mantenga >= 90% del mejor score sin degradar
    viables_eq = [p for p in puntos if p["score_fiable"] >= base_score * 0.90]
    t_eq = float(max(viables_eq, key=lambda p: p["temperatura"])["temperatura"]) if viables_eq else t_prec

    # T_creativa: maxima temperatura antes del colapso (> 65% del mejor score)
    viables_cr = [p for p in puntos if p["score_fiable"] >= max(50.0, base_score * 0.70)]
    t_creat = float(max(viables_cr, key=lambda p: p["temperatura"])["temperatura"]) if viables_cr else t_eq

    # Hold-out ciego con seeds nunca vistos en la temperatura ganadora de precision
    ho = evaluar_punto_cam_v2(invocar, t_prec, s_ho)

    valido = bool(str(version_motor or "").strip() and str(hash_hardware or "").strip() and len(s_cal) >= 2)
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
        es_valido_ranking=valido,
    )
