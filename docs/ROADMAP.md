# Roadmap Vivo de GuarIdA (Pendiente y Planificado)

> **Documento vivo:** recoge unicamente las tareas **en progreso, pendientes o planificadas**. Todo lo ya implementado y verificado se registra en [`CHANGELOG.md`](HISTORIAL/CHANGELOG.md).
> **Alineado con:** [`INFORME_AUDITORIA_SEGURIDAD.md`](auditoria/INFORME_AUDITORIA_SEGURIDAD.md), [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md), [`BENCHMARKS/README.md`](BENCHMARKS/README.md) y [`LOCAL_WORKER_ROADMAP.md`](LOCAL_WORKER/LOCAL_WORKER_ROADMAP.md).

---

## 1. Foto Rapida: Donde Estamos Hoy (2026-12-13)

- **Rama activa:** `main` (`e2ea8fe`), con CI en `ubuntu-latest` y `windows-latest` ([`ci.yml`](../.github/workflows/ci.yml)).
- **Bloques ya completados (ver [`CHANGELOG.md`](HISTORIAL/CHANGELOG.md)):**
  - Prioridades 1–3 (auditoria P0/P1/P2, UX Simple/Avanzado, capa de servicios y CLI/TUI), `REM-P3`, `P2-1` (benchmarks `Auto 3-en-1` sobre `smollm2-360m`, `qwen2.5-0.5b` y `qwen2.5-3b`), `P2-3` (DAG + trazas), Prioridad 5 (`P5-1..P5-4`), **Bloque C completo (`Local Worker Etapas 1–5`)**, ejecucion controlada de comandos SO con doble puerta (usuario + SO), **Bloque D (`MSDA-1..MSDA-4`, `ADR-034`)** y **Bloque B / Prioridad 6 (`P6-1..P6-4`, `ADR-033`)**.

```mermaid
flowchart LR
    B1["COMPLETADO\nSeguridad P0-P3 · UX Simple/CLI\nP2-1 · Prioridad 5 · Comandos SO\nBloque D (ADR-034) · Prioridad 6 (ADR-033)\nLocal Worker Etapas 1-5"] --> B2["NO PRIORITARIO (FINAL)\nP3-3 GPU Dedicada + v0.2.0"]
```

---

## 2. Trabajo Activo y Planificado

### Bloque A — Release Oficial (No prioritario / Final)

| ID | Bloque | Estado | Objetivo y criterio de cierre | Referencias |
| :--- | :--- | :---: | :--- | :--- |
| **P3-3** | **GPU Dedicada (`IDEA-003`) y Release Oficial `v0.2.0`** | `NO PRIORITARIO` | Ejecutar [`bench_perfiles_cd_gpu.py`](../herramientas/bench_perfiles_cd_gpu.py) en GPU dedicada y publicar release oficial al cierre de los bloques prioritarios. | [`IDEA-003`](IDEAS/PLANIFICADAS/IDEA-003-medicion-perfiles-cd-gpu-dedicada.md) · [`release.yml`](../.github/workflows/release.yml) |

---

### Cartera de Futuras Extensiones Planificadas (`ADR-035..ADR-069`)

| Linea | ADRs incluidos | Estado | Objetivo principal | Referencia |
| :--- | :--- | :---: | :--- | :--- |
| **Catalogo, RAG y Modelos** | `ADR-035`, `036`, `039`, `040`, `044`, `045`, `058`, `060` | `PLANIFICADO` | Catalogo multidominio + BYOT, auditoria ENS/AI Act, `Bonsai`/`abliterated`, `Qwen3-Reranker`, ingesta web/intranet BFS, OCR/diff documental e investigacion multi-fuente. | [`DECISIONES/README.md`](DECISIONES/README.md) |
| **Seguridad Avanzada** | `ADR-047`..`055` | `PLANIFICADO` | Security Core + Zero Trust, integridad continua memoria/RAG, defensa MCP multi-agente, SBOM/`pip-audit`, DLP + *egress allowlist*, snapshots cifrados, agilidad PQC NIST, Red Team y *kill-switch*. | [`DECISIONES/README.md`](DECISIONES/README.md) |
| **Agentes y Capability Factory** | `ADR-037`, `041`, `042`, `043`, `056`, `057`, `059`, `061`..`063` | `PLANIFICADO` | Drivers A/B, wrappers `CLI-Anything`, ontologia semantica, `Open Code Review`, `BrowserGuard`/Playwright, memoria multicapa, autoevaluacion A/B, instalador SHA-256, federacion A2A y widgets MSDA. | [`DECISIONES/README.md`](DECISIONES/README.md) |
| **Extensiones y UX Opt-In** | `ADR-038`, `046`, `064`..`069` | `PLANIFICADO` | Interoperabilidad medica `SIL` (`FHIR`/`RxNorm`), buzon anonimo, Hub MCP, conectores Datos/DevOps/SysAdmin, packs sectoriales MSDA, accesibilidad WCAG y vision determinista opcional. | [`DECISIONES/README.md`](DECISIONES/README.md) |

---

## 3. Referencias Rapidas

- **Descartado (no repetir):** Motores `DynaLM`, `mistral.rs`, `OpenVINO GenAI` y motor propio N4 ([`IDEA-009`](IDEAS/DESCARTADAS/IDEA-009-motores-alternativos-n2-n4.md)).
- **Historial completo de hitos completados:** [`docs/HISTORIAL/CHANGELOG.md`](HISTORIAL/CHANGELOG.md).

[Volver al indice principal de documentacion](README.md) · [Ver Historial (CHANGELOG)](HISTORIAL/CHANGELOG.md)
