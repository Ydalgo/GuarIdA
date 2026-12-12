# Componentes e Interfaces: GuarIdA Local Worker

> **Estado:** Especificacion de componentes e interfaces v1.0
> **Fecha:** 2026-12-10
> **Referencia base:** [`LOCAL_WORKER_ARCHITECTURE.md`](LOCAL_WORKER_ARCHITECTURE.md)

---

## 1. Mapeo de los 8 Subsistemas en GuarIdA

| Subsistema | Modulo en `src/guarida_manager/` | Tipo | Responsabilidad Principal |
| :--- | :--- | :--- | :--- |
| **01. Orquestador** | `worker/orchestrator.py` + `coordinador_cpu.py` + `orquestador_agentes.py` (`GrafoPlanDAG`) | Ampliacion / Nuevo | Recibir solicitudes, consultar `ExecutionCache` y catalogo de capacidades, decidir ruta (`determinista` -> `SLM` -> `escalado`), controlar timeouts y consolidar evidencias. |
| **02. Motor SLM** | `worker/slm_profiles.py` + `engine/base.py` (`MotorInferencia`) + `calibracion/` (`CAM`) + `arnes_modelo.py` | Reutilizado + Perfiles | Ejecutar perfiles (`clasificador`, `extractor`, `coder_ligero`, `resumidor`, `tool_caller`, `evaluador`) sobre un mismo modelo GGUF/OpenVINO bajo demanda (`Q4/Q5` CPU). |
| **03. Motor de Tareas** | `execution/sandbox.py` + `execution/process_manager.py` + `worker/capabilities/selector_pruebas.py` + `servicios/sandbox.py` (`SIL`) | Reutilizado + Selector | Ejecutar scripts Python/PowerShell/Git aislados, validadores deterministas y pruebas selectivas por archivos modificados. |
| **04. Gestor de Capacidades** | `worker/capabilities/registry.py`, `builder.py` | Nuevo | Descubrir, disenar, construir, versionar y mantener el ciclo de vida de capacidades (`DISCOVERED`..`REVOKED`). |
| **05. Memoria Operativa** | `cache.py` + `proyectos.py` + `arbol_nodos.py` + `worker/execution_cache.py` | Reutilizado + Cache | Reutilizar `config.db`, `sesiones_chat.db` y `proyecto_grafo.db`; anadir `ExecutionCache` (`K = H(entradas + config + version)`) y paquete contextual incremental. |
| **06. Observabilidad** | `telemetry.py` (`MonitorTelemetriaHardware`, `TRAZADOR_AGENTES`) + `logger.py` + `services/errors.py` | Reutilizado | Medir tiempo, RAM/CPU/VRAM, tasa determinista vs SLM, escalados, fallos y ahorro estimado frente al agente principal. |
| **07. Eventos y Colas** | `worker/events.py` + `worker/queue_store.py` + `vigilante_archivos.py` | Nuevo + Reutilizado | Cola dual persistente en `datos/worker.db` (reactiva prioritaria y proactiva en segundo plano) alimentada por `VigilanteArchivosProyecto`, Git y resultados de tests. |
| **08. Evaluador** | `worker/capabilities/evaluator.py` + `evaluacion/` (`BCA`, `project_runner.py`) | Nuevo + Reutilizado | Separar `Constructor` / `Verificador` / `Autorizador`. Validacion determinista (sintaxis, analisis estatico, pruebas unitarias, entradas invalidas, regresion) antes de cualquier promocion. |

---

## 2. Subsistema 01 y 02: Enrutamiento Hibrido y Perfiles SLM

### 2.1. Flujo de Decision del Orquestador (`worker/orchestrator.py`)

```mermaid
flowchart TD
    REQ["Solicitud de Tarea"] --> CACHE{"Hit en ExecutionCache?\nK = H(entradas + config + version)"}
    CACHE -- Si --> RET_C["Devolver resultado cacheado + evidencia"]
    CACHE -- No --> CAT{"Capacidad determinista\nACTIVE disponible?"}
    CAT -- Si --> EXEC_D["Ejecutar en SandboxEjecucion (Dominio A/B)"]
    CAT -- No --> SLM["Analizar con SLM (CoordinadorCPU / MotorInferencia)\nPerfil: clasificador / tool_caller"]
    SLM --> CONF{"Confianza >= umbral\ny politica permite?"}
    CONF -- Si --> EXEC_H["Ejecutar capacidad / script validado + verificar"]
    CONF -- No --> ESC["Escalar al agente principal\ncon paquete contextual incremental"]
```

Criterios deterministas previos a invocar el SLM:
- **Disponibilidad de recursos:** lectura directa de `MonitorTelemetriaHardware` (RAM libre, temperatura critica). Si la RAM libre es insuficiente, se evita cargar un SLM y se prioriza ejecucion determinista o escalado.
- **Urgencia y cola:** las tareas de la cola reactiva nunca esperan detras de tareas de mantenimiento proactivo.
- **Fiabilidad historica:** si una capacidad acumula fallos recientes en `worker.db`, se degrada a `DISABLED` y se escala o repara antes de volver a usarla.

### 2.2. Perfiles SLM sobre `MotorInferencia` (`worker/slm_profiles.py`)

No se cargan 6 modelos simultaneamente. Se reutiliza `MotorInferencia` (`engine/base.py`) y `GestorPerfilesCAM` (`calibracion/`) con carga bajo demanda y descarga por inactividad:

| Perfil | Funcion | Temperatura CAM / Formato |
| :--- | :--- | :--- |
| `clasificador` | Categorizar tipo de tarea, dominio y urgencia | Baja (`0.1`), JSON estricto via `arnes_modelo.py` |
| `extractor` | Extraer entidades, rutas, simbolos o errores de logs | Baja (`0.1`), JSON estricto |
| `coder_ligero` | Generar o ajustar scripts auxiliares pequenos en `BUILDING` | `0.2`, validado por `ast.parse` y sandbox |
| `resumidor` | Compactar salidas largas de tests o logs para el agente | `0.2 - 0.3` |
| `tool_caller` | Elegir capacidad `ACTIVE` adecuada cuando no hubo match exacto | `0.1`, lista cerrada del catalogo |
| `evaluador` | Proponer casos de prueba adicionales (nunca sustituye al verificador determinista) | `0.1` |

---

## 3. Subsistema 03 y 08: Motor de Tareas, Selector de Pruebas y Evaluador

### 3.1. Seleccion Selectiva de Pruebas (`selector_pruebas.py`)

Cuando `VigilanteArchivosProyecto` o un evento `GIT_COMMIT` notifica archivos modificados, el Worker evita lanzar toda la suite indiscriminadamente:

| Cambio Detectado | Categorias Activadas | Ejecucion Real en GuarIdA |
| :--- | :--- | :--- |
| `docs/**/*.md` | `DOCS`, `CHANGES` | Comprobacion de nombres ASCII, enlaces relativos, indices `README.md` |
| `src/guarida_manager/security/*`, `servicios/autoridad.py`, `acciones_so.py` | `CODE`, `SECURITY`, `INTEGRATION`, `REGRESSION` | `tests/security/`, `test_security_critical.py`, `test_acciones_so.py`, `test_servicios_bca_s.py` |
| `src/guarida_manager/web/*` | `CODE`, `INTEGRATION`, `WEB` | `test_web.py`, `test_services_and_cli.py` |
| `src/guarida_manager/tuning/*`, `calibracion/*` | `CODE`, `QUICK`, `TUNING` | `test_tuning.py`, `test_cam.py` |
| Cambio general en `src/` | `QUICK`, `CHANGES`, `CODE` | Subconjunto de `unittest` asociado al modulo afectado |

### 3.2. Evaluador Separado (`evaluator.py`)

Separa estrictamente tres roles:
1. **Constructor (`builder.py`):** genera el descriptor y codigo de la capacidad en `datos/capacidades/experimental/`.
2. **Verificador (`evaluator.py`):** ejecuta sin LLM: (a) parseo sintactico (`ast.parse`), (b) comprobacion de importaciones/dependencias permitidas, (c) analisis estatico (bloqueo de `shell=True`, rutas prohibidas, red no autorizada), (d) pruebas unitarias y entradas invalidas dentro de `SandboxEjecucion`, y (e) comparacion con version previa si existe.
3. **Autorizador (`GestorCentralizadoAutoridad`):** evalua si la promocion a `APPROVED` / `ACTIVE` cumple una politica de delegacion vigente o requiere aprobacion humana.

---

## 4. Subsistema 05 y 07: Esquema `datos/worker.db`, Cache e Incremental Context

### 4.1. Tablas en `datos/worker.db` (SQLite)

- `worker_tasks`: `task_id`, `request_id`, `idempotency_key`, `queue_type` (`reactive` | `proactive`), `priority`, `requester_agent`, `project_id`, `task_type`, `status` (`queued` | `running` | `completed` | `failed` | `escalated` | `cancelled`), `execution_mode` (`cached` | `deterministic` | `slm` | `escalated`), `capability_id`, `payload_json`, `result_json`, `created_at`, `updated_at`, `expires_at`.
- `worker_capabilities`: `capability_id`, `version`, `state` (`DISCOVERED`..`REVOKED`), `risk_domain` (`A` | `B` | `C` | `D`), `sha256`, `entrypoint`, `policy_scope`, `success_count`, `failure_count`, `avg_duration_ms`, `updated_at`.
- `worker_execution_cache`: `cache_key` (`K = H(inputs + config + validator_version)`), `capability_id`, `result_json`, `evidence_json`, `created_at`, `ttl_seconds`.
- `worker_events`: `event_id`, `event_type` (`FILE_CREATED`, `FILE_MODIFIED`, `GIT_COMMIT`, `TEST_FAILED`, `AGENT_IDLE`, `CAPABILITY_FAILED`), `project_id`, `payload_json`, `processed`, `created_at`.

### 4.2. Paquete Contextual Incremental

En lugar de volcar toda la memoria al agente principal, el Worker prepara un paquete compacto y verificable reutilizando `proyecto_grafo.db` y `vigilante_archivos.py`:

```json
{
  "project": "GuarIdA",
  "git_state": "modified",
  "relevant_files": [
    "src/guarida_manager/servicios/autoridad.py",
    "src/guarida_manager/execution/sandbox.py"
  ],
  "relevant_capabilities": [
    "validate_documentation",
    "run_selective_tests"
  ],
  "known_issues": [],
  "recommended_checks": ["QUICK", "CODE", "SECURITY", "REGRESSION"],
  "context_version": 14
}
```

---

## 5. Interfaces Externas Unificadas (HTTP + MCP + CLI)

Todas delegan en `WorkerService` (`src/guarida_manager/worker/service.py`).

### 5.1. Endpoints HTTP (`src/guarida_manager/web/routes/worker.py`)

Expuestos sobre el servidor HTTP existente de GuarIdA (`web/server.py`, protegido por `security/`):

| Metodo y Ruta | Rol Minimo (`security/authorization.py`) | Funcion |
| :--- | :--- | :--- |
| `POST /api/worker/tasks` | `operador` | Enviar tarea al Local Worker (con `idempotency_key` opcional). |
| `GET /api/worker/tasks/{id}` | `solo_lectura` | Consultar estado, modo de ejecucion y resultado/evidencia. |
| `POST /api/worker/tasks/{id}/cancel` | `operador` | Cancelar tarea pendiente o en curso. |
| `GET /api/worker/capabilities` | `solo_lectura` | Listar capacidades del catalogo y su estado/metricas. |
| `POST /api/worker/capabilities/propose` | `operador` | Registrar una propuesta de capacidad (nace en `PROPOSED`, nunca `ACTIVE`). |
| `POST /api/worker/capabilities/{id}/state` | `admin` | Aprobar, deshabilitar o revocar manualmente una capacidad. |
| `GET /api/worker/context` | `solo_lectura` | Obtener paquete contextual incremental del proyecto activo. |
| `GET /api/worker/metrics` | `solo_lectura` | Metricas de economia de inteligencia (determinista vs SLM vs escalado). |
| `GET /api/worker/health` | `solo_lectura` | Salud del worker, colas y modelo CPU si esta cargado. |

### 5.2. Herramientas MCP (`src/guarida_manager/mcp/server.py`)

Conjunto acotado sobre `ServidorMCPGuarida` (`stdio` JSON-RPC 2.0):
- `guarida_worker_submit_task`
- `guarida_worker_get_task_status`
- `guarida_worker_get_task_result`
- `guarida_worker_list_capabilities`
- `guarida_worker_request_capability` (inicia flujo hasta `SANDBOXED`; nunca concede permisos)
- `guarida_worker_get_project_context`
- `guarida_worker_get_project_changes`
- `guarida_worker_get_diagnostics`

### 5.3. CLI (`src/guarida_manager/cli.py`)

- `guarida worker start [--daemon]` — Inicia el bucle de colas reactiva/proactiva sin necesidad de Web UI.
- `guarida worker status` — Estado de colas, tareas activas y ultimo chequeo de salud.
- `guarida worker submit --type <tipo> [--project <id>] [--input <json>]` — Encola una tarea y opcionalmente espera resultado.
- `guarida worker capabilities` — Lista capacidades con version, estado y tasa de exito.
- `guarida worker metrics` — Muestra ahorro estimado (tareas deterministas vs SLM vs escaladas).
