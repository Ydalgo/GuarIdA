"""Batería de 5 experimentos puros de motor sobre llama-server b12823 (Perfil B).

E1: Variantes --spec-type sin borrador (none, ngram-simple, ngram-map-k, ngram-map-k4v, ngram-mod, ngram-cache).
E2: FlashAttention + KV cuantizada simétrica/asimétrica en contexto largo (~4.000 tokens).
E3: Control nativo de razonamiento en Qwen3-4B (/no_think vs --reasoning off vs --reasoning-budget).
E4: --cache-ram (0 vs 1024 vs 4096 MiB) al alternar 2 proyectos (A -> B -> A).
E5: Batch / ubatch y polling (--poll 0 vs 50 vs 100) en prefill y decode.
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ / "src"))

from guarida_manager.engine import AdaptadorLlamaServer, LlamaServerConfig

BIN_PATH = Path(
    r"C:\Users\ydalgo\.gemini\antigravity\brain\f6a4a12f-b7c0-4bb2-9a6b-bf83b1e9ec10\scratch\f4_lab\llama_latest\llama-server.exe"
)
MOD_PATH = Path(
    r"C:\Users\ydalgo\.gemini\antigravity\brain\f6a4a12f-b7c0-4bb2-9a6b-bf83b1e9ec10\scratch\f4_lab\models\Qwen3-4B-Q4_K_M.gguf"
)
OUT_JSON = RAIZ / "docs" / "estudio_inferencia" / "resultados" / "2026-11-29_experimentos_b12823.json"
PUERTO = 18096


class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _peak_rss_mb(pid: int | None) -> float:
    if not pid or sys.platform != "win32":
        return 0.0
    PROCESS_QUERY_INFORMATION = 0x0400
    PROCESS_VM_READ = 0x0010
    k32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    handle = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, int(pid))
    if not handle:
        return 0.0
    try:
        pmc = _PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS)
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
            return round(pmc.PeakWorkingSetSize / (1024 * 1024), 2)
        return 0.0
    finally:
        k32.CloseHandle(handle)


def _cfg_base(**overrides: Any) -> LlamaServerConfig:
    kwargs: dict[str, Any] = {
        "modelo_path": MOD_PATH,
        "binario_path": BIN_PATH,
        "port": PUERTO,
        "n_gpu_layers": 99,
        "ctx_size": 4096,
        "batch_size": 512,
        "ubatch_size": 512,
        "threads": 4,
        "threads_batch": 8,
        "parallel": 1,
        "load_mode": "none",
        "cache_reuse": 256,
        "flash_attn": False,
        "kv_cache_type": "f16",
    }
    kwargs.update(overrides)
    return LlamaServerConfig(**kwargs)


def _arrancar_y_warmup(cfg: LlamaServerConfig) -> AdaptadorLlamaServer:
    motor = AdaptadorLlamaServer()
    motor.arrancar(cfg)
    inicio = time.perf_counter()
    while time.perf_counter() - inicio < 45.0:
        proc = motor.gestor.proceso
        if proc is not None:
            rc = proc.poll()
            if rc is not None:
                motor.detener()
                raise RuntimeError(f"llama-server terminó prematuramente con código {rc}")
        if motor.cliente.esta_disponible(timeout=1.0):
            break
        time.sleep(0.3)
    else:
        motor.detener()
        raise TimeoutError("llama-server no respondió en 45s.")

    motor.completar_chat(
        mensajes=[{"role": "user", "content": "Di OK. /no_think"}],
        temperatura=0.0,
        max_tokens=4,
        timeout=60.0,
        id_slot=0,
        cache_prompt=False,
    )
    return motor


def _medir_chat(
    motor: AdaptadorLlamaServer,
    mensajes: list[dict[str, str]],
    max_tokens: int = 96,
    cache_prompt: bool = False,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    resp = motor.completar_chat(
        mensajes=mensajes,
        temperatura=0.0,
        max_tokens=max_tokens,
        timeout=90.0,
        id_slot=0,
        cache_prompt=cache_prompt,
    )
    wall_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    timings = resp.get("timings", {})
    msg = resp.get("choices", [{}])[0].get("message", {})
    content = (msg.get("content") or "").strip()
    reasoning = (msg.get("reasoning_content") or "").strip()
    pid = motor.gestor.proceso.pid if motor.gestor.proceso else None
    return {
        "prompt_n": int(timings.get("prompt_n", 0)),
        "cache_n": int(timings.get("cache_n", 0)),
        "predicted_n": int(timings.get("predicted_n", 0)),
        "prompt_ms": round(float(timings.get("prompt_ms", 0.0)), 2),
        "prompt_per_second": round(float(timings.get("prompt_per_second", 0.0)), 2),
        "predicted_ms": round(float(timings.get("predicted_ms", 0.0)), 2),
        "predicted_per_second": round(float(timings.get("predicted_per_second", 0.0)), 2),
        "wall_ms": wall_ms,
        "peak_rss_mb": _peak_rss_mb(pid),
        "chars_content": len(content),
        "chars_reasoning": len(reasoning),
        "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest()[:16],
        "content_preview": content[:140],
    }


def _cargar_fragmento_real(max_chars: int = 12500, inyectar_aguja: bool = False) -> str:
    fuentes = [
        RAIZ / "src" / "guarida_manager" / "contexto_adaptativo.py",
        RAIZ / "src" / "guarida_manager" / "destilador_memoria.py",
        RAIZ / "src" / "guarida_manager" / "cola_contexto.py",
        RAIZ / "src" / "guarida_manager" / "reranker_routing.py",
    ]
    partes: list[str] = []
    acum = 0
    aguja_insertada = False
    for f in fuentes:
        if not f.is_file():
            continue
        txt = f.read_text(encoding="utf-8")
        if inyectar_aguja and not aguja_insertada and acum > max_chars // 3:
            txt = (
                "# NOTA_AGUJA_VERIFICACION: El codigo secreto del modulo es GUARIDA-XE-7429.\n"
                + txt
            )
            aguja_insertada = True
        trozo = f"### {f.name}\n```python\n{txt}\n```"
        if acum + len(trozo) > max_chars:
            restante = max(0, max_chars - acum)
            partes.append(trozo[:restante])
            break
        partes.append(trozo)
        acum += len(trozo)
    return "\n\n".join(partes)


def ejecutar_e1_spec_types() -> list[dict[str, Any]]:
    codigo_base = (RAIZ / "src" / "guarida_manager" / "destilador_memoria.py").read_text(
        encoding="utf-8"
    )[:1800]
    prompt_code = (
        "Refactoriza la clase DestiladorMemoriaL1 manteniendo exactamente los nombres de sus métodos "
        "y parámetros públicos, añadiendo type hints estrictos en el código siguiente:\n\n"
        f"```python\n{codigo_base}\n```\n\nDevuelve solo el código Python refactorizado. /no_think"
    )
    prompt_prose = (
        "Explica en 4 puntos claros las diferencias arquitectónicas entre caché KV por prefijos "
        "y RAG híbrido con reranking determinista en un entorno local offline. /no_think"
    )
    variantes = ["none", "ngram-simple", "ngram-map-k", "ngram-map-k4v", "ngram-mod", "ngram-cache"]
    resultados: list[dict[str, Any]] = []
    sha_ref_code: str | None = None
    sha_ref_prose: str | None = None

    for var in variantes:
        print(f"[E1] Probando spec_type={var}...", flush=True)
        cfg = _cfg_base(spec_type=None if var == "none" else var)
        motor: AdaptadorLlamaServer | None = None
        try:
            motor = _arrancar_y_warmup(cfg)
            m_code = _medir_chat(motor, [{"role": "user", "content": prompt_code}], max_tokens=96)
            m_prose = _medir_chat(motor, [{"role": "user", "content": prompt_prose}], max_tokens=96)
            if var == "none":
                sha_ref_code = m_code["sha256"]
                sha_ref_prose = m_prose["sha256"]
            m_code["igual_a_none"] = m_code["sha256"] == sha_ref_code
            m_prose["igual_a_none"] = m_prose["sha256"] == sha_ref_prose
            resultados.append({"spec_type": var, "code_edit": m_code, "prose_qa": m_prose})
            print(
                f"  -> OK code={m_code['predicted_per_second']} t/s (eq={m_code['igual_a_none']}), "
                f"prose={m_prose['predicted_per_second']} t/s (eq={m_prose['igual_a_none']})",
                flush=True,
            )
        except Exception as exc:
            print(f"  -> ERROR: {exc}", flush=True)
            resultados.append({"spec_type": var, "error": str(exc)})
        finally:
            if motor is not None:
                motor.detener()
                time.sleep(0.3)
    return resultados


def ejecutar_e2_kv_fa() -> list[dict[str, Any]]:
    contexto_largo = _cargar_fragmento_real(max_chars=12500, inyectar_aguja=True)
    prompt = (
        f"{contexto_largo}\n\n"
        "Pregunta: Según la NOTA_AGUJA_VERIFICACION incluida en el código anterior, "
        "¿cuál es exactamente el código secreto del módulo? Responde en una frase. /no_think"
    )
    perfiles = [
        ("fa_off_f16_f16", False, "f16", "f16"),
        ("fa_on_f16_f16", True, "f16", "f16"),
        ("fa_on_q8_q8", True, "q8_0", "q8_0"),
        ("fa_on_q8_q4", True, "q8_0", "q4_0"),
        ("fa_on_f8_f8", True, "f8_e4m3", "f8_e4m3"),
    ]
    resultados: list[dict[str, Any]] = []
    for nombre, fa, ctk, ctv in perfiles:
        print(f"[E2] Probando {nombre}...", flush=True)
        cfg = _cfg_base(
            ctx_size=8192,
            flash_attn=fa,
            kv_cache_type=ctk,
            kv_cache_type_v=ctv,
        )
        motor: AdaptadorLlamaServer | None = None
        try:
            motor = _arrancar_y_warmup(cfg)
            m = _medir_chat(motor, [{"role": "user", "content": prompt}], max_tokens=32)
            m["aguja_ok"] = "GUARIDA-XE-7429" in m["content_preview"]
            resultados.append({"perfil": nombre, "fa": fa, "ctk": ctk, "ctv": ctv, **m})
            print(
                f"  -> OK pp={m['prompt_per_second']} t/s, tg={m['predicted_per_second']} t/s, "
                f"rss={m['peak_rss_mb']} MB, aguja={m['aguja_ok']}",
                flush=True,
            )
        except Exception as exc:
            print(f"  -> ERROR: {exc}", flush=True)
            resultados.append({"perfil": nombre, "fa": fa, "ctk": ctk, "ctv": ctv, "error": str(exc)})
        finally:
            if motor is not None:
                motor.detener()
                time.sleep(0.3)
    return resultados


def ejecutar_e3_reasoning() -> list[dict[str, Any]]:
    pregunta_base = (
        "Explica brevemente para qué sirve la cola de prioridades P0-P4 en un servidor local "
        "de inferencia y cómo evita competir con la generación activa."
    )
    casos = [
        ("default_sin_no_think", pregunta_base, None, None),
        ("sufijo_no_think", f"{pregunta_base} /no_think", None, None),
        ("reasoning_off", pregunta_base, "off", None),
        ("reasoning_budget_0", pregunta_base, None, 0),
        ("reasoning_budget_64", pregunta_base, None, 64),
    ]
    resultados: list[dict[str, Any]] = []
    for nombre, prompt, r_mode, r_budget in casos:
        print(f"[E3] Probando {nombre}...", flush=True)
        cfg = _cfg_base(reasoning_mode=r_mode, reasoning_budget=r_budget)
        motor: AdaptadorLlamaServer | None = None
        try:
            motor = _arrancar_y_warmup(cfg)
            m = _medir_chat(motor, [{"role": "user", "content": prompt}], max_tokens=96)
            m["respuesta_valida"] = m["chars_content"] >= 40
            resultados.append({"caso": nombre, **m})
            print(
                f"  -> OK chars={m['chars_content']} (reas={m['chars_reasoning']}), "
                f"wall={m['wall_ms']} ms, valida={m['respuesta_valida']}",
                flush=True,
            )
        except Exception as exc:
            print(f"  -> ERROR: {exc}", flush=True)
            resultados.append({"caso": nombre, "error": str(exc)})
        finally:
            if motor is not None:
                motor.detener()
                time.sleep(0.3)
    return resultados


def ejecutar_e4_cache_ram() -> list[dict[str, Any]]:
    ctx_a = _cargar_fragmento_real(max_chars=5000, inyectar_aguja=False)
    ctx_b = (RAIZ / "src" / "guarida_manager" / "reranker_routing.py").read_text(encoding="utf-8")[:5000]
    p_a1 = f"Contexto Proyecto A:\n{ctx_a}\n\nPregunta: Resume en 1 frase EstadoCacheSesion. /no_think"
    p_b = f"Contexto Proyecto B:\n{ctx_b}\n\nPregunta: Resume en 1 frase RerankerDeterminista. /no_think"
    p_a2 = f"Contexto Proyecto A:\n{ctx_a}\n\nPregunta: Resume en 1 frase ControladorPresupuestoContexto. /no_think"

    resultados: list[dict[str, Any]] = []
    for cram in (0, 1024, 4096):
        print(f"[E4] Probando --cache-ram {cram}...", flush=True)
        cfg = _cfg_base(extra_args=["--cache-ram", str(cram)])
        motor: AdaptadorLlamaServer | None = None
        try:
            motor = _arrancar_y_warmup(cfg)
            t1 = _medir_chat(motor, [{"role": "user", "content": p_a1}], max_tokens=32, cache_prompt=True)
            t2 = _medir_chat(motor, [{"role": "user", "content": p_b}], max_tokens=32, cache_prompt=True)
            t3 = _medir_chat(motor, [{"role": "user", "content": p_a2}], max_tokens=32, cache_prompt=True)
            resultados.append({"cache_ram_mib": cram, "t1_A": t1, "t2_B": t2, "t3_vuelta_A": t3})
            print(
                f"  -> OK vuelta A: cache_n={t3['cache_n']}, prompt_n={t3['prompt_n']}, "
                f"prompt_ms={t3['prompt_ms']} ms, rss={t3['peak_rss_mb']} MB",
                flush=True,
            )
        except Exception as exc:
            print(f"  -> ERROR: {exc}", flush=True)
            resultados.append({"cache_ram_mib": cram, "error": str(exc)})
        finally:
            if motor is not None:
                motor.detener()
                time.sleep(0.3)
    return resultados


def ejecutar_e5_batch_poll() -> list[dict[str, Any]]:
    ctx = _cargar_fragmento_real(max_chars=7000, inyectar_aguja=False)
    prompt = f"{ctx}\n\nEnumera las 3 responsabilidades principales del módulo anterior. /no_think"
    perfiles = [
        ("b512_ub512_poll50", 512, 512, 50),
        ("b1024_ub512_poll50", 1024, 512, 50),
        ("b2048_ub512_poll50", 2048, 512, 50),
        ("b512_ub512_poll0", 512, 512, 0),
        ("b512_ub512_poll100", 512, 512, 100),
    ]
    resultados: list[dict[str, Any]] = []
    for nombre, b, ub, poll in perfiles:
        print(f"[E5] Probando {nombre}...", flush=True)
        cfg = _cfg_base(batch_size=b, ubatch_size=ub, poll=poll)
        motor: AdaptadorLlamaServer | None = None
        try:
            motor = _arrancar_y_warmup(cfg)
            m = _medir_chat(motor, [{"role": "user", "content": prompt}], max_tokens=48)
            resultados.append({"perfil": nombre, "batch": b, "ubatch": ub, "poll": poll, **m})
            print(
                f"  -> OK pp={m['prompt_per_second']} t/s ({m['prompt_ms']} ms), "
                f"tg={m['predicted_per_second']} t/s, wall={m['wall_ms']} ms",
                flush=True,
            )
        except Exception as exc:
            print(f"  -> ERROR: {exc}", flush=True)
            resultados.append({"perfil": nombre, "error": str(exc)})
        finally:
            if motor is not None:
                motor.detener()
                time.sleep(0.3)
    return resultados


def _guardar_incremental(datos: dict[str, Any]) -> None:
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    sys.excepthook = sys.__excepthook__
    parser = argparse.ArgumentParser(description="Experimentos puros llama-server b12823")
    parser.add_argument(
        "--solo",
        nargs="+",
        default=["E1", "E2", "E3", "E4", "E5"],
        choices=["E1", "E2", "E3", "E4", "E5"],
        help="Bloques a ejecutar (por defecto todos).",
    )
    args = parser.parse_args()

    if not BIN_PATH.exists() or not MOD_PATH.exists():
        print(f"Faltan binarios/modelo: bin={BIN_PATH.exists()}, mod={MOD_PATH.exists()}")
        return 1

    if OUT_JSON.is_file():
        try:
            datos = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        except Exception:
            datos = {}
    else:
        datos = {}

    datos["fecha"] = "2026-11-29"
    datos["binario"] = str(BIN_PATH.name)
    datos["modelo"] = str(MOD_PATH.name)

    mapa = {
        "E1": ("E1_spec_types", ejecutar_e1_spec_types),
        "E2": ("E2_kv_flash_attn", ejecutar_e2_kv_fa),
        "E3": ("E3_reasoning", ejecutar_e3_reasoning),
        "E4": ("E4_cache_ram", ejecutar_e4_cache_ram),
        "E5": ("E5_batch_poll", ejecutar_e5_batch_poll),
    }

    for clave_cli in args.solo:
        campo, fn = mapa[clave_cli]
        datos[campo] = fn()
        _guardar_incremental(datos)
        print(f"[GUARDADO] {campo} -> {OUT_JSON}", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
