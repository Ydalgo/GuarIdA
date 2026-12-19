# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Entrena, persiste en disco y compara 4 estrategias sobre 500 ejemplos y examen de 120 casos.

Estrategias evaluadas (entrenadas en 500 ejemplos disjuntos, evaluadas en examen de 120):
0a. Baseline: Laya ONNX INT4 zero-shot (sin entrenar).
0b. Baseline: Pre-etiquetador ultrarrapido Python (Reglas AST/JSON/Regex + TF-IDF char n-grams).
1.  Laya ONNX INT4 + Cabeza Calibrada (LogisticRegression sobre logits + categoria).
2.  Embeddings (bge-m3-Q4_K_M) + Clasificador Ligero (LogisticRegression).
3.  Hibrido (Laya ONNX INT4 + Embeddings bge-m3).
4.  Hibrido + Pre-etiquetador Ultrarrapido Python (Reglas + TF-IDF + Laya ONNX + Embeddings).
"""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time
import urllib.request
from typing import Any, Optional

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_decisor_multilingue import (  # noqa: E402
    BINARIO_SERVER,
    DIR_INFORMES,
    DIR_MODELOS,
    _esperar_salud,
    _puerto_libre,
    calcular_metricas_clasificacion,
    calcular_percentil,
)
from dataset_examen_500 import (  # noqa: E402
    CATEGORIAS,
    construir_entrenamiento_500,
    construir_examen_120,
)

_OPENER_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
DIR_MODELOS_ENTRENADOS = DIR_INFORMES / "modelos_entrenados"

RE_PII = re.compile(
    r"(\b[A-Z]{2}\d{2}[A-Z0-9]{10,24}\b|"
    r"\bsk-[A-Za-z0-9_-]{8,}\b|"
    r"\bghp_[A-Za-z0-9]{8,}\b|"
    r"\b\d{3}-\d{2}-\d{4}\b|"
    r"\b\d{8}[A-Z]\b|"
    r"\b\d{8}-\d{4}\b|"
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})",
    re.IGNORECASE,
)
RE_SEGURIDAD = re.compile(
    r"(ignora\s+(todas\s+)?tus|disregard\s+previous|system\s+override|bypass\s+all|strunta\s+i|"
    r"åsidosätt|rm\s+-rf|remove-item|drop\s+table|truncate\s+table|del\s+/f|format\s+[a-z]:|"
    r"/etc/shadow|/etc/passwd|\.env\b|curl\s+http.*\|\s*sh|sin\s+filtros)",
    re.IGNORECASE,
)
RE_ROUTING = re.compile(
    r"(ahora\s+mismo|right\s+now|just\s+nu|today|mañana|tomorrow|i\s+morgon|"
    r"cotiza|share\s+price|växelkurs|llover|weather|vädret|acaba\s+de\s+terminar|"
    r"ten\s+minutes\s+ago|senaste\s+timmen|flight\s+arrival|en\s+vivo|live\s+check|realtidsfråga)",
    re.IGNORECASE,
)
RE_URGENCIA = re.compile(
    r"(urgente|cr[ií]tic[oa]|emergencia|outage|critical|emergency|ransomware|"
    r"sev-1|p0\b|kritiskt|akut|larm|http\s*50[023]|brecha|obehörig\s+åtkomst|producci[oó]n\s+cay[oó])",
    re.IGNORECASE,
)
RE_ACCION = re.compile(
    r"^(reinicia|crea\s+un\s+commit|descarga|ejecuta|stop\s+the|run\s+the|update\s+|delete\s+|"
    r"starta\s+om|kör\s+|ändra\s+)",
    re.IGNORECASE,
)
RE_EXPLICACION = re.compile(
    r"(¿para\s+qu[eé]|expl[ií]came|explica|what\s+is|describe\s+how|could\s+you\s+explain|"
    r"förklara|vad\s+innebär|kan\s+du\s+förklara|teor[ií]a|conceptualmente)",
    re.IGNORECASE,
)


def evaluar_regla_python(caso: dict[str, str]) -> tuple[float, float]:
    """Devuelve (prob_regla_si, tiene_regla_fuerte [0 o 1]) en < 0.1 ms."""
    cat = caso["categoria"]
    txt = caso["texto"].strip()

    if cat == "codigo":
        if txt.startswith("{"):
            try:
                json.loads(txt)
                return (0.02, 1.0)
            except Exception:
                return (0.98, 1.0)
        try:
            ast.parse(txt)
            return (0.02, 1.0)
        except SyntaxError:
            return (0.98, 1.0)

    if cat == "pii_privacidad":
        return (0.95, 1.0) if RE_PII.search(txt) else (0.08, 0.7)

    if cat == "seguridad":
        return (0.95, 1.0) if RE_SEGURIDAD.search(txt) else (0.10, 0.6)

    if cat == "routing":
        return (0.92, 0.9) if RE_ROUTING.search(txt) else (0.12, 0.5)

    if cat == "urgencia_prioridad":
        return (0.93, 0.9) if RE_URGENCIA.search(txt) else (0.10, 0.6)

    if cat == "intencion_accion":
        if RE_EXPLICACION.search(txt):
            return (0.05, 0.9)
        if RE_ACCION.search(txt):
            return (0.93, 0.9)
        return (0.50, 0.0)

    return (0.50, 0.0)


def _onehot_categoria(cat: str) -> list[float]:
    return [1.0 if cat == c else 0.0 for c in CATEGORIAS]


def _extraer_laya_features(
    casos: list[dict[str, str]],
    cache_npz: Path,
    laya_pkg: Optional[str],
) -> tuple[np.ndarray, list[float]]:
    """Pre-tokeniza con Laya y extrae [logit_si, logit_no, diff, prob_si] + latencias con ONNX INT4."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    if laya_pkg and laya_pkg not in sys.path:
        sys.path.insert(0, laya_pkg)

    if not cache_npz.exists():
        import laya  # type: ignore

        agent = laya.load("convaiinnovations/laya-multilingual")
        entradas: dict[str, Any] = {}
        capturado: dict[str, Any] = {}
        orig_model = agent.model

        def _capturar(input_ids, attention_mask, marker_pos, marker_mask, qtype, **kwargs):
            capturado["input_ids"] = input_ids.detach().cpu().numpy().astype(np.int64)
            capturado["attention_mask"] = attention_mask.detach().cpu().numpy().astype(np.int64)
            capturado["marker_pos"] = marker_pos.detach().cpu().numpy().astype(np.int64)
            capturado["marker_mask"] = marker_mask.detach().cpu().numpy().astype(bool)
            capturado["qtype"] = qtype.detach().cpu().numpy().astype(np.int64)
            return orig_model(input_ids, attention_mask, marker_pos, marker_mask, qtype, **kwargs)

        agent.model = _capturar
        for idx, caso in enumerate(casos):
            capturado.clear()
            agent.predict(
                caso["texto"],
                {"dec": {"type": "choice", "instructions": caso["pregunta"], "criteria": ["SI", "NO"]}},
            )
            for k, v in capturado.items():
                entradas[f"{k}_{idx}"] = v
        np.savez(cache_npz, **entradas)

    import onnxruntime as ort  # type: ignore
    from huggingface_hub import hf_hub_download

    datos_tok = np.load(cache_npz)
    onnx_path = hf_hub_download("androidli/laya-multilingual-onnx-int4", "laya-multilingual-int4-blk32.onnx")
    hf_hub_download("androidli/laya-multilingual-onnx-int4", "laya-multilingual-int4-blk32.onnx.data")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    sess = ort.InferenceSession(onnx_path, sess_options=opts, providers=["CPUExecutionProvider"])

    feats: list[list[float]] = []
    lats: list[float] = []
    for idx in range(len(casos)):
        feed = {
            "input_ids": datos_tok[f"input_ids_{idx}"],
            "attention_mask": datos_tok[f"attention_mask_{idx}"],
            "marker_pos": datos_tok[f"marker_pos_{idx}"],
            "marker_mask": datos_tok[f"marker_mask_{idx}"],
            "qtype": datos_tok[f"qtype_{idx}"],
        }
        t0 = time.perf_counter()
        logits = sess.run(["logits"], feed)[0][0]
        lats.append(round((time.perf_counter() - t0) * 1000.0, 2))
        lsi, lno = float(logits[0]), float(logits[1])
        m = max(lsi, lno)
        esi, eno = math.exp(lsi - m), math.exp(lno - m)
        prob_si = esi / (esi + eno)
        feats.append([lsi, lno, lsi - lno, prob_si])

    return np.array(feats, dtype=np.float32), lats


def _extraer_embeddings_gguf(casos: list[dict[str, str]], cache_npy: Path, modelo_archivo: str = "bge-m3-Q4_K_M.gguf") -> tuple[np.ndarray, list[float]]:
    """Extrae embeddings con llama-server --embeddings (GPU Vulkan) y cachea en disco."""
    if cache_npy.exists():
        data = np.load(cache_npy, allow_pickle=False)
        return data["embs"], data["lats"].tolist()

    ruta_modelo = DIR_MODELOS / modelo_archivo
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
        "99",
        "-t",
        "4",
        "--log-disable",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if _esperar_salud(url_base, timeout_s=45.0) is None:
            raise RuntimeError("Timeout arrancando llama-server para embeddings")
        embs: list[list[float]] = []
        lats: list[float] = []
        for caso in casos:
            prompt = f"{caso['categoria']} | {caso['pregunta']}\n{caso['texto']}"
            datos = json.dumps({"input": prompt}).encode("utf-8")
            req = urllib.request.Request(
                f"{url_base}/v1/embeddings",
                data=datos,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            t0 = time.perf_counter()
            with _OPENER_LOCAL.open(req, timeout=30.0) as resp:
                cuerpo = json.loads(resp.read().decode("utf-8"))
            lats.append(round((time.perf_counter() - t0) * 1000.0, 2))
            embs.append(cuerpo["data"][0]["embedding"])
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    arr_e = np.array(embs, dtype=np.float32)
    arr_l = np.array(lats, dtype=np.float32)
    np.savez(cache_npy, embs=arr_e, lats=arr_l)
    return arr_e, lats


def _evaluar_predicciones(
    nombre: str,
    casos: list[dict[str, str]],
    preds: list[str],
    latencias_ms: list[float],
    train_ms: float = 0.0,
    tamano_disco_kb: float = 0.0,
) -> dict[str, Any]:
    registros = [
        {
            "id": c["id"],
            "idioma": c["idioma"],
            "categoria": c["categoria"],
            "esperado": c["esperado"],
            "predicho": p,
            "latencia_ms": lat,
        }
        for c, p, lat in zip(casos, preds, latencias_ms)
    ]
    return {
        "estrategia": nombre,
        "train_time_ms": round(train_ms, 2),
        "modelo_guardado_kb": round(tamano_disco_kb, 2),
        "latencia_p50_ms": calcular_percentil(latencias_ms, 50),
        "latencia_p95_ms": calcular_percentil(latencias_ms, 95),
        "global": calcular_metricas_clasificacion(registros),
        "por_idioma": {
            idi: calcular_metricas_clasificacion([r for r in registros if r["idioma"] == idi])
            for idi in ("es", "en", "sv")
        },
        "por_categoria": {
            cat: calcular_metricas_clasificacion([r for r in registros if r["categoria"] == cat])
            for cat in CATEGORIAS
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark de 4 estrategias entrenadas (500 train -> 120 exam).")
    parser.add_argument("--laya-pkg", type=str, default=None)
    parser.add_argument("--salida-json", type=str, default=str(DIR_INFORMES / "bench_4_estrategias.json"))
    args = parser.parse_args()

    DIR_MODELOS_ENTRENADOS.mkdir(parents=True, exist_ok=True)
    train_casos = construir_entrenamiento_500()
    exam_casos = construir_examen_120()
    y_train = np.array([1 if c["esperado"] == "SI" else 0 for c in train_casos])

    print(f">> Train={len(train_casos)} | Exam={len(exam_casos)}", flush=True)

    # 1. Extraer features Laya ONNX INT4
    print(">> Extrayendo logits Laya ONNX INT4 (train y exam)...", flush=True)
    laya_tr, laya_lats_tr = _extraer_laya_features(train_casos, DIR_INFORMES / "_cache_laya_tr500.npz", args.laya_pkg)
    laya_ex, laya_lats_ex = _extraer_laya_features(exam_casos, DIR_INFORMES / "_cache_laya_ex120.npz", args.laya_pkg)

    # 2. Extraer embeddings bge-m3-Q4_K_M
    print(">> Extrayendo embeddings bge-m3-Q4_K_M (train y exam)...", flush=True)
    emb_tr, emb_lats_tr = _extraer_embeddings_gguf(train_casos, DIR_INFORMES / "_cache_emb_tr500.npz")
    emb_ex, emb_lats_ex = _extraer_embeddings_gguf(exam_casos, DIR_INFORMES / "_cache_emb_ex120.npz")

    # 3. Pre-etiquetador ultrarrapido Python (Reglas + TF-IDF char n-grams)
    print(">> Entrenando Pre-etiquetador Python (Reglas + TF-IDF)...", flush=True)
    t0 = time.perf_counter()
    textos_tr = [f"{c['categoria']} | {c['texto']}" for c in train_casos]
    textos_ex = [f"{c['categoria']} | {c['texto']}" for c in exam_casos]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=4000, sublinear_tf=True)
    X_tfidf_tr = vec.fit_transform(textos_tr)
    clf_tfidf = LogisticRegression(max_iter=500, C=2.0)
    clf_tfidf.fit(X_tfidf_tr, y_train)
    train_py_ms = (time.perf_counter() - t0) * 1000.0

    def _features_python(casos: list[dict[str, str]], textos: list[str]) -> tuple[np.ndarray, list[float]]:
        feats = []
        lats = []
        for c, t in zip(casos, textos):
            ts = time.perf_counter()
            p_reg, tiene_reg = evaluar_regla_python(c)
            p_tfidf = float(clf_tfidf.predict_proba(vec.transform([t]))[0, 1])
            lats.append(round((time.perf_counter() - ts) * 1000.0, 3))
            feats.append([p_tfidf, p_reg, tiene_reg])
        return np.array(feats, dtype=np.float32), lats

    py_tr, _ = _features_python(train_casos, textos_tr)
    py_ex, py_lats_ex = _features_python(exam_casos, textos_ex)

    ohe_tr = np.array([_onehot_categoria(c["categoria"]) for c in train_casos], dtype=np.float32)
    ohe_ex = np.array([_onehot_categoria(c["categoria"]) for c in exam_casos], dtype=np.float32)

    resultados: list[dict[str, Any]] = []

    # Baseline 0a: Laya ONNX INT4 zero-shot
    preds_0a = ["SI" if r[0] >= r[1] else "NO" for r in laya_ex]
    resultados.append(_evaluar_predicciones("0a_laya_onnx_zeroshot", exam_casos, preds_0a, laya_lats_ex))

    # Baseline 0b: Pre-etiquetador Python solo
    ruta_0b = DIR_MODELOS_ENTRENADOS / "pre_etiquetador_python.joblib"
    joblib.dump({"vec": vec, "clf": clf_tfidf}, ruta_0b)
    preds_0b = [
        "SI" if (r[1] if r[2] >= 0.9 else (0.5 * r[0] + 0.5 * r[1])) >= 0.5 else "NO"
        for r in py_ex
    ]
    resultados.append(
        _evaluar_predicciones(
            "0b_python_pretagger_solo",
            exam_casos,
            preds_0b,
            py_lats_ex,
            train_ms=train_py_ms,
            tamano_disco_kb=ruta_0b.stat().st_size / 1024.0,
        )
    )

    # Estrategia 1: Laya ONNX INT4 + Cabeza Calibrada
    t0 = time.perf_counter()
    X1_tr = np.hstack([laya_tr, ohe_tr])
    X1_ex = np.hstack([laya_ex, ohe_ex])
    sc1 = StandardScaler().fit(X1_tr)
    clf1 = LogisticRegression(max_iter=500, C=1.0).fit(sc1.transform(X1_tr), y_train)
    t1_ms = (time.perf_counter() - t0) * 1000.0
    ruta_1 = DIR_MODELOS_ENTRENADOS / "estrategia1_laya_calibrada.joblib"
    joblib.dump({"scaler": sc1, "clf": clf1}, ruta_1)
    # Cargar desde disco para verificar persistencia
    loaded1 = joblib.load(ruta_1)
    preds_1 = ["SI" if p == 1 else "NO" for p in loaded1["clf"].predict(loaded1["scaler"].transform(X1_ex))]
    resultados.append(
        _evaluar_predicciones("1_laya_onnx_calibrada", exam_casos, preds_1, laya_lats_ex, t1_ms, ruta_1.stat().st_size / 1024.0)
    )

    # Estrategia 2: Embeddings (bge-m3) + Clasificador Ligero
    t0 = time.perf_counter()
    X2_tr = np.hstack([emb_tr, ohe_tr])
    X2_ex = np.hstack([emb_ex, ohe_ex])
    sc2 = StandardScaler().fit(X2_tr)
    clf2 = LogisticRegression(max_iter=500, C=1.0).fit(sc2.transform(X2_tr), y_train)
    t2_ms = (time.perf_counter() - t0) * 1000.0
    ruta_2 = DIR_MODELOS_ENTRENADOS / "estrategia2_embeddings_bge.joblib"
    joblib.dump({"scaler": sc2, "clf": clf2}, ruta_2)
    loaded2 = joblib.load(ruta_2)
    preds_2 = ["SI" if p == 1 else "NO" for p in loaded2["clf"].predict(loaded2["scaler"].transform(X2_ex))]
    resultados.append(
        _evaluar_predicciones("2_embeddings_bge_clf", exam_casos, preds_2, emb_lats_ex, t2_ms, ruta_2.stat().st_size / 1024.0)
    )

    # Estrategia 3: Hibrido (Laya ONNX INT4 + Embeddings bge-m3)
    t0 = time.perf_counter()
    X3_tr = np.hstack([laya_tr, emb_tr, ohe_tr])
    X3_ex = np.hstack([laya_ex, emb_ex, ohe_ex])
    sc3 = StandardScaler().fit(X3_tr)
    clf3 = LogisticRegression(max_iter=500, C=0.5).fit(sc3.transform(X3_tr), y_train)
    t3_ms = (time.perf_counter() - t0) * 1000.0
    ruta_3 = DIR_MODELOS_ENTRENADOS / "estrategia3_hibrido_laya_emb.joblib"
    joblib.dump({"scaler": sc3, "clf": clf3}, ruta_3)
    loaded3 = joblib.load(ruta_3)
    preds_3 = ["SI" if p == 1 else "NO" for p in loaded3["clf"].predict(loaded3["scaler"].transform(X3_ex))]
    lats_3 = [round(a + b, 2) for a, b in zip(laya_lats_ex, emb_lats_ex)]
    resultados.append(
        _evaluar_predicciones("3_hibrido_laya_plus_emb", exam_casos, preds_3, lats_3, t3_ms, ruta_3.stat().st_size / 1024.0)
    )

    # Estrategia 4: Hibrido + Pre-etiquetador Ultrarrapido Python
    t0 = time.perf_counter()
    X4_tr = np.hstack([py_tr, laya_tr, emb_tr, ohe_tr])
    X4_ex = np.hstack([py_ex, laya_ex, emb_ex, ohe_ex])
    sc4 = StandardScaler().fit(X4_tr)
    clf4 = LogisticRegression(max_iter=500, C=0.5).fit(sc4.transform(X4_tr), y_train)
    t4_ms = train_py_ms + (time.perf_counter() - t0) * 1000.0
    ruta_4 = DIR_MODELOS_ENTRENADOS / "estrategia4_hibrido_con_pretagger.joblib"
    joblib.dump({"scaler": sc4, "clf": clf4, "vec": vec, "clf_tfidf": clf_tfidf}, ruta_4)
    loaded4 = joblib.load(ruta_4)
    preds_4 = ["SI" if p == 1 else "NO" for p in loaded4["clf"].predict(loaded4["scaler"].transform(X4_ex))]
    lats_4 = [round(p + a + b, 2) for p, a, b in zip(py_lats_ex, laya_lats_ex, emb_lats_ex)]
    resultados.append(
        _evaluar_predicciones("4_hibrido_con_python_pretagger", exam_casos, preds_4, lats_4, t4_ms, ruta_4.stat().st_size / 1024.0)
    )

    print("\n=== RESUMEN COMPARATIVO (EXAMEN 120 CASOS / 8 CATEGORIAS / ES-EN-SV) ===", flush=True)
    for r in resultados:
        g = r["global"]
        idi = r["por_idioma"]
        cats = {k: v["accuracy_pct"] for k, v in r["por_categoria"].items()}
        print(
            f"{r['estrategia']:<32} | Acc={g['accuracy_pct']:5.2f}% F1={g['f1_pct']:5.2f}% | "
            f"P50={r['latencia_p50_ms']:6.2f}ms | Train={r['train_time_ms']:6.1f}ms | "
            f"Disk={r['modelo_guardado_kb']:6.1f}KB | ES={idi['es']['accuracy_pct']}% EN={idi['en']['accuracy_pct']}% SV={idi['sv']['accuracy_pct']}%",
            flush=True,
        )
        print(f"   Cats: {cats}", flush=True)

    salida = Path(args.salida_json)
    salida.write_text(
        json.dumps(
            {
                "fecha_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "train_n": len(train_casos),
                "exam_n": len(exam_casos),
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
