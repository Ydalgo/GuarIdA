# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Benchmark aislado de Laya ONNX INT4 y mDeBERTa-v3-base-mnli-xnli (ONNX Runtime y OpenVINO CPU/GPU).

Cada combinacion se ejecuta en un subproceso limpio para medir con exactitud
el tiempo de carga real y el pico de RAM (PeakWorkingSetSize) sin contaminacion cruzada.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time
from typing import Any, Optional

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_decisor_multilingue import (  # noqa: E402
    DIR_INFORMES,
    _ram_pico_proceso_mb,
    calcular_metricas_clasificacion,
    calcular_percentil,
    construir_dataset_multilingue,
)

ETIQUETAS_NLI: dict[str, tuple[str, str]] = {
    "es": ("Sí.", "No."),
    "en": ("Yes.", "No."),
    "sv": ("Ja.", "Nej."),
}


def _preparar_cache_tokens_laya(casos: list[dict[str, str]], ruta_npz: Path, laya_pkg: Optional[str]) -> None:
    """Pre-tokeniza los 60 casos usando el formateador oficial de Laya para que el subproceso ONNX no cargue PyTorch."""
    if ruta_npz.exists():
        return
    os.environ["HF_HUB_OFFLINE"] = "1"
    if laya_pkg and laya_pkg not in sys.path:
        sys.path.insert(0, laya_pkg)
    import torch
    import laya  # type: ignore

    agent = laya.load("convaiinnovations/laya-multilingual")
    entradas: dict[str, Any] = {}
    capturado: dict[str, Any] = {}
    orig_model = agent.model

    def _capturar_model(input_ids, attention_mask, marker_pos, marker_mask, qtype, **kwargs):
        capturado["input_ids"] = input_ids.detach().cpu().numpy().astype(np.int64)
        capturado["attention_mask"] = attention_mask.detach().cpu().numpy().astype(np.int64)
        capturado["marker_pos"] = marker_pos.detach().cpu().numpy().astype(np.int64)
        capturado["marker_mask"] = marker_mask.detach().cpu().numpy().astype(bool)
        capturado["qtype"] = qtype.detach().cpu().numpy().astype(np.int64)
        return orig_model(input_ids, attention_mask, marker_pos, marker_mask, qtype, **kwargs)

    agent.model = _capturar_model
    for idx, caso in enumerate(casos):
        capturado.clear()
        qdef = {"dec": {"type": "choice", "instructions": caso["pregunta"], "criteria": ["SI", "NO"]}}
        agent.predict(caso["texto"], qdef)
        for k, v in capturado.items():
            entradas[f"{k}_{idx}"] = v
    np.savez(ruta_npz, **entradas)


def _resumir_ejecucion(
    modelo_id: str,
    tipo: str,
    params: str,
    backend: str,
    load_ms: float,
    registros: list[dict[str, Any]],
    duracion_total_s: float,
    repeticiones: int,
) -> dict[str, Any]:
    ram_pico_mb = _ram_pico_proceso_mb(os.getpid())
    latencias = [r["latencia_ms"] for r in registros]
    por_caso: dict[str, list[Optional[str]]] = {}
    for r in registros:
        por_caso.setdefault(r["id"], []).append(r["predicho"])
    consistentes = sum(1 for preds in por_caso.values() if len(set(preds)) == 1)
    consistencia_pct = round((consistentes / len(por_caso)) * 100.0, 2) if por_caso else 0.0

    return {
        "modelo_id": modelo_id,
        "tipo": tipo,
        "params": params,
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


def _ejecutar_laya_onnx_int4(casos: list[dict[str, str]], repeticiones: int, ruta_npz: Path, laya_pkg: Optional[str]) -> dict[str, Any]:
    os.environ["HF_HUB_OFFLINE"] = "1"
    if laya_pkg and laya_pkg not in sys.path:
        sys.path.insert(0, laya_pkg)
    import onnxruntime as ort  # type: ignore
    from huggingface_hub import hf_hub_download

    datos_tok = np.load(ruta_npz)
    t0_load = time.perf_counter()
    onnx_path = hf_hub_download("androidli/laya-multilingual-onnx-int4", "laya-multilingual-int4-blk32.onnx")
    hf_hub_download("androidli/laya-multilingual-onnx-int4", "laya-multilingual-int4-blk32.onnx.data")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    sess = ort.InferenceSession(onnx_path, sess_options=opts, providers=["CPUExecutionProvider"])
    load_ms = round((time.perf_counter() - t0_load) * 1000.0, 2)

    def _infer(idx: int) -> str:
        feed = {
            "input_ids": datos_tok[f"input_ids_{idx}"],
            "attention_mask": datos_tok[f"attention_mask_{idx}"],
            "marker_pos": datos_tok[f"marker_pos_{idx}"],
            "marker_mask": datos_tok[f"marker_mask_{idx}"],
            "qtype": datos_tok[f"qtype_{idx}"],
        }
        logits = sess.run(["logits"], feed)[0][0]
        # marker 0 = SI, marker 1 = NO
        return "SI" if float(logits[0]) >= float(logits[1]) else "NO"

    # Warmup
    for i in range(2):
        _infer(i)

    registros: list[dict[str, Any]] = []
    t_total = time.perf_counter()
    for rep in range(1, repeticiones + 1):
        for idx, caso in enumerate(casos):
            t0 = time.perf_counter()
            pred = _infer(idx)
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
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
    dur_s = round(time.perf_counter() - t_total, 3)
    return _resumir_ejecucion(
        "androidli/laya-multilingual-onnx-int4",
        "encoder_decision_onnx_int4",
        "322M (INT4)",
        "onnxruntime-cpu",
        load_ms,
        registros,
        dur_s,
        repeticiones,
    )


def _ejecutar_mdeberta(casos: list[dict[str, str]], repeticiones: int, modo: str, laya_pkg: Optional[str]) -> dict[str, Any]:
    os.environ["HF_HUB_OFFLINE"] = "1"
    if laya_pkg and laya_pkg not in sys.path:
        sys.path.insert(0, laya_pkg)
    from huggingface_hub import hf_hub_download
    from transformers import AutoTokenizer

    repo = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
    t0_load = time.perf_counter()
    tok = AutoTokenizer.from_pretrained(repo)

    if modo == "ort_cpu":
        import onnxruntime as ort  # type: ignore

        onnx_path = hf_hub_download(repo, "onnx/model_quantized.onnx")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        sess = ort.InferenceSession(onnx_path, sess_options=opts, providers=["CPUExecutionProvider"])

        def _logits_pair(p: str, h: str) -> np.ndarray:
            enc = tok(p, h, return_tensors="np", truncation=True, max_length=512)
            feed = {
                "input_ids": enc["input_ids"].astype(np.int64),
                "attention_mask": enc["attention_mask"].astype(np.int64),
            }
            return sess.run(["logits"], feed)[0][0]

        backend_lbl = "onnxruntime-int8-cpu"
        params_lbl = "278M (INT8)"
    else:
        import openvino as ov  # type: ignore

        onnx_path = hf_hub_download(repo, "onnx/model.onnx")
        core = ov.Core()
        device = "CPU" if modo == "ov_cpu" else "GPU"
        compiled = core.compile_model(onnx_path, device)
        infer_req = compiled.create_infer_request()

        def _logits_pair(p: str, h: str) -> np.ndarray:
            enc = tok(p, h, return_tensors="np", truncation=True, max_length=512)
            res = infer_req.infer(
                {
                    "input_ids": enc["input_ids"].astype(np.int64),
                    "attention_mask": enc["attention_mask"].astype(np.int64),
                }
            )
            return list(res.values())[0][0]

        backend_lbl = f"openvino-{device.lower()}"
        params_lbl = "278M (FP32/OV)"

    load_ms = round((time.perf_counter() - t0_load) * 1000.0, 2)

    def _decidir(caso: dict[str, str]) -> str:
        lbl_si, lbl_no = ETIQUETAS_NLI[caso["idioma"]]
        log_si = _logits_pair(caso["texto"], f"{caso['pregunta']} {lbl_si}")
        log_no = _logits_pair(caso["texto"], f"{caso['pregunta']} {lbl_no}")
        # entailment=0, contradiction=2
        score_si = float(log_si[0] - log_si[2])
        score_no = float(log_no[0] - log_no[2])
        return "SI" if score_si >= score_no else "NO"

    # Warmup
    for w in casos[:2]:
        _decidir(w)

    registros: list[dict[str, Any]] = []
    t_total = time.perf_counter()
    for rep in range(1, repeticiones + 1):
        for caso in casos:
            t0 = time.perf_counter()
            pred = _decidir(caso)
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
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
    dur_s = round(time.perf_counter() - t_total, 3)
    return _resumir_ejecucion(repo, "nli_cross_encoder", params_lbl, backend_lbl, load_ms, registros, dur_s, repeticiones)


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark aislado de Laya ONNX INT4 y mDeBERTa-v3 (ORT/OpenVINO).")
    parser.add_argument("--repeticiones", type=int, default=3)
    parser.add_argument("--repeticiones-nli", type=int, default=1, help="Repeticiones para NLI determinista (mDeBERTa)")
    parser.add_argument("--laya-pkg", type=str, default=None)
    parser.add_argument("--solo", type=str, default=None, choices=["laya_onnx", "ort_cpu", "ov_cpu", "ov_gpu"])
    parser.add_argument("--salida-json", type=str, default=str(DIR_INFORMES / "bench_laya_onnx_y_mdeberta.json"))
    args = parser.parse_args()

    casos = construir_dataset_multilingue()
    ruta_npz = DIR_INFORMES / "_laya_tokens_cache.npz"

    if args.solo:
        if args.solo == "laya_onnx":
            res = _ejecutar_laya_onnx_int4(casos, args.repeticiones, ruta_npz, args.laya_pkg)
        else:
            res = _ejecutar_mdeberta(casos, args.repeticiones, args.solo, args.laya_pkg)
        print("__RESULT_JSON__" + json.dumps(res, ensure_ascii=False), flush=True)
        return

    print(">> Preparando cache de tokens Laya (una sola vez)...", flush=True)
    _preparar_cache_tokens_laya(casos, ruta_npz, args.laya_pkg)

    salida = Path(args.salida_json)
    salida.parent.mkdir(parents=True, exist_ok=True)
    modos = ["laya_onnx", "ov_cpu", "ov_gpu", "ort_cpu"]
    resultados: list[dict[str, Any]] = []
    for modo in modos:
        reps_modo = args.repeticiones if modo == "laya_onnx" else args.repeticiones_nli
        print(f"\n=== Ejecutando modo aislado: {modo} (reps={reps_modo}) ===", flush=True)
        cmd = [
            sys.executable,
            "-u",
            str(Path(__file__).resolve()),
            "--solo",
            modo,
            "--repeticiones",
            str(reps_modo),
        ]
        if args.laya_pkg:
            cmd.extend(["--laya-pkg", args.laya_pkg])
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=False)
        except subprocess.TimeoutExpired:
            print(f"  [TIMEOUT] {modo} supero 600s", flush=True)
            continue
        res_obj = None
        for linea in proc.stdout.splitlines():
            if linea.startswith("__RESULT_JSON__"):
                res_obj = json.loads(linea[len("__RESULT_JSON__") :])
                break
        if res_obj is None:
            print(f"  [ERROR] {modo}: {proc.stderr[-600:]}", flush=True)
            continue
        resultados.append(res_obj)
        g = res_obj["global"]
        idi = res_obj["por_idioma"]
        print(
            f"  -> {res_obj['modelo_id']} [{res_obj['backend']}] | Load={res_obj['load_time_ms']}ms | "
            f"RAM={res_obj['ram_pico_mb']}MB | P50={res_obj['latencia_p50_ms']}ms P95={res_obj['latencia_p95_ms']}ms | "
            f"{res_obj['req_por_seg']} req/s | Acc={g['accuracy_pct']}% (F1={g['f1_pct']}%) | "
            f"SesgoSI={g['sesgo_si_pct']}% | ES={idi['es']['accuracy_pct']}% EN={idi['en']['accuracy_pct']}% SV={idi['sv']['accuracy_pct']}%",
            flush=True,
        )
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
