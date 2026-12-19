# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Laboratorio OOF CV (StratifiedGroupKFold) de 10 arquitecturas hibridas y congelado de finalistas.

Motores ortogonales combinados:
- P: Pretagger estructural v2 (AST/JSON/TOML/SQL + checksums Mod-97/Luhn/DNI + Aho-Corasick, <0.2 ms)
- T: TF-IDF multilingue char+word por categoria (<0.4 ms)
- M: Model2Vec minishlab/potion-multilingual-128M (embeddings estaticos 256d en Rust, ~0.3 ms)
- L: Laya Multilingual ONNX INT4 (encoder de decision mmBERT 322M INT4, ~70 ms, 180 MB RAM)
- B: BAAI/bge-m3 Q4_K_M en llama-server --embeddings Vulkan (~82 ms, 700 MB RAM)
- D: MoritzLaurer/mDeBERTa-v3-base-mnli-xnli en OpenVINO GPU/CPU (~99 ms)

REGLA METODOLOGICA:
- No toca ni importa construir_examen_120().
- Evalua con StratifiedGroupKFold(n_splits=5) sobre dataset_desarrollo_limpio.jsonl (927 casos: 427 publicos train/val + 500 sinteticos).
- Reporta metricas tanto globales como exclusivamente sobre los 427 casos publicos reales.
- Entrena los modelos finales sobre los 927 casos de desarrollo y los congela en datos/informes/modelos_congelados/.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any, Optional

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_4_estrategias import _extraer_embeddings_gguf, _extraer_laya_features  # noqa: E402
from bench_decisor_multilingue import (  # noqa: E402
    DIR_INFORMES,
    calcular_metricas_clasificacion,
    calcular_percentil,
)
from dataset_examen_500 import CATEGORIAS  # noqa: E402
from pretagger_v2 import evaluar_pretagger_v2  # noqa: E402

RUTA_DEV = DIR_INFORMES / "dataset_desarrollo_limpio.jsonl"
DIR_CONGELADOS = DIR_INFORMES / "modelos_congelados"
ETIQUETAS_NLI = {"es": ("Sí.", "No."), "en": ("Yes.", "No."), "sv": ("Ja.", "Nej.")}


def sha256_fichero(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def cargar_dataset_dev(ruta: Path = RUTA_DEV) -> list[dict[str, Any]]:
    filas = []
    with open(ruta, encoding="utf-8") as f:
        for ln in f:
            if ln.strip():
                filas.append(json.loads(ln))
    return filas


def extraer_pretagger_v2_batch(casos: list[dict[str, Any]]) -> tuple[np.ndarray, list[float]]:
    feats = []
    lats = []
    for c in casos:
        t0 = time.perf_counter()
        out = evaluar_pretagger_v2(c)
        lats.append(round((time.perf_counter() - t0) * 1000.0, 4))
        feats.append(out["features"])
    return np.array(feats, dtype=np.float32), lats


def extraer_potion_batch(casos: list[dict[str, Any]], cache_npz: Path, scratch_pkg: Optional[str]) -> tuple[np.ndarray, list[float]]:
    if cache_npz.exists():
        d = np.load(cache_npz)
        return d["embs"], d["lats"].tolist()
    os.environ["HF_HUB_OFFLINE"] = "1"
    if scratch_pkg and scratch_pkg not in sys.path:
        sys.path.insert(0, scratch_pkg)
    from model2vec import StaticModel  # type: ignore

    model = StaticModel.from_pretrained("minishlab/potion-multilingual-128M")
    embs = []
    lats = []
    for c in casos:
        txt = f"{c['categoria']} | {c['pregunta']}\n{c['texto']}"
        t0 = time.perf_counter()
        v = model.encode([txt])[0]
        lats.append(round((time.perf_counter() - t0) * 1000.0, 4))
        embs.append(v)
    arr_e = np.array(embs, dtype=np.float32)
    arr_l = np.array(lats, dtype=np.float32)
    np.savez(cache_npz, embs=arr_e, lats=arr_l)
    return arr_e, lats


def extraer_mdeberta_ov_batch(casos: list[dict[str, Any]], cache_npz: Path, scratch_pkg: Optional[str]) -> tuple[np.ndarray, list[float]]:
    if cache_npz.exists():
        d = np.load(cache_npz)
        return d["feats"], d["lats"].tolist()
    os.environ["HF_HUB_OFFLINE"] = "1"
    if scratch_pkg and scratch_pkg not in sys.path:
        sys.path.insert(0, scratch_pkg)
    from huggingface_hub import hf_hub_download
    import openvino as ov  # type: ignore
    from transformers import AutoTokenizer

    repo = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
    tok = AutoTokenizer.from_pretrained(repo)
    onnx_path = hf_hub_download(repo, "onnx/model.onnx")
    core = ov.Core()
    device = "GPU" if "GPU" in core.available_devices else "CPU"
    compiled = core.compile_model(onnx_path, device)
    infer_req = compiled.create_infer_request()

    def _logits(p: str, h: str) -> np.ndarray:
        enc = tok(p, h, return_tensors="np", truncation=True, max_length=384)
        res = infer_req.infer(
            {
                "input_ids": enc["input_ids"].astype(np.int64),
                "attention_mask": enc["attention_mask"].astype(np.int64),
            }
        )
        return list(res.values())[0][0]

    feats = []
    lats = []
    for c in casos:
        lsi_txt, lno_txt = ETIQUETAS_NLI.get(c["idioma"], ("Yes.", "No."))
        t0 = time.perf_counter()
        log_si = _logits(c["texto"], f"{c['pregunta']} {lsi_txt}")
        log_no = _logits(c["texto"], f"{c['pregunta']} {lno_txt}")
        lats.append(round((time.perf_counter() - t0) * 1000.0, 2))
        s_si = float(log_si[0] - log_si[2])
        s_no = float(log_no[0] - log_no[2])
        diff = s_si - s_no
        prob_si = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, diff))))
        feats.append([s_si, s_no, diff, prob_si])

    arr_f = np.array(feats, dtype=np.float32)
    arr_l = np.array(lats, dtype=np.float32)
    np.savez(cache_npz, feats=arr_f, lats=arr_l)
    return arr_f, lats


def entrenar_modelos_base_fold(
    tr_idx: np.ndarray,
    va_idx: np.ndarray,
    casos: list[dict[str, Any]],
    y: np.ndarray,
    P: np.ndarray,
    M: np.ndarray,
    L: np.ndarray,
    B: np.ndarray,
    D: np.ndarray,
    ohe: np.ndarray,
) -> dict[str, np.ndarray]:
    """Entrena cada experto base SOLO en tr_idx y devuelve probabilidades SI en va_idx."""
    textos = [f"{c['categoria']} | {c['texto']}" for c in casos]
    txt_tr = [textos[i] for i in tr_idx]
    txt_va = [textos[i] for i in va_idx]
    y_tr = y[tr_idx]

    # 1. TF-IDF char + word
    vec_c = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=6000, sublinear_tf=True)
    Xc_tr = vec_c.fit_transform(txt_tr)
    Xc_va = vec_c.transform(txt_va)
    clf_tfidf = LogisticRegression(max_iter=600, C=1.5).fit(Xc_tr, y_tr)
    p_tfidf = clf_tfidf.predict_proba(Xc_va)[:, 1]

    # 2. Fast Python + TF-IDF (P + prob_tfidf + ohe)
    sc_py = StandardScaler().fit(P[tr_idx])
    p_tfidf_tr_in = clf_tfidf.predict_proba(Xc_tr)[:, 1:2]
    X_py_tr = np.hstack([sc_py.transform(P[tr_idx]), p_tfidf_tr_in, ohe[tr_idx]])
    X_py_va = np.hstack([sc_py.transform(P[va_idx]), p_tfidf[:, None], ohe[va_idx]])
    clf_py = LogisticRegression(max_iter=600, C=1.0).fit(X_py_tr, y_tr)
    p_fast_py = clf_py.predict_proba(X_py_va)[:, 1]

    # 3. Potion Model2Vec por categoria (M + P + ohe)
    XM_tr = np.hstack([M[tr_idx], P[tr_idx], ohe[tr_idx]])
    XM_va = np.hstack([M[va_idx], P[va_idx], ohe[va_idx]])
    sc_m = StandardScaler().fit(XM_tr)
    clf_m = LogisticRegression(max_iter=600, C=0.5).fit(sc_m.transform(XM_tr), y_tr)
    p_potion = clf_m.predict_proba(sc_m.transform(XM_va))[:, 1]

    # 4. Laya calibrada con interacciones por categoria
    inter_L_tr = (L[tr_idx, 2:3] * ohe[tr_idx])
    inter_L_va = (L[va_idx, 2:3] * ohe[va_idx])
    XL_tr = np.hstack([L[tr_idx], inter_L_tr, ohe[tr_idx]])
    XL_va = np.hstack([L[va_idx], inter_L_va, ohe[va_idx]])
    sc_l = StandardScaler().fit(XL_tr)
    clf_l = LogisticRegression(max_iter=600, C=1.0).fit(sc_l.transform(XL_tr), y_tr)
    p_laya = clf_l.predict_proba(sc_l.transform(XL_va))[:, 1]

    # 5. bge-m3 clasificador
    XB_tr = np.hstack([B[tr_idx], ohe[tr_idx]])
    XB_va = np.hstack([B[va_idx], ohe[va_idx]])
    sc_b = StandardScaler().fit(XB_tr)
    clf_b = LogisticRegression(max_iter=600, C=0.5).fit(sc_b.transform(XB_tr), y_tr)
    p_bge = clf_b.predict_proba(sc_b.transform(XB_va))[:, 1]

    # 6. mDeBERTa calibrada con interacciones por categoria
    inter_D_tr = (D[tr_idx, 2:3] * ohe[tr_idx])
    inter_D_va = (D[va_idx, 2:3] * ohe[va_idx])
    XD_tr = np.hstack([D[tr_idx], inter_D_tr, ohe[tr_idx]])
    XD_va = np.hstack([D[va_idx], inter_D_va, ohe[va_idx]])
    sc_d = StandardScaler().fit(XD_tr)
    clf_d = LogisticRegression(max_iter=600, C=1.0).fit(sc_d.transform(XD_tr), y_tr)
    p_mdeb = clf_d.predict_proba(sc_d.transform(XD_va))[:, 1]

    return {
        "tfidf": p_tfidf,
        "fast_py": p_fast_py,
        "potion": p_potion,
        "laya": p_laya,
        "bge": p_bge,
        "mdeb": p_mdeb,
    }


def construir_meta_features(probs_dict: dict[str, np.ndarray], P: np.ndarray, ohe: np.ndarray, claves: list[str]) -> np.ndarray:
    """Construye matriz de meta-features incluyendo interacciones experto x categoria."""
    cols = [P[:, 0:2]]  # prob_si y certeza estructural directa
    for k in claves:
        pk = probs_dict[k][:, None]
        cols.append(pk)
        cols.append((pk - 0.5) * ohe)
    cols.append(ohe)
    return np.hstack(cols)


def resumir_candidato(
    nombre: str,
    descripcion: str,
    casos: list[dict[str, Any]],
    probs_si: np.ndarray,
    lats_ms: list[float],
    ram_est_mb: float,
) -> dict[str, Any]:
    preds = ["SI" if p >= 0.5 else "NO" for p in probs_si]
    regs_all = [
        {
            "id": c["id"],
            "idioma": c["idioma"],
            "categoria": c["categoria"],
            "fuente_tipo": c["fuente_tipo"],
            "esperado": c["esperado"],
            "predicho": pr,
            "latencia_ms": lt,
        }
        for c, pr, lt in zip(casos, preds, lats_ms)
    ]
    regs_pub = [r for r in regs_all if r["fuente_tipo"].startswith("publico")]
    g_all = calcular_metricas_clasificacion(regs_all)
    g_pub = calcular_metricas_clasificacion(regs_pub)

    # Balanced accuracy en publicos
    rec_si = (g_pub["tp"] / (g_pub["tp"] + g_pub["fn"]) * 100.0) if (g_pub["tp"] + g_pub["fn"]) else 0.0
    rec_no = (g_pub["tn"] / (g_pub["tn"] + g_pub["fp"]) * 100.0) if (g_pub["tn"] + g_pub["fp"]) else 0.0
    bal_acc_pub = round(0.5 * (rec_si + rec_no), 2)

    return {
        "candidato": nombre,
        "descripcion": descripcion,
        "ram_estimada_mb": ram_est_mb,
        "latencia_media_ms": round(float(np.mean(lats_ms)), 2),
        "latencia_p50_ms": calcular_percentil(lats_ms, 50),
        "latencia_p95_ms": calcular_percentil(lats_ms, 95),
        "cv_total_927": g_all,
        "cv_publicos_427": {**g_pub, "balanced_accuracy_pct": bal_acc_pub},
        "por_idioma_total": {
            idi: calcular_metricas_clasificacion([r for r in regs_all if r["idioma"] == idi])["accuracy_pct"]
            for idi in ("es", "en", "sv")
        },
        "por_categoria_total": {
            cat: calcular_metricas_clasificacion([r for r in regs_all if r["categoria"] == cat])["accuracy_pct"]
            for cat in CATEGORIAS
        },
        "por_categoria_publicos": {
            cat: calcular_metricas_clasificacion([r for r in regs_pub if r["categoria"] == cat])["accuracy_pct"]
            for cat in CATEGORIAS
        },
    }


def entrenar_y_congelar_artefactos_finales(
    casos: list[dict[str, Any]],
    y: np.ndarray,
    P: np.ndarray,
    M: np.ndarray,
    L: np.ndarray,
    B: np.ndarray,
    D: np.ndarray,
    ohe: np.ndarray,
    oof_probs: dict[str, np.ndarray],
    ganador_por_cat: dict[str, str],
) -> dict[str, Any]:
    """Re-entrena los expertos base sobre los 927 casos y ajusta los meta-clasificadores sobre probabilidades OOF."""
    DIR_CONGELADOS.mkdir(parents=True, exist_ok=True)
    textos = [f"{c['categoria']} | {c['texto']}" for c in casos]

    vec_c = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=6000, sublinear_tf=True)
    Xc = vec_c.fit_transform(textos)
    clf_tfidf = LogisticRegression(max_iter=600, C=1.5).fit(Xc, y)

    sc_py = StandardScaler().fit(P)
    X_py = np.hstack([sc_py.transform(P), clf_tfidf.predict_proba(Xc)[:, 1:2], ohe])
    clf_py = LogisticRegression(max_iter=600, C=1.0).fit(X_py, y)

    XM = np.hstack([M, P, ohe])
    sc_m = StandardScaler().fit(XM)
    clf_m = LogisticRegression(max_iter=600, C=0.5).fit(sc_m.transform(XM), y)

    XL = np.hstack([L, L[:, 2:3] * ohe, ohe])
    sc_l = StandardScaler().fit(XL)
    clf_l = LogisticRegression(max_iter=600, C=1.0).fit(sc_l.transform(XL), y)

    XB = np.hstack([B, ohe])
    sc_b = StandardScaler().fit(XB)
    clf_b = LogisticRegression(max_iter=600, C=0.5).fit(sc_b.transform(XB), y)

    XD = np.hstack([D, D[:, 2:3] * ohe, ohe])
    sc_d = StandardScaler().fit(XD)
    clf_d = LogisticRegression(max_iter=600, C=1.0).fit(sc_d.transform(XD), y)

    # Meta-clasificadores entrenados sobre las probabilidades OOF (para no sobreajustar a expertos in-sample)
    X_meta_cpu = construir_meta_features(oof_probs, P, ohe, ["fast_py", "potion", "laya"])
    sc_meta_cpu = StandardScaler().fit(X_meta_cpu)
    clf_meta_cpu = LogisticRegression(max_iter=600, C=0.5).fit(sc_meta_cpu.transform(X_meta_cpu), y)

    X_meta_ligero = construir_meta_features(oof_probs, P, ohe, ["fast_py", "potion", "laya", "bge"])
    sc_meta_ligero = StandardScaler().fit(X_meta_ligero)
    clf_meta_ligero = LogisticRegression(max_iter=600, C=0.4).fit(sc_meta_ligero.transform(X_meta_ligero), y)

    X_meta_all = construir_meta_features(oof_probs, P, ohe, ["fast_py", "potion", "laya", "bge", "mdeb"])
    sc_meta_all = StandardScaler().fit(X_meta_all)
    clf_meta_all = LogisticRegression(max_iter=600, C=0.3).fit(sc_meta_all.transform(X_meta_all), y)

    bundle = {
        "version": "guarida_hibridos_v2_congelado",
        "categorias": list(CATEGORIAS),
        "vec_tfidf": vec_c,
        "clf_tfidf": clf_tfidf,
        "sc_py": sc_py,
        "clf_py": clf_py,
        "sc_potion": sc_m,
        "clf_potion": clf_m,
        "sc_laya": sc_l,
        "clf_laya": clf_l,
        "sc_bge": sc_b,
        "clf_bge": clf_b,
        "sc_mdeb": sc_d,
        "clf_mdeb": clf_d,
        "sc_meta_cpu": sc_meta_cpu,
        "clf_meta_cpu": clf_meta_cpu,
        "sc_meta_ligero": sc_meta_ligero,
        "clf_meta_ligero": clf_meta_ligero,
        "sc_meta_all": sc_meta_all,
        "clf_meta_all": clf_meta_all,
        "ganador_por_cat": ganador_por_cat,
        "umbral_cascada_certeza_estructural": 0.90,
        "umbral_cascada_confianza_rapida": 0.78,
        "umbral_cascada_nivel2_laya": 0.72,
    }
    ruta_bundle = DIR_CONGELADOS / "bundle_hibridos_v2.joblib"
    joblib.dump(bundle, ruta_bundle)
    return {
        "ruta_bundle": str(ruta_bundle),
        "tamano_kb": round(ruta_bundle.stat().st_size / 1024.0, 2),
        "sha256_bundle": sha256_fichero(ruta_bundle),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evalua 10 hibridaciones por StratifiedGroupKFold OOF y congela finalistas.")
    parser.add_argument("--laya-pkg", type=str, default=None)
    parser.add_argument("--salida-json", type=str, default=str(DIR_INFORMES / "bench_hibridos_cv.json"))
    args = parser.parse_args()

    casos = cargar_dataset_dev()
    n = len(casos)
    y = np.array([1 if c["esperado"] == "SI" else 0 for c in casos], dtype=np.int32)
    grupos = np.array([c["grupo_cv"] for c in casos])
    ohe = np.array([[1.0 if c["categoria"] == cat else 0.0 for cat in CATEGORIAS] for c in casos], dtype=np.float32)

    print(f">> Dataset desarrollo cargado: {n} casos ({sum(y)} SI / {n - sum(y)} NO)", flush=True)

    print(">> [1/5] Extrayendo Pretagger estructural v2...", flush=True)
    P, lats_P = extraer_pretagger_v2_batch(casos)

    print(">> [2/5] Extrayendo Model2Vec potion-multilingual-128M...", flush=True)
    M, lats_M = extraer_potion_batch(casos, DIR_INFORMES / "_cache_dev927_potion.npz", args.laya_pkg)

    print(">> [3/5] Extrayendo Laya Multilingual ONNX INT4...", flush=True)
    L, lats_L = _extraer_laya_features(casos, DIR_INFORMES / "_cache_dev927_laya.npz", args.laya_pkg)

    print(">> [4/5] Extrayendo Embeddings bge-m3-Q4_K_M (Vulkan)...", flush=True)
    B, lats_B = _extraer_embeddings_gguf(casos, DIR_INFORMES / "_cache_dev927_bgem3.npz")

    print(">> [5/5] Extrayendo mDeBERTa-v3-base-mnli-xnli (OpenVINO)...", flush=True)
    D, lats_D = extraer_mdeberta_ov_batch(casos, DIR_INFORMES / "_cache_dev927_mdeberta.npz", args.laya_pkg)

    # StratifiedGroupKFold (5 folds) para obtener probabilidades Out-of-Fold (OOF)
    sgkf = StratifiedGroupKFold(n_splits=5)
    claves_exp = ["tfidf", "fast_py", "potion", "laya", "bge", "mdeb"]
    oof_probs = {k: np.zeros(n, dtype=np.float64) for k in claves_exp}
    folds_asignados = np.zeros(n, dtype=np.int32)

    print(">> Ejecutando 5-Fold StratifiedGroupKFold para expertos base...", flush=True)
    for fold_idx, (tr_idx, va_idx) in enumerate(sgkf.split(P, y, grupos)):
        folds_asignados[va_idx] = fold_idx
        p_fold = entrenar_modelos_base_fold(tr_idx, va_idx, casos, y, P, M, L, B, D, ohe)
        for k in claves_exp:
            oof_probs[k][va_idx] = p_fold[k]

    # Stacking de segundo nivel tambien estrictamente Out-of-Fold usando los mismos folds!
    oof_stack_cpu = np.zeros(n, dtype=np.float64)
    oof_stack_ligero = np.zeros(n, dtype=np.float64)
    oof_stack_all = np.zeros(n, dtype=np.float64)
    oof_enrutado_cat = np.zeros(n, dtype=np.float64)

    X_meta_cpu_full = construir_meta_features(oof_probs, P, ohe, ["fast_py", "potion", "laya"])
    X_meta_ligero_full = construir_meta_features(oof_probs, P, ohe, ["fast_py", "potion", "laya", "bge"])
    X_meta_all_full = construir_meta_features(oof_probs, P, ohe, ["fast_py", "potion", "laya", "bge", "mdeb"])

    candidatos_cat = ["fast_py", "potion", "laya", "bge", "mdeb"]
    for fold_idx in range(5):
        va_mask = folds_asignados == fold_idx
        tr_mask = ~va_mask

        sc_c = StandardScaler().fit(X_meta_cpu_full[tr_mask])
        clf_c = LogisticRegression(max_iter=600, C=0.5).fit(sc_c.transform(X_meta_cpu_full[tr_mask]), y[tr_mask])
        oof_stack_cpu[va_mask] = clf_c.predict_proba(sc_c.transform(X_meta_cpu_full[va_mask]))[:, 1]

        sc_l = StandardScaler().fit(X_meta_ligero_full[tr_mask])
        clf_l_meta = LogisticRegression(max_iter=600, C=0.4).fit(sc_l.transform(X_meta_ligero_full[tr_mask]), y[tr_mask])
        oof_stack_ligero[va_mask] = clf_l_meta.predict_proba(sc_l.transform(X_meta_ligero_full[va_mask]))[:, 1]

        sc_a = StandardScaler().fit(X_meta_all_full[tr_mask])
        clf_a = LogisticRegression(max_iter=600, C=0.3).fit(sc_a.transform(X_meta_all_full[tr_mask]), y[tr_mask])
        oof_stack_all[va_mask] = clf_a.predict_proba(sc_a.transform(X_meta_all_full[va_mask]))[:, 1]

        # Enrutado por categoria aprendido SOLO en tr_mask
        for cat in CATEGORIAS:
            cat_tr = np.array([ (casos[i]["categoria"] == cat) and tr_mask[i] for i in range(n) ])
            cat_va = np.array([ (casos[i]["categoria"] == cat) and va_mask[i] for i in range(n) ])
            mejor_k = "potion"
            mejor_acc = -1.0
            for k in candidatos_cat:
                preds_k = (oof_probs[k][cat_tr] >= 0.5).astype(np.int32)
                acc_k = float(np.mean(preds_k == y[cat_tr]))
                if acc_k > mejor_acc:
                    mejor_acc = acc_k
                    mejor_k = k
            oof_enrutado_cat[cat_va] = oof_probs[mejor_k][cat_va]

    # Ganador global OOF por categoria para guardar en bundle congelado
    ganador_por_cat_global: dict[str, str] = {}
    lat_por_experto = {
        "fast_py": [a + 0.25 for a in lats_P],
        "potion": [a + b for a, b in zip(lats_P, lats_M)],
        "laya": lats_L,
        "bge": lats_B,
        "mdeb": lats_D,
    }
    for cat in CATEGORIAS:
        mask_cat = np.array([c["categoria"] == cat for c in casos])
        mejor_k = max(
            candidatos_cat,
            key=lambda k: float(np.mean(((oof_probs[k][mask_cat] >= 0.5).astype(np.int32)) == y[mask_cat])),
        )
        ganador_por_cat_global[cat] = mejor_k

    # Cascada 2 niveles: Nivel 1 (Pretagger duro >=0.90 o Potion confianza |2p-1| >= 0.78) -> Nivel 2 (Hibrido CPU Potion+Laya)
    oof_cascada_2 = np.zeros(n, dtype=np.float64)
    lats_cascada_2: list[float] = []
    n1_resueltos_c2 = 0
    for i in range(n):
        cert_est = float(P[i, 1])
        p_est = float(P[i, 0])
        p_pot = float(oof_probs["potion"][i])
        conf_pot = abs(2.0 * p_pot - 1.0)
        lat_n1 = lats_P[i] + lats_M[i]
        if cert_est >= 0.90:
            oof_cascada_2[i] = p_est
            lats_cascada_2.append(round(lats_P[i], 4))
            n1_resueltos_c2 += 1
        elif conf_pot >= 0.78 and casos[i]["categoria"] not in ("grounding", "adversarial"):
            oof_cascada_2[i] = p_pot
            lats_cascada_2.append(round(lat_n1, 4))
            n1_resueltos_c2 += 1
        else:
            oof_cascada_2[i] = oof_stack_cpu[i]
            lats_cascada_2.append(round(lat_n1 + lats_L[i], 2))

    # Cascada 3 niveles: Nivel 1 (Pretagger/Potion) -> Nivel 2 (Stack CPU con Laya) -> Nivel 3 (Super Stack 5 motores)
    oof_cascada_3 = np.zeros(n, dtype=np.float64)
    lats_cascada_3: list[float] = []
    for i in range(n):
        cert_est = float(P[i, 1])
        p_est = float(P[i, 0])
        p_pot = float(oof_probs["potion"][i])
        conf_pot = abs(2.0 * p_pot - 1.0)
        lat_n1 = lats_P[i] + lats_M[i]
        if cert_est >= 0.90:
            oof_cascada_3[i] = p_est
            lats_cascada_3.append(round(lats_P[i], 4))
        elif conf_pot >= 0.80 and casos[i]["categoria"] not in ("grounding", "adversarial"):
            oof_cascada_3[i] = p_pot
            lats_cascada_3.append(round(lat_n1, 4))
        else:
            p_c2 = float(oof_stack_cpu[i])
            conf_c2 = abs(2.0 * p_c2 - 1.0)
            if conf_c2 >= 0.72:
                oof_cascada_3[i] = p_c2
                lats_cascada_3.append(round(lat_n1 + lats_L[i], 2))
            else:
                oof_cascada_3[i] = oof_stack_all[i]
                lats_cascada_3.append(round(lat_n1 + lats_L[i] + lats_B[i] + lats_D[i], 2))

    # Cascada Ligera (<1 GB RAM, sin mDeBERTa):
    # - codigo/pii con certeza estructural >=0.90 -> Pretagger v2 (0.07 ms)
    # - grounding/adversarial -> Stacking CPU con Laya ONNX INT4 (~99 ms)
    # - resto: si Potion+TFIDF tiene alta confianza >=0.82 -> rapido (<2 ms), si no -> Stacking Ligero con bge-m3 (~185 ms)
    oof_cascada_ligera = np.zeros(n, dtype=np.float64)
    lats_cascada_ligera: list[float] = []
    for i in range(n):
        cat_i = casos[i]["categoria"]
        cert_est = float(P[i, 1])
        p_est = float(P[i, 0])
        p_fast = 0.5 * float(oof_probs["fast_py"][i]) + 0.5 * float(oof_probs["potion"][i])
        conf_fast = abs(2.0 * p_fast - 1.0)
        lat_n1 = lats_P[i] + lats_M[i] + 0.25
        if cert_est >= 0.90:
            oof_cascada_ligera[i] = p_est
            lats_cascada_ligera.append(round(lats_P[i], 4))
        elif cat_i in ("grounding", "adversarial"):
            oof_cascada_ligera[i] = oof_stack_cpu[i]
            lats_cascada_ligera.append(round(lat_n1 + lats_L[i], 2))
        elif conf_fast >= 0.82:
            oof_cascada_ligera[i] = p_fast
            lats_cascada_ligera.append(round(lat_n1, 4))
        else:
            oof_cascada_ligera[i] = oof_stack_ligero[i]
            lats_cascada_ligera.append(round(lat_n1 + lats_B[i], 2))

    lats_enrutado = [lat_por_experto[ganador_por_cat_global[casos[i]["categoria"]]][i] for i in range(n)]

    ranking = [
        resumir_candidato("B0_laya_onnx_zeroshot", "Baseline Laya ONNX INT4 zero-shot", casos, L[:, 3], lats_L, 180.4),
        resumir_candidato("H1_pretagger_v2_solo", "Parser estructural Python v2 (checksums + AST + Aho-Corasick)", casos, P[:, 0], lats_P, 25.0),
        resumir_candidato("H2_fast_python_tfidf", "Pretagger v2 + TF-IDF char n-grams", casos, oof_probs["fast_py"], lat_por_experto["fast_py"], 35.0),
        resumir_candidato("H3_ultrafast_potion", "FINALISTA RAPIDO: Pretagger v2 + Model2Vec Potion-128M (100% CPU)", casos, oof_probs["potion"], lat_por_experto["potion"], 210.0),
        resumir_candidato("H4_laya_calibrada_v2", "Laya ONNX INT4 + cabeza calibrada por categoria", casos, oof_probs["laya"], lats_L, 185.0),
        resumir_candidato("H5_bge_m3_calibrado", "Embeddings bge-m3 Q4_K_M + LogReg", casos, oof_probs["bge"], lats_B, 700.0),
        resumir_candidato("H6_mdeberta_calibrado", "mDeBERTa-v3 NLI OpenVINO + cabeza por categoria", casos, oof_probs["mdeb"], lats_D, 2800.0),
        resumir_candidato("H7_cascada_2_niveles_cpu", f"FINALISTA EQUILIBRADO: Cascada Python+Potion -> Laya ONNX ({round(100*n1_resueltos_c2/n,1)}% resuelto en <2ms)", casos, oof_cascada_2, lats_cascada_2, 360.0),
        resumir_candidato("H8_stacking_cpu_ligero", "Stacking OOF 100% CPU (Pretagger v2 + TF-IDF + Potion-128M + Laya ONNX)", casos, oof_stack_cpu, [round(a + b + c, 2) for a, b, c in zip(lats_P, lats_M, lats_L)], 360.0),
        resumir_candidato("H8b_cascada_ligera_sub1gb", "FINALISTA EQUILIBRADO (<1GB): Cascada Pretagger+Potion -> Laya (semantica) o bge-m3 (routing/intent)", casos, oof_cascada_ligera, lats_cascada_ligera, 920.0),
        resumir_candidato("H8c_stacking_ligero_sub1gb", "FINALISTA PRECISO (<1GB): Stacking Pretagger+TFIDF+Potion+Laya+bge-m3 (sin mDeBERTa)", casos, oof_stack_ligero, [round(a + b + c + d, 2) for a, b, c, d in zip(lats_P, lats_M, lats_L, lats_B)], 920.0),
        resumir_candidato("H9_enrutado_por_categoria", f"Especialista OOF por categoria ({ganador_por_cat_global})", casos, oof_enrutado_cat, lats_enrutado, 1200.0),
        resumir_candidato("H10_cascada_3_niveles", "Cascada 3 niveles (Potion -> Laya -> Super-Stack 5 motores)", casos, oof_cascada_3, lats_cascada_3, 3500.0),
        resumir_candidato("H11_super_stacking_5_motores", "FINALISTA PRECISO: Super-Stacking OOF 5 motores (Pretagger+TFIDF+Potion+Laya+bge-m3+mDeBERTa)", casos, oof_stack_all, [round(a + b + c + d + e, 2) for a, b, c, d, e in zip(lats_P, lats_M, lats_L, lats_B, lats_D)], 3600.0),
    ]

    print("\n=== RESULTADOS OUT-OF-FOLD CV (StratifiedGroupKFold 5-Fold | 927 Total / 427 Publicos Reales) ===", flush=True)
    for r in ranking:
        t = r["cv_total_927"]
        p = r["cv_publicos_427"]
        print(
            f"{r['candidato']:<30} | Pub427 Acc={p['accuracy_pct']:5.2f}% (Bal={p['balanced_accuracy_pct']:5.2f}% F1={p['f1_pct']:5.2f}%) | "
            f"All927 Acc={t['accuracy_pct']:5.2f}% | P50={r['latencia_p50_ms']:6.2f}ms Mean={r['latencia_media_ms']:6.2f}ms | RAM~{r['ram_estimada_mb']:5.0f}MB",
            flush=True,
        )

    info_bundle = entrenar_y_congelar_artefactos_finales(
        casos, y, P, M, L, B, D, ohe, oof_probs, ganador_por_cat_global
    )
    print(f"\n[CONGELADO] Bundle guardado: {info_bundle}", flush=True)

    salida = Path(args.salida_json)
    salida.write_text(
        json.dumps(
            {
                "fecha_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "metodologia": "StratifiedGroupKFold 5-fold Out-of-Fold (0 acceso a examen_120 ni splits test)",
                "n_total_dev": n,
                "n_publicos_dev": sum(1 for c in casos if c["fuente_tipo"].startswith("publico")),
                "ganador_por_categoria": ganador_por_cat_global,
                "bundle_congelado": info_bundle,
                "resultados": ranking,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"[OK] Guardado informe CV en: {salida}", flush=True)


if __name__ == "__main__":
    main()
