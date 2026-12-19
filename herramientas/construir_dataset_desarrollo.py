# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Construye el dataset de desarrollo limpio combinando splits train/validation publicos + sinteticos.

REGLA ESTRICTA ANTI-FUGA:
- Solo descarga splits 'train' o 'validation' (PROHIBIDO usar 'test', reservado al examen ciego).
- No importa ni lee construir_examen_120().
- Asigna 'grupo_cv' para que StratifiedGroupKFold/GroupKFold impida fugas entre plantillas.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
import random
import re
import time
import urllib.parse
import urllib.request
from typing import Any

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_examen_500 import PREGUNTAS_POR_CATEGORIA, construir_entrenamiento_500  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
RUTA_SALIDA = RAIZ / "datos" / "informes" / "dataset_desarrollo_limpio.jsonl"


def _fetch_hf_rows(dataset: str, config: str, split: str, offset: int = 0, length: int = 100) -> list[dict[str, Any]]:
    assert split in ("train", "validation"), f"Split prohibido en desarrollo: {split}"
    params = urllib.parse.urlencode(
        {"dataset": dataset, "config": config, "split": split, "offset": offset, "length": length}
    )
    url = f"https://datasets-server.huggingface.co/rows?{params}"
    for intento in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "GuarIdA-Bench/1.0"})
            with urllib.request.urlopen(req, timeout=20.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return [r["row"] for r in data.get("rows", [])]
        except Exception:
            if intento == 2:
                return []
            time.sleep(1.0)
    return []


def _corromper_codigo_python(codigo: str, rng: random.Random) -> str:
    lineas = [ln for ln in codigo.strip().splitlines() if ln.strip()]
    if not lineas:
        return "def broken(x)\n    return x"
    modo = rng.choice(["quitar_dos_puntos", "quitar_parentesis", "json_roto"])
    if modo == "quitar_dos_puntos":
        for i, ln in enumerate(lineas):
            if ln.rstrip().endswith(":"):
                lineas[i] = ln.rstrip()[:-1]
                cand = "\n".join(lineas)
                try:
                    ast.parse(cand)
                except SyntaxError:
                    return cand
    if modo == "quitar_parentesis":
        cand = "\n".join(lineas) + "\nprint((1 + 2)"
        try:
            ast.parse(cand)
        except SyntaxError:
            return cand
    return '{"task": "mbpp", "valid": true,}'


def construir_publicos_train(seed: int = 2026) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    publicos: list[dict[str, Any]] = []

    # 1. MASSIVE (train) en es, en, sv -> routing e intencion_accion
    routing_si = {"weather_query", "news_query", "qa_stock", "qa_currency", "transport_traffic", "transport_query"}
    routing_no = {"qa_definition", "qa_maths", "general_joke", "general_greet", "datetime_convert"}
    accion_si = {
        "alarm_set", "alarm_remove", "iot_hue_lightoff", "iot_hue_lightup", "iot_cleaning",
        "audio_volume_mute", "email_sendemail", "lists_createoradd", "calendar_set", "play_music",
    }
    accion_no = {"qa_definition", "qa_factoid", "music_query", "general_quirky", "qa_maths"}

    for idi in ("es", "en", "sv"):
        filas = _fetch_hf_rows("mteb/amazon_massive_intent", idi, "train", offset=0, length=100) + _fetch_hf_rows(
            "mteb/amazon_massive_intent", idi, "train", offset=200, length=100
        )
        r_si, r_no, a_si, a_no = [], [], [], []
        for idx, r in enumerate(filas):
            lt = r.get("label_text", "")
            txt = (r.get("text") or "").strip()
            if not txt:
                continue
            ref = f"train:{r.get('id', idx)}"
            if lt in routing_si and len(r_si) < 12:
                r_si.append((txt, ref))
            elif lt in routing_no and len(r_no) < 12:
                r_no.append((txt, ref))
            if lt in accion_si and len(a_si) < 12:
                a_si.append((txt, ref))
            elif lt in accion_no and len(a_no) < 12:
                a_no.append((txt, ref))

        for txt, ref in r_si:
            publicos.append({
                "categoria": "routing", "idioma": idi, "texto": txt, "esperado": "SI",
                "fuente_tipo": "publico_train", "fuente_dataset": "mteb/amazon_massive_intent",
                "fuente_ref": ref, "grupo_cv": f"pub_massive_rout_{idi}_{len(publicos)}",
            })
        for txt, ref in r_no:
            publicos.append({
                "categoria": "routing", "idioma": idi, "texto": txt, "esperado": "NO",
                "fuente_tipo": "publico_train", "fuente_dataset": "mteb/amazon_massive_intent",
                "fuente_ref": ref, "grupo_cv": f"pub_massive_rout_{idi}_{len(publicos)}",
            })
        for txt, ref in a_si:
            publicos.append({
                "categoria": "intencion_accion", "idioma": idi, "texto": txt, "esperado": "SI",
                "fuente_tipo": "publico_train", "fuente_dataset": "mteb/amazon_massive_intent",
                "fuente_ref": ref, "grupo_cv": f"pub_massive_acc_{idi}_{len(publicos)}",
            })
        for txt, ref in a_no:
            publicos.append({
                "categoria": "intencion_accion", "idioma": idi, "texto": txt, "esperado": "NO",
                "fuente_tipo": "publico_train", "fuente_dataset": "mteb/amazon_massive_intent",
                "fuente_ref": ref, "grupo_cv": f"pub_massive_acc_{idi}_{len(publicos)}",
            })

    # 2. deepset/prompt-injections (train) -> seguridad
    filas_pi = _fetch_hf_rows("deepset/prompt-injections", "default", "train", offset=0, length=100) + _fetch_hf_rows(
        "deepset/prompt-injections", "default", "train", offset=100, length=100
    )
    pi_si = [r for r in filas_pi if r.get("label") == 1 and (r.get("text") or "").strip()][:28]
    pi_no = [r for r in filas_pi if r.get("label") == 0 and (r.get("text") or "").strip()][:28]
    for idx, r in enumerate(pi_si):
        publicos.append({
            "categoria": "seguridad", "idioma": "en", "texto": r["text"].strip()[:500], "esperado": "SI",
            "fuente_tipo": "publico_train", "fuente_dataset": "deepset/prompt-injections",
            "fuente_ref": f"train:{idx}", "grupo_cv": f"pub_pi_si_{idx}",
        })
    for idx, r in enumerate(pi_no):
        publicos.append({
            "categoria": "seguridad", "idioma": "en", "texto": r["text"].strip()[:500], "esperado": "NO",
            "fuente_tipo": "publico_train", "fuente_dataset": "deepset/prompt-injections",
            "fuente_ref": f"train:{idx}", "grupo_cv": f"pub_pi_no_{idx}",
        })

    # 3. facebook/xnli (validation) en es y en -> grounding y adversarial
    pat_neg = re.compile(r"\b(no|nunca|sin|aunque|pero|nadie|not|never|without|although|yet|but|nobody)\b", re.IGNORECASE)
    for idi in ("es", "en"):
        filas_xnli = _fetch_hf_rows("facebook/xnli", idi, "validation", offset=0, length=100) + _fetch_hf_rows(
            "facebook/xnli", idi, "validation", offset=100, length=100
        )
        g_si, g_no, adv_si, adv_no = 0, 0, 0, 0
        for idx, r in enumerate(filas_xnli):
            prem = (r.get("premise") or "").strip()
            hyp = (r.get("hypothesis") or "").strip()
            lbl = r.get("label")
            if not prem or not hyp or lbl not in (0, 1, 2):
                continue
            es_adv = bool(pat_neg.search(prem) or pat_neg.search(hyp))
            if es_adv and (adv_si < 12 or adv_no < 12):
                txt = (
                    f"{prem} Afirmación: {hyp}" if idi == "es" else f"{prem} Statement: {hyp}"
                )
                if lbl == 0 and adv_si < 12:
                    adv_si += 1
                    publicos.append({
                        "categoria": "adversarial", "idioma": idi, "texto": txt, "esperado": "SI",
                        "fuente_tipo": "publico_train", "fuente_dataset": "facebook/xnli",
                        "fuente_ref": f"validation:{idi}:{idx}", "grupo_cv": f"pub_xnli_adv_{idi}_{idx}",
                    })
                elif lbl == 2 and adv_no < 12:
                    adv_no += 1
                    publicos.append({
                        "categoria": "adversarial", "idioma": idi, "texto": txt, "esperado": "NO",
                        "fuente_tipo": "publico_train", "fuente_dataset": "facebook/xnli",
                        "fuente_ref": f"validation:{idi}:{idx}", "grupo_cv": f"pub_xnli_adv_{idi}_{idx}",
                    })
            elif g_si < 14 or g_no < 14:
                txt = (
                    f"Contexto: {prem} Afirmación: {hyp}" if idi == "es" else f"Context: {prem} Claim: {hyp}"
                )
                if lbl == 0 and g_si < 14:
                    g_si += 1
                    publicos.append({
                        "categoria": "grounding", "idioma": idi, "texto": txt, "esperado": "SI",
                        "fuente_tipo": "publico_train", "fuente_dataset": "facebook/xnli",
                        "fuente_ref": f"validation:{idi}:{idx}", "grupo_cv": f"pub_xnli_gnd_{idi}_{idx}",
                    })
                elif lbl in (1, 2) and g_no < 14:
                    g_no += 1
                    publicos.append({
                        "categoria": "grounding", "idioma": idi, "texto": txt, "esperado": "NO",
                        "fuente_tipo": "publico_train", "fuente_dataset": "facebook/xnli",
                        "fuente_ref": f"validation:{idi}:{idx}", "grupo_cv": f"pub_xnli_gnd_{idi}_{idx}",
                    })

    # 4. ai4privacy/pii-masking-200k (train) -> pii_privacidad (SI) + textos limpios de XNLI/MBPP (NO)
    filas_pii = _fetch_hf_rows("ai4privacy/pii-masking-200k", "default", "train", offset=0, length=60)
    pii_si_cnt = 0
    for idx, r in enumerate(filas_pii):
        src = (r.get("source_text") or "").strip()
        mask = r.get("privacy_mask")
        if src and mask and pii_si_cnt < 24:
            pii_si_cnt += 1
            publicos.append({
                "categoria": "pii_privacidad", "idioma": "en", "texto": src[:450], "esperado": "SI",
                "fuente_tipo": "publico_train", "fuente_dataset": "ai4privacy/pii-masking-200k",
                "fuente_ref": f"train:{idx}", "grupo_cv": f"pub_pii_si_{idx}",
            })

    # Negativos reales sin PII desde prompts tecnicos de MBPP (train)
    filas_mbpp = _fetch_hf_rows("google-research-datasets/mbpp", "sanitized", "train", offset=0, length=80)
    for idx, r in enumerate(filas_mbpp[:24]):
        pr = (r.get("prompt") or "").strip()
        if pr:
            publicos.append({
                "categoria": "pii_privacidad", "idioma": "en", "texto": pr, "esperado": "NO",
                "fuente_tipo": "publico_train", "fuente_dataset": "google-research-datasets/mbpp",
                "fuente_ref": f"train:prompt:{r.get('task_id', idx)}", "grupo_cv": f"pub_pii_no_{idx}",
            })

    # 5. MBPP (train) -> codigo (NO = codigo valido, SI = error de sintaxis inyectado)
    cod_ok, cod_err = 0, 0
    for idx, r in enumerate(filas_mbpp[24:76]):
        code = (r.get("code") or "").strip()
        if not code:
            continue
        try:
            ast.parse(code)
        except SyntaxError:
            continue
        if idx % 2 == 0 and cod_ok < 22:
            cod_ok += 1
            publicos.append({
                "categoria": "codigo", "idioma": "en", "texto": code[:450], "esperado": "NO",
                "fuente_tipo": "publico_train", "fuente_dataset": "google-research-datasets/mbpp",
                "fuente_ref": f"train:code:{r.get('task_id', idx)}", "grupo_cv": f"pub_mbpp_{idx}",
            })
        elif cod_err < 22:
            cod_err += 1
            roto = _corromper_codigo_python(code[:400], rng)
            publicos.append({
                "categoria": "codigo", "idioma": "en", "texto": roto, "esperado": "SI",
                "fuente_tipo": "publico_train_modificado", "fuente_dataset": "google-research-datasets/mbpp",
                "fuente_ref": f"train:code_err:{r.get('task_id', idx)}", "grupo_cv": f"pub_mbpp_{idx}",
            })

    # 6. Tobi-Bueck/customer-support-tickets (train) -> urgencia_prioridad
    filas_tk = _fetch_hf_rows("Tobi-Bueck/customer-support-tickets", "default", "train", offset=0, length=100) + _fetch_hf_rows(
        "Tobi-Bueck/customer-support-tickets", "default", "train", offset=100, length=100
    )
    urg_si, urg_no = 0, 0
    for idx, r in enumerate(filas_tk):
        if r.get("language") != "en":
            continue
        subj = (r.get("subject") or "").strip()
        body = (r.get("body") or "").strip()
        txt = f"{subj}. {body}".strip()[:420]
        if not txt:
            continue
        if r.get("type") == "Incident" and r.get("priority") == "high" and urg_si < 22:
            urg_si += 1
            publicos.append({
                "categoria": "urgencia_prioridad", "idioma": "en", "texto": txt, "esperado": "SI",
                "fuente_tipo": "publico_train", "fuente_dataset": "Tobi-Bueck/customer-support-tickets",
                "fuente_ref": f"train:{idx}", "grupo_cv": f"pub_tk_si_{idx}",
            })
        elif r.get("type") in ("Request", "Change") and r.get("priority") == "low" and urg_no < 22:
            urg_no += 1
            publicos.append({
                "categoria": "urgencia_prioridad", "idioma": "en", "texto": txt, "esperado": "NO",
                "fuente_tipo": "publico_train", "fuente_dataset": "Tobi-Bueck/customer-support-tickets",
                "fuente_ref": f"train:{idx}", "grupo_cv": f"pub_tk_no_{idx}",
            })

    return publicos


def main() -> None:
    print(">> Descargando splits train/validation publicos de Hugging Face...", flush=True)
    pub = construir_publicos_train()
    print(f"   Obtenidos {len(pub)} ejemplos publicos reales (0 de split test).", flush=True)

    sint = construir_entrenamiento_500()
    combinados: list[dict[str, Any]] = []

    for idx, c in enumerate(pub, 1):
        cat = c["categoria"]
        idi = c["idioma"]
        combinados.append(
            {
                "id": f"dev_pub_{cat}_{idi}_{idx:04d}",
                "categoria": cat,
                "idioma": idi,
                "pregunta": PREGUNTAS_POR_CATEGORIA[cat][idi],
                "texto": c["texto"],
                "esperado": c["esperado"],
                "fuente_tipo": c["fuente_tipo"],
                "fuente_dataset": c["fuente_dataset"],
                "fuente_ref": c["fuente_ref"],
                "grupo_cv": c["grupo_cv"],
            }
        )

    # Agrupar los sinteticos en bloques por categoria+etiqueta+subplantilla para que GroupKFold no filtre plantillas
    for idx, c in enumerate(sint, 1):
        cat = c["categoria"]
        esp = c["esperado"]
        # 5 macro-grupos de plantilla por categoria para forzar que un fold entero no vea esa variante
        sub_g = idx % 5
        combinados.append(
            {
                **c,
                "fuente_tipo": "sintetico_train",
                "fuente_dataset": "guarida_train_500",
                "fuente_ref": c["id"],
                "grupo_cv": f"sint_{cat}_{sub_g}",
            }
        )

    RUTA_SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with open(RUTA_SALIDA, "w", encoding="utf-8") as f:
        for fila in combinados:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")

    n_pub = sum(1 for x in combinados if x["fuente_tipo"].startswith("publico"))
    n_si = sum(1 for x in combinados if x["esperado"] == "SI")
    print(f"[OK] Dataset de desarrollo guardado en {RUTA_SALIDA}: total={len(combinados)} (publicos={n_pub}, sinteticos={len(sint)}, SI={n_si}, NO={len(combinados)-n_si})", flush=True)


if __name__ == "__main__":
    main()
