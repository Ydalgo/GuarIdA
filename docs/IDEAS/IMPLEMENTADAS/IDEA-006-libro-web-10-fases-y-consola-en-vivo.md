# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Libro web de 10 fases sincronizado con consola categorizada en vivo y banner global de descargas
- **Identificador:** IDEA-006
- **Fecha de propuesta:** 2026-12-01
- **Estado:** Implementada
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Interfaz Web (`web/server.py`, `web/static/`)

## 2. Origen y motivación

La interfaz web necesitaba sincronizar la selección de modelos entre Fase 2 y Fase 3 con una cola asíncrona sin bloqueos, mostrar velocidad y ETA global de descargas y ofrecer logs categorizados en tiempo real.

## 3. Descripción de la propuesta

Sincronización directa Fase 2->3, cola asíncrona multi-descarga con bloqueo de duplicados, banner global persistente con `MB/s` y ETA individual/total, y consola en vivo con 15 categorías.

## 4. Beneficios esperados

Transparencia operativa completa y flujo guiado sin confusión entre fases.

## 5. Riesgos, coste y dependencias

Resuelto dentro de `ThreadingHTTPServer` y Vanilla JS sin añadir dependencias externas.

## 6. Alternativas o enfoques posibles

Implementado directamente sobre la SPA actual (`ADR-018`).

## 7. Criterio de activación o cierre

- **Motivo de cierre:** Implementada y verificada en `tests/test_web.py` (`ADR-018`).
- **Referencias vinculadas:** [`ADR-018`](../../DECISIONES/ADR-018-libro-10-fases-mantenimiento-gguf-y-tests-embeddings.md)
