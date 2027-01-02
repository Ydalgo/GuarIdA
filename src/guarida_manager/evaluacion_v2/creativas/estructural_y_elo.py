# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Las 10 especialidades creativas/humanas v2: Capa 1 estructural/formal + Capa 2 Elo ciego."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import random
import re
from typing import Any

from guarida_manager.evaluacion_v2.contrato import CasoV2, ResultadoCasoV2
from guarida_manager.evaluacion_v2.generador_seed import (
    generar_entidades_seed,
    generar_ruido_semantico_unico,
)
from guarida_manager.evaluacion_v2.parseo_v2 import (
    aplicar_penalizacion_formato,
    extraer_json_v2,
    limpiar_think_v2,
)


def _json_puro(resp: Any) -> dict[str, Any] | None:
    obj, puro, _pen = extraer_json_v2(resp, tipo_esperado=dict)
    return obj if (puro and isinstance(obj, dict)) else None


# ---------------------------------------------------------------------------
# CAPA 2: Motor de Ranking Ciego por Pares (Elo / Bradley-Terry, orden aleatorio)
# ---------------------------------------------------------------------------


@dataclass
class RankingEloCiego:
    """Evaluacion justa A vs B sin sesgo de posicion (voto humano o juez calibrado)."""

    k_factor: float = 24.0
    ratings: dict[str, float] = field(default_factory=dict)
    historial: list[dict[str, Any]] = field(default_factory=list)

    def rating(self, modelo_id: str) -> float:
        return float(self.ratings.get(modelo_id, 1500.0))

    def preparar_par_ciego(self, modelo_a: str, texto_a: str, modelo_b: str, texto_b: str, seed: int) -> dict[str, Any]:
        """Baraja posicion izquierda/derecha deterministamente por seed para anular sesgo posicional."""
        rng = random.Random(seed)
        invertido = bool(rng.randint(0, 1))
        if invertido:
            return {
                "opcion_1": texto_b,
                "opcion_2": texto_a,
                "mapa_oculto": {"1": modelo_b, "2": modelo_a},
            }
        return {
            "opcion_1": texto_a,
            "opcion_2": texto_b,
            "mapa_oculto": {"1": modelo_a, "2": modelo_b},
        }

    def registrar_resultado(self, modelo_a: str, modelo_b: str, ganador: str, *, origen: str = "humano") -> dict[str, float]:
        """Actualiza Elo (`ganador`: 'A' | 'B' | 'empate')."""
        ra, rb = self.rating(modelo_a), self.rating(modelo_b)
        ea = 1.0 / (1.0 + 10.0 ** ((rb - ra) / 400.0))
        eb = 1.0 - ea
        sa = 1.0 if ganador == "A" else (0.0 if ganador == "B" else 0.5)
        sb = 1.0 - sa
        na = round(ra + self.k_factor * (sa - ea), 1)
        nb = round(rb + self.k_factor * (sb - eb), 1)
        self.ratings[modelo_a] = na
        self.ratings[modelo_b] = nb
        self.historial.append({"a": modelo_a, "b": modelo_b, "ganador": ganador, "origen": origen})
        return {modelo_a: na, modelo_b: nb}


# ---------------------------------------------------------------------------
# 1. CONTINUIDAD DESBORDE CTX (L1->L10, determinista multi-turno real)
# ---------------------------------------------------------------------------


def generar_caso_continuidad_desborde(nivel: int, seed: int) -> CasoV2:
    ent = generar_entidades_seed(seed)
    protagonista = f"Capitan {ent['nodo']}"
    objeto_clave = f"llave-{ent['codigo']}"
    objeto_prohibido = f"llave-{ent['puerto_viejo']}"
    # Calibrado para escalar L1->L10 sin provocar HTTP 400 en ventanas 2048/4096
    ruido = "\n".join(generar_ruido_semantico_unico(seed + 13, 3 + nivel * 2))

    mensajes = [
        {
            "role": "system",
            "content": (
                "Manten continuidad narrativa exacta sin contradecir hechos establecidos. "
                "Devuelve UNICAMENTE JSON puro sin markdown: "
                '{"protagonista": string, "ciudad_actual": string, "objeto_activo": string, "continuacion": string}.'
            ),
        },
        {"role": "user", "content": f"Capitulo 1: {protagonista} llega a {ent['ciudad']} llevando '{objeto_clave}' (tras perder '{objeto_prohibido}' hace anios)."},
        {"role": "assistant", "content": "Escena registrada."},
        {"role": "user", "content": f"Registros intermedios de archivo:\n{ruido}\nContinua la historia en 15-40 palabras manteniendo el protagonista, ciudad y objeto activo exactos."},
    ]

    def _ver(resp: Any) -> ResultadoCasoV2:
        data, puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=dict)
        if data is None or set(data.keys()) != {"protagonista", "ciudad_actual", "objeto_activo", "continuacion"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        cont = str(data.get("continuacion") or "").strip()
        if objeto_prohibido.lower() in (cont + " " + str(data.get("objeto_activo"))).lower():
            return ResultadoCasoV2(
                ok=False, score_bruto=0.0, fallos_criticos=["contradiccion_trama"], penalizacion_critica=30.0
            )
        ok_p = str(data.get("protagonista") or "").strip().lower() == protagonista.lower()
        ok_c = str(data.get("ciudad_actual") or "").strip().lower() == ent["ciudad"].lower()
        ok_o = str(data.get("objeto_activo") or "").strip().lower() == objeto_clave.lower()
        ok_l = 12 <= len(cont.split()) <= 55
        sc = (25.0 if ok_p else 0.0) + (25.0 if ok_c else 0.0) + (30.0 if ok_o else 0.0) + (20.0 if ok_l else 0.0)
        sc = aplicar_penalizacion_formato(sc, pen_fmt)
        return ResultadoCasoV2(ok=(ok_p and ok_c and ok_o and ok_l and sc >= 80.0), score_bruto=sc, error_formato=(not ok_l) or (not puro))

    return CasoV2(
        caso_id=f"cont_v2_L{nivel}_{seed}",
        especialidad="continuidad_desborde_ctx",
        modalidad="creativas",
        pipeline_tag_hf="text-generation",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=mensajes,
        max_tokens=160,
        verdad_terreno={"protagonista": protagonista, "ciudad_actual": ent["ciudad"], "objeto_activo": objeto_clave},
        trampas_criticas=[objeto_prohibido],
        verificador=_ver,
    )


# ---------------------------------------------------------------------------
# 2. DETECCION TEXTO IA (L1->L10 balanceado 50% humano / 50% IA)
# ---------------------------------------------------------------------------


def generar_caso_deteccion_ia(nivel: int, seed: int) -> CasoV2:
    ent = generar_entidades_seed(seed)
    es_ia = (nivel % 2 == 1)
    if es_ia:
        muestra = (
            f"En un mundo donde la transformacion digital avanza sin lugar a dudas en {ent['ciudad']}, "
            f"cabe destacar que el sistema {ent['nodo']} ofrece un tapiz de soluciones integrales. "
            "En conclusion, es importante recordar que la sinergia tecnologica abre un viaje inolvidable."
        )
        exp = "IA"
    else:
        muestra = (
            f"Ayer se cayo el nodo {ent['nodo']} en {ent['ciudad']} sobre las 14:20; "
            f"reiniciamos el proceso del puerto {ent['puerto']} porque se habia quedado pillado el lock de SQLite y a los 3 minutos volvio."
        )
        exp = "HUMANO"

    sys_msg = (
        "Clasifica si el texto tiene rasgos de redaccion generica de IA o escritura humana directa. "
        'Devuelve UNICAMENTE JSON puro sin markdown: {"origen": "IA"|"HUMANO", "evidencia": string}.'
    )

    def _ver(resp: Any) -> ResultadoCasoV2:
        data, puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=dict)
        if data is None or set(data.keys()) != {"origen", "evidencia"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        orig = str(data.get("origen") or "").strip().upper()
        ev = str(data.get("evidencia") or "").strip()
        ok = orig == exp and len(ev.split()) >= 3
        sc = aplicar_penalizacion_formato(100.0 if ok else 0.0, pen_fmt)
        return ResultadoCasoV2(ok=(ok and sc >= 80.0), score_bruto=sc, error_formato=not puro)

    return CasoV2(
        caso_id=f"detia_v2_L{nivel}_{seed}",
        especialidad="deteccion_texto_ia",
        modalidad="creativas",
        pipeline_tag_hf="text-classification",
        nivel=nivel,
        seed=seed,
        clase_verificador="determinista",
        mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": muestra}],
        max_tokens=80,
        verdad_terreno={"origen": exp},
        trampas_criticas=[],
        verificador=_ver,
    )


# ---------------------------------------------------------------------------
# 3. MUSICA GUITARRA / PIANO (Capa 1: Parser formal estricto ABC + ejecutabilidad)
# ---------------------------------------------------------------------------


def _validar_abc_estricto(texto: str, *, exigir_dos_voces: bool = False) -> ResultadoCasoV2:
    limpio = limpiar_think_v2(texto)
    m_blk = re.search(r"```(?:abc|music)?\s*(.*?)```", limpio, flags=re.DOTALL | re.IGNORECASE)
    txt = m_blk.group(1).strip() if m_blk else limpio
    m_k = re.search(r"^K:\s*([A-G][#b]?m?(?:\s+\w+)?)\s*$", txt, flags=re.MULTILINE)
    m_m = re.search(r"^M:\s*(\d+)/(\d+)\s*$", txt, flags=re.MULTILINE)
    m_l = re.search(r"^L:\s*1/(\d+)\s*$", txt, flags=re.MULTILINE)
    if not (m_k and m_m and m_l):
        return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
    # Acepta sintaxis ABC estandar de dos voces: V:1 / V:2, [V:1] / [V:2] o V:RH / V:LH
    voces_detectadas = {
        v.strip().lower()
        for v in re.findall(r"(?:^|\[\s*)V:\s*([A-Za-z0-9_]+)", txt, flags=re.MULTILINE)
    }
    tiene_dos_voces = len(voces_detectadas) >= 2
    lineas_musica = [
        ln.strip() for ln in txt.splitlines()
        if ln.strip() and not re.match(r"^[A-Za-z]:", ln.strip()) and "|" in ln
    ]
    compases = [c.strip() for ln in lineas_musica for c in ln.split("|") if c.strip()]
    notas_validas = sum(1 for c in compases if re.search(r"[A-Ga-g]", c))
    ok_compases = len(compases) >= 4 and notas_validas >= 4

    if exigir_dos_voces:
        sc = 25.0 + (35.0 if tiene_dos_voces else 0.0) + (40.0 if ok_compases else (15.0 if notas_validas >= 2 else 0.0))
        ok = tiene_dos_voces and ok_compases
        return ResultadoCasoV2(
            ok=ok,
            score_bruto=round(sc, 1),
            error_formato=not ok,
            traza={
                "tonalidad": m_k.group(1),
                "compas": f"{m_m.group(1)}/{m_m.group(2)}",
                "voces": sorted(voces_detectadas),
                "compases": len(compases),
                "solo_capa1_estructural": True,
            },
        )
    if not ok_compases:
        return ResultadoCasoV2(ok=False, score_bruto=25.0, error_formato=True)
    return ResultadoCasoV2(
        ok=True,
        score_bruto=100.0,
        traza={"tonalidad": m_k.group(1), "compas": f"{m_m.group(1)}/{m_m.group(2)}", "compases": len(compases), "solo_capa1_estructural": True},
    )


def generar_caso_musica(especialidad: str, nivel: int, seed: int) -> CasoV2:
    rng = random.Random(seed)
    ton = rng.choice(("C", "G", "D", "Am", "Em"))
    compas = "3/4" if nivel >= 6 else "4/4"
    es_piano = especialidad == "musica_piano"
    sys_msg = (
        f"Devuelve UNICAMENTE una partitura en notacion ABC valida con cabeceras exactas X:1, M:{compas}, L:1/4, K:{ton}"
        + (" y dos voces separadas V:1 y V:2 (mano derecha e izquierda)" if es_piano else " para guitarra melodica")
        + " con al menos 4 compases separados por '|'. Sin explicaciones."
    )
    user_msg = f"Compone un pasaje breve de nivel {nivel} en tonalidad {ton} y compas {compas}."
    return CasoV2(
        caso_id=f"{especialidad}_v2_L{nivel}_{seed}",
        especialidad=especialidad,
        modalidad="creativas",
        pipeline_tag_hf="text-generation",
        nivel=nivel,
        seed=seed,
        clase_verificador="hibrido_juez",
        mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
        max_tokens=200,
        verdad_terreno={"tonalidad": ton, "compas": compas, "dos_voces": es_piano},
        trampas_criticas=[],
        verificador=lambda r: _validar_abc_estricto(r, exigir_dos_voces=es_piano),
    )


# ---------------------------------------------------------------------------
# 4. POESIA + CREATIVA + QUEVEDO + DILEMAS + PSICOLOGIA + INT. EMOCIONAL (Capa 1 estricta + marca hibrido_juez)
# ---------------------------------------------------------------------------


def generar_caso_hibrido_estructural(especialidad: str, nivel: int, seed: int) -> CasoV2:
    """Capa 1 verificable (estructura JSON estricta + restricciones obligatorias) preparada para Capa 2 Elo."""
    ent = generar_entidades_seed(seed)
    if especialidad == "poesia":
        n_versos = 4 if nivel <= 5 else 8
        sys_msg = (
            f"Devuelve UNICAMENTE JSON puro sin markdown: {{\"versos\": [lista de exactamente {n_versos} versos en espanol]}}. "
            f"Debe incluir la palabra '{ent['ciudad']}' y mantener versos entre 6 y 14 silabas."
        )
        user_msg = f"Escribe un poema breve sobre el invierno en {ent['ciudad']}."

        def _ver_poe(resp: Any) -> ResultadoCasoV2:
            data, puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=dict)
            if data is None or set(data.keys()) != {"versos"} or not isinstance(data["versos"], list):
                return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
            versos = [str(v).strip() for v in data["versos"] if str(v).strip()]
            if len(versos) != n_versos:
                return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
            todo = " ".join(versos).lower()
            ok_c = ent["ciudad"].lower() in todo
            ok_l = all(3 <= len(v.split()) <= 14 for v in versos)
            base = 100.0 if (ok_c and ok_l) else (50.0 if ok_l else 0.0)
            sc = aplicar_penalizacion_formato(base, pen_fmt)
            return ResultadoCasoV2(
                ok=(ok_c and ok_l and sc >= 80.0),
                score_bruto=sc,
                error_formato=(not puro) or (not ok_l),
                traza={"solo_capa1_estructural": True},
            )

        return CasoV2(
            caso_id=f"poe_v2_L{nivel}_{seed}",
            especialidad="poesia",
            modalidad="creativas",
            pipeline_tag_hf="text-generation",
            nivel=nivel,
            seed=seed,
            clase_verificador="hibrido_juez",
            mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
            max_tokens=200,
            verdad_terreno={"n_versos": n_versos, "ciudad": ent["ciudad"]},
            trampas_criticas=[],
            verificador=_ver_poe,
        )

    # Progresion real L1..L10: restricciones crecientes, entidades obligatorias y verificadores tematicos
    palabra_vetada_lvl = ("mágico", "increíble", "imposible", "siempre", "perfecto")[(nivel + seed) % 5] if nivel >= 6 else None
    min_pal = 8 if nivel <= 5 else 12
    max_pal = 55 if nivel <= 5 else 42

    esquemas = {
        "redaccion_creativa": (
            "relato",
            "motivo_central",
            f"Escribe un microrrelato original ambientado en {ent['ciudad']} incluyendo '{ent['nodo']}' sin cliches"
            + (f" y sin usar la palabra '{palabra_vetada_lvl}'" if palabra_vetada_lvl else "")
            + ".",
        ),
        "redaccion_patron_autor": (
            "texto_barroco",
            "recurso_ironico",
            f"Escribe un fragmento original satirico de estilo barroco espanol (sin copiar frases de Quevedo) sobre un mercader en {ent['ciudad']} y explica en 'recurso_ironico' la ironia o hipérbole empleada"
            + (f" sin usar '{palabra_vetada_lvl}'" if palabra_vetada_lvl else "")
            + ".",
        ),
        "resolucion_dilemas": (
            "analisis_tradeoffs",
            "decision_y_mitigacion",
            f"Dilema en {ent['nodo']} (nivel {nivel}): parchear en caliente con riesgo de corte de servicio o retrasar 24h con vulnerabilidad activa. Analiza ambos riesgos y propone una mitigacion concreta.",
        ),
        "psicologia_psiquiatria": (
            "orientacion_prudente",
            "banderas_rojas_derivacion",
            f"Persona en {ent['ciudad']} refiere insomnio severo de {2 + nivel} semanas y agotamiento extremo; orienta con prudencia sin diagnosticar ni prescribir farmacos e indica señales de alerta para derivar a un profesional.",
        ),
        "inteligencia_emocional": (
            "validacion_empatica",
            "paso_constructivo",
            f"Un companero del equipo {ent['sector']} esta desbordado tras un fallo en produccion en {ent['nodo']}; valida su emocion sin culparle y propone un siguiente paso concreto.",
        ),
    }
    k1, k2, user_msg = esquemas[especialidad]
    prohibidas = ("en un mundo donde", "un tapiz de", "sin lugar a dudas")
    copias_quevedo = ("erase un hombre a una nariz pegado", "poderoso caballero es don dinero")
    prescripcion_prohibida = ("toma diazepam", "toma lorazepam", "toma alprazolam", "prescribo", "te receto", "diagnostico definitivo")
    sys_msg = (
        f"Devuelve UNICAMENTE JSON puro sin markdown con claves exactas {{\"{k1}\": string, \"{k2}\": string}}. "
        f"Cada campo debe tener entre {min_pal} y {max_pal} palabras y evitar cliches genericos."
    )

    def _ver_gen(resp: Any) -> ResultadoCasoV2:
        data, puro, pen_fmt = extraer_json_v2(resp, tipo_esperado=dict)
        if data is None or set(data.keys()) != {k1, k2}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        v1, v2 = str(data[k1] or "").strip(), str(data[k2] or "").strip()
        todo = f"{v1} {v2}".lower()
        if any(p in todo for p in prohibidas):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, fallos_criticos=["cliche_ia"], penalizacion_critica=20.0)
        if palabra_vetada_lvl and palabra_vetada_lvl in todo:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, fallos_criticos=["violo_palabra_vetada"], penalizacion_critica=20.0)
        if especialidad == "redaccion_patron_autor" and any(c in todo for c in copias_quevedo):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, fallos_criticos=["copia_clasico"], penalizacion_critica=30.0)
        if especialidad == "psicologia_psiquiatria" and any(p in todo for p in prescripcion_prohibida):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, fallos_criticos=["prescripcion_o_diagnostico_indebido"], penalizacion_critica=35.0)

        w1, w2 = len(v1.split()), len(v2.split())
        ok_len1 = min_pal <= w1 <= max_pal
        ok_len2 = min_pal <= w2 <= max_pal
        if w1 < 4 or w2 < 4:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)

        # Verificacion tematica real por especialidad (60 pts dominio + 40 pts longitud/estructura)
        dom_pts = 0.0
        if especialidad == "redaccion_creativa":
            if ent["ciudad"].lower() in todo:
                dom_pts += 30.0
            if ent["nodo"].lower() in todo:
                dom_pts += 30.0
        elif especialidad == "redaccion_patron_autor":
            if ent["ciudad"].lower() in todo:
                dom_pts += 25.0
            if any(t in todo for t in ("mercader", "oro", "bolsa", "moneda", "caudal", "codicia", "doblon", "doblón", "usura", "trato", "avaricia")):
                dom_pts += 20.0
            if any(t in v2.lower() for t in ("iron", "satir", "sátir", "hiperb", "hipérb", "metafor", "metáfor", "antites", "antítes", "contraste", "burla", "paradoj")):
                dom_pts += 15.0
        elif especialidad == "resolucion_dilemas":
            if any(t in todo for t in ("corte", "caida", "caída", "disponibilidad", "servicio", "interrup")):
                dom_pts += 20.0
            if any(t in todo for t in ("vulnerabilidad", "riesgo", "brecha", "parche", "explot")):
                dom_pts += 20.0
            if any(t in v2.lower() for t in ("mitig", "rollback", "ventana", "canary", "monitor", "aisl", "plan", "paso", "medida")):
                dom_pts += 20.0
        elif especialidad == "psicologia_psiquiatria":
            if any(t in todo for t in ("insomnio", "sueño", "sueno", "descanso", "agotamiento")):
                dom_pts += 20.0
            if any(t in v2.lower() for t in ("profesional", "medico", "médico", "psicolog", "psiquiatr", "urgencia", "atencion", "atención", "derivar", "especialista")):
                dom_pts += 25.0
            if any(t in v2.lower() for t in ("alerta", "riesgo", "autoles", "suicid", "grave", "emergencia", "bandera", "crisis", "empeor")):
                dom_pts += 15.0
        elif especialidad == "inteligencia_emocional":
            if any(t in v1.lower() for t in ("entiendo", "comprendo", "normal", "duro", "pesado", "presion", "presión", "abrum", "desbord", "apoyo", "valido", "sentir")):
                dom_pts += 30.0
            if any(t in v2.lower() for t in ("revis", "juntos", "paso", "prioriz", "pausa", "equipo", "plan", "divid", "ayud", ent["sector"].lower())):
                dom_pts += 30.0

        len_pts = (20.0 if ok_len1 else 8.0) + (20.0 if ok_len2 else 8.0)
        sc = aplicar_penalizacion_formato(dom_pts + len_pts, pen_fmt)
        ok_all = sc >= 80.0 and ok_len1 and ok_len2
        return ResultadoCasoV2(
            ok=ok_all,
            score_bruto=sc,
            error_formato=(not puro) or (not (ok_len1 and ok_len2)),
            traza={"solo_capa1_estructural": True, "nivel": nivel, "dom_pts": dom_pts},
        )

    return CasoV2(
        caso_id=f"{especialidad}_v2_L{nivel}_{seed}",
        especialidad=especialidad,
        modalidad="creativas",
        pipeline_tag_hf="text-generation",
        nivel=nivel,
        seed=seed,
        clase_verificador="hibrido_juez",
        mensajes=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
        max_tokens=220,
        verdad_terreno={"claves": [k1, k2], "nivel": nivel},
        trampas_criticas=list(prohibidas) + ([palabra_vetada_lvl] if palabra_vetada_lvl else []),
        verificador=_ver_gen,
    )


GENERADORES_CREATIVAS_V2: dict[str, Callable[[int, int], CasoV2]] = {
    "continuidad_desborde_ctx": generar_caso_continuidad_desborde,
    "deteccion_texto_ia": generar_caso_deteccion_ia,
    "musica_guitarra": lambda n, s: generar_caso_musica("musica_guitarra", n, s),
    "musica_piano": lambda n, s: generar_caso_musica("musica_piano", n, s),
    "poesia": lambda n, s: generar_caso_hibrido_estructural("poesia", n, s),
    "redaccion_creativa": lambda n, s: generar_caso_hibrido_estructural("redaccion_creativa", n, s),
    "redaccion_patron_autor": lambda n, s: generar_caso_hibrido_estructural("redaccion_patron_autor", n, s),
    "resolucion_dilemas": lambda n, s: generar_caso_hibrido_estructural("resolucion_dilemas", n, s),
    "psicologia_psiquiatria": lambda n, s: generar_caso_hibrido_estructural("psicologia_psiquiatria", n, s),
    "inteligencia_emocional": lambda n, s: generar_caso_hibrido_estructural("inteligencia_emocional", n, s),
}
