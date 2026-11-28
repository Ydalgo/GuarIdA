"""Benchmark empírico comparativo: ADR 0014 baseline vs ADR 0014 + ADR 0015 (M1–M4).

Ejecuta 3 turnos reales contra llama-server b12823 con Qwen3-4B-Q4_K_M.gguf
midiendo tokens de prompt, reutilización de caché KV, prefill, decode y latencia.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ / "app") not in sys.path:
    sys.path.insert(0, str(RAIZ / "app"))

from guarida_manager.cache import GestorCache
from guarida_manager.chat import ensamblar_mensajes_cache_aware
from guarida_manager.contexto_adaptativo import (
    ControladorPresupuestoContexto,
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
    "Explica brevemente cómo validar_token verifica el JWT en auth.py. /no_think",
    "Ahora indica qué hace CacheLocal en cache.py y cómo se relaciona con el router. /no_think",
    "Resume en 2 frases cómo optimizar el arranque y la caché KV del proyecto. /no_think",
]


def _preparar_repo_demo(base_dir: Path) -> tuple[GestorCache, GestorProyectos, str]:
    repo_dir = base_dir / "repo_demo"
    repo_dir.mkdir(parents=True, exist_ok=True)

    (repo_dir / "auth.py").write_text(
        '"""Módulo de autenticación JWT."""\n\n'
        "def validar_token(jwt_token: str, secreto: str) -> dict:\n"
        '    """Verifica firma HMAC, expiración y emisor del token JWT."""\n'
        '    if not jwt_token or "." not in jwt_token:\n'
        '        raise ValueError("Token JWT inválido")\n'
        '    return {"sub": "usuario", "valido": True, "alg": "HS256"}\n\n'
        "def revocar_sesion(sesion_id: str) -> bool:\n"
        '    """Marca una sesión como revocada en memoria."""\n'
        "    return bool(sesion_id)\n",
        encoding="utf-8",
    )
    (repo_dir / "cache.py").write_text(
        '"""Caché local con TTL para rutas y metadatos."""\n\n'
        "class CacheLocal:\n"
        '    """Almacena entradas por clave con invalidación determinista."""\n'
        "    def __init__(self, ttl_segundos: int = 300) -> None:\n"
        "        self.ttl_segundos = ttl_segundos\n"
        "        self._datos: dict[str, str] = {}\n\n"
        "    def obtener(self, clave: str) -> str | None:\n"
        "        return self._datos.get(clave)\n\n"
        "    def guardar(self, clave: str, valor: str) -> None:\n"
        "        self._datos[clave] = valor\n",
        encoding="utf-8",
    )
    (repo_dir / "router.py").write_text(
        '"""Enrutador principal de peticiones."""\n\n'
        "from auth import validar_token\n"
        "from cache import CacheLocal\n\n"
        "def despachar_peticion(token: str, ruta: str, cache: CacheLocal) -> dict:\n"
        '    """Valida token JWT, consulta CacheLocal y devuelve respuesta."""\n'
        '    claims = validar_token(token, "secreto")\n'
        "    en_cache = cache.obtener(ruta)\n"
        '    return {"usuario": claims["sub"], "ruta": ruta, "hit": en_cache is not None}\n',
        encoding="utf-8",
    )
    (repo_dir / "README.md").write_text(
        "# Proyecto Demo ADR 0015\n\n"
        "Arquitectura modular con auth.py (JWT), cache.py (CacheLocal con TTL) y router.py.\n"
        "Optimiza el arranque manteniendo caché KV estable en slot 0.\n",
        encoding="utf-8",
    )

    cache = GestorCache(
        ruta_base_datos=base_dir / "guarida_bench.db",
        ruta_db_sesiones=base_dir / "sesiones_bench.db",
        ruta_db_proyectos=base_dir / "proyectos_bench.db",
    )
    gestor = GestorProyectos(gestor_cache=cache)
    proyecto = gestor.crear_proyecto("demo-adr0015", repo_dir, proyecto_id="p_bench")
    gestor.escanear_e_indexar_proyecto(proyecto.id)

    hechos_demo = [
        ("auth_algoritmo", "Todos los tokens JWT usan HS256 y validación estricta de formato."),
        ("cache_ttl", "CacheLocal usa ttl_segundos=300 por defecto en memoria."),
        ("router_flujo", "despachar_peticion valida el token antes de consultar CacheLocal."),
        ("kv_slot", "Las sesiones interactivas reutilizan id_slot=0 con cache_prompt=True."),
        ("politica_logs", "No registrar secretos ni tokens completos en logs de depuración."),
        ("estilo_codigo", "Todas las funciones públicas llevan docstrings breves en español."),
        ("modelo_objetivo", "El perfil local objetivo ejecuta Qwen3-4B Q4_K_M con GPU layers=99."),
        ("limite_ctx", "La ventana de contexto por defecto es 4096 tokens."),
        ("prefijo_estable", "La Zona 1 del prompt del sistema nunca debe mutar entre turnos."),
        ("consolidacion", "Las fichas L1 resumen hechos canónicos para reducir tokens fijos."),
    ]
    for clave, valor in hechos_demo:
        gestor.registrar_hecho(
            sujeto=clave,
            predicado="regla_arquitectura",
            objeto=valor,
            proyecto_id=proyecto.id,
        )
    time.sleep(0.5)

    return cache, gestor, proyecto.id


def _formatear_contexto_rag(res: tuple[list[tuple[Any, float]], list[tuple[Any, float]]]) -> str:
    ast_items, chunk_items = res
    partes: list[str] = []
    for nodo, _rel in ast_items:
        ruta = getattr(nodo, "ruta_archivo", "")
        nombre = getattr(nodo, "nombre", "")
        contenido = getattr(nodo, "contenido", "") or getattr(nodo, "firma", "")
        partes.append(f"[AST {ruta}:{nombre}]\n{contenido}")
    for chunk, _rel in chunk_items:
        ruta = getattr(chunk, "ruta_archivo", "")
        contenido = getattr(chunk, "contenido", "")
        partes.append(f"[DOC {ruta}]\n{contenido}")
    return "\n\n".join(partes)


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
    historial: list[dict[str, str]] = []
    controlador = ControladorPresupuestoContexto() if usar_adr0015 else None
    estado_cache = EstadoCacheSesion(session_id="bench-adr0015") if usar_adr0015 else None

    turnos_metrics: list[dict[str, Any]] = []
    for idx, pregunta in enumerate(TURNOS, start=1):
        t0 = time.perf_counter()
        if usar_adr0015 and controlador is not None and estado_cache is not None:
            decision_ruta = gestor.enrutador.decidir(
                consulta=pregunta,
                modo="codigo",
                memoria_libre_mb=6144,
                historial_turnos=len(historial),
            )
            tokens_hist = sum(len(m["content"]) // 4 for m in historial)
            decision_presupuesto = controlador.evaluar_presupuesto(
                consulta=pregunta,
                ctx_disponible_tokens=4096,
                tokens_historial_est=tokens_hist,
            )
            rag_tokens = getattr(
                decision_presupuesto,
                "presupuesto_rag_tokens",
                getattr(decision_presupuesto, "rag_tokens", 1024),
            )
            ctx_rag, _fuentes = gestor.buscar_contexto_hibrido(
                proyecto_id=proyecto_id,
                consulta=pregunta,
                top_k=min(decision_ruta.top_k_sugerido, 3),
                presupuesto_tokens=rag_tokens,
                decision_presupuesto=decision_presupuesto,
            )
            ctx_memoria = gestor.formatear_contexto_memoria_canonica(
                proyecto_id=proyecto_id,
                preferir_ficha_l1=True,
            )
            max_tokens = min(160, decision_ruta.max_tokens)
            estado_cache.registrar_prefijo(
                prompt_sistema=PROMPT_SISTEMA,
                ctx_memoria=ctx_memoria,
            )
        else:
            ctx_rag, _fuentes = gestor.buscar_contexto_hibrido(
                proyecto_id=proyecto_id,
                consulta=pregunta,
                top_k=5,
            )
            ctx_memoria = gestor.formatear_contexto_memoria_canonica(
                proyecto_id=proyecto_id,
                preferir_ficha_l1=False,
            )
            max_tokens = 160

        prompt_usuario = f"Contexto recuperado:\n{ctx_rag}\n\nPregunta:\n{pregunta}" if ctx_rag else pregunta
        mensajes = ensamblar_mensajes_cache_aware(
            prompt_sistema=PROMPT_SISTEMA,
            ctx_memoria=ctx_memoria,
            historial_previo=historial,
            prompt_usuario_final=prompt_usuario,
        )

        resp = motor.completar_chat(
            mensajes=mensajes,
            temperatura=0.1,
            max_tokens=max_tokens,
            id_slot=0,
            cache_prompt=True,
        )
        wall_ms = (time.perf_counter() - t0) * 1000.0
        timings = resp.get("timings", {})
        contenido = (
            resp.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
        )

        turnos_metrics.append(
            {
                "turno": idx,
                "prompt_n": int(timings.get("prompt_n", 0)),
                "cache_n": int(timings.get("cache_n", 0)),
                "predicted_n": int(timings.get("predicted_n", 0)),
                "prompt_ms": round(float(timings.get("prompt_ms", 0.0)), 2),
                "predicted_ms": round(float(timings.get("predicted_ms", 0.0)), 2),
                "predicted_per_second": round(float(timings.get("predicted_per_second", 0.0)), 2),
                "wall_ms": round(wall_ms, 2),
                "chars_memoria": len(ctx_memoria),
                "chars_rag": len(ctx_rag),
                "chars_respuesta": len(contenido),
            }
        )
        historial.append({"role": "user", "content": pregunta})
        historial.append({"role": "assistant", "content": contenido})

    total_prompt_n = sum(t["prompt_n"] for t in turnos_metrics)
    total_cache_n = sum(t["cache_n"] for t in turnos_metrics)
    total_pred_n = sum(t["predicted_n"] for t in turnos_metrics)
    total_wall_ms = round(sum(t["wall_ms"] for t in turnos_metrics), 2)
    avg_tps = round(
        sum(t["predicted_per_second"] for t in turnos_metrics) / max(1, len(turnos_metrics)),
        2,
    )
    return {
        "escenario": nombre,
        "turnos": turnos_metrics,
        "resumen": {
            "total_prompt_n_evaluados": total_prompt_n,
            "total_cache_n_reutilizados": total_cache_n,
            "total_predicted_n": total_pred_n,
            "total_wall_ms": total_wall_ms,
            "media_predicted_per_second": avg_tps,
        },
    }


def main() -> int:
    sys.excepthook = sys.__excepthook__
    if not BIN_PATH.exists() or not MOD_PATH.exists():
        print(f"Faltan binarios/modelo: bin={BIN_PATH.exists()}, mod={MOD_PATH.exists()}")
        return 1

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        _cache, gestor, proyecto_id = _preparar_repo_demo(tmp_path)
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
        ).aplicar_optimizaciones_seguras(hilos_logicos=8)

        try:
            motor.arrancar(cfg)
            _esperar_servidor(motor)
            res_a = _ejecutar_escenario(
                "ADR_0014_baseline", motor, gestor, proyecto_id, usar_adr0015=False
            )
            motor.detener()
            time.sleep(0.5)

            motor.arrancar(cfg)
            _esperar_servidor(motor)
            res_b = _ejecutar_escenario(
                "ADR_0014_mas_ADR_0015", motor, gestor, proyecto_id, usar_adr0015=True
            )
            salida = {"baseline": res_a, "adr0015": res_b}
            print(json.dumps(salida, indent=2, ensure_ascii=False))
        finally:
            gestor.cola_prioridades.detener()
            motor.detener()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
