# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificacion de la idea

- **Titulo:** Uso de SLM generativo ultraligero (`0.36B-1B`) como herramienta de decision binaria (`SI`/`NO`)
- **Identificador:** IDEA-098
- **Fecha de propuesta:** 2026-12-19
- **Estado:** Descartada
- **Prioridad estimada:** Baja
- **Area del sistema afectada:** Orquestador / Enrutamiento / Inferencia (`llama.cpp`)

## 2. Origen y motivacion

**¿De donde surge la idea?**

Analisis comparativo de arquitecturas de decision rapida ("System 1", como `laya-mlx`) para determinar si modelos generativos GGUF muy pequenos (`0.36B-1B`) compatibles con `llama.cpp` podrian actuar como filtro/decisor binario rapido en hardware modesto.

**¿Que necesidad o mejora aborda?**

Ahorrar latencia y contexto del modelo principal tomando decisiones previas en codigo (enrutamiento web, guardrails, validacion de contexto RAG o sintaxis).

## 3. Descripcion de la propuesta

Mantener un modelo GGUF ultraligero (`smollm2-360m-instruct-q8`, `qwen2.5-0.5b-chat-q4` o `llama-3.2-1b-chat-q4`) en CPU o GPU Vulkan con gramatica GBNF `SI|NO` y `temperature=0.0` para responder consultas binarias predefinidas por el orquestador.

## 4. Beneficios esperados

- Huella de memoria reducida (`744-1432 MB` RAM pico).
- Latencia baja (`128.9-307.0 ms` P50) y hasta `8.03 req/s` en GPU Vulkan.

## 5. Riesgos, coste y dependencias

- **Riesgo critico de fiabilidad (verificado empiricamente):** en bateria multilingue exigente (`ES`/`EN`/`SV`, 60 casos x 3 repeticiones, [`estudio_decisor_binario_slm.md`](../../BENCHMARKS/estudio_decisor_binario_slm.md)), todos los candidatos obtuvieron precision equivalente al azar (`48.33% - 51.67%` en `0.36B-1B`, y `55.0% - 56.11%` en referencia `3B`) con sesgo extremo de clase (`100% SI` en `smollm2-360m`, `89-91% NO` en `qwen2.5-0.5b`).
- En sueco (`SV`), ninguno de los 4 modelos supero el `50.0%`.

## 6. Alternativas o enfoques posibles

1. Utilizar **encoders / embeddings / rerankers dedicados** ya validados en GuarIdA (como `qwen3-embedding-0.6b-q5`, `94.3%` de precision).
2. Reglas deterministas en codigo (AST, expresiones regulares, politicas de sandbox) para validaciones tecnicas sin LLM.

## 7. Criterio de activacion o cierre

- **Motivo de descarte:** Descartada tras estudio empirico exhaustivo (1.560 inferencias en SLMs generativos `0.36B-3B` en CPU/GPU Vulkan + 180 inferencias reales sobre `convaiinnovations/laya-multilingual` y 720 sobre encoders GGUF por coseno). Los SLMs generativos obtuvieron `48.3% - 56.1%` por sesgo extremo de clase; `laya-multilingual` subio a `63.33%` global (`83.33%` en `grounding` y `adversarial`, `70.0%` ES / `60.0%` EN / `60.0%` SV), pero se quedo en `50.0%` *zero-shot* en `routing`, `seguridad` y `codigo`, requiriendo ademas `PyTorch` (`25.1 s` de carga y `2.3 GB` de RAM).
- **Referencias vinculadas:** [`estudio_decisor_binario_slm.md`](../../BENCHMARKS/estudio_decisor_binario_slm.md), [`bench_decisor_multilingue.py`](../../../herramientas/bench_decisor_multilingue.py), [`bench_laya_y_encoders.py`](../../../herramientas/bench_laya_y_encoders.py), [`test_bench_decisor_multilingue.py`](../../../tests/test_bench_decisor_multilingue.py).
