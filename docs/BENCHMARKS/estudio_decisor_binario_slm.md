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
