# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificacion de la idea

- **Titulo:** Arquitectura hibrida en cascada de decisores binarios multilingues (`Pretagger v2 + Model2Vec Potion + Laya ONNX INT4 + bge-m3`)
- **Identificador:** IDEA-099
- **Fecha de propuesta:** 2026-12-19
- **Estado:** En desarrollo
- **Prioridad estimada:** Media
- **Area del sistema afectada:** Enrutamiento / Seguridad / Orquestador (`llama.cpp` + CPU ONNX)

## 2. Origen y motivacion

**¿De donde surge la idea?**

Tras descartar en [`IDEA-098`](../DESCARTADAS/IDEA-098-decisor-binario-slm-ligero.md) el uso *zero-shot* de SLMs generativos (`48.3% - 56.1%`) e identificar fugas en el primer prototipo de reglas regex sobre el examen de 120 casos, se diseno un protocolo riguroso sin contaminacion: dataset de desarrollo con **427 casos reales de splits `train`/`validation` publicos** (`MASSIVE` ES/EN/SV, `deepset/prompt-injections`, `facebook/xnli`, `ai4privacy/pii-masking-200k`, `mbpp`, `customer-support-tickets`) + 500 sinteticos agrupados, validacion cruzada **StratifiedGroupKFold Out-of-Fold (5-fold)** y congelado criptografico SHA-256 previo a un examen ciego externo de 480 casos.

**¿Que necesidad o mejora aborda?**

Disponer de un sistema auxiliar ultrarrapido y preciso en hardware modesto (`< 1 GB` RAM) capaz de decidir en `ES`/`EN`/`SV` sobre 8 tareas ortogonales (`routing`, `seguridad`, `grounding`, `codigo`, `adversarial`, `pii_privacidad`, `urgencia_prioridad`, `intencion_accion`).

## 3. Descripcion de la propuesta

Combinar motores ortogonales donde cada uno cubre la debilidad estructural de los demas:
1. **Nivel 1 (`< 0.7 ms`, CPU pura):** [`pretagger_v2.py`](../../../herramientas/pretagger_v2.py) (parsers reales `ast.parse`/`json.loads`/`tomllib`, checksums matematicos IBAN Mod-97, Luhn, DNI/NIE Mod-23, Personnummer sueco, entropia de Shannon y automata Aho-Corasick) + embeddings estaticos en Rust **`Model2Vec minishlab/potion-multilingual-128M`** (101 idiomas) + TF-IDF.
2. **Nivel 2 Semantica relacional (`~77 ms`, `180 MB` RAM CPU):** **`androidli/laya-multilingual-onnx-int4`** calibrado por categoria para `grounding` y `adversarial`.
3. **Nivel 3 Intencion y enrutamiento (`~88 ms`, `700 MB` RAM):** **`bge-m3-Q4_K_M`** con cabeza lineal para consultas ambiguas de `routing`, `intencion_accion` y `seguridad`.

## 4. Beneficios esperados

- En validacion cruzada *Out-of-Fold* sobre los **427 casos publicos reales**, la cascada sub-1GB (`H8b_cascada_ligera_sub1gb`) alcanza **`91.80%` de precision (`F1 = 92.13%`)** con **`P50 = 0.68 ms` (`Media = 66.5 ms`)** y **`~920 MB` de RAM**, superando en **+14 a +33 puntos** a cualquier motor individual (`58.3% - 77.8%`).
- Variante 100% CPU sin `llama-server` (`H7_cascada_2_niveles_cpu` / `H8_stacking_cpu_ligero`): **`84.78% - 86.65%`** en publicos reales con solo **`~360 MB` de RAM**.

## 5. Riesgos, coste y dependencias

- Dependencias adicionales ligeras fuera del nucleo actual (`onnxruntime`, `model2vec-rs`, `pyahocorasick`), mantenidas aisladas del runtime principal mientras dura el estudio.
- Pendiente de superar el **examen ciego externo de 480 casos** sin reentrenar ni tocar umbrales.

## 6. Alternativas o enfoques posibles

1. **`H3_ultrafast_potion` (Mas rapido, ~210 MB RAM):** `P50 = 0.19 ms`, `71.66%` en publicos (`86.62%` global), ideal si no hay verificacion NLI (`grounding`/`adversarial`).
2. **`H8b_cascada_ligera_sub1gb` (Mas equilibrado, ~920 MB RAM):** `P50 = 0.68 ms` (`Media = 66.5 ms`), `91.80%` en publicos.
3. **`H11_super_stacking_5_motores` (Mas preciso, ~3.6 GB RAM):** incluye `mDeBERTa-v3 OpenVINO`, alcanzando `92.51%` en publicos (`P50 = 236.4 ms`), con menor relacion ganancia/RAM frente a `H8b`.

## 7. Criterio de activacion o cierre

- **Condiciones para pasar a planificacion / integracion en GuarIdA:** en el primer examen ciego externo de 480 casos ([`estudio_decisor_binario_slm.md`](../../BENCHMARKS/estudio_decisor_binario_slm.md), seccion 10), `H8b_cascada_ligera_sub1gb` alcanzo **`73.33%`** global (`80.0%` routing, `86.7%` seguridad, `86.7%` grounding, `88.3%` codigo) y `H1_pretagger_v2_solo` **`88.3%`** en PII y **`91.7%`** en codigo en `0.06 ms`, pero quedo por debajo del `>= 85%` global por un umbral de cascada mejorable en PII y menor precision en `urgencia`/`intencion_accion`/`adversarial`. Se mantiene en `EN_DESARROLLO`: candidato viable desde ya como **modulo auxiliar acotado** para `codigo`, `pii_privacidad`, `seguridad`, `grounding` y `routing` (no como sustituto general en `urgencia`/`intencion`).
- **Referencias vinculadas:** [`estudio_decisor_binario_slm.md`](../../BENCHMARKS/estudio_decisor_binario_slm.md), [`IDEA-098`](../DESCARTADAS/IDEA-098-decisor-binario-slm-ligero.md), [`bench_hibridos_cv.py`](../../../herramientas/bench_hibridos_cv.py).
