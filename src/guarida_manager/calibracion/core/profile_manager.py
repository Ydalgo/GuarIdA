"""Gestor de perfiles CAM, clasificacion de tareas e invalidacion por hardware/backend."""

from __future__ import annotations

import re
from typing import Any, Optional


_PATRON_PRECISION = re.compile(
    r"\b("
    r"json|sql|ast|yaml|xml|csv|regex|api|cli|unittest|pytest|"
    r"c[oó]digo|python|javascript|typescript|funci[oó]n|clase|script|"
    r"extrae|extraer|clasifica|clasificar|esquema|schema|bug|error|"
    r"refactor|depura|depurar|verifica|verificar|exacto|estricto|"
    r"cl[ií]nica|cl[ií]nico|diagn[oó]stico|dosis|f[aá]rmaco"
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
    r"eslogan|met[aá]fora|propuestas|innovador|enfoques\s+distintos"
    r")\b",
    re.IGNORECASE,
)


def clasificar_perfil_tarea(
    consulta: str,
    modo_clinico: bool = False,
    tiene_proyecto: bool = False,
) -> str:
    """Clasifica una consulta en uno de los 4 perfiles CAM: precision, equilibrado, creatividad o exploracion."""
    if modo_clinico:
        return "precision"
    texto = (consulta or "").strip()
    if not texto:
        return "equilibrado"
    if _PATRON_PRECISION.search(texto):
        return "precision"
    if _PATRON_EXPLORACION.search(texto):
        return "exploracion"
    if _PATRON_CREATIVIDAD.search(texto):
        return "creatividad"
    if tiene_proyecto and len(texto.split()) <= 12 and ("archivo" in texto.lower() or "fichero" in texto.lower()):
        return "precision"
    return "equilibrado"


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
    def resolver_configuracion_tarea(
        ficha_cam: Optional[dict[str, Any]],
        consulta: str,
        modelo_id: Optional[str] = None,
        version_backend: Optional[str] = None,
        hash_hardware: Optional[str] = None,
        modo_clinico: bool = False,
        tiene_proyecto: bool = False,
    ) -> dict[str, Any]:
        """Devuelve la configuracion de inferencia recomendada para la tarea a partir de la ficha CAM."""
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
                "requiere_recalibracion": True,
                "motivos_recalibracion": motivos,
            }

        perfiles = ficha_cam.get("perfiles_descubiertos") or {}
        perfil = perfiles.get(perfil_id) or perfiles.get("equilibrado") or {}
        limites = ficha_cam.get("limites_detectados") or {}
        temp = float(perfil.get("temperature", 0.35))
        lim_fiabilidad = limites.get("limite_fiabilidad")
        if perfil_id in ("precision", "equilibrado") and lim_fiabilidad is not None:
            temp = min(temp, float(lim_fiabilidad))

        estrategias = ficha_cam.get("estrategias_razonamiento") or {}
        seguridad = ficha_cam.get("seguridad_fiabilidad") or {}
        ctx_mem = ficha_cam.get("contexto_memoria") or {}

        return {
            "aplicado": vigente,
            "perfil_id": perfil_id,
            "etiqueta": str(perfil.get("etiqueta") or perfil_id.capitalize()),
            "temperature": round(temp, 2),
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
