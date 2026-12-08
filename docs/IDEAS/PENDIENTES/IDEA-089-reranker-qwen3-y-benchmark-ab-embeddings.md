# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Reranker local (`Qwen3-Reranker-0.6B`), benchmark A/B de embeddings y separación de índices
- **Identificador:** IDEA-089
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** RAG Híbrido (`proyectos.py`, `reranker_routing.py`), Tuning (`tuning/`) y Catálogo de Embeddings

## 2. Origen y motivación

**¿De dónde surge la idea?**

Evaluación comparativa de embeddings modernos frente a `BGE-M3` (referencia): `Qwen3-Embedding-0.6B` (Apache 2.0, 32K contexto, hasta 1024 dims, instrucciones personalizadas), `Nomic Embed v2 MoE` (Apache 2.0, 305M activos, 512 tokens) y `Jina Embeddings v5 Small/Nano` (descartado para uso comercial por licencia `CC BY-NC 4.0`).

**¿Qué necesidad o mejora aborda?**

Mejorar la precisión de recuperación en código y documentación multilingüe (español/inglés) combinando búsqueda densa + BM25 léxica + reranking semántico (`Qwen3-Reranker-0.6B`) sin mezclar vectores de modelos o dimensiones distintas en un mismo índice.

## 3. Descripción de la propuesta

1. **Benchmark A/B en Fase 4 sobre corpus real:** comparar `bge-m3-q4` vs `qwen3-embedding-0.6b-q5` vs `nomic-embed-text-v2-moe-q4` midiendo `Recall@5/10`, `MRR`, latencia de consulta, tiempo de indexación y RAM pico.
2. **Reranker `Qwen3-Reranker-0.6B`:** integrar un paso opcional de *reranking* sobre los candidatos fusionados de BM25 + vectorial antes de inyectarlos al prompt.
3. **Aislamiento de índices por modelo/dimensión:** garantizar que al cambiar el modelo de embedding se regenere o segregue el índice vectorial para no mezclar espacios vectoriales incompatibles.

## 4. Beneficios esperados

- Mayor precisión en recuperación de código (`authenticate_user()`, símbolos exactos) y consultas en español sobre documentación en inglés.
- Eliminación de degradación silenciosa por mezcla de vectores de distinta dimensión.

## 5. Riesgos, coste y dependencias

- **Licencias:** evitar `Jina v5 Small/Nano` (`CC BY-NC 4.0`) en distribución comercial; usar exclusivamente Apache 2.0 / MIT (`Qwen3-Embedding`, `Qwen3-Reranker`, `BGE-M3`, `Nomic v2 MoE`).
- **Coste de reindexación:** cambiar de modelo exige reindexar los proyectos activos.

## 6. Alternativas o enfoques posibles

- Mantener `BGE-M3` como estándar estable mientras `Qwen3-Embedding-0.6B` se valida en A/B (enfoque adoptado).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Ejecutar comparativa A/B en `test_tuning.py` / corpus de GuarIdA y definir esquema de `modelo_embedding_id` + `dimension` por índice en `proyectos.db`.
- **Referencias vinculadas:** [`src/guarida_manager/downloader/models.py`](../../../src/guarida_manager/downloader/models.py), [`src/guarida_manager/reranker_routing.py`](../../../src/guarida_manager/reranker_routing.py).
