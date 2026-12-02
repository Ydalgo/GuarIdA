# Algoritmos y Heuristicas (`docs/ALGORITMOS/`)

> Cada algoritmo documenta principio matematico, variables, ponderaciones, orden de ejecucion, ejemplo practico, casos especiales y limitaciones ([`FICHA_TECNICA.md`](../PLANTILLAS/FICHA_TECNICA.md)).

| Algoritmo | Proposito | Modulo Principal | Ficha |
| :--- | :--- | :--- | :--- |
| **Validacion Estricta GGUF** | Detectar archivos `.gguf` truncados o corruptos en arranque | `downloader/models.py` | [`validacion_estricta_gguf.md`](validacion_estricta_gguf.md) |
| **Capas GPU y VRAM/GTT** | Dimensionar `n_gpu_layers` y memoria segura sin OOM | `memory_probe.py`, `comparator.py`, `buscador.py` | [`calculo_capas_gpu_y_vram.md`](calculo_capas_gpu_y_vram.md) |
| **Afinamiento y Scoring Generativo** | Exploracion por etapas y puntuacion de `calidad_json`/`codigo`/`factual` | `tuning/buscador.py`, `bateria.py`, `scoring.py` | [`afinamiento_empirico_y_scoring.md`](afinamiento_empirico_y_scoring.md) |
| **Benchmark Embeddings RAG** | Evaluar `Top-1`, `Recall@3`, `MRR` y ganadores Global/Idioma/Codigo | `tuning/bateria.py` | [`benchmark_embeddings_rag.md`](benchmark_embeddings_rag.md) |
| **Comparativa Empirica de Modelos** | Estimar viabilidad VRAM y `tok/s` priorizando mediciones SQLite | `comparator.py` | [`comparativa_empirica_modelos.md`](comparativa_empirica_modelos.md) |
| **Busqueda Hibrida y Reranking** | Fusion RRF (`BM25Okapi` + coseno), expansion AST y reranking | `indice_hibrido.py`, `reranker_routing.py` | [`busqueda_hibrida_bm25_vectorial_y_reranking.md`](busqueda_hibrida_bm25_vectorial_y_reranking.md) |
| **Planificador de Contexto Adaptativo** | Presupuesto dinamico RAG (`512-6000`), poda y cola `P0-P4` | `contexto_adaptativo.py`, `cola_contexto.py` | [`planificador_contexto_adaptativo.md`](planificador_contexto_adaptativo.md) |
| **Destilador de Memoria y BPE** | Compactacion `ficha_l1` por sujeto y poda/minificacion AST | `destilador_memoria.py`, `arbol_nodos.py` | [`destilador_memoria_y_compresion.md`](destilador_memoria_y_compresion.md) |

[Volver al indice principal de documentacion](../README.md)
