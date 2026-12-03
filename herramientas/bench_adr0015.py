"""Benchmark empírico comparativo realista: ADR 0014 baseline vs ADR 0014 + ADR 0015 (M1–M4 + KV-preserving).

Usa un corpus real de GuarIdA, 20 hechos agrupados en 5 sujetos, salida de herramienta en T2,
prefetch JIT en T3, servidor único con --slot-save-path, warmup previo y 2 rondas alternadas (A->B, B->A).
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ / "src"))

from guarida_manager.cache import GestorCache
from guarida_manager.chat import ensamblar_mensajes_cache_aware
from guarida_manager.contexto_adaptativo import (
    ControladorPresupuestoContexto,
    ElementoContexto,
    EstadoCacheSesion,
)
from guarida_manager.engine import AdaptadorLlamaServer, LlamaServerConfig
from guarida_manager.proyectos import GestorProyectos

BIN_PATH = Path(
    r"C:\Users\ydalgo\.gemini\antigravity\brain\f6a4a12f-b7c0-4bb2-9a6b-bf83b1e9ec10\scratch\f4_lab\llama_latest\llama-server.exe"
)
MOD_PATH = Path(
    r"C:\Users\ydalgo\.gemini\antigravity\brain\f6a4a12f-b7c0-4bb2-9a6b-bf83b1e9ec10\scratch\f4_lab\models\Qwen3-4B-Q4_K_M.gguf"
)

PROMPT_SISTEMA = (
    "Eres un asistente técnico de arquitectura Python conciso y preciso. "
    "Responde únicamente basándote en el contexto proporcionado."
)

TURNOS = [
    "Explica cómo EstadoCacheSesion mantiene la caché KV y deduplica bloques RAG en contexto_adaptativo.py. /no_think",
    "Analiza cómo DestiladorMemoriaL1 compacta ficha_l1 y qué indica la salida de herramienta adjunta. /no_think",
    "Resume cómo ControladorPresupuestoContexto y ColaTrabajosPrioritarios coordinan el presupuesto y el prefetch en contexto_adaptativo.py. /no_think",
]

ARCHIVOS_CORPUS = [
    RAIZ / "src" / "guarida_manager" / "contexto_adaptativo.py",
    RAIZ / "src" / "guarida_manager" / "destilador_memoria.py",
    RAIZ / "src" / "guarida_manager" / "cola_contexto.py",
    RAIZ / "src" / "guarida_manager" / "reranker_routing.py",
    RAIZ / "src" / "guarida_manager" / "indice_hibrido.py",
    RAIZ / "src" / "guarida_manager" / "arbol_nodos.py",
    RAIZ / "docs" / "adr" / "0015-optimizacion-adaptativa-contexto-y-memoria.md",
]


def _construir_elementos_herramienta_t2() -> list[ElementoContexto]:
    elementos: list[ElementoContexto] = []
    for i in range(1, 21):
        elementos.append(
            ElementoContexto(
                clave_dedup=f"log_paso_{i}",
                contenido=f"[DEBUG] Verificando chunk #{i:02d} del índice local; hash comprobado sin anomalías en lote {i}.",
                categoria="descartable",
            )
        )
    resumenes_activos = [
        "ERROR_MENOR: 2 bloques duplicados detectados en historial RAG previo.",
        "METRICA: Ficha L1 consolidada v1 con 20 hechos en 5 sujetos.",
        "TAREA_ACTIVA: Reducir prompt_n en Turno 2 y preservar prefijo KV.",
        "BUDGET: Presupuesto RAG asignado para consulta de complejidad media.",
        "PREFETCH: Cola P0-P4 lista para precargar contexto_adaptativo.py.",
    ]
    for idx, texto in enumerate(resumenes_activos, start=1):
        elementos.append(
            ElementoContexto(
                clave_dedup=f"resultado_activo_{idx}",
                contenido=texto,
                categoria="tarea_activa",
            )
        )
    return elementos


def _preparar_repo_real(base_dir: Path) -> tuple[GestorCache, GestorProyectos, str]:
    repo_dir = base_dir / "repo_real"
    repo_dir.mkdir(parents=True, exist_ok=True)
    for src in ARCHIVOS_CORPUS:
        if src.is_file():
            shutil.copy2(src, repo_dir / src.name)

    cache = GestorCache(
        ruta_base_datos=base_dir / "guarida_bench.db",
        ruta_db_sesiones=base_dir / "sesiones_bench.db",
        ruta_db_proyectos=base_dir / "proyectos_bench.db",
    )
    gestor = GestorProyectos(gestor_cache=cache)
    proyecto = gestor.crear_proyecto("guarida-core-bench", repo_dir, proyecto_id="p_bench_real")
    gestor.escanear_e_indexar_proyecto(proyecto.id)

    hechos_demo = [
        ("motor_inferencia", "binario", "llama-server b12823 con backend Vulkan en Perfil B"),
        ("motor_inferencia", "kv_slot", "id_slot=0 con cache_prompt=True y --cache-reuse 256"),
        ("motor_inferencia", "spec_decoding", "--spec-type ngram-mod en perfil de código"),
        ("motor_inferencia", "carga_windows", "-lm none en Windows con GPU/GTT compartida"),
        ("memoria_l1", "formato", "Una línea compacta por sujeto deduplicada y acotada por presupuesto"),
        ("memoria_l1", "umbral", "Consolidación automática en segundo plano cada 5 hechos o al cerrar"),
        ("memoria_l1", "versionado", "Incremento idempotente solo cuando cambia hash_hechos"),
        ("memoria_l1", "zona_2", "Cambios en Zona 2 no invalidan Zona 1 (prefix_version)"),
        ("contexto_rag", "indice", "Búsqueda híbrida BM25/léxica + RRF sobre nodos AST y Markdown"),
        ("contexto_rag", "presupuesto", "ControladorPresupuestoContexto asigna 512/1500/3000/6000 tokens"),
        ("contexto_rag", "reranker", "RerankerDeterminista reordena pool 2*top_k por solapamiento léxico"),
        ("contexto_rag", "kv_dedup", "filtrar_rag_ya_en_kv omite bloques ya cacheados en el slot"),
        ("seguridad", "offline", "Operación 100% local sin telemetría ni llamadas externas"),
        ("seguridad", "exclusiones", "Ignora .env, claves privadas y rutas fuera del repositorio"),
        ("seguridad", "integridad", "Verificación SHA-256 de binarios y modelos descargados"),
        ("seguridad", "licencia", "Distribución libre bajo GNU GPL-3.0"),
        ("hardware_perfil_b", "cpu", "Intel Core i5-1135G7 4C/8T con threads=4 y tb=8"),
        ("hardware_perfil_b", "igpu", "Intel Iris Xe Graphics Vulkan0 con 15,82 GB GTT compartida"),
        ("hardware_perfil_b", "ctx_default", "Ventana por defecto ctx_size=4096 con batch=512 y ubatch=512"),
        ("hardware_perfil_b", "flash_attn", "Desactivado por defecto cuando hay holgura de memoria en Iris Xe"),
    ]
    for sujeto, predicado, objeto in hechos_demo:
        gestor.registrar_hecho(
            sujeto=sujeto,
            predicado=predicado,
            objeto=objeto,
            proyecto_id=proyecto.id,
        )
    gestor.consolidar_ficha_l1(proyecto_id=proyecto.id, motivo="benchmark")
    return cache, gestor, proyecto.id


def _esperar_servidor(motor: AdaptadorLlamaServer, timeout_s: float = 45.0) -> None:
    inicio = time.perf_counter()
    while time.perf_counter() - inicio < timeout_s:
        if motor.cliente.esta_disponible(timeout=1.0):
            return
        time.sleep(0.4)
    raise TimeoutError("llama-server no respondió en el tiempo esperado.")


def _ejecutar_escenario(
    nombre: str,
    motor: AdaptadorLlamaServer,
    gestor: GestorProyectos,
    proyecto_id: str,
    usar_adr0015: bool,
) -> dict[str, Any]:
    motor.borrar_slot(0)
    historial: list[dict[str, str]] = []
    controlador = ControladorPresupuestoContexto() if usar_adr0015 else None
    estado_cache = EstadoCacheSesion(session_id=f"bench-{nombre}") if usar_adr0015 else None
    elementos_herr = _construir_elementos_herramienta_t2()
    prefetch_hits = 0

    if usar_adr0015:
        gestor.prefetch_contexto_archivo(
            proyecto_id=proyecto_id,
            ruta_archivo="contexto_adaptativo.py",
            asincrono=False,
        )

    turnos_metrics: list[dict[str, Any]] = []
    for idx, pregunta in enumerate(TURNOS, start=1):
        t0 = time.perf_counter()
        bloque_herr = ""

        if usar_adr0015 and controlador is not None and estado_cache is not None:
            tokens_hist_est = sum(
                max(1, len(m.get("content", "")) // 4)
                for m in estado_cache.obtener_historial_kv()
            )
            decision_ruta = gestor.enrutador.decidir(
                consulta=pregunta,
                modo="codigo",
                memoria_libre_mb=6144,
                historial_turnos=len(historial),
            )
            decision_presupuesto = controlador.evaluar_presupuesto(
                consulta=pregunta,
                ctx_disponible_tokens=4096,
                tokens_historial_est=tokens_hist_est,
            )

            ctx_rag = ""
            if idx == 3:
                jit = gestor.recuperar_just_in_time(
                    proyecto_id=proyecto_id,
                    consulta=pregunta,
                    clave_archivo="contexto_adaptativo.py",
                    presupuesto_tokens=decision_presupuesto.presupuesto_tokens_rag,
                )
                if jit and jit.get("origen") == "prefetch_cache":
                    prefetch_hits += 1
                    ctx_rag = str(jit.get("contexto") or "")

            if not ctx_rag:
                ctx_rag, _fuentes = gestor.buscar_contexto_hibrido(
                    proyecto_id=proyecto_id,
                    consulta=pregunta,
                    top_k=min(decision_ruta.top_k_sugerido, 3),
                    presupuesto_tokens=decision_presupuesto.presupuesto_tokens_rag,
                    decision_presupuesto=decision_presupuesto,
                )

            ctx_rag, _omitidos_kv = estado_cache.filtrar_rag_ya_en_kv(ctx_rag)

            if idx == 2:
                podados = controlador.podar_salidas_herramientas(
                    elementos_herr, presupuesto_tokens=160
                )
                bloque_herr = "\n".join(el.contenido for el in podados)

            ctx_memoria = gestor.formatear_contexto_memoria_canonica(
                proyecto_id=proyecto_id,
                preferir_ficha_l1=True,
            )
            estado_cache.registrar_prefijo(PROMPT_SISTEMA, ctx_memoria)
            historial_envio = estado_cache.obtener_historial_kv()
            max_tokens = min(120, decision_ruta.max_tokens)
        else:
            ctx_rag, _fuentes = gestor.buscar_contexto_hibrido(
                proyecto_id=proyecto_id,
                consulta=pregunta,
                top_k=5,
            )
            if idx == 2:
                bloque_herr = "\n".join(el.contenido for el in elementos_herr)
            ctx_memoria = gestor.formatear_contexto_memoria_canonica(
                proyecto_id=proyecto_id,
                preferir_ficha_l1=False,
            )
            historial_envio = historial
            max_tokens = 120

        partes_usr: list[str] = []
        if ctx_rag:
            partes_usr.append(f"Contexto recuperado:\n{ctx_rag}")
        if bloque_herr:
            partes_usr.append(f"Salida herramienta:\n{bloque_herr}")
        partes_usr.append(f"Pregunta:\n{pregunta}")
        prompt_usuario = "\n\n".join(partes_usr)

        if usar_adr0015 and estado_cache is not None:
            tokens_extra = max(1, (len(PROMPT_SISTEMA) + len(ctx_memoria) + len(prompt_usuario)) // 3) + max_tokens
            estado_cache.compactar_si_necesario(tokens_extra_est=tokens_extra, ctx_size=4096)
            historial_envio = estado_cache.obtener_historial_kv()

        mensajes = ensamblar_mensajes_cache_aware(
            prompt_sistema=PROMPT_SISTEMA,
            ctx_memoria=ctx_memoria,
            historial_previo=historial_envio,
            prompt_usuario_final=prompt_usuario,
        )

        resp = motor.completar_chat(
            mensajes=mensajes,
            temperatura=0.0,
            max_tokens=max_tokens,
            id_slot=0,
            cache_prompt=True,
        )
        wall_ms = (time.perf_counter() - t0) * 1000.0
        timings = resp.get("timings", {})
        contenido = (
            resp.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
        )
        prompt_n = int(timings.get("prompt_n", 0))
        cache_n = int(timings.get("cache_n", 0))
        hit_ratio = round(cache_n / max(1, cache_n + prompt_n), 4)

        turnos_metrics.append(
            {
                "turno": idx,
                "prompt_n": prompt_n,
                "cache_n": cache_n,
                "cache_hit_ratio": hit_ratio,
                "predicted_n": int(timings.get("predicted_n", 0)),
                "prompt_ms": round(float(timings.get("prompt_ms", 0.0)), 2),
                "predicted_ms": round(float(timings.get("predicted_ms", 0.0)), 2),
                "predicted_per_second": round(float(timings.get("predicted_per_second", 0.0)), 2),
                "wall_ms": round(wall_ms, 2),
                "chars_memoria": len(ctx_memoria),
                "chars_rag": len(ctx_rag),
                "chars_herramienta": len(bloque_herr),
            }
        )

        historial.append({"role": "user", "content": pregunta})
        historial.append({"role": "assistant", "content": contenido})
        if usar_adr0015 and estado_cache is not None:
            estado_cache.registrar_telemetria_turno(
                prompt_tokens=prompt_n + cache_n,
                cache_n=cache_n,
                prompt_eval_n=prompt_n,
            )
            estado_cache.registrar_turno_kv(
                prompt_usuario_enviado=prompt_usuario,
                respuesta_asistente=contenido,
                msg_usuario_limpio=pregunta,
                ctx_size=4096,
            )

    t2_t3 = turnos_metrics[1:]
    t2_t3_cache = sum(t["cache_n"] for t in t2_t3)
    t2_t3_prompt = sum(t["prompt_n"] for t in t2_t3)
    resumen = {
        "total_prompt_n_evaluados": sum(t["prompt_n"] for t in turnos_metrics),
        "total_cache_n_reutilizados": sum(t["cache_n"] for t in turnos_metrics),
        "cache_hit_ratio_t2_t3": round(t2_t3_cache / max(1, t2_t3_cache + t2_t3_prompt), 4),
        "total_prompt_ms": round(sum(t["prompt_ms"] for t in turnos_metrics), 2),
        "total_wall_ms": round(sum(t["wall_ms"] for t in turnos_metrics), 2),
        "media_predicted_per_second": round(
            sum(t["predicted_per_second"] for t in turnos_metrics) / max(1, len(turnos_metrics)),
            2,
        ),
        "chars_memoria": turnos_metrics[0]["chars_memoria"],
        "total_chars_rag": sum(t["chars_rag"] for t in turnos_metrics),
        "bloques_rag_dedup_kv": estado_cache.bloques_rag_dedup_kv if estado_cache else 0,
        "prefetch_hits": prefetch_hits,
    }
    return {"escenario": nombre, "turnos": turnos_metrics, "resumen": resumen}


def _promediar_rondas(rondas: list[dict[str, Any]]) -> dict[str, Any]:
    claves = list(rondas[0]["resumen"].keys())
    media: dict[str, Any] = {}
    for k in claves:
        media[k] = round(sum(float(r["resumen"][k]) for r in rondas) / len(rondas), 4)
    return media


def main() -> int:
    sys.excepthook = sys.__excepthook__
    if not BIN_PATH.exists() or not MOD_PATH.exists():
        print(f"Faltan binarios/modelo: bin={BIN_PATH.exists()}, mod={MOD_PATH.exists()}")
        return 1

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        slots_dir = tmp_path / "slots"
        slots_dir.mkdir(parents=True, exist_ok=True)
        _cache, gestor, proyecto_id = _preparar_repo_real(tmp_path)

        motor = AdaptadorLlamaServer()
        cfg = LlamaServerConfig(
            modelo_path=MOD_PATH,
            binario_path=BIN_PATH,
            port=18095,
            n_gpu_layers=99,
            ctx_size=4096,
            batch_size=512,
            ubatch_size=512,
            threads=4,
            flash_attn=False,
            slot_save_path=slots_dir,
        ).aplicar_optimizaciones_seguras(hilos_logicos=8)

        try:
            motor.arrancar(cfg)
            _esperar_servidor(motor)

            # Warmup previo antes de medir
            motor.completar_chat(
                mensajes=[{"role": "user", "content": "Di OK. /no_think"}],
                temperatura=0.0,
                max_tokens=8,
                id_slot=0,
                cache_prompt=False,
            )
            motor.borrar_slot(0)

            ronda1_a = _ejecutar_escenario("ADR_0014_R1", motor, gestor, proyecto_id, usar_adr0015=False)
            ronda1_b = _ejecutar_escenario("ADR_0015_R1", motor, gestor, proyecto_id, usar_adr0015=True)
            ronda2_b = _ejecutar_escenario("ADR_0015_R2", motor, gestor, proyecto_id, usar_adr0015=True)
            ronda2_a = _ejecutar_escenario("ADR_0014_R2", motor, gestor, proyecto_id, usar_adr0015=False)

            salida = {
                "rondas": {
                    "r1_baseline": ronda1_a,
                    "r1_adr0015": ronda1_b,
                    "r2_adr0015": ronda2_b,
                    "r2_baseline": ronda2_a,
                },
                "media_global": {
                    "baseline": _promediar_rondas([ronda1_a, ronda2_a]),
                    "adr0015": _promediar_rondas([ronda1_b, ronda2_b]),
                },
            }
            print(json.dumps(salida, indent=2, ensure_ascii=False))
        finally:
            gestor.cola_prioridades.detener()
            motor.detener()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
