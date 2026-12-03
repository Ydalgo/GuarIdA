# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Proyectos Locales, Grafo AST Persistente, RAG Híbrido y Servidor MCP
- **Identificador:** MOD-PROYECTOS-RAG
- **Versión:** 1.2
- **Fecha de creación:** 2026-11-08
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/proyectos.py`, `arbol_nodos.py`, `indice_hibrido.py`, `reranker_routing.py`, `mcp/server.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Permitir consultas fundamentadas sobre repositorios locales heterogéneos (Python, JS/TS/Go/Rust/C++, Markdown, diagramas VLM) con citas exactas de fuente, mínimo consumo de tokens y sin depender de bases vectoriales externas ni APIs en la nube.

**Objetivo principal:**

Unificar gestión de proyectos, árbol/grafo AST (`MODULO`, `CLASE`, `FUNCION`, `METODO`, relaciones `IMPORTA`, `HEREDA_DE`, `LLAMA_A`), compresión BPE, búsqueda híbrida BM25 + coseno + reranking, ingesta VLM y servidor MCP `stdio`.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** LangChain/LlamaIndex + Chroma/Qdrant externos + OCR Tesseract.
- **Solución elegida:** Stack propio ligero 100 % offline en Python estándar + `proyecto_grafo.db` SQLite (`WITH RECURSIVE` y `embeddings_cache`) + VLM GGUF con `mmproj` (`ADR-009`, `ADR-010`, `ADR-011`, `ADR-012`, `ADR-015`).

## 4. Funcionamiento interno

1. `GestorProyectos` escanea el directorio omitiendo secretos (`.env*`, `*.pem`, `*.key`, `id_rsa*`, `*.db`, `*.gguf`), symlinks externos y archivos > 1 MB.
2. Archivos Python pasan por `arbol_nodos.py` (`ArbolNodosCodigo` + `minificar_codigo_bpe`); otros lenguajes/Markdown se fragmentan por presupuesto (~256 tokens) respetando encabezados y definiciones; imágenes pasan por VLM GGUF.
3. Los vectores se cachean en `embeddings_cache` por SHA-256 `(modelo + texto)` para reindexación incremental.
4. `indice_hibrido.py` y `reranker_routing.py` ejecutan BM25 + coseno + expansión multihop AST devolviendo citas `[Fuente: archivo:líneas]`.
5. `mcp/server.py` expone 6 herramientas por `stdio` para IDEs externos.

## 5. Algoritmos y lógica de decisión

Ver `docs/ALGORITMOS/busqueda_hibrida_bm25_vectorial_y_reranking.md` y `docs/ALGORITMOS/destilador_memoria_y_compresion.md`.

## 6. Elección tecnológica

Python estándar (`ast`, `sqlite3`, `struct`, `hashlib`, `math`, `json`).

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Exclusión estricta de credenciales, bloqueo de symlinks fuera del proyecto y sanitización `<private>` antes de indexar.
- **Rendimiento:** Reindexación incremental por hash de archivo/texto y caché vectorial persistente.

## 8. Integración y pruebas

Integrado en Fase 6 web, `chat.py`, `menu_proyectos.py` y `mcp/server.py`. Cubierto por `tests/test_proyectos.py` y `tests/test_chat.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-08 | `arbol_nodos.py` y BPE | ADR-009 | -73,9% tokens en AST |
| 1.1 | 2026-11-15 | `proyectos.py` + auditoría RRF/seguridad | ADR-010/011 | RAG incremental seguro |
| 1.2 | 2026-11-16 | Grafo AST recursivo, VLM y MCP | ADR-012 | Multihop y multimodalidad |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-009`, `ADR-010`, `ADR-011`, `ADR-012`, `ADR-015`
- **Algoritmos relacionados:** `busqueda_hibrida_bm25_vectorial_y_reranking.md`
