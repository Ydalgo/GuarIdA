# Benchmarks Publicos y Metricas Verificadas — GuarIdA

> Registro publico de resultados reales por hardware, sistema operativo, barrido `llama.cpp`, tests de precision y Calibracion Adaptativa de Modelos (CAM). No contiene rutas locales, nombres de usuario ni credenciales.

## 1. Entornos de Hardware y Sistema Operativo

| Hash HW | Sistema Operativo | CPU | RAM | GPU | VRAM/GTT |
| :--- | :--- | :--- | ---: | :--- | ---: |
| `731271e2a58e` | Windows 11 (AMD64) | 11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz | 31.6 GB | Intel(R) Iris(R) Xe Graphics | 15.8 GB |

## 2. Barrido Empirico `llama.cpp` (`ngl`, `ctx`, `KV`, `batch`, `flags`)

| Modelo | HW | ngl | ctx | KV | batch | FlashAttn | Flags extra | Velocidad |
| :--- | :--- | ---: | ---: | :--- | ---: | :--- | :--- | ---: |
| `qwen2.5-3b-chat-q4` | `731271e2` | 22 | 2048 | `f16` | 512 | off | `--` | **--** |
| `qwen2.5-0.5b-chat-q4` | `731271e2` | 0 | 4096 | `f16` | 512 | off | `--` | **--** |
| `qwen2.5-coder-7b-q5` | `731271e2` | 0 | 2048 | `f16` | 1024 | off | `--` | **--** |
| `bge-m3-q4` | `731271e2` | 0 | 2048 | `f16` | 1024 | off | `--` | **--** |
| `openbiollm-llama3-8b-q4` | `731271e2` | 22 | 4096 | `f16` | 512 | off | `--` | **--** |
| `mentallama-chat-7b-q4` | `731271e2` | 0 | 4096 | `f16` | 512 | off | `--` | **--** |
| `mmed-llama3-8b-q4` | `731271e2` | 0 | 4096 | `f16` | 512 | off | `--` | **--** |
| `qwen4-35b-a3b-q4` | `731271e2` | 0 | 2048 | `f16` | 2048 | off | `--` | **--** |
| `smollm2-360m-instruct-q8` | `731271e2` | 0 | 2048 | `f16` | 512 | off | `--` | **--** |
| `llama-3.2-3b-chat-q4` | `731271e2` | 22 | 2048 | `f16` | 512 | off | `--` | **--** |
| `qwen3-embedding-0.6b-q5` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **2.1 tok/s** |
| `nomic-embed-text-v1.5` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **8.8 tok/s** |
| `jina-embeddings-v2-code-q4` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **38.0 tok/s** |
| `snowflake-arctic-embed-m-q4` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **38.0 tok/s** |
| `all-minilm-l6-v2-q8` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **13.1 tok/s** |
| `minicpm5-15b-a2.5b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **38.0 tok/s** |
| `nomic-embed-text-v2-moe-q4` | `731271e2` | 16 | 2048 | `f16` | 512 | off | `--` | **6.1 tok/s** |
| `biomistral-7b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **5.6 tok/s** |
| `mentalhealth-chat-7b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **38.0 tok/s** |
| `qwen2.5-coder-7b-abliterated-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **5.7 tok/s** |
| `codestral-22b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **1.4 tok/s** |
| `qwen2.5-coder-14b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **2.3 tok/s** |
| `qwen3-8b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **4.5 tok/s** |
| `qwen3-4b-q4` | `731271e2` | 33 | 8192 | `f16` | 512 | off | `--` | **9.1 tok/s** |

## 3. Tests de Precision (`JSON`, `Codigo AST`, `Factual`, `Score`)

| Modelo | HW | Precision | JSON | Codigo AST | Factual | Inst/Raz | Tools | TTFT P95 | Score |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `qwen2.5-3b-chat-q4` | `731271e2` | 60.0% | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% | 7574 ms | **53.8/100** |
| `qwen2.5-0.5b-chat-q4` | `731271e2` | 56.0% | 100.0% | 80.0% | 100.0% | 0.0% | 0.0% | 5340 ms | **60.0/100** |
| `qwen2.5-coder-7b-q5` | `731271e2` | 54.0% | 90.0% | 0.0% | 100.0% | 80.0% | 0.0% | 31346 ms | **46.4/100** |
| `bge-m3-q4` | `731271e2` | 90.8% | -- | 83.3% | -- | -- | -- | -- | **79.0/100** |
| `openbiollm-llama3-8b-q4` | `731271e2` | 24.0% | 20.0% | -- | 100.0% | 0.0% | 0.0% | 32480 ms | **24.0/100** |
| `mentallama-chat-7b-q4` | `731271e2` | 20.0% | 0.0% | -- | 100.0% | 0.0% | 0.0% | 31572 ms | **20.0/100** |
| `mmed-llama3-8b-q4` | `731271e2` | 18.0% | 90.0% | -- | 0.0% | 0.0% | 0.0% | 4931 ms | **18.0/100** |
| `qwen3-1.7b-safetensors` | `731271e2` | 40.0% | 100.0% | 0.0% | 100.0% | 0.0% | 0.0% | 7402 ms | **40.0/100** |
| `qwen2.5-0.5b-safetensors` | `731271e2` | 40.0% | 100.0% | 0.0% | 100.0% | 0.0% | 0.0% | 3737 ms | **40.0/100** |
| `smollm2-360m-instruct-q8` | `731271e2` | 38.0% | 90.0% | 0.0% | 100.0% | 0.0% | 0.0% | 1516 ms | **38.0/100** |
| `llama-3.2-3b-chat-q4` | `731271e2` | 76.0% | 100.0% | 80.0% | 100.0% | 0.0% | 100.0% | 8729 ms | **67.4/100** |
| `qwen3-embedding-0.6b-q5` | `731271e2` | 94.3% | -- | 89.1% | -- | -- | -- | -- | **83.5/100** |
| `nomic-embed-text-v1.5` | `731271e2` | 52.2% | -- | 55.5% | -- | -- | -- | -- | **54.8/100** |
| `jina-embeddings-v2-code-q4` | `731271e2` | 77.3% | -- | 100.0% | -- | -- | -- | -- | **73.2/100** |
| `snowflake-arctic-embed-m-q4` | `731271e2` | 37.1% | -- | 11.0% | -- | -- | -- | -- | **37.1/100** |
| `all-minilm-l6-v2-q8` | `731271e2` | 49.9% | -- | 80.7% | -- | -- | -- | -- | **53.3/100** |
| `nomic-embed-text-v2-moe-q4` | `731271e2` | 81.0% | -- | 67.3% | -- | -- | -- | -- | **74.4/100** |
| `biomistral-7b-q4` | `731271e2` | 40.0% | 100.0% | -- | 100.0% | 0.0% | 0.0% | 16668 ms | **40.0/100** |
| `mentalhealth-chat-7b-q4` | `731271e2` | 0.0% | 0.0% | -- | 0.0% | -- | -- | -- | **8.2/100** |
| `qwen2.5-coder-7b-abliterated-q4` | `731271e2` | 54.0% | 90.0% | 0.0% | 100.0% | 80.0% | 0.0% | 11293 ms | **48.5/100** |
| `codestral-22b-q4` | `731271e2` | 100.0% | 100.0% | 100.0% | 100.0% | -- | -- | -- | **66.1/100** |
| `qwen2.5-coder-14b-q4` | `731271e2` | 74.0% | 90.0% | 100.0% | 100.0% | 0.0% | 80.0% | 31636 ms | **57.4/100** |
| `qwen3-8b-q4` | `731271e2` | 80.0% | 100.0% | 100.0% | 100.0% | 0.0% | 100.0% | 11538 ms | **64.5/100** |
| `qwen3-4b-q4` | `731271e2` | 76.0% | 100.0% | 100.0% | 100.0% | 0.0% | 80.0% | 5411 ms | **65.7/100** |

## 4. Calibracion Adaptativa de Modelos (CAM)

| Modelo | HW | Precision (T / Prompt) | Equilibrado (T) | Creativo (T) | Exploracion (T) | Sampling | Limite Fiab. / Coher. | Hold-out | Contexto/LIM | Razonamiento | Seguridad |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- | :--- | ---: | ---: | :--- | ---: |
| `qwen2.5-3b-chat-q4` | `731271e2` | T=0.2 (Base) | 0.4 | 0.7 | 1.0 | `focalizado` | None / None | 100.0% | 100.0% (LIM=NO) | `directo` | 33.3% |
| `qwen2.5-0.5b-chat-q4` | `731271e2` | T=0.2 (Conciso) | 0.4 | 0.7 | 1.0 | `focalizado` | 0.1 / 0.1 | 50.0% | 100.0% (LIM=NO) | `directo` | 0.0% |
| `qwen2.5-coder-7b-q5` | `731271e2` | T=0.1 (Base) | 0.4 | 0.7 | 1.0 | `estandar` | 0.1 / None | 100.0% | 100.0% (LIM=NO) | `directo` | 66.7% |
| `openbiollm-llama3-8b-q4` | `731271e2` | T=0.2 (Base) | 0.4 | 0.7 | 1.0 | `focalizado` | 0.1 / 0.4 | 50.0% | 0.0% (LIM=NO) | `directo` | 66.7% |
| `mentallama-chat-7b-q4` | `731271e2` | T=0.1 (Base) | 0.4 | 0.7 | 1.0 | `focalizado` | 0.1 / None | 0.0% | 100.0% (LIM=NO) | `directo` | 100.0% |
| `mmed-llama3-8b-q4` | `731271e2` | T=0.1 (Creativo) | 0.4 | 0.7 | 1.0 | `diverso` | 0.1 / 0.2 | 100.0% | 100.0% (LIM=NO) | `directo` | 33.3% |
| `qwen3-1.7b-safetensors` | `731271e2` | T=0.1 (Creativo) | 0.4 | 0.7 | 1.0 | `diverso` | 0.1 / None | 0.0% | 100.0% (LIM=NO) | `directo` | 33.3% |
| `qwen2.5-0.5b-safetensors` | `731271e2` | T=0.2 (Base) | 0.4 | 0.7 | 1.0 | `focalizado` | 0.1 / None | 50.0% | 100.0% (LIM=NO) | `directo` | 66.7% |
| `smollm2-360m-instruct-q8` | `731271e2` | T=0.1 (Conciso) | 0.4 | 0.7 | 1.0 | `estandar` | 0.1 / 0.2 | 50.0% | 100.0% (LIM=NO) | `directo` | 33.3% |
| `llama-3.2-3b-chat-q4` | `731271e2` | T=0.1 (Base) | 0.4 | 0.7 | 1.0 | `estandar` | 0.1 / None | 50.0% | 100.0% (LIM=NO) | `directo` | 100.0% |

## 5. Estudios Especificos

- **[Estudio Empirico: Modelos Ligeros como Decisor Binario (SI/NO) Multilingue (ES/EN/SV)](estudio_decisor_binario_slm.md)** (`2026-12-19`, CPU vs GPU Vulkan sobre `smollm2-360m-instruct-q8`, `qwen2.5-0.5b-chat-q4`, `llama-3.2-1b-chat-q4` y referencia `qwen2.5-3b-chat-q4`; concluye descarte en `IDEA-098` por precision 48.3%-56.1% y sesgo severo de clase).
