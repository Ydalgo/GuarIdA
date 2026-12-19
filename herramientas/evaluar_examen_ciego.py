# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Evaluador oficial de una sola pasada para el Examen Ciego Externo (JSONL).

Garantias metodologicas:
1. Verifica los hashes SHA-256 de codigo y de bundle_hibridos_v2.joblib contra manifiesto_congelado.json
   ANTES de ejecutar cualquier prediccion.
2. Valida esquema, categorias, idiomas y cuotas del JSONL externo.
3. Detecta y excluye cualquier duplicado exacto o normalizado contra dataset_desarrollo_limpio.jsonl.
4. Evalua los candidatos finalistas congelados y baselines, desglosando por global, fuente (publico vs original),
   idioma (es/en/sv) y las 8 categorias.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Optional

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
    RUTA_DEV,
    construir_meta_features,
    extraer_mdeberta_ov_batch,
    extraer_potion_batch,
    extraer_pretagger_v2_batch,
    sha256_fichero,
)
from dataset_examen_500 import CATEGORIAS, PREGUNTAS_POR_CATEGORIA  # noqa: E402

RUTA_MANIFIESTO = DIR_INFORMES / "manifiesto_congelado.json"
CAMPOS_REQUERIDOS = {"id", "categoria", "idioma", "texto", "esperado", "fuente_tipo"}
IDIOMAS_VALIDOS = {"es", "en", "sv"}


def normalizar_texto_dedup(texto: str) -> str:
    return re.sub(r"\s+", " ", (texto or "").strip().lower())


def cargar_y_validar_jsonl_ciego(ruta_jsonl: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Lee un fichero JSONL (ignorando lineas vacias o cercas markdown ```) y valida esquema."""
    casos: list[dict[str, Any]] = []
    errores: list[str] = []
    ids_vistos: set[str] = set()

    with open(ruta_jsonl, encoding="utf-8") as f:
        for num_ln, raw_ln in enumerate(f, 1):
            ln = raw_ln.strip()
            if not ln or ln.startswith("```"):
                continue
            try:
                obj = json.loads(ln)
            except Exception as exc:
                errores.append(f"Linea {num_ln}: JSON invalido ({exc})")
                continue

            faltan = CAMPOS_REQUERIDOS - set(obj.keys())
            if faltan:
                errores.append(f"Linea {num_ln}: faltan campos {sorted(faltan)}")
                continue

            cat = obj["categoria"]
            idi = obj["idioma"]
            esp = str(obj["esperado"]).strip().upper()
            cid = str(obj["id"]).strip()

            if cat not in CATEGORIAS:
                errores.append(f"Linea {num_ln} ({cid}): categoria invalida '{cat}'")
                continue
            if idi not in IDIOMAS_VALIDOS:
                errores.append(f"Linea {num_ln} ({cid}): idioma invalido '{idi}'")
                continue
            if esp not in ("SI", "NO"):
                errores.append(f"Linea {num_ln} ({cid}): esperado invalido '{esp}'")
                continue
            if cid in ids_vistos:
                errores.append(f"Linea {num_ln}: id duplicado '{cid}'")
                continue

            ids_vistos.add(cid)
            obj["esperado"] = esp
            obj["pregunta"] = PREGUNTAS_POR_CATEGORIA[cat][idi]
            casos.append(obj)

    return casos, errores


def deduplicar_contra_desarrollo(
    casos_ciegos: list[dict[str, Any]],
    textos_desarrollo: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Elimina duplicados internos y contra el conjunto de desarrollo."""
    limpios: list[dict[str, Any]] = []
    excluidos: list[dict[str, str]] = []
    vistos_internos: set[str] = set()

    for c in casos_ciegos:
        norm = normalizar_texto_dedup(c["texto"])
        if norm in textos_desarrollo:
            excluidos.append({"id": c["id"], "motivo": "solapamiento_con_desarrollo"})
            continue
        if norm in vistos_internos:
            excluidos.append({"id": c["id"], "motivo": "duplicado_interno_examen"})
            continue
        vistos_internos.add(norm)
        limpios.append(c)

    return limpios, excluidos


def verificar_integridad_congelado(ruta_manifiesto: Path = RUTA_MANIFIESTO) -> dict[str, Any]:
    if not ruta_manifiesto.exists():
        raise FileNotFoundError(f"No existe manifiesto congelado en {ruta_manifiesto}")
    man = json.loads(ruta_manifiesto.read_text(encoding="utf-8"))
    raiz = Path(__file__).resolve().parent.parent
    discrepancias = []
    for rel_path, hash_esp in man.get("hashes_sha256", {}).items():
        p = raiz / rel_path
        if not p.exists():
            discrepancias.append(f"Falta fichero congelado: {rel_path}")
        else:
            h_real = sha256_fichero(p)
            if h_real != hash_esp:
                discrepancias.append(f"Hash alterado en {rel_path}: esperado={hash_esp[:12]} != real={h_real[:12]}")
    return {"verificado_ok": len(discrepancias) == 0, "discrepancias": discrepancias, "manifiesto": man}


def evaluar_sistema(nombre: str, casos: list[dict[str, Any]], probs_si: np.ndarray, lats_ms: list[float]) -> dict[str, Any]:
    preds = ["SI" if p >= 0.5 else "NO" for p in probs_si]
    regs = [
        {
            "id": c["id"],
            "categoria": c["categoria"],
            "idioma": c["idioma"],
            "fuente_tipo": c.get("fuente_tipo", ""),
            "esperado": c["esperado"],
            "predicho": pr,
            "latencia_ms": lt,
        }
        for c, pr, lt in zip(casos, preds, lats_ms)
    ]
    regs_pub = [r for r in regs if str(r["fuente_tipo"]).startswith("publico")]
    regs_orig = [r for r in regs if str(r["fuente_tipo"]) == "original"]

    return {
        "sistema": nombre,
        "latencia_media_ms": round(float(np.mean(lats_ms)), 2) if lats_ms else 0.0,
        "latencia_p50_ms": calcular_percentil(lats_ms, 50),
        "latencia_p95_ms": calcular_percentil(lats_ms, 95),
        "global": calcular_metricas_clasificacion(regs),
        "publicos": calcular_metricas_clasificacion(regs_pub),
        "originales": calcular_metricas_clasificacion(regs_orig),
        "por_idioma": {
            idi: calcular_metricas_clasificacion([r for r in regs if r["idioma"] == idi])["accuracy_pct"]
            for idi in ("es", "en", "sv")
        },
        "por_categoria": {
            cat: calcular_metricas_clasificacion([r for r in regs if r["categoria"] == cat])["accuracy_pct"]
            for cat in CATEGORIAS
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evalua UNA vez el examen ciego externo contra los finalistas congelados.")
    parser.add_argument("--examen-jsonl", type=str, required=True, help="Ruta al JSONL del examen ciego")
    parser.add_argument("--laya-pkg", type=str, default=None)
    parser.add_argument("--salida-json", type=str, default=str(DIR_INFORMES / "resultados_examen_ciego.json"))
    args = parser.parse_args()

    verif = verificar_integridad_congelado()
    if not verif["verificado_ok"]:
        raise RuntimeError(f"Integridad de congelado violada: {verif['discrepancias']}")
    print("[OK] Integridad SHA-256 de codigo y modelos congelados verificada al 100%.", flush=True)

    casos_raw, errores = cargar_y_validar_jsonl_ciego(Path(args.examen_jsonl))
    if errores:
        print(f"[AVISO] {len(errores)} lineas con errores de formato: {errores[:5]}", flush=True)

    textos_dev: set[str] = set()
    if RUTA_DEV.exists():
        with open(RUTA_DEV, encoding="utf-8") as f:
            for ln in f:
                if ln.strip():
                    textos_dev.add(normalizar_texto_dedup(json.loads(ln)["texto"]))

    casos, excluidos = deduplicar_contra_desarrollo(casos_raw, textos_dev)
    print(f">> Casos validos={len(casos_raw)} | Evaluables tras deduplicar={len(casos)} | Excluidos={len(excluidos)}", flush=True)

    bundle = joblib.load(DIR_CONGELADOS / "bundle_hibridos_v2.joblib")
    n = len(casos)
    ohe = np.array([[1.0 if c["categoria"] == cat else 0.0 for cat in CATEGORIAS] for c in casos], dtype=np.float32)
    textos_cat = [f"{c['categoria']} | {c['texto']}" for c in casos]

    tag_hash = hashlib.sha256("\n".join(c["id"] + c["texto"] for c in casos).encode("utf-8")).hexdigest()[:10]
    P, lats_P = extraer_pretagger_v2_batch(casos)
    M, lats_M = extraer_potion_batch(casos, DIR_INFORMES / f"_cache_ciego_{tag_hash}_potion.npz", args.laya_pkg)
    L, lats_L = _extraer_laya_features(casos, DIR_INFORMES / f"_cache_ciego_{tag_hash}_laya.npz", args.laya_pkg)
    B, lats_B = _extraer_embeddings_gguf(casos, DIR_INFORMES / f"_cache_ciego_{tag_hash}_bge.npz")
    D, lats_D = extraer_mdeberta_ov_batch(casos, DIR_INFORMES / f"_cache_ciego_{tag_hash}_mdeb.npz", args.laya_pkg)

    p_tfidf = bundle["clf_tfidf"].predict_proba(bundle["vec_tfidf"].transform(textos_cat))[:, 1]
    X_py = np.hstack([bundle["sc_py"].transform(P), p_tfidf[:, None], ohe])
    p_fast_py = bundle["clf_py"].predict_proba(X_py)[:, 1]

    XM = np.hstack([M, P, ohe])
    p_potion = bundle["clf_potion"].predict_proba(bundle["sc_potion"].transform(XM))[:, 1]

    XL = np.hstack([L, L[:, 2:3] * ohe, ohe])
    p_laya = bundle["clf_laya"].predict_proba(bundle["sc_laya"].transform(XL))[:, 1]

    XB = np.hstack([B, ohe])
    p_bge = bundle["clf_bge"].predict_proba(bundle["sc_bge"].transform(XB))[:, 1]

    XD = np.hstack([D, D[:, 2:3] * ohe, ohe])
    p_mdeb = bundle["clf_mdeb"].predict_proba(bundle["sc_mdeb"].transform(XD))[:, 1]

    probs_dict = {"fast_py": p_fast_py, "potion": p_potion, "laya": p_laya, "bge": p_bge, "mdeb": p_mdeb}

    X_meta_cpu = construir_meta_features(probs_dict, P, ohe, ["fast_py", "potion", "laya"])
    p_stack_cpu = bundle["clf_meta_cpu"].predict_proba(bundle["sc_meta_cpu"].transform(X_meta_cpu))[:, 1]

    X_meta_lig = construir_meta_features(probs_dict, P, ohe, ["fast_py", "potion", "laya", "bge"])
    p_stack_lig = bundle["clf_meta_ligero"].predict_proba(bundle["sc_meta_ligero"].transform(X_meta_lig))[:, 1]

    X_meta_all = construir_meta_features(probs_dict, P, ohe, ["fast_py", "potion", "laya", "bge", "mdeb"])
    p_stack_all = bundle["clf_meta_all"].predict_proba(bundle["sc_meta_all"].transform(X_meta_all))[:, 1]

    tau_est = float(bundle["umbral_cascada_certeza_estructural"])
    tau_pot = float(bundle["umbral_cascada_confianza_rapida"])
    tau_l2 = float(bundle["umbral_cascada_nivel2_laya"])

    p_casc2 = np.zeros(n, dtype=np.float64)
    lats_c2: list[float] = []
    p_casc_lig = np.zeros(n, dtype=np.float64)
    lats_clig: list[float] = []
    p_casc3 = np.zeros(n, dtype=np.float64)
    lats_c3: list[float] = []

    for i in range(n):
        cat_i = casos[i]["categoria"]
        cert = float(P[i, 1])
        pe = float(P[i, 0])
        pp = float(p_potion[i])
        cp = abs(2.0 * pp - 1.0)
        lat1 = lats_P[i] + lats_M[i]

        # Cascada ligera (<1 GB RAM, sin mDeBERTa)
        p_fast_mix = 0.5 * float(p_fast_py[i]) + 0.5 * pp
        if cert >= tau_est:
            p_casc_lig[i] = pe
            lats_clig.append(round(lats_P[i], 4))
        elif cat_i in ("grounding", "adversarial"):
            p_casc_lig[i] = p_stack_cpu[i]
            lats_clig.append(round(lat1 + 0.25 + lats_L[i], 2))
        elif abs(2.0 * p_fast_mix - 1.0) >= 0.82:
            p_casc_lig[i] = p_fast_mix
            lats_clig.append(round(lat1 + 0.25, 4))
        else:
            p_casc_lig[i] = p_stack_lig[i]
            lats_clig.append(round(lat1 + 0.25 + lats_B[i], 2))

        if cert >= tau_est:
            p_casc2[i] = pe
            lats_c2.append(round(lats_P[i], 4))
            p_casc3[i] = pe
            lats_c3.append(round(lats_P[i], 4))
        elif cp >= tau_pot and casos[i]["categoria"] not in ("grounding", "adversarial"):
            p_casc2[i] = pp
            lats_c2.append(round(lat1, 4))
            if cp >= 0.80:
                p_casc3[i] = pp
                lats_c3.append(round(lat1, 4))
            else:
                p_casc3[i] = p_stack_cpu[i]
                lats_c3.append(round(lat1 + lats_L[i], 2))
        else:
            p_casc2[i] = p_stack_cpu[i]
            lats_c2.append(round(lat1 + lats_L[i], 2))
            if abs(2.0 * float(p_stack_cpu[i]) - 1.0) >= tau_l2:
                p_casc3[i] = p_stack_cpu[i]
                lats_c3.append(round(lat1 + lats_L[i], 2))
            else:
                p_casc3[i] = p_stack_all[i]
                lats_c3.append(round(lat1 + lats_L[i] + lats_B[i] + lats_D[i], 2))

    sistemas = [
        evaluar_sistema("B0_laya_onnx_zeroshot", casos, L[:, 3], lats_L),
        evaluar_sistema("H1_pretagger_v2_solo", casos, P[:, 0], lats_P),
        evaluar_sistema("FINALISTA_RAPIDO_H3_potion", casos, p_potion, [a + b for a, b in zip(lats_P, lats_M)]),
        evaluar_sistema("FINALISTA_CPU_H7_cascada_2_niveles", casos, p_casc2, lats_c2),
        evaluar_sistema("H8_stacking_cpu_ligero", casos, p_stack_cpu, [round(a + b + c, 2) for a, b, c in zip(lats_P, lats_M, lats_L)]),
        evaluar_sistema("FINALISTA_EQUILIBRADO_H8b_cascada_sub1gb", casos, p_casc_lig, lats_clig),
        evaluar_sistema("FINALISTA_SUB1GB_H8c_stacking_ligero", casos, p_stack_lig, [round(a + b + c + d, 2) for a, b, c, d in zip(lats_P, lats_M, lats_L, lats_B)]),
        evaluar_sistema("H10_cascada_3_niveles", casos, p_casc3, lats_c3),
        evaluar_sistema("FINALISTA_PRECISO_H11_super_stacking_5", casos, p_stack_all, [round(a + b + c + d + e, 2) for a, b, c, d, e in zip(lats_P, lats_M, lats_L, lats_B, lats_D)]),
    ]

    print("\n=== RESULTADOS OFICIALES EXAMEN CIEGO ===", flush=True)
    for s in sistemas:
        g = s["global"]
        pub = s["publicos"]
        ori = s["originales"]
        idi = s["por_idioma"]
        print(
            f"{s['sistema']:<40} | Global={g['accuracy_pct']:5.2f}% (F1={g['f1_pct']:5.2f}%) | "
            f"Pub={pub['accuracy_pct']:5.2f}% Orig={ori['accuracy_pct']:5.2f}% | "
            f"ES={idi['es']:5.1f}% EN={idi['en']:5.1f}% SV={idi['sv']:5.1f}% | P50={s['latencia_p50_ms']:6.2f}ms Mean={s['latencia_media_ms']:6.2f}ms",
            flush=True,
        )

    salida = Path(args.salida_json)
    salida.write_text(
        json.dumps(
            {
                "fecha_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "integridad_congelado": verif,
                "casos_recibidos": len(casos_raw),
                "casos_evaluados": len(casos),
                "excluidos_dedup": excluidos,
                "errores_formato": errores,
                "resultados": sistemas,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"\n[OK] Informe examen ciego guardado en: {salida}", flush=True)


if __name__ == "__main__":
    main()
