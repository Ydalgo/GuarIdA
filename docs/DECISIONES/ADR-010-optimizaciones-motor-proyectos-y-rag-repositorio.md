# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Optimizaciones Avanzadas de Inferencia, Subsistema de Proyectos y RAG de Repositorio Local
- **Identificador:** ADR-010
- **Versión:** 1.0 (ver errata en `ADR-011`)
- **Fecha de creación:** 2026-11-15
- **Última modificación:** 2026-12-02
- **Estado:** Implementado (revisado por ADR-011)
- **Ubicación en el proyecto:** `src/guarida_manager/projects/proyectos.py`, `engine/server.py`, `core.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Permitir conversaciones técnicas fundamentadas sobre repositorios y documentación local ("NotebookLM local 100 % offline") con citas exactas `[Fuente: archivo:líneas]`, optimizando el throughput de prefill en `llama-server` y evitando exponer la `api_key` en argumentos de proceso.

**Objetivo principal:**

Incorporar `GestorProyectos`, indexación dual (AST + chunks documentales), persistencia relacional en SQLite y ocultación de `api_key` por variables de entorno.

## 3. Análisis de alternativas y decisiones

**Decisiones adoptadas:**

1. **Flags en `LlamaServerConfig`:** `-tb`, `--ctx-shift`, `--cache-reuse N`, `--lookup-cache N`, `-md`/`--draft-max`, `--mlock`/`--no-mmap` bajo lista blanca `FLAGS_PERMITIDOS_EXTRA_ARGS`.
2. **Ocultación de `api_key`:** Token `secrets.token_urlsafe(32)` pasado vía `LLAMA_ARG_API_KEY` y `LLAMA_API_KEY`, nunca en línea de comandos visible.
3. **`GestorProyectos` (`proyectos.py`):** Escaneo recursivo excluyendo `.git`, `venv`, `node_modules`, `__pycache__`; indexación dual (`NodoAST` + `ChunkDocumento`) y búsqueda con citas de fuente.
4. **Tablas SQLite:** `proyectos`, `documentos_proyecto`, `sesiones_chat` y `mensajes_chat`.

## 4. Funcionamiento interno

Los archivos del proyecto se escanean, clasifican por extensión (`.py`, `.md`, `.txt`, `.json`, `.toml`), se indexan y se consultan durante el chat para inyectar fragmentos verificados con ruta y líneas.

## 5. Algoritmos y lógica de decisión

Indexación dual AST/Markdown y ranking híbrido (corregido en `ADR-011`).

## 6. Elección tecnológica

Python estándar (`sqlite3`, `secrets`, `ast`, `pathlib`).

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Ocultación de `api_key` fuera de `argv`. Nota: las restricciones de escaneo de secretos y enlaces simbólicos se endurecieron en `ADR-011`.

## 8. Integración y pruebas

107 tests unitarios iniciales en verde (`tests/test_proyectos.py`, `tests/test_engine.py`, `tests/test_chat.py`).

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-15 | ADR 0010 original | Subsistema de proyectos y RAG local | Base de NotebookLM offline |
| 1.1 | 2026-11-15 | Errata en ADR-011 | Auditoría de commit `c2217a9` | Correcciones críticas de RAG y seguridad |
| 1.2 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-009`, `ADR-011`, `ADR-012`
- **Módulos relacionados:** `docs/MODULOS/proyectos_rag_y_grafo_ast.md`, `docs/MODULOS/motor_inferencia_llama.md`
