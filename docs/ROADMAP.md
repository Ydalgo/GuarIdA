# Roadmap Vivo de GuarIdA (Pendiente y Planificado)

> **Documento vivo:** recoge unicamente las tareas **en progreso, pendientes o planificadas**. Todo lo ya implementado y verificado se registra en [`CHANGELOG.md`](HISTORIAL/CHANGELOG.md).
> **Alineado con:** [`INFORME_AUDITORIA_SEGURIDAD.md`](auditoria/INFORME_AUDITORIA_SEGURIDAD.md), [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md), [`BENCHMARKS/README.md`](BENCHMARKS/README.md) y [`LOCAL_WORKER_ROADMAP.md`](LOCAL_WORKER/LOCAL_WORKER_ROADMAP.md).

---

## 1. Foto Rapida: Donde Estamos Hoy (2026-12-12)

- **Rama activa:** `main` (`e2ea8fe`), con CI en `ubuntu-latest` y `windows-latest` ([`ci.yml`](../.github/workflows/ci.yml)).
- **Bloques ya completados (ver [`CHANGELOG.md`](HISTORIAL/CHANGELOG.md)):**
  - Prioridades 1–3 (auditoria P0/P1/P2, UX Simple/Avanzado, capa de servicios y CLI/TUI), `REM-P3`, `P2-3` (DAG + trazas), Prioridad 5 (`P5-1..P5-4`), `Local Worker Etapa 1` y ejecucion controlada de comandos SO con doble puerta (usuario + SO).

```mermaid
flowchart LR
    B1["COMPLETADO\nSeguridad P0-P3 · UX Simple/CLI\nPrioridad 5 · Worker Etapa 1\nComandos SO Elevados"] --> B2["EN PROGRESO / PENDIENTE\nP2-1 Benchmarks Auto 3-en-1\nP3-3 GPU Dedicada + v0.2.0"]
    B2 --> B3["SIGUIENTE (PLANIFICADO)\nPrioridad 6 (ADR-033):\nServidor Inferencia + 3 Perfiles\n+ guarida serve + OpenCode"]
    B3 --> B4["EVOLUCION WORKER\nLocal Worker Etapas 2-5\n(SLM, Capacidades, Cache)"]
```

---

## 2. Trabajo Activo y Planificado

### Bloque A — Benchmarks Reales y Release Oficial

| ID | Bloque | Estado | Objetivo y criterio de cierre | Referencias |
| :--- | :--- | :---: | :--- | :--- |
| **P2-1** | **Benchmarks Reales `Auto (3 en 1)`** | `EN_PROGRESO` | `smollm2-360m-instruct-q8` completado (22 registros). Siguiente: `qwen2.5-0.5b-chat-q4` y `qwen2.5-3b-chat-q4`. | [`BENCHMARKS/README.md`](BENCHMARKS/README.md) · [`ADR-030`](DECISIONES/ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md) |
| **P3-3** | **GPU Dedicada (`IDEA-003`) y Release Oficial `v0.2.0`** | `PENDIENTE` | Ejecutar [`bench_perfiles_cd_gpu.py`](../herramientas/bench_perfiles_cd_gpu.py) en GPU dedicada y publicar release oficial. | [`IDEA-003`](IDEAS/PLANIFICADAS/IDEA-003-medicion-perfiles-cd-gpu-dedicada.md) · [`release.yml`](../.github/workflows/release.yml) |

---

### Bloque B — Modo Servidor de Inferencia Dedicado y Perfiles (`ADR-033`)

| ID | Bloque | Estado | Objetivo y criterio de cierre | Referencias |
| :--- | :--- | :---: | :--- | :--- |
| **P6-1** | **Presupuesto RAM universal (`Pesos + KV + Margen SO`) y Gates de admision por modo** | `PLANIFICADO` | Prohibir en `config.db`/Web UI la asignacion de modelos o `ctx_size` que superen la RAM fisica real o no alcancen la puntuacion minima exigida por modo (`guarida-potente`, `guarida-chat`, `guarida-rapido` puro e hibrido dual). | [`ADR-033`](DECISIONES/ADR-033-modo-servidor-inferencia-y-perfiles.md) |
| **P6-2** | **Seleccion automatica por ranking y configurador final "Servidor de Inferencia" en Web UI** | `PLANIFICADO` | Ultimo paso en la Web que selecciona por defecto el `#1` del ranking valido por modo, permite ajustar temperatura/prompt madre/contexto y guarda `perfil_servidor` en `config.db`. | [`ADR-033`](DECISIONES/ADR-033-modo-servidor-inferencia-y-perfiles.md) |
| **P6-3** | **Subcomando `guarida serve`, router hibrido A+B (`guarida-rapido`) y `cierre_inactividad=False`** | `PLANIFICADO` | Arranque ligero sin SPA ni embeddings (salvo RAG activo), sin cierre por inactividad, con enrutado hibrido A+B sin reescritura de salida del potente cuando pase los gates duales. | [`ADR-033`](DECISIONES/ADR-033-modo-servidor-inferencia-y-perfiles.md) |
| **P6-4** | **Sincronizacion multi-alias en OpenCode (`guarida-rapido`, `guarida-chat`, `guarida-potente`)** | `PLANIFICADO` | Exponer los 3 perfiles directamente en `opencode.json` desde `opencode_integrator.py` con cero recargas dentro de un mismo turno. | [`ADR-033`](DECISIONES/ADR-033-modo-servidor-inferencia-y-perfiles.md) · [`opencode_integrator.py`](../src/guarida_manager/opencode_integrator.py) |

---

### Bloque C — Evolucion `GuarIdA Local Worker` (Etapas 2–5)

| Etapa | Bloque | Estado | Referencia |
| :--- | :--- | :---: | :--- |
| **Etapa 2** | Inteligencia Local (`worker/slm_profiles.py` sobre `CoordinadorCPU` + escalado) | `PENDIENTE` | [`LOCAL_WORKER_ROADMAP.md`](LOCAL_WORKER/LOCAL_WORKER_ROADMAP.md) |
| **Etapa 3** | Capacidades Autonomas y Autoridad Delegada (`registry`, `builder`, `evaluator`) | `PENDIENTE` | [`LOCAL_WORKER_ROADMAP.md`](LOCAL_WORKER/LOCAL_WORKER_ROADMAP.md) |
| **Etapa 4** | Memoria Operativa, `ExecutionCache` y Proactividad (`VigilanteArchivosProyecto`) | `PENDIENTE` | [`LOCAL_WORKER_ROADMAP.md`](LOCAL_WORKER/LOCAL_WORKER_ROADMAP.md) |
| **Etapa 5** | Ecosistema Multi-Agente, `SIL` y `BCA-Worker` | `PENDIENTE` | [`LOCAL_WORKER_ROADMAP.md`](LOCAL_WORKER/LOCAL_WORKER_ROADMAP.md) |

---

## 3. Referencias Rapidas

- **Descartado (no repetir):** Motores `DynaLM`, `mistral.rs`, `OpenVINO GenAI` y motor propio N4 ([`IDEA-009`](IDEAS/DESCARTADAS/IDEA-009-motores-alternativos-n2-n4.md)).
- **Historial completo de hitos completados:** [`docs/HISTORIAL/CHANGELOG.md`](HISTORIAL/CHANGELOG.md).

[Volver al indice principal de documentacion](README.md) · [Ver Historial (CHANGELOG)](HISTORIAL/CHANGELOG.md)
