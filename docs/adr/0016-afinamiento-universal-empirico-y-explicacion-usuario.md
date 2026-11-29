# ADR 0016: Afinamiento Universal Empírico, Validación por Hardware y Explicación para Usuario No Avanzado

* **Estado:** Aceptado, Implementado y Validado
* **Fecha:** 2026-11-29
* **Contexto:** Evolución de [ADR 0014](0014-optimizacion-motor-inferencia-n0-n1.md) y de los experimentos `E1–E5` documentados en [06_experimentos_avanzados_b12823.md](../estudio_inferencia/06_experimentos_avanzados_b12823.md).

---

## 1. Decisión y principio invariante

Los experimentos `E1–E5` sobre `llama-server b12823` demostraron ganancias fuertes en Perfil B (`ngram-simple`, `--cache-ram 1024`, `--poll 0`, `--reasoning off`, KV `q8_0`), pero **ningún ajuste óptimo en un equipo concreto debe imponerse a ciegas en todos los ordenadores**.

Por ello se establece un esquema de dos capas:
1. **Base Universal (`LlamaServerConfig.aplicar_optimizaciones_seguras`):** configuración inicial segura para arranques sin afinamiento previo:
   * `--spec-type ngram-simple` (con fallback a `ngram-mod` si el binario no lo soporta).
   * `--cache-ram` adaptativo (`512` / `1024` / `2048` MiB según RAM libre).
   * `--poll 0` cuando hay aceleración GPU (`n_gpu_layers > 0`).
   * `--reasoning off` opt-in en perfiles rápidos sobre modelos híbridos (`Qwen3`, `DeepSeek-R1`, `QwQ`).
   * `-tb` = hilos lógicos, `-np 1`, `--cache-reuse 256` y `-lm none` en Windows GPU/GTT.
2. **Validación Empírica Objetiva por Hardware (`app/guarida_manager/tuning/`):** durante el afinamiento automático de cada equipo y modelo, se toma esa Base Universal como punto de comparación junto al baseline CPU y **se prueban objetivamente todas las dimensiones disponibles** en el binario detectado (`etapa_0` a `etapa_6`), persistiendo el ganador completo en SQLite (`extra_args_json`) para que `LlamaServerConfig.desde_afinamiento()` lo respete siempre por encima de los valores por defecto.

---

## 2. Etapas de prueba implementadas

* **`etapa_0_baseline`:** suelo CPU seguro (`ngl=0`, `spec_type="none"`, `poll=50`, `cache_ram=0`).
* **`etapa_0_base_universal`:** referencia inicial de la Base Universal con GPU.
* **`etapa_1_ngl`:** prueba directa de carga total (`ngl=99`) cuando el modelo cabe con holgura (< 85 % de VRAM/GTT) y búsqueda binaria si falla o es ajustado.
* **`etapa_2_threads`:** hilos CPU óptimos.
* **`etapa_3_batch` y `etapa_3_poll`:** `batch`/`ubatch` y sondeo `--poll`.
* **`etapa_4_kv_fa`:** FlashAttention (`on`/`off`) y caché KV simétrica y asimétrica (`f16/f16`, `q8_0/q8_0`, `q8_0/q4_0`; excluyendo `f8_e4m3` por incompatibilidad Vulkan).
* **`etapa_5_spec`, `etapa_5_cache_ram`, `etapa_5_reasoning`:** variantes `ngram-*` soportadas por el binario, `--cache-ram` acotado a `<= 25%` de RAM libre y `--reasoning` (`off` vs `auto`) en modelos híbridos.
* **`etapa_6_ctx`:** escalones de contexto máximo estable, con respaldo automático `fa=True + q8_0/q8_0` en `>= 8192` si `f16` desborda memoria.

---

## 3. Explicación en lenguaje claro para usuario no avanzado

`GeneradorInformesTuning` (`app/guarida_manager/tuning/informes.py`) traduce la sesión ganadora a lenguaje cotidiano (`formatear_explicacion_sencilla` y `exportar_explicacion_markdown`), accesible automáticamente al finalizar el afinamiento tanto por CLI (`python -m guarida_manager.tuning`) como en el menú interactivo (`menu.py`):
* Indica el equipo detectado, cuántas combinaciones reales se probaron y cuántas se descartaron.
* Compara "Antes (modo básico)" vs "Ahora (tu configuración ideal)" en `tok/s`, palabras aproximadas por segundo, espera al primer mensaje y memoria pico real (`GB`).
* Explica en términos sencillos el porqué de cada ajuste elegido (capas en gráfica, tamaño de conversación en páginas aproximadas, compresión de memoria intermedia, acelerador de código, memoria rápida entre proyectos y espera sin sondeo).

---

## 4. Validación empírica en vivo (`Qwen3-4B-Q4_K_M.gguf` + `llama-server b12823`)

Ejecución real con `python -m guarida_manager.tuning --perfil rapido --objetivo equilibrado` en Perfil B (`i5-1135G7` + `Intel Iris Xe Graphics` + `31,6 GB RAM`):
* **Pruebas ejecutadas:** 15 combinaciones (`14` estables, `1` descartada por incompatibilidad `q8_0` sin `-fa`).
* **Baseline CPU (`etapa_0_baseline`):** `TG 5,5 tok/s` | `PP 9,9 tok/s` | `TTFT 11,44 s` | `Score 3,15`.
* **Ganador medido (`etapa_4_kv_fa` · `ngl=99, fa=True, q8_0/q8_0`):** **`TG 9,9 tok/s` (`~7,5 palabras/s`, `+81%`)** | **`PP 43,1 tok/s` (`+335%`)** | **`TTFT 2,85 s`** | **`3,18 GB` memoria pico** | **`Score 7,27`**.
* **Tests automatizados:** `python -m unittest discover -s tests -q` -> `192 tests OK`.
