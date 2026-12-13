# FICHA DE MODULO — Motor MSDA (`src/guarida_manager/msda/`)

## 1. Identificacion del componente

- **Nombre:** Motor de Sincronizacion, Dependencias y Automatizacion (`MSDA`)
- **Identificador:** `MOD-MSDA`
- **Version:** 1.3 (`MSDA-1..MSDA-4`)
- **Fecha de creacion:** 2026-12-13
- **Ultima modificacion:** 2026-12-13
- **Estado:** Implementado y Verificado (`MSDA-1..MSDA-4`)
- **Ubicacion en el proyecto:** `src/guarida_manager/msda/` (`__init__.py`, `engine.py`, `catalogos.py`, `templates.py`, `dependencies.py`, `sync.py`, `seed.py`, `integration.py`) y `src/guarida_manager/web/routes/msda.py`
- **Responsable:** Equipo de Arquitectura GuarIdA

## 2. Problema y necesidad

Centraliza en **SQLite + Plantillas** los catalogos, reglas, plantillas de prompts y dependencias que antes residian en diccionarios estaticos de Python, evitando editar codigo en cada alta de modelo, rol, especialidad o regla y garantizando sincronizacion coherente entre subsistemas.

## 3. Analisis de alternativas y decisiones

Ver [`ADR-034`](../DECISIONES/ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md): se eligio SQLite WAL + motor de plantillas propio anti-SSTI + resolvedor DAG + bus pub/sub conectado a `WorkerQueueStore`.

## 4. Funcionamiento interno

- **`MotorMSDA` (`engine.py`):** Gestiona `msda.db` (`msda_catalogos`, `msda_plantillas`, `msda_nodos_dep`, `msda_aristas_dep`, `msda_reglas_auto`, `msda_eventos_sync`, `msda_seed_meta`), verifica SHA-256 al leer catalogos y coordina los subcomponentes.
- **`MotorPlantillasMSDA` (`templates.py`):** Valida identificadores `{{var}}` simples, tipos (`str`, `int`, `float`, `bool`) y variables requeridas sin usar `eval`/`exec`.
- **`DependenciasMSDA` (`dependencies.py`):** Grafo DAG con deteccion de ciclos (`CicloDependenciasError`), ordenacion topologica y evaluacion contra RAM disponible, disponibilidad y SHA-256.
- **`SincronizadorMSDA` y `AutomatizadorMSDA` (`sync.py`):** Bus pub/sub por patrones (`fnmatch`) con `etag` por dominio y despacho de reglas hacia manejadores locales o `WorkerQueueStore.encolar_tarea(...)` con `idempotency_key`.
- **`PuenteIntegracionMSDA` (`integration.py`) y `/api/msda/*` (`web/routes/msda.py`):** Conectan eventos (`bunker.abierto`, `modelo.activado`, `proyecto.documento_agregado`) con `WorkerQueueStore`, `opencode_integrator.py` y metadatos dinamicos de las 10 fases UI (`ui_fases`, `ui_panel_fase`).
- **`MotorMSDA.lote()`:** Transacciones agrupadas por bloque para *seeding* rapido (`~1.6s` en toda la suite).

## 5. Algoritmos y logica de decision

- **Deteccion de ciclos y orden topologico (`DAG-MSDA`):** DFS de 3 estados en $O(V + E)$ antes de persistir aristas y al resolver el orden de activacion de dependencias.
- **Integridad canonica:** SHA-256 sobre JSON canonico (`sort_keys=True`) para catalogos y texto+esquema para plantillas.

## 6. Eleccion tecnologica

Python 3.12, `sqlite3` (WAL con fallback a journal por defecto si hay restriccion), `hashlib`, `re`, `fnmatch` y `WorkerQueueStore` (`worker/queue_store.py`).

## 7. Seguridad, rendimiento y mantenimiento

- **Anti-SSTI:** Cualquier expresion dentro de `{{...}}` fuera de `^[a-zA-Z_][a-zA-Z0-9_]*$` lanza `PlantillaError`.
- **Integridad:** Manipulaciones directas en `msda_catalogos` sin recalcular SHA-256 lanzan `ValueError`.
- **Idempotencia:** Seeds controlados por `(bloque_id, version_seed, sha256_seed)` y tareas Worker por `idempotency_key`.

## 8. Integracion y pruebas

- **Suite verificada:** [`tests/test_msda.py`](../../tests/test_msda.py) — **`10/10 OK`** (`3.449s`) y [`tests/test_web.py`](../../tests/test_web.py) — **`30/30 OK`** (`93.529s`).

## 9. Historial de cambios y evolucion

| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Implementacion inicial de `MSDA-1` | Base dinamica BD + Plantillas + DAG + Sync | 7 tests en verde |
| 1.1 | 2026-12-13 | Implementacion de `MSDA-2` (`catalogos.py`, seeds bloques 1–4 y `lote()`) | Dinamizacion de modelos, manifiestos, CAM y tuning/GT | `8/8 OK` en `1.626s` |
| 1.2 | 2026-12-13 | Implementacion de `MSDA-3` (seeds y APIs bloques 5–7) | Dinamizacion de RAG especialidades, clinica y politicas/flujos | `9/9 OK` en `2.356s` |
| 1.3 | 2026-12-13 | Implementacion de `MSDA-4` (`integration.py`, `web/routes/msda.py`, bloque 8 y reglas) | Cierre de Bloque D | `10/10 OK` + `test_web` `30/30 OK` |

## 10. Referencias y trazabilidad

- **ADR:** [`ADR-034`](../DECISIONES/ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md)
- **Idea:** [`IDEA-096`](..\IDEAS\IMPLEMENTADAS\IDEA-096-dinamizacion-bd-plantillas-y-motor-msda.md)
- **Tests:** [`tests/test_msda.py`](../../tests/test_msda.py)
