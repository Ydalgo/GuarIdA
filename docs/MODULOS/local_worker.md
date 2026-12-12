# Ficha Tecnica de Modulo: GuarIdA Local Worker (Etapa 1)

## 1. Identificacion del componente

- **Nombre:** GuarIdA Local Worker — Nucleo Operativo Determinista
- **Identificador:** `MOD-LOCAL-WORKER`
- **Version:** `1.0.0` (Etapa 1)
- **Fecha de creacion:** `2026-12-12`
- **Ultima modificacion:** `2026-12-12`
- **Estado:** Implementado (Etapa 1 de 5)
- **Ubicacion en el proyecto:** `src/guarida_manager/worker/` (`queue_store.py`, `orchestrator.py`, `service.py`, `capabilities/selector_pruebas.py`), `src/guarida_manager/web/routes/worker.py`, `src/guarida_manager/security/authorization.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/cli.py`, `tests/test_worker_etapa1.py`.
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**Que problema queremos resolver?**
Los agentes locales y externos consumen tokens y tiempo en tareas repetitivas y deterministas (validar documentacion, inspeccionar cambios Git, seleccionar suites `unittest` por archivos modificados, ejecutar pruebas en sandbox) sin persistencia ni cola priorizada.

**Por que es necesario?**
Centralizar la ejecucion determinista en SQLite (`datos/worker.db`) permite reutilizar resultados, sobrevivir a reinicios, priorizar tareas reactivas frente a proactivas y servir por igual a Web, MCP y CLI sin cargar ningun LLM.

**Objetivo principal:**
Proveer un nucleo operativo persistente, idempotente, cancelable y verificable para tareas deterministas bajo `SandboxEjecucion`.

## 3. Analisis de alternativas y decisiones

- **Soluciones consideradas:** (a) servicio paralelo en FastAPI + Redis; (b) integracion directa dentro de `src/guarida_manager/worker/` con SQLite WAL, `web/routes/worker.py`, `mcp/server.py` y `cli.py`.
- **Solucion elegida:** integracion nativa en `src/guarida_manager/worker/` reutilizando `SandboxEjecucion`, `OrquestadorMultiAgente.validar_comando_test_seguro`, `TRAZADOR_AGENTES` y la frontera HTTP/RBAC existente (`security/authorization.py`).
- **Justificacion:** evita duplicar servidores sin defensas `AUD-04..08`, mantiene portabilidad offline-first sin dependencias externas y cumple `AGENTS.md`.

## 4. Funcionamiento interno

1. **Cola persistente (`WorkerQueueStore`):** gestiona `worker_tasks`, `worker_capabilities`, `worker_execution_cache` y `worker_events` en `datos/worker.db`. Garantiza idempotencia por `idempotency_key`, ordenacion `reactive` antes que `proactive`, cancelacion y recuperacion automatica de tareas `running` tras reinicio.
2. **Selector de pruebas (`SelectorPruebas`):** mapea rutas modificadas a categorias (`DOCS`, `CHANGES`, `QUICK`, `CODE`, `SECURITY`, `INTEGRATION`, `TUNING`, `WEB`, `RESEARCH`, `REGRESSION`) y patrones `unittest`.
3. **Orquestador (`OrquestadorWorker`):** ejecuta `validate_documentation`, `check_git_changes`, `select_tests`, `run_selective_tests` (via `SandboxEjecucion` sin red) y `project_context`; escala limpiamente (`status='escalated'`) las tareas no deterministas sin cargar LLM.
4. **Fachada (`WorkerService`):** expone la API unificada para `/api/worker/*`, herramientas MCP `guarida_worker_*` y `guarida worker`.

## 5. Algoritmos y reglas aplicadas

- **Priorizacion dual:** `ORDER BY CASE WHEN queue_type = 'reactive' THEN 0 ELSE 1 END ASC, priority DESC, created_at ASC`.
- **Validacion documental:** verifica nombres ASCII bajo `docs/` y resolucion de enlaces Markdown relativos locales.
- **Lista blanca de pruebas:** valida todo comando `unittest` con `OrquestadorMultiAgente.validar_comando_test_seguro`.

## 6. Tecnologia utilizada

Python 3.12 stdlib (`sqlite3`, `threading`, `contextlib`, `argparse`, `re`, `hashlib`), `SandboxEjecucion` + `ejecutar_con_limites` y `TRAZADOR_AGENTES`.

## 7. Seguridad y riesgos

- Sin auto-escalado de privilegios: `POST /api/worker/tasks` y `POST /api/worker/tasks/{id}/cancel` exigen `ROL_OPERADOR`; cualquier otra mutacion `POST /api/worker/*` (como cambios de estado de capacidades) exige `ROL_ADMIN` (*deny-by-default*).
- Ejecucion de pruebas y Git en `SandboxEjecucion` con `permitir_red=False`.
- Cierre determinista de conexiones SQLite en `WorkerQueueStore._sesion()` para evitar bloqueos de fichero en Windows.

## 8. Observabilidad y metricas

- Trazas registradas en `TRAZADOR_AGENTES` (`iniciar_traza`, `registrar_span`, `cerrar_traza`).
- `GET /api/worker/metrics` y `guarida worker metrics` reportan total de tareas, reparto por estado/modo/cola, capacidades activas y porcentaje de ahorro determinista/cacheado.

## 9. Pruebas y verificacion

- Suite dedicada [`tests/test_worker_etapa1.py`](../../tests/test_worker_etapa1.py): **`6/6 OK`** (persistencia, idempotencia, prioridad, reanudacion tras reinicio, selector de pruebas, validacion docs, escalado sin LLM, sandbox sin red, rutas HTTP/RBAC, MCP y CLI).
- Regresion asociada: `test_services_and_cli.py` (**`4/4 OK`**) y `test_security_critical.py` (**`17/17 OK`**).

## 10. Evolucion y roadmap

- **Etapa 1 (Completada):** Nucleo Operativo Determinista.
- **Siguientes etapas:** Etapa 2 (Perfiles SLM sobre `CoordinadorCPU` / `MotorInferencia`), Etapa 3 (Registry/Builder/Evaluator y autoridad delegada), Etapa 4 (`ExecutionCache` y proactividad con `VigilanteArchivosProyecto`) y Etapa 5 (Ecosistema multi-agente y `BCA-Worker`). Ver [`LOCAL_WORKER_ROADMAP.md`](../LOCAL_WORKER/LOCAL_WORKER_ROADMAP.md).
