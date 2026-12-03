# 06 · Experimentos avanzados de motor en `llama-server b12823` (Perfil B)

> **Fecha:** 2026-11-29  
> **Hardware (Perfil B):** `11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz` (4C/8T), `31,64 GB RAM`, `Intel(R) Iris(R) Xe Graphics` (`Vulkan0`), Windows 11.  
> **Modelo y binario:** `Qwen3-4B-Q4_K_M.gguf` + `llama-server.exe` (`b12823`, `-ngl 99`, `-t 4`, `-tb 8`, `-np 1`, `-lm none`, `--cache-reuse 256`, `temperatura=0.0`).  
> **Runner y datos en bruto:** [`bench_experimentos_b12823.py`](../../herramientas/bench_experimentos_b12823.py) · [`2026-11-29_experimentos_b12823.json`](resultados/2026-11-29_experimentos_b12823.json).

---

## E1 · Variantes `--spec-type` sin modelo borrador

Comparativa sobre refactorización Python (`prompt_n=572`, `predicted_n=96`) y prosa técnica nueva (`prompt_n=55`, `predicted_n=96`):

| `--spec-type` | Código · `tg` (`t/s`) | Código · `wall` (`ms`) | Prosa · `tg` (`t/s`) | Prosa · `wall` (`ms`) | Bit-idéntico (`eq`) | RSS pico (`MB`) |
|---|---:|---:|---:|---:|---|---|
| `none` (base) | `9,97` | `15304,80` | `10,44` | `9838,59` | ref | `4049,50` |
| **`ngram-simple`** | **`20,76`** (**+108,2%**) | **`10177,09`** | **`10,50`** | `9713,92` | **`True` / `True`** | `4078,30` |
| **`ngram-map-k4v`** | **`20,52`** (**+105,8%**) | `10460,30` | `10,44` | `9787,16` | **`True` / `True`** | `4083,63` |
| `ngram-cache` | `14,64` | `12439,66` | `8,40` | `12025,75` | `True` / `True` | `4085,68` |
| `ngram-map-k` | `20,23` | `10581,85` | `4,16` | `23612,69` | `True` / `True` | `4080,21` |
| `ngram-mod` *(actual)* | `4,52` | `27219,10` | `10,51` | `9701,40` | `True` / `True` | `4105,70` |

* **Veredicto (`integrar`):** sustituir `ngram-mod` por **`ngram-simple`** (o `ngram-map-k4v`) en `LlamaServerConfig.aplicar_optimizaciones_seguras()`. Duplica la velocidad en código (`20,76 t/s`) sin penalizar la prosa ni el consumo de RAM.

---

## E2 · FlashAttention (`-fa`) y KV cuantizada en contexto largo (`ctx_size=8192`)

Carga de `3580` tokens de código Python real (`predicted_n=32`):

| Perfil (`-fa`, `-ctk`, `-ctv`) | `pp` (`t/s`) | `tg` (`t/s`) | `wall` (`ms`) | RSS pico (`MB`) | Salida (`sha256`) |
|---|---:|---:|---:|---:|---|
| `fa_off_f16_f16` | **`78,14`** | `8,01` | **`50900,99`** | `4727,13` | `e1dddb7ba2da877a` |
| `fa_on_f16_f16` | `63,67` | `8,01` | `60171,79` | `4141,19` (`-585,9`) | `e1dddb7ba2da877a` |
| **`fa_on_q8_q8`** | `64,73` | **`8,14`** | `59180,68` | **`3611,62`** (**`-1115,5`**) | `e1dddb7ba2da877a` |
| **`fa_on_q8_q4`** | `65,18` | `8,08` | `58822,90` | **`3467,27`** (**`-1259,9`**) | `e1dddb7ba2da877a` |
| `fa_on_f8_f8` | — | — | — | — | **Error:** exit `3221226505` (no soportado en Vulkan Iris Xe) |

*(Nota sobre `aguja_ok=False` en el JSON: al limitar el fragmento a `12.500` chars, todo el bloque quedó cubierto por `contexto_adaptativo.py` sin llegar al segundo archivo donde se insertaba la aguja; no obstante, las 4 ejecuciones produjeron exactamente el mismo `sha256`, confirmando equivalencia de salida entre `f16`, `q8_0/q8_0` y `q8_0/q4_0`.)*

* **Veredicto (`opt-in` en `ctx >= 8192`):** activar `-fa on -ctk q8_0 -ctv q8_0` (o `q8_0/q4_0`) cuando el usuario elija contextos `>= 8192` o tenga RAM/GTT ajustada: ahorra **1,1–1,26 GB de RAM** sin perder velocidad de decode (`8,14` vs `8,01 t/s`). Excluir `f8_e4m3` en Vulkan.

---

## E3 · Control nativo de razonamiento en `Qwen3-4B`

Misma consulta técnica con `max_tokens=96`:

| Caso | `chars_content` | `chars_reasoning` | `wall` (`ms`) | Respuesta válida | Observación |
|---|---:|---:|---:|---|---|
| `default_sin_no_think` | `0` | `499` | `11662,08` | **No** | Agota los 96 tokens dentro de `<think>` |
| `sufijo_no_think` | `341` | `0` | `12168,66` | Sí | Requiere alterar el prompt con `/no_think` |
| **`reasoning_off`** (`--reasoning off`) | **`354`** | **`0`** | **`12089,79`** | **Sí** | Español limpio sin modificar el prompt |
| `reasoning_budget_0` | `498` | `0` | `12782,17` | Sí | Responde en inglés (`"Okay, the user..."`) |
| `reasoning_budget_64` | `126` | `345` | `14546,71` | Sí | Consume presupuesto en pensamiento previo |

* **Veredicto (`integrar`):** usar `--reasoning off` (`reasoning_mode="off"`) en perfiles rápidos/código para modelos híbridos `Qwen3`, evitando depender del sufijo `/no_think`.

---

## E4 · `--cache-ram` al alternar entre 2 proyectos (`A -> B -> A`)

Secuencia `Proyecto A` (~1588 tokens) → `Proyecto B` (~1372 tokens) → `vuelta a Proyecto A` (`id_slot=0`, `cache_prompt=True`):

| `--cache-ram` (`MiB`) | Vuelta A · `cache_n` | Vuelta A · `prompt_n` | Vuelta A · `prompt_ms` | Vuelta A · `wall_ms` | RSS pico (`MB`) |
|---:|---:|---:|---:|---:|---:|
| `0` (desactivado) | `7` | `1584` | `25847,98` (`25,85 s`) | `29307,66` (`29,31 s`) | `3846,83` |
| **`1024`** | **`1574`** | **`17`** | **`556,21`** (**46,5× más rápido**) | **`4275,20`** (**6,86× más rápido**) | `4557,16` (`+710 MB`) |
| `4096` | `1574` | `17` | `613,21` | `4364,16` | `4554,18` |

* **Veredicto (`integrar`):** habilitar **`--cache-ram 1024`** (o `2048` en equipos con >= 16 GB RAM) en `LlamaServerConfig.aplicar_optimizaciones_seguras()`. Al cambiar de proyecto o sesión sin reiniciar `llama-server`, recorta la re-evaluación de **`25,85 s` a `0,56 s`**.

---

## E5 · `batch` / `ubatch` y `--poll` (`prompt_n=2076`, `predicted_n=48`)

| Perfil | `pp` (`t/s`) | `prompt_ms` | `tg` (`t/s`) | `wall_ms` | RSS pico (`MB`) |
|---|---:|---:|---:|---:|---:|
| `b512_ub512_poll50` *(actual)* | `63,00` | `32950,48` | `8,89` | `38427,08` | `3877,48` |
| `b1024_ub512_poll50` | `117,78` | `17626,77` | `2,23` *(pico)* | `39918,61` | `3878,67` |
| **`b2048_ub512_poll50`** | **`117,65`** (**+86,7%**) | **`17645,37`** | **`8,91`** | **`23632,44`** (**`-38,5%`**) | `3879,27` |
| **`b512_ub512_poll0`** | **`114,50`** (**+81,7%**) | **`18130,60`** | **`8,84`** | **`23666,56`** (**`-38,4%`**) | `3877,90` |
| `b512_ub512_poll100` | `60,67` | `34217,15` | `8,51` | `39940,83` | `3878,68` |

* **Veredicto (`integrar`):** añadir **`--poll 0`** y evaluar **`batch_size=2048, ubatch_size=512`** en `LlamaServerConfig` / `tuning/`: ambos redujeron el tiempo total en torno al **38,5 %** en Intel Iris Xe Vulkan al eliminar contención/polling CPU en prefill.

---

## Resumen accionable para `src/guarida_manager/`
1. **`engine/server.py` (`aplicar_optimizaciones_seguras`):**
   * Cambiar `spec_type` de `ngram-mod` a **`ngram-simple`**.
   * Añadir soporte nativo de `cache_ram` (`--cache-ram 1024` en equipos con RAM suficiente).
   * Establecer `poll = 0` (`--poll 0`) en perfil Vulkan/local cuando el binario lo soporte en `--help`.
   * Exponer perfil rápido con `reasoning_mode = "off"` (`--reasoning off`) para modelos `Qwen3`.
2. **`tuning/`:** incluir `--poll 0` y `-b 2048 -ub 512` en la exploración de `buscador.py`, y activar `-fa on -ctk q8_0 -ctv q8_0` como opción recomendada en contextos `>= 8192`.
