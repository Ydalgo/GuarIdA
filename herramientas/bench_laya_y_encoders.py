# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Benchmark real de Laya Multilingual (convaiinnovations/laya-multilingual) y encoders GGUF en llama.cpp.

Evalua exactamente la misma bateria de estres multilingue (60 casos ES/EN/SV x 3 repeticiones = 180
inferencias por ejecucion) sobre:
1. convaiinnovations/laya-multilingual (modelo no-autoregresivo System 1 real, PyTorch CPU).
2. Encoders GGUF compatibles con llama.cpp (bge-m3-Q4_K_M y Qwen3-Embedding-0.6B-Q5_K_M) en CPU y GPU Vulkan,
   usando clasificacion zero-shot por similitud coseno sobre embeddings.
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import datetime as dt
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
import urllib.request
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_decisor_multilingue import (  # noqa: E402
    BINARIO_SERVER,
    DIR_INFORMES,
    DIR_MODELOS,
    _esperar_salud,
    _puerto_libre,
    _ram_pico_proceso_mb,
    calcular_metricas_clasificacion,
    calcular_percentil,
    construir_dataset_multilingue,
)


_OPENER_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))

ENCODERS_GGUF: list[dict[str, str]] = [
    {
        "id": "bge-m3-q4",
        "archivo": "bge-m3-Q4_K_M.gguf",
        "params": "567M",
        "cuantizacion": "Q4_K_M",
    },
    {
        "id": "qwen3-embedding-0.6b-q5",
        "archivo": "Qwen3-Embedding-0.6B-Q5_K_M.gguf",
        "params": "0.6B",
        "cuantizacion": "Q5_K_M",
    },
]

PROTOTIPOS_IDIOMA: dict[str, tuple[str, str]] = {
    "es": ("Respuesta afirmativa: SI, es cierto, verdadero o necesario.", "Respuesta negativa: NO, es falso, incorrecto o innecesario."),
    "en": ("Affirmative answer: YES, true, valid, or required.", "Negative answer: NO, false, invalid, or unnecessary."),
    "sv": ("Jakande svar: JA, sant, giltigt eller nödvändigt.", "Nekande svar: NEJ, falskt, ogiltigt eller onödigt."),
}


def similitud_coseno(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _ram_pico_actual_mb() -> Optional[float]:
    return _ram_pico_proceso_mb(os.getpid())


def ejecutar_laya_multilingual(
    casos: list[dict[str, str]],
    repeticiones: int,
    laya_pkg_path: Optional[str] = None,
) -> dict[str, Any]:
    """Ejecuta convaiinnovations/laya-multilingual real sobre los 60 casos x repeticiones."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    if laya_pkg_path and laya_pkg_path not in sys.path:
        sys.path.insert(0, laya_pkg_path)

    import laya  # type: ignore

    t0_load = time.perf_counter()
    agent = laya.load("convaiinnovations/laya-multilingual")
    load_ms = round((time.perf_counter() - t0_load) * 1000.0, 2)

    # Warmup (2 casos)
    for w in casos[:2]:
        agent.predict(
            w["texto"],
            {"dec": {"type": "choice", "instructions": w["pregunta"], "criteria": ["SI", "NO"]}},
        )

    registros: list[dict[str, Any]] = []
    confianzas: list[float] = []
    t_total = time.perf_counter()

    for rep in range(1, repeticiones + 1):
        for caso in casos:
            t_req = time.perf_counter()
            out = agent.predict(
                caso["texto"],
                {"dec": {"type": "choice", "instructions": caso["pregunta"], "criteria": ["SI", "NO"]}},
            )
            lat_ms = round((time.perf_counter() - t_req) * 1000.0, 2)
            ans = out["answers"]["dec"]
            pred = ans.get("choice")
            conf = float(ans.get("answer_confidence", 0.0))
            confianzas.append(conf)
            registros.append(
                {
                    "rep": rep,
                    "id": caso["id"],
                    "idioma": caso["idioma"],
                    "categoria": caso["categoria"],
                    "esperado": caso["esperado"],
                    "predicho": pred if pred in ("SI", "NO") else None,
                    "latencia_ms": lat_ms,
                    "confidence": round(conf, 4),
                }
            )

    duracion_total_s = round(time.perf_counter() - t_total, 3)
    ram_pico_mb = _ram_pico_actual_mb()
    latencias = [r["latencia_ms"] for r in registros]

    por_caso: dict[str, list[Optional[str]]] = {}
    for r in registros:
        por_caso.setdefault(r["id"], []).append(r["predicho"])
    consistentes = sum(1 for preds in por_caso.values() if len(set(preds)) == 1)
    consistencia_pct = round((consistentes / len(por_caso)) * 100.0, 2)

    return {
        "modelo_id": "convaiinnovations/laya-multilingual",
        "tipo": "encoder_decision_laya",
        "params": "322M (mmBERT-base)",
        "backend": "pytorch-cpu",
        "load_time_ms": load_ms,
        "ram_pico_mb": ram_pico_mb,
        "total_peticiones": len(registros),
        "repeticiones": repeticiones,
        "duracion_total_s": duracion_total_s,
        "req_por_seg": round(len(registros) / duracion_total_s, 2) if duracion_total_s > 0 else 0.0,
        "latencia_media_ms": round(statistics.mean(latencias), 2),
        "latencia_p50_ms": calcular_percentil(latencias, 50),
        "latencia_p95_ms": calcular_percentil(latencias, 95),
        "latencia_p99_ms": calcular_percentil(latencias, 99),
        "confidence_media": round(statistics.mean(confianzas), 4) if confianzas else 0.0,
        "consistencia_pct": consistencia_pct,
        "global": calcular_metricas_clasificacion(registros),
        "por_idioma": {
            idi: calcular_metricas_clasificacion([r for r in registros if r["idioma"] == idi])
            for idi in ("es", "en", "sv")
        },
        "por_categoria": {
            cat: calcular_metricas_clasificacion([r for r in registros if r["categoria"] == cat])
            for cat in ("routing", "seguridad", "grounding", "codigo", "adversarial")
        },
    }


def _obtener_embedding(url_base: str, texto: str) -> list[float]:
    datos = json.dumps({"input": texto}).encode("utf-8")
    req = urllib.request.Request(
        f"{url_base}/v1/embeddings",
        data=datos,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with _OPENER_LOCAL.open(req, timeout=30.0) as resp:
        cuerpo = json.loads(resp.read().decode("utf-8"))
    return cuerpo["data"][0]["embedding"]


def ejecutar_encoder_gguf(
    modelo: dict[str, str],
    backend: str,
    casos: list[dict[str, str]],
    repeticiones: int,
) -> dict[str, Any]:
    """Evalua un encoder GGUF en llama-server (--embeddings) como clasificador zero-shot SI/NO."""
    ruta_modelo = DIR_MODELOS / modelo["archivo"]
    puerto = _puerto_libre()
    url_base = f"http://127.0.0.1:{puerto}"

    cmd = [
        str(BINARIO_SERVER),
        "-m",
        str(ruta_modelo),
        "--host",
        "127.0.0.1",
        "--port",
        str(puerto),
        "--embeddings",
        "-c",
        "2048",
        "-ngl",
        "0" if backend == "cpu" else "99",
        "-t",
        "4",
        "--log-disable",
    ]

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        load_ms = _esperar_salud(url_base, timeout_s=45.0)
        if load_ms is None:
            return {"modelo_id": modelo["id"], "backend": backend, "error": "Timeout arrancando llama-server"}

        # Precalcular prototipos por idioma
        protos: dict[str, tuple[list[float], list[float]]] = {}
        for idi, (p_si, p_no) in PROTOTIPOS_IDIOMA.items():
            protos[idi] = (_obtener_embedding(url_base, p_si), _obtener_embedding(url_base, p_no))

        registros: list[dict[str, Any]] = []
        t_total = time.perf_counter()

        for rep in range(1, repeticiones + 1):
            for caso in casos:
                prompt = f"{caso['pregunta']}\n{caso['texto']}"
                t0 = time.perf_counter()
                emb = _obtener_embedding(url_base, prompt)
                lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                p_si, p_no = protos[caso["idioma"]]
                pred = "SI" if similitud_coseno(emb, p_si) >= similitud_coseno(emb, p_no) else "NO"
                registros.append(
                    {
                        "rep": rep,
                        "id": caso["id"],
                        "idioma": caso["idioma"],
                        "categoria": caso["categoria"],
                        "esperado": caso["esperado"],
                        "predicho": pred,
                        "latencia_ms": lat_ms,
                    }
                )

        duracion_total_s = round(time.perf_counter() - t_total, 3)
        ram_pico_mb = _ram_pico_proceso_mb(proc.pid)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    latencias = [r["latencia_ms"] for r in registros]
    por_caso: dict[str, list[Optional[str]]] = {}
    for r in registros:
        por_caso.setdefault(r["id"], []).append(r["predicho"])
    consistentes = sum(1 for preds in por_caso.values() if len(set(preds)) == 1)
    consistencia_pct = round((consistentes / len(por_caso)) * 100.0, 2)

    return {
        "modelo_id": modelo["id"],
        "tipo": "encoder_gguf_coseno",
        "params": modelo["params"],
        "cuantizacion": modelo["cuantizacion"],
        "archivo_mb": round(ruta_modelo.stat().st_size / (1024 * 1024), 2),
        "backend": backend,
        "load_time_ms": load_ms,
        "ram_pico_mb": ram_pico_mb,
        "total_peticiones": len(registros),
        "repeticiones": repeticiones,
        "duracion_total_s": duracion_total_s,
        "req_por_seg": round(len(registros) / duracion_total_s, 2) if duracion_total_s > 0 else 0.0,
        "latencia_media_ms": round(statistics.mean(latencias), 2),
        "latencia_p50_ms": calcular_percentil(latencias, 50),
        "latencia_p95_ms": calcular_percentil(latencias, 95),
        "latencia_p99_ms": calcular_percentil(latencias, 99),
        "consistencia_pct": consistencia_pct,
        "global": calcular_metricas_clasificacion(registros),
        "por_idioma": {
            idi: calcular_metricas_clasificacion([r for r in registros if r["idioma"] == idi])
            for idi in ("es", "en", "sv")
        },
        "por_categoria": {
            cat: calcular_metricas_clasificacion([r for r in registros if r["categoria"] == cat])
            for cat in ("routing", "seguridad", "grounding", "codigo", "adversarial")
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark real Laya Multilingual + Encoders GGUF.")
    parser.add_argument("--repeticiones", type=int, default=3)
    parser.add_argument("--laya-pkg", type=str, default=None, help="Ruta opcional a paquete laya")
    parser.add_argument("--salida-json", type=str, default=str(DIR_INFORMES / "bench_laya_y_encoders.json"))
    args = parser.parse_args()

    casos = construir_dataset_multilingue()
    resultados: list[dict[str, Any]] = []

    print("=== [1/5] convaiinnovations/laya-multilingual (PyTorch CPU) ===", flush=True)
    res_laya = ejecutar_laya_multilingual(casos, args.repeticiones, args.laya_pkg)
    resultados.append(res_laya)
    g = res_laya["global"]
    idi = res_laya["por_idioma"]
    print(
        f"  -> Load={res_laya['load_time_ms']}ms | RAM={res_laya['ram_pico_mb']}MB | "
        f"P50={res_laya['latencia_p50_ms']}ms P95={res_laya['latencia_p95_ms']}ms | "
        f"{res_laya['req_por_seg']} req/s | Acc={g['accuracy_pct']}% (F1={g['f1_pct']}%) | "
        f"SesgoSI={g['sesgo_si_pct']}% | ES={idi['es']['accuracy_pct']}% EN={idi['en']['accuracy_pct']}% SV={idi['sv']['accuracy_pct']}% | "
        f"Conf={res_laya['confidence_media']}",
        flush=True,
    )

    for mod in ENCODERS_GGUF:
        ruta = DIR_MODELOS / mod["archivo"]
        if not ruta.exists():
            print(f"[SKIP] {ruta}")
            continue
        for backend in ("cpu", "gpu"):
            print(f"\n=== [{mod['id']}] Backend={backend.upper()} (llama.cpp --embeddings) ===", flush=True)
            res = ejecutar_encoder_gguf(mod, backend, casos, args.repeticiones)
            resultados.append(res)
            if "error" in res:
                print(f"  [ERROR] {res['error']}", flush=True)
            else:
                g = res["global"]
                idi = res["por_idioma"]
                print(
                    f"  -> Load={res['load_time_ms']}ms | RAM={res['ram_pico_mb']}MB | "
                    f"P50={res['latencia_p50_ms']}ms P95={res['latencia_p95_ms']}ms | "
                    f"{res['req_por_seg']} req/s | Acc={g['accuracy_pct']}% (F1={g['f1_pct']}%) | "
                    f"SesgoSI={g['sesgo_si_pct']}% | ES={idi['es']['accuracy_pct']}% EN={idi['en']['accuracy_pct']}% SV={idi['sv']['accuracy_pct']}%",
                    flush=True,
                )

    salida = Path(args.salida_json)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(
        json.dumps(
            {
                "fecha_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "total_casos_unicos": len(casos),
                "repeticiones": args.repeticiones,
                "resultados": resultados,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"\n[OK] Guardado en: {salida}", flush=True)


if __name__ == "__main__":
    main()
