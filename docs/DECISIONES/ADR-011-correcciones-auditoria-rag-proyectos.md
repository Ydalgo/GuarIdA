# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Correcciones de Auditoría del RAG de Proyectos (Fase 3)
- **Identificador:** ADR-011
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-15
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `app/guarida_manager/projects/proyectos.py`, `engine/server.py`, `downloader/binaries.py`, `chat.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

La auditoría del commit `c2217a9` (`ADR-010`) reveló 10 defectos funcionales y de seguridad: llamadas a métodos inexistentes silenciadas por `except`, embeddings pedidos al servidor generativo, ausencia de caché persistente de vectores, flags no validados contra `--help`, escaneo sin bloqueo de secretos/symlinks, checksums desalineados de release `b12017`, chunking por líneas en lugar de presupuesto de tokens, RRF falso y acumulación de contexto RAG en el historial.

**Objetivo principal:**

Corregir de raíz cada defecto auditado con pruebas de regresión específicas.

## 3. Análisis de alternativas y decisiones

**Correcciones aplicadas:**

1. Uso real de `ClienteLlamaOffline.calcular_embedding` sin silenciar excepciones.
2. `iniciar_servidor_embeddings` dedicado (`llama-server --embedding` en CPU cooperativa, puerto libre, parada en `finally` y fallback léxico explícito).
3. Tabla `embeddings_cache` (`BLOB float32`, clave SHA-256 de `modelo + texto`) para reindexación incremental.
4. `LlamaServerConfig.aplicar_optimizaciones_seguras()` condicionado a la salida real de `llama-server --help`.
5. Bloqueo de secretos (`.env*`, `*.pem`, `*.key`, `id_rsa*`, `credentials*`, `*.db`, `*.gguf`), symlinks, rutas externas y archivos > 1 MB.
6. Checksums oficiales verificados vía API de GitHub (`win-cpu-x64` en lugar del inexistente `win-avx2`).
7. Chunking por presupuesto de tokens (`~256`) respetando Markdown y definiciones de código no Python (`.js`, `.ts`, `.go`, `.rs`, `.java`, `.c`, `.cpp`).
8. **RRF real:** `1 / (60 + rango_denso) + 1 / (60 + rango_lexico)` sobre lista unificada.
9. Limpieza del historial: el contexto RAG solo se inyecta en el turno actual sin inflar turnos posteriores.
10. Corrección de `evaluar_modelo` -> `evaluar_modelo_completo` en `ComparadorModelosHardware`.

## 4. Funcionamiento interno

Cada turno consulta la caché persistente `embeddings_cache`, vectoriza solo deltas nuevos, aplica RRF unificado e inyecta el contexto exclusivamente en el prompt saliente sin guardarlo dentro del historial limpio.

## 5. Algoritmos y lógica de decisión

Fórmula RRF unificada $Score(d) = \frac{1}{60 + r_{denso}(d)} + \frac{1}{60 + r_{lexico}(d)}$ con degradación controlada a ranking léxico si no hay servidor de embeddings.

## 6. Elección tecnológica

Python estándar (`struct` para `float32`, `sqlite3`, `hashlib`, `pathlib`).

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Prevención de indexación de credenciales, symlinks fuera de proyecto y archivos binarios grandes.
- **Limitación conocida en su momento:** Ranking léxico por identificadores (mejorado después con BM25Okapi en `ADR-012`).

## 8. Integración y pruebas

Validado en `tests/test_proyectos.py` y `tests/test_engine.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-15 | ADR 0011 original | Auditoría de `ADR-010` | Fiabilidad y seguridad RAG |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-010`, `ADR-012`, `ADR-015`
- **Módulos relacionados:** `docs/MODULOS/proyectos_rag_y_grafo_ast.md`
- **Algoritmos relacionados:** `docs/ALGORITMOS/busqueda_hibrida_bm25_vectorial_y_reranking.md`
