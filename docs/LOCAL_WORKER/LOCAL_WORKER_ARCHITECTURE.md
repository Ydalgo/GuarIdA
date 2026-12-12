# Arquitectura Definitiva: GuarIdA Local Worker

> **Estado:** Especificacion arquitectonica contrastada con el repositorio real
> **Fecha:** 2026-12-10
> **Principio Rector:** *El Local Worker puede adquirir nuevas capacidades, pero no puede adquirir autoridad por si mismo.*
> **Principio Economico:** *Economia de inteligencia* — cada tarea debe consumir la cantidad minima de recursos computacionales e inteligencia necesaria para obtener un resultado correcto y verificable.

---

## 1. Proposito y Posicion en GuarIdA

**GuarIdA Local Worker** no es un agente conversacional secundario ni un producto separado de GuarIdA. Es un **subsistema transversal de ejecucion inteligente** integrado dentro de `src/guarida_manager/` que da servicio tanto a agentes externos (`Antigravity`, `Codex`, `OpenCode`, `Claude Code`, `DeepSeek Harness`) como a los propios flujos internos de GuarIdA (Web UI, CLI, RAG, `SIL`).

Su valor diferencial reside en combinar:
1. **Ejecucion determinista primero:** scripts Python, PowerShell, Git, validadores AST/Markdown/JSON y pruebas selectivas sin invocar ningun LLM cuando no aporta valor.
2. **SLM local como recurso auxiliar:** reutilizando el coordinador ligero en CPU (`CoordinadorCPU`) y la abstraccion `MotorInferencia` bajo demanda para clasificar, extraer, resumir o enrutar.
3. **Gestion delegada de capacidades:** detectar tareas repetitivas, construir herramientas/scripts en entorno aislado, validarlas de forma determinista y publicarlas solo si la politica delegada las autoriza.
4. **Operacion autonoma continua:** capacidad de procesar tareas de mantenimiento, indexacion y verificacion en segundo plano aunque ningun agente principal este conectado.

---

## 2. Diagrama de Arquitectura Integrada

```mermaid
flowchart TB
    EXT["Agentes Externos\nAntigravity · Codex · OpenCode · Claude Code · DeepSeek Harness"]
    INT["Interfaces Unificadas GuarIdA\nHTTP /api/worker/* (web/routes) · MCP stdio (mcp/server.py) · CLI (cli.py)"]

    subgraph LW["Subsistema Local Worker (src/guarida_manager/worker/)"]
        ORQ["01 Orquestador Hibrido\nEnrutamiento determinista -> SLM -> Escalado"]
        COL["07 Bus de Eventos y Cola Dual\nCola Reactiva (prioritaria) | Cola Proactiva"]
        CAP["04 Gestor de Capacidades\nDISCOVERED -> SANDBOXED -> APPROVED -> ACTIVE"]
        EVA["08 Evaluador Separado\nConstructor vs Verificador vs Autorizador"]
    end

    subgraph REUSE["Infraestructura Existente en GuarIdA (Reutilizada / Ampliada)"]
        SLM["02 Motor SLM\nCoordinadorCPU + MotorInferencia (llama.cpp / OpenVINO) + CAM + Arnes"]
        EXE["03 Motor de Ejecucion\nSandboxEjecucion + process_manager + OrquestadorAgentes + SIL"]
        MEM["05 Memoria y Contexto\nGestorCache (SQLite) + proyecto_grafo.db + VigilanteArchivos + ExecCache"]
        OBS["06 Observabilidad\nTRAZADOR_AGENTES + MonitorTelemetriaHardware + logger.py"]
        AUT["Plano Transversal de Seguridad y Autoridad\nGestorCentralizadoAutoridad + security/ (RBAC, Origin, Sanitizer) + Modo Bunker"]
    end

    EXT --> INT
    INT --> ORQ
    INT --> COL
    ORQ <--> COL
    ORQ --> SLM
    ORQ --> EXE
    ORQ --> CAP
    CAP --> EVA
    EVA --> EXE
    COL --> MEM
    LW --> OBS
    AUT -. "Gobierna todas las capas\n(deny-by-default)" .-> LW
    AUT -.-> EXE
    AUT -.-> INT
```

---

## 3. Contraste con el Codigo Real de GuarIdA

Antes de escribir codigo nuevo, se ha auditado `src/guarida_manager/` para evitar duplicar orquestadores, sandboxes, gestores de autoridad o servidores HTTP.

### 3.1. Matriz de Decision: Reutilizar, Ampliar, Desarrollar y Descartar

| Area | Propuesta Original | Estado Real en GuarIdA | Decision | Accion Concreta |
| :--- | :--- | :--- | :--- | :--- |
| **Ubicacion del paquete** | Carpeta raiz `local_worker/` y `core/` | Todo el codigo vive en `src/guarida_manager/` (`ADR-019`, `AGENTS.md`) | **DESCARTAR** raiz paralela / **DESARROLLAR** en `src/` | Ubicar el nucleo en `src/guarida_manager/worker/` y las capacidades declaradas en `recursos/capacidades/` o `datos/capacidades/` (generadas). |
| **Orquestador** | `local_worker/orchestrator/` desde cero | Existen `orquestador_agentes.py` (`GrafoPlanDAG`), `coordinador_cpu.py` (`DecisionEnrutamiento`) y `roles.py` (`MensajeInterModelo`) | **REUTILIZAR + AMPLIAR** | No crear un segundo orquestador de trabajo ni otro router CPU. Construir `EnrutadorHibridoWorker` sobre `CoordinadorCPU` + `GrafoPlanDAG`. |
| **Motor SLM e Inferencia** | `ModelProvider` con Ollama / LM Studio / llama.cpp | Existen `engine/base.py` (`MotorInferencia` Protocol, `AdaptadorLlamaServer`), `engine/tensors_engine.py` (OpenVINO), `calibracion/` (`CAM`) y `arnes_modelo.py` (`ADR-029`). `IDEA-009` descarto motores pesados | **REUTILIZAR + AMPLIAR** | Reutilizar `MotorInferencia` y `GestorPerfilesCAM`. Anadir perfiles de prompt/esquema del Worker (`clasificador`, `extractor`, `resumidor`, `evaluador`) sobre un mismo modelo fisico cargado bajo demanda. |
| **Ejecucion y Sandbox** | `execution/sandbox/` + Docker/Podman obligatorio | Existen `execution/sandbox.py` (`SandboxEjecucion`, `bwrap`, generador `.wsb` Windows Sandbox), `execution/process_manager.py` (Windows Job Objects + POSIX `rlimit`), `evaluacion/benchmarks/project_runner.py` | **REUTILIZAR** | Usar `SandboxEjecucion` y `ejecutar_con_limites` como frontera de ejecucion obligatoria. Dejar Docker/Podman como backend opcional futuro, nunca obligatorio en Windows portable. |
| **Autoridad y Politicas** | `Delegated Capability Authority` nuevo | Existen `servicios/autoridad.py` (`GestorCentralizadoAutoridad`, `DecisionAutoridad`), `security/authorization.py` (RBAC), `security/origin_policy.py`, `security/sanitizer.py`, `acciones_so.py` | **REUTILIZAR + AMPLIAR** | Ampliar `GestorCentralizadoAutoridad` con politicas de delegacion para capacidades del Worker y transiciones de estado (`APPROVED` / `ACTIVE` prohibidas al modelo). |
| **Conectores Externos** | Mencion de correo/calendario en Sec. 14 | Existe `servicios/sandbox.py` (`ServiceIntegrationLayer` - SIL) y `servicios/contratos.py` (`ADR-032`) | **REUTILIZAR** | Toda automatizacion sobre agenda, correo o mensajeria pasa obligatoriamente por `SIL` + `GestorCentralizadoAutoridad` + `Modo Bunker`. |
| **Memoria y Vigilancia** | 6 almacenes + SQLite + vectorial nuevo | Existen `cache.py` (`config.db`, `sesiones_chat.db`, `proyecto_grafo.db`, `hechos_proyecto`), `proyectos.py`, `arbol_nodos.py`, `indice_hibrido.py`, `vigilante_archivos.py` | **REUTILIZAR + AMPLIAR** | Reutilizar `proyecto_grafo.db`, `GestorCache` y `VigilanteArchivosProyecto`. Anadir unicamente tablas SQLite para cola de tareas, registro de capacidades y `Execution Cache`. |
| **Observabilidad** | OpenTelemetry + metricas propias | Existen `telemetry.py` (`MonitorTelemetriaHardware`, `TRAZADOR_AGENTES`), `logger.py`, `services/errors.py` (`formatear_error_humano`) | **REUTILIZAR + AMPLIAR** | Reutilizar `TRAZADOR_AGENTES` y `MonitorTelemetriaHardware`. Descartar OpenTelemetry en esta fase por peso y simplicidad offline. |
| **Interfaces (API / MCP / CLI)** | FastAPI nuevo en `:8765` + MCP + CLI | Existen `web/server.py` + `web/routes/` (con Auth, CSRF, RBAC, anti-Slowloris), `mcp/server.py` (`ServidorMCPGuarida`), `cli.py` | **REUTILIZAR + AMPLIAR / DESCARTAR FastAPI aparte** | No abrir un FastAPI paralelo sin las defensas `AUD-04..08`. Exponer `/api/worker/*` en `web/routes/`, herramientas `guarida_worker_*` en `mcp/server.py` y subcomandos `guarida worker` en `cli.py`. |
| **Gestor de Capacidades y Cola Dual** | Ciclo de vida 9 pasos + cola reactiva/proactiva + cache determinista | No existen aun como subsistema unificado | **DESARROLLAR** | Implementar `worker/capabilities/`, `worker/events/`, `worker/execution_cache.py` y `worker/evaluator.py`. |
| **Infraestructura distribuida / Auto-training** | Redis, Kafka, Qdrant/Chroma aparte, fine-tuning | Contradice la ligereza offline-first y [`VISION_FUTURA/`](../VISION_FUTURA/README.md) | **DESCARTAR** | Mantener SQLite + `asyncio`/hilos + aprendizaje operativo basado en evidencias y reglas verificadas. |

---

## 4. Principios Arquitectonicos Obligatorios

1. **Desacoplamiento:** ningun agente externo (`Antigravity`, `Codex`, `OpenCode`, `Claude Code`) depende de la implementacion interna ni de un modelo GGUF concreto.
2. **Interoperabilidad:** un unico nucleo en `src/guarida_manager/worker/` servido por tres adaptadores finos: REST (`web/routes/worker.py`), MCP (`mcp/server.py`) y CLI (`cli.py`).
3. **Ejecucion hibrida (Economia de Inteligencia):** `Regla / Script Determinista` -> `Cache Determinista` -> `SLM Local bajo demanda` -> `Escalado al Agente Principal`.
4. **Autonomia delegada sin auto-escalado:** puede crear scripts/capacidades en `SANDBOXED`, probarlos y usar capacidades preautorizadas, pero nunca aprobar permisos ni modificar politicas de seguridad.
5. **Minimo privilegio y Modo Bunker:** cada capacidad opera en un dominio de riesgo acotado y respeta el estado de `bunker_cerrado`.
6. **Reversibilidad y versionado:** toda capacidad tiene version, hash SHA-256, historial de estado (`ACTIVE` -> `DISABLED` / `REVOKED`) y rollback determinista.
7. **Verificabilidad:** las operaciones producen evidencias trazables (codigo de salida, stdout/stderr acotado, artefactos, hash de entrada, trazas en `TRAZADOR_AGENTES`).
8. **Portabilidad:** cero dependencias obligatorias de GPU dedicada, Docker o servidores cloud.

---

## 5. Estructura de Paquetes Definitiva en `GuarIdA`

Respetando [`AGENTS.md`](../../AGENTS.md) y [`ADR-019`](../DECISIONES/ADR-019-migracion-app-a-src-y-estandar-de-estructura.md):

```text
src/guarida_manager/
├── worker/                         # [NUEVO] Nucleo de GuarIdA Local Worker
│   ├── __init__.py
│   ├── service.py                  # Fachada unica consumida por Web, MCP y CLI
│   ├── orchestrator.py             # Enrutador hibrido (determinista -> SLM -> escalado)
│   ├── queue_store.py              # Cola dual persistente (reactiva/proactiva) en SQLite
│   ├── events.py                   # Bus de eventos conectado a VigilanteArchivosProyecto y Git
│   ├── execution_cache.py          # Cache determinista K = H(entradas + config + version)
│   ├── capabilities/
│   │   ├── registry.py             # Catalogo versionado y estados (DISCOVERED..REVOKED)
│   │   ├── builder.py              # Generacion controlada de scripts/conectores
│   │   ├── evaluator.py            # Verificador separado (sintaxis, static, tests, sandbox)
│   │   └── selector_pruebas.py     # Mapeo inteligente cambios -> categorias de prueba (NORMA/unittest)
│   └── slm_profiles.py             # Perfiles (clasificador, extractor, resumidor, verificador) sobre MotorInferencia
│
├── servicios/autoridad.py          # [AMPLIADO] Politicas delegadas para capacidades Worker
├── execution/sandbox.py            # [REUTILIZADO] Aislamiento de ejecucion
├── engine/base.py                  # [REUTILIZADO] MotorInferencia
├── mcp/server.py                   # [AMPLIADO] Herramientas guarida_worker_*
├── web/routes/worker.py            # [NUEVO] Endpoints /api/worker/* bajo security/
└── cli.py                          # [AMPLIADO] Subcomando 'guarida worker'

datos/
├── worker.db                       # [GITIGNORE] Cola dual, catalogo capacidades, ejecuciones y execution_cache
└── capacidades/                    # [GITIGNORE] Capacidades generadas/experimentales aisladas
```

---

## 6. Cinco Decisiones Fijas Antes de Programar

| Decision | Resolucion Definitiva en GuarIdA |
| :--- | :--- |
| **1. Despliegue** | Subsistema integrado en `src/guarida_manager/worker/`, ejecutable dentro del servicio GuarIdA o en modo daemon CLI sin UI web. |
| **2. Frontera HTTP y Seguridad** | Reutilizar `web/server.py` + `security/` (`Origin`, `RBAC`, `Bearer`, `SanitizadorPrivacidad`) y `GestorCentralizadoAutoridad`. Prohibido levantar FastAPI paralelo sin frontera auditada. |
| **3. Inferencia** | Reutilizar `MotorInferencia` + `CoordinadorCPU` + `GestorPerfilesCAM` con carga bajo demanda en CPU/Q4-Q5 y descarga por inactividad. |
| **4. Ejecucion y Aislamiento** | Determinista primero sobre `SandboxEjecucion` + `process_manager.py`. Ninguna capacidad generada pasa a `ACTIVE` sin validacion determinista independiente y politica delegada valida. |
| **5. Operacion Continua** | La cola proactiva puede ejecutar mantenimiento, indices y deteccion de patrones aunque no haya ningun agente conectado, cediendo prioridad inmediata ante cualquier tarea reactiva. |
