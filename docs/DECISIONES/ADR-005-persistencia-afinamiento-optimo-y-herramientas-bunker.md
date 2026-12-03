# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Persistencia de Perfiles de Afinamiento Óptimo y Ecosistema de Herramientas Portables
- **Identificador:** ADR-005
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-05
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/core.py`, `src/guarida_manager/downloader/binaries.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Calibrar `n_gpu_layers`, `ctx_size`, `batch_size` y cuantización de KV requiere tiempo y cómputo; borrar un `.gguf` para liberar disco no debe destruir esa configuración óptima. Además, un agente local necesita `git` (worktrees aislados) y `ripgrep` (`rg`) portables dentro del búnker sin depender de instalaciones previas del anfitrión.

**Objetivo principal:**

Persistir perfiles óptimos indexados por `(modelo_id, hash_hardware)` en `configuraciones_optimas` y aprovisionar herramientas portables (`llama-server`, `git`, `ripgrep`) en el búnker.

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Guardar configuración en archivos `.json` junto al `.gguf`:** Se pierde al borrar el modelo del disco.
2. **Asumir `git` y `rg` instalados globalmente en el PATH:** Falla en sistemas Windows limpios o búnkeres portables.
3. **Tabla SQLite `configuraciones_optimas` + `GestorHerramientasBunker` (Elegida):**
   - Tabla indexada por `(modelo_id, hash_hardware)` con `n_gpu_layers`, `ctx_size`, `batch_size`, `kv_cache_tipo`, `tok_s_medido`, `gtt_pico_mb` y motivo/nota.
   - Promoción automática del mejor benchmark al ejecutar `archivar_modelo_sin_archivo()`.
   - Descarga portable de `llama-server`, `MinGit` y `ripgrep` durante la ventana de aprovisionamiento.

## 4. Funcionamiento interno

Al archivar un modelo, se promueve su mejor configuración a `configuraciones_optimas`. Si en el futuro el usuario vuelve a descargar el mismo modelo en el mismo hardware, se aplican directamente sus parámetros óptimos. Paralelamente, `GestorHerramientasBunker` verifica y aprovisiona ejecutables portables.

## 5. Algoritmos y lógica de decisión

Promoción del mejor benchmark histórico por `score` / `tok_s_medido` asociado al par `(modelo_id, hash_hardware)`.

## 6. Elección tecnológica

SQLite (`sqlite3`) y gestión de archivos/ZIP/tarballs portables en Python estándar.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Checksums verificados de binarios y aislamiento en carpeta local de herramientas.
- **Rendimiento:** Cero recalibración redundante al re-descargar modelos ya evaluados.

## 8. Integración y pruebas

Validado en `tests/test_core.py` y `tests/test_downloader.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-05 | ADR 0005 original | Memoria permanente de afinamiento y herramientas búnker | Reproducibilidad y portabilidad |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-001`, `ADR-003`, `ADR-006`, `ADR-007`
- **Módulos relacionados:** `docs/MODULOS/core_y_persistencia.md`, `docs/MODULOS/aprovisionamiento_y_modelos.md`
