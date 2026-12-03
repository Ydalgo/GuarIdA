# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Núcleo de Configuración y Persistencia SQLite Segregada
- **Identificador:** MOD-CORE-PERSISTENCIA
- **Versión:** 1.2
- **Fecha de creación:** 2026-11-01
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/cache.py`, `src/guarida_manager/downloader/config_store.py`, `src/guarida_manager/downloader/core.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Centralizar de forma transaccional y offline el inventario de hardware, modelos descargados, configuraciones óptimas calibradas, sesiones de chat, hechos declarativos y grafos AST sin depender de servidores de bases de datos externos ni sufrir bloqueos entre escrituras de telemetría e inferencia.

**¿Por qué es necesario?**

Sin persistencia relacional local, cada reinicio perdería calibraciones de `n_gpu_layers`, `tok_s_medido`, estados de descarga y memoria de proyectos.

**¿Qué ocurriría si no existiese?**

Recalibración constante de modelos en cada arranque, pérdida de historial y corrupción por condiciones de carrera en archivos JSON planos.

**Objetivo principal:**

Proveer una capa SQLite segregada por patrón de acceso (`datos/config.db`, `datos/sesiones_chat.db`, `datos/proyecto_grafo.db`) con migraciones idempotentes.

## 3. Análisis de alternativas y decisiones

- **Alternativas consideradas:** Archivos JSON monolíticos, PostgreSQL/DuckDB externo, SQLite único para todo.
- **Solución elegida:** SQLite embebido segregado en tres bases (`config.db`, `sesiones_chat.db` en WAL, `proyecto_grafo.db`) + `telemetria_logs/` append-only (`ADR-012`).
- **Consecuencias:** Cero servicios externos, cero bloqueos por telemetría y respaldo transaccional portable.

## 4. Funcionamiento interno

**Descripción general:**

`cache.py` inicializa y migra esquemas idempotentes, gestiona `config.db` (`hardware_snapshot`, `modelos`, `configuraciones_optimas`, `capacidades_binario`, `bench_sesiones`, `bench_configs`, `bench_ejecuciones`, `estado_sistema`), `sesiones_chat.db` (`sesiones_chat`, `mensajes_chat`, `hechos_proyecto`) y delega en `proyecto_grafo.db` los nodos y embeddings.

**Flujo de ejecución:**

1. Apertura de conexión con modo WAL cuando aplica.
2. Creación/migración segura de tablas e índices.
3. Consultas parametrizadas indexadas por `(modelo_id, hash_hardware)`.
4. Promoción de mejores configuraciones y archivado lógico (`archivado_sin_archivo`) si se elimina un GGUF.

**Entradas / Salidas:** Diccionarios/dataclasses tipados de hardware, modelos, benchmarks y sesiones -> registros SQLite persistidos en `datos/*.db`.

## 5. Algoritmos y lógica de decisión

- Indexación determinista por `hash_hardware` SHA-256 (`CPU + RAM + GPU`) para invalidar configuraciones si cambia la máquina.
- Promoción automática del mejor benchmark al archivar o limpiar modelos.
- Nota: Los algoritmos numéricos de scoring y validación GGUF residen en `tuning/` y `downloader/models.py`.

## 6. Elección tecnológica

- **Lenguaje:** Python 3 (`sqlite3` de biblioteca estándar, `json`, `zlib`).
- **Motivo:** Cero dependencias externas y compatibilidad total en Windows embebido y Linux.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Consultas SQL parametrizadas; bases `datos/*.db` excluidas de Git en `.gitignore`.
- **Rendimiento:** Segregación por carga de trabajo y WAL en sesiones de chat para lectura/escritura concurrente.

## 8. Integración y pruebas

Consumido por `web/server.py`, `engine/server.py`, `tuning/`, `downloader/models.py` y `proyectos.py`. Validado en `tests/test_cache.py` y `tests/test_core.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-01 | Esquema SQLite inicial | Persistencia local (ADR-001/005) | Cero pérdida de afinamientos |
| 1.1 | 2026-11-16 | Segregación en 3 DBs + WAL | Evitar locks (ADR-012) | Concurrencia fluida |
| 1.2 | 2026-12-02 | Reset limpio de modelos dañados en arranque | Mantenimiento automático (ADR-018) | Coherencia disco-BD |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-001`, `ADR-003`, `ADR-005`, `ADR-012`, `ADR-018`
- **Tests relacionados:** `tests/test_cache.py`
