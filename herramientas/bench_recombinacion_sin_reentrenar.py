# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Recombinacion pura de capas y cascadas SIN reentrenar ningun peso.

Usa exactamente el bundle congelado (bundle_hibridos_v2.joblib) y las predicciones
ya cacheadas de los motores base para probar nuevas arquitecturas de capas
(quitando, anadiendo o intercambiando motores por categoria/umbral), reportando
tanto sobre los 480 casos del examen ciego como sobre los 927 casos de desarrollo.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from typing import Any, Callable

import joblib
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_4_estrategias import _extraer_embeddings_gguf, _extraer_laya_features  # noqa: E402
from bench_decisor_multilingue import (  # noqa: E402
    DIR_INFORMES,
    calcular_metricas_clasificacion,
    calcular_percentil,
)
from bench_hibridos_cv import (  # noqa: E402
    DIR_CONGELADOS,
    cargar_dataset_dev,
    construir_meta_features,
    extraer_mdeberta_ov_batch,
    extraer_potion_batch,
    extraer_pretagger_v2_batch,
)
from dataset_examen_500 import CATEGORIAS  # noqa: E402
from evaluar_examen_ciego import cargar_y_validar_jsonl_ciego  # noqa: E402


def _calcular_senales(casos: list[dict[str, Any]], tag: str, laya_pkg: str | None) -> dict[str, Any]:
    bundle = joblib.load(DIR_CONGELADOS / "bundle_hibridos_v2.joblib")
    ohe = np.array([[1.0 if c["categoria"] == cat else 0.0 for cat in CATEGORIAS] for c in casos], dtype=np.float32)
    textos_cat = [f"{c['categoria']} | {c['texto']}" for c in casos]

    P, lats_P = extraer_pretagger_v2_batch(casos)
    M, lats_M = extraer_potion_batch(casos, DIR_INFORMES / f"_cache_{tag}_potion.npz", laya_pkg)
    L, lats_L = _extraer_laya_features(casos, DIR_INFORMES / f"_cache_{tag}_laya.npz", laya_pkg)
    B, lats_B = _extraer_embeddings_gguf(casos, DIR_INFORMES / f"_cache_{tag}_bge.npz")
    D, lats_D = extraer_mdeberta_ov_batch(casos, DIR_INFORMES / f"_cache_{tag}_mdeb.npz", laya_pkg)

    p_tfidf = bundle["clf_tfidf"].predict_proba(bundle["vec_tfidf"].transform(textos_cat))[:, 1]
    p_fast_py = bundle["clf_py"].predict_proba(np.hstack([bundle["sc_py"].transform(P), p_tfidf[:, None], ohe]))[:, 1]
    p_potion = bundle["clf_potion"].predict_proba(bundle["sc_potion"].transform(np.hstack([M, P, ohe])))[:, 1]
    p_laya_cal = bundle["clf_laya"].predict_proba(bundle["sc_laya"].transform(np.hstack([L, L[:, 2:3] * ohe, ohe])))[:, 1]
    p_bge = bundle["clf_bge"].predict_proba(bundle["sc_bge"].transform(np.hstack([B, ohe])))[:, 1]
    p_mdeb = bundle["clf_mdeb"].predict_proba(bundle["sc_mdeb"].transform(np.hstack([D, D[:, 2:3] * ohe, ohe])))[:, 1]

    probs_dict = {"fast_py": p_fast_py, "potion": p_potion, "laya": p_laya_cal, "bge": p_bge, "mdeb": p_mdeb}
    p_stack_cpu = bundle["clf_meta_cpu"].predict_proba(
        bundle["sc_meta_cpu"].transform(construir_meta_features(probs_dict, P, ohe, ["fast_py", "potion", "laya"]))
    )[:, 1]
    p_stack_lig = bundle["clf_meta_ligero"].predict_proba(
        bundle["sc_meta_ligero"].transform(construir_meta_features(probs_dict, P, ohe, ["fast_py", "potion", "laya", "bge"]))
    )[:, 1]
    p_stack_all = bundle["clf_meta_all"].predict_proba(
        bundle["sc_meta_all"].transform(construir_meta_features(probs_dict, P, ohe, ["fast_py", "potion", "laya", "bge", "mdeb"]))
    )[:, 1]

    return {
        "P": P,
        "p_pretag": P[:, 0],
        "p_laya_b0": L[:, 3],
        "p_fast_py": p_fast_py,
        "p_potion": p_potion,
        "p_laya_cal": p_laya_cal,
        "p_bge": p_bge,
        "p_mdeb": p_mdeb,
        "p_stack_cpu": p_stack_cpu,
        "p_stack_lig": p_stack_lig,
        "p_stack_all": p_stack_all,
        "lats_P": lats_P,
        "lats_M": lats_M,
        "lats_L": lats_L,
        "lats_B": lats_B,
        "lats_D": lats_D,
    }


def _eval_regla(
    nombre: str,
    ram_mb: float,
    casos: list[dict[str, Any]],
    senales: dict[str, Any],
    fn_decidir: Callable[[int, dict[str, Any], dict[str, Any]], tuple[float, float]],
) -> dict[str, Any]:
    preds = []
    lats = []
    for i, c in enumerate(casos):
        prob, lat = fn_decidir(i, c, senales)
        preds.append("SI" if prob >= 0.5 else "NO")
        lats.append(round(lat, 2))
    regs = [
        {
            "id": c["id"],
            "categoria": c["categoria"],
            "idioma": c["idioma"],
            "esperado": c["esperado"],
            "predicho": pr,
            "latencia_ms": lt,
        }
        for c, pr, lt in zip(casos, preds, lats)
    ]
    g = calcular_metricas_clasificacion(regs)
    return {
        "nombre": nombre,
        "ram_mb": ram_mb,
        "acc": g["accuracy_pct"],
        "f1": g["f1_pct"],
        "p50_ms": calcular_percentil(lats, 50),
        "mean_ms": round(float(np.mean(lats)), 2),
        "es": calcular_metricas_clasificacion([r for r in regs if r["idioma"] == "es"])["accuracy_pct"],
        "en": calcular_metricas_clasificacion([r for r in regs if r["idioma"] == "en"])["accuracy_pct"],
        "sv": calcular_metricas_clasificacion([r for r in regs if r["idioma"] == "sv"])["accuracy_pct"],
        "cats": {cat: calcular_metricas_clasificacion([r for r in regs if r["categoria"] == cat])["accuracy_pct"] for cat in CATEGORIAS},
    }


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Recombinacion pura de capas sin reentrenar.")
    ap.add_argument("--examen-jsonl", type=str, default=r"d:\ydalgo\Escritorio\test\blocks\all.jsonl")
    ap.add_argument("--salida-json", type=str, default=str(DIR_INFORMES / "bench_recombinacion_sin_reentrenar.json"))
    args = ap.parse_args()

    laya_pkg = r"C:\Users\ydalgo\.gemini\antigravity\brain\32a72c85-e7c0-44f2-b759-7723594c18a2\scratch\laya_pkg"
    casos_exam, _ = cargar_y_validar_jsonl_ciego(Path(args.examen_jsonl))
    tag_hash = hashlib.sha256("\n".join(c["id"] + c["texto"] for c in casos_exam).encode("utf-8")).hexdigest()[:10]
    s_ex = _calcular_senales(casos_exam, f"ciego_{tag_hash}", laya_pkg)

    # Tambien cargar dev para comparar (nota: stack/expertos en dev son in-sample salvo para B0 y P)
    casos_dev = cargar_dataset_dev()
    s_dev = _calcular_senales(casos_dev, "dev927", laya_pkg)

    # Definir nuevas recombinaciones SIN reentrenar
    def r_h8b_original(i: int, c: dict[str, Any], s: dict[str, Any]) -> tuple[float, float]:
        cert = float(s["P"][i, 1])
        p_fast = 0.5 * float(s["p_fast_py"][i]) + 0.5 * float(s["p_potion"][i])
        lat1 = s["lats_P"][i] + s["lats_M"][i] + 0.25
        if cert >= 0.90:
            return float(s["p_pretag"][i]), s["lats_P"][i]
        if c["categoria"] in ("grounding", "adversarial"):
            return float(s["p_stack_cpu"][i]), lat1 + s["lats_L"][i]
        if abs(2.0 * p_fast - 1.0) >= 0.82:
            return p_fast, lat1
        return float(s["p_stack_lig"][i]), lat1 + s["lats_B"][i]

    def r_combo_a_pii_fix(i: int, c: dict[str, Any], s: dict[str, Any]) -> tuple[float, float]:
        if c["categoria"] in ("codigo", "pii_privacidad"):
            return float(s["p_pretag"][i]), s["lats_P"][i]
        return r_h8b_original(i, c, s)

    def r_combo_b_sub1gb_laya_b0_adv(i: int, c: dict[str, Any], s: dict[str, Any]) -> tuple[float, float]:
        cat = c["categoria"]
        if cat in ("codigo", "pii_privacidad"):
            return float(s["p_pretag"][i]), s["lats_P"][i]
        if cat == "adversarial":
            return float(s["p_laya_b0"][i]), s["lats_L"][i]
        if cat == "grounding":
            return float(s["p_stack_cpu"][i]), s["lats_P"][i] + s["lats_M"][i] + s["lats_L"][i]
        # routing, seguridad, urgencia, intencion: fast path o bge+stack_ligero
        p_fast = 0.5 * float(s["p_fast_py"][i]) + 0.5 * float(s["p_potion"][i])
        lat1 = s["lats_P"][i] + s["lats_M"][i] + 0.25
        if abs(2.0 * p_fast - 1.0) >= 0.82:
            return p_fast, lat1
        return float(s["p_stack_lig"][i]), lat1 + s["lats_B"][i]

    def r_combo_c_cpu_puro_360mb(i: int, c: dict[str, Any], s: dict[str, Any]) -> tuple[float, float]:
        cat = c["categoria"]
        if cat in ("codigo", "pii_privacidad"):
            return float(s["p_pretag"][i]), s["lats_P"][i]
        if cat == "adversarial":
            return float(s["p_laya_b0"][i]), s["lats_L"][i]
        if cat == "grounding":
            return float(s["p_stack_cpu"][i]), s["lats_P"][i] + s["lats_M"][i] + s["lats_L"][i]
        # 100% CPU sin bge-m3 ni mDeBERTa
        p_pot = float(s["p_potion"][i])
        lat1 = s["lats_P"][i] + s["lats_M"][i]
        if abs(2.0 * p_pot - 1.0) >= 0.78:
            return p_pot, lat1
        return float(s["p_stack_cpu"][i]), lat1 + s["lats_L"][i]

    def r_combo_d_voto_3_capas(i: int, c: dict[str, Any], s: dict[str, Any]) -> tuple[float, float]:
        # Voto ponderado: Pretagger (0.30) + Laya_B0 (0.20) + Laya_cal (0.20) + bge_m3 (0.30)
        cat = c["categoria"]
        if cat in ("codigo", "pii_privacidad"):
            return float(s["p_pretag"][i]), s["lats_P"][i]
        if cat == "adversarial":
            return 0.6 * float(s["p_laya_b0"][i]) + 0.4 * float(s["p_stack_all"][i]), s["lats_L"][i] + s["lats_D"][i]
        p = 0.25 * float(s["p_fast_py"][i]) + 0.25 * float(s["p_laya_b0"][i]) + 0.25 * float(s["p_laya_cal"][i]) + 0.25 * float(s["p_bge"][i])
        return p, s["lats_P"][i] + s["lats_L"][i] + s["lats_B"][i]

    def r_combo_e_bge_directo_rout_seg(i: int, c: dict[str, Any], s: dict[str, Any]) -> tuple[float, float]:
        cat = c["categoria"]
        if cat in ("codigo", "pii_privacidad"):
            return float(s["p_pretag"][i]), s["lats_P"][i]
        if cat == "adversarial":
            return float(s["p_laya_b0"][i]), s["lats_L"][i]
        if cat == "grounding":
            return float(s["p_stack_all"][i]), s["lats_L"][i] + s["lats_B"][i] + s["lats_D"][i]
        # routing/seguridad/urgencia/intencion con bge-m3 puro vs stack_lig
        return float(s["p_stack_lig"][i]), s["lats_P"][i] + s["lats_M"][i] + s["lats_L"][i] + s["lats_B"][i]

    def r_combo_f_voto_laya_pretag_bge_sub1gb(i: int, c: dict[str, Any], s: dict[str, Any]) -> tuple[float, float]:
        cat = c["categoria"]
        if cat in ("codigo", "pii_privacidad"):
            return float(s["p_pretag"][i]), s["lats_P"][i]
        if cat == "adversarial":
            return float(s["p_laya_b0"][i]), s["lats_L"][i]
        if cat == "grounding":
            return float(s["p_stack_cpu"][i]), s["lats_P"][i] + s["lats_M"][i] + s["lats_L"][i]
        if cat in ("routing", "seguridad"):
            return float(s["p_stack_lig"][i]), s["lats_P"][i] + s["lats_M"][i] + s["lats_L"][i] + s["lats_B"][i]
        # urgencia e intencion: promedio Pretagger_fast + Laya_B0 + bge
        p = (float(s["p_fast_py"][i]) + float(s["p_laya_b0"][i]) + float(s["p_bge"][i])) / 3.0
        return p, s["lats_P"][i] + s["lats_L"][i] + s["lats_B"][i]

    combos = [
        ("H8b_original_congelado", 920.0, r_h8b_original),
        ("Combo_A_H8b_con_PII_Python", 920.0, r_combo_a_pii_fix),
        ("Combo_B_sub1GB_LayaB0_Adv", 920.0, r_combo_b_sub1gb_laya_b0_adv),
        ("Combo_C_CPU_puro_360MB", 360.0, r_combo_c_cpu_puro_360mb),
        ("Combo_D_Voto_4_capas_H11_adv", 3500.0, r_combo_d_voto_3_capas),
        ("Combo_E_Especialistas_Full", 3500.0, r_combo_e_bge_directo_rout_seg),
        ("Combo_F_Consenso_sub1GB", 920.0, r_combo_f_voto_laya_pretag_bge_sub1gb),
    ]

    print("=== RECOMBINACIONES SIN REENTRENAR (EXAMEN CIEGO 480 CASOS) ===", flush=True)
    res_lista = []
    for nom, ram, fn in combos:
        re_ex = _eval_regla(nom, ram, casos_exam, s_ex, fn)
        re_dv = _eval_regla(nom, ram, casos_dev, s_dev, fn)
        re_ex["dev927_acc"] = re_dv["acc"]
        res_lista.append(re_ex)
        print(
            f"{nom:<32} | RAM={ram:5.0f}MB | Exam480={re_ex['acc']:5.2f}% (F1={re_ex['f1']:5.2f}%) | "
            f"ES={re_ex['es']:5.1f}% EN={re_ex['en']:5.1f}% SV={re_ex['sv']:5.1f}% | "
            f"P50={re_ex['p50_ms']:6.2f}ms Mean={re_ex['mean_ms']:6.2f}ms | Dev927={re_dv['acc']:5.2f}%",
            flush=True,
        )
        print(f"   Cats: {re_ex['cats']}", flush=True)

    out_path = Path(args.salida_json)
    out_path.write_text(json.dumps(res_lista, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[OK] Guardado en {out_path}", flush=True)


if __name__ == "__main__":
    main()
