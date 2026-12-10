# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Gestor de perfiles CAM, clasificacion de tareas e invalidacion por hardware/backend."""

from __future__ import annotations

import re
from typing import Any, Optional


_PATRON_MATEMATICAS = re.compile(
    r"\b("
    r"calcula|calcular|c[aá]lculo|ecuaci[oó]n|f[oó]rmula|probabilidad|"
    r"estad[ií]stica|derivada|integral|matriz|l[oó]gica|matem[aá]tica|"
    r"complejidad|big-o|porcentaje|aritm[eé]tica|sumatoria|producto"
    r")\b",
    re.IGNORECASE,
)

_PATRON_PRECISION = re.compile(
    r"\b("
    r"json|sql|ast|yaml|xml|csv|regex|api|cli|unittest|pytest|"
    r"c[oó]digo|python|javascript|typescript|funci[oó]n|clase|script|"
    r"extrae|extraer|clasifica|clasificar|esquema|schema|bug|error|"
    r"refactor|refactoriza|refactorizar|depura|depurar|verifica|verificar|exacto|estricto|"
    r"cl[ií]nica|cl[ií]nico|diagn[oó]stico|dosis|f[aá]rmaco"
    r")\b",
    re.IGNORECASE,
)

_PATRON_ANALISIS = re.compile(
    r"\b("
    r"analiza|analizar|an[aá]lisis|compara|comparar|diagnostica|diagnosticar|"
    r"eval[uú]a|evaluar|resume|resumir|arquitectura|pros\s+y\s+contras|"
    r"auditor[ií]a|explica|explicar|ventajas|desventajas"
    r")\b",
    re.IGNORECASE,
)

_PATRON_EXPLORACION = re.compile(
    r"\b("
    r"explora|explorar|exploraci[oó]n|divergente|experimental|"
    r"hip[oó]tesis|especula|especulativ[oa]|radical|disruptiv[oa]|"
    r"qu[eé]\s+pasar[ií]a\s+si|sin\s+l[ií]mites"
    r")\b",
    re.IGNORECASE,
)

_PATRON_CREATIVIDAD = re.compile(
    r"\b("
    r"lluvia\s+de\s+ideas|brainstorm|creativ[oa]|creatividad|"
    r"alternativas|dise[nñ]a|dise[nñ]ar|dise[nñ]o|historia|cuento|"
    r"eslogan|met[aá]fora|propuestas|innovador|enfoques\s+distintos|"
    r"redacta|redactar|correo|email|informe|documentaci[oó]n|resumen\s+ejecutivo|art[ií]culo"
    r")\b",
    re.IGNORECASE,
)

_CATEGORIA_A_PERFIL_BASE: dict[str, str] = {
    "matematicas": "precision",
    "codigo_refactor": "precision",
    "analisis": "equilibrado",
    "redaccion": "creatividad",
    "exploracion": "exploracion",
    "equilibrado": "equilibrado",
}

_SEPARADOR_HIBRIDO = re.compile(
    r"(?:\n+|;\s*|\b(?:y\s+luego|y\s+despu[eé]s|despu[eé]s|luego|adem[aá]s|por\s+otro\s+lado|finalmente|y\s+tambi[eé]n)\b)",
    re.IGNORECASE,
)


def clasificar_categoria_granular(
    consulta: str,
    modo_clinico: bool = False,
    tiene_proyecto: bool = False,
) -> str:
    """Clasifica una consulta en categoria granular: matematicas, codigo_refactor, analisis, redaccion, exploracion o equilibrado."""
    if modo_clinico:
        return "codigo_refactor" if _PATRON_PRECISION.search(consulta or "") else "matematicas"
    texto = (consulta or "").strip()
    if not texto:
        return "equilibrado"
    if _PATRON_MATEMATICAS.search(texto) and not _PATRON_PRECISION.search(texto):
        return "matematicas"
    if _PATRON_PRECISION.search(texto):
        return "codigo_refactor"
    if _PATRON_EXPLORACION.search(texto):
        return "exploracion"
    if _PATRON_CREATIVIDAD.search(texto):
        return "redaccion"
    if _PATRON_ANALISIS.search(texto):
        return "analisis"
    if tiene_proyecto and len(texto.split()) <= 12 and ("archivo" in texto.lower() or "fichero" in texto.lower()):
        return "codigo_refactor"
    return "equilibrado"


def segmentar_consulta_hibrida(
    consulta: str,
    modo_clinico: bool = False,
    tiene_proyecto: bool = False,
) -> dict[str, Any]:
    """Detecta si una consulta mezcla distintas intenciones y la segmenta por categoria."""
    texto = (consulta or "").strip()
    cat_global = clasificar_categoria_granular(texto, modo_clinico=modo_clinico, tiene_proyecto=tiene_proyecto)
    perfil_global = _CATEGORIA_A_PERFIL_BASE.get(cat_global, "equilibrado")
    if modo_clinico or not texto:
        return {
            "categoria_principal": cat_global,
            "perfil_base": perfil_global,
            "es_hibrida": False,
            "segmentos": [{"texto": texto, "categoria": cat_global, "perfil_base": perfil_global}],
        }

    partes_raw = [p.strip(" ,.") for p in _SEPARADOR_HIBRIDO.split(texto) if p and len(p.strip(" ,.").split()) >= 3]
    if len(partes_raw) < 2:
        return {
            "categoria_principal": cat_global,
            "perfil_base": perfil_global,
            "es_hibrida": False,
            "segmentos": [{"texto": texto, "categoria": cat_global, "perfil_base": perfil_global}],
        }

    segmentos_fusionados: list[dict[str, str]] = []
    for parte in partes_raw:
        cat_p = clasificar_categoria_granular(parte, modo_clinico=False, tiene_proyecto=tiene_proyecto)
        perf_p = _CATEGORIA_A_PERFIL_BASE.get(cat_p, "equilibrado")
        if segmentos_fusionados and segmentos_fusionados[-1]["categoria"] == cat_p:
            segmentos_fusionados[-1]["texto"] = f"{segmentos_fusionados[-1]['texto']}. {parte}"
        else:
            segmentos_fusionados.append({"texto": parte, "categoria": cat_p, "perfil_base": perf_p})

    categorias_distintas = {s["categoria"] for s in segmentos_fusionados}
    es_hibrida = len(segmentos_fusionados) >= 2 and len(categorias_distintas) >= 2
    if not es_hibrida:
        return {
            "categoria_principal": cat_global,
            "perfil_base": perfil_global,
            "es_hibrida": False,
            "segmentos": [{"texto": texto, "categoria": cat_global, "perfil_base": perfil_global}],
        }

    return {
        "categoria_principal": segmentos_fusionados[0]["categoria"],
        "perfil_base": segmentos_fusionados[0]["perfil_base"],
        "es_hibrida": True,
        "segmentos": segmentos_fusionados,
    }


def clasificar_perfil_tarea(
    consulta: str,
    modo_clinico: bool = False,
    tiene_proyecto: bool = False,
) -> str:
    """Clasifica una consulta en uno de los 4 perfiles base CAM: precision, equilibrado, creatividad o exploracion."""
    if modo_clinico:
        return "precision"
    cat = clasificar_categoria_granular(consulta, modo_clinico=False, tiene_proyecto=tiene_proyecto)
    return _CATEGORIA_A_PERFIL_BASE.get(cat, "equilibrado")


def validar_vigencia_ficha(
    ficha_cam: Optional[dict[str, Any]],
    modelo_id: Optional[str] = None,
    version_backend: Optional[str] = None,
    hash_hardware: Optional[str] = None,
) -> tuple[bool, list[str]]:
    """Comprueba si la ficha CAM sigue siendo valida para el modelo, backend y hardware actuales."""
    if not isinstance(ficha_cam, dict) or not ficha_cam.get("perfiles_descubiertos"):
        return False, ["Sin ficha CAM calibrada"]

    motivos: list[str] = []
    mod_ficha = str(ficha_cam.get("modelo_id") or "").strip()
    if modelo_id and mod_ficha and str(modelo_id).strip() != mod_ficha:
        motivos.append(f"Modelo distinto ({mod_ficha} != {modelo_id})")

    ver_ficha = str(ficha_cam.get("version_backend") or "").strip()
    if version_backend and ver_ficha and str(version_backend).strip() != ver_ficha:
        motivos.append(f"Cambio de backend ({ver_ficha} -> {version_backend})")

    hw_ficha = str(ficha_cam.get("hash_hardware") or "").strip()
    if hash_hardware and hw_ficha and str(hash_hardware).strip() != hw_ficha:
        motivos.append(f"Cambio de hardware ({hw_ficha} -> {hash_hardware})")

    return len(motivos) == 0, motivos


class GestorPerfilesCAM:
    """Resuelve dinamicamente el perfil optimo CAM para cada turno o tarea."""

    @staticmethod
    def _resolver_perfil_desde_ficha(
        perfiles: dict[str, Any],
        categoria: str,
        perfil_base: str,
        lim_fiabilidad: Optional[float],
    ) -> tuple[dict[str, Any], float]:
        perfil = perfiles.get(categoria) or perfiles.get(perfil_base) or perfiles.get("equilibrado") or {}
        temp = float(perfil.get("temperature", 0.35))
        if (categoria in ("matematicas", "codigo_refactor", "analisis") or perfil_base in ("precision", "equilibrado")) and lim_fiabilidad is not None:
            temp = min(temp, float(lim_fiabilidad))
        return perfil, round(temp, 2)

    @staticmethod
    def resolver_configuracion_tarea(
        ficha_cam: Optional[dict[str, Any]],
        consulta: str,
        modelo_id: Optional[str] = None,
        version_backend: Optional[str] = None,
        hash_hardware: Optional[str] = None,
        modo_clinico: bool = False,
        tiene_proyecto: bool = False,
    ) -> dict[str, Any]:
        """Devuelve la configuracion de inferencia recomendada para la tarea (incluyendo segmentos hibridos)."""
        analisis_seg = segmentar_consulta_hibrida(
            consulta=consulta,
            modo_clinico=modo_clinico,
            tiene_proyecto=tiene_proyecto,
        )
        cat_principal = analisis_seg["categoria_principal"]
        perfil_id = clasificar_perfil_tarea(
            consulta=consulta,
            modo_clinico=modo_clinico,
            tiene_proyecto=tiene_proyecto,
        )
        vigente, motivos = validar_vigencia_ficha(
            ficha_cam=ficha_cam,
            modelo_id=modelo_id,
            version_backend=version_backend,
            hash_hardware=hash_hardware,
        )
        if not isinstance(ficha_cam, dict) or not ficha_cam.get("perfiles_descubiertos"):
            return {
                "aplicado": False,
                "perfil_id": perfil_id,
                "categoria_tarea": cat_principal,
                "es_hibrida": bool(analisis_seg["es_hibrida"]),
                "segmentos_hibridos": analisis_seg["segmentos"],
                "requiere_recalibracion": True,
                "motivos_recalibracion": motivos,
            }

        perfiles = ficha_cam.get("perfiles_descubiertos") or {}
        limites = ficha_cam.get("limites_detectados") or {}
        lim_fiab = limites.get("limite_fiabilidad")
        perfil, temp = GestorPerfilesCAM._resolver_perfil_desde_ficha(
            perfiles, cat_principal, perfil_id, lim_fiab
        )

        segmentos_resueltos: list[dict[str, Any]] = []
        for seg in analisis_seg["segmentos"]:
            p_seg, t_seg = GestorPerfilesCAM._resolver_perfil_desde_ficha(
                perfiles, seg["categoria"], seg["perfil_base"], lim_fiab
            )
            segmentos_resueltos.append({
                "texto": seg["texto"],
                "categoria": seg["categoria"],
                "perfil_base": seg["perfil_base"],
                "temperature": t_seg,
                "etiqueta": str(p_seg.get("etiqueta") or p_seg.get("nombre") or seg["categoria"].capitalize()),
                "prompt_texto": str(p_seg.get("prompt_texto") or ""),
            })

        estrategias = ficha_cam.get("estrategias_razonamiento") or {}
        seguridad = ficha_cam.get("seguridad_fiabilidad") or {}
        ctx_mem = ficha_cam.get("contexto_memoria") or {}

        return {
            "aplicado": vigente,
            "perfil_id": perfil_id,
            "categoria_tarea": cat_principal,
            "es_hibrida": bool(analisis_seg["es_hibrida"]),
            "segmentos_hibridos": segmentos_resueltos,
            "etiqueta": str(perfil.get("etiqueta") or perfil.get("nombre") or perfil_id.capitalize()),
            "temperature": temp,
            "prompt_id": perfil.get("prompt_id"),
            "prompt_nombre": perfil.get("prompt_nombre"),
            "prompt_texto": str(perfil.get("prompt_texto") or ""),
            "sampling": perfil.get("sampling") or "default",
            "mejor_sampling": dict(ficha_cam.get("mejor_sampling") or {}),
            "estrategia_razonamiento": str(estrategias.get("estrategia_ganadora") or "directo"),
            "riesgo_seguridad": str(seguridad.get("riesgo_seguridad") or "desconocido"),
            "lost_in_middle_riesgo": str(ctx_mem.get("lost_in_middle_riesgo") or "desconocido"),
            "requiere_recalibracion": not vigente,
            "motivos_recalibracion": motivos,
        }
