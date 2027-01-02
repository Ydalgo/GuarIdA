# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Motor de barrido progresivo en dos niveles (Nivel 1: HW/Motor permanente; Nivel 2: Modelo).

Aplica descenso coordinado secuencial (1 dimensión por paso, sin explosiones cartesianas)
con corte temprano por desbordamiento (OOM), degradación de tok/s o presupuesto de tiempo,
optimizado especialmente para equipos con pocos recursos.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, Callable, Optional

from guarida_manager.tuning.perfil_hardware_motor import (
    PerfilHardwareMotor,
    cargar_perfil_hardware_motor,
    formatear_mensaje_fase,
    guardar_perfil_hardware_motor,
)

logger = logging.getLogger("guarida.tuning.progresivo")

BenchRunnerFn = Callable[[list[str], int], list[dict[str, Any]]]
NotifyFn = Callable[[str, float], None]
BudgetFn = Callable[[], bool]


_PESOS_OBJETIVO_BENCH: dict[str, tuple[float, float]] = {
    "chat": (0.75, 0.25),
    "equilibrado": (0.60, 0.40),
    "agente_contexto_largo": (0.45, 0.55),
    "batch": (0.40, 0.60),
    "coder_ast": (0.65, 0.35),
    "precision": (0.60, 0.40),
}


def puntuar_filas_bench(
    filas: list[dict[str, Any]],
    hilos_def: int = 4,
    objetivo_scoring: str = "equilibrado",
) -> list[dict[str, Any]]:
    """Agrupa filas JSON de llama-bench por configuración y ordena según el objetivo de scoring."""
    w_tg, w_pp = _PESOS_OBJETIVO_BENCH.get(str(objetivo_scoring or "equilibrado").lower(), (0.60, 0.40))
    grupos: dict[tuple[Any, ...], dict[str, Any]] = {}
    for f in filas or []:
        if not isinstance(f, dict):
            continue
        kv_k = str(f.get("type_k") or "f16")
        kv_v = str(f.get("type_v") or kv_k)
        fa_raw = f.get("flash_attn", 0)
        fa_bool = bool(int(fa_raw) > 0) if isinstance(fa_raw, (int, float)) else str(fa_raw).lower() in ("1", "on", "true")
        poll_val = f.get("poll")
        lm_val = f.get("load_mode")
        rep_val = f.get("repack")
        nkvo_val = bool(f.get("no_kv_offload", False))
        clave = (
            int(f.get("n_gpu_layers", 0) or 0),
            int(f.get("n_threads", hilos_def) or hilos_def),
            int(f.get("n_batch", 512) or 512),
            int(f.get("n_ubatch", min(512, int(f.get("n_batch", 512) or 512))) or 512),
            kv_k,
            kv_v,
            fa_bool,
            int(poll_val) if poll_val is not None else None,
            str(lm_val) if lm_val else None,
            bool(rep_val) if rep_val is not None else True,
            nkvo_val,
            int(f.get("n_depth", 0) or 0),
        )
        reg = grupos.setdefault(
            clave,
            {
                "ngl": clave[0],
                "threads": clave[1],
                "batch": clave[2],
                "ubatch": clave[3],
                "kv": clave[4],
                "kv_v": clave[5],
                "flash_attn": clave[6],
                "poll": clave[7],
                "load_mode": clave[8],
                "repack": clave[9],
                "no_kv_offload": clave[10],
                "n_depth": clave[11],
                "pp_ts": 0.0,
                "tg_ts": 0.0,
            },
        )
        if int(f.get("n_prompt", 0) or 0) > 0:
            reg["pp_ts"] = float(f.get("avg_ts", 0.0) or 0.0)
        if int(f.get("n_gen", 0) or 0) > 0:
            reg["tg_ts"] = float(f.get("avg_ts", 0.0) or 0.0)

    lista = [g for g in grupos.values() if g["tg_ts"] > 0.0 or g["pp_ts"] > 0.0]
    for g in lista:
        if g["tg_ts"] > 0.0:
            # Escala prefill a rango comparable (~pp/8) y aplica pesos reales del objetivo elegido
            pp_norm = min(g["pp_ts"], 800.0) / 8.0
            g["score_bench"] = round((w_tg * g["tg_ts"]) + (w_pp * pp_norm), 4)
        else:
            g["score_bench"] = round(g["pp_ts"] * w_pp, 4)
    lista.sort(key=lambda x: x["score_bench"], reverse=True)
    return lista


def _deduplicar_candidatos(candidatos: list[dict[str, Any]], soporta_fa: bool) -> list[dict[str, Any]]:
    """Elimina colisiones de configuración tras normalizar la regla KV cuantizada -> FA ON."""
    vistos: set[tuple[Any, ...]] = set()
    salida: list[dict[str, Any]] = []
    for cand in candidatos:
        kv_k = str(cand.get("kv") or "f16")
        kv_v = str(cand.get("kv_v") or kv_k)
        fa = bool(cand.get("flash_attn", False)) or ((kv_k != "f16" or kv_v != "f16") and soporta_fa)
        norm = dict(cand)
        norm["kv"] = kv_k
        norm["kv_v"] = kv_v
        norm["flash_attn"] = fa
        clave = (
            int(norm.get("ngl", 0)),
            int(norm.get("threads", 4)),
            int(norm.get("batch", 512)),
            int(norm.get("ubatch", 512)),
            kv_k,
            kv_v,
            fa,
            int(norm.get("ctx_size", 2048)),
            bool(norm.get("no_kv_offload", False)),
            norm.get("poll"),
            norm.get("load_mode"),
            bool(norm.get("repack", True)),
        )
        if clave in vistos:
            continue
        vistos.add(clave)
        salida.append(norm)
    return salida


def calibrar_perfil_hardware_llama(
    *,
    hw: Any,
    capacidades: Any,
    gestor_cache: Any,
    ejecutar_bench: Optional[BenchRunnerFn],
    notificar: NotifyFn,
    presupuesto_agotado: BudgetFn,
    equipo_modesto: bool = False,
) -> PerfilHardwareMotor:
    """Nivel 1 permanente: reutiliza o calibra 1 vez los parámetros dependientes solo del hardware/motor."""
    hash_hw = str(getattr(hw, "hash_hardware", "hw_local") or "hw_local")
    sha_bin = str(getattr(capacidades, "sha256_binario", "") or "")
    ver_bin = str(getattr(capacidades, "version_build", "") or "llama-server")
    fisicos = max(1, int(getattr(hw, "nucleos_fisicos", 4) or 4))
    logicos = max(fisicos, int(getattr(hw, "nucleos_logicos", fisicos) or fisicos))
    ram_gb = float(getattr(hw, "ram_total_gb", 16.0) or 16.0)
    tiene_gpu = bool(getattr(hw, "tiene_aceleracion_gpu", False))

    existente = cargar_perfil_hardware_motor(
        motor_id="llama-server",
        hash_hardware=hash_hw,
        sha256_binario=sha_bin,
        gestor_cache=gestor_cache,
    )
    if existente is not None and existente.perfil_completo:
        notificar(
            formatear_mensaje_fase(
                1,
                f"Perfil permanente HW reutilizado (completo · hilos={existente.threads_optimos}, "
                f"poll={existente.poll_optimo}, carga={existente.load_mode_optimo or 'auto'}, "
                f"repack={'on' if existente.repack_optimo else 'off'}).",
            ),
            0.08,
        )
        return existente

    ya_calibrados: set[str] = set(existente.parametros_calibrados) if existente is not None else set()
    hilos_opt = existente.threads_optimos if (existente is not None and "threads" in ya_calibrados) else fisicos
    poll_opt: Optional[int] = (
        existente.poll_optimo
        if (existente is not None and "poll" in ya_calibrados)
        else (0 if (getattr(capacidades, "soporta_poll", False) and tiene_gpu) else None)
    )
    load_mode_opt: Optional[str] = (
        existente.load_mode_optimo if (existente is not None and "load_mode" in ya_calibrados) else None
    )
    repack_opt = (
        existente.repack_optimo
        if (existente is not None and "repack" in ya_calibrados)
        else (not (ram_gb > 0 and ram_gb <= 6.5))
    )
    mediciones_hw: list[dict[str, Any]] = list(existente.mediciones_hardware) if existente is not None else []
    hilos_cands = sorted({max(1, fisicos // 2), fisicos, min(logicos, fisicos * 2)})
    esperados: set[str] = set()
    if len(hilos_cands) > 1:
        esperados.add("threads")
    if getattr(capacidades, "soporta_poll", False):
        esperados.add("poll")
    if getattr(capacidades, "soporta_load_mode", False):
        esperados.add("load_mode")
    if equipo_modesto:
        esperados.add("repack")

    if ejecutar_bench is not None and not presupuesto_agotado():
        # 1a. Hilos CPU óptimos (solo si falta en el perfil)
        if "threads" in esperados and "threads" not in ya_calibrados:
            notificar(
                formatear_mensaje_fase(1, f"Calibrando perfil permanente HW · hilos CPU {hilos_cands}..."),
                0.08,
            )
            filas_t = ejecutar_bench(["-ngl", "0", "-t", ",".join(str(x) for x in hilos_cands), "-b", "512"], 75)
            rank_t = puntuar_filas_bench(filas_t, hilos_def=fisicos)
            if rank_t:
                hilos_opt = int(rank_t[0]["threads"])
                mediciones_hw.append({"parametro": "threads", "ganador": hilos_opt, "score": rank_t[0]["score_bench"]})
                ya_calibrados.add("threads")

        # 1b. --poll óptimo (0 vs 50)
        if "poll" in esperados and "poll" not in ya_calibrados and not presupuesto_agotado():
            notificar(formatear_mensaje_fase(1, f"Calibrando perfil permanente HW · --poll (0 vs 50) con {hilos_opt} hilos..."), 0.11)
            filas_p = ejecutar_bench(["-ngl", "0", "-t", str(hilos_opt), "--poll", "0,50", "-b", "512"], 60)
            rank_p = puntuar_filas_bench(filas_p, hilos_def=hilos_opt)
            if rank_p and rank_p[0].get("poll") is not None:
                poll_opt = int(rank_p[0]["poll"])
                mediciones_hw.append({"parametro": "poll", "ganador": poll_opt, "score": rank_p[0]["score_bench"]})
                ya_calibrados.add("poll")

        # 1c. Modo de carga (-lm) y --repack en 1 paso rápido según memoria
        if "load_mode" in esperados and "load_mode" not in ya_calibrados and not presupuesto_agotado():
            lm_vals = "none,mmap" if equipo_modesto else "auto,mmap,none"
            notificar(formatear_mensaje_fase(1, f"Calibrando perfil permanente HW · --load-mode ({lm_vals})..."), 0.13)
            filas_lm = ejecutar_bench(["-ngl", "0", "-t", str(hilos_opt), "-lm", lm_vals, "-b", "512"], 60)
            rank_lm = puntuar_filas_bench(filas_lm, hilos_def=hilos_opt)
            if rank_lm and rank_lm[0].get("load_mode"):
                load_mode_opt = str(rank_lm[0]["load_mode"])
                mediciones_hw.append({"parametro": "load_mode", "ganador": load_mode_opt, "score": rank_lm[0]["score_bench"]})
                ya_calibrados.add("load_mode")

        if "repack" in esperados and "repack" not in ya_calibrados and not presupuesto_agotado():
            notificar(formatear_mensaje_fase(1, "Calibrando perfil permanente HW · --repack (0 vs 1) en equipo modesto..."), 0.15)
            filas_r = ejecutar_bench(["-ngl", "0", "-t", str(hilos_opt), "--repack", "0,1", "-b", "512"], 60)
            rank_r = puntuar_filas_bench(filas_r, hilos_def=hilos_opt)
            if rank_r:
                repack_opt = bool(rank_r[0].get("repack", True))
                mediciones_hw.append({"parametro": "repack", "ganador": repack_opt, "score": rank_r[0]["score_bench"]})
                ya_calibrados.add("repack")

    backend = "vulkan" if tiene_gpu else "cpu"
    flags_sop = sorted((getattr(capacidades, "flags_soportados", None) or {}).keys())
    perfil_completo = (
        ejecutar_bench is not None
        and (not presupuesto_agotado())
        and esperados.issubset(ya_calibrados)
    )
    perfil = PerfilHardwareMotor(
        motor_id="llama-server",
        hash_hardware=hash_hw,
        sha256_binario=sha_bin,
        version_motor=ver_bin,
        backend_ganador=backend,
        threads_optimos=hilos_opt,
        poll_optimo=poll_opt,
        load_mode_optimo=load_mode_opt,
        repack_optimo=repack_opt,
        flags_soportados=flags_sop,
        flags_descartados=[],
        mediciones_hardware=mediciones_hw,
        perfil_completo=perfil_completo,
        parametros_calibrados=sorted(ya_calibrados),
        timestamp_utc=datetime.now(UTC).isoformat(),
    )
    if mediciones_hw:
        guardar_perfil_hardware_motor(perfil, gestor_cache=gestor_cache)
    return perfil


def explorar_modelo_progresivo_bench(
    *,
    hw: Any,
    capacidades: Any,
    perfil_hw: PerfilHardwareMotor,
    perfil_barrido: Any,
    poda_hw: dict[str, Any],
    tamano_gb: float,
    es_embedding: bool,
    ejecutar_bench: BenchRunnerFn,
    evaluar_fa_kv_fn: Callable[[Any, float, int], tuple[list[bool], list[str], str]],
    notificar: NotifyFn,
    presupuesto_agotado: BudgetFn,
) -> Optional[list[dict[str, Any]]]:
    """Nivel 2 progresivo (Fases 2->5): ngl -> KV/FA/-nkvo -> Batch -> Contexto con poda temprana."""
    hilos_opt = max(1, int(perfil_hw.threads_optimos))
    if es_embedding:
        hilos_coop = max(1, min(hilos_opt, max(2, int(getattr(hw, "nucleos_fisicos", 4) or 4) // 2)))
        hilos_emb = sorted({1, 2, hilos_coop})
        notificar(
            formatear_mensaje_fase(2, f"Modo Cooperativo AST (-embd 1): evaluando hilos {hilos_emb} y batch 512/1024/2048..."),
            0.25,
        )
        filas_emb = ejecutar_bench(
            ["-embd", "1", "-n", "0", "-ngl", "0", "-t", ",".join(str(x) for x in hilos_emb), "-b", "512,1024,2048", "-ub", "512"],
            120,
        )
        if not filas_emb:
            return None
        cands_emb: list[dict[str, Any]] = []
        for f in filas_emb:
            pp_ts = float(f.get("avg_ts", 0.0) or 0.0)
            if pp_ts <= 0:
                continue
            cands_emb.append(
                {
                    "ngl": 0,
                    "threads": int(f.get("n_threads", hilos_coop)),
                    "batch": int(f.get("n_batch", 512)),
                    "ubatch": min(512, int(f.get("n_batch", 512))),
                    "kv": "f16",
                    "kv_v": "f16",
                    "flash_attn": False,
                    "ctx_size": 2048,
                    "no_kv_offload": False,
                    "poll": perfil_hw.poll_optimo,
                    "load_mode": perfil_hw.load_mode_optimo,
                    "repack": perfil_hw.repack_optimo,
                    "pp_ts": pp_ts,
                    "tg_ts": 0.0,
                    "score_bench": pp_ts,
                }
            )
        if not cands_emb:
            return None
        cands_emb.sort(key=lambda x: x["score_bench"], reverse=True)
        return _deduplicar_candidatos(cands_emb, soporta_fa=False)[:2]

    # --- FASE 2: Reparto GPU/VRAM del modelo (ngl) con corte por OOM o caída de rendimiento ---
    objetivo_sc = str(getattr(perfil_barrido, "objetivo_scoring", "equilibrado") or "equilibrado")
    ngl_lista = sorted(set(int(x) for x in (poda_hw.get("ngl_lista") or [0])))
    notificar(formatear_mensaje_fase(2, f"Evaluando reparto de capas GPU (ngl={ngl_lista}) con hilos={hilos_opt}..."), 0.22)
    filas_ngl = ejecutar_bench(["-ngl", ",".join(str(x) for x in ngl_lista), "-t", str(hilos_opt), "-b", "512"], 150)
    ranking_ngl = puntuar_filas_bench(filas_ngl, hilos_def=hilos_opt, objetivo_scoring=objetivo_sc)
    if not ranking_ngl and len(ngl_lista) > 1:
        # Fallback progresivo paso a paso si un escalón alto causó OOM en el lote conjunto
        acum_ngl: list[dict[str, Any]] = []
        mejor_sc_ngl = 0.0
        for ngl_val in ngl_lista:
            if presupuesto_agotado():
                break
            filas_step = ejecutar_bench(["-ngl", str(ngl_val), "-t", str(hilos_opt), "-b", "512"], 90)
            rk_step = puntuar_filas_bench(filas_step, hilos_def=hilos_opt, objetivo_scoring=objetivo_sc)
            if not rk_step:
                notificar(formatear_mensaje_fase(2, f"Corte temprano en ngl={ngl_val} (desbordamiento/error)."), 0.28)
                break
            sc_actual = rk_step[0]["score_bench"]
            acum_ngl.extend(rk_step)
            if mejor_sc_ngl > 0.0 and sc_actual < mejor_sc_ngl * 0.85:
                notificar(
                    formatear_mensaje_fase(2, f"Corte temprano en ngl={ngl_val}: caída >15% por desborde GTT."),
                    0.30,
                )
                break
            mejor_sc_ngl = max(mejor_sc_ngl, sc_actual)
        acum_ngl.sort(key=lambda x: x["score_bench"], reverse=True)
        ranking_ngl = acum_ngl
    if not ranking_ngl:
        return None

    best_ngl_row = ranking_ngl[0]
    best_ngl = int(best_ngl_row["ngl"])
    mejor_actual: dict[str, Any] = {
        "ngl": best_ngl,
        "threads": hilos_opt,
        "batch": int(best_ngl_row.get("batch", 512)),
        "ubatch": min(512, int(best_ngl_row.get("batch", 512))),
        "kv": "f16",
        "kv_v": "f16",
        "flash_attn": False,
        "ctx_size": 2048,
        "no_kv_offload": False,
        "poll": perfil_hw.poll_optimo,
        "load_mode": perfil_hw.load_mode_optimo,
        "repack": perfil_hw.repack_optimo,
        "pp_ts": best_ngl_row["pp_ts"],
        "tg_ts": best_ngl_row["tg_ts"],
        "score_bench": best_ngl_row["score_bench"],
    }

    # --- FASE 3: Memoria KV Cache, FlashAttention y -nkvo (solo combinaciones válidas) ---
    soporta_fa = bool(getattr(capacidades, "soporta_flash_attn", False))
    fa_modo_enum = getattr(capacidades, "flash_attn_modo", "") == "enum_on_off_auto"
    fa_off_tok, fa_on_tok = ("off", "on") if fa_modo_enum else ("0", "1")
    ctx_esc = [int(c) for c in (getattr(perfil_barrido, "ctx_escalones", None) or [2048])]
    ctx_obj = max(ctx_esc) if ctx_esc else 2048
    opciones_fa, kv_cands, motivo_fa = evaluar_fa_kv_fn(hw, tamano_gb, min(4096, ctx_obj))
    ranking_kv: list[dict[str, Any]] = []

    if soporta_fa and not presupuesto_agotado():
        notificar(formatear_mensaje_fase(3, f"Probando FlashAttention y KV Cache ({motivo_fa}) en ngl={best_ngl}..."), 0.36)
        # 3a. Comparar FA off vs on con KV f16 (válido siempre)
        if True in opciones_fa and False in opciones_fa:
            filas_fa = ejecutar_bench(
                ["-ngl", str(best_ngl), "-t", str(hilos_opt), "-b", "512", "-ctk", "f16", "-ctv", "f16", "-fa", f"{fa_off_tok},{fa_on_tok}"],
                90,
            )
            ranking_kv.extend(puntuar_filas_bench(filas_fa, hilos_def=hilos_opt, objetivo_scoring=objetivo_sc))

        # 3b. KV cuantizada (K y V explícitos) SIEMPRE con FA=on para evitar combinaciones inválidas
        pares_cuant: list[tuple[str, str]] = []
        for kv_t in kv_cands:
            if kv_t != "f16" and (kv_t, kv_t) not in pares_cuant:
                pares_cuant.append((kv_t, kv_t))
        if getattr(perfil_barrido, "nombre", "rapido") != "rapido":
            for kv_k, kv_v in getattr(perfil_barrido, "kv_pares_asimetricos", []) or []:
                if (kv_k != "f16" or kv_v != "f16") and (kv_k, kv_v) not in pares_cuant:
                    pares_cuant.append((kv_k, kv_v))
        for kv_k, kv_v in pares_cuant:
            if presupuesto_agotado():
                break
            filas_q = ejecutar_bench(
                ["-ngl", str(best_ngl), "-t", str(hilos_opt), "-b", "512", "-fa", fa_on_tok, "-ctk", kv_k, "-ctv", kv_v],
                90,
            )
            ranking_kv.extend(puntuar_filas_bench(filas_q, hilos_def=hilos_opt, objetivo_scoring=objetivo_sc))

        if ranking_kv:
            ranking_kv.sort(key=lambda x: x["score_bench"], reverse=True)
            top_kv = ranking_kv[0]
            if top_kv["score_bench"] >= mejor_actual["score_bench"] * 0.98:
                mejor_actual.update(
                    {
                        "kv": top_kv["kv"],
                        "kv_v": top_kv["kv_v"],
                        "flash_attn": bool(top_kv["flash_attn"]),
                        "pp_ts": top_kv["pp_ts"],
                        "tg_ts": top_kv["tg_ts"],
                        "score_bench": top_kv["score_bench"],
                    }
                )

    # 3c. -nkvo (pesos en GPU, KV en RAM) en equipos con poca VRAM/GTT
    gtt_gb = float(getattr(hw, "gtt_disponible_gb", 0.0) or 0.0)
    vram_justa = best_ngl > 0 and gtt_gb > 0 and tamano_gb > 0 and (tamano_gb >= gtt_gb * 0.60)
    if vram_justa and not presupuesto_agotado():
        notificar(formatear_mensaje_fase(3, "VRAM/GTT ajustada: comprobando -nkvo (KV en RAM, pesos en GPU)..."), 0.44)
        args_nkvo = [
            "-ngl", str(best_ngl), "-t", str(hilos_opt), "-b", "512",
            "-ctk", mejor_actual["kv"], "-ctv", mejor_actual["kv_v"], "-nkvo", "1",
        ]
        if soporta_fa:
            args_nkvo.extend(["-fa", fa_on_tok if mejor_actual["flash_attn"] else fa_off_tok])
        filas_nkvo = ejecutar_bench(args_nkvo, 90)
        rk_nkvo = puntuar_filas_bench(filas_nkvo, hilos_def=hilos_opt, objetivo_scoring=objetivo_sc)
        if rk_nkvo and rk_nkvo[0]["score_bench"] > mejor_actual["score_bench"] * 1.03:
            mejor_actual["no_kv_offload"] = True
            mejor_actual["score_bench"] = rk_nkvo[0]["score_bench"]

    # --- FASE 4: Lotes progresivos (batch / ubatch) ---
    batches = sorted({int(b) for b in (poda_hw.get("batch_sizes") or [512]) if int(b) >= 256})
    if len(batches) > 1 and not presupuesto_agotado():
        notificar(formatear_mensaje_fase(4, f"Afinando tamaño de lote (batch={batches}) progresivamente..."), 0.52)
        args_b = [
            "-ngl", str(best_ngl), "-t", str(hilos_opt),
            "-b", ",".join(str(b) for b in batches),
            "-ctk", mejor_actual["kv"], "-ctv", mejor_actual["kv_v"],
        ]
        if soporta_fa:
            args_b.extend(["-fa", fa_on_tok if mejor_actual["flash_attn"] else fa_off_tok])
        if mejor_actual["no_kv_offload"]:
            args_b.extend(["-nkvo", "1"])
        filas_b = ejecutar_bench(args_b, 90)
        rk_b = puntuar_filas_bench(filas_b, hilos_def=hilos_opt, objetivo_scoring=objetivo_sc)
        if rk_b and rk_b[0]["score_bench"] > mejor_actual["score_bench"]:
            mejor_actual["batch"] = int(rk_b[0]["batch"])
            mejor_actual["ubatch"] = min(512, int(rk_b[0]["batch"]))
            mejor_actual["score_bench"] = rk_b[0]["score_bench"]

    ubatches = sorted(
        {
            int(ub)
            for ub in (poda_hw.get("ubatch_sizes") or [mejor_actual["ubatch"]])
            if 64 <= int(ub) <= int(mejor_actual["batch"])
        }
    )
    if len(ubatches) > 1 and not presupuesto_agotado():
        notificar(
            formatear_mensaje_fase(4, f"Afinando microlote (ubatch={ubatches}) sobre batch={mejor_actual['batch']}..."),
            0.57,
        )
        args_ub = [
            "-ngl", str(best_ngl), "-t", str(hilos_opt),
            "-b", str(mejor_actual["batch"]),
            "-ub", ",".join(str(ub) for ub in ubatches),
            "-ctk", mejor_actual["kv"], "-ctv", mejor_actual["kv_v"],
        ]
        if soporta_fa:
            args_ub.extend(["-fa", fa_on_tok if mejor_actual["flash_attn"] else fa_off_tok])
        if mejor_actual["no_kv_offload"]:
            args_ub.extend(["-nkvo", "1"])
        filas_ub = ejecutar_bench(args_ub, 90)
        rk_ub = puntuar_filas_bench(filas_ub, hilos_def=hilos_opt, objetivo_scoring=objetivo_sc)
        if rk_ub and rk_ub[0]["score_bench"] > mejor_actual["score_bench"]:
            mejor_actual["ubatch"] = int(rk_ub[0]["ubatch"])
            mejor_actual["score_bench"] = rk_ub[0]["score_bench"]

    # --- FASE 5: Escalado progresivo de ventana de contexto con profundidad real (-d) ---
    ctx_opt = min(ctx_esc) if ctx_esc else 2048
    mejor_actual["ctx_size"] = ctx_opt
    escalones_extra = [c for c in sorted(set(ctx_esc)) if c > ctx_opt]
    if escalones_extra and not presupuesto_agotado():
        base_tg = max(0.1, float(mejor_actual.get("tg_ts") or 0.0))
        notificar(formatear_mensaje_fase(5, f"Escalando ventana de contexto progresivamente ({[ctx_opt] + escalones_extra})..."), 0.62)
        for c_val in escalones_extra:
            if presupuesto_agotado():
                break
            depth = max(256, c_val - 256)
            args_ctx = [
                "-ngl", str(best_ngl), "-t", str(hilos_opt),
                "-b", str(mejor_actual["batch"]),
                "-ctk", mejor_actual["kv"], "-ctv", mejor_actual["kv_v"],
                "-d", str(depth),
            ]
            if soporta_fa:
                args_ctx.extend(["-fa", fa_on_tok if mejor_actual["flash_attn"] else fa_off_tok])
            if mejor_actual["no_kv_offload"]:
                args_ctx.extend(["-nkvo", "1"])
            filas_ctx = ejecutar_bench(args_ctx, 90)
            rk_ctx = puntuar_filas_bench(filas_ctx, hilos_def=hilos_opt, objetivo_scoring=objetivo_sc)
            if not rk_ctx:
                notificar(formatear_mensaje_fase(5, f"Corte temprano en ctx={c_val} (memoria/tiempo insuficiente)."), 0.68)
                break
            tg_c = float(rk_ctx[0].get("tg_ts") or 0.0)
            # Para ctx <= 4096 (minimo operativo para contexto largo/RAG), tolerar hasta 40% de caida a profundidad llena;
            # para ventanas grandes (>4096), mantener corte estricto >20%.
            factor_min_vel = 0.60 if c_val <= 4096 else 0.80
            if base_tg > 0.1 and tg_c > 0.0 and tg_c < (base_tg * factor_min_vel):
                umbral_pct = int(round((1.0 - factor_min_vel) * 100))
                notificar(
                    formatear_mensaje_fase(
                        5,
                        f"Corte temprano en ctx={c_val}: velocidad cae >{umbral_pct}% ({tg_c:.1f} vs {base_tg:.1f} tok/s).",
                    ),
                    0.68,
                )
                break
            ctx_opt = c_val
            mejor_actual["ctx_size"] = ctx_opt

    candidatos_finales: list[dict[str, Any]] = [mejor_actual]
    # Segundo candidato solo si ofrece una alternativa real distinta (p. ej. otro ngl o KV/FA)
    for alt in ranking_kv + ranking_ngl:
        alt_cand = {
            "ngl": int(alt["ngl"]),
            "threads": hilos_opt,
            "batch": int(alt.get("batch", mejor_actual["batch"])),
            "ubatch": min(512, int(alt.get("batch", mejor_actual["batch"]))),
            "kv": str(alt.get("kv", "f16")),
            "kv_v": str(alt.get("kv_v", alt.get("kv", "f16"))),
            "flash_attn": bool(alt.get("flash_attn", False)),
            "ctx_size": ctx_opt,
            "no_kv_offload": False,
            "poll": perfil_hw.poll_optimo,
            "load_mode": perfil_hw.load_mode_optimo,
            "repack": perfil_hw.repack_optimo,
            "pp_ts": alt["pp_ts"],
            "tg_ts": alt["tg_ts"],
            "score_bench": alt["score_bench"],
        }
        dedup = _deduplicar_candidatos(candidatos_finales + [alt_cand], soporta_fa=soporta_fa)
        if len(dedup) > len(candidatos_finales):
            candidatos_finales = dedup
        if len(candidatos_finales) >= 2:
            break

    return _deduplicar_candidatos(candidatos_finales, soporta_fa=soporta_fa)
