# ADR-044: Reranker Local, Benchmark A/B de Embeddings y Segregacion de Indices (`IDEA-089`)

## 1. Identificacion del componente
- **Nombre:** Reranking Semantico (`Qwen3-Reranker-0.6B`) y Aislamiento de Indices Vectoriales
- **Identificador:** `ADR-044`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `ADR-010`, `ADR-018` y `ADR-024`)
- **Ubicacion en el proyecto:** `src/guarida_manager/reranker_routing.py`, `src/guarida_manager/indice_hibrido.py`, `src/guarida_manager/proyectos.py`, `src/guarida_manager/msda/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Cambiar de modelo de embeddings (`bge-m3` vs `qwen3-embedding-0.6b` vs `nomic-embed-v2-moe`) puede mezclar vectores de dimensiones incompatibles en un mismo indice, y la fusion BM25 + densa se beneficia de un *reranker* cruzado ligero.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Usar modelos con licencia no comercial (`CC BY-NC 4.0` como `Jina v5`) o un unico indice sin metadatos de dimension.
- **Alternativa B (elegida):** Exigir licencia OSI/permisiva (Apache 2.0 / MIT), segregar indices por `(modelo_embedding_id, dimension)` en `proyectos.db` y anadir paso opcional de *reranking* (`Qwen3-Reranker-0.6B`) en `reranker_routing.py`.

## 4. Funcionamiento interno
1. Cada indice registra `modelo_embedding_id` y `dimension`; si cambia el modelo activo, se crea o regenera el indice correspondiente sin mezclar vectores.
2. BM25 + vectorial recuperan top-K candidatos; si el reranker esta activo y cabe en RAM, reordena top-N antes de inyectar al prompt.
3. Benchmark A/B en Fase 4 mide `Recall@5/10`, `MRR` y latencia.

## 5. Algoritmos y logica de decision
Fusion RRF (BM25 + coseno `int8`) seguida de *cross-encoder scoring* opcional con umbral de presupuesto de latencia.

## 6. Eleccion tecnologica
Python 3.12, `indice_hibrido.py`, `reranker_routing.py` y `llama-server` / `CoordinadorCPU`.

## 7. Seguridad, rendimiento y mantenimiento
Cumplimiento estricto de licencias Apache 2.0 / MIT; reindexacion controlada via `Local Worker`.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** comparativa A/B en `test_indice_hibrido.py` y `test_tuning.py` + validacion de rechazo de mezcla de dimensiones.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-044` formalizando `IDEA-089` | Evitar corrupcion dimensional y elevar precision RAG | RAG multilingue y codigo mas preciso |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-089`](../IDEAS/IMPLEMENTADAS/IDEA-089-reranker-qwen3-y-benchmark-ab-embeddings.md)
- **ADRs relacionados:** [`ADR-018`](ADR-018-libro-10-fases-mantenimiento-gguf-y-tests-embeddings.md), [`ADR-024`](ADR-024-cuantizacion-int8-indice-vectorial.md)
