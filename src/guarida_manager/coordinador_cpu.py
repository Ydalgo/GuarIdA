"""Coordinador ultraligero residente en CPU + enrutamiento hacia especialistas GPU (ADR-017 / IDEA-001)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from guarida_manager.engine.llm_asm_client import BackendLlmAsm, soporta_avx2_fma_linux
from guarida_manager.engine.server import LlamaServerConfig, asegurar_puerto_disponible
from guarida_manager.roles import MensajeInterModelo, RolAgente

_PREFERENCIA_COORDINADOR = (
    "qwen2.5-0.5b-chat-q4",
    "qwen2.5-coder-0.5b-q4",
    "qwen2.5-coder-1.5b-q4",
)

_RE_CODIGO = re.compile(
    r"\b(código|codigo|python|refactor|bug|error|traceback|parche|diff|funcion|función|clase|test|unittest|pytest|ast|sql|endpoint|api)\b",
    re.IGNORECASE,
)
_RE_VISION = re.compile(
    r"\b(imagen|captura|diagrama|esquema|ocr|png|jpg|jpeg|screenshot|foto)\b",
    re.IGNORECASE,
)
_RE_RAG = re.compile(
    r"\b(archivo|fichero|documento|repositorio|proyecto|carpeta|pdf|markdown|busca en|fuente)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DecisionEnrutamiento:
    destino: str             # "coordinador_cpu" | "especialista_coder" | "especialista_rag" | "especialista_vision"
    rol_objetivo: str
    motivo: str
    requiere_gpu: bool
    confianza: float


class CoordinadorCPU:
    """Gestiona el modelo coordinador sub-1B en CPU pura para no desalojar especialistas de VRAM/GTT."""

    PUERTO_PREDETERMINADO = 8084

    def __init__(
        self,
        host: str = "127.0.0.1",
        puerto: int = PUERTO_PREDETERMINADO,
        backend_asm: Optional[BackendLlmAsm] = None,
    ) -> None:
        self.host = host
        self.puerto = puerto
        self.backend_asm = backend_asm or BackendLlmAsm()

    def seleccionar_modelo_ligero(self, modelos_catalogo: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
        """Elige el mejor modelo sub-1B/ligero disponible en disco para residir en CPU."""
        en_disco = [
            m
            for m in (modelos_catalogo or [])
            if m.get("en_disco") and m.get("categoria") != "embedding"
        ]
        if not en_disco:
            return None

        por_id = {str(m.get("id")): m for m in en_disco}
        for mid in _PREFERENCIA_COORDINADOR:
            if mid in por_id:
                return por_id[mid]

        ligeros = sorted(en_disco, key=lambda m: float(m.get("tamano_gb") or 99.0))
        return ligeros[0] if float(ligeros[0].get("tamano_gb") or 99.0) <= 1.5 else None

    def construir_config_cpu(
        self,
        modelo_path: Path,
        modelo_id: str,
        nucleos_fisicos: int = 4,
        hilos_logicos: int = 8,
        ram_libre_gb: Optional[float] = None,
        puerto_gpu_ocupado: int = 8083,
    ) -> LlamaServerConfig:
        """Construye configuración estrictamente CPU (`n_gpu_layers=0`) en puerto independiente."""
        puerto_libre = asegurar_puerto_disponible(
            self.host,
            self.puerto,
            excluir={puerto_gpu_ocupado},
        )
        cfg = LlamaServerConfig(
            modelo_path=Path(modelo_path),
            host=self.host,
            port=puerto_libre,
            n_gpu_layers=0,
            ctx_size=2048,
            batch_size=256,
            threads=nucleos_fisicos if nucleos_fisicos > 0 else None,
            kv_cache_type="q8_0",
            alias=f"coord-{modelo_id}",
        ).aplicar_optimizaciones_seguras(
            hilos_logicos=hilos_logicos,
            modo_codigo=False,
            ram_libre_gb=ram_libre_gb,
            nucleos_fisicos=nucleos_fisicos,
        )
        if cfg.poll is None:
            cfg.poll = 50
        return cfg

    def clasificar_intencion(
        self,
        consulta: str,
        tiene_proyecto: bool = False,
        tiene_imagen: bool = False,
    ) -> DecisionEnrutamiento:
        """Clasifica determinísticamente en 0 ms si atiende el Coordinador CPU o un Especialista GPU."""
        texto = (consulta or "").strip()
        if tiene_imagen or _RE_VISION.search(texto):
            return DecisionEnrutamiento(
                destino="especialista_vision",
                rol_objetivo=RolAgente.CONVERSACIONAL.value,
                motivo="La consulta requiere análisis visual/OCR mediante especialista VLM en GPU.",
                requiere_gpu=True,
                confianza=0.92,
            )

        if _RE_CODIGO.search(texto):
            return DecisionEnrutamiento(
                destino="especialista_coder",
                rol_objetivo=RolAgente.CODER.value,
                motivo="Tarea técnica de programación/código/AST; se delega al especialista Coder en GPU.",
                requiere_gpu=True,
                confianza=0.9,
            )

        if tiene_proyecto and (_RE_RAG.search(texto) or len(texto) > 120):
            return DecisionEnrutamiento(
                destino="especialista_rag",
                rol_objetivo=RolAgente.EMBEDDING_INDEXER.value,
                motivo="Consulta sobre repositorio o documentos indexados; requiere RAG + especialista.",
                requiere_gpu=True,
                confianza=0.85,
            )

        return DecisionEnrutamiento(
            destino="coordinador_cpu",
            rol_objetivo=RolAgente.COORDINADOR.value,
            motivo="Consulta conversacional breve; atendida directamente en CPU sin tocar la VRAM/GTT.",
            requiere_gpu=False,
            confianza=0.88,
        )

    def enrutar_y_construir_mensaje(
        self,
        consulta: str,
        idioma: str = "es",
        tiene_proyecto: bool = False,
        tiene_imagen: bool = False,
    ) -> tuple[DecisionEnrutamiento, MensajeInterModelo]:
        decision = self.clasificar_intencion(
            consulta=consulta,
            tiene_proyecto=tiene_proyecto,
            tiene_imagen=tiene_imagen,
        )
        accion = {
            "especialista_coder": "SOLICITUD_CODIGO",
            "especialista_rag": "CONSULTA_NODOS",
            "especialista_vision": "ANALISIS_VISUAL",
        }.get(decision.destino, "PLAN_TRABAJO")
        msg = MensajeInterModelo(
            emisor_rol=RolAgente.COORDINADOR.value,
            receptor_rol=decision.rol_objetivo,
            tipo_accion=accion,
            idioma_comunicacion=idioma,
            payload={
                "consulta": consulta,
                "destino": decision.destino,
                "requiere_gpu": decision.requiere_gpu,
                "motivo": decision.motivo,
            },
        )
        return decision, msg

    def estado(self, modelos_catalogo: list[dict[str, Any]]) -> dict[str, Any]:
        ligero = self.seleccionar_modelo_ligero(modelos_catalogo)
        usa_asm = self.backend_asm.es_viable()
        return {
            "disponible": bool(ligero or usa_asm),
            "backend": "llm.asm" if usa_asm else "llama-server CPU (fallback)",
            "soporta_llm_asm_nativo": soporta_avx2_fma_linux(),
            "modelo_coordinador_id": ligero.get("id") if ligero else None,
            "nombre_modelo": ligero.get("nombre_legible") if ligero else None,
            "tamano_gb": ligero.get("tamano_gb") if ligero else None,
            "puerto_cpu": self.puerto,
            "n_gpu_layers": 0,
            "vram_especialista_libre_pct": 100,
        }
