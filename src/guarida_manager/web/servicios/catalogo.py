# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio de construccion de resumenes de catalogo, especialidades y 3 pilares."""

from __future__ import annotations

from dataclasses import replace
import logging
from pathlib import Path
import re
import shutil
import time
from typing import Any, Optional

from guarida_manager import (
    menu_actions,
    resolver_directorio_embeddings_guarida,
    resolver_directorio_modelos_guarida,
)
from guarida_manager.comun.constantes import PREF_PREFIJO_CAM_FICHA, PREF_PREFIJO_ESP_RESUMEN
from guarida_manager.comparator import ComparadorModelosHardware
from guarida_manager.downloader.models import CatalogoModelos, validar_integridad_gguf_estricta

from guarida_manager.comun.metricas import calcular_pilares_globales
from guarida_manager.comun.serializacion import cargar_json_seguro

logger = logging.getLogger("guarida.web.catalogo")

ESTADOS_DESCARTADOS = frozenset({"descartado", "archivado", "archivado_sin_archivo"})


def es_registro_descartado(reg_m: Optional[dict[str, Any]], en_disco: bool) -> bool:
    """Indica si un modelo sin archivo local esta marcado como descartado/archivado."""
    if en_disco or not isinstance(reg_m, dict):
        return False
    estado = str(reg_m.get("estado") or "").strip().lower()
    motivo = str(reg_m.get("motivo_descarte") or "").strip()
    return estado in ESTADOS_DESCARTADOS or bool(motivo)


def parsear_desglose_y_args(opt: Optional[dict[str, Any]]) -> tuple[Optional[dict[str, Any]], Optional[Any]]:
    """Extrae de forma segura `precision_desglose_json` y `extra_args_json`."""
    if not isinstance(opt, dict):
        return None, None
    desglose = cargar_json_seguro(opt.get("precision_desglose_json"), defecto=None)
    if desglose is not None and not isinstance(desglose, dict):
        desglose = None
    extra_args = cargar_json_seguro(opt.get("extra_args_json"), defecto=None)
    return desglose, extra_args


def construir_resumen_especialidades(
    perfil: dict[str, Any],
    modelo_id: str,
    capa: Optional[str] = None,
) -> dict[str, Any]:
    """Compacta el perfil radar SQLite en los mapas que consumen las tarjetas UI."""
    radar = perfil.get("radar") or {}
    res: dict[str, Any] = {
        "modelo_id": modelo_id,
        "score_global": perfil.get("score_global", 0.0),
        "especialidades_evaluadas": perfil.get("especialidades_evaluadas", 0),
        "especialidades_totales": perfil.get("especialidades_totales", 16),
        "mejores_especialidades": perfil.get("mejores_especialidades") or [],
        "especialidades_scores": {
            k: float(v["score"])
            for k, v in radar.items()
            if isinstance(v, dict) and v.get("score") is not None
        },
        "especialidades_latencias": {
            k: float(v["latencia_s"])
            for k, v in radar.items()
            if isinstance(v, dict) and v.get("latencia_s") is not None
        },
        "especialidades_tok_s": {
            k: float(v["tokens_por_seg"])
            for k, v in radar.items()
            if isinstance(v, dict) and v.get("tokens_por_seg") is not None
        },
        "especialidades_temps": {
            k: float(v["temperatura"])
            for k, v in radar.items()
            if isinstance(v, dict) and v.get("temperatura") is not None
        },
    }
    if capa is not None:
        res["capa"] = capa
    return res


def obtener_resumen_especialidades_modelo(
    cache: Any,
    modelo_id: str,
    almacen: Any = None,
) -> tuple[Optional[dict[str, Any]], Any]:
    """Lee el resumen de 16 especialidades desde cache o SQLite, devolviendo `(resumen, almacen)`."""
    claves_req = (
        "especialidades_scores",
        "especialidades_latencias",
        "especialidades_tok_s",
        "especialidades_temps",
    )
    res = cache.obtener_preferencia(f"{PREF_PREFIJO_ESP_RESUMEN}{modelo_id}", None)
    if (
        isinstance(res, dict)
        and res.get("especialidades_evaluadas")
        and all(isinstance(res.get(k), dict) for k in claves_req)
    ):
        return res, almacen
    try:
        from guarida_manager.evaluacion.especialidades import AlmacenMetricasEspecialidades

        if almacen is None:
            almacen = AlmacenMetricasEspecialidades()
        perfil = almacen.obtener_perfil_modelo(modelo_id)
        if perfil.get("especialidades_evaluadas", 0) > 0:
            resumen = construir_resumen_especialidades(perfil, modelo_id)
            cache.guardar_preferencia(f"{PREF_PREFIJO_ESP_RESUMEN}{modelo_id}", resumen)
            return resumen, almacen
    except Exception as exc:
        logger.debug(f"No se pudo leer resumen de especialidades para '{modelo_id}': {exc}")
    return None, almacen


def calcular_score_y_pilares_modelo(
    modelo_id: str,
    categoria: str,
    opt: Optional[dict[str, Any]],
    desglose_opt: Optional[dict[str, Any]],
    esp_res: Optional[dict[str, Any]],
) -> tuple[Optional[float], Optional[float], Optional[dict[str, Optional[float]]]]:
    """Devuelve `(score_general_efectivo, score_general_base, pilares_globales)` de forma segura."""
    score_base = opt.get("score_general") if isinstance(opt, dict) else None
    score_eff = score_base
    if not isinstance(opt, dict) or categoria == "embedding":
        return score_eff, score_base, None
    try:
        pilares = calcular_pilares_globales(
            desglose_precision=desglose_opt,
            especialidades_scores=(esp_res or {}).get("especialidades_scores"),
            tok_s_medido=opt.get("tok_s_medido"),
        )
        n_pil = sum(
            1
            for k in ("fiabilidad_obediencia", "estructura_decision", "viabilidad_operativa")
            if pilares.get(k) is not None
        )
        if n_pil >= 2 and pilares.get("score_3pilares") is not None:
            score_eff = pilares["score_3pilares"]
        return score_eff, score_base, pilares
    except Exception as exc:
        logger.debug(f"No se pudieron calcular pilares globales para '{modelo_id}': {exc}")
        return score_eff, score_base, None


def listar_catalogo_modelos_ctrl(ctrl: Any) -> list[dict[str, Any]]:
    """Lista todos los modelos del catálogo con evaluación hardware, cumplimiento legal y afinamiento."""
    if ctrl._catalogo_cache is not None:
        return ctrl._catalogo_cache
    from guarida_manager.tuning.scoring import EvaluadorScoring
    hw = ctrl._obtener_hw()
    loc_cfg = ctrl.obtener_config_idioma_normativa()
    region_str = loc_cfg["region_normativa"]
    locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}
    ctrl._hidratar_modelos_locales_en_catalogo(locales)
    from guarida_manager.comun.repositorio_sql import listar_estados_modelos

    estados_reg = listar_estados_modelos(ctrl.cache)
    descartados_remotos = {
        mid: reg
        for mid, reg in estados_reg.items()
        if es_registro_descartado(reg, mid in locales)
    }
    if descartados_remotos:
        ctrl._hidratar_modelos_locales_en_catalogo(descartados_remotos)
    catalogo = []
    for mod in list(CatalogoModelos.MODELOS.values()):
        ev = ComparadorModelosHardware.evaluar_modelo_completo(
            mod.id, mod.tamano_gb, hw, ctrl.cache
        )
        viable_hw, motivo_inviable = ComparadorModelosHardware.evaluar_viabilidad_hardware(
            mod.tamano_gb, hw
        )
        opt = ctrl.cache.obtener_configuracion_optima(mod.id, hw.hash_hardware)
        loc = locales.get(mod.id)
        reg_m = estados_reg.get(mod.id) or {}
        es_descartado = es_registro_descartado(reg_m, loc is not None)
        cump = ctrl._evaluar_cumplimiento_modelo(mod, region_str)
        desglose_opt, extra_args_opt = parsear_desglose_y_args(opt)
        perfil_cap = (
            EvaluadorScoring.construir_perfil_capacidades(
                desglose_opt,
                score_general=opt.get("score_general"),
                tok_s=opt.get("tok_s_medido"),
                ttft_ms=(desglose_opt or {}).get("ttft_p50_ms"),
            )
            if opt
            else None
        )
        with ctrl._lock_calibracion:
            hist_mod = [
                dict(h)
                for h in reversed(ctrl._calibracion_historial)
                if h.get("modelo_id") == mod.id
            ][:10]
        esp_res = ctrl._obtener_resumen_especialidades_modelo(mod.id)
        score_gen_opt, score_gen_base, pilares_globales = calcular_score_y_pilares_modelo(
            modelo_id=mod.id,
            categoria=mod.categoria,
            opt=opt,
            desglose_opt=desglose_opt,
            esp_res=esp_res,
        )
        catalogo.append(
            {
                "id": mod.id,
                "nombre_legible": mod.nombre_legible,
                "categoria": mod.categoria,
                "cuantizacion": mod.cuantizacion,
                "formato": getattr(mod, "formato", "gguf"),
                "tamano_gb": mod.tamano_gb,
                "idiomas_destacados": mod.idiomas_destacados,
                "es_sin_censura": bool(mod.es_sin_censura),
                "cumplimiento": cump,
                "descripcion": mod.descripcion,
                "en_disco": loc is not None,
                "descartado": es_descartado,
                "motivo_descarte": str(reg_m.get("motivo_descarte") or ""),
                "ruta_local": loc.get("ruta_local", "") if loc else "",
                "tamano_mb": loc.get("tamano_mb") if loc else None,
                "tok_s_estimado": ev.tok_s_estimado,
                "es_medido_real": ev.es_medido_real,
                "clasificacion_chat": ev.clasificacion_chat,
                "clasificacion_coding": ev.clasificacion_coding,
                "estrategia_vram": ev.estrategia_vram,
                "vram_requerida_4k_gb": ev.vram_requerida_4k_gb,
                "viable_hardware": bool(viable_hw),
                "motivo_inviable": motivo_inviable,
                "perfil_capacidades": perfil_cap,
                "cam_ficha": ctrl.cache.obtener_preferencia(
                    f"{PREF_PREFIJO_CAM_FICHA}{mod.id}_{hw.hash_hardware}", None
                ),
                "especialidades_resumen": esp_res,
                "pilares_globales": pilares_globales,
                "afinamiento_historial": hist_mod,
                "afinamiento": (
                    {
                        "n_gpu_layers": opt.get("n_gpu_layers", 0),
                        "ctx_size": opt.get("ctx_size", 4096),
                        "batch_size": opt.get("batch_size", 512),
                        "ubatch_size": opt.get("ubatch_size"),
                        "kv_cache_tipo": opt.get("kv_cache_tipo", "f16"),
                        "flash_attn": opt.get("flash_attn"),
                        "extra_args": extra_args_opt,
                        "tok_s_medido": opt.get("tok_s_medido", 0.0),
                        "gtt_pico_mb": opt.get("gtt_pico_mb"),
                        "threads": opt.get("threads"),
                        "fecha_afinamiento": opt.get("fecha_afinamiento"),
                        "nota": opt.get("motivo_descarte_o_nota"),
                        "precision_pct": opt.get("precision_pct"),
                        "score_general": score_gen_opt,
                        "score_general_base": score_gen_base,
                        "precision_desglose": desglose_opt,
                    }
                    if opt
                    else None
                ),
            }
        )
    ctrl._catalogo_cache = catalogo
    return catalogo


def importar_modelo_gguf_local_ctrl(
    ctrl: Any,
    ruta_origen: str,
    nombre_legible: str = "",
    categoria: str = "chat",
    copiar: bool = True,
) -> dict[str, Any]:
    """Valida e importa manualmente un archivo .gguf descargado en el equipo al catálogo local."""
    raw_ruta = str(ruta_origen or "").strip().strip('"').strip("'")
    if not raw_ruta:
        raise ValueError("Debes indicar o seleccionar la ruta del archivo .gguf.")
    src = Path(raw_ruta).expanduser()
    if not src.exists() or not src.is_file():
        raise ValueError(f"No se encontró el archivo '{raw_ruta}'.")
    if src.suffix.lower() != ".gguf":
        raise ValueError("Solo se admiten archivos con extensión .gguf.")

    nombre_arch = src.name
    nombre_low = nombre_arch.lower()
    if nombre_low.startswith(("mmproj", "imatrix", "mtp-", "dflash")):
        raise ValueError(
            f"'{nombre_arch}' es un archivo auxiliar (mmproj/imatrix/mtp/dflash) y no puede importarse como modelo independiente."
        )

    es_valido, motivo = validar_integridad_gguf_estricta(src)
    if not es_valido:
        raise ValueError(f"El archivo .gguf no es válido o está incompleto: {motivo}")

    cat_norm = str(categoria or "chat").strip().lower()
    if cat_norm not in ("chat", "coder", "reasoning", "redaccion", "uncensored", "embedding", "clinico", "vision"):
        cat_norm = "chat"

    dir_destino_mod = (
        resolver_directorio_embeddings_guarida()
        if cat_norm == "embedding"
        else resolver_directorio_modelos_guarida()
    )
    dir_destino_mod.mkdir(parents=True, exist_ok=True)
    src_res = src.resolve()
    dir_mods_res = dir_destino_mod.resolve()
    ya_en_bunker = src_res.parent == dir_mods_res

    if copiar and not ya_en_bunker:
        destino = dir_mods_res / nombre_arch
        tam_bytes = src_res.stat().st_size
        libre_bytes = shutil.disk_usage(dir_mods_res).free
        if libre_bytes < tam_bytes + 100 * 1024 * 1024:
            raise ValueError(
                f"Espacio insuficiente en '{dir_mods_res}': disponibles {libre_bytes / (1024**3):.2f} GB, "
                f"necesarios {(tam_bytes / (1024**3)) + 0.1:.2f} GB. Desmarca 'Copiar a datos/models/' para vincularlo sin duplicar."
            )
        if destino.exists() and destino.resolve() != src_res:
            slug_extra = re.sub(r"[^a-z0-9_-]+", "-", src.stem.lower()).strip("-") or "modelo"
            destino = dir_mods_res / f"{slug_extra}_{int(time.time())}.gguf"
        shutil.copy2(src_res, destino)
        ruta_final = destino.resolve()
    else:
        ruta_final = src_res

    slug = re.sub(r"[^a-z0-9._-]+", "-", src.stem.lower()).strip("-.") or "modelo-gguf"
    mod_id = slug if slug.startswith("local-") else f"local-{slug}"
    if mod_id in CatalogoModelos.MODELOS:
        mod_existente = CatalogoModelos.MODELOS[mod_id]
        if Path(getattr(mod_existente, "filename", "")).name != ruta_final.name:
            mod_id = f"{mod_id}-{int(time.time()) % 10000}"

    tam_mb = round(ruta_final.stat().st_size / (1024.0 * 1024.0), 2)
    tam_gb = round(tam_mb / 1024.0, 2)
    nombre_final = str(nombre_legible or "").strip() or src.stem

    with ctrl.cache.sesion() as conn:
        conn.execute(
            """
            INSERT INTO modelos (id, repo_hf, filename, ruta_local, estado)
            VALUES (?, ?, ?, ?, 'descargado')
            ON CONFLICT(id) DO UPDATE SET
                ruta_local = excluded.ruta_local,
                filename = excluded.filename,
                estado = 'descargado',
                motivo_descarte = NULL;
            """,
            (mod_id, f"local/{nombre_final}", ruta_final.name, str(ruta_final)),
        )

    locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}
    ctrl._hidratar_modelos_locales_en_catalogo(locales)
    if mod_id in CatalogoModelos.MODELOS:
        CatalogoModelos.MODELOS[mod_id] = replace(
            CatalogoModelos.MODELOS[mod_id],
            nombre_legible=nombre_final,
            categoria=cat_norm,
            tamano_gb=tam_gb or 0.1,
        )
    ctrl._invalidar_caches_modelos()
    ctrl._consola(f"Modelo GGUF '{mod_id}' ({tam_gb:.2f} GB) importado desde {ruta_final}", "DESCARGA")
    return {
        "id": mod_id,
        "nombre_legible": nombre_final,
        "categoria": cat_norm,
        "ruta_local": str(ruta_final),
        "tamano_gb": tam_gb,
    }


def archivar_modelo_descartado_ctrl(
    ctrl: Any, modelo_id: str, motivo: str = ""
) -> dict[str, Any]:
    """Guarda métricas/configuración en SQLite y elimina el .gguf del disco para liberar espacio."""
    from guarida_manager.downloader.models import DescargadorModelos

    mid = str(modelo_id or "").strip()
    if not mid:
        raise ValueError("Se requiere 'modelo_id'.")

    if ctrl.modelo_activo_id == mid:
        ctrl.detener_motor()

    locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}
    mb_liberados = 0.0
    ruta_loc = ""
    if mid in locales:
        ruta_loc = str(locales[mid].get("ruta_local") or "")
        mb_liberados = float(locales[mid].get("tamano_mb") or 0.0)
        if not ctrl.cache.obtener_modelo(mid):
            from guarida_manager.cache import ModeloRegistro

            def_m = CatalogoModelos.obtener_modelo(mid)
            ctrl.cache.guardar_modelo(
                ModeloRegistro(
                    id=mid,
                    repo_hf=def_m.repo_hf if def_m else "local",
                    filename=def_m.filename if def_m else Path(ruta_loc).name,
                    ruta_local=ruta_loc,
                    estado="descargado",
                    motivo_descarte=motivo or None,
                )
            )

    if motivo and ctrl.cache.obtener_modelo(mid):
        with ctrl.cache.sesion() as conn:
            conn.execute("UPDATE modelos SET motivo_descarte = ? WHERE id = ?;", (motivo, mid))

    ok = DescargadorModelos(gestor_cache=ctrl.cache).archivar_modelo_sin_archivo(mid)
    if not ok and ruta_loc:
        p = Path(ruta_loc)
        if p.is_file():
            try:
                p.unlink()
                ok = True
            except OSError:
                pass

    ctrl._invalidar_caches_modelos()
    ctrl._consola(
        f"Modelo '{mid}' archivado en SQLite ({round(mb_liberados, 1)} MB liberados del disco).",
        "LIMPIEZA",
    )
    return {
        "ok": bool(ok),
        "modelo_id": mid,
        "mb_liberados": round(mb_liberados, 1),
        "estado": "archivado_sin_archivo",
    }


def obtener_precision_modelo_activo_ctrl(
    ctrl: Any, modelo_id: Optional[str], fuentes_turno: list[dict[str, Any]]
) -> dict[str, Any]:
    """Obtiene la precisión calibrada del modelo activo, su desglose y avisos de ajuste fino."""
    import json

    precision_pct: Optional[float] = None
    score_general: Optional[float] = None
    desglose_db: Optional[dict[str, Any]] = None

    if modelo_id:
        try:
            hw = ctrl._obtener_hw()
            opt = ctrl.cache.obtener_configuracion_optima(modelo_id, hw.hash_hardware)
            if isinstance(opt, dict):
                if opt.get("precision_pct") is not None:
                    precision_pct = float(opt["precision_pct"])
                if opt.get("score_general") is not None:
                    score_general = float(opt["score_general"])
                if opt.get("precision_desglose_json"):
                    try:
                        parsed = json.loads(opt["precision_desglose_json"])
                        if isinstance(parsed, dict):
                            desglose_db = parsed
                    except Exception as _exc_ign:
                        logger.debug("Excepcion controlada en catalogo.py: %s", _exc_ign)
        except Exception:
            opt = None

        if precision_pct is None:
            try:
                hw_prec = ctrl._obtener_hw()
                with ctrl.cache.sesion() as conn:
                    fila = conn.execute(
                        """
                        SELECT bc.precision_pct
                        FROM bench_configs bc
                        JOIN bench_sesiones bs ON bc.sesion_id = bs.id
                        WHERE bs.modelo_id = ? AND bs.hash_hardware = ? AND bc.estado = 'ok' AND bc.precision_pct IS NOT NULL
                        ORDER BY bc.score DESC
                        LIMIT 1;
                        """,
                        (modelo_id, hw_prec.hash_hardware),
                    ).fetchone()
                    if fila and fila["precision_pct"] is not None:
                        precision_pct = float(fila["precision_pct"])
            except Exception as _exc_ign:
                logger.debug("Excepcion controlada en catalogo.py: %s", _exc_ign)

    ajuste = ctrl.obtener_ajuste_fino()
    top_rel = fuentes_turno[0].get("relevancia") if fuentes_turno else None
    desglose_cache = getattr(ctrl, "_precision_desglose_cache", {})
    desglose = desglose_db or (desglose_cache.get(modelo_id) if modelo_id else None)
    return {
        "modelo_pct": round(float(precision_pct), 1) if precision_pct is not None else None,
        "score_general": round(float(score_general), 1) if score_general is not None else None,
        "calibrada": precision_pct is not None,
        "modelo_id": modelo_id,
        "fuentes_citadas": len(fuentes_turno),
        "top_relevancia_rag": round(float(top_rel), 2) if isinstance(top_rel, (int, float)) else None,
        "desglose": desglose,
        "ajuste_fino_modificado": bool(ajuste.get("modificado_manual")),
        "aviso_precision": ajuste.get("aviso_precision") or "",
    }


def obtener_analitica_laboratorio_ctrl(
    ctrl: Any,
    modelo_id: Optional[str] = None,
    sesion_id: Optional[str] = None,
    cliente_disponible_fn: Optional[Any] = None,
) -> dict[str, Any]:
    """Devuelve métricas globales de afinamiento, precisión, frentes de Pareto y contexto del búnker."""
    from guarida_manager.tuning.informes import GeneradorInformesTuning

    hw = ctrl._obtener_hw()
    gen = GeneradorInformesTuning(gestor_cache=ctrl.cache)
    analitica = gen.obtener_analitica_global(
        modelo_id=modelo_id or None,
        sesion_id=sesion_id or None,
        hw=hw,
    )

    total_proy = len(ctrl.listar_proyectos())
    total_docs = 0
    total_nodos = 0
    with ctrl.cache.sesion_proyectos() as conn:
        try:
            total_docs = int(conn.execute("SELECT COUNT(*) FROM documentos_proyecto;").fetchone()[0])
            total_nodos = int(conn.execute("SELECT COUNT(*) FROM nodos_ast;").fetchone()[0])
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en catalogo.py: %s", _exc_ign)
    hechos_activos = len(ctrl.proyectos.obtener_hechos_activos())
    cli_ok = bool(cliente_disponible_fn(ctrl.cliente)) if callable(cliente_disponible_fn) else False

    analitica["estado_bunker"] = {
        "cpu": getattr(hw, "modelo_cpu", "") or getattr(hw, "cpu_nombre", "CPU local"),
        "ram_gb": round(float(getattr(hw, "ram_total_gb", 0.0) or 0.0), 1),
        "gpu": getattr(hw, "nombre_gpu_principal", "") or getattr(hw, "tipo_gpu_principal", "Integrada / CPU"),
        "gtt_gb": round(float(getattr(hw, "gtt_disponible_gb", 0.0) or 0.0), 1),
        "proyectos": total_proy,
        "documentos": total_docs,
        "nodos_ast": total_nodos,
        "hechos_memoria": hechos_activos,
        "modelo_activo": ctrl.modelo_activo_id,
        "servidor_activo": bool(ctrl.gestor_server.esta_activo() or cli_ok),
    }

    comp_bd = analitica.get("comparativa_ast")
    if comp_bd:
        analitica["comparativa_ast_efectiva"] = {**comp_bd, "origen": "medido_equipo"}
    else:
        analitica["comparativa_ast_efectiva"] = {
            "prompt_tokens_baseline": 8285,
            "prompt_tokens_arbol": 4444,
            "ahorro_tokens_pct": 46.4,
            "latencia_baseline_ms": 126260.0,
            "latencia_arbol_ms": 79850.0,
            "speedup_x": 1.58,
            "cache_hit_baseline_pct": 26.9,
            "cache_hit_arbol_pct": 54.1,
            "calidad_baseline_pct": 82.0,
            "calidad_arbol_pct": 94.0,
            "origen": "referencia_adr0015",
        }
    return analitica


def hidratar_modelos_locales_en_catalogo_ctrl(
    ctrl: Any, locales: dict[str, dict[str, Any]]
) -> None:
    """Rehidrata en CatalogoModelos.MODELOS los modelos remotos/personalizados presentes en disco/SQLite."""
    from guarida_manager.downloader.models import DefinicionModeloCatalogo

    for mid, loc in locales.items():
        if mid in CatalogoModelos.MODELOS:
            continue
        repo_hf = str(loc.get("repo_hf") or "local").strip()
        ruta_local = str(loc.get("ruta_local") or "").strip()
        filename = str(loc.get("filename") or (Path(ruta_local).name if ruta_local else mid)).strip()
        tam_mb = float(loc.get("tamano_mb") or 0.0)
        tam_gb = round(tam_mb / 1024.0, 2) if tam_mb > 0 else 1.0
        low = f"{mid} {repo_hf} {filename}".lower()
        es_uncensored = any(k in low for k in ("uncensored", "abliterated", "heretic", "dolphin"))
        if ctrl._es_modelo_embedding(mid):
            cat = "embedding"
        elif es_uncensored:
            cat = "uncensored"
        elif "coder" in low:
            cat = "coder"
        else:
            cat = "chat"
        cuant = "Q4_K_M"
        for q_tok in ("Q8_0", "Q6_K", "Q5_K_M", "Q5_K_S", "Q4_K_M", "Q4_K_S", "Q3_K_M", "Q2_K"):
            if q_tok.lower() in low:
                cuant = q_tok
                break
        nombre_base = repo_hf.split("/")[-1] if "/" in repo_hf else filename.rsplit(".", 1)[0]
        CatalogoModelos.MODELOS[mid] = DefinicionModeloCatalogo(
            id=mid,
            nombre_legible=f"{nombre_base} ({cuant})",
            categoria=cat,
            cuantizacion=cuant,
            idiomas_destacados="multilingüe",
            repo_hf=repo_hf,
            filename=filename,
            tamano_gb=tam_gb,
            ram_minima_gb=round(tam_gb + 1.5, 2),
            ram_recomendada_gb=round(tam_gb + 3.0, 2),
            licencia="Desconocida",
            training_summary_url=None,
            copyright_compliant=True,
            es_sin_censura=es_uncensored,
            descripcion=f"Modelo local importado ({repo_hf}).",
            formato="safetensors" if filename.lower().endswith(".safetensors") else "gguf",
        )
