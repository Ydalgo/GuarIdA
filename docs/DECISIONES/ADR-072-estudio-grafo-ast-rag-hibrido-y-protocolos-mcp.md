# ADR-072: Estudio de Grafo AST, RAG Hibrido Posicional y Protocolos MCP (E4)

## 1. Identificación del componente

- **Identificador:** ADR-072
- **Nombre:** Estudio de Grafo AST, RAG Híbrido Posicional (`HYB2/HYB3`) y Protocolos MCP
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-29
- **Última modificación:** 2026-12-29
- **Estado:** Aceptado (plan acotado para implementación incremental)
- **Ubicación en el proyecto:** `src/guarida_manager/indice_hibrido.py`, `src/guarida_manager/arbol_nodos.py`, `src/guarida_manager/proyectos.py`, `src/guarida_manager/mcp/server.py`, `datos/proyecto_grafo.db`
- **Referencias:** `E4` en [`docs/ROADMAP.md`](../ROADMAP.md), `ADR-031`, `ADR-071`

## 2. Problema y necesidad

`GuarIdA` ya dispone de un almacén SQLite de grafo AST (`datos/proyecto_grafo.db`), un motor híbrido BM25 + vectorial con Reciprocal Rank Fusion (`src/guarida_manager/indice_hibrido.py`) y un servidor MCP por `stdio` (`src/guarida_manager/mcp/server.py` + `__main__.py`). Para evolucionar sin incorporar dependencias pesadas ni romper el modo 100 % offline, hace falta contrastar el estado actual frente a patrones modernos (`Graphify`, `Archify`, `Superpowers`, `MCP Servers`), decidir qué mejoras merecen adoptarse y cuáles se descartan.

## 3. Análisis de alternativas y decisiones

| Área | Estado actual verificado | Mejora seleccionada | Descarte justificado |
| :--- | :--- | :--- | :--- |
| **Grafo AST (`proyecto_grafo.db`)** | Tablas verificadas: `proyectos`, `documentos_proyecto`, `embeddings_cache`, `nodos_ast_grafo`, `relaciones_ast_grafo`. | Exportación SVG/Mermaid bajo demanda de subgrafos locales (vecindario de 1–2 saltos por símbolo/archivo) para evitar grafos ilegibles en repositorios grandes. | Descartada base de datos de grafos externa (Neo4j u otras) por consumo de RAM/disco y ruptura del enfoque portable offline. |
| **RAG híbrido (`indice_hibrido.py`)** | `IndiceBM25` (`k1=1.5`, `b=0.75`) + `IndiceVectorial` + `MotorBusquedaHibrida` (RRF). En UI ya se adoptó la notación posicional `HYB2[P1>P2] (rrf)` y `HYB3[P1>P2>P3] (rrf)`. | Persistir y comparar **orden posicional explícito** (`A>B` ≠ `B>A`) en cachés de evaluación RAG, exponiendo el delta real frente al mejor embedding individual. | Descartada la fusión con pesos aleatorios no registrados o sin línea base individual reproducible. |
| **Descomposición de tareas y protocolos (`mcp/`)** | Despacho declarativo en `mcp/server.py` y entrypoint `mcp/__main__.py`. | Mantener contratos JSON compactos, paginación explícita en listados grandes y respuestas con estado (`ok`, `error`, `origen`) compatibles con clientes MCP y flujos de verificación determinista. | Descartada la multiplicación de herramientas redundantes que inflen el contexto del modelo local. |

## 4. Arquitectura y flujo de datos actual

```mermaid
flowchart LR
    P["proyectos.py / arbol_nodos.py"] --> DB["datos/proyecto_grafo.db\n(nodos_ast_grafo, relaciones_ast_grafo)"]
    P --> IDX["indice_hibrido.py\n(BM25Okapi + Vectorial + RRF)"]
    DB --> MCP["mcp/server.py\n(stdio JSON-RPC)"]
    IDX --> MCP
    IDX --> B2["evaluacion/integration/embedding_matrix.py\n(Matriz IA x Embedding)"]
```

## 5. Algoritmos y reglas clave

- **Tokenización y BM25 (`indice_hibrido.py`):** `_RE_PALABRAS` conserva alfanuméricos y acentos en español; `IndiceBM25` neutraliza IDFs `<= 0.0` para términos ubicuos del repositorio.
- **Fusión RRF posicional (`HYB2/HYB3`):** la clave canónica conserva el orden de los motores (`HYB2[P1>P2]` ≠ `HYB2[P2>P1]`), ya que la sensibilidad al orden de ranking altera los resultados reales en recuperación.
- **Afinidad empírica (`ADR-031`):** `evaluar_matriz_combinaciones()` mide parejas `(embedding_id, generativo_id)` sobre el banco Ground-Truth y persiste por par en `evaluacion_b2_{hash_hardware}` (`GET/POST /api/evaluation/b2-matrix`).

## 6. Tecnología y dependencias

- 100 % compatible con el runtime embebido (`.\runtime\python\python.exe`) y degradación limpia si `numpy` o `rank_bm25` no están presentes (`_TIENE_NUMPY`, `_TIENE_RANK_BM25`).
- Almacenamiento local SQLite sin servicios externos.

## 7. Riesgos y mitigaciones

- **Riesgo:** `proyecto_grafo.db` vacío (`0` filas en tablas de proyecto/nodos) hasta que el usuario indexa un proyecto real.
  - **Mitigación:** La UI y las herramientas MCP deben devolver siempre estados explícitos (`Sin indexar`) en lugar de listas vacías silenciosas.
- **Riesgo:** Regresiones por asumir simetría en híbridos de embeddings.
  - **Mitigación:** Mantener siempre la notación ordenada `HYB2[P1>P2]` / `HYB3[P1>P2>P3]` como clave única.

## 8. Plan de implementación acotado

1. Añadir comando/endpoint de exportación Mermaid/SVG de subgrafo 1–2 saltos desde `nodos_ast_grafo` y `relaciones_ast_grafo`.
2. Exponer deltas empíricos reales (`Δ Recall@3`, `Δ MRR`) de `HYB2[P1>P2]` frente al mejor motor individual en el inspector de embeddings.
3. Unificar paginación/límite explícito en herramientas MCP de exploración de proyectos.

## 9. Pruebas y verificación

- Esquema de `datos/proyecto_grafo.db` verificado directamente en Windows con `.\runtime\python\python.exe`: tablas `proyectos`, `documentos_proyecto`, `embeddings_cache`, `nodos_ast_grafo`, `relaciones_ast_grafo`.
- Integridad de `indice_hibrido.py` y `mcp/` cubierta por la batería estática `herramientas/verificar_todo.py --skip-tests` (`8/8 OK`).

## 10. Historial de cambios

| Versión | Fecha | Cambio | Autor |
| :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-29 | Estudio inicial `E4`, tabla de decisiones/descartes y plan acotado | Equipo GuarIdA |
