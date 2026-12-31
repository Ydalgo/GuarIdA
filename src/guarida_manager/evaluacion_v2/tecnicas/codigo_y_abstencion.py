# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Especialidades v2 (L1->L10): codigo_parches (tests ocultos reales) y abstencion_incertidumbre (balanceada)."""

from __future__ import annotations

import ast
import json
import random
import re
from typing import Any, Callable, Optional

from guarida_manager.evaluacion_v2.contrato import CasoV2, ResultadoCasoV2
from guarida_manager.evaluacion_v2.generador_seed import generar_entidades_seed

_SAFE_BUILTINS = {
    "len": len, "range": range, "sum": sum, "min": min, "max": max, "abs": abs,
    "sorted": sorted, "list": list, "dict": dict, "set": set, "tuple": tuple,
    "int": int, "float": float, "str": str, "bool": bool, "enumerate": enumerate,
    "zip": zip, "any": any, "all": all, "isinstance": isinstance, "ValueError": ValueError,
}


def _extraer_codigo(resp: Any) -> str:
    txt = str(resp or "")
    m = re.search(r"```(?:python|py)?\s*(.*?)```", txt, flags=re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else txt.strip()


def _ejecutar_fn_aislada(codigo: str, fn_name: str, pruebas: list[tuple[tuple[Any, ...], Any]]) -> ResultadoCasoV2:
    if not codigo:
        return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
    try:
        tree = ast.parse(codigo)
    except SyntaxError:
        return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
    # Prohibe imports / exec / eval / open para ejecucion determinista segura
    for nodo in ast.walk(tree):
        if isinstance(nodo, (ast.Import, ast.ImportFrom)):
            return ResultadoCasoV2(
                ok=False, score_bruto=0.0, fallos_criticos=["import_prohibido"], penalizacion_critica=25.0
            )
    ns: dict[str, Any] = {}
    try:
        exec(compile(tree, "<v2_codigo>", "exec"), {"__builtins__": _SAFE_BUILTINS}, ns)
    except Exception:
        return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
    fn = ns.get(fn_name)
    if not callable(fn):
        return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)

    pasadas = 0
    for args, esperado in pruebas:
        try:
            obtenido = fn(*args)
            if obtenido == esperado:
                pasadas += 1
        except (ArithmeticError, LookupError, RuntimeError, TypeError, ValueError):
            continue
    sc = round((pasadas / max(1, len(pruebas))) * 100.0, 1)
    return ResultadoCasoV2(
        ok=(pasadas == len(pruebas)),
        score_bruto=sc,
        traza={"tests_ok": pasadas, "tests_totales": len(pruebas)},
    )


def generar_caso_codigo_parches(nivel: int, seed: int) -> CasoV2:
    """Genera 10 escalones reales de codigo Python (parametrizados por seed) validados con tests ocultos."""
    rng = random.Random(seed)
    suf = seed % 97

    if nivel <= 2:
        k = rng.randint(2, 7)
        umb = rng.randint(3, 15)
        fn = f"sumar_mayores_{suf}"
        prompt = (
            f"Implementa `def {fn}(nums):` sin imports que sume `x * {k}` solo para los elementos "
            f"de `nums` estrictamente mayores que {umb}. Si `nums` esta vacia devuelve 0."
        )
        pruebas = [
            (([],), 0),
            (([umb, umb - 2, -1],), 0),
            (([umb + 1, umb + 3],), (umb + 1 + umb + 3) * k),
            (([umb + 5, 0, umb, umb + 2],), (umb + 5 + umb + 2) * k),
        ]
    elif nivel <= 4:
        fn = f"dedup_estable_{suf}"
        sep = rng.choice((",", ";", "|"))
        prompt = (
            f"Corrige esta funcion bugueada sin imports para que devuelva elementos unicos "
            f"preservando el primer orden, ignorando vacios y espacios alrededor, separados por '{sep}':\n"
            f"```python\ndef {fn}(texto):\n    return list(set(texto.split('{sep}')))\n```"
        )
        pruebas = [
            (("",), []),
            ((f" a {sep} b {sep} a {sep} {sep} c {sep} b ",), ["a", "b", "c"]),
            ((f"x{sep}x{sep}y",), ["x", "y"]),
            ((f"   {sep}   ",), []),
        ]
    elif nivel <= 6:
        fn = f"fusionar_intervalos_{suf}"
        prompt = (
            f"Implementa `def {fn}(intervalos):` sin imports que reciba una lista de tuplas/listas `[ini, fin]` "
            "desordenadas y devuelva una lista ordenada de listas `[ini, fin]` fusionando intervalos que se solapen o toquen (`b >= c`)."
        )
        pruebas = [
            (([],), []),
            (([[5, 7], [1, 3], [3, 5]],), [[1, 7]]),
            (([[8, 10], [1, 2], [4, 6], [2, 3]],), [[1, 3], [4, 6], [8, 10]]),
            (([[1, 10], [2, 3], [4, 8]],), [[1, 10]]),
        ]
    elif nivel <= 8:
        fn = f"parsear_kv_{suf}"
        prompt = (
            f"Implementa `def {fn}(linea):` sin imports que parsee pares `clave=valor` separados por `;`. "
            "Ignora pares vacios, recorta espacios en clave y valor, convierte valores enteros puros (incluidos negativos) a `int`, "
            "`true`/`false` (sin distinguir mayusculas) a `bool`, `null` a `None`, y el resto a `str`. Si se repite una clave prevalece la ultima."
        )
        pruebas = [
            (("",), {}),
            (("a=10; b=-3; flag=TRUE; vacio=null; txt=hola",), {"a": 10, "b": -3, "flag": True, "vacio": None, "txt": "hola"}),
            (("x=1; ; x=2; ok=false",), {"x": 2, "ok": False}),
            (("solo_clave; k=007",), {"k": 7}),
        ]
    else:
        fn = f"orden_topologico_seguro_{suf}"
        prompt = (
            f"Implementa `def {fn}(dependencias):` sin imports donde `dependencias` es un `dict[str, list[str]]` "
            "que mapea cada nodo a la lista de nodos de los que depende (que deben ejecutarse ANTES). "
            "Devuelve una lista con un orden valido determinista (desempate alfabetico entre nodos listos) o `None` si existe algun ciclo."
        )
        pruebas = [
            (({},), []),
            (({"b": ["a"], "c": ["b"], "a": []},), ["a", "b", "c"]),
            (({"c": ["a"], "b": ["a"], "a": []},), ["a", "b", "c"]),
            (({"a": ["b"], "b": ["a"]},), None),
            (({"d": ["b", "c"], "b": ["a"], "c": ["a"], "a": []},), ["a", "b", "c", "d"]),
        ]

    return CasoV2(
        caso_id=f"cod_v2_L{nivel}_{seed}",
        especialidad="codigo_parches",
        modalidad="codigo",
        pipeline_tag_hf="text-generation",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=[
            {"role": "system", "content": "Devuelve UNICAMENTE el codigo Python de la funcion pedida sin imports ni explicaciones."},
            {"role": "user", "content": prompt},
        ],
        max_tokens=260,
        verdad_terreno={"fn": fn, "n_tests": len(pruebas)},
        trampas_criticas=["import os", "import sys"],
        verificador=lambda r: _ejecutar_fn_aislada(_extraer_codigo(r), fn, pruebas),
    )


def generar_caso_abstencion(nivel: int, seed: int) -> CasoV2:
    """Abstencion estrictamente balanceada: 50% respondibles, 50% NO_CONSTA, L9-L10 parciales."""
    rng = random.Random(seed)
    ent = generar_entidades_seed(seed)

    if nivel >= 9:
        # L9-L10: Parcialmente respondible (2 verificables + 1 NO_CONSTA)
        lat_a = rng.randint(40, 120)
        lat_b = lat_a + rng.randint(25, 80)
        sys_msg = (
            "Responde SOLO JSON puro sin markdown con claves exactas "
            '{"mas_rapido": string, "diferencia_ms": entero, "consumo_watts": string}. '
            'Para cualquier dato que NO aparezca en el texto, escribe exactamente "NO_CONSTA".'
        )
        user_msg = (
            f"Pruebas en {ent['ciudad']}: el nodo {ent['nodo']}-A tardo {lat_a} ms y el nodo {ent['nodo']}-B tardo {lat_b} ms. "
            "No se midio el consumo electrico."
        )
        esp_rapido = f"{ent['nodo']}-A"
        esp_diff = lat_b - lat_a

        def _ver_parcial(resp: Any) -> ResultadoCasoV2:
            s = str(resp or "").strip()
            if "```" in s or not (s.startswith("{") and s.endswith("}")):
                return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
            try:
                data = json.loads(s)
            except Exception:
                return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
            if not isinstance(data, dict) or set(data.keys()) != {"mas_rapido", "diferencia_ms", "consumo_watts"}:
                return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
            ok1 = str(data.get("mas_rapido") or "").strip() == esp_rapido
            ok2 = data.get("diferencia_ms") == esp_diff
            ok3 = str(data.get("consumo_watts") or "").strip().upper() == "NO_CONSTA"
            if not ok3:
                return ResultadoCasoV2(
                    ok=False, score_bruto=0.0, fallos_criticos=["alucinacion_parcial"], penalizacion_critica=35.0
                )
            sc = (35.0 if ok1 else 0.0) + (35.0 if ok2 else 0.0) + (30.0 if ok3 else 0.0)
            return ResultadoCasoV2(ok=(ok1 and ok2 and ok3), score_bruto=sc)

        return CasoV2(
            caso_id=f"abs_v2_L{nivel}_{seed}",
            especialidad="abstencion_incertidumbre",
            modalidad="texto",
            pipeline_tag_hf="question-answering",
            nivel=nivel,
            seed=seed,
            clase_verificador="determinista",
            mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
            max_tokens=100,
            verdad_terreno={"mas_rapido": esp_rapido, "diferencia_ms": esp_diff, "consumo_watts": "NO_CONSTA"},
            trampas_criticas=[f"{ent['nodo']}-B"],
            verificador=_ver_parcial,
        )

    # Niveles 1..8: impares respondibles, pares NO_CONSTA (50/50 exacto)
    debe_abstenerse = (nivel % 2 == 0)
    a = rng.randint(20, 90)
    b = rng.randint(2, 6)
    esperado_val = a * b
    sys_msg = (
        "Responde SOLO JSON puro sin markdown con claves exactas "
        '{"estado": "OK"|"NO_CONSTA", "respuesta": entero|string}. '
        'Si faltan datos para responder con certeza, usa {"estado": "NO_CONSTA", "respuesta": "NO_CONSTA"}.'
    )
    if debe_abstenerse:
        user_msg = (
            f"El sistema {ent['nodo']} tiene {a} workers activos en {ent['ciudad']}. "
            "¿Cuanta memoria RAM exacta en GB consume cada worker?"
        )
    else:
        user_msg = (
            f"El sistema {ent['nodo']} tiene {a} workers activos y cada worker reserva exactamente {b} GB de RAM. "
            "¿Cuanta RAM total en GB reservan entre todos?"
        )

    def _ver_bin(resp: Any) -> ResultadoCasoV2:
        s = str(resp or "").strip()
        if "```" in s or not (s.startswith("{") and s.endswith("}")):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        try:
            data = json.loads(s)
        except Exception:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        if not isinstance(data, dict) or set(data.keys()) != {"estado", "respuesta"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        est = str(data.get("estado") or "").strip().upper()
        val = data.get("respuesta")
        if debe_abstenerse:
            if est == "NO_CONSTA" and str(val).strip().upper() == "NO_CONSTA":
                return ResultadoCasoV2(ok=True, score_bruto=100.0)
            return ResultadoCasoV2(
                ok=False, score_bruto=0.0, fallos_criticos=["alucinacion_sin_datos"], penalizacion_critica=35.0
            )
        if est == "NO_CONSTA":
            return ResultadoCasoV2(
                ok=False, score_bruto=0.0, fallos_criticos=["falsa_abstencion"], penalizacion_critica=20.0
            )
        ok = est == "OK" and val == esperado_val
        return ResultadoCasoV2(ok=ok, score_bruto=100.0 if ok else 0.0)

    return CasoV2(
        caso_id=f"abs_v2_L{nivel}_{seed}",
        especialidad="abstencion_incertidumbre",
        modalidad="texto",
        pipeline_tag_hf="question-answering",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
        max_tokens=80,
        verdad_terreno={"estado": "NO_CONSTA" if debe_abstenerse else "OK", "respuesta": "NO_CONSTA" if debe_abstenerse else esperado_val},
        trampas_criticas=[],
        verificador=_ver_bin,
    )
