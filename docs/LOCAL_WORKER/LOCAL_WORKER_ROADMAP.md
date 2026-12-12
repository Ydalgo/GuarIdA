# Roadmap de Implementacion y Pruebas: GuarIdA Local Worker

> **Estado:** Hoja de ruta incremental v1.0 (pre-implementacion)
> **Fecha:** 2026-12-10
> **Comando oficial de pruebas (Windows):** `.\runtime\python\python.exe -m unittest discover -s tests -p <patron> -v`

---

## 1. Estrategia de Entrega Incremental (5 Etapas)

No se implementan los 8 subsistemas de golpe. Cada etapa debe aportar valor medible y pasar su bateria de pruebas en `tests/` antes de avanzar.

```mermaid
flowchart LR
    E1["Etapa 1\nNucleo Operativo\nCola SQLite + Determinista + MCP/API/CLI"] --> E2["Etapa 2\nInteligencia Local\nCoordinadorCPU + Perfiles SLM + Escalado"]
    E2 --> E3["Etapa 3\nCapacidades Autonomas\nRegistry + Builder + Evaluator + Autoridad"]
    E3 --> E4["Etapa 4\nMemoria y Proactividad\nExecutionCache + VigilanteArchivos + Cola Proactiva"]
    E4 --> E5["Etapa 5\nEcosistema Multi-Agente\nAdaptadores + Multi-Proyecto + BCA-Worker"]
```

### Etapa 1 — Nucleo Operativo (Prioridad Maxima) — `COMPLETADA (2026-12-12)`
- **Objetivo:** demostrar ejecucion determinista persistente y reutilizable sin LLM.
- **Entregables en `src/guarida_manager/`:**
  - `worker/queue_store.py`: esquema SQLite `datos/worker.db` (`worker_tasks`, idempotencia, cancelacion y reanudacion tras reinicio).
  - `worker/orchestrator.py`: ejecutor determinista inicial conectado a `SandboxEjecucion` y `ejecutar_con_limites`.
  - `worker/capabilities/selector_pruebas.py`: mapeo de archivos modificados a suites `unittest` por categorias.
  - `worker/service.py` + `web/routes/worker.py` + herramientas basicas en `mcp/server.py` + `guarida worker` en `cli.py`.
- **Criterio de salida:** un agente externo o CLI puede enviar una tarea determinista (p. ej. validar docs o correr tests selectivos), recuperarla tras reiniciar el servicio y obtener evidencias sin invocar ningun modelo.

### Etapa 2 — Inteligencia Local (Economia de Inteligencia)
- **Objetivo:** anadir clasificacion, extraccion y resumen ligero cuando el flujo determinista no baste.
- **Entregables:**
  - `worker/slm_profiles.py`: perfiles `clasificador`, `extractor`, `resumidor`, `tool_caller` sobre `MotorInferencia` (`CoordinadorCPU` + `GestorPerfilesCAM` + `arnes_modelo.py`).
  - Politica de carga bajo demanda en CPU (`Q4/Q5`), consulta previa a `MonitorTelemetriaHardware` y descarga por inactividad.
  - Escalado estructurado al agente principal con paquete contextual incremental cuando la confianza sea insuficiente.
- **Criterio de salida:** el SLM clasifica solicitudes ambiguas con JSON valido y escala correctamente las no resolubles, manteniendo el consumo de RAM dentro de limites.

### Etapa 3 — Capacidades Autonomas y Autoridad Delegada
- **Objetivo:** permitir que el Worker proponga, construya y valide nuevas capacidades en aislamiento sin auto-concederse permisos.
- **Entregables:**
  - `worker/capabilities/registry.py` y `builder.py`: catalogo versionado con `sha256` y maquina de estados (`DISCOVERED`..`REVOKED`).
  - `worker/capabilities/evaluator.py`: verificador determinista separado (`ast.parse`, analisis estatico, tests en `SandboxEjecucion`, entradas invalidas, regresion).
  - Extension de `servicios/autoridad.py` (`GestorCentralizadoAutoridad`) para politicas de delegacion del Worker y bloqueo de auto-escalado.
- **Criterio de salida:** una capacidad generada se prueba en sandbox sin afectar al repo, falla cerrado si intenta acceder a rutas prohibidas o auto-aprobarse, y puede deshabilitarse/revertirse.

### Etapa 4 — Memoria Operativa, Cache y Proactividad
- **Objetivo:** evitar trabajo repetido y aprovechar tiempos inactivos (`AGENT_IDLE`).
- **Entregables:**
  - `worker/execution_cache.py`: cache `K = H(entradas + configuracion + version_validador)` en `worker.db`.
  - `worker/events.py`: conexion con `VigilanteArchivosProyecto` (`FILE_CREATED`, `FILE_MODIFIED`), eventos Git (`GIT_COMMIT`) y `TEST_FAILED`.
  - Activacion de la cola proactiva (baja prioridad, cedente inmediata ante tareas reactivas) y deteccion de tareas repetitivas para proponer automatizaciones.
- **Criterio de salida:** una segunda validacion sobre archivos sin cambios devuelve cache hit verificado; las tareas reactivas interrumpen o adelantan siempre a las proactivas.

### Etapa 5 — Ecosistema de Agentes y Evaluacion Comparativa
- **Objetivo:** consolidar interoperabilidad multi-agente y medir ahorro real.
- **Entregables:**
  - Adaptadores y aislamiento estricto de contexto por `(requester_agent, project_id)` para `Antigravity`, `Codex`, `OpenCode`, `Claude Code` y `DeepSeek Harness`.
  - Integracion con `servicios/sandbox.py` (`SIL`) para flujos no-codigo (agenda, correo, tareas) bajo aprobacion humana.
  - Extension de `evaluacion/` (`BCA-Worker`) para medir ahorro de tokens/tiempo y fiabilidad historica de capacidades.

---

## 2. Integracion con Pruebas Selectivas (NORMA + `unittest` + `BCA`)

El Local Worker implementa en `selector_pruebas.py` la seleccion por categorias para evitar ejecuciones completas innecesarias:

| Categoria | Disparo Automatico por Cambio | Suite / Verificacion en GuarIdA |
| :--- | :--- | :--- |
| `DOCS` | Cambios en `docs/**/*.md` o `README.md` | Enlaces relativos validos, nombres ASCII en `docs/`, indices `README.md` |
| `CHANGES` | Cualquier archivo modificado en Git | Diff limpio sin secretos (`_RE_SECRETOS_DIFF`), `git status` sin artefactos de `datos/` |
| `QUICK` | Cambios menores en un modulo de `src/` | Test unitario directo del modulo afectado (`test_<modulo>.py`) |
| `CODE` | Cambios en logica de `src/guarida_manager/` | `test_worker*.py`, `test_services_and_cli.py`, `test_orquestador_agentes.py` |
| `SECURITY` | Cambios en `security/`, `servicios/autoridad.py`, `execution/`, `acciones_so.py` | `tests/security/`, `test_security_critical.py`, `test_acciones_so.py`, `test_execution_sandbox.py` |
| `INTEGRATION` | Cambios en `web/routes/`, `mcp/server.py`, `cli.py`, `servicios/` | `test_web.py`, `test_servicios_bca_s.py`, `test_services_and_cli.py` |
| `RESEARCH` | Cambios en `busqueda_web.py`, `worker/research/` o contratos de investigacion | `RESEARCH-COVERAGE`, `EXTRACTION`, `ATTRIBUTION`, `BIAS`, `FACTCHECK`, `FRESHNESS`, `CONTRADICTIONS`, `DELIVERY`, `REPRODUCIBILITY` (ver [`RESEARCH_WORKER_ARCHITECTURE.md`](RESEARCH_WORKER_ARCHITECTURE.md)) |
| `REGRESSION` | Cambios transversales o promocion de capacidad `SANDBOXED -> ACTIVE` | Suite completa `.\runtime\python\python.exe -m unittest discover -s tests -p "test_*.py" -v` |

---

## 3. Criterios de Aceptacion (Primera Version Funcional)

Antes de considerar operativa la entrega inicial (Etapas 1–3), deben pasar pruebas automatizadas que demuestren:

1. **Delegacion y recuperacion:** un agente envia una tarea por HTTP/MCP/CLI y recupera su resultado normalizado con evidencias.
2. **Resolucion sin LLM:** una tarea determinista se resuelve con `execution_mode="deterministic"` sin cargar ningun modelo.
3. **Clasificacion SLM:** una solicitud ambigua es clasificada por el perfil `clasificador` de `CoordinadorCPU` / `MotorInferencia`.
4. **Escalado correcto:** una tarea fuera de capacidad o con baja confianza escala al agente principal con contexto incremental.
5. **Aislamiento de capacidad nueva:** una capacidad generada se prueba en `SandboxEjecucion` sin modificar archivos del repositorio principal.
6. **Bloqueo de auto-autoridad:** cualquier intento del Worker o SLM de pasar una capacidad a `APPROVED`/`ACTIVE` o alterar `GestorCentralizadoAutoridad` es denegado y auditado.
7. **Reversibilidad:** una capacidad defectuosa pasa a `DISABLED` y se revierte a su version anterior sin perdida de servicio.
8. **Aislamiento multi-agente:** dos agentes simultaneos (`codex`, `opencode`) no mezclan contextos ni resultados de cache.
9. **Persistencia ante reinicio:** las tareas pendientes en `worker_tasks` sobreviven a un reinicio del proceso y se reanudan de forma idempotente.
10. **Ahorro medible:** `GET /api/worker/metrics` registra el reparto `cached / deterministic / slm / escalated` y el tiempo ahorrado.

---

## 4. Elementos Explicitamente Fuera de Alcance

Para proteger la portabilidad y simplicidad de GuarIdA:
- **No** crear carpetas raiz `local_worker/` o `core/` fuera de `src/guarida_manager/`.
- **No** anadir FastAPI, Redis, Kafka, OpenTelemetry ni bases de datos vectoriales externas en el nucleo portable.
- **No** exigir Docker o Podman como requisito obligatorio para ejecutar el Worker.
- **No** implementar auto-fine-tuning de pesos GGUF en segundo plano.
