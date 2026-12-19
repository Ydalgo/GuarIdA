# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificacion de la idea

- **Titulo:** Stack hibrido en cascada (`Combo_B` / `Combo_C`) para GuarIdA con ampliacion de entrenamiento y autoentrenamiento continuo local
- **Identificador:** IDEA-099
- **Fecha de propuesta:** 2026-12-19
- **Estado:** En desarrollo (validado en 960 casos ciegos; pendiente de ampliacion de corpus e integracion en chat/worker)
- **Prioridad estimada:** Media-Alta
- **Area del sistema afectada:** Orquestador / Enrutamiento / Seguridad DLP / RAG / `GuarIdA Local Worker`

## 2. Origen y motivacion

**¿De donde surge la idea?**

Tras descartar en [`IDEA-098`](../DESCARTADAS/IDEA-098-decisor-binario-slm-ligero.md) los SLMs generativos *zero-shot* (`48.3%–56.1%`) y validar el sistema congelado sobre **dos examenes ciegos independientes de 480 casos cada uno (`960` casos totales en `ES`/`EN`/`SV`, 0 duplicados)** en [`estudio_decisor_binario_slm.md`](../../BENCHMARKS/estudio_decisor_binario_slm.md).

**¿Que necesidad o mejora aborda?**

Aliviar al modelo generativo principal en hardware modesto ejecutando en **CPU y con minima RAM (`360–920 MB`)** tareas previas y de vigilancia (`codigo`, `pii_privacidad`, `seguridad`, `grounding`, `routing`) en milisegundos, y dotar al sistema de un mecanismo de **autoentrenamiento seguro** para mejorar continuamente las categorias implicitas (`urgencia_prioridad`, `intencion_accion`, `adversarial`).

## 3. Descripcion de la propuesta

### 3.1 Arquitectura del Stack Ganador (`Combo_B_sub1GB_LayaB0_Adv` y perfil `Combo_C_CPU_puro_360MB`)
1. **Capa 1 — Python Estructural Determinista ([`pretagger_v2.py`](../../../herramientas/pretagger_v2.py), `< 0.1 ms`, `~25 MB` RAM):**
   - `codigo` (`90.0%–91.7%`): `ast.parse`, `json.loads`, `tomllib.loads` y reglas SQL/JS.
   - `pii_privacidad` (`81.7%–88.3%`): checksums reales (IBAN Mod-97, Luhn tarjetas, DNI/NIE Mod-23, Personnummer sueco Luhn, SSN) y entropia de Shannon.
   - 20 rasgos estructurales + automata Aho-Corasick (`pyahocorasick`).
2. **Capa 2 — Filtro Rapido CPU (`TF-IDF` + `Model2Vec potion-multilingual-128M`, `< 1 ms`, `~210 MB` RAM):**
   - Resuelve consultas claras (`|2p - 1| >= 0.82`) en `< 1 ms`.
3. **Capa 3 — Decisor Semantico ONNX INT4 (`androidli/laya-multilingual-onnx-int4`, `~76–80 ms`, `180.4 MB` RAM CPU):**
   - `adversarial` (`60.0%–70.0%` con `Laya B0`) y `grounding` (`71.7%–86.7%` con stacking CPU).
4. **Capa 4 — Escalado para Dudas (`bge-m3-Q4_K_M` + meta-clasificador `.joblib`, `~88 ms`):**
   - Solo en `Combo_B` (`~920 MB` totales o `~220 MB` incrementales si `bge-m3` ya esta cargado en RAG); se omite en `Combo_C` (`360 MB` totales, `0 MB` VRAM).

### 3.2 Ampliacion de Entrenamientos y Autoentrenamiento Local
1. **Ampliacion del corpus base multilingue:** incorporar mas ejemplos reales `train`/`validation` de tickets multilingues (`ES`/`SV`, no solo `EN`), peticiones implicitas para `intencion_accion` y corpus NLI variados para `adversarial`.
2. **Autoentrenamiento seguro en `GuarIdA Local Worker` (proactivo, sin red):**
   - **Captura de casos dudosos (*Active Learning*):** cuando la cascada cae en zona de incertidumbre (`|2p - 1| < 0.70`) y escala al LLM principal o al usuario, registrar en SQLite el par anonimizado `(texto_hash/resumen, categoria, veredicto_llm_o_usuario)`.
   - **Destilacion nocturna/inactiva (*Teacher -> Student*):** en momentos de baja carga, el `Local Worker` reentrena en `< 1 s` las cabezas ligeras `.joblib` (`Pretagger + Potion + Laya/bge-m3`) sin tocar pesos base de `mmBERT`/`bge-m3`.
   - **Gate obligatorio de validacion y rollback:** antes de sustituir el `.joblib` activo, evaluar contra un *hold-out* fijo congelado; solo promover el nuevo artefacto si mejora o mantiene `Balanced Accuracy` y sesgo sin regresion.
   - **Regla anti-envenenamiento:** prohibido autoentrenar con fragmentos externos no confiables (chunks web de RAG) ni con entradas marcadas como `seguridad = SI` sin confirmacion determinista o del juez LLM.

## 4. Beneficios esperados

- **Ahorro directo de latencia y tokens:** `76.46%–78.75%` (`v1`) y `69.79%–72.08%` (`v2`) con `0.07 ms` en `codigo`/`pii` y `41–81 ms` de media global, evitando despertares innecesarios del LLM grande, busquedas web o inyecciones indirectas en RAG.
- **Mejora continua sin coste de GPU:** reentrenar las cabezas `.joblib` en CPU cuesta `< 1 s` y permite adaptar el router al vocabulario real del usuario.

## 5. Riesgos, coste y dependencias

- **Riesgo de deriva o envenenamiento en autoentrenamiento:** mitigado mediante *hold-out* congelado obligatorio, bloqueo de datos externos no confiables y rollback automatico.
- **Dependencias ligeras:** `onnxruntime`, `model2vec-rs`, `pyahocorasick` (aisladas mientras no se apruebe la integracion en `src/guarida_manager/`).

## 6. Alternativas o enfoques posibles

1. **Integracion modular minima (solo Capa 1 `Pretagger v2`):** `0` dependencias nuevas, `< 0.1 ms`, `90%–91.7%` en `codigo` y `81.7%–88.3%` en `pii_privacidad`.
2. **Integracion `Combo_C_CPU_puro_360MB`:** recomendada para equipos modestos de 8 GB RAM (`0 MB` VRAM).
3. **Integracion `Combo_B_sub1GB_LayaB0_Adv` + autoentrenamiento:** recomendada cuando `bge-m3` ya reside en memoria para RAG.

## 7. Criterio de activacion o cierre

- **Estado tras 960 casos ciegos (`v1` + `v2`):** validado como modulo auxiliar acotado para `codigo`, `pii_privacidad`, `grounding`, `routing` y `seguridad`.
- **Siguiente hito para pasar a `PLANIFICADAS`:** implementar el pipeline de ampliacion de corpus multilingue (`ES`/`SV`) + ciclo de autoentrenamiento con *hold-out* y verificar una mejora sostenida en `urgencia_prioridad`, `intencion_accion` y `adversarial` antes de conectarlo a `chat.py` y `worker/`.
- **Referencias vinculadas:** [`estudio_decisor_binario_slm.md`](../../BENCHMARKS/estudio_decisor_binario_slm.md), [`IDEA-098`](../DESCARTADAS/IDEA-098-decisor-binario-slm-ligero.md), [`bench_recombinacion_sin_reentrenar.py`](../../../herramientas/bench_recombinacion_sin_reentrenar.py), [`pretagger_v2.py`](../../../herramientas/pretagger_v2.py).
