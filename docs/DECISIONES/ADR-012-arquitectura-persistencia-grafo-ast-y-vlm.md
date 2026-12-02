# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Arquitectura de Persistencia Segregada, Grafo AST y Pipeline Multimodal/VLM
- **Identificador:** ADR-012
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-16
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `app/guarida_manager/core.py`, `projects/`, `security/`, `telemetry.py`, `mcp/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Concentrar configuración, telemetría en tiempo real, historial de chat y grafo AST en una sola base SQLite generaba contención de bloqueos (*database locks*). Además, se necesitaba memoria declarativa inmutable (`superseded`), expansión multihop de dependencias AST, sanitización de privacidad (`<private>` y modo RGPD estricto), ingesta de diagramas/imágenes mediante VLM local sin Tesseract y exposición opcional vía MCP (`stdio`).

**Objetivo principal:**

Segregar los almacenes de datos por patrón de acceso, modelar el grafo AST con relaciones recursivas, blindar privacidad RGPD e integrar VLM local en GGUF + servidor MCP.

## 3. Análisis de alternativas y decisiones

**Decisiones adoptadas:**

1. **Segregación de almacenes:**
   - `config.db`: configuración, hardware y modelos.
   - `telemetria_logs/`: JSONL rotativo por fecha + compresión zstd append-only.
   - `sesiones_chat.db` (WAL): historial + `hechos_proyecto` con estados `activo` y `superseded`.
   - `proyecto_grafo.db`: `nodos`, `relaciones` (`IMPORTA`, `HEREDA_DE`, `LLAMA_A`), `embeddings_cache` y consultas `WITH RECURSIVE`.
2. **RAG híbrido BM25Okapi + Coseno + Expansión Multihop:** Tras localizar nodos semilla, expande dependencias inmediatas en el grafo.
3. **Privacidad (`security/sanitizer.py`):** Delimitadores `<private>...</private>`, modo estándar y modo RGPD estricto con redacción irreversible y auditoría HMAC-SHA256.
4. **Ingesta Multimodal VLM:** Sustituye OCR plano por VLM GGUF (`Qwen2-VL-2B-Instruct` + `mmproj`) vía `llama.cpp`.
5. **Servidor MCP `stdio` (`mcp/server.py`):** Expone `guarida_listar_proyectos`, `guarida_buscar_contexto`, `guarida_expandir_grafo_ast`, `guarida_registrar_hecho`, `guarida_consultar_memoria`, `guarida_sanitizar_texto`.

## 4. Funcionamiento interno

Las seis fases definidas en el ADR (segregación, memoria `superseded`, grafo recursivo, sanitizer RGPD, router VLM y MCP `stdio`) fueron implementadas e integradas en `chat.py` (`/remember`, `/recall`, `/rgpd`) y `projects/`.

## 5. Algoritmos y lógica de decisión

- Recorrido recursivo SQLite (`WITH RECURSIVE`) sobre aristas AST + fusión híbrida BM25Okapi y coseno vectorial + redacción determinista HMAC-SHA256.

## 6. Elección tecnológica

SQLite en modo WAL, `zlib`/`zstd`, `hmac`, `hashlib`, `llama.cpp` con proyector `mmproj`, protocolo JSON-RPC MCP sobre `stdio`.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Aislamiento de bloques `<private>` y redacción irreversible de PII en modo RGPD.
- **Rendimiento:** Cero bloqueos SQLite entre telemetría, sesiones y grafo AST.

## 8. Integración y pruebas

Validado por `tests/test_cache.py`, `tests/test_chat.py` y `tests/test_proyectos.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-16 | ADR 0012 original | Segregación SQLite, grafo AST, RGPD, VLM y MCP | Escalabilidad y privacidad |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-011`, `ADR-015`
- **Módulos relacionados:** `docs/MODULOS/core_y_persistencia.md`, `docs/MODULOS/proyectos_rag_y_grafo_ast.md`, `docs/MODULOS/roles_y_seguridad_bunker.md`
- **Algoritmos relacionados:** `docs/ALGORITMOS/busqueda_hibrida_bm25_vectorial_y_reranking.md`
