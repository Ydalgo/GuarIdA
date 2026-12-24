# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificacion de la idea

- **Titulo:** Perfil de 16 especialidades de modelos y almacen historico SQLite de metricas
- **Identificador:** IDEA-101
- **Fecha de propuesta:** 2026-12-24
- **Estado:** Implementada
- **Prioridad estimada:** Alta
- **Area del sistema afectada:** Evaluacion / Calibracion / API Web / SQLite

## 2. Origen y motivacion

**De donde surge la idea?**

De la necesidad de medir y almacenar metricas por especialidad mas alla del problema aritmetico unico de `reasoning_eval.py`, de forma analoga a como GuarIdA ya evalua combinaciones de embeddings.

**Que necesidad o mejora aborda?**

Permitir seleccionar el mejor modelo local para cada rol concreto (orquestador, validador de decisiones, obediencia al prompt/`AGENTS.md`, internet, RAG, mucho contexto, resumenes, rapido/triage, tool calling, extraccion, memoria multi-turno, codigo, seguridad, multilingue y redaccion) conservando el historico completo de todas las evaluaciones en SQLite.

## 3. Descripcion de la propuesta

Se implementa [`src/guarida_manager/evaluacion/especialidades.py`](../../../src/guarida_manager/evaluacion/especialidades.py) con:
- Catalogo `ESPECIALIDADES_MODELO` de **16 especialidades** en 4 bloques (`gobernanza`, `conocimiento`, `ejecucion`, `dominio`).
- Baterias deterministas en 2 capas (`rapida` y `profunda`) con verificadores objetivos (reglas exactas, DAG JSON sin ciclos, matriz de veredicto, abstencion calibrada, anti-inyeccion web, citas RAG, multi-needle, recall de hechos, JSON schema, AST + tests en sandbox minimo, deteccion de vulnerabilidades).
- Almacen historico `AlmacenMetricasEspecialidades` (SQLite WAL, *append-only*) que guarda `score`, `fiabilidad`, `eficiencia`, `latencia_s`, `tokens_por_seg`, `ttft_ms`, `falsos_positivos`, `errores_formato` y `detalles_json`.
- Endpoints de consulta HTTP en [`src/guarida_manager/web/routes/integrations.py`](../../../src/guarida_manager/web/routes/integrations.py): `/api/metrics/specialties/{catalog,profile,ranking,recommendations,history}`.

## 4. Beneficios esperados

- **Objetividad y reproducibilidad:** verificacion determinista sin sesgo LLM-as-judge ni dependencias externas.
- **Trazabilidad historica completa:** ninguna evaluacion sobrescribe resultados anteriores; se puede comparar la evolucion de cada modelo.
- **Asignacion optima de roles:** `recomendar_roles_optimos()` elige automaticamente el mejor modelo local para cada especialidad (priorizando eficiencia en `rapido_triage` y calidad+fiabilidad en el resto).

## 5. Riesgos, coste y dependencias

- **Complejidad:** baja-media; modulo aislado sin dependencias nuevas.
- **Consumo:** la capa `rapida` esta disenada para ejecuciones breves; la capa `profunda` amplia los casos por especialidad.
- **Seguridad:** el verificador de `codigo_parches` usa un `builtins` minimo restringido; no expone sistema de archivos ni red.

## 6. Alternativas o enfoques posibles

1. **LLM-as-judge:** descartado por lentitud, circularidad y no determinismo en hardware local.
2. **Solo una puntuacion global:** descartado porque oculta fortalezas especificas (un modelo rapido puede ser excelente en triage y debil en codigo o validacion).
3. **Baterias deterministas por especialidad con SQLite historico (elegida):** reproducible, auditable y extensible a futuras capas A/B.

## 7. Criterio de activacion o cierre

- **Estado de cierre:** Implementada y verificada con `tests/test_especialidades_metricas.py` (`2/2 OK`, `2.197s`).
- **Referencias vinculadas:** [`docs/MODULOS/especialidades_metricas.md`](../../MODULOS/especialidades_metricas.md), [`src/guarida_manager/evaluacion/especialidades.py`](../../../src/guarida_manager/evaluacion/especialidades.py), [`docs/HISTORIAL/CHANGELOG.md`](../../HISTORIAL/CHANGELOG.md).
