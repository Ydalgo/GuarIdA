# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Contexto Adaptativo, Cola de Prioridad y Destilador de Memoria L1
- **Identificador:** MOD-CONTEXTO-MEMORIA
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-28
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Validado
- **Ubicación en el proyecto:** `src/guarida_manager/contexto_adaptativo.py`, `cola_contexto.py`, `destilador_memoria.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

En conversaciones técnicas prolongadas, el historial, los hechos del proyecto y las salidas de herramientas compiten por la ventana `ctx_size` y degradan el acierto de caché KV (`cache_n`), mientras que las tareas de fondo (prefetch o destilación) pueden bloquear la inferencia interactiva del usuario.

**Objetivo principal:**

Controlar de forma 100 % determinista el presupuesto de tokens RAG, podar salidas de herramientas por categoría semántica, consolidar hechos en `ficha_l1` compacta y planificar trabajos en segundo plano mediante cola de prioridades `P0–P4`.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Resumir todo con llamadas extra al LLM (lento, costoso y rompe KV) o truncado FIFO ciego.
- **Solución elegida:** Arquitectura M1–M3 (`ADR-015`) puramente determinista en Python sin llamadas LLM adicionales para planificación de presupuesto.

## 4. Funcionamiento interno

1. `contexto_adaptativo.py` clasifica complejidad (`baja` -> 512, `media` -> 1500, `alta` -> 3000, `muy_alta` -> 6000 tokens RAG), ajusta `top_k` y expansión multihop, poda herramientas según categoría (`persistente`, `tarea_activa`, `recuperable`, `descartable`) y filtra bloques RAG ya en KV.
2. `destilador_memoria.py` (`DestiladorMemoriaL1`) consolida `hechos_proyecto` (`activo`/`superseded`) en una `ficha_l1` compacta deduplicada por sujeto en Zona 2 (`l1_version`).
3. `cola_contexto.py` prioriza inferencia interactiva (`P0`) sobre prefetch JIT o consolidación (`P1..P4`).

## 5. Algoritmos y lógica de decisión

Ver `docs/ALGORITMOS/planificador_contexto_adaptativo.md` y `docs/ALGORITMOS/destilador_memoria_y_compresion.md`.

## 6. Elección tecnológica

Python estándar (`heapq`/`queue.PriorityQueue`, `dataclasses`, `threading`, `sqlite3`).

## 7. Seguridad, rendimiento y mantenimiento

- **Rendimiento verificado (`bench_adr0015.py`):** `-33,1 %` tokens evaluados, `-37,0 %` tiempo de prefill, `-26,5 %` latencia total y `-33,7 %` caracteres de memoria por turno (`ficha_l1`).

## 8. Integración y pruebas

Integrado en `chat.py` y `web/server.py` (Fases 8 y 9). Cubierto por `tests/test_cache.py` y `tests/test_proyectos.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-28 | Implementación M1, M2, M3 | ADR-015 | Reducción 37% prefill sin romper KV |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-012`, `ADR-015`
- **Algoritmos relacionados:** `planificador_contexto_adaptativo.md`, `destilador_memoria_y_compresion.md`
