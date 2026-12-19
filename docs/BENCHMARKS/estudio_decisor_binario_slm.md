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
