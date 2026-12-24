# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Gestor generalizado de paquetes RAG curados por especialidad.

Principios de diseno:
1. Curacion estricta por especialidad:
   - Psicologia y Psiquiatria: unicamente guias clinicas y literatura amparada
     por evidencia cientifica moderna (NICE, APA, CIE-11, Cochrane, TCC, AC,
     ACT, DBT, TCC-I). Desestima corrientes en entredicho o sin respaldo empirico.
   - Abogacia: unicamente normativa en vigor y jurisprudencia del pais del usuario.
   - Informatica: unicamente hardware, software y estandares actuales (desestima
     tecnologias obsoletas o protocolos inseguros).
2. Control total del usuario tras la descarga/aprovisionamiento:
   - Conservar, desestimar (excluir del indice) o borrar documentos del RAG.
   - Incorporar documentos propios del profesional, reindexando automaticamente
     en GestorProyectos para que el modelo consulte solo lo vigente y aprobado.
"""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Generator, Optional

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.proyectos import GestorProyectos

RUTA_DB_RAG_ESPECIALIDADES_DEFECTO = DIRECTORIO_RAIZ_GUARIDA / "rag_especialidades.db"
DIRECTORIO_RAG_PACKS_DEFECTO = DIRECTORIO_RAIZ_GUARIDA / "rag_packs"


@dataclass(frozen=True)
class CriterioCuracionEspecialidad:
    """Reglas de admision y exclusion cientifica/vigencia para una especialidad."""

    especialidad: str
    nombre_legible: str
    requiere_pais: bool
    principio_curacion: str
    fuentes_admitidas: list[str]
    patrones_desestimados: list[str]
    motivo_desestimacion: str


@dataclass(frozen=True)
class DefinicionPackRag:
    """Pack RAG curado por defecto para una especialidad."""

    pack_id: str
    especialidad: str
    titulo: str
    nivel_evidencia: str
    pais: str                          # "ALL" o codigo ISO de pais (ej. "ES", "MX")
    vigente: bool
    motivo_inclusion: str
    desestimados_excluidos: list[str]
    url_origen: Optional[str]
    contenido_curado_md: str


CRITERIOS_ESPECIALIDADES: dict[str, CriterioCuracionEspecialidad] = {
    "psicologia_psiquiatria": CriterioCuracionEspecialidad(
        especialidad="psicologia_psiquiatria",
        nombre_legible="Psicologia y Psiquiatria Basada en Evidencia",
        requiere_pais=False,
        principio_curacion=(
            "Solo se admiten guias clinicas oficiales, revisiones sistematicas, "
            "metaanalisis y terapias con eficacia empirica demostrada (TCC, AC, ACT, "
            "Exposicion, DBT, TCC-I, IPSRT, escalas validadas). Se desestima todo "
            "enfoque en entredicho cientifico o pseudocientifico."
        ),
        fuentes_admitidas=[
            "Guias NICE / APA / OMS CIE-11",
            "Revisiones sistematicas Cochrane y ensayos clinicos controlados",
            "Terapias conductuales y cognitivo-conductuales basadas en evidencia",
            "Instrumentos psicometricos validados (PHQ-9, GAD-7, ASRS, DIVA-5, AQ, MDQ)",
        ],
        patrones_desestimados=[
            "constelaciones familiares",
            "grafologia clinica",
            "biorresonancia",
            "terapia regresiva",
            "terapia de conversion",
            "homeopatia psiquiatrica",
            "flores de bach",
            "programacion neurolinguistica clinica",
        ],
        motivo_desestimacion="Enfoque en entredicho o carente de respaldo empirico en la ciencia moderna.",
    ),
    "abogacia": CriterioCuracionEspecialidad(
        especialidad="abogacia",
        nombre_legible="Abogacia y Normativa Vigente por Pais",
        requiere_pais=True,
        principio_curacion=(
            "Solo se admite normativa en vigor y sentencias/jurisprudencia del pais "
            "seleccionado por el usuario. Se desestiman leyes derogadas, borradores "
            "no promulgados y resoluciones de jurisdicciones ajenas."
        ),
        fuentes_admitidas=[
            "Boletin oficial y codigos legales vigentes del pais del usuario",
            "Jurisprudencia consolidada de tribunales nacionales competentes",
        ],
        patrones_desestimados=[
            "ley derogada",
            "normativa derogada",
            "texto sin vigencia",
            "anteproyecto no aprobado",
        ],
        motivo_desestimacion="Normativa derogada, sin vigencia o ajena a la jurisdiccion del usuario.",
    ),
    "informatica": CriterioCuracionEspecialidad(
        especialidad="informatica",
        nombre_legible="Informatica, Hardware y Software Actual",
        requiere_pais=False,
        principio_curacion=(
            "Solo se admiten arquitecturas de hardware modernas, lenguajes con soporte "
            "activo (Python 3.11+, Rust, C++20/23, TypeScript) y estandares de seguridad "
            "vigentes (OWASP, TLS 1.3). Se desestiman sistemas y protocolos obsoletos."
        ),
        fuentes_admitidas=[
            "Documentacion oficial de versiones activas (LTS / vigentes)",
            "Guias OWASP y estandares criptograficos actuales",
        ],
        patrones_desestimados=[
            "python 2.7",
            "windows xp",
            "internet explorer",
            "adobe flash",
            "sslv3",
            "tls 1.0",
            "visual basic 6",
        ],
        motivo_desestimacion="Tecnologia, sistema operativo o protocolo obsoleto/inseguro.",
    ),
}


PACKS_POR_DEFECTO: list[DefinicionPackRag] = [
    DefinicionPackRag(
        pack_id="psi-evidencia-tcc-ac",
        especialidad="psicologia_psiquiatria",
        titulo="Guias Clinicas Basadas en Evidencia: Depresion y Ansiedad (TCC, AC, ACT)",
        nivel_evidencia="Guia Clinica Oficial (NICE / APA / Metaanalisis)",
        pais="ALL",
        vigente=True,
        motivo_inclusion="Primera linea psicoterapeutica demostrada con prioridad no farmacologica.",
        desestimados_excluidos=["Terapias regresivas", "Constelaciones familiares", "Homeopatia"],
        url_origen="https://www.nice.org.uk/guidance/ng222",
        contenido_curado_md=(
            "# Guia Basada en Evidencia: Depresion y Ansiedad\n\n"
            "## 1. Principio de Primera Linea No Farmacologica\n"
            "- En depresion leve a moderada y trastornos de ansiedad (TAG, panico, fobias), las guias NICE (NG222, CG113) y APA recomiendan iniciar con **psicoterapia estructurada basada en evidencia** antes de considerar psicofarmacos.\n"
            "- **Activacion Conductual (AC):** programacion gradual de actividades significativas, ruptura del ciclo evitacion-inactividad-anhedonia y registro diario de estado de animo.\n"
            "- **Terapia Cognitivo-Conductual (TCC):** identificacion de sesgos absolutistas ('siempre', 'nunca'), reestructuracion cognitiva mediante evidencia y experimentos conductuales.\n"
            "- **Exposicion Gradual:** jerarquia de situaciones evitadas sin conductas de seguridad para extinguir la respuesta ansiosa condicionada.\n"
            "- **Terapia de Aceptacion y Compromiso (ACT):** defusion cognitiva frente a rumiacion y accion comprometida con valores.\n\n"
            "## 2. Criterios Estrictos para Valoracion Farmacologica\n"
            "- Reservar la derivacion o soporte farmacologico exclusivamente para: riesgo suicida agudo, sintomas psicoticos o maniacos, depresion grave incapacitante que impida psicoterapia o falta de respuesta tras ensayo adecuado de TCC/AC.\n"
        ),
    ),
    DefinicionPackRag(
        pack_id="psi-tdah-tea-diferencial",
        especialidad="psicologia_psiquiatria",
        titulo="Diagnostico Diferencial en Neurodesarrollo: TDAH y TEA / Asperger",
        nivel_evidencia="Consenso Clinico Internacional (CIE-11 / NICE NG87 / CG142)",
        pais="ALL",
        vigente=True,
        motivo_inclusion="Criterios objetivos y herramientas validadas para evitar sobrediagnostico o confusion con ansiedad/depresion.",
        desestimados_excluidos=["Dietas milagro sin evidencia", "Terapias de quelacion", "Grafologia"],
        url_origen="https://www.nice.org.uk/guidance/ng87",
        contenido_curado_md=(
            "# Diagnostico Diferencial: TDAH y TEA / Asperger\n\n"
            "## 1. TDAH en Adultos y Jovenes\n"
            "- Requiere presencia de sintomas persistentes de inatencion y/o hiperactividad-impulsividad desde antes de los 12 anos (historia evolutiva).\n"
            "- **Descartes obligatorios:** privacion cronica de sueno, ansiedad generalizada, depresion (enlentecimiento atencional), consumo de sustancias y disfuncion tiroidea.\n"
            "- **Escalas validadas:** ASRS v1.1 (cribado) y entrevista estructurada DIVA-5.\n"
            "- **Intervencion conductual prioritaria:** TCC adaptada a TDAH, organizacion externa de funcion ejecutiva, control ambiental de distractores e higiene del sueno.\n\n"
            "## 2. Trastorno del Espectro Autista (TEA) / Perfil Asperger\n"
            "- Evaluar comunicacion social pragmatica, reciprocidad socioemocional, patrones restrictivos/repetitivos e hiper o hiporreactividad sensorial.\n"
            "- **Descartes obligatorios:** fobia social (miedo al juicio vs dificultad pragmatica estructural), TOC (egodistonico vs intereses restringidos egosintonicos), trauma complejo.\n"
            "- **Escalas validadas:** AQ (Autism Spectrum Quotient), RAADS-R y evaluacion clinica ADOS-2 / ADI-R.\n"
            "- **Intervencion conductual prioritaria:** adaptaciones sensoriales, entrenamiento en habilidades pragmaticas, psicoeducacion y prevencion de agotamiento (*burnout* autista).\n"
        ),
    ),
    DefinicionPackRag(
        pack_id="psi-crisis-riesgo-dbt-sueno",
        especialidad="psicologia_psiquiatria",
        titulo="Protocolo de Riesgo Agudo (Stanley-Brown), DBT e Insomnio (TCC-I)",
        nivel_evidencia="Estandar Clinico de Seguridad y Primera Linea (Cochrane / APA)",
        pais="ALL",
        vigente=True,
        motivo_inclusion="Contencion inmediata basada en evidencia y tratamiento conductual de eleccion en insomnio y desregulacion.",
        desestimados_excluidos=["Hipnosis regresiva", "Biorresonancia"],
        url_origen=None,
        contenido_curado_md=(
            "# Seguridad Clinica, Regulacion Emocional (DBT) e Insomnio (TCC-I)\n\n"
            "## 1. Plan de Seguridad (Stanley-Brown)\n"
            "1. Reconocimiento de senales de alerta tempranas.\n"
            "2. Estrategias internas de afrontamiento sin terceros.\n"
            "3. Entornos sociales y contactos que ofrecen distraccion segura.\n"
            "4. Red de apoyo y profesionales de urgencias.\n"
            "5. Restriccion de acceso a medios letales.\n\n"
            "## 2. Terapia Dialectico-Conductual (DBT)\n"
            "- Indicada en desregulacion emocional intensa, impulsividad y crisis suicidas recurrentes: habilidades de tolerancia al malestar (TIPP), mindfulness y regulacion emocional.\n\n"
            "## 3. TCC para el Insomnio (TCC-I)\n"
            "- Primera linea mundial por encima de benzodiacepinas o hipnoticos: control de estimulos, restriccion de tiempo en cama, horario fijo de despertar y reduccion de hiperactivacion cognitiva nocturna.\n"
        ),
    ),
    DefinicionPackRag(
        pack_id="psi-descartes-organicos",
        especialidad="psicologia_psiquiatria",
        titulo="Descartes Organicos y Medicos Previos en Evaluacion Psiquiatrica",
        nivel_evidencia="Protocolo Medico Estandar",
        pais="ALL",
        vigente=True,
        motivo_inclusion="Evitar atribuir a patologia psiquiatrica cuadros secundarios a alteraciones endocrinas, metabolicas o farmacologicas.",
        desestimados_excluidos=["Test de intolerancias no validados", "Iridologia"],
        url_origen=None,
        contenido_curado_md=(
            "# Descartes Organicos Previos al Diagnostico Psiquiatrico\n\n"
            "- **Ante cuadro depresivo o fatiga persistente:** descartar hipotiroidismo (TSH, T4 libre), anemia/ferropenia, deficit de vitamina B12 y vitamina D, apnea del sueno.\n"
            "- **Ante ansiedad, palpitaciones o agitacion:** descartar hipertiroidismo, arritmias, exceso de cafeina/estimulantes o abstinencia de alcohol/sedantes.\n"
            "- **Ante sintomas psicoticos o cambio conductual subagudo:** descartar causas neurologicas, infecciosas, autoinmunes o inducidas por sustancias/corticoides.\n"
        ),
    ),
    DefinicionPackRag(
        pack_id="psi-tests-escalas-diagnosticas",
        especialidad="psicologia_psiquiatria",
        titulo="Tests y Escalas Psicometricas Validadas de Cribado y Diagnostico",
        nivel_evidencia="Instrumentos Psicometricos Validados (APA / OMS / NICE)",
        pais="ALL",
        vigente=True,
        motivo_inclusion="Aportar criterios objetivos de cribado, puntos de corte validados y seguimiento cuantitativo de sintomas entre sesiones.",
        desestimados_excluidos=["Tests proyectivos no validados", "Grafologia", "Eneagrama clinico"],
        url_origen=None,
        contenido_curado_md=(
            "# Tests y Escalas Psicometricas Validadas en Psicologia y Psiquiatria\n\n"
            "> Nota clinica: Las escalas de cribado apoyan la evaluacion y el seguimiento longitudinal; la confirmacion diagnostica requiere entrevista clinica estructurada y descartes diferenciales.\n\n"
            "## 1. Depresion y Riesgo Suicida\n"
            "- **PHQ-9 (Patient Health Questionnaire-9):** 9 items (0-27 puntos). Puntos de corte: 0-4 minima, 5-9 leve, 10-14 moderada, 15-19 moderada-grave, >=20 grave. El item 9 evalua ideacion suicida/autolesiva y obliga a cribado de seguridad inmediato aunque la puntuacion total sea baja.\n"
            "- **C-SSRS (Columbia-Suicide Severity Rating Scale):** escala estandar de cribado de ideacion y conducta suicida para estratificacion de riesgo.\n\n"
            "## 2. Ansiedad y Estres\n"
            "- **GAD-7 (Generalized Anxiety Disorder-7):** 7 items (0-21 puntos). Puntos de corte: 5 leve, 10 moderada (umbral de cribado clinico), 15 grave.\n"
            "- **PCL-5 (PTSD Checklist for DSM-5):** 20 items (0-80 puntos) para cribado y seguimiento de Estres Postraumatico (punto de corte orientativo >=31-33).\n"
            "- **PSS-10 (Perceived Stress Scale):** evalua estres percibido en el ultimo mes.\n\n"
            "## 3. Espectro Bipolar\n"
            "- **MDQ (Mood Disorder Questionnaire):** cribado de episodios previos de mania/hipomania (positivo orientativo si >=7 sintomas en el mismo periodo con impacto moderado o grave). Imprescindible antes de asumir depresion unipolar.\n\n"
            "## 4. Neurodesarrollo: TDAH y TEA / Asperger\n"
            "- **ASRS v1.1 (Adult ADHD Self-Report Scale):** Parte A (6 items de cribado OMS); >=4 respuestas en zona sombreada sugiere cribado positivo de TDAH adulto.\n"
            "- **DIVA-5:** entrevista diagnostica estructurada para TDAH en adultos (evalua criterios actuales y en la infancia).\n"
            "- **AQ-50 / AQ-10 (Autism Spectrum Quotient):** cribado de rasgos del espectro autista en adultos sin discapacidad intelectual (AQ-50 >=32; AQ-10 >=6 orienta a derivacion especializada).\n"
            "- **ADOS-2 / ADI-R:** instrumentos estandarizados de referencia para evaluacion diagnostica de TEA.\n\n"
            "## 5. Sueno\n"
            "- **ISI (Insomnia Severity Index):** 7 items (0-28 puntos). 0-7 sin insomnio clinico, 8-14 subclinico, 15-21 insomnio moderado, 22-28 grave. Util para monitorizar respuesta a TCC-I.\n"
        ),
    ),
]


def validar_documento_contra_criterio(
    especialidad: str,
    contenido: str,
    pais_usuario: Optional[str] = None,
    pais_documento: Optional[str] = None,
) -> tuple[bool, list[str]]:
    """Evalua si un documento cumple los criterios cientificos y de vigencia de la especialidad."""
    crit = CRITERIOS_ESPECIALIDADES.get(especialidad)
    if crit is None:
        return True, []

    motivos: list[str] = []
    low = (contenido or "").lower()
    for pat in crit.patrones_desestimados:
        if re.search(r"\b" + re.escape(pat.lower()) + r"\b", low):
            motivos.append(
                f"Contiene referencia a '{pat}', desestimada en '{crit.especialidad}': {crit.motivo_desestimacion}"
            )

    if crit.requiere_pais and pais_usuario and pais_documento:
        pu = pais_usuario.strip().upper()
        pd = pais_documento.strip().upper()
        if pd != "ALL" and pu != pd:
            motivos.append(
                f"El documento pertenece al pais '{pd}', distinto al pais configurado por el usuario ('{pu}')."
            )

    return len(motivos) == 0, motivos


class GestorRagsEspecialidad:
    """Gestiona packs RAG curados por especialidad con control total del usuario y sincronizacion RAG."""

    def __init__(
        self,
        gestor_proyectos: Optional[GestorProyectos] = None,
        ruta_db: Optional[Path | str] = None,
        directorio_packs: Optional[Path | str] = None,
    ) -> None:
        self.proyectos = gestor_proyectos or GestorProyectos()
        self.ruta_db = Path(ruta_db) if ruta_db else RUTA_DB_RAG_ESPECIALIDADES_DEFECTO
        self.ruta_db.parent.mkdir(parents=True, exist_ok=True)
        self.directorio_packs = Path(directorio_packs) if directorio_packs else DIRECTORIO_RAG_PACKS_DEFECTO
        self.directorio_packs.mkdir(parents=True, exist_ok=True)
        self._inicializar_db()

    @contextmanager
    def _conexion(self) -> Generator[sqlite3.Connection, None, None]:
        from guarida_manager.comun.db import conexion_sqlite_wal

        with conexion_sqlite_wal(self.ruta_db) as conn:
            yield conn

    def _inicializar_db(self) -> None:
        with self._conexion() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS rag_especialidad_docs (
                    doc_id TEXT PRIMARY KEY,
                    especialidad TEXT NOT NULL,
                    proyecto_id TEXT NOT NULL,
                    titulo TEXT NOT NULL,
                    origen TEXT NOT NULL,            -- 'curado_defecto' | 'usuario'
                    nivel_evidencia TEXT NOT NULL,
                    pais TEXT NOT NULL DEFAULT 'ALL',
                    estado TEXT NOT NULL,            -- 'conservado' | 'desestimado'
                    ruta_archivo TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    fecha_utc TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def listar_especialidades() -> list[dict[str, Any]]:
        res: list[dict[str, Any]] = []
        for esp_id, crit in CRITERIOS_ESPECIALIDADES.items():
            packs = [
                {
                    "pack_id": p.pack_id,
                    "titulo": p.titulo,
                    "nivel_evidencia": p.nivel_evidencia,
                    "pais": p.pais,
                    "vigente": p.vigente,
                    "motivo_inclusion": p.motivo_inclusion,
                    "desestimados_excluidos": p.desestimados_excluidos,
                    "url_origen": p.url_origen,
                }
                for p in PACKS_POR_DEFECTO
                if p.especialidad == esp_id
            ]
            res.append({
                **asdict(crit),
                "packs_disponibles": packs,
            })
        return res

    def _asegurar_proyecto_especialidad(self, especialidad: str) -> dict[str, Any]:
        crit = CRITERIOS_ESPECIALIDADES.get(especialidad)
        if crit is None:
            raise ValueError(f"Especialidad no soportada: '{especialidad}'")
        proy_id = f"rag-esp-{especialidad}"
        dir_esp = self.directorio_packs / especialidad
        dir_esp.mkdir(parents=True, exist_ok=True)
        existente = self.proyectos.obtener_proyecto(proy_id)
        if existente is not None:
            return existente if isinstance(existente, dict) else asdict(existente)
        creado = self.proyectos.crear_proyecto(
            nombre=f"RAG Curado · {crit.nombre_legible}",
            ruta_directorio=dir_esp,
            descripcion=crit.principio_curacion,
            proyecto_id=proy_id,
        )
        return creado if isinstance(creado, dict) else asdict(creado)

    def _sincronizar_archivos_e_indice(self, especialidad: str) -> dict[str, Any]:
        proy = self._asegurar_proyecto_especialidad(especialidad)
        dir_esp = Path(proy["ruta_directorio"])
        with self._conexion() as conn:
            filas = conn.execute(
                "SELECT doc_id, estado, ruta_archivo FROM rag_especialidad_docs WHERE especialidad = ?;",
                (especialidad,),
            ).fetchall()

        # Solo los documentos con estado 'conservado' permanecen activos en la carpeta indexada
        activos_rutas = {Path(f["ruta_archivo"]).resolve() for f in filas if f["estado"] == "conservado"}
        for f in filas:
            ruta_p = Path(f["ruta_archivo"])
            if f["estado"] != "conservado" and ruta_p.exists():
                ruta_p.unlink(missing_ok=True)
        # Limpiar archivos huerfanos no conservados en el directorio activo
        for archivo in dir_esp.glob("*"):
            if archivo.is_file() and archivo.resolve() not in activos_rutas:
                archivo.unlink(missing_ok=True)

        idx = self.proyectos.escanear_e_indexar_proyecto(proy["id"])
        return {
            "proyecto_id": proy["id"],
            "documentos_conservados": len(activos_rutas),
            "indexacion": idx,
        }

    def aprovisionar_especialidad(
        self,
        especialidad: str,
        pais: str = "ALL",
        descargador_externo: Optional[Callable[[str], str]] = None,
    ) -> dict[str, Any]:
        """Descarga/instala los packs curados por defecto de una especialidad y los indexa."""
        if especialidad not in CRITERIOS_ESPECIALIDADES:
            raise ValueError(f"Especialidad no soportada: '{especialidad}'")

        proy = self._asegurar_proyecto_especialidad(especialidad)
        dir_esp = Path(proy["ruta_directorio"])
        pais_norm = (pais or "ALL").strip().upper()
        packs = [
            p for p in PACKS_POR_DEFECTO
            if p.especialidad == especialidad and p.vigente and (p.pais == "ALL" or pais_norm == "ALL" or p.pais == pais_norm)
        ]

        instalados: list[str] = []
        ahora = datetime.now(timezone.utc).isoformat()

        for pack in packs:
            contenido = pack.contenido_curado_md
            if descargador_externo is not None and pack.url_origen:
                try:
                    ext = str(descargador_externo(pack.url_origen) or "").strip()
                    if ext:
                        contenido = ext
                except Exception as _exc_ign:
                    _log_exc.debug("Excepcion controlada en rag_especialidades.py: %s", _exc_ign)

            valido, motivos = validar_documento_contra_criterio(
                especialidad=especialidad,
                contenido=contenido,
                pais_usuario=pais_norm,
                pais_documento=pack.pais,
            )
            if not valido:
                raise ValueError(f"Pack '{pack.pack_id}' rechazado por curacion: {'; '.join(motivos)}")

            ruta_md = dir_esp / f"{pack.pack_id}.md"
            ruta_md.write_text(contenido, encoding="utf-8")
            sha = hashlib.sha256(contenido.encode("utf-8")).hexdigest()

            with self._conexion() as conn:
                existente = conn.execute(
                    "SELECT estado FROM rag_especialidad_docs WHERE doc_id = ?;",
                    (pack.pack_id,),
                ).fetchone()
                estado_final = existente["estado"] if existente else "conservado"
                conn.execute(
                    """
                    INSERT INTO rag_especialidad_docs (
                        doc_id, especialidad, proyecto_id, titulo, origen, nivel_evidencia,
                        pais, estado, ruta_archivo, sha256, fecha_utc
                    ) VALUES (?, ?, ?, ?, 'curado_defecto', ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(doc_id) DO UPDATE SET
                        titulo = excluded.titulo,
                        nivel_evidencia = excluded.nivel_evidencia,
                        pais = excluded.pais,
                        sha256 = excluded.sha256,
                        fecha_utc = excluded.fecha_utc;
                    """,
                    (
                        pack.pack_id,
                        especialidad,
                        proy["id"],
                        pack.titulo,
                        pack.nivel_evidencia,
                        pack.pais,
                        estado_final,
                        str(ruta_md),
                        sha,
                        ahora,
                    ),
                )
            instalados.append(pack.pack_id)

        sinc = self._sincronizar_archivos_e_indice(especialidad)
        return {
            "especialidad": especialidad,
            "packs_aprovisionados": instalados,
            **sinc,
        }

    def listar_documentos(self, especialidad: str) -> list[dict[str, Any]]:
        with self._conexion() as conn:
            filas = conn.execute(
                """
                SELECT doc_id, especialidad, proyecto_id, titulo, origen, nivel_evidencia,
                       pais, estado, ruta_archivo, sha256, fecha_utc
                FROM rag_especialidad_docs
                WHERE especialidad = ?
                ORDER BY origen ASC, titulo ASC;
                """,
                (especialidad,),
            ).fetchall()
        return [dict(f) for f in filas]

    def cambiar_estado_documento(self, doc_id: str, estado: str) -> dict[str, Any]:
        """Permite al usuario conservar o desestimar un documento descargado o propio."""
        est = (estado or "").strip().lower()
        if est not in ("conservado", "desestimado"):
            raise ValueError("Estado invalido. Valores permitidos: 'conservado' o 'desestimado'.")

        with self._conexion() as conn:
            fila = conn.execute(
                "SELECT * FROM rag_especialidad_docs WHERE doc_id = ?;", (doc_id,)
            ).fetchone()
            if not fila:
                raise FileNotFoundError(f"Documento RAG no encontrado: '{doc_id}'")
            especialidad = str(fila["especialidad"])
            ruta_p = Path(fila["ruta_archivo"])

            # Si vuelve a conservarse un pack curado por defecto, restauramos su archivo si fue borrado del dir activo
            if est == "conservado" and not ruta_p.exists() and fila["origen"] == "curado_defecto":
                pack = next((p for p in PACKS_POR_DEFECTO if p.pack_id == doc_id), None)
                if pack:
                    ruta_p.parent.mkdir(parents=True, exist_ok=True)
                    ruta_p.write_text(pack.contenido_curado_md, encoding="utf-8")

            conn.execute(
                "UPDATE rag_especialidad_docs SET estado = ? WHERE doc_id = ?;",
                (est, doc_id),
            )

        sinc = self._sincronizar_archivos_e_indice(especialidad)
        return {"doc_id": doc_id, "estado": est, **sinc}

    def borrar_documento(self, doc_id: str) -> dict[str, Any]:
        """Elimina definitivamente un documento del RAG de la especialidad y reindexa."""
        with self._conexion() as conn:
            fila = conn.execute(
                "SELECT especialidad, ruta_archivo FROM rag_especialidad_docs WHERE doc_id = ?;",
                (doc_id,),
            ).fetchone()
            if not fila:
                raise FileNotFoundError(f"Documento RAG no encontrado: '{doc_id}'")
            especialidad = str(fila["especialidad"])
            ruta_p = Path(fila["ruta_archivo"])
            if ruta_p.exists():
                ruta_p.unlink(missing_ok=True)
            conn.execute("DELETE FROM rag_especialidad_docs WHERE doc_id = ?;", (doc_id,))

        sinc = self._sincronizar_archivos_e_indice(especialidad)
        return {"doc_id": doc_id, "eliminado": True, **sinc}

    def incorporar_documento_propio(
        self,
        especialidad: str,
        titulo: str,
        contenido: str,
        pais: str = "ALL",
        validar_criterio: bool = True,
    ) -> dict[str, Any]:
        """Incorpora un documento propio del usuario al RAG de la especialidad y reindexa."""
        if especialidad not in CRITERIOS_ESPECIALIDADES:
            raise ValueError(f"Especialidad no soportada: '{especialidad}'")
        if not titulo or not titulo.strip() or not contenido or not contenido.strip():
            raise ValueError("Se requieren 'titulo' y 'contenido' para incorporar un documento propio.")

        if validar_criterio:
            valido, motivos = validar_documento_contra_criterio(
                especialidad=especialidad,
                contenido=contenido,
                pais_usuario=pais,
                pais_documento=pais,
            )
            if not valido:
                raise ValueError(f"Documento rechazado por criterios de curacion: {'; '.join(motivos)}")

        proy = self._asegurar_proyecto_especialidad(especialidad)
        dir_esp = Path(proy["ruta_directorio"])
        doc_id = f"usr-{uuid.uuid4().hex[:10]}"
        slug = re.sub(r"[^a-z0-9_-]+", "-", titulo.lower()).strip("-")[:40] or doc_id
        ruta_md = dir_esp / f"{doc_id}-{slug}.md"
        ruta_md.write_text(contenido, encoding="utf-8")
        sha = hashlib.sha256(contenido.encode("utf-8")).hexdigest()
        ahora = datetime.now(timezone.utc).isoformat()

        with self._conexion() as conn:
            conn.execute(
                """
                INSERT INTO rag_especialidad_docs (
                    doc_id, especialidad, proyecto_id, titulo, origen, nivel_evidencia,
                    pais, estado, ruta_archivo, sha256, fecha_utc
                ) VALUES (?, ?, ?, ?, 'usuario', 'Documento Propio del Profesional', ?, 'conservado', ?, ?, ?);
                """,
                (doc_id, especialidad, proy["id"], titulo.strip(), pais.strip().upper(), str(ruta_md), sha, ahora),
            )

        sinc = self._sincronizar_archivos_e_indice(especialidad)
        return {"doc_id": doc_id, "titulo": titulo.strip(), "estado": "conservado", **sinc}

    def consultar_rag_especialidad(
        self,
        especialidad: str,
        consulta: str,
        top_k: int = 4,
    ) -> dict[str, Any]:
        """Busca evidencia en los documentos conservados/propios de la especialidad."""
        proy = self._asegurar_proyecto_especialidad(especialidad)
        if proy["id"] not in self.proyectos._chunks_texto:
            self.proyectos.escanear_e_indexar_proyecto(proy["id"])
        ctx, fuentes = self.proyectos.buscar_contexto_hibrido(
            proyecto_id=proy["id"],
            consulta=consulta,
            top_k=top_k,
        )
        return {
            "especialidad": especialidad,
            "proyecto_id": proy["id"],
            "contexto": ctx,
            "fuentes": fuentes,
        }
