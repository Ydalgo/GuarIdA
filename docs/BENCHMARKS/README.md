# Benchmarks Publicos y Metricas Verificadas — GuarIdA

> Registro publico de resultados reales por hardware, sistema operativo, barrido `llama.cpp`, tests de precision y Calibracion Adaptativa de Modelos (CAM). No contiene rutas locales, nombres de usuario ni credenciales.

## 1. Entornos de Hardware y Sistema Operativo

| Hash HW | Sistema Operativo | CPU | RAM | GPU | VRAM/GTT |
| :--- | :--- | :--- | ---: | :--- | ---: |
| `731271e2a58e` | Windows 11 (AMD64) | 11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz | 31.6 GB | Intel(R) Iris(R) Xe Graphics | 15.8 GB |

## 2. Barrido Empirico `llama.cpp` (`ngl`, `ctx`, `KV`, `batch`, `flags`)

| Modelo | HW | ngl | ctx | KV | batch | FlashAttn | Flags extra | Velocidad |
| :--- | :--- | ---: | ---: | :--- | ---: | :--- | :--- | ---: |
| `smollm2-360m-instruct-q8` | `731271e2` | 99 | 2048 | `f16` | 512 | off | `--` | **--** |
| `llama-3.2-3b-chat-q4` | `731271e2` | 0 | 2048 | `f16` | 512 | off | `--` | **14.3 tok/s** |
| `minicpm5-15b-a2.5b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **38.0 tok/s** |
| `nomic-embed-text-v2-moe-q4` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **6.1 tok/s** |
| `qwen3-embedding-0.6b-q5` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **2.1 tok/s** |
| `openbiollm-llama3-8b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **5.7 tok/s** |
| `mmed-llama3-8b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **5.7 tok/s** |
| `biomistral-7b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **5.6 tok/s** |
| `mentallama-chat-7b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **6.8 tok/s** |
| `mentalhealth-chat-7b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **38.0 tok/s** |
| `qwen2.5-coder-7b-abliterated-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **5.7 tok/s** |
| `codestral-22b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **1.4 tok/s** |
| `qwen2.5-coder-14b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **2.3 tok/s** |
| `qwen3-8b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **4.5 tok/s** |
| `qwen2.5-coder-7b-q5` | `731271e2` | 22 | 2048 | `f16` | 512 | off | `--` | **5.6 tok/s** |
| `bge-m3-q4` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **6.3 tok/s** |
| `snowflake-arctic-embed-m-q4` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **38.0 tok/s** |
| `all-minilm-l6-v2-q8` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **13.1 tok/s** |
| `nomic-embed-text-v1.5` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **8.8 tok/s** |
| `jina-embeddings-v2-code-q4` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **38.0 tok/s** |
| `qwen3-4b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **9.1 tok/s** |
| `qwen2.5-3b-chat-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **14.0 tok/s** |

## 3. Tests de Precision (`JSON`, `Codigo AST`, `Factual`, `Score`)

| Modelo | HW | Precision | JSON | Codigo AST | Factual | Inst/Raz | Tools | TTFT P95 | Score |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `smollm2-360m-instruct-q8` | `731271e2` | 38.0% | 90.0% | 0.0% | 100.0% | 0.0% | 0.0% | 1819 ms | **38.0/100** |
| `llama-3.2-3b-chat-q4` | `731271e2` | 91.41% | -- | -- | -- | -- | -- | -- | **--** |
| `nomic-embed-text-v2-moe-q4` | `731271e2` | 81.0% | -- | 67.3% | -- | -- | -- | -- | **74.4/100** |
| `qwen3-embedding-0.6b-q5` | `731271e2` | 94.3% | -- | 89.1% | -- | -- | -- | -- | **81.7/100** |
| `openbiollm-llama3-8b-q4` | `731271e2` | 24.0% | 20.0% | -- | 100.0% | 0.0% | 0.0% | 18127 ms | **24.0/100** |
| `mmed-llama3-8b-q4` | `731271e2` | 18.0% | 90.0% | -- | 0.0% | 0.0% | 0.0% | 4284 ms | **18.0/100** |
| `biomistral-7b-q4` | `731271e2` | 40.0% | 100.0% | -- | 100.0% | 0.0% | 0.0% | 16668 ms | **40.0/100** |
| `mentallama-chat-7b-q4` | `731271e2` | 20.0% | 0.0% | -- | 100.0% | 0.0% | 0.0% | 16705 ms | **20.0/100** |
| `mentalhealth-chat-7b-q4` | `731271e2` | 0.0% | 0.0% | -- | 0.0% | -- | -- | -- | **8.2/100** |
| `qwen2.5-coder-7b-abliterated-q4` | `731271e2` | 54.0% | 90.0% | 0.0% | 100.0% | 80.0% | 0.0% | 11293 ms | **48.5/100** |
| `codestral-22b-q4` | `731271e2` | 100.0% | 100.0% | 100.0% | 100.0% | -- | -- | -- | **66.1/100** |
| `qwen2.5-coder-14b-q4` | `731271e2` | 74.0% | 90.0% | 100.0% | 100.0% | 0.0% | 80.0% | 31636 ms | **57.4/100** |
| `qwen3-8b-q4` | `731271e2` | 80.0% | 100.0% | 100.0% | 100.0% | 0.0% | 100.0% | 11538 ms | **64.5/100** |
| `qwen2.5-coder-7b-q5` | `731271e2` | 77.08% | 100.0% | 0.0% | 100.0% | -- | -- | -- | **46.8/100** |
| `bge-m3-q4` | `731271e2` | 92.3% | -- | 83.8% | -- | -- | -- | -- | **82.8/100** |
| `all-minilm-l6-v2-q8` | `731271e2` | 49.9% | -- | 80.7% | -- | -- | -- | -- | **54.4/100** |
| `nomic-embed-text-v1.5` | `731271e2` | 52.2% | -- | 55.5% | -- | -- | -- | -- | **54.4/100** |
| `qwen3-4b-q4` | `731271e2` | 76.0% | 100.0% | 100.0% | 100.0% | 0.0% | 80.0% | 5411 ms | **65.7/100** |
| `qwen2.5-3b-chat-q4` | `731271e2` | 76.0% | 100.0% | 100.0% | 100.0% | 0.0% | 80.0% | 4466 ms | **67.8/100** |

## 4. Calibracion Adaptativa de Modelos (CAM)

| Modelo | HW | Precision (T / Prompt) | Equilibrado (T) | Creativo (T) | Exploracion (T) | Sampling | Limite Fiab. / Coher. | Hold-out | Contexto/LIM | Razonamiento | Seguridad |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- | :--- | ---: | ---: | :--- | ---: |
| `smollm2-360m-instruct-q8` | `731271e2` | T=0.1 (Base) | 0.4 | 0.7 | 1.0 | `diverso` | 0.1 / 0.4 | 50.0% | 66.7% (LIM=NO) | `directo` | 33.3% |
