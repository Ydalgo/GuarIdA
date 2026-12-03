# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Planificador de Contexto Adaptativo, Poda por Categoría y Cola de Prioridad (`P0–P4`)
- **Identificador:** ALG-CONTEXTO-ADAPTATIVO
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-28
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Validado
- **Ubicación en el proyecto:** `src/guarida_manager/contexto_adaptativo.py`, `src/guarida_manager/cola_contexto.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Enviar siempre el mismo `top_k` y la misma cantidad de RAG desperdicia tokens de prefill en preguntas simples (`"¿qué hace esta función?"`) o se queda corto en refactors complejos de arquitectura, mientras que las tareas en segundo plano pueden competir con la inferencia interactiva.

**Objetivo principal:**

Asignar dinámicamente el presupuesto RAG (`512` a `6000` tokens), podar salidas de herramientas sin perder datos de la tarea activa, evitar reinyectar bloques ya presentes en KV (`EstadoCacheSesion`) y priorizar `P0` para inferencia del usuario.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Presupuesto RAG estático o clasificador basado en llamadas extra al LLM.
- **Solución elegida:** Clasificador heurístico determinista en Python (0 ms de latencia LLM) + cola de prioridades `P0–P4` (`ADR-015`).

## 4. Funcionamiento interno

1. Evalúa la consulta buscando indicadores de complejidad (`_INDICADORES_ALTOS`, `_INDICADORES_MUY_ALTOS`, símbolos código `_RE_SIMBOLOS_CODIGO`, longitud).
2. Asigna `PRESUPUESTOS_RAG_TOKENS` (`baja: 512`, `media: 1500`, `alta: 3000`, `muy_alta: 6000`), `TOP_K_POR_COMPLEJIDAD` (`2, 4, 6, 8`) y `_MAX_DEPS_POR_COMPLEJIDAD` (`0, 3, 6, 8`).
3. Acota el presupuesto al espacio libre real de `ctx_size` con margen conservador (`// 3`).
4. `EstadoCacheSesion.filtrar_rag_ya_en_kv()` descarta bloques ya presentes en la caché KV activa.
5. `cola_contexto.py` encola trabajos asignando `P0` a la inferencia interactiva y `P1..P4` a prefetch/destilación.

## 5. Algoritmos y lógica de decisión

- **Nombre del algoritmo:** Presupuesto Adaptativo por Complejidad y Preservación KV (`ADR-015` M1+M3)
- **Variables:**
  - `PRESUPUESTOS_RAG_TOKENS = {"baja": 512, "media": 1500, "alta": 3000, "muy_alta": 6000}`.
  - Categorías `ElementoContexto`: `"persistente" > "tarea_activa" > "recuperable" > "descartable"`.
- **Reglas de decisión:**
  - Las salidas `"persistente"` y `"tarea_activa"` nunca se podan por simple antigüedad antes que `"descartable"` o `"recuperable"`.
  - Si un bloque RAG ya está en `historial_kv` y dentro del límite activo, no se reinyecta en Zona 3.
- **Ejemplo práctico:**
  - En `bench_adr0015.py`: la salida de herramienta de Turno 2 pasa de `2122` a `601` caracteres conservando datos clave; `5` bloques RAG se deduplican contra KV; el tiempo de prefill cae `-37,0 %` (`49442,94 ms -> 31172,95 ms`).
- **Casos especiales:** Ante cambio de Zona 1 o Zona 2 (`l1_version`), `EstadoCacheSesion` incrementa versión de forma explícita y controlada.

## 6. Elección tecnológica

Python estándar (`re`, `hashlib`, `dataclasses`, `queue`).

## 7. Seguridad, rendimiento y mantenimiento

Cero sobrecarga LLM; verificable determinísticamente en pruebas unitarias.

## 8. Integración y pruebas

Validado con `herramientas/bench_adr0015.py` y `tests/test_proyectos.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-28 | Implementación M1 y M3 | ADR-015 | -33,1% tokens y -26,5% latencia |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-014`, `ADR-015`
- **Módulos relacionados:** `docs/MODULOS/contexto_adaptativo_y_memoria.md`, `docs/MODULOS/cache_kv_y_slots.md`
