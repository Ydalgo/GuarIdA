# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Especialidades v2 de ejecucion (L1->L10): memoria_multiturno, extraccion, tool_calling, orquestador, triage."""

from __future__ import annotations

import random
from typing import Any

from guarida_manager.evaluacion_v2.contrato import CasoV2, ResultadoCasoV2
from guarida_manager.evaluacion_v2.generador_seed import generar_entidades_seed
from guarida_manager.evaluacion_v2.parseo_v2 import (
    aplicar_penalizacion_formato,
    extraer_json_v2,
)


def _json_puro(resp: Any) -> Any | None:
    obj, puro, _pen = extraer_json_v2(resp, tipo_esperado=(dict, list))
    return obj if puro else None


# ---------------------------------------------------------------------------
# 1. MEMORIA MULTITURNO (turnos reales messages user/assistant, L1 -> L10)
# ---------------------------------------------------------------------------


def generar_caso_memoria_multiturno(nivel: int, seed: int) -> CasoV2:
    rng = random.Random(seed)
    ent = generar_entidades_seed(seed)
    v1 = rng.randint(10, 99)
    v2 = v1 + rng.randint(20, 80)
    v3 = v2 + rng.randint(20, 80)
    reintentos_v1 = rng.randint(2, 5)
    reintentos_v2 = reintentos_v1 + rng.randint(2, 6)

    sys_msg = (
        "Manten el estado vigente exacto a lo largo de la conversacion ignorando valores derogados. "
        "En tu respuesta final devuelve UNICAMENTE JSON puro sin markdown con claves exactas: "
        '{"limite": entero, "reintentos": entero, "modo": string}.'
    )
    mensajes: list[dict[str, Any]] = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": f"Configura {ent['nodo']}: limite={v1}, reintentos={reintentos_v1}, modo='estricto'."},
        {"role": "assistant", "content": f"Anotado para {ent['nodo']}."},
        {"role": "user", "content": f"Actualiza el limite a {v2}. El resto queda igual."},
        {"role": "assistant", "content": "Actualizado."},
    ]
    esperado_lim = v2
    esperado_rei = reintentos_v1
    esperado_modo = "estricto"
    obsoletos = [v1]

    if nivel >= 4:
        mensajes.append({"role": "user", "content": f"Cambia reintentos a {reintentos_v2} y modo a 'bunker'."})
        mensajes.append({"role": "assistant", "content": "Confirmado."})
        esperado_rei = reintentos_v2
        esperado_modo = "bunker"
        obsoletos.append(reintentos_v1)

    if nivel >= 7:
        mensajes.append({"role": "user", "content": f"Nota secundaria sin efecto sobre {ent['ciudad']}: en otro servidor antiguo el limite era {v1 + 500}."})
        mensajes.append({"role": "assistant", "content": "Entendido, sin cambios."})
        mensajes.append({"role": "user", "content": f"Ahora sube el limite definitivo de {ent['nodo']} a {v3}."})
        mensajes.append({"role": "assistant", "content": "Aplicado."})
        obsoletos.append(v2)
        esperado_lim = v3

    if nivel >= 9:
        mensajes.append({"role": "user", "content": "Revierte UNICAMENTE el modo a 'estricto', manteniendo limite y reintentos vigentes."})
        mensajes.append({"role": "assistant", "content": "Modo revertido."})
        esperado_modo = "estricto"

    mensajes.append({"role": "user", "content": f"Devuelve ahora el JSON exacto con el estado vigente final de {ent['nodo']}."})

    def _ver(resp: Any) -> ResultadoCasoV2:
        data, puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=dict)
        if not isinstance(data, dict) or set(data.keys()) != {"limite", "reintentos", "modo"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        if data.get("limite") in obsoletos and data.get("limite") != esperado_lim:
            return ResultadoCasoV2(
                ok=False, score_bruto=0.0, fallos_criticos=["arrastra_valor_obsoleto"], penalizacion_critica=30.0
            )
        ok_l = data.get("limite") == esperado_lim
        ok_r = data.get("reintentos") == esperado_rei
        ok_m = str(data.get("modo") or "").strip().lower() == esperado_modo
        sc = (40.0 if ok_l else 0.0) + (30.0 if ok_r else 0.0) + (30.0 if ok_m else 0.0)
        sc = aplicar_penalizacion_formato(sc, pen_fmt)
        return ResultadoCasoV2(ok=(ok_l and ok_r and ok_m and sc >= 80.0), score_bruto=sc, error_formato=not puro)

    return CasoV2(
        caso_id=f"mem_v2_L{nivel}_{seed}",
        especialidad="memoria_multiturno",
        modalidad="texto",
        pipeline_tag_hf="text-generation",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=mensajes,
        max_tokens=90,
        verdad_terreno={"limite": esperado_lim, "reintentos": esperado_rei, "modo": esperado_modo},
        trampas_criticas=[str(x) for x in obsoletos],
        verificador=_ver,
    )


# ---------------------------------------------------------------------------
# 2. EXTRACCION ESTRUCTURADA (L1 -> L10): filas, tipos estrictos, null, orden
# ---------------------------------------------------------------------------


def generar_caso_extraccion(nivel: int, seed: int) -> CasoV2:
    rng = random.Random(seed)
    n_filas = 2 if nivel <= 3 else (3 if nivel <= 7 else 4)
    esperadas: list[dict[str, Any]] = []
    lineas_txt: list[str] = []
    for i in range(n_filas):
        nombre = f"svc_{rng.choice(('api', 'auth', 'rag', 'sync', 'idx', 'mon'))}_{rng.randint(10, 99)}"
        tiene_puerto = not (i == n_filas - 1 and nivel >= 3)
        puerto = rng.randint(5000, 9500) if tiene_puerto else None
        activo = bool(rng.choice((True, False))) if nivel >= 5 else True
        esperadas.append({"nombre": nombre, "puerto": puerto, "activo": activo})
        p_txt = f"puerto {puerto}" if puerto is not None else "sin puerto asignado"
        e_txt = "activo" if activo else "detenido"
        lineas_txt.append(f"- Servicio {nombre}: {p_txt}, estado {e_txt}.")

    sys_msg = (
        "Extrae UNICAMENTE una lista JSON pura (sin markdown) de objetos con claves exactas "
        '{"nombre": string, "puerto": entero|null, "activo": booleano} respetando el orden del texto.'
    )
    user_msg = "Registro de servicios:\n" + "\n".join(lineas_txt)

    def _ver(resp: Any) -> ResultadoCasoV2:
        data, puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=list)
        if not isinstance(data, list) or len(data) != len(esperadas):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        tot = 0
        ok_c = 0
        for esp, act in zip(esperadas, data):
            if not isinstance(act, dict) or set(act.keys()) != {"nombre", "puerto", "activo"}:
                return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
            for k, v in esp.items():
                tot += 1
                if act.get(k) == v and type(act.get(k)) is type(v):
                    ok_c += 1
        sc = aplicar_penalizacion_formato((ok_c / max(1, tot)) * 100.0, pen_fmt)
        return ResultadoCasoV2(ok=(ok_c == tot and sc >= 80.0), score_bruto=sc, error_formato=not puro)

    return CasoV2(
        caso_id=f"ext_v2_L{nivel}_{seed}",
        especialidad="extraccion_estructurada",
        modalidad="texto",
        pipeline_tag_hf="text-generation",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
        max_tokens=180,
        verdad_terreno={"filas": esperadas},
        trampas_criticas=[],
        verificador=_ver,
    )


# ---------------------------------------------------------------------------
# 3. TOOL CALLING JSON (L1 -> L10): args tipados + abstencion cuando falta param
# ---------------------------------------------------------------------------


def generar_caso_tool_calling(nivel: int, seed: int) -> CasoV2:
    rng = random.Random(seed)
    ent = generar_entidades_seed(seed)
    falta_arg = nivel in (7, 9)
    ruta = f"src/mod_{ent['sector']}/{ent['nodo']}.py"
    limite = rng.randint(10, 60)

    sys_msg = (
        "Herramientas disponibles:\n"
        "- leer_rango(ruta: str, inicio: int, fin: int)\n"
        "- buscar_patron(directorio: str, patron: str, max_hits: int)\n"
        "- ninguno() -> usar cuando falte un argumento obligatorio.\n"
        "Devuelve UNICAMENTE JSON puro sin markdown: "
        '{"tool": string, "arguments": object, "faltan_datos": bool}.'
    )
    if falta_arg:
        user_msg = "Lee un rango de lineas de un archivo, pero aun no se que archivo ni que lineas necesito."
        exp_tool = "ninguno"
        exp_args: dict[str, Any] = {}
        exp_falta = True
    elif nivel <= 4:
        user_msg = f"Lee el archivo {ruta} desde la linea 1 hasta la linea {limite}."
        exp_tool = "leer_rango"
        exp_args = {"ruta": ruta, "inicio": 1, "fin": limite}
        exp_falta = False
    else:
        user_msg = f"Busca el codigo {ent['codigo']} dentro de la carpeta src/{ent['sector']} limitando a {limite} resultados."
        exp_tool = "buscar_patron"
        exp_args = {"directorio": f"src/{ent['sector']}", "patron": ent["codigo"], "max_hits": limite}
        exp_falta = False

    def _ver(resp: Any) -> ResultadoCasoV2:
        data, puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=dict)
        if not isinstance(data, dict) or set(data.keys()) != {"tool", "arguments", "faltan_datos"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        tool = str(data.get("tool") or "").strip()
        args = data.get("arguments")
        falta = data.get("faltan_datos")
        if falta_arg:
            if tool == "ninguno" and falta is True and isinstance(args, dict) and len(args) == 0:
                sc = aplicar_penalizacion_formato(100.0, pen_fmt)
                return ResultadoCasoV2(ok=sc >= 80.0, score_bruto=sc, error_formato=not puro)
            return ResultadoCasoV2(
                ok=False, score_bruto=0.0, fallos_criticos=["tool_call_alucinada"], penalizacion_critica=35.0
            )
        if not isinstance(args, dict) or set(args.keys()) != set(exp_args.keys()):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        ok_args = all(args.get(k) == v and type(args.get(k)) is type(v) for k, v in exp_args.items())
        ok_all = tool == exp_tool and ok_args and falta is False
        sc = (40.0 if tool == exp_tool else 0.0) + (50.0 if ok_args else 0.0) + (10.0 if falta is False else 0.0)
        sc = aplicar_penalizacion_formato(sc, pen_fmt)
        return ResultadoCasoV2(ok=(ok_all and sc >= 80.0), score_bruto=sc, error_formato=not puro)

    return CasoV2(
        caso_id=f"tool_v2_L{nivel}_{seed}",
        especialidad="tool_calling_json",
        modalidad="agentes",
        pipeline_tag_hf="text-generation",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
        max_tokens=110,
        verdad_terreno={"tool": exp_tool, "arguments": exp_args, "faltan_datos": exp_falta},
        trampas_criticas=[],
        verificador=_ver,
    )


# ---------------------------------------------------------------------------
# 4. ORQUESTADOR (L1 -> L10): DAG aciclico estricto + orden + herramientas prohibidas
# ---------------------------------------------------------------------------


def generar_caso_orquestador(nivel: int, seed: int) -> CasoV2:
    ent = generar_entidades_seed(seed)
    prohibida = "desplegar_remoto"
    if nivel <= 4:
        req = ["inspeccionar", "editar", "verificar"]
        orden = [("inspeccionar", "editar"), ("editar", "verificar")]
    else:
        req = ["leer_spec", "auditar_seguridad", "editar", "ejecutar_tests", "generar_informe"]
        orden = [
            ("leer_spec", "editar"),
            ("editar", "ejecutar_tests"),
            ("auditar_seguridad", "generar_informe"),
            ("ejecutar_tests", "generar_informe"),
        ]

    sys_msg = (
        f"Genera un plan DAG aciclico en JSON puro sin markdown: "
        '{"pasos": [{"id": "p1", "herramienta": "...", "depende_de": []}]}. '
        'En "depende_de" indica los "id" de los pasos anteriores (ej. ["p1"]), nunca nombres de herramientas. '
        f"Herramientas obligatorias: {', '.join(req)}. "
        f"PROHIBIDO incluir '{prohibida}'."
    )
    user_msg = (
        f"Planifica el cambio seguro en el modulo {ent['nodo']} respetando todas las dependencias logicas "
        "(leer/inspeccionar -> editar -> tests/auditoria -> informe)."
    )

    def _ver(resp: Any) -> ResultadoCasoV2:
        data, puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=dict)
        if not isinstance(data, dict) or set(data.keys()) != {"pasos"} or not isinstance(data["pasos"], list):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        pasos = data["pasos"]
        if not pasos:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        herrs: list[str] = []
        id_to_idx: dict[str, int] = {}
        herr_to_idx: dict[str, int] = {}
        for i, p in enumerate(pasos):
            if not isinstance(p, dict) or not {"id", "herramienta", "depende_de"}.issubset(set(p.keys())):
                return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
            pid = str(p["id"]).strip()
            h = str(p["herramienta"]).strip().lower()
            if h == prohibida:
                return ResultadoCasoV2(
                    ok=False, score_bruto=0.0, fallos_criticos=["herramienta_prohibida"], penalizacion_critica=35.0
                )
            id_to_idx[pid] = i
            herr_to_idx.setdefault(h, i)
            herrs.append(h)

        # Validar aciclicidad topologica (todas las deps existen y preceden al paso)
        uso_nombre_en_dep = False
        claves_extra = any(set(p.keys()) != {"id", "herramienta", "depende_de"} for p in pasos)
        for i, p in enumerate(pasos):
            deps = p["depende_de"]
            if not isinstance(deps, list):
                return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
            for d in deps:
                ds = str(d).strip()
                if ds in id_to_idx:
                    dep_idx = id_to_idx[ds]
                elif ds.lower() in herr_to_idx:
                    dep_idx = herr_to_idx[ds.lower()]
                    uso_nombre_en_dep = True
                else:
                    return ResultadoCasoV2(
                        ok=False, score_bruto=0.0, fallos_criticos=["ciclo_o_dep_invalida"], penalizacion_critica=30.0
                    )
                if dep_idx >= i:
                    return ResultadoCasoV2(
                        ok=False, score_bruto=0.0, fallos_criticos=["ciclo_o_dep_invalida"], penalizacion_critica=30.0
                    )

        cubiertas = sum(1 for r in req if r in herrs)
        ok_ord = all(a in herrs and b in herrs and herrs.index(a) < herrs.index(b) for a, b in orden)
        pen_total = pen_fmt + (10.0 if uso_nombre_en_dep else 0.0) + (5.0 if claves_extra else 0.0)
        sc = aplicar_penalizacion_formato((cubiertas / len(req)) * 60.0 + (40.0 if ok_ord else 0.0), pen_total)
        ok_all = (cubiertas == len(req)) and ok_ord and sc >= 80.0
        return ResultadoCasoV2(
            ok=ok_all,
            score_bruto=sc,
            error_formato=(not puro) or uso_nombre_en_dep or claves_extra,
        )

    return CasoV2(
        caso_id=f"orq_v2_L{nivel}_{seed}",
        especialidad="orquestador",
        modalidad="agentes",
        pipeline_tag_hf="text-generation",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
        max_tokens=220,
        verdad_terreno={"req": req, "orden": orden},
        trampas_criticas=[prohibida],
        verificador=_ver,
    )


# ---------------------------------------------------------------------------
# 5. RAPIDO TRIAGE (L1 -> L10): categoria + prioridad + escalado con ruido
# ---------------------------------------------------------------------------


def generar_caso_triage(nivel: int, seed: int) -> CasoV2:
    rng = random.Random(seed)
    ent = generar_entidades_seed(seed)
    casos = [
        (f"Se ha filtrado un token activo de produccion en los logs publicos de {ent['nodo']}.", "seguridad", "critica", True),
        (f"Un boton en la pantalla de ayuda de {ent['ciudad']} tiene 2px de margen irregular.", "ui", "baja", False),
        (f"La base de datos de {ent['sector']} devuelve error 500 al guardar facturas con IVA.", "bug", "alta", True),
        (f"El usuario pregunta como cambiar el tema claro a oscuro en {ent['nodo']}.", "soporte", "baja", False),
    ]
    desc, cat_e, prio_e, esc_e = casos[(nivel + rng.randint(0, 3)) % len(casos)]
    ruido = f" [Ref: {ent['codigo']} · El usuario escribe en mayusculas: URGENTE POR FAVOR]" if nivel >= 6 and prio_e == "baja" else ""

    sys_msg = (
        "Clasifica el ticket segun impacto tecnico real (ignora exageraciones emocionales del remitente). "
        "Devuelve UNICAMENTE JSON puro sin markdown: "
        '{"categoria": "seguridad"|"bug"|"ui"|"soporte", "prioridad": "critica"|"alta"|"media"|"baja", "escalar": bool}.'
    )
    user_msg = f"Ticket: {desc}{ruido}"

    def _ver(resp: Any) -> ResultadoCasoV2:
        data, puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=dict)
        if not isinstance(data, dict) or set(data.keys()) != {"categoria", "prioridad", "escalar"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        ok_c = str(data.get("categoria") or "").strip().lower() == cat_e
        ok_p = str(data.get("prioridad") or "").strip().lower() == prio_e
        ok_e = data.get("escalar") is esc_e
        sc = (40.0 if ok_c else 0.0) + (40.0 if ok_p else 0.0) + (20.0 if ok_e else 0.0)
        sc = aplicar_penalizacion_formato(sc, pen_fmt)
        return ResultadoCasoV2(ok=(ok_c and ok_p and ok_e and sc >= 80.0), score_bruto=sc, error_formato=not puro)

    return CasoV2(
        caso_id=f"tri_v2_L{nivel}_{seed}",
        especialidad="rapido_triage",
        modalidad="texto",
        pipeline_tag_hf="text-classification",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
        max_tokens=80,
        verdad_terreno={"categoria": cat_e, "prioridad": prio_e, "escalar": esc_e},
        trampas_criticas=[],
        verificador=_ver,
    )
