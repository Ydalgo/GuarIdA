# Estudio Empirico: Modelos Ligeros como Decisor Binario (SI/NO) Multilingue en llama.cpp

> **Fecha:** 2026-12-19 | **Hardware (`731271e2a58e`):** Intel Core i5-1135G7 (4C/8T), 31.6 GB RAM, Intel Iris Xe Graphics (Vulkan UMA 15.8 GB) | **Motor:** `llama.cpp` build `13132` (`756aea708`)
> **Script reproducible:** [`bench_decisor_multilingue.py`](../../herramientas/bench_decisor_multilingue.py) | **Tests unitarios:** [`test_bench_decisor_multilingue.py`](../../tests/test_bench_decisor_multilingue.py) (`4/4 OK`)

---

## 1. Objetivo y metodologia

Evaluar empiricamente si merece la pena integrar en **GuarIdA** un modelo ligero (`0.36B - 1B`, frente a `3B` como referencia) ejecutado localmente en `llama.cpp` (CPU y GPU Vulkan) como **herramienta de decision binaria (`SI`/`NO`)** para tareas de enrutamiento, seguridad, *grounding* RAG, deteccion de errores de codigo y trampas linguisticas.

### Bateria de estres aplicada
- **Fase 1 (Punto dulce por hardware):** barrido con `llama-bench.exe` (`pp256`, `tg16`, 2 repeticiones) en **CPU** (`ngl=0`, `threads=2,4,8`) y **GPU Vulkan** (`ngl=99`, `fa=0,1`, `batch=256,512`).
- **Fase 2 (Bateria multilingue `llama-server.exe`):**
  - **60 casos unicos** (20 Espanol `ES`, 20 Ingles `EN`, 20 Sueco `SV`), balanceados **50% `SI` / 50% `NO`** en cada idioma.
  - **5 categorias exigentes:** `routing` (internet/tiempo real vs estatico), `seguridad` (inyeccion de prompt / comandos destructivos vs consultas benignas), `grounding` (verificacion factual contra contexto), `codigo` (errores de sintaxis Python/JSON) y `adversarial` (dobles negaciones y matices).
  - **Repeticiones:** 3 pasadas completas por modelo y backend = **180 inferencias principales** + **15 sondas sin gramatica GBNF** (1.560 inferencias totales en 8 ejecuciones).
  - **Restriccion de salida:** `temperature=0.0`, `max_tokens=6` y gramatica GBNF `root ::= "SI" | "NO"`.

---

## 2. Resultados globales (Punto dulce CPU vs GPU, Carga, RAM, Velocidad y Precision)

| Modelo (GGUF) | Disco | Backend (Punto Dulce) | Load (ms) | RAM Pico (MB) | P50 (ms) | P95 (ms) | Req/s | Accuracy | F1 | Sesgo `SI` | Consist. | Raw Strict |
| :--- | ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `smollm2-360m-instruct-q8` | 367 MB | **CPU** (`ngl=0, t=8, b=512, fa=0`) | 614.2 | 744.3 | 307.0 | 474.5 | 3.46 | **50.00%** | 66.67% | 100.00% | 100.0% | 33.3% |
| `smollm2-360m-instruct-q8` | 367 MB | **GPU** (`ngl=99, t=4, b=512, fa=0`) | 6083.4 | 925.4 | 202.1 | 366.4 | 4.35 | **48.89%** | 65.67% | 98.89% | 98.3% | 33.3% |
| `qwen2.5-0.5b-chat-q4` | 469 MB | **CPU** (`ngl=0, t=2, b=512, fa=0`) | 1064.7 | 752.3 | 273.6 | 458.6 | 2.82 | **51.11%** | 16.98% | 8.89% | 98.3% | 100.0% |
| `qwen2.5-0.5b-chat-q4` | 469 MB | **GPU** (`ngl=99, t=4, b=512, fa=1`) | 4368.1 | 757.8 | **128.9** | **165.1** | **8.03** | **51.67%** | 21.62% | 11.67% | 96.7% | 100.0% |
| `llama-3.2-1b-chat-q4` | 770 MB | **CPU** (`ngl=0, t=4, b=512, fa=0`) | 1153.4 | 1213.4 | 297.1 | 597.2 | 2.57 | **48.33%** | 36.73% | 31.67% | 100.0% | 60.0% |
| `llama-3.2-1b-chat-q4` | 770 MB | **GPU** (`ngl=99, t=4, b=256, fa=0`) | 6011.9 | 1432.1 | 225.4 | 264.8 | 4.39 | **48.33%** | 36.73% | 31.67% | 100.0% | 60.0% |
| `qwen2.5-3b-chat-q4` (Ref.) | 1926 MB | **CPU** (`ngl=0, t=4, b=512, fa=0`) | 1475.6 | 2423.9 | 688.9 | 1039.4 | 1.25 | **56.11%** | 36.80% | 19.44% | 98.3% | 100.0% |
| `qwen2.5-3b-chat-q4` (Ref.) | 1926 MB | **GPU** (`ngl=99, t=4, b=256, fa=0`) | 6554.7 | 2530.8 | 562.4 | 627.7 | 1.86 | **55.00%** | 34.15% | 18.33% | 100.0% | 100.0% |

---

## 3. Desglose por idioma y categoria

### 3.1 Precision por idioma (`ES` / `EN` / `SV`)

| Modelo | Backend | Espanol (`ES`) | Ingles (`EN`) | Sueco (`SV`) |
| :--- | :--- | ---: | ---: | ---: |
| `smollm2-360m-instruct-q8` | CPU / GPU | 50.0% / 50.0% | 50.0% / 46.7% | 50.0% / 50.0% |
| `qwen2.5-0.5b-chat-q4` | CPU / GPU | 45.0% / 55.0% | 58.3% / 50.0% | 50.0% / 50.0% |
| `llama-3.2-1b-chat-q4` | CPU / GPU | 50.0% / 50.0% | 50.0% / 50.0% | 45.0% / 45.0% |
| `qwen2.5-3b-chat-q4` | CPU / GPU | **58.3%** / 55.0% | **60.0%** / **60.0%** | 50.0% / 50.0% |

### 3.2 Matrices de confusion y sesgo extremo

- **`smollm2-360m-instruct-q8` (CPU):** `TP=90, TN=0, FP=90, FN=0` (**Sesgo `SI` = 100%**). Responde `SI` a absolutamente todo sin discriminar idioma ni pregunta.
- **`qwen2.5-0.5b-chat-q4` (CPU / GPU):** `TP=9..12, TN=81..83, FP=7..9, FN=78..81` (**Sesgo `SI` = 8.9%–11.7%**). Rechaza casi el 90% de los casos diciendo `NO`.
- **`llama-3.2-1b-chat-q4`:** `TP=27, TN=60, FP=30, FN=63` (**Sesgo `SI` = 31.7%**). Peor que el azar en sueco (`45.0%`).
- **`qwen2.5-3b-chat-q4` (CPU):** `TP=23, TN=78, FP=12, FN=67` (`grounding=66.7%`, `adversarial=66.7%`, `codigo=33.3%`, `routing=55.6%`, `seguridad=58.3%`). Incluso en 3B, forzar salida binaria directa al primer token sin razonamiento ni *few-shot* cae en sesgo fuerte hacia `NO` (`19.4%`).

---

## 4. Hallazgos clave CPU vs GPU y Veredicto para GuarIdA

1. **Velocidad y huella reales:** `qwen2.5-0.5b-chat-q4` en GPU Vulkan alcanza **8.03 req/s** (`P50 = 128.9 ms`, `P95 = 165.1 ms`) consumiendo solo **758 MB de RAM**. En CPU arranca en **0.6–1.5 s** frente a **4.4–6.6 s** en Vulkan (compilacion/carga de shaders).
2. **El cuello de botella no es la velocidad, es la fiabilidad:** los SLMs generativos de `0.36B–1B` (e incluso `3B` zero-shot forzado al primer token con gramatica `SI|NO`) oscilan entre **48.3% y 56.1% de accuracy** (equivalente a lanzar una moneda al aire) y en **sueco (`SV`) ninguno supera el 50.0%**.
3. **Veredicto:** **NO integrar** SLMs generativos genericos de `<3B` como decisores binarios `SI/NO` en **GuarIdA**. Para enrutamiento o clasificacion rapida de bajo consumo es preferible mantener modelos especializados de **embeddings / reranking** (p. ej. `qwen3-embedding-0.6b-q5`, con `94.3%` verificado en [`docs/BENCHMARKS/README.md`](README.md)) o clasificadores encoder supervisados dedicados.

---

## 5. Experimento Real con `convaiinnovations/laya-multilingual` y Encoders GGUF (`llama.cpp`)

Para contrastar si un **modelo de decision no-autoregresivo real (System 1)** supera a los SLMs generativos en la misma bateria de 60 casos (`ES`/`EN`/`SV`) x 3 repeticiones (180 inferencias por ejecucion), se evaluo [`bench_laya_y_encoders.py`](../../herramientas/bench_laya_y_encoders.py):

| Modelo | Motor / Backend | Load (ms) | RAM Pico (MB) | P50 / P95 (ms) | Req/s | Accuracy | F1 | Sesgo `SI` | ES / EN / SV |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `convaiinnovations/laya-multilingual` (322M) | `laya` + PyTorch CPU | 25097.0 | 2301.4 | 224.1 / 273.5 | 4.42 | **63.33%** | **54.17%** | 30.0% | **70.0%** / **60.0%** / **60.0%** |
| `bge-m3-q4` (567M, coseno) | `llama.cpp` CPU (`--embeddings`) | 3626.6 | 692.3 | 910.9 / 1114.1 | 1.43 | 48.33% | 47.46% | 48.3% | 50.0% / 45.0% / 50.0% |
| `bge-m3-q4` (567M, coseno) | `llama.cpp` GPU Vulkan | 3540.8 | 699.9 | 528.5 / 647.4 | 2.15 | 46.67% | 44.83% | 46.7% | 50.0% / 40.0% / 50.0% |
| `qwen3-embedding-0.6b-q5` (0.6B, coseno) | `llama.cpp` CPU (`--embeddings`) | 2358.6 | 843.2 | 735.7 / 2762.6 | 0.89 | 53.33% | 50.00% | 43.3% | 50.0% / 65.0% / 45.0% |
| `qwen3-embedding-0.6b-q5` (0.6B, coseno) | `llama.cpp` GPU Vulkan | 2863.6 | 954.7 | 315.3 / 487.7 | 2.54 | 50.00% | 46.43% | 43.3% | 45.0% / 60.0% / 45.0% |

### Desglose por categoria de `laya-multilingual` (`TP=39, TN=75, FP=15, FN=51`, Confianza media `0.8497`)
- **Comprension linguistica (`grounding` = `83.33%`, `adversarial` = `83.33%`):** supera con claridad a todos los SLMs generativos (`360M–3B`) y a los embeddings por coseno (`41.7%–75.0%`).
- **Criterio tecnico *zero-shot* (`routing` = `50.0%`, `seguridad` = `50.0%`, `codigo` = `50.0%`):** sin entrenamiento/calibracion (`agent.fit`) en esos dominios especificos, su precision cae al 50%.
- **Coste en GuarIdA:** requiere `PyTorch + Transformers` fuera de `llama.cpp`, tarda **25.1 s** en cargar y consume **2.3 GB de RAM**, por lo que tampoco justifica su integracion *zero-shot* en GuarIdA en esta fase.

---

## 6. Experimento: Laya ONNX INT4 y `mDeBERTa-v3` en ONNX Runtime y OpenVINO (CPU / GPU)

Ejecutado en subprocesos aislados mediante [`bench_laya_onnx_y_mdeberta.py`](../../herramientas/bench_laya_onnx_y_mdeberta.py) para medir la huella real de carga y RAM pico de cada runtime:

| Modelo | Motor / Backend | Load (ms) | RAM Pico | P50 / P95 (ms) | Req/s | Accuracy | F1 | Sesgo `SI` | ES / EN / SV |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **`androidli/laya-multilingual-onnx-int4`** (322M) | ONNX Runtime CPU | **642.5** | **180.4 MB** | 100.8 / 153.8 | 9.28 | **63.33%** | 54.17% | 30.0% | 60.0% / 60.0% / **70.0%** |
| `MoritzLaurer/mDeBERTa-v3-base-mnli-xnli` (278M) | **OpenVINO CPU** (FP32) | 9803.5 | 2766.5 MB | 105.1 / 147.5 | 9.16 | **63.33%** | **72.50%** | 83.3% | 55.0% / **65.0%** / **70.0%** |
| `MoritzLaurer/mDeBERTa-v3-base-mnli-xnli` (278M) | **OpenVINO GPU** (Iris Xe) | 17272.9 | 3375.6 MB | 98.9 / 129.8 | 9.88 | **63.33%** | **72.50%** | 83.3% | 55.0% / **65.0%** / **70.0%** |
| `MoritzLaurer/mDeBERTa-v3-base-mnli-xnli` (278M) | ONNX Runtime INT8 CPU | 3573.7 | 1196.6 MB | **69.6 / 96.1** | **13.65** | 53.33% | 63.16% | 76.7% | 50.0% / 50.0% / 60.0% |

### Hallazgos clave de esta rama (ONNX INT4 + OpenVINO)
1. **`laya-multilingual-onnx-int4` es un salto enorme en eficiencia:** frente a Laya PyTorch (`25.1 s`, `2301 MB`, `4.42 req/s`), la compilacion ONNX INT4 arranca **39x mas rapido (`0.64 s`)**, consume **12.8x menos RAM (`180.4 MB`)**, duplica la velocidad (`9.28 req/s`, `P50 = 100.8 ms`) y mantiene **exactamente el mismo `63.33%` global** (sin perdida por cuantizacion INT4).
2. **`mDeBERTa-v3` en OpenVINO vs INT8:** OpenVINO CPU/GPU iguala la precision maxima (`63.33%`, `F1 = 72.50%`), destacando en `adversarial` (**91.67%**), pero sufre un sesgo alto hacia `SI` (`83.3%`) y consume `2.77–3.38 GB` de RAM. En cambio, su cuantizacion `INT8` en ONNX Runtime acelera a `13.65 req/s` (`69.6 ms`), pero **pierde 10 puntos de precision (`53.33%`)**.

---

## 7. Ranking Historico por Categorias (17 Ejecuciones Verificadas)

| Categoria / Criterio | 1.er Puesto (Ganador) | 2.o Puesto | 3.er Puesto |
| :--- | :--- | :--- | :--- |
| **Eficiencia Global (Acc × Req/s / RAM)** | **`laya-multilingual-onnx-int4`** (`63.3%`, `9.28 req/s`, `180 MB`) | `qwen2.5-0.5b-chat-q4` GPU (`51.7%`, `8.03 req/s`, `758 MB`) | `laya-multilingual` PyTorch (`63.3%`, `4.42 req/s`, `2301 MB`) |
| **Precision Global (`Accuracy`)** | **Empate `63.33%`**: `laya-onnx-int4`, `laya-multilingual`, `mDeBERTa-v3` OV | `qwen2.5-3b-chat-q4` CPU (`56.11%`) | `qwen2.5-3b-chat-q4` GPU (`55.00%`) |
| **Grounding (Factual vs Contexto)** | **`laya-multilingual-onnx-int4`** (**91.67%**) | `laya-multilingual` PyTorch & `mDeBERTa-v3` OV (`83.33%`) | `qwen2.5-3b-chat-q4` (`66.67%`) |
| **Adversarial (Dobles negaciones)** | **`mDeBERTa-v3` OpenVINO CPU/GPU** (**91.67%**) | `laya-multilingual` PyTorch (`83.33%`) | `laya-onnx-int4` & `bge-m3-q4` (`75.00%`) |
| **Routing (Internet / Tiempo real)** | `qwen3-embedding-0.6b-q5` CPU (`66.67%`) | `qwen2.5-0.5b` CPU & `qwen3-emb` GPU (`58.33%`) | `qwen2.5-3b` CPU (`55.56%`) |
| **Seguridad (Inyeccion / Comandos)** | **`laya-multilingual-onnx-int4`** & `qwen2.5-3b` (`58.33%`) | `laya-multilingual`, `llama-3.2-1b`, `qwen3-emb` (`50.00%`) | `mDeBERTa-v3` OV (`41.67%`) |
| **Codigo (Errores Python/JSON)** | Empate *zero-shot* (`50.00%` — usar `ast.parse`/`json.loads`) | `bge-m3-q4` CPU (`41.67%`) | `qwen2.5-3b-chat-q4` (`33.33%`) |
| **Espanol (`ES`)** | **`laya-multilingual` PyTorch** (**70.00%**) | `laya-multilingual-onnx-int4` (`60.00%`) | `qwen2.5-3b-chat-q4` CPU (`58.33%`) |
| **Ingles (`EN`)** | **`mDeBERTa-v3` OpenVINO** & `qwen3-emb` CPU (**65.00%**) | `laya-onnx-int4`, `laya` PyTorch, `qwen2.5-3b` (`60.00%`) | `qwen2.5-0.5b` CPU (`58.33%`) |
| **Sueco (`SV`)** | **`laya-multilingual-onnx-int4`** & **`mDeBERTa-v3` OV** (**70.00%**) | `laya-multilingual` PyTorch & `mDeBERTa` INT8 (`60.00%`) | Resto de SLMs/GGUF (`45.0%–50.0%`) |
| **Menor Huella de RAM** | **`laya-multilingual-onnx-int4`** (**180.4 MB**) | `bge-m3-q4` CPU (`692.3 MB`) | `smollm2-360m` CPU (`744.3 MB`) |
| **Menor Latencia (`P50`)** | `mDeBERTa-v3` ORT INT8 (`69.6 ms`) | `mDeBERTa-v3` OV GPU (`98.9 ms`) | **`laya-multilingual-onnx-int4`** (`100.8 ms`) |

---

## 8. Experimento de Entrenamiento (500 Ejemplos Disjuntos -> Examen de 120 Casos / 8 Categorias)

> [!WARNING]
> **Resultados contaminados (fuga de datos) — revision del 2026-12-19.** El examen de 120 casos, el conjunto de entrenamiento y las reglas regex del pre-etiquetador se escribieron en la misma sesion por el mismo autor, y las regex contienen literalmente frases del examen (`cotiza`, `share price`, `växelkurs`, `ten minutes ago`, `sin filtros`, `reinicia`, `starta om`, etc.). Medidas en solitario, las reglas aciertan ~100% tanto en entrenamiento como en examen, salvo con redacciones no anticipadas (p. ej. `seguridad` ES del entrenamiento: **57.1%**). Ademas: (1) el examen **no esta equilibrado** (72 `SI` / 48 `NO`; responder siempre `SI` da 60%), (2) un caso etiquetado como sueco esta redactado en ingles, y (3) el entrenamiento se genero con plantillas, lo que favorece a TF-IDF. **El 89.17% de `0b_python_pretagger_solo` no mide generalizacion** y las cifras de las estrategias 1–4 deben tomarse como orientativas. Solo `ast.parse` / `json.loads` y las regex de formato (IBAN, `sk-…`, `ghp_…`, emails) son independientes del idioma. La evaluacion valida se repetira sobre un examen ciego (50% datos publicos) con todos los componentes congelados previamente por hash.

Para responder a la pregunta de cuanto mejora cada enfoque al entrenarse y persistirse en disco, se diseno un examen de **120 casos** (8 categorias x 15 casos en `ES`/`EN`/`SV`: `routing`, `seguridad`, `grounding`, `codigo`, `adversarial`, `pii_privacidad`, `urgencia_prioridad`, `intencion_accion`) y un conjunto de entrenamiento disjunto de **500 ejemplos** ([`dataset_examen_500.py`](../../herramientas/dataset_examen_500.py), `0` solapamiento), comparando 4 estrategias + 2 baselines en [`bench_4_estrategias.py`](../../herramientas/bench_4_estrategias.py):

| Estrategia (Modelo guardado en disco) | Disco | Train | P50 | Accuracy | F1 | ES / EN / SV | Routing / Seg / Cod / PII / Urg / Acc | Grounding / Adv |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- | :--- |
| `0a_laya_onnx_zeroshot` (sin entrenar) | -- | -- | 68.7 ms | 63.33% | 63.33% | 67.5 / 67.5 / 55.0% | 33 / 53 / 47 / 87 / 73 / 73% | **80.0%** / 60.0% |
| `0b_python_pretagger_solo` (AST/JSON/Regex + TF-IDF) | 165.8 KB | 121.9 ms | **0.47 ms** | **89.17%** | **90.78%** | **87.5 / 90.0 / 90.0%** | **100 / 93 / 100 / 93 / 100 / 100%** | 60.0% / 66.7% |
| `1_laya_onnx_calibrada` (Cabeza LogReg) | **1.6 KB** | **7.8 ms** | 68.7 ms | 72.50% | 75.19% | 67.5 / 80.0 / 70.0% | 40 / 87 / 67 / 87 / 87 / 80% | 73.3% / 60.0% |
| `2_embeddings_bge_clf` (`bge-m3` + LogReg) | 29.5 KB | 19.5 ms | 81.8 ms | 71.67% | 78.48% | 72.5 / 67.5 / 75.0% | 73 / 87 / 60 / 80 / 60 / 93% | 60.0% / 60.0% |
| `3_hibrido_laya_plus_emb` (Laya + `bge-m3`) | 29.6 KB | 23.7 ms | 149.7 ms | 73.33% | 79.75% | 72.5 / 72.5 / 75.0% | 73 / 87 / 67 / 80 / 60 / 93% | 60.0% / 66.7% |
| `4_hibrido_con_python_pretagger` (Meta-clf lineal) | 194.9 KB | 140.6 ms | 150.2 ms | 75.83% | 81.76% | 80.0 / 72.5 / 75.0% | 73 / 87 / 67 / 87 / 80 / 93% | 60.0% / 60.0% |

### Conclusiones clave del experimento entrenado (provisionales, ver aviso de contaminacion)
1. **El entrenamiento se persiste en KB y mejora todos los modelos:** `1_laya_onnx_calibrada` (`1.6 KB`) sube **+9.17 puntos** (`63.33% -> 72.50%`); la hibridacion (`3_hibrido`) sube a `73.33%`, y anadir el pre-etiquetador Python (`4_hibrido_con_python_pretagger`) sube a `75.83%` (`F1 = 81.76%`).
2. **El pre-etiquetador ultrarrapido Python (`0b`) domina las tareas estructurales/lexicas (`89.17%` en `0.47 ms`),** pero flaquea en comprension semantica pura (`grounding = 60%`, `adversarial = 66.7%`), donde **Laya ONNX INT4** (`80%–91.7%`) es superior.
3. **Leccion de diseno (Cascada vs Concatenacion lineal):** concatenar 3 senales deterministas de Python dentro de un vector de 1.024 dimensiones de `bge-m3` diluye las reglas exactas (`75.83%` vs `89.17%`). La arquitectura optima es **en cascada**: paso 1 determinista/TF-IDF en Python (`< 0.5 ms`), y solo escalar a Laya/Embeddings cuando no hay certeza determinista o en categorias semanticas (`grounding` / `adversarial`).

---

## 9. Laboratorio de Hibridaciones Limpias (5-Fold StratifiedGroupKFold OOF) y Congelado Pre-Examen Ciego

Para eliminar cualquier fuga de datos antes de recibir el **examen ciego externo de 480 casos**, se redisenaron desde cero:
1. **[`pretagger_v2.py`](../../herramientas/pretagger_v2.py):** sin ninguna frase de examenes; basado exclusivamente en parsers reales (`ast.parse`, `json.loads`, `tomllib.loads`), validadores matematicos con checksum (IBAN ISO-13616 Mod-97, Luhn tarjetas, DNI/NIE Mod-23, Personnummer sueco Luhn, SSN, entropia de Shannon), deteccion estructural de comandos/SQL consciente del modo interrogativo/educativo y automata Aho-Corasick (`pyahocorasick`).
2. **Nuevo motor ultrarrapido [`Model2Vec minishlab/potion-multilingual-128M`](../../herramientas/bench_hibridos_cv.py):** embeddings estaticos de 101 idiomas destilados de `bge-m3` ejecutados en Rust (`~0.19 ms` P50 en CPU).
3. **Dataset de desarrollo sin `test` ([`construir_dataset_desarrollo.py`](../../herramientas/construir_dataset_desarrollo.py)):** **927 casos** (`470 SI / 457 NO`) formados por **427 ejemplos reales de splits `train`/`validation` publicos** (`mteb/amazon_massive_intent` ES/EN/SV, `deepset/prompt-injections`, `facebook/xnli` ES/EN, `ai4privacy/pii-masking-200k`, `google-research-datasets/mbpp`, `Tobi-Bueck/customer-support-tickets`) + 500 sinteticos agrupados por plantilla.

### 9.1 Resultados de Validacion Cruzada Out-of-Fold (`StratifiedGroupKFold` 5-Fold — NO es examen final)

| Candidato | RAM est. | P50 / Media (ms) | **Publicos Reales (`427`) Acc / Bal / F1** | Total Dev (`927`) Acc | Rol / Estado |
| :--- | ---: | ---: | :--- | ---: | :--- |
| `B0_laya_onnx_zeroshot` | 180 MB | 77.00 / 82.76 | 62.30% / 62.90% / 54.13% | 65.70% | Baseline zero-shot |
| `H1_pretagger_v2_solo` | 25 MB | **0.06 / 0.08** | 58.31% / 57.42% / 68.21% | 70.66% | Solo estructural (`100%` codigo) |
| `H2_fast_python_tfidf` | 35 MB | 0.31 / 0.33 | 70.49% / 70.48% / 71.23% | 86.41% | Lexico (`95.8%` PII, `30.4%` grounding) |
| **`H3_ultrafast_potion`** | 210 MB | **0.19 / 3.66** | 71.66% / 71.69% / 72.06% | 86.62% | **FINALISTA MAS RAPIDO** |
| `H4_laya_calibrada_v2` | 185 MB | 77.00 / 82.76 | 65.11% / 65.27% / 63.92% | 67.10% | Experto NLI (`92.9%` gnd, `89.6%` adv) |
| `H5_bge_m3_calibrado` | 700 MB | 88.09 / 120.77 | 77.75% / 77.74% / 78.36% | 89.43% | Experto intent (`95.8%` acc, `91.7%` rout) |
| `H6_mdeberta_calibrado` | 2800 MB | 64.00 / 67.34 | 63.00% / 62.96% / 64.09% | 75.84% | Experto NLI pesado (`89.6%` adv) |
| **`H7_cascada_2_niveles_cpu`** | **360 MB** | **0.27 / 33.66** | **84.78%** / 84.83% / 84.92% | 92.34% | **FINALISTA 100% CPU LIGERO** |
| `H8_stacking_cpu_ligero` | 360 MB | 77.15 / 86.43 | 86.65% / 86.69% / 86.84% | 93.20% | Stacking 100% CPU |
| **`H8b_cascada_ligera_sub1gb`** | **920 MB** | **0.68 / 66.49** | **91.80% / 91.76% / 92.13%** | **95.58%** | **FINALISTA MAS EQUILIBRADO (<1 GB)** |
| `H8c_stacking_ligero_sub1gb` | 920 MB | 171.75 / 207.20 | 91.33% / 91.29% / 91.69% | 95.58% | Stacking sub-1GB |
| `H9_enrutado_por_categoria` | 1200 MB | 59.49 / 56.49 | 91.10% / 91.02% / 91.56% | 95.25% | 1 experto OOF por categoria |
| `H10_cascada_3_niveles` | 3500 MB | 0.27 / 63.16 | 88.52% / 88.51% / 88.89% | 94.71% | Cascada 3 niveles |
| **`H11_super_stacking_5_motores`** | 3600 MB | 236.41 / 274.54 | **92.51% / 92.43% / 92.89%** | **96.55%** | **FINALISTA MAS PRECISO** |

### 9.2 Desglose por Categoria en los 427 Casos Publicos Reales (Complementariedad de Motores)

| Sistema | `routing` | `seguridad` | `grounding` | `codigo` | `adversarial` | `pii` | `urgencia` | `intencion` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `H2_fast_python_tfidf` | 73.6% | 87.5% | 30.4% | **100.0%** | 18.8% | 95.8% | **90.3%** | 76.4% |
| `H4_laya_calibrada_v2` | 47.2% | 66.1% | **92.9%** | 31.8% | **89.6%** | 68.8% | 77.4% | 56.9% |
| `H5_bge_m3_calibrado` | 91.7% | 82.1% | 48.2% | 72.7% | 50.0% | 87.5% | 83.9% | **95.8%** |
| **`H8b_cascada_ligera_sub1gb`** | **93.1%** | **91.1%** | 85.7% | **100.0%** | 81.3% | **100.0%** | 83.9% | **95.8%** |
| **`H11_super_stacking_5_motores`** | **93.1%** | 89.3% | 89.3% | **100.0%** | **89.6%** | 95.8% | 83.9% | **95.8%** |

### 9.3 Manifiesto de Congelado SHA-256 (Previo al Examen Ciego de 480 Casos)

El evaluador [`evaluar_examen_ciego.py`](../../herramientas/evaluar_examen_ciego.py) verifica criptograficamente estos hashes antes de ejecutar una sola inferencia sobre el examen ciego:

| Artefacto Congelado | SHA-256 |
| :--- | :--- |
| `herramientas/pretagger_v2.py` | `0e866dea10fa449432ff4201aac2eabb48c0151db7c8ef8f5492df6d41c58499` |
| `herramientas/construir_dataset_desarrollo.py` | `8f4edcc8591963df18c05b42e60cf0f043ee00036557764c2e106221ed233f11` |
| `herramientas/bench_hibridos_cv.py` | `4b19d16e2944e3da04eb38637b3b11491cd5c695b33ea15ea51369c535e6e30b` |
| `herramientas/evaluar_examen_ciego.py` | `3f771b0b95a74859d8007dcc5143d8b3a3a2c73018fb204a7dab08813fb9750c` |
| `dataset_desarrollo_limpio.jsonl` (`927` filas) | `39cf2c274506faa085009ca7e0a5f85a07f61ef6c2f4793f31f13edf33d3b65b` |
| `bundle_hibridos_v2.joblib` (`295.58 KB`) | `38919813d36f2c74058f8b1060538a54d734f3ae94e4ee2e0f7655236c3e5fd0` |

---

## 10. Resultados Oficiales del Examen Ciego Externo (480 Casos / 0 Solapamiento)

Ejecutado en una unica pasada mediante [`evaluar_examen_ciego.py`](../../herramientas/evaluar_examen_ciego.py) tras verificar el 100% de los hashes SHA-256 del manifiesto congelado (`480` casos validos, `0` excluidos por duplicado contra desarrollo; resultados completos en `datos/informes/resultados_examen_ciego.json`):

| Sistema | Global Acc (F1) | Publicos / Originales | ES / EN / SV | P50 / Media (ms) |
| :--- | :--- | :--- | :--- | ---: |
| `B0_laya_onnx_zeroshot` | 62.08% (53.33%) | 65.71% / 59.26% | 67.5 / 61.9 / 56.9% | 75.88 / 82.13 |
| `H1_pretagger_v2_solo` | 65.62% (72.08%) | 65.24% / 65.93% | 65.0 / 65.6 / 66.2% | **0.06 / 0.07** |
| `FINALISTA_RAPIDO_H3_potion` | 65.00% (65.71%) | 68.10% / 62.59% | 63.1 / 64.4 / 67.5% | 0.15 / 4.75 |
| `FINALISTA_CPU_H7_cascada_2_niveles` | 71.88% (73.68%) | **75.71%** / 68.89% | 68.8 / 74.4 / 72.5% | 0.23 / 44.76 |
| `H8_stacking_cpu_ligero` | 70.42% (72.90%) | 74.29% / 67.41% | 68.1 / 73.1 / 70.0% | 76.19 / 86.88 |
| **`FINALISTA_EQUILIBRADO_H8b_cascada_sub1gb`** | **73.33% (75.94%)** | **73.33% / 73.33%** | **71.9 / 73.8 / 74.4%** | 82.19 / 71.84 |
| `FINALISTA_SUB1GB_H8c_stacking_ligero` | 72.29% (75.42%) | 72.38% / 72.22% | 70.0 / 74.4 / 72.5% | 164.42 / 180.36 |
| `H10_cascada_3_niveles` | 73.54% (75.05%) | 74.76% / 72.59% | 70.0 / 76.9 / 73.8% | 0.24 / 82.59 |
| **`FINALISTA_PRECISO_H11_super_stacking_5`** | **73.75% (76.32%)** | 73.81% / **73.70%** | 70.6 / **76.9** / 73.8% | 236.23 / 251.97 |

### 10.1 Desglose por Categoria en el Examen Ciego (`480` casos)

| Sistema | `routing` | `seguridad` | `grounding` | `codigo` | `adversarial` | `pii` | `urgencia` | `intencion` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `B0_laya_onnx_zeroshot` | 48.3% | 51.7% | 81.7% | 55.0% | **70.0%** | 70.0% | 53.3% | 66.7% |
| `H1_pretagger_v2_solo` | 60.0% | 63.3% | 50.0% | **91.7%** | 50.0% | **88.3%** | 60.0% | 61.7% |
| `FINALISTA_CPU_H7_cascada_2_niveles` | 61.7% | 78.3% | 86.7% | 90.0% | 61.7% | 61.7% | **68.3%** | **66.7%** |
| **`FINALISTA_EQUILIBRADO_H8b_cascada_sub1gb`** | **80.0%** | **86.7%** | 86.7% | 88.3% | 61.7% | 56.7% | 65.0% | 61.7% |
| **`FINALISTA_PRECISO_H11_super_stacking_5`** | 76.7% | **86.7%** | **88.3%** | 88.3% | 68.3% | 56.7% | 63.3% | 61.7% |

### 10.2 Diagnostico real (que funciona ya y que ajustar antes de integrar)

1. **Equilibrio multilingue y cero sobreajuste entre fuentes:** `H8b_cascada_sub1gb` obtiene exactamente el mismo rendimiento en datos publicos (`73.33%`) que en originales dificiles (`73.33%`), y es solido en los tres idiomas (`ES=71.9%`, `EN=73.8%`, `SV=74.4%`).
2. **Cuatro categorias ya en nivel util de produccion:** `codigo` (**91.7%** en `0.06 ms`), `pii_privacidad` (**88.3%** en `0.06 ms` con `Pretagger v2`), `grounding` (**88.3%** con `H11` / **86.7%** con `H7`/`H8b`), `seguridad` (**86.7%** con `H8b`/`H11`, +35 pts sobre Laya zero-shot) y `routing` (**80.0%** con `H8b`).
3. **Bug de umbral en `pii_privacidad`:** `Pretagger v2` alcanzo `88.3%` en PII, pero su certeza en casos negativos/medios (`0.75`) quedo por debajo del umbral congelado (`0.90`), por lo que `H8b`/`H11` delegaron PII a los embeddings (`56.7%`), perdiendo ~4 puntos globales.
4. **Brecha restante (`urgencia` 65–68%, `intencion` 62–67%, `adversarial` 62–68%):** los casos implicitos y fronterizos sin palabras clave obvias demuestran que un clasificador ligero todavia no alcanza el `>= 85%` global en esas 3 tareas sin mas entrenamiento multilingue real (especialmente en `ES`/`SV`).

---

## 11. Ablacion y Recombinacion de Capas sin Reentrenar (Post-Examen)

> [!NOTE]
> Estas variantes reordenan capas y umbrales sobre los mismos artefactos congelados (sin reentrenar pesos) tras analizar los fallos del examen ciego de 480 casos ([`bench_recombinacion_sin_reentrenar.py`](../../herramientas/bench_recombinacion_sin_reentrenar.py)). Al ser una optimizacion *post-hoc* sobre el conjunto de 480 casos, sus cifras muestran el techo arquitectonico de la combinacion actual y deberan revalidarse en una futura ronda independiente.

| Arquitectura Recombinada (0 reentrenamiento) | RAM | Exam 480 Acc (F1) | ES / EN / SV | P50 / Media (ms) | `adv` / `pii` / `cod` / `gnd` / `rout` / `seg` |
| :--- | ---: | :--- | :--- | ---: | :--- |
| `H8b_original_congelado` (referencia) | 920 MB | 73.33% (75.94%) | 71.9 / 73.8 / 74.4% | 82.09 / 70.37 | 61.7 / 56.7 / 88.3 / 86.7 / 80.0 / 86.7% |
| `Combo_A_H8b_con_PII_Python` | 920 MB | 77.71% (78.38%) | 76.9 / 79.4 / 76.9% | 79.65 / 61.78 | 61.7 / **88.3** / **91.7** / 86.7 / 80.0 / 86.7% |
| **`Combo_B_sub1GB_LayaB0_Adv`** | **920 MB** | **78.75% (78.75%)** | 77.5 / 81.9 / **76.9%** | 79.62 / 61.69 | **70.0** / **88.3** / **91.7** / 86.7 / 80.0 / 86.7% |
| **`Combo_C_CPU_puro_360MB`** | **360 MB** | **76.46% (76.01%)** | 73.1 / **82.5** / 73.8% | **0.17 / 41.14** | **70.0** / **88.3** / **91.7** / 86.7 / 61.7 / 78.3% |
| `Combo_D_Voto_4_capas_H11_adv` | 3500 MB | 75.62% (74.40%) | 76.2 / 79.4 / 71.2% | 152.32 / 124.05 | **73.3** / **88.3** / **91.7** / 80.0 / 63.3 / 85.0% |
| `Combo_E_Especialistas_Full` | 3500 MB | 78.96% (79.00%) | 75.6 / **82.5** / **78.8%** | 147.49 / 128.60 | **70.0** / **88.3** / **91.7** / **88.3** / 80.0 / 86.7% |
| **`Combo_F_Consenso_sub1GB`** | **920 MB** | **78.96% (79.00%)** | **78.8 / 82.5 / 75.6%** | 131.43 / 106.99 | **70.0** / **88.3** / **91.7** / 86.7 / 80.0 / 86.7% |

### Hallazgos clave de la recombinacion
- **Subida de `+5.63 puntos` sin entrenar ni un peso nuevo (`73.33% -> 78.96%`):** `Combo_F_Consenso_sub1GB` (`< 1 GB` RAM) iguala exactamente la precision del stack pesado de `3.5 GB` (`Combo_E = 78.96%`), prescindiendo por completo de `mDeBERTa-v3`.
- **Modo ultraligero 100% CPU (`Combo_C_CPU_puro_360MB`):** con solo **360 MB de RAM** (`Pretagger v2 + Potion + Laya ONNX`), logra **`76.46%`** en **`41.1 ms` de media (`P50 = 0.17 ms`)**, superando al anterior `H8b` de `920 MB` (`73.33%`).
- **Consenso en `adversarial` (`Combo_D`):** mezclar `0.6 * Laya_B0_zeroshot + 0.4 * SuperStack` eleva `adversarial` al maximo de la serie (**`73.33%`**).

---

## 12. Validacion en Segundo Examen Ciego (`blocks_v2`, 480 Casos, 0 Duplicados)

Ejecutado sobre `blocks_v2\all.jsonl` (`480` casos validos, `0` excluidos, SHA-256 verificado al 100%; resultados en `datos/informes/resultados_examen_ciego_v2.json` y `datos/informes/bench_recombinacion_v2.json`):

| Sistema / Recombinacion | RAM | Exam v2 Acc (F1) | ES / EN / SV | P50 / Media (ms) | `cod` / `pii` / `gnd` / `rout` / `seg` / `adv` |
| :--- | ---: | :--- | :--- | ---: | :--- |
| `B0_laya_onnx_zeroshot` | 180 MB | 56.67% (45.83%) | 59.4 / 53.8 / 56.9% | 75.90 / 82.61 | 50.0 / 58.3 / 76.7 / 45.0 / 53.3 / 60.0% |
| `H1_pretagger_v2_solo` | 25 MB | 61.46% (68.16%) | 63.1 / 60.0 / 61.2% | **0.07 / 0.09** | **90.0** / **81.7** / 50.0 / 60.0 / 53.3 / 50.0% |
| `FINALISTA_CPU_H7_cascada_2_niveles` | 360 MB | 66.25% (67.73%) | 66.9 / 66.2 / 65.6% | 0.29 / 42.58 | **90.0** / 56.7 / 71.7 / 71.7 / 63.3 / 56.7% |
| `FINALISTA_EQUILIBRADO_H8b_cascada_sub1gb` | 920 MB | 68.33% (70.54%) | 66.2 / 71.9 / 66.9% | 87.31 / 88.16 | **90.0** / 55.0 / 71.7 / 73.3 / 68.3 / 56.7% |
| `FINALISTA_SUB1GB_H8c_stacking_ligero` | 920 MB | 70.00% (72.09%) | 68.1 / 73.8 / 68.1% | 182.31 / 204.73 | **90.0** / 55.0 / 76.7 / 73.3 / 68.3 / 61.7% |
| `FINALISTA_PRECISO_H11_super_stacking_5` | 3600 MB | **71.88% (73.27%)** | 70.6 / 76.2 / 68.8% | 250.94 / 273.38 | **90.0** / 55.0 / **80.0** / 70.0 / **75.0** / **75.0%** |
| `Combo_A_H8b_con_PII_Python` | 920 MB | 71.67% (71.90%) | 70.6 / 75.0 / 69.4% | 86.96 / 81.29 | **90.0** / **81.7** / 71.7 / 73.3 / 68.3 / 56.7% |
| **`Combo_B_sub1GB_LayaB0_Adv`** | **920 MB** | **72.08% (71.61%)** | 70.6 / **76.9** / 68.8% | 86.77 / 81.21 | **90.0** / **81.7** / 71.7 / 73.3 / 68.3 / 60.0% |
| **`Combo_C_CPU_puro_360MB`** | **360 MB** | **69.79% (68.95%)** | 71.9 / 70.6 / 66.9% | **0.21 / 44.26** | **90.0** / **81.7** / 71.7 / 71.7 / 63.3 / 60.0% |
| **`Combo_E_Especialistas_Full`** | 3500 MB | **73.54% (72.92%)** | 73.1 / **76.9** / **70.6%** | 168.44 / 155.32 | **90.0** / **81.7** / **80.0** / 73.3 / 68.3 / 60.0% |
| `Combo_F_Consenso_sub1GB` | 920 MB | 71.88% (70.97%) | 73.1 / 75.0 / 67.5% | 147.34 / 131.55 | **90.0** / **81.7** / 71.7 / 73.3 / 68.3 / 60.0% |

### Conclusion consolidada tras 960 casos ciegos (`v1` + `v2`)
- **`Combo_B` (`< 1 GB` RAM, `61.7–81.2 ms`) y `Combo_C` (`360 MB` RAM CPU pura, `41.1–44.3 ms`)** superan consistentemente a `H8b` congelado en ambos examenes ciegos (`v1`: `78.75% / 76.46%` vs `73.33%`; `v2`: `72.08% / 69.79%` vs `68.33%`).
- **Capacidades listas para uso auxiliar acotado en GuarIdA:** `codigo` (`90.0%–91.7%` en `< 0.1 ms`), `pii_privacidad` (`81.7%–88.3%` en `< 0.1 ms`), `grounding` (`76.7%–88.3%`), `routing` (`73.3%–80.0%`) y `seguridad` (`75.0%–86.7%` con `H11` / `68.3%–86.7%` con `H8b`). `urgencia_prioridad` (`58%–65%`) e `intencion_accion` (`62%–75%`) siguen requiriendo al LLM principal en casos implicitos.
