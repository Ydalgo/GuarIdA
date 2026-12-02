# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Tests automáticos de modelos de embeddings RAG en Fase 4 con ganadores Global/Idioma/Código
- **Identificador:** IDEA-008
- **Fecha de propuesta:** 2026-12-02
- **Estado:** Implementada
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Tuning (`tuning/bateria.py`) y Fase 4 Web (`web/server.py`, `app.js`)

## 2. Origen y motivación

Los usuarios necesitaban medir objetivamente cuál modelo de embeddings recupera mejor documentación multilingüe (`es`/`en`/`sv`) y código Python/AST en lugar de fiarse solo de la velocidad `emb/s`.

## 3. Descripción de la propuesta

Corpus RAG controlado de 12 documentos y 8 consultas parafraseadas con métricas `Top-1`, `Recall@3`, `MRR`, margen coseno, `emb/s` y `Score General`.

## 4. Beneficios esperados

Elección empírica automatizada del ganador Global, Idioma y Código en Fase 4.

## 5. Riesgos, coste y dependencias

Requiere arrancar temporalmente `llama-server --embedding` por cada modelo evaluado, con cierre garantizado en `finally`.

## 6. Alternativas o enfoques posibles

Implementado en `bateria.py` y expuesto vía `POST /api/tests_embeddings`.

## 7. Criterio de activación o cierre

- **Motivo de cierre:** Implementada y verificada en `tests/test_tuning.py` (22/22 OK) y `tests/test_web.py` (20/20 OK).
- **Referencias vinculadas:** [`ADR-018`](../../DECISIONES/ADR-018-libro-10-fases-mantenimiento-gguf-y-tests-embeddings.md), [`benchmark_embeddings_rag.md`](../../ALGORITMOS/benchmark_embeddings_rag.md)
