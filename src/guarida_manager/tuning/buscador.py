# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import datetime
import hashlib
import json
import subprocess
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager.cache import ConfiguracionOptimaRegistro, GestorCache
from guarida_manager.engine.server import (
    LlamaServerConfig,
    es_modelo_razonamiento_hibrido,
)
from guarida_manager.hardware import obtener_informacion_hardware
from guarida_manager.logger import obtener_logger
from guarida_manager.telemetry import MonitorTelemetriaHardware
from guarida_manager.tuning.bateria import BateriaEstresLlama
from guarida_manager.tuning.barrido_progresivo import (
    calibrar_perfil_hardware_llama,
    explorar_modelo_progresivo_bench,
)
from guarida_manager.tuning.capacidades import CapacidadesBinario, DescubridorCapacidades
from guarida_manager.tuning.ejecutor import EjecutorIntentoLlama, ResultadoIntentoConfig
from guarida_manager.tuning.perfil_hardware_motor import formatear_mensaje_fase
from guarida_manager.tuning.perfiles import (
    GestorPerfilesTuning,
    PerfilBarrido,
    PerfilBateria,
    calcular_hash_canonico_dict,
)
from guarida_manager.tuning.scoring import EvaluadorScoring

logger = obtener_logger("tuning.buscador")


def es_modelo_moe(modelo_id: str, modelo_path: Optional[Path] = None) -> bool:
    """Detecta si el modelo es Mixture of Experts por cabecera GGUF y pistas de nombre (T10)."""
    if modelo_path and str(modelo_path).lower().endswith(".gguf") and Path(modelo_path).is_file():
        try:
            from guarida_manager.motores.clasificador_gguf import inspeccionar_cabecera_gguf

            cab = inspeccionar_cabecera_gguf(modelo_path)
            arq = str(cab.get("arquitectura") or "").lower()
            if any(k in arq for k in ("moe", "mixtral", "qwen3next")):
                return True
        except (OSError, ValueError, ImportError) as exc_moe:
            _log_exc.debug("Inspeccion GGUF MoE omitida para '%s': %s", modelo_id, exc_moe)
    nombre = f"{modelo_id} {modelo_path.name if modelo_path else ''}".lower()
    indicadores = ("moe", "-a3b", "-a2b", "-a4b", "-a14b", "30b-a3b", "mixtral", "8x7b", "8x22b", "16x")
    return any(ind in nombre for ind in indicadores)


class BuscadorAfinamientoEtapas:
    """Orquesta la búsqueda por etapas, poda temprana y validación end-to-end de configuraciones óptimas."""

    def __init__(
        self,
        modelo_path: Path,
        modelo_id: str,
        capacidades: CapacidadesBinario,
        perfil_barrido: Optional[PerfilBarrido] = None,
        perfil_bateria: Optional[PerfilBateria] = None,
        gestor_cache: Optional[GestorCache] = None,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
        modelo_borrador_path: Optional[Path] = None,
    ):
        self.modelo_path = Path(modelo_path)
        self.modelo_borrador_path = Path(modelo_borrador_path) if modelo_borrador_path else None
        self.modelo_id = modelo_id
        self.capacidades = capacidades
        self.perfil_barrido = perfil_barrido or GestorPerfilesTuning.obtener_perfil_barrido("estandar")
        self.perfil_bateria = perfil_bateria or GestorPerfilesTuning.obtener_perfil_bateria(self.perfil_barrido.nombre)
        self.es_modelo_embedding = any(
            k in self.modelo_id.lower() for k in ("embed", "bge", "minilm", "jina", "snowflake")
        )
        if self.es_modelo_embedding:
            self.perfil_bateria.escenarios_activos = ["embedding"]
            self.perfil_barrido.objetivo_scoring = "embedding"
        self.cache = gestor_cache or GestorCache()
        self.callback_progreso = callback_progreso
        self.ejecutor = EjecutorIntentoLlama()
        self.memo_configs: dict[str, ResultadoIntentoConfig] = {}
        self.mejor_score_global = 0.0
        self.mejor_resultado: Optional[ResultadoIntentoConfig] = None
        self.baseline_resultado: Optional[ResultadoIntentoConfig] = None
        self.ultima_sesion_id: Optional[str] = None
        self.tiempo_inicio = 0.0

    def _notificar(self, mensaje: str, progreso: float = 0.0) -> None:
        hora_actual = datetime.datetime.now().strftime("%H:%M:%S")
        if self.tiempo_inicio > 0:
            transcurrido = int(time.time() - self.tiempo_inicio)
            minutos = transcurrido // 60
            segundos = transcurrido % 60
            transcurrido_str = f"{minutos:02d}:{segundos:02d}"

            if 0.05 < progreso < 0.99:
                eta_total = transcurrido / progreso
                eta_restante = max(0, int(eta_total - transcurrido))
                eta_str = f"{eta_restante // 60:02d}:{eta_restante % 60:02d}"
            else:
                eta_str = "--:--"
            prefijo = f"[{hora_actual} | {transcurrido_str} | ETA: {eta_str}]"
        else:
            prefijo = f"[{hora_actual}]"

        linea = f"{prefijo} [{progreso * 100:4.1f}%] {mensaje}" if progreso > 0 else f"{prefijo} {mensaje}"
        if self.callback_progreso:
            self.callback_progreso(linea, progreso)
        else:
            print(linea)

    def _presupuesto_agotado(self) -> bool:
        if self.perfil_barrido.presupuesto_minutos <= 0:
            return False
        transcurrido_min = (time.time() - self.tiempo_inicio) / 60.0
        return transcurrido_min >= self.perfil_barrido.presupuesto_minutos

    def _timeout_acotado_presupuesto(self, timeout_s: int) -> int:
        """Acota el timeout de cada prueba al tiempo restante del presupuesto global."""
        if self.perfil_barrido.presupuesto_minutos <= 0 or self.tiempo_inicio <= 0:
            return max(10, int(timeout_s))
        restante_s = (self.perfil_barrido.presupuesto_minutos * 60.0) - (time.time() - self.tiempo_inicio)
        if restante_s <= 0:
            return 10
        return max(10, min(int(timeout_s), int(restante_s)))

    def _crear_hash_config(self, args_dict: dict[str, Any]) -> str:
        claves_relevantes = {
            "n_gpu_layers": args_dict.get("n_gpu_layers", 0),
            "threads": args_dict.get("threads", 4),
            "batch_size": args_dict.get("batch_size", 512),
            "ubatch_size": args_dict.get("ubatch_size", 512),
            "kv_cache_tipo": args_dict.get("kv_cache_type") or args_dict.get("kv_cache_tipo") or "f16",
            "kv_cache_tipo_v": (
                args_dict.get("kv_cache_type_v")
                or args_dict.get("kv_cache_tipo_v")
                or args_dict.get("kv_cache_type")
                or args_dict.get("kv_cache_tipo")
                or "f16"
            ),
            "flash_attn": bool(args_dict.get("flash_attn", False)),
            "ctx_size": args_dict.get("ctx_size", 4096),
            "spec_type": args_dict.get("spec_type"),
            "poll": args_dict.get("poll"),
            "load_mode": args_dict.get("load_mode"),
            "no_kv_offload": bool(args_dict.get("no_kv_offload", False)),
            "repack": bool(args_dict.get("repack", True)),
            "cache_ram_mib": args_dict.get("cache_ram_mib"),
            "reasoning_mode": args_dict.get("reasoning_mode"),
            "ctx_shift": bool(args_dict.get("ctx_shift", False)),
            "lookup_cache": args_dict.get("lookup_cache"),
            "model_draft_path": args_dict.get("model_draft_path"),
        }
        return calcular_hash_canonico_dict(claves_relevantes)

    def _obtener_extra_args_gtt(self) -> list[str]:
        args: list[str] = []
        if self.capacidades.tiene_flag("-nkvo"):
            args.append("-nkvo")
        elif self.capacidades.tiene_flag("--no-kv-offload"):
            args.append("--no-kv-offload")
        if self.capacidades.tiene_flag("-lm"):
            args.extend(["-lm", "none"])
        elif self.capacidades.tiene_flag("--load-mode"):
            args.extend(["--load-mode", "none"])
        elif self.capacidades.tiene_flag("--no-mmap"):
            args.append("--no-mmap")
        return args

    def _obtener_extra_args_cpu_puro(self) -> list[str]:
        args = self._obtener_extra_args_gtt()
        if self.capacidades.tiene_flag("--device"):
            args.extend(["--device", "none"])
        elif self.capacidades.tiene_flag("-dev"):
            args.extend(["-dev", "none"])
        return args

    def podar_espacio_por_hardware(self, hw: Any, tamano_gb: float) -> dict[str, Any]:
        """Poda de antemano ngl, contextos y batches inviables segun RAM, GTT y nucleos (P5-2)."""
        ram_gb = float(getattr(hw, "ram_total_gb", 0.0) or 0.0)
        gtt_gb = float(getattr(hw, "gtt_disponible_gb", 0.0) or 0.0)
        nucleos = int(getattr(hw, "nucleos_fisicos", 0) or 0)
        tiene_gpu = bool(getattr(hw, "tiene_aceleracion_gpu", False))

        # 1. Capas GPU viables
        gtt_segura_gb = min(gtt_gb * 0.65, max(0.0, gtt_gb - 1.5)) if gtt_gb > 0 else 0.0
        if not tiene_gpu:
            ngl_lista = [0]
        elif tamano_gb > 0 and gtt_gb > 0 and tamano_gb >= gtt_segura_gb:
            if gtt_gb <= 2.5 and tamano_gb > gtt_gb:
                ngl_lista = [0]
            else:
                max_ngl = max(4, int(18 * (gtt_gb * 0.55 / tamano_gb)))
                ngl_lista = sorted({0, max(4, max_ngl // 2), max_ngl})
        else:
            ngl_lista = [0, 22, 99]

        # 2. Ventanas de contexto viables segun RAM/GTT
        ctx_orig = list(getattr(self.perfil_barrido, "ctx_escalones", None) or [2048, 4096])
        if (ram_gb > 0 and ram_gb <= 6.5) or (tamano_gb > 0 and ram_gb > 0 and tamano_gb >= ram_gb * 0.55):
            ctx_max = 2048
        elif (ram_gb > 0 and ram_gb <= 9.0) or (tiene_gpu and gtt_gb > 0 and gtt_gb <= 4.5):
            ctx_max = 4096
        elif ram_gb > 0 and ram_gb <= 17.0:
            ctx_max = 8192
        else:
            ctx_max = max(ctx_orig) if ctx_orig else 16384
        ctx_podados = [c for c in ctx_orig if int(c) <= ctx_max]
        if not ctx_podados:
            ctx_podados = [min(ctx_orig) if ctx_orig else 2048]

        # 3. Batches viables en hardware modesto
        batch_orig = list(getattr(self.perfil_barrido, "batch_sizes", None) or [512])
        ubatch_orig = list(getattr(self.perfil_barrido, "ubatch_sizes", None) or [512])
        equipo_modesto = (ram_gb > 0 and ram_gb <= 8.5) or (nucleos > 0 and nucleos <= 4)
        if equipo_modesto:
            batch_podados = [b for b in batch_orig if int(b) <= 1024] or [min(batch_orig)]
            ubatch_podados = [ub for ub in ubatch_orig if int(ub) <= 512] or [min(ubatch_orig)]
            batches_bench = "512"
        else:
            batch_podados = batch_orig
            ubatch_podados = ubatch_orig
            batches_bench = "512,1024"

        return {
            "ngl_lista": ngl_lista,
            "ctx_escalones": ctx_podados,
            "batch_sizes": batch_podados,
            "ubatch_sizes": ubatch_podados,
            "batches_bench": batches_bench,
            "equipo_modesto": equipo_modesto,
        }

    def evaluar_estrategia_fa_kv(
        self,
        hw: Any,
        tamano_modelo_gb: float,
        ctx_objetivo: int = 4096,
    ) -> tuple[list[bool], list[str], str]:
        """Determina las opciones de FlashAttention y KV cache según hardware y holgura (T5+T4)."""
        gpus = getattr(hw, "gpus", ()) or ()
        es_igpu = (
            getattr(hw, "tipo_gpu_principal", "") in ("Intel", "CPU", "Integrada / APU")
            or not getattr(hw, "tiene_aceleracion_gpu", False)
            or (bool(gpus) and all(getattr(g, "vram_dedicada_gb", 0) == 0 for g in gpus))
        )
        gtt_gb = float(getattr(hw, "gtt_disponible_gb", 0.0) or 0.0)
        umbral_holgura = float(getattr(self.perfil_barrido, "umbral_holgura_vram_fa", 0.70))
        puede_fa = bool(self.capacidades.soporta_flash_attn and self.perfil_barrido.probar_flash_attn)

        if es_igpu:
            con_holgura = (
                tamano_modelo_gb > 0
                and gtt_gb > 0
                and (tamano_modelo_gb / gtt_gb) < umbral_holgura
                and ctx_objetivo <= 4096
            )
            if con_holgura:
                opciones_fa = [False, True] if puede_fa else [False]
                return (
                    opciones_fa,
                    ["f16", "q8_0"],
                    "iGPU con holgura GTT: priorizando -fa off + KV f16 para evitar penalización de decode",
                )
            opciones_fa = [True, False] if puede_fa else [False]
            return (
                opciones_fa,
                ["f16", "q8_0"],
                "iGPU justa o contexto largo: explorando -fa on + KV q8_0 como ahorro de GTT",
            )

        opciones_fa = [True, False] if puede_fa else [False]
        return (
            opciones_fa,
            list(self.perfil_barrido.kv_cache_tipos),
            "GPU dedicada: explorando FlashAttention y tipos KV del perfil",
        )

    def evaluar_estrategia_moe(self, hw: Any, tamano_modelo_gb: float) -> dict[str, Any]:
        """Evalúa el reparto selectivo de expertos MoE CPU/GPU (T10)."""
        es_moe = es_modelo_moe(self.modelo_id, self.modelo_path)
        gtt_gb = float(getattr(hw, "gtt_disponible_gb", 0.0) or 0.0)
        if not es_moe:
            return {
                "es_moe": False,
                "usar_moe_offload": False,
                "cpu_moe": False,
                "moe_cache_mib": None,
                "motivo": "Modelo denso",
            }
        if (
            tamano_modelo_gb > 0
            and gtt_gb > 0
            and tamano_modelo_gb > (gtt_gb * 0.85)
            and getattr(self.capacidades, "soporta_moe_offload", False)
        ):
            moe_cache_mib: Optional[int] = None
            if self.capacidades.tiene_flag("--moe-cache-mib") and gtt_gb >= 4.0:
                moe_cache_mib = min(2048, int(gtt_gb * 128))
            return {
                "es_moe": True,
                "usar_moe_offload": True,
                "cpu_moe": True,
                "moe_cache_mib": moe_cache_mib,
                "motivo": "MoE supera 85% de GTT/VRAM: activando -cmoe + caché de expertos",
            }
        return {
            "es_moe": True,
            "usar_moe_offload": False,
            "cpu_moe": False,
            "moe_cache_mib": None,
            "motivo": "MoE cabe en memoria o binario sin soporte -cmoe",
        }

    @staticmethod
    def evaluar_viabilidad_borrador(
        hw: Any,
        tamano_modelo_gb: float,
        tamano_borrador_gb: float,
        margen_gb: float = 1.5,
    ) -> tuple[bool, str]:
        """Decide si es viable activar -md (T7) solo en GPU dedicada con holgura real de VRAM."""
        gpus = getattr(hw, "gpus", ()) or ()
        vram_dedicada = max((float(getattr(g, "vram_dedicada_gb", 0.0) or 0.0) for g in gpus), default=0.0)
        es_igpu = (
            getattr(hw, "tipo_gpu_principal", "") in ("Intel", "CPU", "Integrada / APU")
            or not getattr(hw, "tiene_aceleracion_gpu", False)
            or vram_dedicada <= 0.0
        )
        if es_igpu:
            return False, "Borrador -md desactivado en CPU/iGPU para evitar contención de memoria compartida"
        if vram_dedicada < 8.0:
            return False, f"VRAM dedicada insuficiente ({vram_dedicada:.1f} GB < 8.0 GB)"
        total_req = tamano_modelo_gb + tamano_borrador_gb + margen_gb
        if total_req > vram_dedicada:
            return False, f"Sin holgura para borrador ({total_req:.1f} GB > {vram_dedicada:.1f} GB VRAM)"
        return True, f"GPU dedicada con holgura ({total_req:.1f} GB <= {vram_dedicada:.1f} GB VRAM)"

    def _resolver_borrador_disponible(self, tamano_modelo_gb: float) -> Optional[Path]:
        """Localiza un modelo borrador compatible (~0.5B) para pruebas A/B con -md."""
        if self.modelo_borrador_path and self.modelo_borrador_path.is_file():
            return self.modelo_borrador_path
        dir_busqueda = self.modelo_path.parent
        if not dir_busqueda.is_dir():
            return None
        for candidato in sorted(dir_busqueda.glob("*.gguf")):
            if candidato.resolve() == self.modelo_path.resolve():
                continue
            nombre_low = candidato.name.lower()
            if any(k in nombre_low for k in ("embed", "bge", "minilm", "jina", "snowflake")):
                continue
            if any(k in nombre_low for k in ("0.5b", "0.6b", "1b", "draft")):
                try:
                    tam_cand_gb = candidato.stat().st_size / (1024**3)
                except OSError:
                    continue
                if tamano_modelo_gb <= 0.0 or tam_cand_gb < (tamano_modelo_gb * 0.45):
                    return candidato
        return None

    def evaluar_ab_flags_avanzados(
        self,
        hw: Any,
        sesion_id: str,
        n_gpu_layers: int,
        threads: int,
        batch_size: int,
        ubatch_size: int,
        kv_cache_tipo: str,
        kv_cache_tipo_v: str,
        flash_attn: bool,
        poll: Optional[int],
        spec_type: Optional[str],
        cache_ram_mib: Optional[int],
        reasoning_mode: Optional[str],
    ) -> dict[str, Any]:
        """Sub-etapa A/B (IDEA-002): evalua --ctx-shift, --lookup-cache y -md vs baseline."""
        ctx_shift_opt = False
        lookup_cache_opt: Optional[int] = None
        draft_path_opt: Optional[Path] = None
        draft_max_opt: Optional[int] = None
        experimentos: list[dict[str, Any]] = []

        if self.es_modelo_embedding:
            return {
                "ctx_shift": False,
                "lookup_cache": None,
                "model_draft_path": None,
                "draft_max": None,
                "experimentos": experimentos,
            }

        self._notificar("Sub-etapa A/B (IDEA-002): --ctx-shift, --lookup-cache y -md...", 0.89)

        def _probar_variante(etapa_ab: str, **kwargs_ab: Any) -> ResultadoIntentoConfig:
            return self.probar_configuracion(
                etapa=etapa_ab,
                n_gpu_layers=n_gpu_layers,
                threads=threads,
                batch_size=batch_size,
                ubatch_size=ubatch_size,
                kv_cache_tipo=kv_cache_tipo,
                kv_cache_tipo_v=kv_cache_tipo_v,
                flash_attn=flash_attn,
                ctx_size=2048,
                sesion_id=sesion_id,
                progreso_etapa=0.89,
                poll=poll,
                spec_type=spec_type,
                cache_ram_mib=cache_ram_mib,
                reasoning_mode=reasoning_mode,
                **kwargs_ab,
            )

        if getattr(self.capacidades, "soporta_ctx_shift", False) and not self._presupuesto_agotado():
            r_cs = _probar_variante("etapa_5b_ab_ctx_shift", ctx_shift=True)
            gana_cs = r_cs.estado == "ok" and r_cs.score > 0 and self.mejor_resultado is r_cs
            if gana_cs:
                ctx_shift_opt = True
            experimentos.append({"flag": "--ctx-shift", "estado": r_cs.estado, "score": r_cs.score, "adoptado": gana_cs})

        if getattr(self.capacidades, "soporta_lookup_cache", False) and not self._presupuesto_agotado():
            r_lc = _probar_variante("etapa_5b_ab_lookup_cache", ctx_shift=ctx_shift_opt, lookup_cache=256)
            gana_lc = r_lc.estado == "ok" and r_lc.score > 0 and self.mejor_resultado is r_lc
            if gana_lc:
                lookup_cache_opt = 256
            experimentos.append({"flag": "--lookup-cache", "estado": r_lc.estado, "score": r_lc.score, "adoptado": gana_lc})

        if not self._presupuesto_agotado():
            try:
                tam_mod_gb = self.modelo_path.stat().st_size / (1024**3) if self.modelo_path.exists() else 0.0
            except OSError:
                tam_mod_gb = 0.0
            borrador = self._resolver_borrador_disponible(tam_mod_gb)
            if borrador is not None:
                try:
                    tam_draft_gb = borrador.stat().st_size / (1024**3)
                except OSError:
                    tam_draft_gb = 0.5
                viable, motivo_md = self.evaluar_viabilidad_borrador(hw, tam_mod_gb, tam_draft_gb)
                if viable:
                    r_md = _probar_variante(
                        "etapa_5b_ab_draft",
                        ctx_shift=ctx_shift_opt,
                        lookup_cache=lookup_cache_opt,
                        model_draft_path=borrador,
                        draft_max=8,
                    )
                    gana_md = r_md.estado == "ok" and r_md.score > 0 and self.mejor_resultado is r_md
                    if gana_md:
                        draft_path_opt = borrador
                        draft_max_opt = 8
                    experimentos.append({"flag": "-md", "estado": r_md.estado, "score": r_md.score, "adoptado": gana_md, "motivo": motivo_md})
                else:
                    experimentos.append({"flag": "-md", "estado": "omitido", "score": 0.0, "adoptado": False, "motivo": motivo_md})

        return {
            "ctx_shift": ctx_shift_opt,
            "lookup_cache": lookup_cache_opt,
            "model_draft_path": str(draft_path_opt) if draft_path_opt else None,
            "draft_max": draft_max_opt,
            "experimentos": experimentos,
        }

    def probar_configuracion(
        self,
        etapa: str,
        n_gpu_layers: int,
        threads: int,
        batch_size: int,
        ubatch_size: int,
        kv_cache_tipo: str,
        flash_attn: bool,
        ctx_size: int,
        sesion_id: str,
        progreso_etapa: float = 0.0,
        kv_cache_tipo_v: Optional[str] = None,
        spec_type: Optional[str] = None,
        poll: Optional[int] = None,
        load_mode: Optional[str] = None,
        no_kv_offload: bool = False,
        repack: bool = True,
        cache_ram_mib: Optional[int] = None,
        reasoning_mode: Optional[str] = None,
        ctx_shift: bool = False,
        lookup_cache: Optional[int] = None,
        model_draft_path: Optional[Path] = None,
        draft_max: Optional[int] = None,
    ) -> ResultadoIntentoConfig:
        """Valida compatibilidad, comprueba memoización/reanudación y ejecuta el intento."""
        kv_v_efectivo = kv_cache_tipo_v or kv_cache_tipo
        if spec_type is not None:
            spec_type_intento: Optional[str] = spec_type
        elif (
            not self.es_modelo_embedding
            and self.capacidades.soporta_spec_ngram
            and self.perfil_barrido.objetivo_scoring in ("coder_ast", "agente_contexto_largo", "equilibrado")
        ):
            vars_disp = getattr(self.capacidades, "variantes_spec_ngram", []) or []
            spec_type_intento = "ngram-simple" if "ngram-simple" in vars_disp else "ngram-mod"
        else:
            spec_type_intento = None

        args_dict = {
            "n_gpu_layers": n_gpu_layers,
            "threads": threads,
            "batch_size": batch_size,
            "ubatch_size": ubatch_size,
            "kv_cache_tipo": kv_cache_tipo,
            "kv_cache_tipo_v": kv_v_efectivo,
            "flash_attn": flash_attn,
            "ctx_size": ctx_size,
            "spec_type": spec_type_intento,
            "poll": poll,
            "load_mode": load_mode,
            "no_kv_offload": bool(no_kv_offload),
            "repack": bool(repack),
            "cache_ram_mib": cache_ram_mib,
            "reasoning_mode": reasoning_mode,
            "ctx_shift": bool(ctx_shift),
            "lookup_cache": lookup_cache,
            "model_draft_path": str(model_draft_path) if model_draft_path else None,
            "draft_max": draft_max,
        }
        hash_cfg = self._crear_hash_config(args_dict)

        if hash_cfg in self.memo_configs:
            return self.memo_configs[hash_cfg]

        MonitorTelemetriaHardware.comprobar_y_aplicar_proteccion_termica(
            callback_aviso=lambda msg: self._notificar(msg, progreso_etapa)
        )
        telemetria_str = MonitorTelemetriaHardware.formatear_linea_telemetria()

        fase_num = 6
        et_low = str(etapa or "").lower()
        if any(k in et_low for k in ("etapa_0", "baseline", "hw", "threads")):
            fase_num = 1
        elif "etapa_1" in et_low or "ngl" in et_low:
            fase_num = 2
        elif "etapa_4" in et_low or "kv" in et_low:
            fase_num = 3
        elif "etapa_3" in et_low or "batch" in et_low or "poll" in et_low:
            fase_num = 4
        elif "etapa_6" in et_low or "ctx" in et_low:
            fase_num = 5
        self._notificar(
            formatear_mensaje_fase(
                fase_num,
                f"Probando {etapa}: ngl={n_gpu_layers}, hilos={threads}, batch={batch_size}/{ubatch_size}, "
                f"kv={kv_cache_tipo}/{kv_v_efectivo}, fa={flash_attn}, ctx={ctx_size}",
            ),
            progreso_etapa,
        )

        # Validar compatibilidad previa
        valido, motivo_err = DescubridorCapacidades.validar_compatibilidad_config(args_dict, self.capacidades)
        if not valido:
            res_invalido = ResultadoIntentoConfig(
                hash_config=hash_cfg,
                etapa=etapa,
                args=args_dict,
                estado="flag_invalido",
                error_resumen=motivo_err,
            )
            self._guardar_config_en_bd(sesion_id, res_invalido)
            self.memo_configs[hash_cfg] = res_invalido
            self._notificar(f"   [INCOMPATIBLE]: {motivo_err}", progreso_etapa)
            return res_invalido

        # Calcular si el modelo supera la apertura GTT de la GPU (ej. 17.7 GB > 15.8 GB GTT en Windows)
        tamano_modelo_gb = 0.0
        try:
            if self.modelo_path.exists():
                tamano_modelo_gb = self.modelo_path.stat().st_size / (1024**3)
        except OSError:
            tamano_modelo_gb = 0.0
        hw_info = obtener_informacion_hardware()
        excede_ram = tamano_modelo_gb > 0 and tamano_modelo_gb >= (hw_info.ram_total_gb * 0.85)
        excede_gtt = tamano_modelo_gb > 0 and tamano_modelo_gb >= (hw_info.gtt_disponible_gb * 0.90)
        extra_args_intento: list[str] = []
        if excede_gtt and not excede_ram:
            # Evitar que Vulkan reserve el modelo entero de >16 GB en memoria host-pinned WDDM o desborde KV
            extra_args_intento = self._obtener_extra_args_gtt()
        elif excede_ram:
            # Si el modelo supera la RAM fisica, NO desactivar mmap (-lm none) y desactivar CPU_REPACK
            if self.capacidades.tiene_flag("-nkvo"):
                extra_args_intento.append("-nkvo")
            elif self.capacidades.tiene_flag("--no-kv-offload"):
                extra_args_intento.append("--no-kv-offload")
            if self.capacidades.tiene_flag("--no-repack"):
                extra_args_intento.append("--no-repack")
            elif self.capacidades.tiene_flag("-nr"):
                extra_args_intento.append("-nr")
        if getattr(self, "_forzar_no_repack", False) or not repack:
            if self.capacidades.tiene_flag("--no-repack") and "--no-repack" not in extra_args_intento:
                extra_args_intento.append("--no-repack")
            elif self.capacidades.tiene_flag("-nr") and "-nr" not in extra_args_intento:
                extra_args_intento.append("-nr")
        if no_kv_offload:
            if self.capacidades.tiene_flag("-nkvo") and "-nkvo" not in extra_args_intento:
                extra_args_intento.append("-nkvo")
            elif self.capacidades.tiene_flag("--no-kv-offload") and "--no-kv-offload" not in extra_args_intento:
                extra_args_intento.append("--no-kv-offload")

        estrategia_moe = self.evaluar_estrategia_moe(hw_info, tamano_modelo_gb)
        usar_cpu_moe = bool(estrategia_moe["usar_moe_offload"] and n_gpu_layers > 0)
        moe_cache_intento = estrategia_moe["moe_cache_mib"] if usar_cpu_moe else None

        cfg_server = LlamaServerConfig(
            modelo_path=self.modelo_path,
            binario_path=Path(self.capacidades.ruta_binario),
            host="127.0.0.1",
            n_gpu_layers=n_gpu_layers,
            ctx_size=ctx_size,
            batch_size=batch_size,
            threads=threads,
            parallel=1,
            kv_cache_type=kv_cache_tipo,
            kv_cache_type_v=kv_v_efectivo,
            embedding=self.es_modelo_embedding,
            ubatch_size=ubatch_size if self.capacidades.soporta_ubatch else None,
            flash_attn=flash_attn if self.capacidades.soporta_flash_attn else False,
            spec_type=spec_type_intento,
            poll=poll,
            load_mode=load_mode if self.capacidades.soporta_load_mode else None,
            cache_ram_mib=cache_ram_mib,
            reasoning_mode=reasoning_mode,
            ctx_shift=bool(ctx_shift),
            lookup_cache=lookup_cache,
            model_draft_path=Path(model_draft_path) if model_draft_path else None,
            draft_max=draft_max,
            cpu_moe=usar_cpu_moe,
            moe_cache_mib=moe_cache_intento,
            moe_cache_fit=usar_cpu_moe,
            log_verbosity=4,
            extra_args=extra_args_intento,
        )

        deadline_ts = (
            (self.tiempo_inicio + self.perfil_barrido.presupuesto_minutos * 60.0)
            if (self.tiempo_inicio > 0 and self.perfil_barrido.presupuesto_minutos > 0)
            else None
        )

        def _bateria(cliente) -> list[dict[str, Any]]:
            bat = BateriaEstresLlama(
                cliente,
                self.perfil_bateria,
                cliente_embedding=cliente,
                deadline_ts=deadline_ts,
            )
            return bat.ejecutar_bateria_completa(ctx_size=ctx_size)

        res = self.ejecutor.ejecutar_intento(
            config=cfg_server,
            hash_config=hash_cfg,
            etapa=etapa,
            funcion_bateria=_bateria,
        )

        # Si el modelo supera la GTT de Windows y falló en ngl=0 por host-pinning de Vulkan, reintentar desactivando dispositivo Vulkan
        if excede_gtt and n_gpu_layers == 0 and res.estado in ("crash", "oom"):
            if excede_ram:
                args_cpu = list(extra_args_intento)
                if self.capacidades.tiene_flag("--device"):
                    args_cpu.extend(["--device", "none"])
                elif self.capacidades.tiene_flag("-dev"):
                    args_cpu.extend(["-dev", "none"])
                cfg_server.extra_args = args_cpu
            else:
                cfg_server.extra_args = self._obtener_extra_args_cpu_puro()
            res = self.ejecutor.ejecutar_intento(
                config=cfg_server,
                hash_config=hash_cfg,
                etapa=etapa,
                funcion_bateria=_bateria,
            )

        if res.estado == "ok":
            if isinstance(res.args, dict) and getattr(cfg_server, "extra_args", None):
                res.args["extra_args"] = list(cfg_server.extra_args)
            score = EvaluadorScoring.calcular_score(
                res.ejecuciones_crudo,
                res.metricas_memoria.ram_pico_mb + res.metricas_memoria.vram_pico_mb,
                ctx_size,
                self.perfil_barrido.objetivo_scoring,
            )
            res.score = score
            metricas = EvaluadorScoring.extraer_metricas_resumen(res.ejecuciones_crudo)
            tg = metricas["tg_stats"]["mediana"]
            pp = metricas["pp_stats"]["mediana"]
            ttft = metricas["ttft_stats"]["mediana"]
            emb_st = metricas.get("embedding_stats")
            if self.es_modelo_embedding and emb_st:
                emb_s = emb_st.get("embeddings_por_s", 0.0)
                lat_e = emb_st.get("latencia_media_ms", ttft)
                dim_e = emb_st.get("dimensiones_vector", 0)
                self._notificar(
                    f"   [OK] Vectorización: {emb_s:5.1f} emb/s | Latencia: {lat_e:4.1f} ms | Dim: {dim_e} | Score: {score:5.2f} [Cooperativo CPU: ngl=0] | {telemetria_str}",
                    progreso_etapa,
                )
            else:
                self._notificar(
                    f"   [OK] TG: {tg:4.1f} tok/s | PP: {pp:4.1f} tok/s | TTFT: {ttft:4.0f} ms | Score: {score:5.2f} | {telemetria_str}",
                    progreso_etapa,
                )
            if self.mejor_resultado is None or score >= self.mejor_score_global:
                self.mejor_score_global = score
                self.mejor_resultado = res
                try:
                    hw_now = obtener_informacion_hardware()
                    opt_provisional = ConfiguracionOptimaRegistro(
                        modelo_id=self.modelo_id,
                        hash_hardware=hw_now.hash_hardware,
                        n_gpu_layers=res.args.get("n_gpu_layers", 0),
                        ctx_size=res.args.get("ctx_size", ctx_size),
                        batch_size=res.args.get("batch_size", 512),
                        kv_cache_tipo=res.args.get("kv_cache_type") or res.args.get("kv_cache_tipo") or "f16",
                        tok_s_medido=round(tg or 0.0, 2),
                        gtt_pico_mb=res.metricas_memoria.gtt_pico_mb,
                        fecha_afinamiento=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        motivo_descarte_o_nota=f"Mejor parcial ({res.etapa}, Score: {score:.2f})",
                        es_recomendada=True,
                        threads=res.args.get("threads", 4),
                        ubatch_size=res.args.get("ubatch_size", 512),
                        flash_attn=1 if res.args.get("flash_attn") else 0,
                        precision_pct=metricas.get("precision_pct"),
                    )
                    self.cache.guardar_configuracion_optima(opt_provisional)
                except Exception as _exc_ign:
                    _log_exc.debug("Excepcion controlada en tuning/buscador.py: %s", _exc_ign)
        else:
            self._notificar(f"   [{res.estado.upper()}]: {res.error_resumen or 'Fallo durante el intento'}", progreso_etapa)

        self._guardar_config_en_bd(sesion_id, res)
        self.memo_configs[hash_cfg] = res
        return res

    def _guardar_config_en_bd(self, sesion_id: str, res: ResultadoIntentoConfig) -> None:
        """Persiste el resultado del intento y sus repeticiones en SQLite."""
        _claves_detalles = (
            "comparativa",
            "puerta_calidad_ok",
            "ratio_think",
            "think_tokens_est",
            "think_sin_cerrar",
            "cache_hit_ratio",
            "tokens_cache_kv",
            "tiempo_hasta_acierto_ms",
            "criterios_precision",
            "embeddings_por_s",
            "dimensiones_vector",
        )
        try:
            metricas_cfg = EvaluadorScoring.extraer_metricas_resumen(res.ejecuciones_crudo)
            precision_cfg = float(metricas_cfg.get("precision_pct", 100.0) or 100.0)
            with self.cache.sesion() as conn:
                config_id = f"{sesion_id[:8]}_{res.hash_config[:12]}"
                conn.execute(
                    """
                    INSERT INTO bench_configs (
                        id, sesion_id, hash_config, args_json, etapa, estado,
                        error_resumen, mem_modelo_mb, mem_kv_mb, mem_compute_mb,
                        ram_pico_mb, vram_pico_mb, gtt_pico_mb, score, precision_pct
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        estado = excluded.estado,
                        error_resumen = excluded.error_resumen,
                        score = excluded.score,
                        precision_pct = excluded.precision_pct;
                    """,
                    (
                        config_id,
                        sesion_id,
                        res.hash_config,
                        json.dumps(res.args, default=str),
                        res.etapa,
                        res.estado,
                        res.error_resumen,
                        res.metricas_memoria.mem_modelo_mb,
                        res.metricas_memoria.mem_kv_mb,
                        res.metricas_memoria.mem_compute_mb,
                        res.metricas_memoria.ram_pico_mb,
                        res.metricas_memoria.vram_pico_mb,
                        res.metricas_memoria.gtt_pico_mb,
                        res.score,
                        precision_cfg,
                    ),
                )

                for ejec in res.ejecuciones_crudo:
                    detalles = {k: ejec[k] for k in _claves_detalles if k in ejec and ejec[k] is not None}
                    detalles_str = json.dumps(detalles, ensure_ascii=False, default=str) if detalles else None
                    conn.execute(
                        """
                        INSERT INTO bench_ejecuciones (
                            config_id, escenario, rep, es_calentamiento, prompt_n,
                            predicted_n, pp_tok_s, tg_tok_s, ttft_ms, latencia_total_ms,
                            exito, calidad_pct, detalles_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            config_id,
                            ejec.get("escenario", "general"),
                            ejec.get("rep", 1),
                            1 if ejec.get("es_calentamiento") else 0,
                            ejec.get("prompt_n", 0),
                            ejec.get("predicted_n", 0),
                            ejec.get("pp_tok_s", 0.0),
                            ejec.get("tg_tok_s", 0.0),
                            ejec.get("ttft_ms", 0.0),
                            ejec.get("latencia_total_ms", 0.0),
                            ejec.get("exito", 1),
                            ejec.get("calidad_pct", 100.0),
                            detalles_str,
                        ),
                    )
        except Exception as e:
            logger.error(f"Fallo al registrar config en BD SQLite: {e}", exc_info=True)

    def _ejecutar_llama_bench_json(self, args_extra: list[str], timeout_s: int = 120) -> list[dict[str, Any]]:
        """Ejecuta llama-bench.exe con salida JSON y devuelve las filas parseadas."""
        ruta_bench = getattr(self.capacidades, "ruta_llama_bench", None)
        if not ruta_bench or not Path(ruta_bench).exists():
            return []
        cmd = [
            str(ruta_bench),
            "-m",
            str(self.modelo_path),
            "-p",
            "64",
            "-n",
            "24",
            "-r",
            "1",
            "-o",
            "json",
            *args_extra,
        ]
        from guarida_manager.engine.server import construir_entorno_binario_llama

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self._timeout_acotado_presupuesto(timeout_s),
                check=False,
                env=construir_entorno_binario_llama(cmd[0]),
            )
            salida = proc.stdout or ""
            ini = salida.find("[")
            fin = salida.rfind("]")
            if ini != -1 and fin > ini:
                data = json.loads(salida[ini : fin + 1])
                if isinstance(data, list):
                    return [d for d in data if isinstance(d, dict)]
        except Exception as exc:
            logger.debug(f"Fallo ejecutando llama-bench pre-filtro: {exc}")
        return []

    def _pre_filtrar_con_llama_bench(
        self,
        hw: Any,
        hilos_def: int,
    ) -> Optional[list[dict[str, Any]]]:
        """Pre-filtra rapidamente ngl, threads, batch, kv_cache y flash_attn con llama-bench (incluyendo -embd 1)."""
        if (
            not getattr(self.capacidades, "soporta_llama_bench", False)
            or not getattr(self.capacidades, "ruta_llama_bench", None)
            or not self.modelo_path.exists()
        ):
            return None

        if self.es_modelo_embedding:
            max_coop = max(2, (int(getattr(hw, "nucleos_fisicos", 4) or 4)) // 2)
            hilos_emb = sorted({1, 2, max_coop})
            self._notificar(
                f"Pre-filtro nativo llama-bench (-embd 1): evaluando hilos {hilos_emb} y batch 512/1024/2048...",
                0.18,
            )
            filas_emb = self._ejecutar_llama_bench_json(
                [
                    "-embd",
                    "1",
                    "-n",
                    "0",
                    "-ngl",
                    "0",
                    "-t",
                    ",".join(str(x) for x in hilos_emb),
                    "-b",
                    "512,1024,2048",
                    "-ub",
                    "512",
                ],
                timeout_s=120,
            )
            if not filas_emb:
                return None
            cands_emb: list[dict[str, Any]] = []
            for f in filas_emb:
                pp_ts = float(f.get("avg_ts", 0.0) or 0.0)
                if pp_ts <= 0:
                    continue
                cands_emb.append({
                    "ngl": 0,
                    "threads": int(f.get("n_threads", hilos_def)),
                    "batch": int(f.get("n_batch", 512)),
                    "kv": "f16",
                    "flash_attn": False,
                    "pp_ts": pp_ts,
                    "tg_ts": 0.0,
                    "score_bench": pp_ts,
                })
            if not cands_emb:
                return None
            cands_emb.sort(key=lambda x: x["score_bench"], reverse=True)
            return cands_emb[:2]

        tamano_gb = 0.0
        try:
            tamano_gb = self.modelo_path.stat().st_size / (1024**3)
        except OSError:
            pass

        poda = self.podar_espacio_por_hardware(hw, tamano_gb)
        ngl_lista = list(poda["ngl_lista"])

        self._notificar(f"Pre-filtro nativo llama-bench: evaluando capas GPU {ngl_lista}...", 0.14)
        filas_ngl = self._ejecutar_llama_bench_json(
            ["-ngl", ",".join(str(x) for x in ngl_lista), "-t", str(hilos_def), "-b", "512"],
            timeout_s=150,
        )
        if not filas_ngl:
            return None

        def _puntuar_grupos(filas: list[dict[str, Any]]) -> list[dict[str, Any]]:
            grupos: dict[tuple[Any, ...], dict[str, Any]] = {}
            for f in filas:
                clave = (
                    int(f.get("n_gpu_layers", 0)),
                    int(f.get("n_threads", hilos_def)),
                    int(f.get("n_batch", 512)),
                    str(f.get("type_k", "f16")),
                    bool(int(f.get("flash_attn", 0)) > 0),
                )
                reg = grupos.setdefault(
                    clave,
                    {
                        "ngl": clave[0],
                        "threads": clave[1],
                        "batch": clave[2],
                        "kv": clave[3],
                        "flash_attn": clave[4],
                        "pp_ts": 0.0,
                        "tg_ts": 0.0,
                    },
                )
                if int(f.get("n_prompt", 0) or 0) > 0:
                    reg["pp_ts"] = float(f.get("avg_ts", 0.0) or 0.0)
                if int(f.get("n_gen", 0) or 0) > 0:
                    reg["tg_ts"] = float(f.get("avg_ts", 0.0) or 0.0)
            lista = [g for g in grupos.values() if g["tg_ts"] > 0]
            for g in lista:
                g["score_bench"] = (0.75 * g["tg_ts"]) + (0.25 * min(g["pp_ts"], 400.0) / 10.0)
            lista.sort(key=lambda x: x["score_bench"], reverse=True)
            return lista

        ranking_ngl = _puntuar_grupos(filas_ngl)
        if not ranking_ngl:
            return None

        best_ngl = ranking_ngl[0]["ngl"]
        hilos_cand = [hilos_def]
        soporta_fa = bool(getattr(self.capacidades, "soporta_flash_attn", False))
        kv_cand = ["f16", "q8_0"] if soporta_fa else ["f16"]
        fa_cand = ["0", "1"] if soporta_fa else ["0"]
        self._notificar(
            f"Pre-filtro llama-bench: afinando hilos/batch/FA/KV en ngl={best_ngl}...",
            0.28,
        )
        args_det = [
            "-ngl",
            str(best_ngl),
            "-t",
            ",".join(str(x) for x in hilos_cand),
            "-b",
            str(poda["batches_bench"]),
            "-ctk",
            ",".join(kv_cand),
        ]
        if soporta_fa:
            args_det.extend(["-fa", ",".join(fa_cand)])
        filas_det = self._ejecutar_llama_bench_json(args_det, timeout_s=180)
        ranking_det = _puntuar_grupos(filas_det) if filas_det else ranking_ngl
        candidatos = ranking_det[:2]
        if ranking_ngl[0]["ngl"] != candidatos[0]["ngl"]:
            candidatos.append(ranking_ngl[0])
        elif len(ranking_ngl) > 1 and all(c["ngl"] != ranking_ngl[1]["ngl"] for c in candidatos):
            candidatos.append(ranking_ngl[1])
        return candidatos

    def ejecutar_barrido_completo(self) -> Optional[ResultadoIntentoConfig]:
        """Ejecuta las etapas ordenadas: baseline -> ngl -> threads -> batch/ubatch -> flash-attn/kv -> ctx -> refinado top-K."""
        self.tiempo_inicio = time.time()
        hw = obtener_informacion_hardware()
        sha_modelo = hashlib.sha256(self.modelo_path.name.encode("utf-8")).hexdigest()
        sesion_id = hashlib.sha256(
            f"{self.modelo_id}_{hw.hash_hardware}_{self.capacidades.sha256_binario}_{time.time()}".encode("utf-8")
        ).hexdigest()[:16]
        self.ultima_sesion_id = sesion_id

        # Registrar modelo local si aún no existe en tabla modelos (p. ej. ruta directa .gguf) y sesión en BD
        with self.cache.sesion() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado)
                VALUES (?, ?, ?, ?, ?);
                """,
                (self.modelo_id, "local", self.modelo_path.name, str(self.modelo_path), "disponible"),
            )
            conn.execute(
                """
                INSERT INTO bench_sesiones (
                    id, modelo_id, sha256_modelo, hash_hardware, sha256_binario,
                    version_build, hash_perfil_barrido, hash_perfil_bateria,
                    objetivo, estado, inicio
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    sesion_id,
                    self.modelo_id,
                    sha_modelo,
                    hw.hash_hardware,
                    self.capacidades.sha256_binario,
                    self.capacidades.version_build,
                    self.perfil_barrido.hash_sha256,
                    self.perfil_bateria.hash_sha256,
                    self.perfil_barrido.objetivo_scoring,
                    "en_curso",
                    datetime.datetime.now(datetime.timezone.utc).isoformat(),
                ),
            )

        from guarida_manager.engine.server import GestorLlamaServer

        GestorLlamaServer.terminar_procesos_huerfanos("llama-server")
        self._notificar(formatear_mensaje_fase(1, "Iniciando afinamiento progresivo en dos niveles..."), 0.05)

        # NIVEL 1: Poda previa por hardware + techo nativo GGUF (n_ctx_train) + Perfil permanente HW/Motor
        tamano_inicio_gb = 0.0
        n_ctx_train_gguf: int | None = None
        try:
            if self.modelo_path.exists():
                tamano_inicio_gb = self.modelo_path.stat().st_size / (1024**3)
                from guarida_manager.motores.clasificador_gguf import inspeccionar_cabecera_gguf

                cab_gguf = inspeccionar_cabecera_gguf(self.modelo_path)
                if cab_gguf.get("ok") and isinstance(cab_gguf.get("context_length"), int) and cab_gguf["context_length"] > 0:
                    n_ctx_train_gguf = int(cab_gguf["context_length"])
        except OSError:
            tamano_inicio_gb = 0.0
        poda_hw = self.podar_espacio_por_hardware(hw, tamano_inicio_gb)
        ctx_escs_eff = list(poda_hw["ctx_escalones"])
        if n_ctx_train_gguf is not None:
            ctx_filtrados = [c for c in ctx_escs_eff if int(c) <= n_ctx_train_gguf]
            ctx_escs_eff = ctx_filtrados or [min(2048, n_ctx_train_gguf)]
            poda_hw["ctx_escalones"] = ctx_escs_eff
        self.perfil_barrido.ctx_escalones = ctx_escs_eff
        self.perfil_barrido.batch_sizes = list(poda_hw["batch_sizes"])
        self.perfil_barrido.ubatch_sizes = list(poda_hw["ubatch_sizes"])
        self.ruta_barrido_usada = "pendiente"
        if poda_hw["equipo_modesto"]:
            self._notificar(
                formatear_mensaje_fase(
                    1,
                    f"Poda por hardware modesto: ctx={self.perfil_barrido.ctx_escalones}, "
                    f"batch={self.perfil_barrido.batch_sizes}, ngl={poda_hw['ngl_lista']}",
                ),
                0.07,
            )

        tiene_bench = bool(
            getattr(self.capacidades, "soporta_llama_bench", False)
            and getattr(self.capacidades, "ruta_llama_bench", None)
            and self.modelo_path.exists()
            and getattr(self.perfil_barrido, "usar_llama_bench_si_disponible", True)
        )
        perfil_hw = calibrar_perfil_hardware_llama(
            hw=hw,
            capacidades=self.capacidades,
            gestor_cache=self.cache,
            ejecutar_bench=(self._ejecutar_llama_bench_json if (tiene_bench and not self.es_modelo_embedding) else None),
            notificar=self._notificar,
            presupuesto_agotado=self._presupuesto_agotado,
            equipo_modesto=bool(poda_hw["equipo_modesto"]),
        )
        hilos_def = max(1, int(perfil_hw.threads_optimos))
        if self.es_modelo_embedding:
            self._notificar(
                formatear_mensaje_fase(
                    1,
                    "Modo Cooperativo AST activado: ngl=0 fijo (100% GPU reservada al modelo Coder) y poda de hilos CPU.",
                ),
                0.08,
            )
            hilos_def = max(1, (hw.nucleos_fisicos or 4) // 2)

        candidatos_bench = (
            explorar_modelo_progresivo_bench(
                hw=hw,
                capacidades=self.capacidades,
                perfil_hw=perfil_hw,
                perfil_barrido=self.perfil_barrido,
                poda_hw=poda_hw,
                tamano_gb=tamano_inicio_gb,
                es_embedding=self.es_modelo_embedding,
                ejecutar_bench=self._ejecutar_llama_bench_json,
                evaluar_fa_kv_fn=self.evaluar_estrategia_fa_kv,
                notificar=self._notificar,
                presupuesto_agotado=self._presupuesto_agotado,
            )
            if tiene_bench
            else None
        )
        if candidatos_bench:
            self._notificar(
                formatear_mensaje_fase(
                    6,
                    f"Validando Top-{len(candidatos_bench)} candidatos deduplicados en llama-server real...",
                ),
                0.72,
            )
            for idx_c, cand in enumerate(candidatos_bench):
                if self._presupuesto_agotado():
                    break
                kv_c = str(cand["kv"])
                kv_v_c = str(cand.get("kv_v") or kv_c)
                fa_c = bool(cand["flash_attn"]) or (
                    (kv_c != "f16" or kv_v_c != "f16")
                    and getattr(self.capacidades, "soporta_flash_attn", False)
                )
                ctx_c = int(cand.get("ctx_size") or 2048)
                res_val = self.probar_configuracion(
                    etapa=f"etapa_bench_top_{idx_c + 1}",
                    n_gpu_layers=int(cand["ngl"]),
                    threads=int(cand["threads"]),
                    batch_size=int(cand["batch"]),
                    ubatch_size=int(cand.get("ubatch") or min(512, int(cand["batch"]))),
                    kv_cache_tipo=kv_c,
                    kv_cache_tipo_v=kv_v_c,
                    flash_attn=fa_c,
                    ctx_size=ctx_c,
                    sesion_id=sesion_id,
                    progreso_etapa=0.75 + (idx_c * 0.06),
                    spec_type="none",
                    poll=cand.get("poll"),
                    load_mode=cand.get("load_mode"),
                    no_kv_offload=bool(cand.get("no_kv_offload", False)),
                    repack=bool(cand.get("repack", True)),
                )
                if res_val.estado != "ok" and ctx_c > 2048 and not self._presupuesto_agotado():
                    # Respaldo seguro si el contexto alto falló en validación real de servidor
                    self.probar_configuracion(
                        etapa=f"etapa_bench_top_{idx_c + 1}_ctx2048",
                        n_gpu_layers=int(cand["ngl"]),
                        threads=int(cand["threads"]),
                        batch_size=int(cand["batch"]),
                        ubatch_size=int(cand.get("ubatch") or min(512, int(cand["batch"]))),
                        kv_cache_tipo=kv_c,
                        kv_cache_tipo_v=kv_v_c,
                        flash_attn=fa_c,
                        ctx_size=2048,
                        sesion_id=sesion_id,
                        progreso_etapa=0.79 + (idx_c * 0.04),
                        spec_type="none",
                        poll=cand.get("poll"),
                        load_mode=cand.get("load_mode"),
                        no_kv_offload=bool(cand.get("no_kv_offload", False)),
                        repack=bool(cand.get("repack", True)),
                    )

            gan_b = self.mejor_resultado
            args_g = gan_b.args if (gan_b and gan_b.estado == "ok") else {}
            ngl_opt = int(args_g.get("n_gpu_layers", candidatos_bench[0]["ngl"]))
            hilos_opt = int(args_g.get("threads", candidatos_bench[0]["threads"]))
            b_opt = int(args_g.get("batch_size", candidatos_bench[0]["batch"]))
            ub_opt = int(args_g.get("ubatch_size", min(512, b_opt)))
            kv_opt = str(
                args_g.get("kv_cache_type")
                or args_g.get("kv_cache_tipo")
                or candidatos_bench[0]["kv"]
            )
            kv_v_opt = str(
                args_g.get("kv_cache_type_v")
                or args_g.get("kv_cache_tipo_v")
                or candidatos_bench[0].get("kv_v")
                or kv_opt
            )
            fa_opt = bool(args_g.get("flash_attn", candidatos_bench[0]["flash_attn"]))
            ctx_opt_val = int(args_g.get("ctx_size", candidatos_bench[0].get("ctx_size", 2048)))
            poll_g = args_g.get("poll", perfil_hw.poll_optimo)
            lm_g = args_g.get("load_mode", perfil_hw.load_mode_optimo)
            nkvo_g = bool(args_g.get("no_kv_offload", candidatos_bench[0].get("no_kv_offload", False)))
            repack_g = bool(args_g.get("repack", perfil_hw.repack_optimo))

            # Flags runtime exclusivos de llama-server sobre el ctx_opt YA elegido (nunca se pierde spec)
            spec_gan = "none"
            if not self.es_modelo_embedding and self.capacidades.soporta_spec_ngram and not self._presupuesto_agotado():
                vars_bin = getattr(self.capacidades, "variantes_spec_ngram", []) or []
                sp_cand = "ngram-simple" if "ngram-simple" in vars_bin else (vars_bin[0] if vars_bin else "ngram-simple")
                r_sp = self.probar_configuracion(
                    etapa="etapa_bench_spec",
                    n_gpu_layers=ngl_opt,
                    threads=hilos_opt,
                    batch_size=b_opt,
                    ubatch_size=ub_opt,
                    kv_cache_tipo=kv_opt,
                    kv_cache_tipo_v=kv_v_opt,
                    flash_attn=fa_opt,
                    ctx_size=ctx_opt_val,
                    sesion_id=sesion_id,
                    progreso_etapa=0.88,
                    spec_type=sp_cand,
                    poll=poll_g,
                    load_mode=lm_g,
                    no_kv_offload=nkvo_g,
                    repack=repack_g,
                )
                if r_sp.estado == "ok" and self.mejor_resultado is r_sp:
                    spec_gan = sp_cand

            # Modo --reasoning off en modelos híbridos (Qwen3/DeepSeek-R1) también en fast-path
            if (
                not self.es_modelo_embedding
                and getattr(self.perfil_barrido, "probar_reasoning_off", True)
                and self.capacidades.soporta_reasoning
                and es_modelo_razonamiento_hibrido(f"{self.modelo_id} {self.modelo_path.name}")
                and not self._presupuesto_agotado()
            ):
                self.probar_configuracion(
                    etapa="etapa_5_reasoning",
                    n_gpu_layers=ngl_opt,
                    threads=hilos_opt,
                    batch_size=b_opt,
                    ubatch_size=ub_opt,
                    kv_cache_tipo=kv_opt,
                    kv_cache_tipo_v=kv_v_opt,
                    flash_attn=fa_opt,
                    ctx_size=ctx_opt_val,
                    sesion_id=sesion_id,
                    progreso_etapa=0.93,
                    spec_type=spec_gan,
                    poll=poll_g,
                    load_mode=lm_g,
                    no_kv_offload=nkvo_g,
                    repack=repack_g,
                    reasoning_mode="off",
                )

            with self.cache.sesion() as conn:
                conn.execute(
                    "UPDATE bench_sesiones SET estado = 'completada', fin = ? WHERE id = ?;",
                    (datetime.datetime.now(datetime.timezone.utc).isoformat(), sesion_id),
                )
            if self.mejor_resultado and self.mejor_resultado.estado == "ok":
                args = self.mejor_resultado.args
                metricas = EvaluadorScoring.extraer_metricas_resumen(self.mejor_resultado.ejecuciones_crudo)
                tg_tok_s = float(metricas["tg_stats"]["mediana"] or 0.0)
                if tg_tok_s <= 0.0:
                    tg_alt = [
                        float(e.get("tg_tok_s") or 0.0)
                        for e in (self.mejor_resultado.ejecuciones_crudo or [])
                        if not e.get("es_calentamiento") and float(e.get("tg_tok_s") or 0.0) > 0.0
                    ]
                    tg_tok_s = (sum(tg_alt) / len(tg_alt)) if tg_alt else 0.0
                kv_gan = str(args.get("kv_cache_type") or args.get("kv_cache_tipo") or kv_opt)
                kv_v_gan = str(args.get("kv_cache_type_v") or args.get("kv_cache_tipo_v") or kv_gan)
                extra_meta = {
                    "kv_cache_type_v": kv_v_gan,
                    "spec_type": args.get("spec_type"),
                    "poll": args.get("poll"),
                    "load_mode": args.get("load_mode"),
                    "cache_ram_mib": args.get("cache_ram_mib"),
                    "reasoning_mode": args.get("reasoning_mode"),
                    "ctx_shift": bool(args.get("ctx_shift", False)),
                    "lookup_cache": args.get("lookup_cache"),
                    "model_draft_path": args.get("model_draft_path"),
                    "draft_max": args.get("draft_max"),
                    "cpu_moe": bool(args.get("cpu_moe", False)),
                    "n_cpu_moe": args.get("n_cpu_moe"),
                    "moe_cache_mib": args.get("moe_cache_mib"),
                    "moe_cache_cpu_share": args.get("moe_cache_cpu_share"),
                    "moe_cache_fit": bool(args.get("moe_cache_fit", False)),
                    "fit_mode": args.get("fit_mode"),
                    "extra_args": list(args.get("extra_args") or []),
                    "sesion_id": sesion_id,
                    "pre_filtrado_llama_bench": True,
                    "ruta_barrido": "llama_bench_progresivo",
                    "perfil_barrido": self.perfil_barrido.nombre,
                    "objetivo_scoring": self.perfil_barrido.objetivo_scoring,
                    "n_ctx_train_gguf": n_ctx_train_gguf,
                }
                self.ruta_barrido_usada = "llama_bench_progresivo"
                opt_reg = ConfiguracionOptimaRegistro(
                    modelo_id=self.modelo_id,
                    hash_hardware=hw.hash_hardware,
                    n_gpu_layers=args.get("n_gpu_layers", 0),
                    ctx_size=args.get("ctx_size", ctx_opt_val),
                    batch_size=args.get("batch_size", 512),
                    kv_cache_tipo=kv_gan,
                    tok_s_medido=round(tg_tok_s, 2),
                    gtt_pico_mb=self.mejor_resultado.metricas_memoria.gtt_pico_mb,
                    fecha_afinamiento=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    motivo_descarte_o_nota=f"Ganador afinamiento progresivo (llama-bench + server, Score: {self.mejor_resultado.score:.2f})",
                    es_recomendada=True,
                    threads=args.get("threads", hilos_opt),
                    ubatch_size=args.get("ubatch_size", 512),
                    flash_attn=1 if args.get("flash_attn") else 0,
                    extra_args_json=json.dumps(extra_meta, ensure_ascii=False),
                    precision_pct=metricas.get("precision_pct"),
                )
                self.cache.guardar_configuracion_optima(opt_reg)
            self._notificar(formatear_mensaje_fase(6, "Afinamiento y benchmarking completado."), 1.0)
            return self.mejor_resultado

        res_base = self.probar_configuracion(
            etapa="etapa_0_baseline",
            n_gpu_layers=0,
            threads=hilos_def,
            batch_size=512,
            ubatch_size=512,
            kv_cache_tipo="f16",
            flash_attn=False,
            ctx_size=2048,
            sesion_id=sesion_id,
            progreso_etapa=0.10,
            spec_type="none",
            poll=50 if self.capacidades.soporta_poll else None,
            cache_ram_mib=0 if self.capacidades.soporta_cache_ram else None,
        )
        self.baseline_resultado = res_base
        err_base_low = (res_base.error_resumen or "").lower()
        if (
            res_base.estado != "ok"
            and ("cpu_repack" in err_base_low or "unable to allocate" in err_base_low)
            and not getattr(self, "_forzar_no_repack", False)
            and (self.capacidades.tiene_flag("--no-repack") or self.capacidades.tiene_flag("-nr"))
        ):
            self._forzar_no_repack = True
            self.memo_configs.clear()
            self._notificar("Reintentando baseline con --no-repack para reducir uso de RAM...", 0.11)
            res_base = self.probar_configuracion(
                etapa="etapa_0_baseline",
                n_gpu_layers=0,
                threads=hilos_def,
                batch_size=512,
                ubatch_size=512,
                kv_cache_tipo="f16",
                flash_attn=False,
                ctx_size=2048,
                sesion_id=sesion_id,
                progreso_etapa=0.12,
                spec_type="none",
                poll=50 if self.capacidades.soporta_poll else None,
                cache_ram_mib=0 if self.capacidades.soporta_cache_ram else None,
            )
            self.baseline_resultado = res_base
            err_base_low = (res_base.error_resumen or "").lower()

        if res_base.estado == "ok" and self.mejor_resultado is None:
            self.mejor_resultado = res_base
        elif res_base.estado != "ok" and (
            "cargar pesos" in err_base_low
            or "no soportado" in err_base_low
            or "tokenizador" in err_base_low
            or "arquitectura" in err_base_low
            or "cpu_repack" in err_base_low
            or "unable to allocate" in err_base_low
        ):
            self.ultimo_error_resumen = res_base.error_resumen
            self._notificar(
                f"[CRITICAL] {res_base.error_resumen}. Abortando barrido.",
                1.0,
            )
            with self.cache.sesion() as conn:
                conn.execute("UPDATE bench_sesiones SET estado = 'fallida' WHERE id = ?;", (sesion_id,))
            return None

        # ETAPA 0b: Base Universal GuarIdA (referencia empírica inicial con GPU si aplica)
        if hw.tiene_aceleracion_gpu and not self.es_modelo_embedding and res_base.estado == "ok" and not self._presupuesto_agotado():
            tamano_gb_u = 0.0
            try:
                if self.modelo_path.exists():
                    tamano_gb_u = self.modelo_path.stat().st_size / (1024**3)
            except OSError:
                tamano_gb_u = 0.0
            vram_util_u = max(0.0, getattr(hw, "gtt_disponible_gb", 0.0) - 1.5)
            ngl_univ = 33 if (tamano_gb_u <= 0 or tamano_gb_u <= vram_util_u) else max(4, int(32 * (vram_util_u / max(0.1, tamano_gb_u))))
            vars_disp_u = getattr(self.capacidades, "variantes_spec_ngram", []) or []
            spec_univ = "ngram-simple" if "ngram-simple" in vars_disp_u else ("ngram-mod" if self.capacidades.soporta_spec_ngram else "none")
            poll_univ = 0 if self.capacidades.soporta_poll else None
            cram_univ = 1024 if self.capacidades.soporta_cache_ram else None
            reas_univ = (
                "off"
                if (es_modelo_razonamiento_hibrido(f"{self.modelo_id} {self.modelo_path.name}") and self.capacidades.soporta_reasoning)
                else None
            )
            self.probar_configuracion(
                etapa="etapa_0_base_universal",
                n_gpu_layers=ngl_univ,
                threads=hilos_def,
                batch_size=512,
                ubatch_size=512,
                kv_cache_tipo="f16",
                flash_attn=False,
                ctx_size=2048,
                sesion_id=sesion_id,
                progreso_etapa=0.13,
                spec_type=spec_univ,
                poll=poll_univ,
                cache_ram_mib=cram_univ,
                reasoning_mode=reas_univ,
            )

        # ETAPA 1: Búsqueda binaria de n_gpu_layers (omitida en modelos de embeddings cooperativos)
        ngl_optimo = 0
        if hw.tiene_aceleracion_gpu and not self.es_modelo_embedding and res_base.estado == "ok":
            self._notificar("Buscando capas en GPU (n_gpu_layers)...", 0.15)
            tamano_gb = 0.0
            try:
                if self.modelo_path.exists():
                    tamano_gb = self.modelo_path.stat().st_size / (1024**3)
            except OSError:
                tamano_gb = 0.0
            gtt_disp = float(getattr(hw, "gtt_disponible_gb", 0.0) or 0.0)
            gtt_segura = min(gtt_disp * 0.65, max(0.0, gtt_disp - 1.5)) if gtt_disp > 0 else 0.0
            if tamano_gb > 0 and gtt_disp > 0 and tamano_gb >= gtt_segura:
                # Si el modelo se acerca o supera la apertura GTT segura, limitar capas GPU para no agotar RAM/GTT
                limite_capas_max = max(4, int(18 * (gtt_disp * 0.55 / tamano_gb)))
            else:
                limite_capas_max = 45  # Límite práctico general para modelos 7B-14B

            if (tamano_gb <= 0 or gtt_disp <= 0 or tamano_gb < gtt_segura) and not self._presupuesto_agotado():
                res_99 = self.probar_configuracion(
                    etapa="etapa_1_ngl",
                    n_gpu_layers=99,
                    threads=hilos_def,
                    batch_size=512,
                    ubatch_size=512,
                    kv_cache_tipo="f16",
                    flash_attn=False,
                    ctx_size=2048,
                    sesion_id=sesion_id,
                    progreso_etapa=0.25,
                )
                if res_99.estado == "ok" and res_99.score >= (res_base.score * 0.95):
                    ngl_optimo = 99
                    mejor_ngl_res = res_99
                else:
                    bajo, alto = 0, limite_capas_max
                    mejor_ngl_res = res_base
                    mejor_ngl_score = float(res_base.score or 0.0)
                    while bajo <= alto:
                        medio = (bajo + alto) // 2
                        res = self.probar_configuracion(
                            etapa="etapa_1_ngl",
                            n_gpu_layers=medio,
                            threads=hilos_def,
                            batch_size=512,
                            ubatch_size=512,
                            kv_cache_tipo="f16",
                            flash_attn=False,
                            ctx_size=2048,
                            sesion_id=sesion_id,
                            progreso_etapa=0.25,
                        )
                        if res.estado == "ok":
                            if res.score >= mejor_ngl_score:
                                ngl_optimo = medio
                                mejor_ngl_res = res
                                mejor_ngl_score = float(res.score or 0.0)
                                bajo = medio + 1
                            else:
                                # GTT lenta: más capas empeoran rendimiento -> buscar abajo
                                alto = medio - 1
                        else:
                            alto = medio - 1
                        if self._presupuesto_agotado():
                            break
            else:
                bajo, alto = 0, limite_capas_max
                mejor_ngl_res = res_base
                mejor_ngl_score = float(res_base.score or 0.0)

                while bajo <= alto:
                    medio = (bajo + alto) // 2
                    res = self.probar_configuracion(
                        etapa="etapa_1_ngl",
                        n_gpu_layers=medio,
                        threads=hilos_def,
                        batch_size=512,
                        ubatch_size=512,
                        kv_cache_tipo="f16",
                        flash_attn=False,
                        ctx_size=2048,
                        sesion_id=sesion_id,
                        progreso_etapa=0.25,
                    )
                    if res.estado == "ok":
                        if res.score >= mejor_ngl_score:
                            ngl_optimo = medio
                            mejor_ngl_res = res
                            mejor_ngl_score = float(res.score or 0.0)
                            bajo = medio + 1  # Intentar meter más capas mientras mejore rendimiento
                        else:
                            alto = medio - 1  # Más capas degradaron rendimiento (desborde GTT)
                    else:
                        alto = medio - 1  # Desbordó o falló, reducir capas
                    if self._presupuesto_agotado():
                        break

                # Probar también un escalón inmediatamente inferior por overhead de GTT
                if ngl_optimo > 4 and not self._presupuesto_agotado():
                    self.probar_configuracion(
                        etapa="etapa_1_ngl_refinado",
                        n_gpu_layers=ngl_optimo - 2,
                        threads=hilos_def,
                        batch_size=512,
                        ubatch_size=512,
                        kv_cache_tipo="f16",
                        flash_attn=False,
                        ctx_size=2048,
                        sesion_id=sesion_id,
                        progreso_etapa=0.30,
                    )

        # ETAPA 2: Optimización de Hilos
        self._notificar("Afinando hilos de CPU...", 0.35)
        if self.es_modelo_embedding:
            # No superar la mitad de núcleos físicos para no restar CPU al modelo Coder
            max_coop = max(2, (hw.nucleos_fisicos or 4) // 2)
            hilos_candidatos = sorted(list({1, 2, max_coop}))
        elif self.perfil_barrido.nombre == "rapido":
            hilos_candidatos = sorted(list({hilos_def, hw.nucleos_logicos}))
        else:
            hilos_candidatos = sorted(list({
                max(1, hilos_def // 2),
                hilos_def,
                hilos_def + 2,
                hw.nucleos_logicos,
            }))
        hilos_optimos = hilos_def
        for h in hilos_candidatos:
            if self._presupuesto_agotado():
                break
            r = self.probar_configuracion(
                etapa="etapa_2_threads",
                n_gpu_layers=ngl_optimo,
                threads=h,
                batch_size=512,
                ubatch_size=512,
                kv_cache_tipo="f16",
                flash_attn=False,
                ctx_size=2048,
                sesion_id=sesion_id,
                progreso_etapa=0.45,
            )
            if r.score > 0 and self.mejor_resultado is r:
                hilos_optimos = h

        # ETAPA 3: Batch, UBatch y Polling (--poll)
        self._notificar("Afinando batch, ubatch y sondeo (--poll)...", 0.55)
        b_opt = 512
        ub_opt = 512
        poll_opt: Optional[int] = 0 if (self.capacidades.soporta_poll and ngl_optimo > 0) else None
        for b in self.perfil_barrido.batch_sizes:
            for ub in self.perfil_barrido.ubatch_sizes:
                if ub > b or self._presupuesto_agotado():
                    continue
                r = self.probar_configuracion(
                    etapa="etapa_3_batch",
                    n_gpu_layers=ngl_optimo,
                    threads=hilos_optimos,
                    batch_size=b,
                    ubatch_size=ub,
                    kv_cache_tipo="f16",
                    flash_attn=False,
                    ctx_size=2048,
                    sesion_id=sesion_id,
                    progreso_etapa=0.60,
                    poll=poll_opt,
                )
                if r.score > 0 and self.mejor_resultado is r:
                    b_opt, ub_opt = b, ub

        if self.capacidades.soporta_poll and not self.es_modelo_embedding:
            for p_val in getattr(self.perfil_barrido, "poll_valores", [0, 50]):
                if self._presupuesto_agotado():
                    break
                r = self.probar_configuracion(
                    etapa="etapa_3_poll",
                    n_gpu_layers=ngl_optimo,
                    threads=hilos_optimos,
                    batch_size=b_opt,
                    ubatch_size=ub_opt,
                    kv_cache_tipo="f16",
                    flash_attn=False,
                    ctx_size=2048,
                    sesion_id=sesion_id,
                    progreso_etapa=0.66,
                    poll=p_val,
                )
                if r.score > 0 and self.mejor_resultado is r:
                    poll_opt = p_val

        # ETAPA 4: Flash Attention y KV Cache (simétrica y asimétrica)
        fa_opt = False
        kv_opt = "f16"
        kv_v_opt = "f16"
        spec_opt: Optional[str] = None
        cram_opt: Optional[int] = None
        reas_opt: Optional[str] = None
        ctx_shift_opt = False
        lookup_cache_opt: Optional[int] = None
        draft_path_opt: Optional[Path] = None
        draft_max_opt: Optional[int] = None
        ctx_opt = 2048
        if not self.es_modelo_embedding:
            tamano_gb_fa = 0.0
            try:
                if self.modelo_path.exists():
                    tamano_gb_fa = self.modelo_path.stat().st_size / (1024**3)
            except OSError:
                tamano_gb_fa = 0.0
            ctx_max_perfil = max(self.perfil_barrido.ctx_escalones) if self.perfil_barrido.ctx_escalones else 4096
            opciones_fa, kv_candidatos, motivo_fa_kv = self.evaluar_estrategia_fa_kv(
                hw=hw,
                tamano_modelo_gb=tamano_gb_fa,
                ctx_objetivo=min(4096, ctx_max_perfil),
            )
            self._notificar(f"Probando Flash Attention y KV Cache ({motivo_fa_kv})...", 0.72)
            pares_kv: list[tuple[bool, str, str]] = []
            for fa in opciones_fa:
                for kv in kv_candidatos:
                    pares_kv.append((fa, kv, kv))
                if fa:
                    for kv_k, kv_v in getattr(self.perfil_barrido, "kv_pares_asimetricos", []):
                        if (fa, kv_k, kv_v) not in pares_kv:
                            pares_kv.append((fa, kv_k, kv_v))

            for fa, kv_k, kv_v in pares_kv:
                if self._presupuesto_agotado():
                    break
                r = self.probar_configuracion(
                    etapa="etapa_4_kv_fa",
                    n_gpu_layers=ngl_optimo,
                    threads=hilos_optimos,
                    batch_size=b_opt,
                    ubatch_size=ub_opt,
                    kv_cache_tipo=kv_k,
                    kv_cache_tipo_v=kv_v,
                    flash_attn=fa,
                    ctx_size=2048,
                    sesion_id=sesion_id,
                    progreso_etapa=0.76,
                    poll=poll_opt,
                )
                if r.score > 0 and self.mejor_resultado is r:
                    fa_opt, kv_opt, kv_v_opt = fa, kv_k, kv_v

            # ETAPA 5: Motor avanzado (spec-type, --cache-ram, --reasoning)
            self._notificar("Probando aceleración n-gram, --cache-ram y modo directo...", 0.82)
            vars_bin = getattr(self.capacidades, "variantes_spec_ngram", []) or []
            for sp in getattr(self.perfil_barrido, "spec_variantes", ["none", "ngram-simple", "ngram-mod"]):
                if self._presupuesto_agotado():
                    break
                if sp != "none":
                    if not self.capacidades.soporta_spec_ngram:
                        continue
                    if vars_bin and sp not in vars_bin:
                        continue
                r = self.probar_configuracion(
                    etapa="etapa_5_spec",
                    n_gpu_layers=ngl_optimo,
                    threads=hilos_optimos,
                    batch_size=b_opt,
                    ubatch_size=ub_opt,
                    kv_cache_tipo=kv_opt,
                    kv_cache_tipo_v=kv_v_opt,
                    flash_attn=fa_opt,
                    ctx_size=2048,
                    sesion_id=sesion_id,
                    progreso_etapa=0.84,
                    poll=poll_opt,
                    spec_type=sp,
                )
                if r.score > 0 and self.mejor_resultado is r:
                    spec_opt = sp

            if self.capacidades.soporta_cache_ram:
                ram_libre_mb = float(getattr(hw, "ram_libre_gb", 8.0) or 8.0) * 1024.0
                for cram in getattr(self.perfil_barrido, "cache_ram_valores", [0, 1024]):
                    if self._presupuesto_agotado():
                        break
                    if cram > 0 and cram > ram_libre_mb * 0.25:
                        continue
                    r = self.probar_configuracion(
                        etapa="etapa_5_cache_ram",
                        n_gpu_layers=ngl_optimo,
                        threads=hilos_optimos,
                        batch_size=b_opt,
                        ubatch_size=ub_opt,
                        kv_cache_tipo=kv_opt,
                        kv_cache_tipo_v=kv_v_opt,
                        flash_attn=fa_opt,
                        ctx_size=2048,
                        sesion_id=sesion_id,
                        progreso_etapa=0.86,
                        poll=poll_opt,
                        spec_type=spec_opt,
                        cache_ram_mib=cram,
                    )
                    if r.score > 0 and self.mejor_resultado is r:
                        cram_opt = cram

            if (
                getattr(self.perfil_barrido, "probar_reasoning_off", True)
                and self.capacidades.soporta_reasoning
                and es_modelo_razonamiento_hibrido(f"{self.modelo_id} {self.modelo_path.name}")
            ):
                for r_mode in ("off", "auto"):
                    if self._presupuesto_agotado():
                        break
                    r = self.probar_configuracion(
                        etapa="etapa_5_reasoning",
                        n_gpu_layers=ngl_optimo,
                        threads=hilos_optimos,
                        batch_size=b_opt,
                        ubatch_size=ub_opt,
                        kv_cache_tipo=kv_opt,
                        kv_cache_tipo_v=kv_v_opt,
                        flash_attn=fa_opt,
                        ctx_size=2048,
                        sesion_id=sesion_id,
                        progreso_etapa=0.88,
                        poll=poll_opt,
                        spec_type=spec_opt,
                        cache_ram_mib=cram_opt,
                        reasoning_mode=r_mode,
                    )
                    if r.score > 0 and self.mejor_resultado is r:
                        reas_opt = r_mode

            if (
                getattr(self.perfil_barrido, "probar_ab_flags_avanzados", False)
                and not self._presupuesto_agotado()
            ):
                ab_res = self.evaluar_ab_flags_avanzados(
                    hw=hw,
                    sesion_id=sesion_id,
                    n_gpu_layers=ngl_optimo,
                    threads=hilos_optimos,
                    batch_size=b_opt,
                    ubatch_size=ub_opt,
                    kv_cache_tipo=kv_opt,
                    kv_cache_tipo_v=kv_v_opt,
                    flash_attn=fa_opt,
                    poll=poll_opt,
                    spec_type=spec_opt,
                    cache_ram_mib=cram_opt,
                    reasoning_mode=reas_opt,
                )
                ctx_shift_opt = bool(ab_res.get("ctx_shift", False))
                lookup_cache_opt = ab_res.get("lookup_cache")
                draft_path_opt = Path(ab_res["model_draft_path"]) if ab_res.get("model_draft_path") else None
                draft_max_opt = ab_res.get("draft_max")

            # ETAPA 6: Contexto máximo estable progresivo (con corte temprano por OOM o caída de rendimiento)
            self._notificar(formatear_mensaje_fase(5, "Determinando contexto máximo estable progresivamente..."), 0.90)
            score_ref_ctx = float(self.mejor_score_global or 0.0)
            mejor_ctx_res: Optional[ResultadoIntentoConfig] = None
            for c in sorted(set(self.perfil_barrido.ctx_escalones)):
                if self._presupuesto_agotado():
                    break
                r = self.probar_configuracion(
                    etapa="etapa_6_ctx",
                    n_gpu_layers=ngl_optimo,
                    threads=hilos_optimos,
                    batch_size=b_opt,
                    ubatch_size=ub_opt,
                    kv_cache_tipo=kv_opt,
                    kv_cache_tipo_v=kv_v_opt,
                    flash_attn=fa_opt,
                    ctx_size=c,
                    sesion_id=sesion_id,
                    progreso_etapa=0.94,
                    poll=poll_opt,
                    spec_type=spec_opt,
                    cache_ram_mib=cram_opt,
                    reasoning_mode=reas_opt,
                    ctx_shift=ctx_shift_opt,
                    lookup_cache=lookup_cache_opt,
                    model_draft_path=draft_path_opt,
                    draft_max=draft_max_opt,
                )
                if r.estado == "ok":
                    if score_ref_ctx > 0.0 and float(r.score or 0.0) < (score_ref_ctx * 0.80):
                        self._notificar(
                            formatear_mensaje_fase(5, f"Corte temprano en ctx={c}: rendimiento <80% del óptimo."),
                            0.95,
                        )
                        break
                    ctx_opt = c
                    if c >= 4096 and (score_ref_ctx <= 0.0 or float(r.score or 0.0) >= score_ref_ctx * 0.90):
                        mejor_ctx_res = r
                elif c >= 8192 and kv_opt == "f16" and self.capacidades.soporta_flash_attn and not self._presupuesto_agotado():
                    r_q8 = self.probar_configuracion(
                        etapa="etapa_6_ctx_q8",
                        n_gpu_layers=ngl_optimo,
                        threads=hilos_optimos,
                        batch_size=b_opt,
                        ubatch_size=ub_opt,
                        kv_cache_tipo="q8_0",
                        kv_cache_tipo_v="q8_0",
                        flash_attn=True,
                        ctx_size=c,
                        sesion_id=sesion_id,
                        progreso_etapa=0.96,
                        poll=poll_opt,
                        spec_type=spec_opt,
                        cache_ram_mib=cram_opt,
                        reasoning_mode=reas_opt,
                        ctx_shift=ctx_shift_opt,
                        lookup_cache=lookup_cache_opt,
                        model_draft_path=draft_path_opt,
                        draft_max=draft_max_opt,
                    )
                    if r_q8.estado == "ok":
                        ctx_opt = c
                        fa_opt, kv_opt, kv_v_opt = True, "q8_0", "q8_0"
                    else:
                        break
                else:
                    break

        # Finalizar sesión en BD
        with self.cache.sesion() as conn:
            conn.execute(
                """
                UPDATE bench_sesiones
                SET estado = 'completada', fin = ?
                WHERE id = ?;
                """,
                (datetime.datetime.now(datetime.timezone.utc).isoformat(), sesion_id),
            )

        # Si Etapa 6 confirmó un contexto mayor estable sin degradación significativa, promoverlo
        if not self.es_modelo_embedding and locals().get("mejor_ctx_res") is not None:
            cand_ctx = locals()["mejor_ctx_res"]
            if cand_ctx.estado == "ok" and (
                self.mejor_resultado is None
                or int(cand_ctx.args.get("ctx_size", 0)) > int(self.mejor_resultado.args.get("ctx_size", 0))
            ):
                self.mejor_resultado = cand_ctx

        # Si tenemos ganador, persistir en configuraciones_optimas y benchmarks
        if self.mejor_resultado and self.mejor_resultado.estado == "ok":
            args = self.mejor_resultado.args
            metricas = EvaluadorScoring.extraer_metricas_resumen(self.mejor_resultado.ejecuciones_crudo)
            tg_tok_s = float(metricas["tg_stats"]["mediana"] or 0.0)
            if tg_tok_s <= 0.0:
                tg_alt = [
                    float(e.get("tg_tok_s") or 0.0)
                    for e in (self.mejor_resultado.ejecuciones_crudo or [])
                    if not e.get("es_calentamiento") and float(e.get("tg_tok_s") or 0.0) > 0.0
                ]
                tg_tok_s = (sum(tg_alt) / len(tg_alt)) if tg_alt else 0.0

            kv_gan_f = str(args.get("kv_cache_type") or args.get("kv_cache_tipo") or kv_opt)
            kv_v_gan_f = str(args.get("kv_cache_type_v") or args.get("kv_cache_tipo_v") or kv_gan_f)
            extra_meta = {
                "kv_cache_type_v": kv_v_gan_f,
                "spec_type": args.get("spec_type"),
                "poll": args.get("poll"),
                "load_mode": args.get("load_mode"),
                "cache_ram_mib": args.get("cache_ram_mib"),
                "reasoning_mode": args.get("reasoning_mode"),
                "ctx_shift": bool(args.get("ctx_shift", False)),
                "lookup_cache": args.get("lookup_cache"),
                "model_draft_path": args.get("model_draft_path"),
                "draft_max": args.get("draft_max"),
                "cpu_moe": bool(args.get("cpu_moe", False)),
                "n_cpu_moe": args.get("n_cpu_moe"),
                "moe_cache_mib": args.get("moe_cache_mib"),
                "moe_cache_cpu_share": args.get("moe_cache_cpu_share"),
                "moe_cache_fit": bool(args.get("moe_cache_fit", False)),
                "fit_mode": args.get("fit_mode"),
                "extra_args": list(args.get("extra_args") or []),
                "sesion_id": sesion_id,
                "ruta_barrido": "fallback_servidor",
                "perfil_barrido": self.perfil_barrido.nombre,
                "objetivo_scoring": self.perfil_barrido.objetivo_scoring,
                "n_ctx_train_gguf": n_ctx_train_gguf,
            }
            self.ruta_barrido_usada = "fallback_servidor"
            opt_reg = ConfiguracionOptimaRegistro(
                modelo_id=self.modelo_id,
                hash_hardware=hw.hash_hardware,
                n_gpu_layers=args.get("n_gpu_layers", 0),
                ctx_size=args.get("ctx_size", ctx_opt),
                batch_size=args.get("batch_size", b_opt),
                kv_cache_tipo=kv_gan_f,
                tok_s_medido=round(tg_tok_s, 2),
                gtt_pico_mb=self.mejor_resultado.metricas_memoria.gtt_pico_mb,
                fecha_afinamiento=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                motivo_descarte_o_nota=f"Ganador afinamiento {self.perfil_barrido.objetivo_scoring} (Score: {self.mejor_resultado.score})",
                es_recomendada=True,
                threads=args.get("threads", hilos_optimos),
                ubatch_size=args.get("ubatch_size", ub_opt),
                flash_attn=1 if args.get("flash_attn") else 0,
                extra_args_json=json.dumps(extra_meta, ensure_ascii=False),
                precision_pct=metricas.get("precision_pct"),
            )
            self.cache.guardar_configuracion_optima(opt_reg)

        self._notificar("Afinamiento y benchmarking completado.", 1.0)
        return self.mejor_resultado
