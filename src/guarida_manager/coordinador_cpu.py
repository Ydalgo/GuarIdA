# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Coordinador ultraligero residente en CPU + enrutamiento hacia especialistas GPU (ADR-017 / IDEA-001)."""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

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

    def asistente_fases_lenguaje_natural(
        self,
        consulta: str,
        hw_info: Any = None,
        modelos_catalogo: Optional[list[dict[str, Any]]] = None,
        fases_info: Optional[dict[str, Any]] = None,
        privacidad_modo: str = "estandar",
        bunker_cerrado: bool = True,
        cliente_cpu: Optional[Any] = None,
        estado_sistema: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Asistente copiloto determinista/CPU (IDEA-077) que traduce lenguaje natural a acciones confirmables."""
        q = (consulta or "").strip()
        if not q:
            raise ValueError("Se requiere una consulta para el asistente de fases.")
        q_low = q.lower()
        catalogo = list(modelos_catalogo or [])
        sys_info = dict(estado_sistema or {})
        acciones: list[dict[str, Any]] = []
        modelos_sugeridos: list[dict[str, Any]] = []

        # 1. Intencion de seguridad / privacidad / búnker / OpenCode
        if any(p in q_low for p in ("seguro", "rgpd", "privacidad", "bunker", "búnker", "offline", "opencode")):
            intencion = "configuracion_seguridad"
            partes_resp: list[str] = []
            if any(p in q_low for p in ("seguro", "rgpd", "privacidad", "estricto")):
                acciones.append({
                    "id": "priv_rgpd",
                    "titulo": "Activar privacidad RGPD estricta",
                    "endpoint": "/api/privacy",
                    "metodo": "POST",
                    "payload": {"modo": "rgpd_estricto"},
                })
                partes_resp.append(f"Privacidad actual: `{privacidad_modo}`. Propongo activar `rgpd_estricto`.")
            if "abrir" in q_low and ("bunker" in q_low or "búnker" in q_low):
                acciones.append({
                    "id": "bunker_open",
                    "titulo": "Abrir búnker (modo desarrollo/red)",
                    "endpoint": "/api/bunker/mode",
                    "metodo": "POST",
                    "payload": {"cerrado": False},
                })
                partes_resp.append("Propongo abrir el búnker temporalmente para desarrollo.")
            elif "cerrar" in q_low or "offline" in q_low:
                acciones.append({
                    "id": "bunker_close",
                    "titulo": "Cerrar búnker (100% offline)",
                    "endpoint": "/api/bunker/mode",
                    "metodo": "POST",
                    "payload": {"cerrado": True},
                })
                partes_resp.append(
                    f"Estado búnker actual: {'cerrado' if bunker_cerrado else 'abierto'}. Propongo cerrarlo (100% offline)."
                )
            if "opencode" in q_low:
                acciones.append({
                    "id": "sync_opencode",
                    "titulo": "Sincronizar OpenCode con GuarIdA",
                    "endpoint": "/api/opencode/sync",
                    "metodo": "POST",
                    "payload": {"destino": "global"},
                })
                partes_resp.append("Propongo sincronizar la configuración local de OpenCode.")
            respuesta = " ".join(partes_resp) or "Puedo ajustar privacidad RGPD, estado del búnker o OpenCode si lo confirmas."

        # 2. Intencion de busqueda/recomendacion de modelos reales del catalogo
        elif any(p in q_low for p in ("modelo", "modelos", "descargar", "código", "codigo", "médico", "medico", "rápido", "rapido", "ligero", "vram", "ram")):
            intencion = "filtrar_modelos"
            quiere_codigo = any(k in q_low for k in ("código", "codigo", "programar", "coder", "python"))
            quiere_ligero = any(k in q_low for k in ("ligero", "rápido", "rapido", "cpu", "pequeño", "pequeno", "poca ram"))
            quiere_emb = "embedding" in q_low or "rag" in q_low

            candidatos = [m for m in catalogo if m.get("categoria") != "embedding" or quiere_emb]
            if quiere_codigo:
                coders = [m for m in candidatos if "coder" in str(m.get("id", "")).lower() or "code" in str(m.get("rol", "")).lower()]
                if coders:
                    candidatos = coders
            compatibles = [m for m in candidatos if m.get("compatible", True) and m.get("cabe_en_memoria", True)]
            if compatibles:
                candidatos = compatibles
            candidatos = sorted(
                candidatos,
                key=lambda m: float(m.get("tamano_gb") or 99.0),
                reverse=not quiere_ligero,
            )
            if quiere_ligero:
                candidatos = sorted(candidatos, key=lambda m: float(m.get("tamano_gb") or 99.0))
            else:
                candidatos = sorted(
                    candidatos,
                    key=lambda m: (bool(m.get("en_disco")), -abs(float(m.get("tamano_gb") or 4.0) - 4.5)),
                    reverse=True,
                )

            top = candidatos[:3]
            for m in top:
                mid = str(m.get("id") or "")
                modelos_sugeridos.append({
                    "id": mid,
                    "nombre": m.get("nombre_legible") or mid,
                    "tamano_gb": m.get("tamano_gb"),
                    "en_disco": bool(m.get("en_disco")),
                })
                if m.get("en_disco"):
                    acciones.append({
                        "id": f"usar_{mid}",
                        "titulo": f"Cargar {mid} en el motor",
                        "endpoint": "/api/engine/start",
                        "metodo": "POST",
                        "payload": {"modelo_id": mid},
                    })
                else:
                    acciones.append({
                        "id": f"dl_{mid}",
                        "titulo": f"Descargar {mid} ({m.get('tamano_gb', '?')} GB)",
                        "endpoint": "/api/models/download-selected",
                        "metodo": "POST",
                        "payload": {"modelos": [mid], "async": True},
                    })

            if top:
                nombres = ", ".join(f"{m['id']} ({m.get('tamano_gb', '?')} GB)" for m in top)
                respuesta = f"Según tu hardware real y el catálogo verificado, te recomiendo: {nombres}."
            else:
                respuesta = "No he encontrado modelos compatibles en el catálogo actual para ese criterio."

        # 2b. Intencion de actualizaciones, llama-server o herramientas del bunker
        elif any(p in q_low for p in ("actualiz", "llama", "version", "versión", "motor", "binario", "herramienta", "ripgrep", "ast-grep", "cloudflared", "gtm")):
            intencion = "estado_motor_y_actualizaciones"
            act = sys_info.get("actualizaciones") or {}
            llama_info = act.get("llama_cpp") or {}
            ver_loc = llama_info.get("version_local") or sys_info.get("llama_version") or "no detectada"
            ver_rem = llama_info.get("version_remota")
            hay_act = bool(llama_info.get("hay_actualizacion"))
            err_act = llama_info.get("error") or ""
            herrs = sys_info.get("herramientas") or []
            faltantes = [h.get("nombre") or h.get("id") for h in herrs if not h.get("instalada")]

            if hay_act and ver_rem:
                respuesta = (
                    f"Tu llama-server local está en `{ver_loc}` y hay una versión más reciente disponible (`{ver_rem}`)."
                )
                acciones.append({
                    "id": "apply_llama_update",
                    "titulo": f"Actualizar llama-server a {ver_rem}",
                    "endpoint": "/api/updates/apply",
                    "metodo": "POST",
                    "payload": {},
                })
            elif ver_rem:
                respuesta = f"llama-server está actualizado en `{ver_loc}` (última comprobada: `{ver_rem}`)."
            else:
                nota_offline = (
                    " El Modo Búnker está cerrado (offline), por lo que no se consulta GitHub automáticamente."
                    if bunker_cerrado
                    else (f" ({err_act})" if err_act else "")
                )
                respuesta = f"llama-server local detectado: `{ver_loc}`.{nota_offline}"

            if faltantes:
                respuesta += f" Herramientas opcionales pendientes: {', '.join(faltantes)}."
                acciones.append({
                    "id": "dl_missing_tools",
                    "titulo": "Descargar herramientas pendientes",
                    "endpoint": "/api/tools/download",
                    "metodo": "POST",
                    "payload": {},
                })

        # 2c. Intencion sobre pesos nativos (Safetensors / PyTorch)
        elif any(p in q_low for p in ("peso", "pesos", "safetensor", "pytorch", "formato")):
            intencion = "pesos_nativos_safetensors"
            st_mods = [m for m in catalogo if str(m.get("formato") or "gguf") != "gguf"]
            en_disco_st = [m["id"] for m in st_mods if m.get("en_disco")]
            if st_mods:
                ejemplos = ", ".join(m["id"] for m in st_mods[:4])
                respuesta = (
                    f"GuarIdA soporta pesos nativos Safetensors mediante `MotorTensoresLocales` (transformers/torch), "
                    f"descargándolos en subcarpetas aisladas con su `config.json` y tokenizador. "
                    f"Disponibles en catálogo: {ejemplos}."
                )
                if en_disco_st:
                    respuesta += f" Ya en disco: {', '.join(en_disco_st)}."
                elif not st_mods[0].get("en_disco"):
                    acciones.append({
                        "id": f"dl_{st_mods[0]['id']}",
                        "titulo": f"Descargar {st_mods[0]['id']} ({st_mods[0].get('tamano_gb', '?')} GB)",
                        "endpoint": "/api/models/download-selected",
                        "metodo": "POST",
                        "payload": {"modelos": [st_mods[0]["id"]], "async": True},
                    })
            else:
                respuesta = "GuarIdA soporta pesos Safetensors además de GGUF; puedes filtrarlos en Fase 3 con 'Pesos (Safetensors)'."

        # 2d. Intencion sobre pruebas, calibracion o modelos en disco
        elif any(p in q_low for p in ("prueba", "pruebas", "test", "tests", "calibr", "afin", "score", "en disco", "descargad", "instalad")):
            intencion = "estado_pruebas_y_modelos"
            en_disco = [m for m in catalogo if m.get("en_disco")]
            calibrados = [m for m in en_disco if (m.get("afinamiento") or {}).get("precision_pct") is not None]
            respuesta = (
                f"Tienes {len(en_disco)} modelo(s) en disco y {len(calibrados)} calibrado(s) en Fase 4. "
                f"Cada equipo usa su propio `hash_hardware` para no heredar parámetros de llama.cpp de otro PC."
            )
            if en_disco:
                acciones.append({
                    "id": "refresh_hw",
                    "titulo": "Redetectar hardware actual",
                    "endpoint": "/api/hardware/refresh",
                    "metodo": "POST",
                    "payload": {},
                })

        # 3. Explicacion de fases o hardware detectado
        else:
            intencion = "explicar_fase_o_hardware"
            ram_gb = float(getattr(hw_info, "ram_total_gb", 0.0) or 0.0) if hw_info else 0.0
            gpu = str(getattr(hw_info, "nombre_gpu_principal", "") or "CPU local") if hw_info else "CPU local"
            gtt_gb = float(getattr(hw_info, "gtt_disponible_gb", 0.0) or 0.0) if hw_info else 0.0
            m_fase = re.search(r"fase\s*(\d{1,2})", q_low)
            fases = (fases_info or {}).get("fases") or []
            if m_fase and fases:
                num = int(m_fase.group(1))
                f_obj = next((f for f in fases if int(f.get("num", 0)) == num), None)
                if f_obj:
                    respuesta = (
                        f"Fase {num} ({f_obj.get('titulo')}): {f_obj.get('descripcion')} "
                        f"Estado actual: {f_obj.get('resumen_vivo') or ('Completada' if f_obj.get('completada') else 'Pendiente')}."
                    )
                else:
                    respuesta = f"GuarIdA tiene 10 fases (de Hardware en Fase 1 a Entorno IDE en Fase 10). Tu equipo tiene {ram_gb:.1f} GB RAM y {gpu}."
            else:
                fase_act = (fases_info or {}).get("fase_actual", 1)
                respuesta = (
                    f"Equipo detectado: {ram_gb:.1f} GB RAM, GPU/iGPU {gpu} ({gtt_gb:.1f} GB VRAM/GTT). "
                    f"Estás en la Fase {fase_act} de 10. Puedes preguntarme por cualquier fase, pedir un modelo compatible o ajustar privacidad/búnker."
                )

        fuente = "determinista_cpu"
        if cliente_cpu is not None and getattr(cliente_cpu, "esta_disponible", lambda: False)():
            try:
                ram_ctx = float(getattr(hw_info, "ram_total_gb", 0.0) or 0.0) if hw_info else 0.0
                gpu_ctx = str(getattr(hw_info, "nombre_gpu_principal", "") or "CPU") if hw_info else "CPU"
                en_disco_ids = [m["id"] for m in catalogo if m.get("en_disco")][:8]
                act_ctx = (sys_info.get("actualizaciones") or {}).get("llama_cpp") or {}
                contexto_vivo = (
                    f"Hardware: {ram_ctx:.1f} GB RAM, GPU {gpu_ctx}. "
                    f"llama-server: {act_ctx.get('version_local') or sys_info.get('llama_version') or 'desconocida'} "
                    f"(actualizacion={act_ctx.get('hay_actualizacion', False)}). "
                    f"Bunker cerrado={bunker_cerrado}, Privacidad={privacidad_modo}. "
                    f"Modelos en disco={en_disco_ids}. "
                    f"Resumen base: {respuesta}"
                )
                resp_llm = cliente_cpu.completar_chat(
                    mensajes=[
                        {
                            "role": "system",
                            "content": (
                                "Eres el asistente rapido de GuarIdA. Responde de forma directa y util en 1-3 frases en espanol "
                                "usando solo los datos verificados del sistema, sin inventar modelos ni cifras."
                            ),
                        },
                        {"role": "user", "content": f"Pregunta: {q}\nDatos verificados: {contexto_vivo}"},
                    ],
                    temperature=0.1,
                    max_tokens=160,
                )
                txt_llm = (
                    ((resp_llm.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                ).strip()
                if txt_llm:
                    respuesta = txt_llm
                    fuente = "coordinador_cpu_llm"
            except Exception as _exc_ign:
                _log_exc.debug("Excepcion controlada en coordinador_cpu.py: %s", _exc_ign)

        return {
            "intencion": intencion,
            "respuesta": respuesta,
            "modelos_sugeridos": modelos_sugeridos,
            "acciones_propuestas": acciones,
            "requiere_confirmacion": bool(acciones),
            "aplicado": False,
            "fuente_datos": fuente,
        }
