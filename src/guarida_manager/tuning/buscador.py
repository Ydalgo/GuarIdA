import datetime
import hashlib
import json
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
from guarida_manager.tuning.capacidades import CapacidadesBinario, DescubridorCapacidades
from guarida_manager.tuning.ejecutor import EjecutorIntentoLlama, ResultadoIntentoConfig
from guarida_manager.tuning.perfiles import (
    GestorPerfilesTuning,
    PerfilBarrido,
    PerfilBateria,
    calcular_hash_canonico_dict,
)
from guarida_manager.tuning.scoring import EvaluadorScoring

logger = obtener_logger("tuning.buscador")


def es_modelo_moe(modelo_id: str, modelo_path: Optional[Path] = None) -> bool:
    """Detecta heurísticamente si el modelo es Mixture of Experts (T10)."""
    nombre = f"{modelo_id} {modelo_path.name if modelo_path else ''}".lower()
    indicadores = ("moe", "-a3b", "-a2b", "-a14b", "30b-a3b", "mixtral", "8x7b", "8x22b", "16x")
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
        self.perfil_bateria = perfil_bateria or GestorPerfilesTuning.obtener_perfil_bateria("estandar")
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

    def _crear_hash_config(self, args_dict: dict[str, Any]) -> str:
        claves_relevantes = {
            "n_gpu_layers": args_dict.get("n_gpu_layers", 0),
            "threads": args_dict.get("threads", 4),
            "batch_size": args_dict.get("batch_size", 512),
            "ubatch_size": args_dict.get("ubatch_size", 512),
            "kv_cache_tipo": args_dict.get("kv_cache_tipo", "f16"),
            "kv_cache_tipo_v": args_dict.get("kv_cache_tipo_v") or args_dict.get("kv_cache_tipo", "f16"),
            "flash_attn": bool(args_dict.get("flash_attn", False)),
            "ctx_size": args_dict.get("ctx_size", 4096),
            "spec_type": args_dict.get("spec_type"),
            "poll": args_dict.get("poll"),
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

        self._notificar(
            f"-> Probando {etapa}: ngl={n_gpu_layers}, hilos={threads}, batch={batch_size}/{ubatch_size}, "
            f"kv={kv_cache_tipo}, fa={flash_attn}, ctx={ctx_size}",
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
        excede_gtt = tamano_modelo_gb > 0 and tamano_modelo_gb >= (hw_info.gtt_disponible_gb * 0.90)
        extra_args_intento: list[str] = []
        if excede_gtt:
            # Evitar que Vulkan reserve el modelo entero de >16 GB en memoria host-pinned WDDM o desborde KV
            extra_args_intento = self._obtener_extra_args_gtt()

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
            kv_cache_type=kv_cache_tipo,
            kv_cache_type_v=kv_v_efectivo,
            embedding=self.es_modelo_embedding,
            ubatch_size=ubatch_size if self.capacidades.soporta_ubatch else None,
            flash_attn=flash_attn if self.capacidades.soporta_flash_attn else False,
            spec_type=spec_type_intento,
            poll=poll,
            cache_ram_mib=cache_ram_mib,
            reasoning_mode=reasoning_mode,
            ctx_shift=bool(ctx_shift),
            lookup_cache=lookup_cache,
            model_draft_path=Path(model_draft_path) if model_draft_path else None,
            draft_max=draft_max,
            cpu_moe=usar_cpu_moe,
            moe_cache_mib=moe_cache_intento,
            extra_args=extra_args_intento,
        )

        def _bateria(cliente) -> list[dict[str, Any]]:
            bat = BateriaEstresLlama(cliente, self.perfil_bateria, cliente_embedding=cliente)
            return bat.ejecutar_bateria_completa(ctx_size=ctx_size)

        res = self.ejecutor.ejecutar_intento(
            config=cfg_server,
            hash_config=hash_cfg,
            etapa=etapa,
            funcion_bateria=_bateria,
        )

        # Si el modelo supera la GTT de Windows y falló en ngl=0 por host-pinning de Vulkan, reintentar desactivando dispositivo Vulkan
        if excede_gtt and n_gpu_layers == 0 and res.estado in ("crash", "oom"):
            cfg_server.extra_args = self._obtener_extra_args_cpu_puro()
            res = self.ejecutor.ejecutar_intento(
                config=cfg_server,
                hash_config=hash_cfg,
                etapa=etapa,
                funcion_bateria=_bateria,
            )

        if res.estado == "ok":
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
                        kv_cache_tipo=res.args.get("kv_cache_tipo", "f16"),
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
                except Exception:
                    pass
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
        self._notificar("Iniciando afinamiento por etapas...", 0.05)

        # ETAPA 0: Baseline
        hilos_def = hw.nucleos_fisicos if hw.nucleos_fisicos > 0 else 4
        if self.es_modelo_embedding:
            self._notificar(
                "Modo Cooperativo AST activado: ngl=0 fijo (100% GPU reservada al modelo Coder) y poda de hilos CPU.",
                0.08,
            )
            hilos_def = max(1, hilos_def // 2)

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
        if res_base.estado == "ok" and self.mejor_resultado is None:
            self.mejor_resultado = res_base
        elif res_base.estado != "ok" and "cargar pesos" in (res_base.error_resumen or "").lower():
            self._notificar(
                f"[CRITICAL] {res_base.error_resumen}. Abortando: verifique la integridad del archivo GGUF o la memoria libre.",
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
            if tamano_gb > 0 and tamano_gb >= (hw.gtt_disponible_gb * 0.90):
                # Si el modelo supera la apertura GTT (ej. 17.7 GB > 15.8 GB GTT), limitar capas GPU para no agotar RAM/GTT
                limite_capas_max = max(4, int(18 * (hw.gtt_disponible_gb * 0.55 / tamano_gb)))
            else:
                limite_capas_max = 45  # Límite práctico general para modelos 7B-14B

            if (tamano_gb <= 0 or tamano_gb < (hw.gtt_disponible_gb * 0.85)) and not self._presupuesto_agotado():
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
                if res_99.estado == "ok":
                    ngl_optimo = 99
                    mejor_ngl_res = res_99
                else:
                    bajo, alto = 0, limite_capas_max
                    mejor_ngl_res = res_base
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
                            ngl_optimo = medio
                            mejor_ngl_res = res
                            bajo = medio + 1
                        else:
                            alto = medio - 1
                        if self._presupuesto_agotado():
                            break
            else:
                bajo, alto = 0, limite_capas_max
                mejor_ngl_res = res_base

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
                        ngl_optimo = medio
                        mejor_ngl_res = res
                        bajo = medio + 1  # Intentar meter más capas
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

            # ETAPA 6: Contexto máximo estable (con respaldo KV q8_0 en contextos >= 8192)
            self._notificar("Determinando contexto máximo estable...", 0.90)
            for c in self.perfil_barrido.ctx_escalones:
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
                    ctx_opt = c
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

        # Si tenemos ganador, persistir en configuraciones_optimas y benchmarks
        if self.mejor_resultado and self.mejor_resultado.estado == "ok":
            args = self.mejor_resultado.args
            metricas = EvaluadorScoring.extraer_metricas_resumen(self.mejor_resultado.ejecuciones_crudo)
            tg_tok_s = metricas["tg_stats"]["mediana"] or 15.0

            extra_meta = {
                "kv_cache_type_v": args.get("kv_cache_tipo_v") or args.get("kv_cache_tipo", kv_opt),
                "spec_type": args.get("spec_type"),
                "poll": args.get("poll"),
                "cache_ram_mib": args.get("cache_ram_mib"),
                "reasoning_mode": args.get("reasoning_mode"),
                "ctx_shift": bool(args.get("ctx_shift", False)),
                "lookup_cache": args.get("lookup_cache"),
                "model_draft_path": args.get("model_draft_path"),
                "draft_max": args.get("draft_max"),
                "sesion_id": sesion_id,
            }
            opt_reg = ConfiguracionOptimaRegistro(
                modelo_id=self.modelo_id,
                hash_hardware=hw.hash_hardware,
                n_gpu_layers=args.get("n_gpu_layers", 0),
                ctx_size=args.get("ctx_size", ctx_opt),
                batch_size=args.get("batch_size", b_opt),
                kv_cache_tipo=args.get("kv_cache_tipo", kv_opt),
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
