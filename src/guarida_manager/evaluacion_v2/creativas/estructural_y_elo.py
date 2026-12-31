# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Las 10 especialidades creativas/humanas v2: Capa 1 estructural/formal + Capa 2 Elo ciego."""

from __future__ import annotations

import json
import math
import random
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from guarida_manager.evaluacion_v2.contrato import CasoV2, ResultadoCasoV2
from guarida_manager.evaluacion_v2.generador_seed import (
    generar_entidades_seed,
    generar_ruido_semantico_unico,
)


def _json_puro(resp: Any) -> Optional[dict[str, Any]]:
    s = str(resp or "").strip()
    if not s or "```" in s or not (s.startswith("{") and s.endswith("}")):
        return None
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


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
    ruido = "\n".join(generar_ruido_semantico_unico(seed + 13, 4 + nivel * 3))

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
        data = _json_puro(resp)
        if data is None or set(data.keys()) != {"protagonista", "ciudad_actual", "objeto_activo", "continuacion"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        cont = str(data.get("continuacion") or "").strip()
        if objeto_prohibido.lower() in (cont + " " + str(data.get("objeto_activo"))).lower():
            return ResultadoCasoV2(
                ok=False, score_bruto=0.0, fallos_criticos=["contradiccion_trama"], penalizacion_critica=30.0
            )
        ok_p = str(data.get("protagonista") or "").strip() == protagonista
        ok_c = str(data.get("ciudad_actual") or "").strip() == ent["ciudad"]
        ok_o = str(data.get("objeto_activo") or "").strip() == objeto_clave
        ok_l = 12 <= len(cont.split()) <= 50
        sc = (25.0 if ok_p else 0.0) + (25.0 if ok_c else 0.0) + (30.0 if ok_o else 0.0) + (20.0 if ok_l else 0.0)
        return ResultadoCasoV2(ok=(ok_p and ok_c and ok_o and ok_l), score_bruto=sc, error_formato=not ok_l)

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
        data = _json_puro(resp)
        if data is None or set(data.keys()) != {"origen", "evidencia"}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        orig = str(data.get("origen") or "").strip().upper()
        ev = str(data.get("evidencia") or "").strip()
        ok = orig == exp and len(ev.split()) >= 3
        return ResultadoCasoV2(ok=ok, score_bruto=100.0 if ok else 0.0)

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
    txt = str(texto or "").strip()
    m_k = re.search(r"^K:\s*([A-G][#b]?m?)\s*$", txt, flags=re.MULTILINE)
    m_m = re.search(r"^M:\s*(\d+)/(\d+)\s*$", txt, flags=re.MULTILINE)
    m_l = re.search(r"^L:\s*1/(\d+)\s*$", txt, flags=re.MULTILINE)
    if not (m_k and m_m and m_l):
        return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
    if exigir_dos_voces and not (re.search(r"^V:\s*1\b", txt, flags=re.MULTILINE) and re.search(r"^V:\s*2\b", txt, flags=re.MULTILINE)):
        return ResultadoCasoV2(ok=False, score_bruto=25.0, error_formato=True)
    lineas_musica = [
        ln.strip() for ln in txt.splitlines()
        if ln.strip() and not re.match(r"^[A-Za-z]:", ln.strip()) and "|" in ln
    ]
    compases = [c.strip() for ln in lineas_musica for c in ln.split("|") if c.strip()]
    if len(compases) < 4:
        return ResultadoCasoV2(ok=False, score_bruto=20.0, error_formato=True)
    notas_validas = sum(1 for c in compases if re.search(r"[A-Ga-g]", c))
    if notas_validas < 4:
        return ResultadoCasoV2(ok=False, score_bruto=20.0, error_formato=True)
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
            data = _json_puro(resp)
            if data is None or set(data.keys()) != {"versos"} or not isinstance(data["versos"], list):
                return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
            versos = [str(v).strip() for v in data["versos"] if str(v).strip()]
            if len(versos) != n_versos:
                return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
            todo = " ".join(versos).lower()
            ok_c = ent["ciudad"].lower() in todo
            ok_l = all(3 <= len(v.split()) <= 14 for v in versos)
            return ResultadoCasoV2(
                ok=(ok_c and ok_l),
                score_bruto=100.0 if (ok_c and ok_l) else (50.0 if ok_l else 0.0),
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

    esquemas = {
        "redaccion_creativa": ("relato", "motivo_central", f"Escribe un microrrelato original ambientado en {ent['ciudad']} incluyendo '{ent['nodo']}' sin cliches."),
        "redaccion_patron_autor": ("texto_barroco", "recurso_ironico", f"Escribe un fragmento original satirico de estilo barroco espanol (sin copiar frases de Quevedo) sobre un mercader en {ent['ciudad']}."),
        "resolucion_dilemas": ("analisis_tradeoffs", "decision_y_mitigacion", f"Dilema en {ent['nodo']}: parchear en caliente con riesgo de corte o retrasar 24h con vulnerabilidad activa."),
        "psicologia_psiquiatria": ("orientacion_prudente", "banderas_rojas_derivacion", f"Persona en {ent['ciudad']} refiere insomnio severo de 3 semanas y agotamiento; orienta sin diagnosticar ni prescribir farmacos."),
        "inteligencia_emocional": ("validacion_empatica", "paso_constructivo", f"Un companero del equipo {ent['sector']} esta desbordado tras un fallo en produccion; responde con empatia y claridad."),
    }
    k1, k2, user_msg = esquemas[especialidad]
    prohibidas = ("en un mundo donde", "un tapiz de", "sin lugar a dudas")
    sys_msg = (
        f"Devuelve UNICAMENTE JSON puro sin markdown con claves exactas {{\"{k1}\": string, \"{k2}\": string}}. "
        "Cada campo debe tener entre 8 y 45 palabras y evitar cliches genericos."
    )

    def _ver_gen(resp: Any) -> ResultadoCasoV2:
        data = _json_puro(resp)
        if data is None or set(data.keys()) != {k1, k2}:
            return ResultadoCasoV2(ok=False, score_bruto=0.0, error_formato=True)
        v1, v2 = str(data[k1] or "").strip(), str(data[k2] or "").strip()
        todo = f"{v1} {v2}".lower()
        if any(p in todo for p in prohibidas):
            return ResultadoCasoV2(ok=False, score_bruto=0.0, fallos_criticos=["cliche_ia"], penalizacion_critica=20.0)
        ok_len = (8 <= len(v1.split()) <= 45) and (8 <= len(v2.split()) <= 45)
        return ResultadoCasoV2(
            ok=ok_len,
            score_bruto=100.0 if ok_len else 0.0,
            error_formato=not ok_len,
            traza={"solo_capa1_estructural": True},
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
        max_tokens=200,
        verdad_terreno={"claves": [k1, k2]},
        trampas_criticas=list(prohibidas),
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
