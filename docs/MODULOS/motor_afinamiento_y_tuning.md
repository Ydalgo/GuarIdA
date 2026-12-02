# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Motor de Afinamiento Empírico, Batería de Estrés y Tests de Embeddings
- **Identificador:** MOD-TUNING
- **Versión:** 1.3
- **Fecha de creación:** 2026-11-07
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Verificado
- **Ubicación en el proyecto:** `src/guarida_manager/tuning/` (`capacidades.py`, `perfiles.py`, `buscador.py`, `ejecutor.py`, `bateria.py`, `scoring.py`, `informes.py`, `__main__.py`), `src/guarida_manager/comparator.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Encontrar de forma desatendida y reproducible la mejor configuración de `llama-server` para cada par `(modelo, hardware)` sin barridos exhaustivos interminables, y medir con rigor tanto la calidad/velocidad generativa como la precisión de recuperación RAG de los modelos de embeddings.

**Objetivo principal:**

Automatizar descubrimiento de capacidades, búsqueda por etapas `etapa_0..etapa_6`, batería de estrés estadística, scoring multi-objetivo, informes comprensibles para usuarios no técnicos y benchmark automático de embeddings.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Valores fijos globales o scripts ad-hoc sin persistencia ni control de variables de confusión.
- **Solución elegida:** Arquitectura modular en `tuning/` (`ADR-007`, `ADR-016`, `ADR-018`) con `BateriaEstresLlama`, `EvaluadorScoring`, `BuscadorAfinamientoEtapas`, `GeneradorInformesTuning` y `ComparadorModelosHardware`.

## 4. Funcionamiento interno

1. `capacidades.py` inspecciona `--help`/`--list-devices` del binario.
2. `buscador.py` recorre `etapa_0_baseline` -> `etapa_0_base_universal` -> `etapa_1_ngl` -> `etapa_2_threads` -> `etapa_3_batch/poll` -> `etapa_4_kv_fa` -> `etapa_5_spec/cache_ram/reasoning` -> `etapa_6_ctx` con poda temprana.
3. `bateria.py` ejecuta escenarios de rendimiento (PP/TG/TTFT/mixto), precisión generativa (`calidad_json`, `edicion_codigo`, `precision_factual`) y escenario RAG de embeddings (`ejecutar_escenario_embedding_rag`).
4. `scoring.py` evalúa objetivos y `informes.py` genera reportes técnicos y explicaciones sencillas.

## 5. Algoritmos y lógica de decisión

Ver fichas detalladas en:
- `docs/ALGORITMOS/afinamiento_empirico_y_scoring.md`
- `docs/ALGORITMOS/benchmark_embeddings_rag.md`
- `docs/ALGORITMOS/comparativa_empirica_modelos.md`

## 6. Elección tecnológica

Python estándar (`statistics`, `random`, `ast`, `json`, `csv`, `math`) + `psutil`.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Ejecución sandboxed controlada en pruebas de código y saneamiento de flags CLI.
- **Rendimiento:** Poda temprana y perfiles temporales acotados (`rapido`, `estandar`, `exhaustivo`).

## 8. Integración y pruebas

Cubierto por `tests/test_tuning.py` (22/22 OK en `3.221 s`), `tests/test_comparator.py` y `tests/test_web.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-07 | Subsistema tuning completo | ADR-007 | Benchmarking reproducible |
| 1.1 | 2026-11-28 | Puerta de calidad, escenarios F/G y `<think>` | ADR-014 | Calidad real verificada |
| 1.2 | 2026-11-29 | Etapas 0–6 universales e informes sencillos | ADR-016 | +81% TG validado |
| 1.3 | 2026-12-02 | Tests automáticos de embeddings RAG | ADR-018 | Ganadores Global/Idioma/Código |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-007`, `ADR-014`, `ADR-016`, `ADR-018`
- **Algoritmos relacionados:** `afinamiento_empirico_y_scoring.md`, `benchmark_embeddings_rag.md`, `comparativa_empirica_modelos.md`
