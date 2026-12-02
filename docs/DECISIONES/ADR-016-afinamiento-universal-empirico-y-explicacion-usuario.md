# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Afinamiento Universal Empírico, Validación por Hardware y Explicación para Usuario No Avanzado
- **Identificador:** ADR-016
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-29
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Validado
- **Ubicación en el proyecto:** `app/guarida_manager/engine/server.py`, `app/guarida_manager/tuning/` (`buscador.py`, `informes.py`)
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Los experimentos `E1–E5` en `b12823` mostraron fuertes mejoras en Perfil B, pero ningún ajuste óptimo de un equipo concreto debe imponerse a ciegas en ordenadores distintos; además, los usuarios no técnicos necesitan entender en lenguaje claro qué ganó la calibración y por qué.

**Objetivo principal:**

Establecer dos capas (Base Universal segura + validación empírica `etapa_0..etapa_6`) y traducir los resultados a lenguaje cotidiano mediante `GeneradorInformesTuning`.

## 3. Análisis de alternativas y decisiones

1. **Base Universal (`aplicar_optimizaciones_seguras`):** `--spec-type ngram-simple` (fallback `ngram-mod`), `--cache-ram` adaptativo (`512/1024/2048` MiB), `--poll 0` con GPU, `--reasoning off` opt-in en perfiles rápidos híbridos, `-tb` lógicos, `-np 1`, `--cache-reuse 256`, `-lm none` en Windows GPU/GTT.
2. **Validación Empírica (`etapa_0..etapa_6`):** `etapa_0_baseline` (CPU), `etapa_0_base_universal`, `etapa_1_ngl` (carga directa si <85% VRAM/GTT o búsqueda binaria), `etapa_2_threads`, `etapa_3_batch`/`poll`, `etapa_4_kv_fa` (simétrica/asimetricas excluyendo `f8_e4m3` en Vulkan), `etapa_5_spec`/`cache_ram`/`reasoning`, `etapa_6_ctx` (respaldo `fa=True + q8_0/q8_0` >=8192). Persistencia en `extra_args_json`.
3. **Explicación sencilla (`informes.py`):** `formatear_explicacion_sencilla` y `exportar_explicacion_markdown`.

## 4. Funcionamiento interno

El afinador compara la Base Universal y el baseline CPU contra todas las etapas viables y persiste el ganador exacto en SQLite para que `desde_afinamiento()` lo aplique siempre.

## 5. Algoritmos y lógica de decisión

Ver `docs/ALGORITMOS/afinamiento_empirico_y_scoring.md`.

## 6. Elección tecnológica

Python estándar + `llama-server b12823` + SQLite (`configuraciones_optimas`).

## 7. Seguridad, rendimiento y mantenimiento

**Validación empírica en vivo (`Qwen3-4B-Q4_K_M`, Perfil B):**
- 15 combinaciones (`14` estables, `1` descartada por `q8_0` sin `-fa`).
- Baseline CPU: `TG 5,5 tok/s`, `PP 9,9 tok/s`, `TTFT 11,44 s`, `Score 3,15`.
- Ganador (`ngl=99, fa=True, q8_0/q8_0`): **`TG 9,9 tok/s (+81%)`**, **`PP 43,1 tok/s (+335%)`**, **`TTFT 2,85 s`**, **`3,18 GB` pico**, **`Score 7,27`**.

## 8. Integración y pruebas

192 tests OK al cierre del ADR (`tests/test_tuning.py`, `tests/test_engine.py`).

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-29 | ADR 0016 original | Base Universal + validación empírica + informes claros | +81% TG y UX accesible |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-007`, `ADR-014`, `ADR-017`
- **Módulos relacionados:** `docs/MODULOS/motor_afinamiento_y_tuning.md`, `docs/MODULOS/motor_inferencia_llama.md`
