# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Benchmark multidimensional, reproducible y adaptativo (Calidad, Rendimiento, Eficiencia y Perfil de Capacidades)
- **Identificador:** IDEA-090
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Implementada
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Tuning (`tuning/bateria.py`, `tuning/scoring.py`), Web (`web/server.py`, `app.js`), Caché SQLite (`cache.py`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Revisión crítica del sistema actual de calibración en Fase 4:
- En embeddings, el corpus actual (`12` docs, `8` consultas) hace que cada consulta pese `12,5 %` y el margen coseno pesa `15 %` en `score_general`.
- En modelos generativos, `calibrar_precision_modelo_activo` usa `repeticiones_min=1`, evalúa solo 3 escenarios (`calidad_json`, `edicion_codigo`/`razonamiento_clinico`, `precision_factual`), y comprime resultados heterogéneos en un único `score_general` con umbrales fijos (`30 tok/s`, `300 ms`).

**¿Qué necesidad o mejora aborda?**

Permitir que GuarIdA seleccione automáticamente el mejor modelo local para cada tarea (código, RAG, análisis, clasificación, agente autónomo) con mediciones reproducibles, sin que una velocidad alta compense una calidad insuficiente.

## 3. Descripción de la propuesta

Evolucionar el sistema en fases incrementales conservando la compatibilidad con `bateria.py`, `scoring.py` y SQLite:

1. **Tres dimensiones independientes + perfil de capacidades:**
   - Separar `Calidad` (umbral mínimo obligatorio), `Rendimiento` (`TTFT`, `tok/s`, carga, `P50`/`P95` en frío/caliente/sostenido) y `Eficiencia` (`RAM`/`VRAM` pico, tamaño en disco).
   - Perfil por capacidad: Comprensión/Instrucciones, Razonamiento, Programación (AST + ejecución funcional), Fiabilidad, Estructurado (JSON/extracción) y Agéntico (`<tool_call>`).
2. **Niveles `QUICK` / `STANDARD` / `DEEP`:**
   - **Embeddings:** `QUICK` (30 docs / 20 consultas), `STANDARD` (150 / 100), `DEEP` (500+ / 300+) con conjuntos independientes (`es`, `en`, `sv`, `código`) y consultas multilingües cruzadas; incorporar `nDCG@5`, `Recall@1/3/5`, `MRR`, `Precision@K` y robustez semántica (paráfrasis, sinónimos, ambigüedad, negativas), dejando `margen_coseno` solo como indicador diagnóstico.
   - **Generativo:** repeticiones `1` (`QUICK`), `3` (`STANDARD`), `5-10` (`DEEP`) con variantes de prompt y semillas.
3. **Arquitectura modular extensible:**
   - Desacoplar `bateria.py` progresivamente en módulos por dominio (`core/`, `embeddings/`, `generative/`, `performance/`, `datasets/{quick,standard,deep}/`) con metadatos de versión de benchmark, modelo, cuantización, backend, parámetros y `hash_hardware`.

## 4. Beneficios esperados

- Selección operativa fiable del mejor modelo por rol y hardware sin sesgos por muestras pequeñas.
- Comparabilidad histórica entre versiones de GuarIdA y distintos equipos (`hash_hardware`).

## 5. Riesgos, coste y dependencias

- **Tiempo de ejecución:** un modo `DEEP` completo puede tardar decenas de minutos en CPU; se mitiga manteniendo `QUICK` por defecto para validación rápida y `STANDARD`/`DEEP` bajo demanda.
- **Compatibilidad retroactiva:** mantener campos existentes (`precision_pct`, `score_general`, `precision_desglose_json`) mientras se añaden las nuevas dimensiones.

## 6. Alternativas o enfoques posibles

- Reescribir todo desde cero vs. **evolución incremental en 3 oleadas** (recomendado):
  - **Oleada 1 (Crítica):** repeticiones configurables (`QUICK/STANDARD/DEEP`), `P50`/`P95`, separación `calidad / rendimiento / eficiencia` con umbral mínimo de calidad, y ampliación inicial del corpus de embeddings (`QUICK` 30/20 + `nDCG@5` + cruzadas `es->en`).
  - **Oleada 2 (Alta):** ejecución funcional de código, pruebas de seguimiento de instrucciones/razonamiento y evaluación agéntica de herramientas.
  - **Oleada 3 (Arquitectura):** modularización completa en `benchmarks/` y perfil adaptativo en el selector automático de Fase 9.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Aprobación del usuario para iniciar la **Oleada 1** sobre `bateria.py`, `scoring.py` y `web/server.py`.
- **Referencias vinculadas:** [`src/guarida_manager/tuning/bateria.py`](../../../src/guarida_manager/tuning/bateria.py), [`src/guarida_manager/tuning/scoring.py`](../../../src/guarida_manager/tuning/scoring.py), [`src/guarida_manager/web/server.py`](../../../src/guarida_manager/web/server.py).
