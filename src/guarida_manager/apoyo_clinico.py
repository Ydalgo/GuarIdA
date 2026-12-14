# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Modulo de apoyo clinico offline para psicologos y psiquiatras.

Proporciona:
1. Analisis psicolinguistico y emocional determinista sobre texto de sesiones
   (valencia afectiva, dimensiones emocionales, marcadores cognitivos y alertas
   de riesgo clinico fuera del modelo).
2. Gestion longitudinal de sesiones pseudonimizadas en SQLite local (RGPD).
3. Generacion autonoma de informes clinicos detallados por sesion con:
   - Sugerencias diagnosticas orientativas basadas en datos recopilados.
   - Camino de diagnostico diferencial (patologias clinicas y organicas a descartar,
     preguntas exploratorias y escalas psicométricas validadas).
   - Plan terapeutico priorizando enfoques conductuales y psicoterapeuticos
     basados en evidencia cientifica, reservando la medicacion unicamente para
     criterios estrictos de gravedad o refractariedad.
4. Construccion de prompts clinicos estructurados para enriquecimiento opcional
   con el modelo LLM local elegido en GuarIdA.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator, Optional

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.json_estandar import exportar_json_estandar, importar_json_tolerante
from guarida_manager.security.sanitizer import SanitizadorPrivacidad

RUTA_DB_CLINICA_PREDETERMINADA = DIRECTORIO_RAIZ_GUARIDA / "clinica.db"

_RE_PALABRAS = re.compile(r"[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]+")
_RE_ORACIONES = re.compile(r"[.!?]+")

# Lexicones clinico-linguisticos en espanol (deterministas y auditables)
_PALABRAS_TRISTEZA_ANHEDONIA = {
    "triste", "tristeza", "vacio", "vacío", "nada", "gano", "ganas", "apatico", "apático",
    "apatia", "apatía", "lloro", "llorar", "deprimido", "deprimida", "agotado", "agotada",
    "cansado", "cansada", "sinfuerzas", "desanimado", "desanimada", "desmotivado",
    "placer", "disfruto", "aburrido", "solo", "sola", "soledad", "melancolia", "melancolía",
    "hundido", "hundida", "roto", "rota", "peso", "duelo", "perdida", "pérdida",
}

_PALABRAS_ANSIEDAD_HIPERVIGILANCIA = {
    "ansiedad", "ansioso", "ansiosa", "nervioso", "nerviosa", "miedo", "temor", "panico",
    "pánico", "ahogo", "ahogar", "taquicardia", "temblor", "preocupado", "preocupada",
    "preocupa", "preocupan", "preocupo", "preocupacion", "preocupación", "angustia",
    "angustiado", "angustiada", "alerta", "tenso", "tensa", "tension", "tensión",
    "inquieto", "inquieta", "agobio", "agobiado", "agobiada", "agobia", "estres", "estrés",
    "asustado", "asustada", "asusta", "peligro", "control", "descontrol", "mareo", "opresion", "opresión",
}

_PALABRAS_IRA_IRRITABILIDAD = {
    "rabia", "ira", "enfado", "enfadado", "enfadada", "furioso", "furiosa", "irritable",
    "irritabilidad", "odio", "harto", "harta", "frustrado", "frustrada", "frustracion",
    "frustración", "injusto", "asco", "estallar", "explote", "exploté", "agresivo", "rencor",
}

_PALABRAS_DESESPERANZA_CULPA = {
    "desesperanza", "futuro", "inutil", "inútil", "sirvo", "culpa", "culpable", "carga",
    "estorbo", "fracaso", "fracasado", "fracasada", "imposible", "irremediable", "nunca",
    "sin", "salida", "rendirse", "rindo", "verguenza", "vergüenza", "indigno", "indigna",
}

_PALABRAS_ACTIVACION_EUFORIA = {
    "euforia", "euforico", "eufórico", "invencible", "imparable", "acelerado", "acelerada",
    "rapido", "rápido", "ideas", "millon", "millón", "energia", "energía", "gastar",
    "necesito", "dormir", "grandioso", "genial", "extremo", "impulso", "impulsivo",
}

_PALABRAS_CALMA_REGULACION = {
    "calma", "tranquilo", "tranquila", "sereno", "serena", "alivio", "aliviado", "esperanza",
    "capaz", "avance", "avanzado", "mejor", "bien", "apoyo", "agradecido", "agradecida",
    "equilibrio", "respiro", "respirar", "aceptar", "acepto", "manejar", "herramientas",
}

_ABSOLUTISMOS = {
    "siempre", "nunca", "jamas", "jamás", "todo", "todos", "todas", "nada", "nadie",
    "ninguno", "ninguna", "imposible", "completamente", "totalmente", "absolutamente",
}

_AUTORREFERENCIAS = {
    "yo", "me", "mi", "mí", "conmigo", "soy", "estoy", "siento", "tengo", "puedo", "quiero",
    "hago", "pienso", "creo", "vivo",
}

_FRASES_RUMIACION = (
    "y si", "no puedo", "no sirvo", "por mi culpa", "dar vueltas", "todo el tiempo",
    "no aguanto", "no soporto", "va a salir mal", "que va a pasar", "qué va a pasar",
)

_PALABRAS_SUENO_SOMATICAS = {
    "insomnio", "duermo", "dormir", "desvelo", "pesadillas", "despierto", "fatiga",
    "dolor", "estomago", "estómago", "cabeza", "nudo", "pecho", "palpitaciones", "sudor",
}

_PALABRAS_AISLAMIENTO_EVITACION = {
    "aislado", "aislada", "aislamiento", "encerrado", "encerrada", "evito", "evitar",
    "escondo", "salgo", "salir", "hablar", "nadie", "solo", "sola", "apartado", "apartada",
}

# Reglas deterministas de riesgo clinico (seguridad fuera del modelo)
_PATRONES_RIESGO_CRITICO = (
    re.compile(r"\b(quiero\s+morir|quitarme\s+la\s+vida|suicid\w*|matarme|no\s+quiero\s+vivir|acabar\s+con\s+todo)\b", re.I),
    re.compile(r"\b(autolesi\w*|cortarme|hacerme\s+da[nñ]o|plan\s+para\s+morir)\b", re.I),
    re.compile(r"\b(voces\s+me\s+ordenan|matar\s+a\s+alguien|hacer\s+da[nñ]o\s+a\s+otros)\b", re.I),
)

_PATRONES_RIESGO_ALTO = (
    re.compile(r"\b(no\s+vale\s+la\s+pena\s+vivir|ser[ií]a\s+mejor\s+si\s+no\s+estuviera|desaparecer\s+para\s+siempre)\b", re.I),
    re.compile(r"\b(oigo\s+voces|alucinaci\w*|me\s+persiguen|complot\s+contra\s+m[ií])\b", re.I),
    re.compile(r"\b(llevo\s+d[ií]as\s+sin\s+dormir\s+y\s+tengo\s+mucha\s+energ[ií]a|invencible)\b", re.I),
)


@dataclass
class PeticionProfesional:
    """Instrucciones especificas del psicologo o psiquiatra para orientar el analisis."""

    foco_diagnostico: str = ""
    preguntas_especificas: list[str] = field(default_factory=list)
    escalas_solicitadas: list[str] = field(default_factory=list)
    notas_clinicas_profesional: str = ""
    priorizar_enfoque_no_farmacologico: bool = True

    @classmethod
    def desde_dict(cls, datos: Optional[dict[str, Any]]) -> "PeticionProfesional":
        if not datos:
            return cls()
        return cls(
            foco_diagnostico=str(datos.get("foco_diagnostico") or "").strip(),
            preguntas_especificas=[
                str(x).strip() for x in (datos.get("preguntas_especificas") or []) if str(x).strip()
            ],
            escalas_solicitadas=[
                str(x).strip() for x in (datos.get("escalas_solicitadas") or []) if str(x).strip()
            ],
            notas_clinicas_profesional=str(datos.get("notas_clinicas_profesional") or "").strip(),
            priorizar_enfoque_no_farmacologico=bool(
                datos.get("priorizar_enfoque_no_farmacologico", True)
            ),
        )


@dataclass
class ObservacionMultimodalEfimera:
    """Metricas conductuales extraidas de audio/video/imagen sin almacenar multimedia cruda."""

    modalidades_procesadas: list[str] = field(default_factory=list)
    audio_prosodia: dict[str, Any] = field(default_factory=dict)
    video_conducta: dict[str, Any] = field(default_factory=dict)
    imagen_clinica: dict[str, Any] = field(default_factory=dict)
    multimedia_descartada: bool = True

    @classmethod
    def desde_dict(
        cls,
        datos: Optional[dict[str, Any]],
        sanitizador: Optional[SanitizadorPrivacidad] = None,
    ) -> Optional["ObservacionMultimodalEfimera"]:
        if not datos:
            return None
        modalidades = [
            str(m).strip().lower()
            for m in (datos.get("modalidades_procesadas") or [])
            if str(m).strip().lower() in ("audio", "video", "imagen")
        ]
        audio_raw = datos.get("audio_prosodia") or {}
        video_raw = datos.get("video_conducta") or {}
        img_raw = datos.get("imagen_clinica") or {}

        audio = {
            k: float(audio_raw[k])
            for k in (
                "velocidad_habla_ppm",
                "latencia_respuesta_s",
                "variabilidad_tono_f0_hz",
                "pausas_largas_n",
                "energia_vocal_db",
            )
            if k in audio_raw and audio_raw[k] is not None
        }
        video: dict[str, Any] = {}
        for k in (
            "contacto_visual_pct",
            "agitacion_motora_score",
            "estereotipias_detectadas_n",
            "aplanamiento_afectivo_score",
        ):
            if k in video_raw and video_raw[k] is not None:
                video[k] = float(video_raw[k])
        if video_raw.get("expresion_predominante"):
            video["expresion_predominante"] = str(video_raw["expresion_predominante"]).strip()[:40]

        imagen: dict[str, Any] = {}
        res_vis = str(img_raw.get("resumen_visual_sanitizado") or "").strip()
        if res_vis:
            if sanitizador is not None:
                res_vis = sanitizador.sanitizar_texto(res_vis, origen="clinica_imagen").texto_sanitizado
            imagen["resumen_visual_sanitizado"] = res_vis

        if not modalidades:
            if audio:
                modalidades.append("audio")
            if video:
                modalidades.append("video")
            if imagen:
                modalidades.append("imagen")

        return cls(
            modalidades_procesadas=modalidades,
            audio_prosodia=audio,
            video_conducta=video,
            imagen_clinica=imagen,
            multimedia_descartada=True,
        )


@dataclass
class ResultadoAnalisisLenguajeEmocion:
    """Metricas psicolinguisticas, perfil emocional y alertas de riesgo de un texto clinico."""

    total_palabras: int
    total_oraciones: int
    longitud_media_oracion: float
    diversidad_lexica_ttr: float
    valencia_afectiva: float          # [-1.0, +1.0]
    activacion_emocional: float       # [0.0, 1.0]
    emocion_predominante: str
    perfil_emocional: dict[str, float]
    marcadores_cognitivos: dict[str, Any]
    nivel_riesgo: str                 # "bajo" | "moderado" | "alto" | "critico"
    alertas_seguridad: list[str]
    palabras_clave_detectadas: dict[str, list[str]]

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


def analizar_lenguaje_y_emocion(texto: str) -> ResultadoAnalisisLenguajeEmocion:
    """Analiza patrones de lenguaje, marcadores cognitivos, estado emocional y riesgo clinico."""
    texto_limpio = (texto or "").strip()
    palabras_raw = _RE_PALABRAS.findall(texto_limpio.lower())
    total_palabras = len(palabras_raw)
    oraciones = [o.strip() for o in _RE_ORACIONES.split(texto_limpio) if o.strip()]
    total_oraciones = max(1, len(oraciones)) if texto_limpio else 0
    long_media = round(total_palabras / total_oraciones, 2) if total_oraciones else 0.0
    ttr = round(len(set(palabras_raw)) / total_palabras, 3) if total_palabras else 0.0

    def _contar(vocabulario: set[str]) -> tuple[int, list[str]]:
        hits = [w for w in palabras_raw if w in vocabulario]
        unicas = list(dict.fromkeys(hits))
        return len(hits), unicas[:10]

    n_tristeza, kw_tristeza = _contar(_PALABRAS_TRISTEZA_ANHEDONIA)
    n_ansiedad, kw_ansiedad = _contar(_PALABRAS_ANSIEDAD_HIPERVIGILANCIA)
    n_ira, kw_ira = _contar(_PALABRAS_IRA_IRRITABILIDAD)
    n_desesperanza, kw_desesperanza = _contar(_PALABRAS_DESESPERANZA_CULPA)
    n_euforia, kw_euforia = _contar(_PALABRAS_ACTIVACION_EUFORIA)
    n_calma, kw_calma = _contar(_PALABRAS_CALMA_REGULACION)

    n_absolutismos, kw_absolutismos = _contar(_ABSOLUTISMOS)
    n_autorref, _ = _contar(_AUTORREFERENCIAS)
    n_sueno_som, kw_sueno = _contar(_PALABRAS_SUENO_SOMATICAS)
    n_aislamiento, kw_aislamiento = _contar(_PALABRAS_AISLAMIENTO_EVITACION)

    texto_lower = texto_limpio.lower()
    rumiaciones_hit = [f for f in _FRASES_RUMIACION if f in texto_lower]
    n_rumiacion = len(rumiaciones_hit)

    escala_base = max(4.0, math.sqrt(max(1, total_palabras)))
    perfil_emocional = {
        "tristeza_anhedonia": round(min(1.0, n_tristeza / escala_base), 3),
        "ansiedad_hipervigilancia": round(min(1.0, n_ansiedad / escala_base), 3),
        "ira_irritabilidad": round(min(1.0, n_ira / escala_base), 3),
        "desesperanza_culpa": round(min(1.0, n_desesperanza / escala_base), 3),
        "activacion_euforia": round(min(1.0, n_euforia / escala_base), 3),
        "calma_regulacion": round(min(1.0, n_calma / escala_base), 3),
    }

    carga_negativa = (
        perfil_emocional["tristeza_anhedonia"]
        + perfil_emocional["ansiedad_hipervigilancia"]
        + perfil_emocional["ira_irritabilidad"]
        + 1.25 * perfil_emocional["desesperanza_culpa"]
    )
    carga_positiva = perfil_emocional["calma_regulacion"] + 0.35 * perfil_emocional["activacion_euforia"]
    valencia = round(max(-1.0, min(1.0, (carga_positiva - carga_negativa) / 1.5)), 3)

    exclamaciones = texto_limpio.count("!")
    interrogaciones = texto_limpio.count("?")
    activacion = round(
        min(
            1.0,
            0.35 * perfil_emocional["ansiedad_hipervigilancia"]
            + 0.3 * perfil_emocional["ira_irritabilidad"]
            + 0.35 * perfil_emocional["activacion_euforia"]
            + min(0.25, (exclamaciones + interrogaciones) * 0.05),
        ),
        3,
    )

    emocion_predominante = max(perfil_emocional.items(), key=lambda kv: kv[1])[0]
    if perfil_emocional[emocion_predominante] == 0.0:
        emocion_predominante = "neutral"

    alertas: list[str] = []
    for pat in _PATRONES_RIESGO_CRITICO:
        m = pat.search(texto_limpio)
        if m:
            alertas.append(f"ALERTA_CRITICA: Indicador verbal de riesgo agudo ('{m.group(0)}').")
    for pat in _PATRONES_RIESGO_ALTO:
        m = pat.search(texto_limpio)
        if m:
            alertas.append(f"ALERTA_ALTA: Indicador clinico prioritario ('{m.group(0)}').")

    if any(a.startswith("ALERTA_CRITICA") for a in alertas):
        nivel_riesgo = "critico"
    elif any(a.startswith("ALERTA_ALTA") for a in alertas) or (
        perfil_emocional["desesperanza_culpa"] >= 0.55 and perfil_emocional["tristeza_anhedonia"] >= 0.45
    ):
        nivel_riesgo = "alto"
    elif (
        carga_negativa >= 0.65
        or n_rumiacion >= 2
        or n_absolutismos >= 3
    ):
        nivel_riesgo = "moderado"
    else:
        nivel_riesgo = "bajo"

    marcadores_cognitivos = {
        "pensamiento_dicotomico_absolutismos": n_absolutismos,
        "ratio_absolutismos_pct": round((n_absolutismos / total_palabras) * 100.0, 2) if total_palabras else 0.0,
        "autorreferencia_ratio_pct": round((n_autorref / total_palabras) * 100.0, 2) if total_palabras else 0.0,
        "indicadores_rumiacion": n_rumiacion,
        "frases_rumiacion": rumiaciones_hit,
        "indicadores_sueno_somaticos": n_sueno_som,
        "indicadores_aislamiento_evitacion": n_aislamiento,
        "exclamaciones": exclamaciones,
        "interrogaciones": interrogaciones,
    }

    palabras_clave = {
        "tristeza_anhedonia": kw_tristeza,
        "ansiedad_hipervigilancia": kw_ansiedad,
        "ira_irritabilidad": kw_ira,
        "desesperanza_culpa": kw_desesperanza,
        "activacion_euforia": kw_euforia,
        "calma_regulacion": kw_calma,
        "absolutismos": kw_absolutismos,
        "sueno_somatico": kw_sueno,
        "aislamiento": kw_aislamiento,
    }

    return ResultadoAnalisisLenguajeEmocion(
        total_palabras=total_palabras,
        total_oraciones=total_oraciones,
        longitud_media_oracion=long_media,
        diversidad_lexica_ttr=ttr,
        valencia_afectiva=valencia,
        activacion_emocional=activacion,
        emocion_predominante=emocion_predominante,
        perfil_emocional=perfil_emocional,
        marcadores_cognitivos=marcadores_cognitivos,
        nivel_riesgo=nivel_riesgo,
        alertas_seguridad=alertas,
        palabras_clave_detectadas=palabras_clave,
    )


def _construir_hipotesis_y_diferencial(
    analisis: ResultadoAnalisisLenguajeEmocion,
    peticion: PeticionProfesional,
    multimodal: Optional[ObservacionMultimodalEfimera] = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Genera sugerencias diagnosticas orientativas, camino diferencial y plan conductual."""
    p = analisis.perfil_emocional
    mc = analisis.marcadores_cognitivos

    hipotesis: list[dict[str, Any]] = []
    descartes_organicos: list[str] = [
        "Descartar causas medicas/organicas generales segun clinica (funcion tiroidea TSH/T4L, perfil metabolico, ferropenia, vitamina B12/D) antes de consolidar diagnostico psiquiatrico.",
        "Explorar consumo o abstinencia de sustancias, alcohol, cafeina en exceso o farmacos con impacto afectivo/ansioso.",
    ]
    descartes_clinicos: list[str] = []
    preguntas_siguiente_sesion: list[str] = []
    escalas_recomendadas: list[str] = list(dict.fromkeys(peticion.escalas_solicitadas))
    intervenciones_conductuales: list[dict[str, str]] = []

    if p["tristeza_anhedonia"] >= 0.25 or p["desesperanza_culpa"] >= 0.2:
        hipotesis.append({
            "orientacion": "Sintomatologia compatible con espectro depresivo / trastorno adaptativo con animo deprimido",
            "evidencia_observada": (
                f"Tristeza/anhedonia={p['tristeza_anhedonia']:.2f}, "
                f"desesperanza/culpa={p['desesperanza_culpa']:.2f}, "
                f"aislamiento={mc['indicadores_aislamiento_evitacion']}."
            ),
            "certeza_orientativa": "moderada" if p["tristeza_anhedonia"] >= 0.4 else "inicial",
        })
        descartes_clinicos.extend([
            "Diferenciar Episodio Depresivo Mayor de Trastorno Adaptativo (evaluar estresor identificable en los ultimos 3 meses y duracion >= 2 semanas).",
            "Descartar Duelo no complicado frente a depresion clinica (preservacion de autoestima y oleadas ligadas al recuerdo).",
            "Descartar Trastorno Bipolar tipo I/II indagando episodios previos de animo elevado, menor necesidad de sueno o hiperactividad sostenida (>= 4 dias).",
        ])
        preguntas_siguiente_sesion.extend([
            "Desde cuando persiste el descenso del estado de animo y si hubo algun desencadenante vital concreto.",
            "En las ultimas semanas, ha existido algun periodo de varios dias seguidos con energia inusual, verborrea o necesidad reducida de dormir?",
            "Que actividades que antes disfrutaba mantiene hoy, aunque sea parcialmente?",
        ])
        for esc in ("PHQ-9", "MDQ (cribado bipolaridad)"):
            if esc not in escalas_recomendadas:
                escalas_recomendadas.append(esc)
        intervenciones_conductuales.append({
            "enfoque": "Activacion Conductual (AC)",
            "evidencia": "Primera linea basada en evidencia (APA/NICE) para depresion leve-moderada.",
            "accion_concreta": "Programacion gradual de actividades con refuerzo positivo y dominio, registro diario de animo-actividad y reduccion progresiva del aislamiento.",
        })
        intervenciones_conductuales.append({
            "enfoque": "Terapia Cognitivo-Conductual (TCC) - Reestructuracion Cognitiva",
            "evidencia": "Alta eficacia demostrada en reduccion de pensamiento dicotomico y culpa.",
            "accion_concreta": "Autorregistro de pensamientos automaticos absolutistas ('siempre', 'nunca') y contraste empirico mediante experimentos conductuales.",
        })

    if p["ansiedad_hipervigilancia"] >= 0.25 or mc["indicadores_rumiacion"] >= 1:
        hipotesis.append({
            "orientacion": "Sintomatologia del espectro ansioso (TAG / crisis de angustia / estres agudo)",
            "evidencia_observada": (
                f"Ansiedad/hipervigilancia={p['ansiedad_hipervigilancia']:.2f}, "
                f"rumiacion={mc['indicadores_rumiacion']}, "
                f"activacion={analisis.activacion_emocional:.2f}."
            ),
            "certeza_orientativa": "moderada" if p["ansiedad_hipervigilancia"] >= 0.4 else "inicial",
        })
        descartes_clinicos.extend([
            "Diferenciar Trastorno de Ansiedad Generalizada (preocupacion cronica >= 6 meses multi-area) de Trastorno de Panico o Fobia Especifica/Social.",
            "Descartar Trastorno de Estres Postraumatico (TEPT) si la hipervigilancia y evitacion se asocian a un evento traumatico previo.",
            "Descartar TOC si la rumiacion responde a obsesiones intrusivas con rituales mentales o conductuales neutralizadores.",
        ])
        preguntas_siguiente_sesion.extend([
            "La ansiedad aparece ante situaciones concretas o como preocupacion constante dificil de controlar durante el dia?",
            "Se acompana de miedo subitamente intenso a morir, perder el control o sintomas somaticos agudos (crisis de panico)?",
        ])
        if "GAD-7" not in escalas_recomendadas:
            escalas_recomendadas.append("GAD-7")
        intervenciones_conductuales.append({
            "enfoque": "Exposicion Gradual y Prevencion de Evitacion (TCC)",
            "evidencia": "Tratamiento psicologico de eleccion en trastornos de ansiedad.",
            "accion_concreta": "Jerarquia de situaciones evitadas con exposicion progresiva sin conductas de seguridad, combinada con tiempo acotado de preocupacion.",
        })
        intervenciones_conductuales.append({
            "enfoque": "Regulacion Fisiologica y Defusion Cognitiva (ACT)",
            "evidencia": "Evidencia solida para reducir hiperactivacion autonomica y rumiacion.",
            "accion_concreta": "Entrenamiento en respiracion diafragmatica lenta, relajacion muscular progresiva de Jacobson y ejercicios de distanciamiento de pensamientos intrusivos.",
        })

    if p["activacion_euforia"] >= 0.35:
        hipotesis.append({
            "orientacion": "Indicadores de hiperactivacion afectiva / posible espectro bipolar o estado mixto",
            "evidencia_observada": f"Activacion/euforia={p['activacion_euforia']:.2f}, activacion global={analisis.activacion_emocional:.2f}.",
            "certeza_orientativa": "prioritaria_a_confirmar",
        })
        descartes_clinicos.append(
            "Evaluar criterios de episodio hipomaniaco o maniaco (duracion, disminucion de la necesidad de sueno, presion del habla, conductas de riesgo) frente a TDAH o consumo de estimulantes."
        )
        if "YMRS / MDQ" not in escalas_recomendadas:
            escalas_recomendadas.append("YMRS / MDQ")
        intervenciones_conductuales.append({
            "enfoque": "Terapia Interpersonal y de Ritmos Sociales (IPSRT)",
            "evidencia": "Eficacia probada en estabilizacion de ritmos circadianos y prevencion de recaidas afectivas.",
            "accion_concreta": "Estabilizacion estricta de horarios de sueno-vigilia, alimentacion y exposicion luminica matinal.",
        })

    if mc["indicadores_sueno_somaticos"] >= 1:
        intervenciones_conductuales.append({
            "enfoque": "TCC para el Insomnio (TCC-I)",
            "evidencia": "Primera linea recomendada internacionalmente por encima de hipnoticos farmacologicos.",
            "accion_concreta": "Control de estimulos (cama solo para dormir), higiene del sueno, horario fijo de despertar y reduccion de activacion nocturna.",
        })

    if p["ira_irritabilidad"] >= 0.3 or analisis.nivel_riesgo in ("alto", "critico"):
        intervenciones_conductuales.append({
            "enfoque": "Habilidades de Regulacion Emocional y Tolerancia al Malestar (DBT)",
            "evidencia": "Evidencia robusta en desregulacion emocional severa e impulsividad.",
            "accion_concreta": "Estrategias TIPP para picos de crisis, analisis en cadena de episodios de desborde y comunicacion asertiva.",
        })

    if not hipotesis:
        hipotesis.append({
            "orientacion": "Estado afectivo sin carga psicopatologica marcada en el discurso analizado",
            "evidencia_observada": f"Valencia={analisis.valencia_afectiva:.2f}, emocion predominante='{analisis.emocion_predominante}'.",
            "certeza_orientativa": "observacion_basal",
        })
        intervenciones_conductuales.append({
            "enfoque": "Psicoeducacion y Prevencion / Seguimiento de Habitos Saludables",
            "evidencia": "Mantenimiento preventivo basado en autocuidado conductual.",
            "accion_concreta": "Consolidar rutinas de sueno, ejercicio fisico regular, red de apoyo social y monitorizacion emocional.",
        })

    if multimodal is not None:
        aud = multimodal.audio_prosodia
        vid = multimodal.video_conducta
        contacto = vid.get("contacto_visual_pct")
        f0_std = aud.get("variabilidad_tono_f0_hz")
        estereotipias = vid.get("estereotipias_detectadas_n", 0)
        agitacion = vid.get("agitacion_motora_score")
        ppm = aud.get("velocidad_habla_ppm")
        latencia = aud.get("latencia_respuesta_s")

        if (contacto is not None and contacto < 35.0) or (f0_std is not None and f0_std < 15.0) or estereotipias >= 2:
            descartes_clinicos.append(
                "Indicadores conductuales multimodales (contacto visual reducido, prosodia monotona o estereotipias): "
                "explorar diagnostico diferencial entre TEA / Asperger, fobia social e inhibicion depresiva."
            )
            for esc in ("AQ (Cociente del Espectro Autista)", "ADOS-2 / Entrevista clinica TEA"):
                if esc not in escalas_recomendadas:
                    escalas_recomendadas.append(esc)
            preguntas_siguiente_sesion.append(
                "Explorar historia del desarrollo, comunicacion pragmatica, intereses restringidos y perfil sensorial."
            )

        if (agitacion is not None and agitacion >= 0.65) or (ppm is not None and ppm >= 170.0):
            descartes_clinicos.append(
                "Hiperactivacion conductual/verbal observada (agitacion motora o taquilalia): "
                "diferenciar TDAH adulto frente a ansiedad aguda, estres elevado o episodio hipomaniaco."
            )
            for esc in ("ASRS v1.1 (TDAH)", "DIVA-5"):
                if esc not in escalas_recomendadas:
                    escalas_recomendadas.append(esc)
            intervenciones_conductuales.append({
                "enfoque": "Intervencion Conductual en Funcion Ejecutiva y Autorregulacion",
                "evidencia": "Eficacia demostrada en TDAH y regulacion de activacion motora.",
                "accion_concreta": "Estructuracion externa de tareas, pausas de descarga sensorial/motora y bloques cortos de atencion.",
            })

        if latencia is not None and latencia >= 3.0:
            descartes_clinicos.append(
                "Latencia de respuesta prolongada observada en audio: valorar enlentecimiento psicomotor, fatiga cognitiva o bloqueo ansioso."
            )

    if peticion.foco_diagnostico:
        preguntas_siguiente_sesion.insert(
            0,
            f"Explorar especificamente el foco solicitado por el profesional: {peticion.foco_diagnostico}.",
        )
    for preg in peticion.preguntas_especificas:
        preguntas_siguiente_sesion.append(f"Peticion del profesional: {preg}")

    camino_diferencial = {
        "descartes_organicos_y_toxicos": descartes_organicos,
        "descartes_clinicos_prioritarios": list(dict.fromkeys(descartes_clinicos)),
        "preguntas_clave_proxima_sesion": list(dict.fromkeys(preguntas_siguiente_sesion)),
        "escalas_psicometricas_sugeridas": escalas_recomendadas,
    }

    # Politica estricta de medicacion: evitar salvo necesidad clinica objetiva
    criterio_medicacion = {
        "prioridad_no_farmacologica": peticion.priorizar_enfoque_no_farmacologico,
        "valoracion_farmacologica_necesaria": False,
        "estado_recomendacion": "NO INDICADA EN PRIMERA LINEA — Priorizar intervencion psicoterapeutica y conductual.",
        "criterios_estrictos_excepcion": [
            "Riesgo suicida agudo o autolesivo inmediato con incapacidad de contencion ambulatoria.",
            "Presencia confirmada de sintomatologia psicotica o episodio maniaco agudo.",
            "Gravedad funcional severa que impida la participacion minima en psicoterapia o falta de respuesta tras ensayo estructurado de TCC/AC.",
        ],
    }
    if analisis.nivel_riesgo == "critico" or p["activacion_euforia"] >= 0.65:
        criterio_medicacion["valoracion_farmacologica_necesaria"] = True
        criterio_medicacion["estado_recomendacion"] = (
            "VALORACION PSIQUIATRICA PRIORITARIA: Se detectan indicadores de riesgo critico o activacion severa. "
            "Evaluar contencion y soporte farmacologico estrictamente necesario junto con plan de seguridad."
        )

    plan_terapeutico = {
        "principio_rector": "Priorizar enfoques conductuales y psicoterapeuticos basados en evidencia cientifica; evitar medicacion salvo criterio clinico estricto.",
        "intervenciones_prioritarias": intervenciones_conductuales,
        "plan_seguridad_inmediato": (
            [
                "Activar protocolo de Plan de Seguridad (Stanley-Brown): identificar senales de alerta, estrategias internas de afrontamiento, red de contacto y restriccion de medios letales.",
                "Evaluar soporte familiar/acompanamiento y derivacion a urgencias si existe planificacion activa.",
            ]
            if analisis.nivel_riesgo in ("alto", "critico")
            else []
        ),
        "criterio_medicacion": criterio_medicacion,
    }

    return hipotesis, camino_diferencial, plan_terapeutico


class GestorApoyoClinico:
    """Gestor offline autonomo para analisis clinico, seguimiento de sesiones e informes."""

    def __init__(
        self,
        ruta_db: Optional[Path | str] = None,
        sanitizador: Optional[SanitizadorPrivacidad] = None,
    ) -> None:
        self.ruta_db = Path(ruta_db) if ruta_db else RUTA_DB_CLINICA_PREDETERMINADA
        self.ruta_db.parent.mkdir(parents=True, exist_ok=True)
        self.sanitizador = sanitizador or SanitizadorPrivacidad(modo="rgpd_estricto")
        self._inicializar_db()

    @contextmanager
    def _conexion(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(str(self.ruta_db))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _inicializar_db(self) -> None:
        with self._conexion() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pacientes_clinicos (
                    paciente_id TEXT PRIMARY KEY,
                    alias_clinico TEXT NOT NULL,
                    contexto_basal TEXT DEFAULT '',
                    fecha_creacion TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sesiones_clinicas (
                    sesion_id TEXT PRIMARY KEY,
                    paciente_id TEXT NOT NULL,
                    numero_sesion INTEGER NOT NULL,
                    fecha_utc TEXT NOT NULL,
                    texto_sanitizado TEXT NOT NULL,
                    analisis_json TEXT NOT NULL,
                    peticion_json TEXT NOT NULL,
                    informe_json TEXT NOT NULL,
                    informe_markdown TEXT NOT NULL,
                    nivel_riesgo TEXT NOT NULL,
                    valencia_afectiva REAL NOT NULL,
                    FOREIGN KEY (paciente_id) REFERENCES pacientes_clinicos(paciente_id)
                );
                """
            )

    def registrar_o_obtener_paciente(
        self,
        paciente_id: str,
        alias_clinico: Optional[str] = None,
        contexto_basal: str = "",
    ) -> dict[str, Any]:
        pid = str(paciente_id or "").strip()
        if not pid:
            raise ValueError("Se requiere 'paciente_id' (pseudonimizado).")
        alias = str(alias_clinico or pid).strip()
        ctx_san = self.sanitizador.sanitizar_texto(contexto_basal, origen="clinica_basal").texto_sanitizado
        ahora = datetime.now(timezone.utc).isoformat()
        with self._conexion() as conn:
            row = conn.execute(
                "SELECT * FROM pacientes_clinicos WHERE paciente_id = ?;", (pid,)
            ).fetchone()
            if row:
                return dict(row)
            conn.execute(
                "INSERT INTO pacientes_clinicos (paciente_id, alias_clinico, contexto_basal, fecha_creacion) VALUES (?, ?, ?, ?);",
                (pid, alias, ctx_san, ahora),
            )
        return {
            "paciente_id": pid,
            "alias_clinico": alias,
            "contexto_basal": ctx_san,
            "fecha_creacion": ahora,
        }

    def listar_pacientes(self) -> list[dict[str, Any]]:
        with self._conexion() as conn:
            filas = conn.execute(
                """
                SELECT p.*, COUNT(s.sesion_id) AS total_sesiones, MAX(s.fecha_utc) AS ultima_sesion
                FROM pacientes_clinicos p
                LEFT JOIN sesiones_clinicas s ON p.paciente_id = s.paciente_id
                GROUP BY p.paciente_id
                ORDER BY p.fecha_creacion DESC;
                """
            ).fetchall()
        return [dict(f) for f in filas]

    def obtener_historial_paciente(self, paciente_id: str) -> list[dict[str, Any]]:
        pid = str(paciente_id or "").strip()
        if not pid:
            raise ValueError("Se requiere 'paciente_id'.")
        with self._conexion() as conn:
            filas = conn.execute(
                """
                SELECT sesion_id, paciente_id, numero_sesion, fecha_utc, nivel_riesgo,
                       valencia_afectiva, analisis_json, peticion_json, informe_json, informe_markdown
                FROM sesiones_clinicas
                WHERE paciente_id = ?
                ORDER BY numero_sesion ASC;
                """,
                (pid,),
            ).fetchall()
        resultado: list[dict[str, Any]] = []
        for f in filas:
            item = dict(f)
            item["analisis"] = json.loads(item.pop("analisis_json"))
            item["peticion_profesional"] = json.loads(item.pop("peticion_json"))
            item["informe"] = json.loads(item.pop("informe_json"))
            resultado.append(item)
        return resultado

    def _calcular_evolucion_longitudinal(
        self,
        paciente_id: str,
        analisis_actual: ResultadoAnalisisLenguajeEmocion,
    ) -> dict[str, Any]:
        previas = self.obtener_historial_paciente(paciente_id)
        if not previas:
            return {
                "sesiones_previas": 0,
                "es_linea_base": True,
                "tendencia_valencia": "linea_base",
                "delta_valencia_vs_anterior": 0.0,
                "comparativa_dimensiones": {},
                "resumen_evolutivo": "Primera sesion registrada (linea base clinica).",
            }
        anterior = previas[-1]["analisis"]
        delta_val = round(analisis_actual.valencia_afectiva - float(anterior.get("valencia_afectiva", 0.0)), 3)
        if delta_val >= 0.12:
            tendencia = "mejoria_afectiva"
        elif delta_val <= -0.12:
            tendencia = "empeoramiento_afectivo"
        else:
            tendencia = "estable"

        comp_dim: dict[str, float] = {}
        perfil_prev = anterior.get("perfil_emocional", {})
        for k, v in analisis_actual.perfil_emocional.items():
            comp_dim[k] = round(v - float(perfil_prev.get(k, 0.0)), 3)

        return {
            "sesiones_previas": len(previas),
            "es_linea_base": False,
            "tendencia_valencia": tendencia,
            "delta_valencia_vs_anterior": delta_val,
            "riesgo_anterior": anterior.get("nivel_riesgo", "bajo"),
            "comparativa_dimensiones": comp_dim,
            "resumen_evolutivo": (
                f"Comparado con sesion #{previas[-1]['numero_sesion']}: "
                f"tendencia={tendencia} (delta valencia={delta_val:+.3f}), "
                f"riesgo previo={anterior.get('nivel_riesgo', 'bajo')} -> actual={analisis_actual.nivel_riesgo}."
            ),
        }

    def construir_prompt_clinico_para_modelo(
        self,
        texto_sanitizado: str,
        analisis: ResultadoAnalisisLenguajeEmocion,
        peticion: PeticionProfesional,
        evolucion: dict[str, Any],
        multimodal: Optional[ObservacionMultimodalEfimera] = None,
    ) -> str:
        """Construye un prompt clinico estructurado para que el modelo elegido enriquezca el informe."""
        preguntas_txt = "\n".join(f"- {q}" for q in peticion.preguntas_especificas) or "- Ninguna adicional."
        escalas_txt = ", ".join(peticion.escalas_solicitadas) if peticion.escalas_solicitadas else "Segun criterio clinico"
        bloque_multimodal = (
            f"\n[METRICAS MULTIMODALES EFIMERAS (SIN MULTIMEDIA CRUDA)]\n"
            f"{exportar_json_estandar(asdict(multimodal), compacto=True)}\n"
            if multimodal is not None
            else ""
        )
        return (
            "Eres un asistente clinico de apoyo a psicologos y psiquiatras (NO sustituyes el criterio medico).\n"
            "REGLAS CLINICAS ESTRICTAS:\n"
            "1. Basa tus observaciones unicamente en los datos del discurso y metricas recopiladas.\n"
            "2. Formula sugerencias diagnosticas como hipotesis orientativas y detalla el camino de diagnostico diferencial (que patologias clinicas y organicas descartar).\n"
            "3. PRIORIZA SIEMPRE enfoques conductuales y psicoterapeuticos basados en evidencia cientifica (TCC, Activacion Conductual, ACT, Exposicion, DBT, TCC-I).\n"
            "4. EVITA recomendar medicacion salvo que exista criterio de gravedad severa, riesgo agudo o refractariedad documentada.\n\n"
            f"[PETICION DEL PROFESIONAL]\n"
            f"- Foco diagnostico: {peticion.foco_diagnostico or 'Evaluacion general integral'}\n"
            f"- Notas en consulta: {peticion.notas_clinicas_profesional or 'Sin notas adicionales'}\n"
            f"- Escalas solicitadas: {escalas_txt}\n"
            f"- Preguntas especificas:\n{preguntas_txt}\n\n"
            f"[METRICAS PSICOLINGUISTICAS Y EMOCIONALES]\n"
            f"{exportar_json_estandar(analisis.a_dict(), compacto=True)}\n\n"
            f"{bloque_multimodal}"
            f"[EVOLUCION LONGITUDINAL]\n"
            f"{exportar_json_estandar(evolucion, compacto=True)}\n\n"
            f"[TRANSCRIPCION / RELATO SANITIZADO DE LA SESION]\n"
            f"{texto_sanitizado}\n\n"
            "Genera un informe clinico detallado con: (a) Sintesis de lenguaje y estado emocional, "
            "(b) Hipotesis diagnosticas orientativas, (c) Camino de diagnostico diferencial y proximos pasos, "
            "y (d) Plan terapeutico conductual basado en evidencia."
        )

    @staticmethod
    def _renderizar_informe_markdown(informe: dict[str, Any]) -> str:
        resumen = informe["resumen_sesion"]
        analisis = informe["analisis_lenguaje_emocion"]
        evol = informe["evolucion_longitudinal"]
        camino = informe["camino_diagnostico_diferencial"]
        plan = informe["plan_terapeutico_basado_en_evidencia"]

        lineas = [
            f"# Informe Clinico de Sesion #{resumen['numero_sesion']} ({resumen['paciente_id']})",
            f"- **Fecha (UTC):** {resumen['fecha_utc']}",
            f"- **Nivel de riesgo detectado:** {resumen['nivel_riesgo'].upper()}",
            f"- **Emocion predominante:** {analisis['emocion_predominante']} (valencia={analisis['valencia_afectiva']:+.2f}, activacion={analisis['activacion_emocional']:.2f})",
            f"- **Evolucion:** {evol['resumen_evolutivo']}",
            "",
        ]
        if analisis["alertas_seguridad"]:
            lineas.append("## Alertas de Seguridad Clinica")
            for a in analisis["alertas_seguridad"]:
                lineas.append(f"- **{a}**")
            lineas.append("")

        lineas.append("## 1. Patrones de Lenguaje y Marcadores Cognitivos")
        mc = analisis["marcadores_cognitivos"]
        lineas.append(
            f"- Palabras: {analisis['total_palabras']} | Oraciones: {analisis['total_oraciones']} | "
            f"Diversidad lexica (TTR): {analisis['diversidad_lexica_ttr']}"
        )
        lineas.append(
            f"- Absolutismos (pensamiento dicotomico): {mc['pensamiento_dicotomico_absolutismos']} "
            f"({mc['ratio_absolutismos_pct']}%) | Autorreferencia: {mc['autorreferencia_ratio_pct']}%"
        )
        lineas.append(
            f"- Rumiacion: {mc['indicadores_rumiacion']} | Sueno/somatico: {mc['indicadores_sueno_somaticos']} | "
            f"Aislamiento/evitacion: {mc['indicadores_aislamiento_evitacion']}"
        )
        lineas.append("")

        lineas.append("## 2. Sugerencias Diagnosticas Orientativas (Apoyo Clinico)")
        for h in informe["sugerencias_diagnosticas"]:
            lineas.append(f"- **{h['orientacion']}** ({h['certeza_orientativa']}): {h['evidencia_observada']}")
        lineas.append("")

        lineas.append("## 3. Camino de Diagnostico Diferencial y Descartes")
        for d in camino["descartes_clinicos_prioritarios"]:
            lineas.append(f"- {d}")
        for o in camino["descartes_organicos_y_toxicos"]:
            lineas.append(f"- {o}")
        lineas.append(f"- **Escalas recomendadas:** {', '.join(camino['escalas_psicometricas_sugeridas']) or 'N/A'}")
        if camino["preguntas_clave_proxima_sesion"]:
            lineas.append("- **Preguntas clave para proxima sesion:**")
            for q in camino["preguntas_clave_proxima_sesion"]:
                lineas.append(f"  - {q}")
        lineas.append("")

        lineas.append("## 4. Plan Terapeutico Priorizando Enfoques Conductuales (Basado en Evidencia)")
        for iv in plan["intervenciones_prioritarias"]:
            lineas.append(f"- **{iv['enfoque']}** ({iv['evidencia']}): {iv['accion_concreta']}")
        lineas.append(f"- **Criterio farmacologico:** {plan['criterio_medicacion']['estado_recomendacion']}")

        if informe.get("sintesis_modelo_llm"):
            lineas.append("")
            lineas.append("## 5. Analisis Ampliado del Modelo Local")
            lineas.append(str(informe["sintesis_modelo_llm"]))

        return "\n".join(lineas)

    def registrar_y_analizar_sesion(
        self,
        paciente_id: str,
        texto_sesion: str,
        peticion_profesional: Optional[dict[str, Any]] = None,
        alias_clinico: Optional[str] = None,
        callback_modelo: Optional[Any] = None,
        observacion_multimodal: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Ejecuta el pipeline autonomo completo de analisis, informe y persistencia de sesion."""
        if not texto_sesion or not texto_sesion.strip():
            raise ValueError("El texto de la sesion clinica no puede estar vacio.")

        self.registrar_o_obtener_paciente(paciente_id=paciente_id, alias_clinico=alias_clinico)
        peticion = PeticionProfesional.desde_dict(peticion_profesional)
        multimodal = ObservacionMultimodalEfimera.desde_dict(
            observacion_multimodal, sanitizador=self.sanitizador
        )
        res_san = self.sanitizador.sanitizar_texto(texto_sesion, origen="sesion_clinica")
        texto_sanitizado = res_san.texto_sanitizado

        analisis = analizar_lenguaje_y_emocion(texto_sanitizado)
        evolucion = self._calcular_evolucion_longitudinal(paciente_id, analisis)
        hipotesis, camino_diferencial, plan_terapeutico = _construir_hipotesis_y_diferencial(
            analisis, peticion, multimodal=multimodal
        )

        prompt_modelo = self.construir_prompt_clinico_para_modelo(
            texto_sanitizado=texto_sanitizado,
            analisis=analisis,
            peticion=peticion,
            evolucion=evolucion,
            multimodal=multimodal,
        )

        sintesis_llm: Optional[str] = None
        if callback_modelo is not None:
            try:
                sintesis_llm = str(callback_modelo(prompt_modelo) or "").strip() or None
            except Exception:
                sintesis_llm = None

        numero_sesion = int(evolucion["sesiones_previas"]) + 1
        sesion_id = f"clin_{uuid.uuid4().hex[:12]}"
        fecha_utc = datetime.now(timezone.utc).isoformat()

        informe = {
            "resumen_sesion": {
                "sesion_id": sesion_id,
                "paciente_id": paciente_id,
                "numero_sesion": numero_sesion,
                "fecha_utc": fecha_utc,
                "nivel_riesgo": analisis.nivel_riesgo,
                "redacciones_rgpd": res_san.total_redacciones,
                "nota_legal": "Herramienta de apoyo a la decision clinica; no sustituye el diagnostico ni la responsabilidad del profesional.",
            },
            "peticion_profesional": asdict(peticion),
            "observacion_multimodal": asdict(multimodal) if multimodal is not None else None,
            "analisis_lenguaje_emocion": analisis.a_dict(),
            "evolucion_longitudinal": evolucion,
            "sugerencias_diagnosticas": hipotesis,
            "camino_diagnostico_diferencial": camino_diferencial,
            "plan_terapeutico_basado_en_evidencia": plan_terapeutico,
            "sintesis_modelo_llm": sintesis_llm,
            "prompt_clinico_sugerido": prompt_modelo,
        }
        informe_md = self._renderizar_informe_markdown(informe)
        informe["informe_markdown"] = informe_md

        with self._conexion() as conn:
            conn.execute(
                """
                INSERT INTO sesiones_clinicas (
                    sesion_id, paciente_id, numero_sesion, fecha_utc, texto_sanitizado,
                    analisis_json, peticion_json, informe_json, informe_markdown,
                    nivel_riesgo, valencia_afectiva
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    sesion_id,
                    paciente_id,
                    numero_sesion,
                    fecha_utc,
                    texto_sanitizado,
                    json.dumps(analisis.a_dict(), ensure_ascii=False),
                    json.dumps(asdict(peticion), ensure_ascii=False),
                    json.dumps(informe, ensure_ascii=False),
                    informe_md,
                    analisis.nivel_riesgo,
                    analisis.valencia_afectiva,
                ),
            )

        return informe

    def ejecutar_herramienta_clinica(self, nombre: str, args: dict[str, Any]) -> dict[str, Any]:
        """Despacha de forma segura una herramienta clinica invocada por el modelo."""
        nom = str(nombre or "").strip()
        if nom == "guarida_analizar_patron_clinico":
            texto = str(args.get("texto") or "")
            san = self.sanitizador.sanitizar_texto(texto, origen="chat_tool_clinica")
            res = analizar_lenguaje_y_emocion(san.texto_sanitizado)
            return {"analisis": res.a_dict(), "redacciones_rgpd": san.total_redacciones}

        if nom == "guarida_registrar_sesion_clinica":
            peticion = {
                "foco_diagnostico": args.get("foco_diagnostico", ""),
                "preguntas_especificas": args.get("preguntas_especificas", []),
                "escalas_solicitadas": args.get("escalas_solicitadas", []),
                "notas_clinicas_profesional": args.get("notas_clinicas_profesional", ""),
                "priorizar_enfoque_no_farmacologico": args.get(
                    "priorizar_enfoque_no_farmacologico", True
                ),
            }
            return self.registrar_y_analizar_sesion(
                paciente_id=str(args.get("paciente_id") or "PAC-ANON"),
                texto_sesion=str(args.get("texto_sesion") or ""),
                peticion_profesional=peticion,
                alias_clinico=args.get("alias_clinico"),
                observacion_multimodal=args.get("observacion_multimodal"),
            )

        if nom == "guarida_obtener_historial_clinico":
            pid = str(args.get("paciente_id") or "")
            return {"paciente_id": pid, "sesiones": self.obtener_historial_paciente(pid)}

        raise ValueError(f"Herramienta clinica desconocida: '{nom}'")


_RE_TOOL_CALL_TAG = re.compile(
    r"<tool_call>\s*(\{.*?\})\s*</tool_call>",
    re.DOTALL | re.IGNORECASE,
)


def instrucciones_herramientas_clinicas_para_prompt() -> str:
    """Devuelve las instrucciones de sistema para que el modelo conozca y use las herramientas clinicas."""
    return (
        "\n\n[HERRAMIENTAS CLINICAS DISPONIBLES EN GUARIDA]\n"
        "Actuas como apoyo clinico offline para psicologos y psiquiatras. "
        "Responde siempre en espanol de forma directa, concreta y util (no repitas preguntas de 'que necesitas' si ya hay una peticion). "
        "Prioriza enfoques conductuales basados en evidencia (TCC, Activacion Conductual, ACT, Exposicion, DBT, TCC-I) "
        "y evita recomendar medicacion salvo criterio estricto de gravedad/riesgo agudo.\n"
        "Herramientas (usalas SOLO cuando el profesional aporte un relato de paciente o pida registrar/consultar sesion):\n"
        "1. `guarida_analizar_patron_clinico` -> {\"texto\": \"...\"}\n"
        "2. `guarida_registrar_sesion_clinica` -> {\"paciente_id\": \"PAC-001\", \"texto_sesion\": \"...\", \"foco_diagnostico\": \"...\"}\n"
        "3. `guarida_obtener_historial_clinico` -> {\"paciente_id\": \"PAC-001\"}\n"
        "Para invocar una herramienta, responde UNICAMENTE con:\n"
        "<tool_call>{\"tool\": \"nombre_herramienta\", \"arguments\": {...}}</tool_call>\n"
        "Para preguntas teoricas, consultas generales o si ya tienes los datos, responde directamente al profesional sin <tool_call>."
    )


def extraer_llamada_herramienta_clinica(texto_respuesta: str) -> Optional[tuple[str, dict[str, Any]]]:
    """Extrae una llamada <tool_call>{...}</tool_call> o JSON tolerante {'tool': ..., 'arguments': ...}."""
    raw = (texto_respuesta or "").strip()
    if not raw:
        return None
    candidato = ""
    m = _RE_TOOL_CALL_TAG.search(raw)
    if m:
        candidato = m.group(1).strip()
    elif '"tool"' in raw or "'tool'" in raw:
        candidato = raw
    if not candidato:
        return None
    res = importar_json_tolerante(candidato, campos_requeridos=["tool", "arguments"])
    if not res.ok or not isinstance(res.datos, dict):
        return None
    nombre = str(res.datos.get("tool") or "").strip()
    args = res.datos.get("arguments")
    if not nombre or not isinstance(args, dict):
        return None
    return nombre, args


# ---------------------------------------------------------------------------
# Interoperabilidad clinica determinista sobre SIL (ADR-038)
# ---------------------------------------------------------------------------

AVISO_CDS_OBLIGATORIO = (
    "Apoyo a la decision clinica (CDS) determinista: nunca sustituye el juicio medico "
    "ni constituye diagnostico o prescripcion autonoma."
)

_REGLAS_INTERACCION_RXNORM: tuple[tuple[frozenset[str], str, str], ...] = (
    (
        frozenset({"warfarina", "ibuprofeno"}),
        "grave",
        "Riesgo elevado de hemorragia gastrointestinal y potenciacion anticoagulante.",
    ),
    (
        frozenset({"warfarina", "aas"}),
        "grave",
        "Riesgo elevado de hemorragia por sinergia antiagregante/anticoagulante.",
    ),
    (
        frozenset({"sertralina", "tramadol"}),
        "alta",
        "Riesgo de sindrome serotoninergico y reduccion del umbral convulsivo.",
    ),
    (
        frozenset({"fluoxetina", "tramadol"}),
        "alta",
        "Riesgo de sindrome serotoninergico.",
    ),
    (
        frozenset({"litio", "ibuprofeno"}),
        "alta",
        "Los AINE pueden reducir el aclaramiento renal de litio y causar toxicidad.",
    ),
    (
        frozenset({"metformina", "contraste_yodado"}),
        "alta",
        "Riesgo de acidosis lactica si existe deterioro renal agudo.",
    ),
)


def verificar_interacciones_rxnorm(medicamentos: list[str]) -> dict[str, Any]:
    """Evalua interacciones medicamentosas de forma determinista sin usar el LLM."""
    normalizados = sorted({str(m or "").strip().lower() for m in medicamentos if str(m or "").strip()})
    conjunto = set(normalizados)
    hallazgos: list[dict[str, Any]] = []
    for par, severidad, detalle in _REGLAS_INTERACCION_RXNORM:
        if par.issubset(conjunto):
            hallazgos.append({
                "farmacos": sorted(par),
                "severidad": severidad,
                "detalle": detalle,
            })
    return {
        "medicamentos_evaluados": normalizados,
        "interacciones": hallazgos,
        "total_interacciones": len(hallazgos),
        "aviso_cds": AVISO_CDS_OBLIGATORIO,
    }


def generar_borrador_soap(
    subjetivo: str,
    objetivo: str,
    evaluacion: str,
    plan: str,
    codigo_cie11: str = "",
) -> dict[str, Any]:
    """Construye un borrador estructurado SOAP con codificacion CIE-11 opcional."""
    cie = (codigo_cie11 or "").strip().upper()
    texto_md = "\n".join([
        "## Borrador Clinico SOAP",
        f"- **Codigo CIE-11:** `{cie}`" if cie else "- **Codigo CIE-11:** (pendiente de validacion clinica)",
        f"- **S (Subjetivo):** {(subjetivo or '').strip()}",
        f"- **O (Objetivo):** {(objetivo or '').strip()}",
        f"- **A (Evaluacion):** {(evaluacion or '').strip()}",
        f"- **P (Plan):** {(plan or '').strip()}",
        f"\n> {AVISO_CDS_OBLIGATORIO}",
    ])
    return {
        "formato": "SOAP",
        "codigo_cie11": cie,
        "secciones": {
            "S": (subjetivo or "").strip(),
            "O": (objetivo or "").strip(),
            "A": (evaluacion or "").strip(),
            "P": (plan or "").strip(),
        },
        "markdown": texto_md,
        "aviso_cds": AVISO_CDS_OBLIGATORIO,
    }


def validar_operacion_fhir_solo_lectura(
    operacion: str,
    aprobacion_humana: bool = False,
) -> dict[str, Any]:
    """Aplica politica solo lectura por defecto para conectores FHIR-MCP (ADR-038)."""
    op = (operacion or "").strip().lower()
    operaciones_lectura = {"fhir.read_patient", "fhir.read_observations", "rxnorm.check_interactions"}
    if op in operaciones_lectura:
        return {"permitida": True, "modo": "solo_lectura", "operacion": op}
    if not aprobacion_humana:
        return {
            "permitida": False,
            "modo": "bloqueada_sin_aprobacion",
            "operacion": op,
            "motivo": "Toda escritura clinica FHIR exige aprobacion humana explicita.",
        }
    return {"permitida": True, "modo": "escritura_aprobada", "operacion": op}
