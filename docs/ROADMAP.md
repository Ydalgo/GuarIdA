# Roadmap Vivo de GuarIdA (Mapa de Ruta Reclasificado y Priorizado)

> **Documento de apoyo operativo** alineado con la Auditoria Integral de Seguridad ([`INFORME_AUDITORIA_SEGURIDAD.md`](auditoria/INFORME_AUDITORIA_SEGURIDAD.md) y [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md)), las metricas reales ([`BENCHMARKS/README.md`](BENCHMARKS/README.md)) y la evolucion UX/TUI.

---

## 1. Foto Rapida: Donde Estamos Hoy (2026-12-08)

- **Rama activa:** `main` (`0b6ed13`), con CI verde en `ubuntu-latest` y `windows-latest` ([`ci.yml`](../.github/workflows/ci.yml)).
- **Lo ya consolidado:**
  - **Frontera HTTP base:** Auth obligatoria fuera de loopback, CSRF `Origin`/`Sec-Fetch-Site`, RBAC *deny-by-default* en `POST`, rechazo de `?token=` en `/api/*`, rate-limit en `/api/auth/login` y extraccion de `security/` + `web/routes/` (`test_web.py` `29/29 OK`, `test_security_critical.py` `17/17 OK`, `tests/security/` `5/5 OK`).
  - **Infraestructura de ejecucion base:** `execution/process_manager.py` (terminacion de arbol de procesos) y `execution/sandbox.py` (`HOME`/`TEMP` aislados, `bwrap` en Linux con `/home` y `/root` enmascarados), aunque en Windows **aun no aisla FS ni red**.
  - **Integridad de herramientas:** Politica *fail-closed* SHA-256 en `GestorHerramientasBunker`, bloqueo absoluto de `/refs/heads/` y retirada de URL HTML en `github-token-manager`.
  - **Benchmarks reales:** 22 registros exportados en [`docs/BENCHMARKS/README.md`](BENCHMARKS/README.md), incluyendo la primera ficha completa `Auto (3 en 1)` + CAM (`smollm2-360m-instruct-q8`).
- **Por que reclasificamos ahora:** La auditoria integral confirmo **1 hallazgo CRITICO (`AUD-01`)** y **2 ALTOS (`AUD-02`, `AUD-03`)** en la capa de ejecucion de codigo, ademas de **5 MEDIOS (`AUD-04..08`)** en HTTP/supply-chain/persistencia. Antes de ampliar capacidades autonomas o redisenar la UX, **cerrar la ejecucion de codigo y el aislamiento es bloqueante**.

```mermaid
flowchart LR
    B1["BLOQUE 1 (COMPLETADO)\nP0+P1 Auditoria:\nAUD-01 python -c\nAUD-03 project_runner\nAUD-02 Sandbox Win+API"]
    B2["BLOQUE 2 (COMPLETADO)\nP2 Auditoria:\nAUD-04 Host, AUD-05 Bearer\nAUD-08 Slowloris\nAUD-06 GGUF, AUD-07 pickle"]
    B3["BLOQUE 3 (COMPLETADO)\nP2-4 Simple vs Avanzado\n+ Asistente 5 pasos\nP1-C Servicios + P2-5 TUI/CLI"]
    B4["BLOQUE 4 (SIGUIENTE - ESCALA + RELEASE)\nP2-1 Auto 3-en-1 (qwen2.5)\nP3 Auditoria (manifest, CSP, SHA-pin)\nGPU dedicada + v0.2.0"]

    B1 --> B2 --> B3 --> B4
```

---

## 2. Nuevo Orden de Prioridades (Reclasificado)

### Prioridad 1 — Bloqueante: Cierre RCE Tester y Aislamiento Real (`P0` + `P1` Auditoria) — `COMPLETADA`

| Orden | ID | Bloque | Estado | Objetivo y criterio de cierre | Referencias |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **1** | **REM-P0-1** | **Cerrar bypass `python -c ... -m unittest` (`AUD-01`, CRITICO)** | `COMPLETADO` | Exigido `cmd[1] == "-m"` y `cmd[2] in ("unittest", "pytest")` en `validar_comando_test_seguro`, prohibiendo `-c`, `--eval` y flags arbitrarios antes/despues del modulo (`tests/security/test_rce_and_tester.py`). | [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md) |
| **2** | **REM-P0-2** | **Aislar `project_runner.py` B4 (`AUD-03`, ALTO)** | `COMPLETADO` | Reemplazado `subprocess.run` directo en `_ejecutar_tests_aislados` por `SandboxEjecucion.ejecutar(..., PoliticaSandbox(timeout_s=timeout_s, permitir_red=False))`. | [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md) |
| **3** | **REM-P1-1** | **Endurecer Sandbox Windows (`AUD-02`, ALTO)** | `COMPLETADO` | Activados `JOB_OBJECT_LIMIT_JOB_MEMORY` y `CREATE_SUSPENDED` + `ResumeThread` en `process_manager.py`, generador `.wsb` sin red en `sandbox.py` y bloqueo de mutaciones loopback sin credenciales en `server.py` mientras hay un sandbox sin aislamiento de red activo. | [`INFORME_AUDITORIA_SEGURIDAD.md`](auditoria/INFORME_AUDITORIA_SEGURIDAD.md) |

---

### Prioridad 2 — Frontera HTTP, Supply Chain GGUF y Persistencia (`P2` Auditoria) — `COMPLETADA`

| Orden | ID | Bloque | Estado | Objetivo | Referencias |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **4** | **REM-P2-1** | **Parseo estricto de `Host` (`AUD-04`)** | `COMPLETADO` | Reemplazado `host.split(":", 1)[0]` por `urlparse(f"http://{host}")` con validacion estricta de puerto y autoridad en `origin_policy.py` (cierra `127.0.0.1:p.evil.example` y acepta `[::1]:p`). | [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md) |
| **5** | **REM-P2-2** | **Rate-limit en `Bearer` sin DoS colateral (`AUD-05`)** | `COMPLETADO` | Contabilizados fallos `Bearer` por IP en canal independiente (`fallos_bearer_por_ip` -> `429`) sin invalidar cookies HMAC legitimas ya emitidas. | [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md) |
| **6** | **REM-P2-5** | **Timeout HTTP y tope de conexiones (`AUD-08`)** | `COMPLETADO` | Configurado `timeout = 15` en `ManejadorHTTPGuarida` y semaforo de concurrencia (`64`) en `ServidorWebGuarida` anti-Slowloris. | [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md) |
| **7** | **REM-P2-3** | **Eliminar `permitir_inseguro=True` por defecto en GGUF (`AUD-06`)** | `COMPLETADO` | Eliminado `permitir_inseguro=True` por defecto en `models.py`, `provisioning.py`, `server.py`, `chat.py` y `menu.py` (*fail-closed* sin SHA-256). | [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md) |
| **8** | **REM-P2-4** | **Retirar `pickle.load` en snapshots (`AUD-07`)** | `COMPLETADO` | Migrados snapshots de `proyectos.py` a JSON comprimido con `zlib` (`*.json.zlib`) rechazando `.pkl`. | [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md) |

---

### Prioridad 3 — Redisenio UX Web, Capa de Servicios y TUI/CLI — `COMPLETADA`

| Orden | ID | Bloque | Estado | Objetivo | Referencias |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **9** | **P2-4** | **`GuarIdA Simple` vs `Avanzado` + Asistente 5 Pasos** | `COMPLETADO` | Vista predeterminada limpia (`Inicio`, `Chat`, `Documentos`, `Proyectos`, `Modelos`, `Ajustes`), `Laboratorio avanzado` opcional, asistente inicial de 5 pasos saltables (sin bloqueo secuencial) y mensajes de error humanos (*Que paso / Por que / Que hacer / Detalles tecnicos*). | [`interfaz_web_y_tuneles.md`](MODULOS/interfaz_web_y_tuneles.md) |
| **10** | **P1-C** | **Capa Comun de Servicios (Web + TUI/CLI)** | `COMPLETADO` | Extraidos servicios compartidos (`ModelService`, `ProjectService`, `DiagnosticService` y `formatear_error_humano` en `src/guarida_manager/services/`) compartidos entre Web (`/api/doctor`) y TUI/CLI. | [`ARQUITECTURA.md`](ARQUITECTURA.md) |
| **11** | **P2-5** | **TUI Simplificada + CLI (`guarida setup/chat/models/doctor/web`)** | `COMPLETADO` | Reemplazado el menu principal de `menu.py` por TUI de 5 acciones funcionales e incorporado `cli.py` con subcomandos `setup`, `chat`, `models`, `doctor`, `projects`, `web` y `tui`. | [`ROADMAP.md`](ROADMAP.md) |

---

### Prioridad 4 — Benchmarks Reales, Manifiesto, Endurecimiento Preventivo y Release

| Orden | ID | Bloque | Estado | Objetivo | Referencias |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **12** | **P2-1** | **Benchmarks Reales `Auto (3 en 1)` (Ejecucion paralela segura)** | `EN_PROGRESO` | `smollm2-360m-instruct-q8` completado (22 registros en [`docs/BENCHMARKS/README.md`](BENCHMARKS/README.md)). Siguiente: `qwen2.5-0.5b-chat-q4` y `qwen2.5-3b-chat-q4`. | [`BENCHMARKS/README.md`](BENCHMARKS/README.md) · [`ADR-030`](DECISIONES/ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md) |
| **13** | **REM-P3** | **Manifiesto `downloader/manifest.py`, Token Tunel `one-time`, CSP y CI SHA-Pin (`AUD-09..13`)** | `COMPLETADO` | Fijadas versiones en `ast-grep` (`0.38.1`) y `cloudflared` (`2025.4.0`), canje `one-time` (`/?code=`) y secreto enmascarado en `tunnel.py`/`server.py`, `Content-Security-Policy` + `Referrer-Policy` + `Permissions-Policy`, `permissions` por job y acciones fijadas por SHA + SBOM en `ci.yml`/`release.yml`. | [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md) |
| **14** | **P2-3** | **Trazabilidad, Planificacion DAG y SIL/BCA-S** | `COMPLETADO` | Implementado `GrafoPlanDAG` verificable y reanudable en `orquestador_agentes.py`, `GestorTrazasAgentes` con deteccion de bucles en `telemetry.py` y `GET /api/agents/traces` en `agents.py`. | [`IDEA-020`](IDEAS/IMPLEMENTADAS/IDEA-020-planificacion-autonoma-y-ejecucion-verificable.md) · [`IDEA-021`](IDEAS/IMPLEMENTADAS/IDEA-021-observabilidad-auditoria-y-trazabilidad-agentes.md) |
| **15** | **P3-3** | **GPU Dedicada (`IDEA-003`) y Release Oficial `v0.2.0`** | `PENDIENTE` | Ejecutar [`bench_perfiles_cd_gpu.py`](../herramientas/bench_perfiles_cd_gpu.py) en GPU dedicada y publicar release oficial. | [`IDEA-003`](IDEAS/PLANIFICADAS/IDEA-003-medicion-perfiles-cd-gpu-dedicada.md) · [`release.yml`](../.github/workflows/release.yml) |

---

### Prioridad 5 — Resiliencia de Descargas, Hardware Modesto y Buscador Multi-Repositorio

| Orden | ID | Bloque | Estado | Objetivo y criterio de cierre | Referencias |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **16** | **P5-1** | **Sincronizacion de SHA-256 y validacion de URLs al abrir el Modo Bunker** | `COMPLETADO` | Al desactivar el Modo Bunker (`modo_bunker=abierto`), verifica en segundo plano URLs activas (`HEAD` / resolucion de espejos) y actualiza en SQLite (`catalogo_verificado`) los hashes SHA-256 oficiales (LFS en Hugging Face y tags en GitHub Releases) de modelos y herramientas. | [`downloader/models.py`](../src/guarida_manager/downloader/models.py) · [`downloader/tools.py`](../src/guarida_manager/downloader/tools.py) · [`server.py`](../src/guarida_manager/web/server.py) |
| **17** | **P5-2** | **Poda previa por hardware en `llama-bench` y ventanas de contexto** | `COMPLETADO` | `podar_espacio_por_hardware()` descarta antes de ejecutar `llama-bench` y el barrido por etapas las combinaciones inviables segun RAM, VRAM/GTT y nucleos reales (`ngl=99`, `ctx >= 8192`, `batch > 1024` en equipos modestos). | [`tuning/buscador.py`](../src/guarida_manager/tuning/buscador.py) · [`hardware.py`](../src/guarida_manager/hardware.py) |
| **18** | **P5-3** | **Ocultado en Descargas de modelos imposibles de abrir en el hardware local** | `COMPLETADO` | `ComparadorModelosHardware.evaluar_viabilidad_hardware()` marca modelos inviables y la pestana Descargas oculta por defecto los modelos que no caben en memoria (`#chk-show-incompatible-models` opcional). | [`comparator.py`](../src/guarida_manager/comparator.py) · [`server.py`](../src/guarida_manager/web/server.py) · [`app.js`](../src/guarida_manager/web/static/app.js) |
| **19** | **P5-4** | **Buscador en vivo de modelos nuevos con filtros y mas repositorios** | `COMPLETADO` | `BuscadorModelosRemotos` (`downloader/search.py`), `GET /api/models/search`, `POST /api/models/catalog/add` y UI de busqueda multi-repositorio (Hugging Face Hub, Ollama Library y ModelScope) con filtros por cuantizacion, tamano, tarea y compatibilidad hardware. | [`downloader/search.py`](../src/guarida_manager/downloader/search.py) · [`routes/models.py`](../src/guarida_manager/web/routes/models.py) · [`app.js`](../src/guarida_manager/web/static/app.js) |

---

### Prioridad 6 — Modo Servidor de Inferencia Dedicado y Perfiles (`ADR-033`)

| Orden | ID | Bloque | Estado | Objetivo y criterio de cierre | Referencias |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **20** | **P6-1** | **Presupuesto RAM universal (`Pesos + KV + Margen SO`) y Gates de admision por modo** | `PLANIFICADO` | Prohibir en `config.db`/Web UI la asignacion de modelos o `ctx_size` que superen la RAM fisica real o no alcancen la puntuacion minima exigida por modo (`guarida-potente`, `guarida-chat`, `guarida-rapido` puro e hibrido dual). | [`ADR-033`](DECISIONES/ADR-033-modo-servidor-inferencia-y-perfiles.md) |
| **21** | **P6-2** | **Seleccion automatica por ranking y configurador final "Servidor de Inferencia" en Web UI** | `PLANIFICADO` | Ultimo paso en la Web que selecciona por defecto el `#1` del ranking valido por modo, permite ajustar temperatura/prompt madre/contexto y guarda `perfil_servidor` en `config.db`. | [`ADR-033`](DECISIONES/ADR-033-modo-servidor-inferencia-y-perfiles.md) |
| **22** | **P6-3** | **Subcomando `guarida serve`, router hibrido A+B (`guarida-rapido`) y `cierre_inactividad=False`** | `PLANIFICADO` | Arranque ligero sin SPA ni embeddings (salvo RAG activo), sin cierre por inactividad, con enrutado hibrido A+B sin reescritura de salida del potente cuando pase los gates duales. | [`ADR-033`](DECISIONES/ADR-033-modo-servidor-inferencia-y-perfiles.md) |
| **23** | **P6-4** | **Sincronizacion multi-alias en OpenCode (`guarida-rapido`, `guarida-chat`, `guarida-potente`)** | `PLANIFICADO` | Exponer los 3 perfiles directamente en `opencode.json` desde `opencode_integrator.py` con cero recargas dentro de un mismo turno. | [`ADR-033`](DECISIONES/ADR-033-modo-servidor-inferencia-y-perfiles.md) · [`opencode_integrator.py`](../src/guarida_manager/opencode_integrator.py) |

---

## 3. Hitos Completados (Resumen de Referencia)

- **Seguridad Base Cerrada (2026-12-08):** `P0-1`, `P0-1b`, `P0-2`, `P0-3`, `P0-3b`, `P0-4`, `P1-2` (RBAC), `P1-3` (TOCTOU/procesos) y `P3-1` (`tests/security/`).
- **Modularizacion Web Base (2026-12-08):** `P1-A` (`security/`) y `P1-B` (`web/routes/`).
- **Nucleo, Motor, RAG Clinico, CAM, Arnes JSON y SIL:** [`ADR-001`](DECISIONES/ADR-001-arquitectura-base-fase-1.md) a [`ADR-032`](DECISIONES/ADR-032-service-integration-layer-autoridad-y-bca-s.md).
- **Descartado (no repetir):** Motores `DynaLM`, `mistral.rs`, `OpenVINO GenAI` y motor propio N4 ([`IDEA-009`](IDEAS/DESCARTADAS/IDEA-009-motores-alternativos-n2-n4.md)).

[Volver al indice principal de documentacion](README.md) · [Ver Historial (CHANGELOG)](HISTORIAL/CHANGELOG.md)
