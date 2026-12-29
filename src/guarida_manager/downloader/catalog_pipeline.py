# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pipeline automatizado de actualizacion de catalogo en 5 motores independientes.

1. MotorAnalisisCatalogos: descubre y normaliza modelos recientes desde fuentes configuradas.
2. MotorAnalisisCompatibilidad: evalua cada candidato frente al hardware real y politicas GuarIdA.
3. MotorAnalisisFicha: genera la ficha estructurada de detalle para UI y trazabilidad.
4. MotorAnadirCatalogo: registra modelos compatibles y aprobados en el catalogo activo.
5. MotorDescartesCatalogo: persiste descartes por incompatibilidad o seleccion del usuario.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from guarida_manager.downloader.models import CatalogoModelos
from guarida_manager.downloader.search import BuscadorModelosRemotos

CLAVE_DESCARTES_AUTO = "catalogo_descartes_auto"


@dataclass
class CandidatoModelo:
    id: str
    nombre_legible: str
    repo_hf: str
    filename: str
    tamano_gb: float
    categoria: str = "chat"
    cuantizacion: str = "Q4_K_M"
    licencia: str = "apache-2.0"
    fuente: str = "huggingface"
    sha256: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class EvaluacionCompatibilidad:
    modelo_id: str
    estado: str  # compatible | exigente | incompatible
    motivos: list[str]
    ram_estimada_gb: float
    tok_s_estimado: float
    apto_auto_anadir: bool


class MotorAnalisisCatalogos:
    """Motor 1: descubre modelos actuales en catalogos remotos (respeta modo Bunker)."""

    CONSULTAS_BASE = (
        "qwen4",
        "qwen3",
        "gemma-3",
        "deepseek-r1",
        "llama-3.3",
        "mistral",
        "embedding",
        "vision",
        "music",
        "ace-step",
        "musicgen",
        "tts",
        "kokoro",
        "chatterbox",
        "f5-tts",
        "whisper",
        "flux",
        "sdxl",
    )

    def analizar(
        self,
        *,
        consultas: list[str] | None = None,
        bunker_cerrado: bool = True,
        limite_por_consulta: int = 20,
    ) -> tuple[list[CandidatoModelo], list[str]]:
        avisos: list[str] = []
        candidatos: dict[str, CandidatoModelo] = {}

        if bunker_cerrado:
            avisos.append("Búnker cerrado: no se consultan catálogos remotos (modo 100% offline).")
            return [], avisos

        for q in (consultas or list(self.CONSULTAS_BASE)):
            try:
                res = BuscadorModelosRemotos.buscar_modelos(
                    query=q,
                    repositorio="todos",
                    limit_por_repo=limite_por_consulta,
                )
                items = res.get("resultados", []) if isinstance(res, dict) else (res or [])
            except Exception as exc:
                avisos.append(f"Consulta '{q}' omitida: {exc}")
                continue
            for it in items:
                mid = str(it.get("id") or "").strip()
                if not mid or mid in candidatos:
                    continue
                repo_low = str(it.get("repo_hf") or "").strip().lower()
                if repo_low in ("library/glm-5.3", "library/glm-5.3-flash", "library/glm-5.4"):
                    avisos.append(f"Omitido '{mid}' (manifiesto sin capa GGUF verificable en Ollama Registry).")
                    continue
                candidatos[mid] = CandidatoModelo(
                    id=mid,
                    nombre_legible=str(it.get("nombre_legible") or mid),
                    repo_hf=str(it.get("repo_hf") or ""),
                    filename=str(it.get("filename") or ""),
                    tamano_gb=float(it.get("tamano_gb") or 0.0),
                    categoria=str(it.get("categoria") or "chat"),
                    cuantizacion=str(it.get("cuantizacion") or "Q4_K_M"),
                    licencia=str(it.get("licencia") or it.get("license") or "desconocida"),
                    fuente=str(it.get("fuente") or "huggingface"),
                    sha256=str(it.get("sha256") or ""),
                    extra=dict(it),
                )
        return list(candidatos.values()), avisos


class MotorAnalisisCompatibilidad:
    """Motor 2: valida cada candidato contra RAM/VRAM/formato GGUF de GuarIdA."""

    def evaluar(
        self,
        candidato: CandidatoModelo,
        *,
        ram_total_gb: float = 16.0,
        vram_gtt_gb: float = 0.0,
    ) -> EvaluacionCompatibilidad:
        motivos: list[str] = []
        tam = max(0.0, float(candidato.tamano_gb or 0.0))
        ram_est = round(tam * 1.25 + 1.5, 2) if tam > 0 else 4.0
        capacidad_util = max(float(ram_total_gb or 0.0) * 0.85, float(vram_gtt_gb or 0.0))
        nombre_low = (candidato.filename or candidato.id).lower()

        es_gguf = ".gguf" in nombre_low or candidato.fuente == "ollama"
        if not es_gguf:
            motivos.append("Formato no GGUF / requiere conversión previa.")

        if tam > 0 and ram_est > float(ram_total_gb or 16.0) * 1.15:
            motivos.append(f"Requiere ~{ram_est:.1f} GB y el equipo tiene {ram_total_gb:.1f} GB RAM.")
            estado = "incompatible"
        elif not es_gguf:
            estado = "incompatible"
        elif tam > 0 and ram_est > capacidad_util * 0.85:
            motivos.append(f"Carga exigente (~{ram_est:.1f} GB sobre {ram_total_gb:.1f} GB RAM).")
            estado = "exigente"
        else:
            estado = "compatible"

        # Estimacion orientativa basada en tamano del archivo (no sustituye barrido real)
        tok_s_est = round(max(1.2, min(65.0, 28.0 / max(0.6, tam))), 1) if tam > 0 else 0.0
        apto_auto = estado == "compatible" and es_gguf and bool(candidato.repo_hf or candidato.filename)
        return EvaluacionCompatibilidad(
            modelo_id=candidato.id,
            estado=estado,
            motivos=motivos or ["Compatible con llama-server y memoria disponible."],
            ram_estimada_gb=ram_est,
            tok_s_estimado=tok_s_est,
            apto_auto_anadir=apto_auto,
        )


class MotorAnalisisFicha:
    """Motor 3: construye la ficha tecnica estructurada para detalle de UI."""

    def generar_ficha(
        self,
        candidato: CandidatoModelo,
        compat: EvaluacionCompatibilidad,
    ) -> dict[str, Any]:
        return {
            "id": candidato.id,
            "nombre_legible": candidato.nombre_legible,
            "categoria": candidato.categoria,
            "cuantizacion": candidato.cuantizacion,
            "tamano_gb": round(float(candidato.tamano_gb or 0.0), 2),
            "licencia": candidato.licencia,
            "fuente": candidato.fuente,
            "repo_hf": candidato.repo_hf,
            "filename": candidato.filename,
            "compatibilidad": asdict(compat),
            "resumen_es": (
                f"{candidato.nombre_legible} ({candidato.cuantizacion}, {candidato.tamano_gb:.1f} GB) · "
                f"Estado: {compat.estado} (~{compat.tok_s_estimado} tok/s est., ~{compat.ram_estimada_gb} GB RAM)."
            ),
            "actualizado_en": datetime.now(timezone.utc).isoformat(),
        }


class MotorDescartesCatalogo:
    """Motor 5: persiste descartes por incompatibilidad o seleccion del usuario."""

    def __init__(self, cache: Any) -> None:
        self._cache = cache

    def listar(self) -> dict[str, dict[str, Any]]:
        data = self._cache.obtener_preferencia(CLAVE_DESCARTES_AUTO, {}) if self._cache else {}
        return data if isinstance(data, dict) else {}

    def descartar(self, modelo_id: str, motivo: str, origen: str = "usuario") -> dict[str, Any]:
        actual = self.listar()
        actual[modelo_id] = {
            "modelo_id": modelo_id,
            "motivo": motivo,
            "origen": origen,
            "fecha": datetime.now(timezone.utc).isoformat(),
        }
        if self._cache:
            self._cache.guardar_preferencia(CLAVE_DESCARTES_AUTO, actual)
        return actual[modelo_id]


class MotorAnadirCatalogo:
    """Motor 4: añade modelos aprobados al catalogo activo sin duplicar."""

    def anadir(self, controlador: Any, candidato: CandidatoModelo) -> bool:
        if CatalogoModelos.obtener_modelo(candidato.id) is not None:
            return False
        payload = dict(candidato.extra)
        payload.setdefault("id", candidato.id)
        payload.setdefault("nombre_legible", candidato.nombre_legible)
        payload.setdefault("repo_hf", candidato.repo_hf)
        payload.setdefault("filename", candidato.filename)
        payload.setdefault("tamano_gb", candidato.tamano_gb)
        payload.setdefault("categoria", candidato.categoria)
        payload.setdefault("license", candidato.licencia)
        if candidato.sha256:
            payload.setdefault("sha256", candidato.sha256)
        controlador.registrar_modelo_remoto(payload)
        return True


class PipelineActualizacionCatalogo:
    """Orquesta los 5 motores de actualizacion automatizada de catalogo."""

    def __init__(self, controlador: Any) -> None:
        self._ctrl = controlador
        self.m_catalogos = MotorAnalisisCatalogos()
        self.m_compat = MotorAnalisisCompatibilidad()
        self.m_ficha = MotorAnalisisFicha()
        self.m_anadir = MotorAnadirCatalogo()
        self.m_descartes = MotorDescartesCatalogo(getattr(controlador, "cache", None))

    def ejecutar(
        self,
        *,
        consultas: list[str] | None = None,
        auto_anadir: bool = False,
        limite_por_consulta: int = 8,
    ) -> dict[str, Any]:
        bunker_cerrado = bool(getattr(self._ctrl, "modo_bunker_cerrado", True))
        candidatos, avisos = self.m_catalogos.analizar(
            consultas=consultas,
            bunker_cerrado=bunker_cerrado,
            limite_por_consulta=limite_por_consulta,
        )
        hw = getattr(self._ctrl, "hardware", None)
        ram_total = float(getattr(hw, "ram_total_gb", 16.0) or 16.0)
        vram_gtt = float(getattr(hw, "vram_total_gb", 0.0) or 0.0)
        descartes_previos = self.m_descartes.listar()

        fichas: list[dict[str, Any]] = []
        compatibles: list[dict[str, Any]] = []
        anadidos: list[str] = []
        descartados_compat: list[dict[str, Any]] = []
        descartados_usuario: list[str] = []

        for c in candidatos:
            if c.id in descartes_previos and descartes_previos[c.id].get("origen") == "usuario":
                descartados_usuario.append(c.id)
                continue
            comp = self.m_compat.evaluar(c, ram_total_gb=ram_total, vram_gtt_gb=vram_gtt)
            ficha = self.m_ficha.generar_ficha(c, comp)
            fichas.append(ficha)
            if comp.estado == "incompatible":
                rec = self.m_descartes.descartar(c.id, "; ".join(comp.motivos), origen="compatibilidad")
                descartados_compat.append(rec)
                continue
            compatibles.append(ficha)
            if auto_anadir and comp.apto_auto_anadir:
                try:
                    if self.m_anadir.anadir(self._ctrl, c):
                        anadidos.append(c.id)
                except Exception as exc:
                    avisos.append(f"No se pudo añadir '{c.id}': {exc}")

        return {
            "ok": True,
            "bunker_cerrado": bunker_cerrado,
            "proveedores_resilientes": list(PROVEEDORES_CATALOGO_RESILIENTE),
            "analizados": len(candidatos),
            "compatibles_count": len(compatibles),
            "anadidos": anadidos,
            "descartados_compatibilidad": descartados_compat,
            "descartados_usuario": descartados_usuario,
            "avisos": avisos,
            "fichas": fichas[:40],
        }


PROVEEDORES_CATALOGO_RESILIENTE: tuple[str, ...] = (
    "huggingface",
    "ollama",
    "modelscope",
    "local_mirror",
)

# Referencias multimodales verificadas (musica, voz/clonacion TTS e imagen).
CATALOGO_MULTIMODAL_EXTENDIDO: tuple[dict[str, Any], ...] = (
    {
        "id": "hexgrad-kokoro-82m",
        "nombre_legible": "Kokoro 82M (TTS ligero Apache-2.0)",
        "repo_hf": "hexgrad/Kokoro-82M",
        "categoria": "tts",
        "licencia": "apache-2.0",
        "fuente": "huggingface",
        "descripcion": "Síntesis de voz ultrarrápida (82M), ideal para ejecución local CPU/ONNX.",
    },
    {
        "id": "resembleai-chatterbox-tts",
        "nombre_legible": "Chatterbox Multilingual (TTS + Clonación de voz)",
        "repo_hf": "ResembleAI/chatterbox",
        "categoria": "tts",
        "licencia": "mit",
        "fuente": "huggingface",
        "descripcion": "Clonación de voz zero-shot multilingüe con control de expresividad.",
    },
    {
        "id": "swivid-f5-tts",
        "nombre_legible": "F5-TTS (Clonación de voz flow-matching)",
        "repo_hf": "SWivid/F5-TTS",
        "categoria": "tts",
        "licencia": "mit",
        "fuente": "huggingface",
        "descripcion": "Clonación de voz a partir de muestras cortas (3–5 s) sin alineación forzada.",
    },
    {
        "id": "ace-step-v1-3.5b",
        "nombre_legible": "ACE-Step v1 3.5B (Generación de música completa)",
        "repo_hf": "ACE-Step/ACE-Step-v1-3.5B",
        "categoria": "audio",
        "licencia": "apache-2.0",
        "fuente": "huggingface",
        "descripcion": "Generación musical estéreo 48 kHz con voz e instrumentación desde texto y letras.",
    },
    {
        "id": "facebook-musicgen-medium",
        "nombre_legible": "MusicGen Medium (Generación musical)",
        "repo_hf": "facebook/musicgen-medium",
        "categoria": "audio",
        "licencia": "cc-by-nc-4.0",
        "fuente": "huggingface",
        "descripcion": "Generación de fragmentos musicales por texto o melodía de referencia.",
    },
    {
        "id": "bfl-flux-1-schnell",
        "nombre_legible": "FLUX.1-schnell (Generación de imágenes)",
        "repo_hf": "black-forest-labs/FLUX.1-schnell",
        "categoria": "image",
        "licencia": "apache-2.0",
        "fuente": "huggingface",
        "descripcion": "Generación de imágenes de alta calidad en pocos pasos con excelente tipografía.",
    },
)


def verificar_requisito_minimo_fase(modelos: list[dict[str, Any]]) -> dict[str, Any]:
    """Valida que exista al menos 1 modelo generativo local y 1 embedding para avanzar de fase."""
    gen_ok = 0
    emb_ok = 0
    for m in modelos or []:
        if not isinstance(m, dict):
            continue
        descargado = bool(m.get("en_disco") if "en_disco" in m else m.get("descargado", True))
        if not descargado:
            continue
        cat = str(m.get("categoria") or "").strip().lower()
        tipo = str(m.get("tipo") or "").strip().lower()
        es_emb = cat == "embedding" or tipo == "embedding" or "embed" in str(m.get("id") or "").lower()
        if es_emb:
            emb_ok += 1
        else:
            gen_ok += 1
    faltan: list[str] = []
    if gen_ok < 1:
        faltan.append("1 modelo generativo local")
    if emb_ok < 1:
        faltan.append("1 modelo de embeddings local")
    return {
        "ok": gen_ok >= 1 and emb_ok >= 1,
        "generativos_locales": gen_ok,
        "embeddings_locales": emb_ok,
        "faltan": faltan,
    }
