# Roadmap Vivo de GuarIdA (Mapa de Ruta y Estado Actual)

> **Documento de apoyo operativo** para no perder el hilo entre sesiones ni tener que revisar toda la carpeta `docs/`. Resume donde estamos, que esta terminado (incluidas las auditorias tecnicas de seguridad), que toca hacer ahora y enlaza directamente con cada ficha tecnica e idea.

---

## 1. Foto Rapida: Donde Estamos Hoy (2026-12-08)

- **Rama activa:** `main` (commits [`0f0d50a`](https://github.com/Ydalgo/GuarIdA/commit/0f0d50a) y [`666be5a`](https://github.com/Ydalgo/GuarIdA/commit/666be5a) ya publicados, con CI en [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) y release en [`.github/workflows/release.yml`](../.github/workflows/release.yml)).
- **Estructura del codigo:** Codigo fuente en `src/` ([`ADR-019`](DECISIONES/ADR-019-migracion-app-a-src-y-estandar-de-estructura.md)), alineado con `binarios/` y `compilaciones/` ([`ADR-022`](DECISIONES/ADR-022-alineacion-binarios-y-compilaciones-estandar.md)) bajo gobernanza [`AGENTS.md`](../AGENTS.md).
- **Motor e Inferencia:** `llama-server b12823` (Vulkan / CPU) con afinamiento empirico por hardware, subetapa A/B, calibracion adaptativa CAM ([`ADR-030`](DECISIONES/ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md)), arnes JSON estandar + `ast-grep` ([`ADR-029`](DECISIONES/ADR-029-json-estandar-universal-ast-externo-y-arnes-modelo.md)) y capa SIL/BCA-S ([`ADR-032`](DECISIONES/ADR-032-service-integration-layer-autoridad-y-bca-s.md)).
- **Interfaz Web (Libro de 10 Fases) y Benchmarks:** Panel derecho en vivo con telemetria cacheada, horarios estimados, checklist por fase, flujo unificado `Auto (3 en 1)` (`Barrido -> Tests -> CAM`) y tabla SQLite global `metricas_globales_modelos` exportable a [`docs/BENCHMARKS/README.md`](BENCHMARKS/README.md).
- **Seguridad P0 Base (Completado 2026-12-08):** Origen TCP real (`client_address[0]`) en lugar de `Host`, auth obligatoria en LAN (`0.0.0.0`) y tunel, rate limit `429`, cookies `Secure`, cierre de `cambios` externos en `POST /api/agents/run`, bloqueo de symlinks y entorno saneado en `OrquestadorMultiAgente`, politica *fail-closed* SHA-256 en `GestorHerramientasBunker` y CI continuo.

### Tres Decisiones de Diseno Innegociables

1. **El modelo nunca es la autoridad:** puede proponer una accion, seleccionar una herramienta o solicitar permisos, pero la autorizacion se resuelve siempre en un componente determinista independiente.
2. **Ningun codigo no confiable se ejecuta fuera de su aislamiento:** proceda de un modelo local, de un repositorio GitHub o de un documento, la procedencia no demuestra seguridad.
3. **Todas las acciones importantes deben ser verificables:** GuarIdA debe poder demostrar que una operacion ocurrio y cual fue su resultado con evidencias reales, no limitarse a interpretar la respuesta del modelo.

```mermaid
flowchart LR
    E1["ETAPA 1: CERRAR SEGURIDAD\nP0-1..4 hechos + CSRF/Origin,\nauth-antes-de-body, proxy confiable\ny pin de GTM"]
    E2["ETAPA 2: MODULARIZAR\nExtraer security/, web/routes/\ny controladores desde server.py"]
    E3["ETAPA 3: RUNTIME Y SANDBOX\nexecution/sandbox.py (OS real)\n+ agents/ + HITL y permisos"]
    E4["ETAPA 4: EVALUACION Y TOOLS\ntools/manifest.py + SIL/BCA-S\n+ Benchmarks reales en GitHub"]
    E5["ETAPA 5: CI/CD Y RELEASE\ntests/security/, matriz Win/Linux,\nRuff/pip-audit, SHA-pin y v0.2.0"]

    E1 --> E2 --> E3 --> E4 --> E5
```

---

## 2. Plan de Evolucion en 5 Etapas (Post-Auditoria)

### Etapa 1 — Cerrar Seguridad por Completo (Base P0 + Refinamientos Bloqueantes)

| ID | Bloque | Estado | Alcance y siguiente paso | Verificacion |
| :--- | :--- | :---: | :--- | :--- |
| **P0-1** | **Auth LAN/Tunel, Origen Real y Rate Limit** | `COMPLETADO` (`0f0d50a`) | Loopback por `client_address[0]`, auth obligatoria en `0.0.0.0` y tunel, rate limit `429` (10 fallos / 60s) y cookie `Secure` en HTTPS (`web/server.py`). | `test_security_critical.py` (`15/15 OK`) |
| **P0-1b** | **CSRF/Origin, Auth-antes-de-Body y Proxy Confiable** | `COMPLETADO` | Validacion CSRF (`Origin` / `Sec-Fetch-Site`), auth previa a `_leer_json_body`, loopback con `ipaddress` y `_es_proxy_local_confiable()` (`web/server.py`). | `test_security_critical.py` (`16/16 OK`), `test_web.py` (`29/29 OK`) |
| **P0-2** | **Cierre RCE en `/api/agents/run` y Entorno Tester** | `COMPLETADO` (`0f0d50a`) | Bloqueo `403` a `cambios` externos/LAN, rechazo de symlinks en `validar_ruta_relativa_segura` y entorno minimo saneado `_entorno_limpio_tester()` (`orquestador_agentes.py`). | `test_orquestador_agentes.py` (`3/3 OK`) |
| **P0-3** | **Politica *Fail-Closed* SHA-256 en Herramientas** | `COMPLETADO` (`666be5a`) | Eliminado `permitir_inseguro=(sha is None)` en `GestorHerramientasBunker.descargar_y_desplegar` y resolucion de `digest` via GitHub Releases API (`downloader/tools.py`). | `test_tools.py` (`3/3 OK`) |
| **P0-3b** | **Eliminar Descarga de Rama Mutable (`main.zip`)** | `COMPLETADO` | Eliminada URL `archive/refs/heads/main.zip` en `github-token-manager` y anadido bloqueo explicito de `/refs/heads/` en `GestorHerramientasBunker.descargar_y_desplegar`. | `test_security_critical.py` (`16/16 OK`), `test_tools.py` (`3/3 OK`) |
| **P0-4** | **CI Continuo Base en GitHub Actions** | `COMPLETADO` (`666be5a`) | Workflow [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) en `push`/`pull_request` a `main` con `compileall`, validacion ASCII en `docs/` y `unittest` offline. | Activo en `main` |

---

### Etapa 2 — Separar Responsabilidades (Monolito Modular sin Regresiones)

| Prioridad | Bloque | Objetivo tecnico | Referencias |
| :---: | :--- | :--- | :--- |
| **P1-A** | **Modulo `security/` Independiente (`COMPLETADO`)** | Extraidos `origin_policy.py` y `authentication.py` (`GestorAutenticacionWeb`) junto a `sanitizer.py` fuera de `web/server.py`. | [`interfaz_web_y_tuneles.md`](MODULOS/interfaz_web_y_tuneles.md) |
| **P1-B** | **Rutas HTTP y Controladores Cohesivos (`COMPLETADO`)** | Extraidos todos los routers HTTP a `web/routes/` (`auth`, `agents`, `analytics`, `models`, `projects`, `memory`, `integrations`), reduciendo `HandlerWebGuarida` en ~490 lineas (`29/29 OK` en `test_web.py`). | [`interfaz_web_y_tuneles.md`](MODULOS/interfaz_web_y_tuneles.md) |
| **P1-C** | **Capa Comun de Servicios (Web + TUI/CLI)** | Extraer servicios de dominio compartidos (`ModelService`, `ProjectService`, `DiagnosticService`) para que Web y TUI/CLI compartan exactamente las mismas garantias y contratos. | [`ARQUITECTURA.md`](ARQUITECTURA.md) |

---

### Etapa 3 — Nuevo Runtime de Agentes, Sandbox de SO y Permisos HITL

| Prioridad | Bloque | Objetivo tecnico | Referencias |
| :---: | :--- | :--- | :--- |
| **P1-1** | **Sandbox de SO (`execution/sandbox.py`) (`EN_PROGRESO`)** | Creados `execution/process_manager.py` (Windows Job Object / POSIX `rlimit` + terminacion completa de arbol de procesos) y `execution/sandbox.py` (`SandboxEjecucion` con `HOME`/`TEMP` aislados, `GUARIDA_MODO_OFFLINE=1`, `validar_worktree_sin_symlinks` y soporte `bwrap` en Linux), integrados en `OrquestadorMultiAgente.ejecutar_tester` (`test_execution_sandbox.py` `4/4 OK`). Pendiente adaptador AppContainer / Windows Sandbox para aislamiento total de FS en Windows. | [`IDEA-061`](IDEAS/PENDIENTES/IDEA-061-guarida-security-core-independiente.md) · [`estrategia_pruebas.md`](PRUEBAS/estrategia_pruebas.md) |
| **P1-2** | **Permisos Lectura/Escritura, Sesiones y HITL (`COMPLETADO`)** | Creado `security/authorization.py` (`solo_lectura`, `operador`, `admin`), tokens con scope en `GestorAutenticacionWeb`, rechazo de `?token=` en `/api/*` y control de acceso por rol en `HandlerWebGuarida` (`test_security_critical.py` `17/17 OK`). | [`IDEA-043`](IDEAS/PENDIENTES/IDEA-043-gestion-permisos-autorizaciones-y-aprobacion-humana.md) · [`ADR-027`](DECISIONES/ADR-027-acciones-so-con-permiso-previo.md) |
| **P1-3** | **Pruebas de Carrera TOCTOU y Procesos Descendientes (`COMPLETADO`)** | Cubiertos en `test_execution_sandbox.py` (`4/4 OK`) y `tests/security/test_sandbox_and_toctou.py` (`2/2 OK`) la terminacion del arbol de procesos en timeout y la deteccion de symlinks concurrentes TOCTOU. | [`IDEA-069`](IDEAS/PENDIENTES/IDEA-069-supply-chain-security-skills-y-dependencias.md) |

---

### Etapa 4 — Evaluacion Empirica, Manifiesto de Herramientas y SIL

| Prioridad | Bloque | Objetivo tecnico | Referencias |
| :---: | :--- | :--- | :--- |
| **P2-1** | **Poblar y Publicar Benchmarks Reales** | Ejecutar `Auto (3 en 1)` (`Barrido llama.cpp -> Tests de Precision -> Calibrar CAM`) en hardware real y exportar metricas completas a [`docs/BENCHMARKS/README.md`](BENCHMARKS/README.md). | [`BENCHMARKS/README.md`](BENCHMARKS/README.md) · [`ADR-030`](DECISIONES/ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md) |
| **P2-2** | **Manifiesto Versionado de Herramientas (`tools/manifest.py`)** | Migrar el catalogo de `downloader/tools.py` a un manifiesto estructurado con version fijada, plataforma, tag/commit inmutable, SHA-256 obligatorio y politica de actualizacion. | [`IDEA-069`](IDEAS/PENDIENTES/IDEA-069-supply-chain-security-skills-y-dependencias.md) |
| **P2-3** | **Trazabilidad, Planificacion DAG y SIL/BCA-S** | Consolidar [`ADR-032`](DECISIONES/ADR-032-service-integration-layer-autoridad-y-bca-s.md) con registro inmutable de acciones de agentes, planificacion DAG verificable, seleccion dinamica de modelo y recuperacion autonoma. | [`IDEA-020`](IDEAS/PENDIENTES/IDEA-020-planificacion-autonoma-y-ejecucion-verificable.md) · [`IDEA-021`](IDEAS/PENDIENTES/IDEA-021-observabilidad-auditoria-y-trazabilidad-agentes.md) · [`IDEA-045`](IDEAS/PENDIENTES/IDEA-045-seleccion-dinamica-modelos-dificultad-y-coste.md) · [`IDEA-046`](IDEAS/PENDIENTES/IDEA-046-gestion-errores-reintentos-y-recuperacion-autonoma.md) |
| **P2-4** | **Redisenio UX Web: `GuarIdA Simple` vs `Avanzado` + Asistente 5 Pasos** | Separar la experiencia predeterminada (`Inicio`, `Chat`, `Documentos`, `Proyectos`, `Modelos`, `Ajustes`) del `Laboratorio avanzado`, convertir las 10 fases en asistente inicial de 5 pasos saltables y mostrar errores humanos (*Que paso / Por que / Que hacer / Detalles tecnicos*). | [`interfaz_web_y_tuneles.md`](MODULOS/interfaz_web_y_tuneles.md) |
| **P2-5** | **TUI Simplificada + CLI (`guarida setup/chat/models/doctor/web`)** | Sustituir la navegacion de `menu.py` centrada en internos por una TUI de 5 acciones funcionales (evaluando `Textual` de forma aislada) y subcomandos CLI automatizables sobre la capa comun de servicios. | [`ROADMAP.md`](ROADMAP.md) |

---

### Etapa 5 — Validacion de Seguridad, CI Endurecido y Publicacion

| Prioridad | Bloque | Objetivo tecnico | Referencias |
| :---: | :--- | :--- | :--- |
| **P3-1** | **Suite `tests/security/` por Dominio (`COMPLETADO`)** | Creada suite `tests/security/` (`test_auth_and_origin.py` y `test_sandbox_and_toctou.py`, `5/5 OK`) cubriendo `AUTH`, `ORIGIN`, `RBAC`, `CSRF`, `SANDBOX`, `PROCESS` y `TOCTOU`, junto a `test_security_critical.py` (`17/17 OK`). | [`estrategia_pruebas.md`](PRUEBAS/estrategia_pruebas.md) |
| **P3-2** | **CI Matriz Windows+Linux, Ruff y `pip-audit` (`EN_PROGRESO`)** | Ampliado [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) con matriz `windows-latest` + `ubuntu-latest`, `compileall`, `ruff` (critico), `pip-audit`, validacion ASCII en `docs/` y suites de seguridad/unitarias; pendiente SHA-pin de acciones y SBOM en `release.yml`. | [`ci.yml`](../.github/workflows/ci.yml) · [`release.yml`](../.github/workflows/release.yml) |
| **P3-3** | **GPU Dedicada (`IDEA-003`) y Release Oficial** | Ejecutar [`bench_perfiles_cd_gpu.py`](../herramientas/bench_perfiles_cd_gpu.py) en GPU dedicada y publicar release `v0.2.0` / `v0.3.0`. | [`IDEA-003`](IDEAS/PLANIFICADAS/IDEA-003-medicion-perfiles-cd-gpu-dedicada.md) |

---

## 3. Lo Ya Construido y Descartado (Mapa Rapido)

- **Nucleo, Hardware, RAG Clinico y Seguridad:** [`ADR-001`](DECISIONES/ADR-001-arquitectura-base-fase-1.md) a [`ADR-005`](DECISIONES/ADR-005-persistencia-afinamiento-optimo-y-herramientas-bunker.md), [`ADR-025`](DECISIONES/ADR-025-herramientas-apoyo-clinico-psicologia-psiquiatria.md), [`ADR-028`](DECISIONES/ADR-028-evolucion-grafo-ast-y-mcp-codegraph.md).
- **Motor, CAM, Arnes JSON y SIL:** [`ADR-006`](DECISIONES/ADR-006-motor-inferencia-local-y-control-de-procesos.md) a [`ADR-017`](DECISIONES/ADR-017-adopcion-selectiva-llm-asm-y-coordinador-cpu.md), [`ADR-029`](DECISIONES/ADR-029-json-estandar-universal-ast-externo-y-arnes-modelo.md), [`ADR-030`](DECISIONES/ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md), [`ADR-032`](DECISIONES/ADR-032-service-integration-layer-autoridad-y-bca-s.md).
- **Descartado (no repetir):** Motores `DynaLM`, `mistral.rs`, `OpenVINO GenAI` y motor propio N4 ([`IDEA-009`](IDEAS/DESCARTADAS/IDEA-009-motores-alternativos-n2-n4.md)).

---

## 4. Como Usar Este Roadmap Entre Sesiones

Al empezar una sesion nueva, basta con leer este archivo para saber exactamente que esta hecho y que toca; y al cerrar cada hito importante, actualizar la tabla correspondiente, [`estrategia_pruebas.md`](PRUEBAS/estrategia_pruebas.md) y [`CHANGELOG.md`](HISTORIAL/CHANGELOG.md).

[Volver al indice principal de documentacion](README.md) · [Ver Historial (CHANGELOG)](HISTORIAL/CHANGELOG.md)
