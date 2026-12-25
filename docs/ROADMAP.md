# Roadmap Vivo de GuarIdA (Pendiente y Planificado)

> **Documento vivo:** recoge unicamente las tareas **en progreso, pendientes o planificadas**. Todo lo ya implementado y verificado se registra en [`CHANGELOG.md`](HISTORIAL/CHANGELOG.md).
> **Alineado con:** [`INFORME_AUDITORIA_SEGURIDAD.md`](auditoria/INFORME_AUDITORIA_SEGURIDAD.md), [`PLAN_REMEDIACION.md`](auditoria/PLAN_REMEDIACION.md), [`BENCHMARKS/README.md`](BENCHMARKS/README.md) y [`LOCAL_WORKER_ROADMAP.md`](LOCAL_WORKER/LOCAL_WORKER_ROADMAP.md).

---

## 1. Foto Rapida: Donde Estamos Hoy (2026-12-25)

- **Rama activa:** `main` (`6eb5d0a`), con CI en `ubuntu-latest` y `windows-latest` ([`ci.yml`](../.github/workflows/ci.yml)).
- **Bloques ya completados (ver [`CHANGELOG.md`](HISTORIAL/CHANGELOG.md)):**
  - Prioridades 1–3, `REM-P3`, `P2-1`, `P2-3`, Prioridad 5, **Bloque C completo (`Local Worker Etapas 1–5`)**, comandos SO con doble puerta, **Bloque D (`ADR-034`)**, **Bloque B / Prioridad 6 (`ADR-033`)**, **`IDEA-101` (16 especialidades + almacen SQLite)** y **Tandas 11–44 de separacion estructural** (`styles.css`: `4,050 -> 1,111`, `app.js`: `7,213 -> 3,534`, `server.py`: `8,055 -> 5,001`, **149** `except Exception: pass` silenciosos eliminados).

```mermaid
flowchart LR
    B1["COMPLETADO\nTandas 11-44: Separacion estructural\ny 149 except silenciosos eliminados"] --> U0["U0: Verificador Unico\nherramientas/verificar_todo.py"]
    U0 --> U1["U1: Constantes\ncomun/constantes.py + .env.example"]
    U1 --> U2["U2: Unificacion CSS\ntokens.css + styles.css"]
    U2 --> U3["U3: Refactor JS\nbindAsyncAction + wireActions"]
    U3 --> U4["U4: Unificacion Python\nSQL repos + lotes"]
    U4 --> U5["U5: Regresion Total\ny Prueba Humana"]
    U5 --> B2["FINAL\nP3-3 GPU Dedicada + v0.2.0"]
```

---

## 2. Trabajo Activo y Planificado

### Bloque U — Unificacion Arquitectonica y Verificacion Automatica ([`IDEA-102`](IDEAS/PLANIFICADAS/IDEA-102-plan-maestro-unificacion-y-verificacion.md))

| Fase | Estado | Objetivo y criterio de cierre |
| :--- | :---: | :--- |
| **U0** | `COMPLETADO` | Bateria unica `herramientas/verificar_todo.py` (deps + Python + JS syntax/runtime + CSS + HTML/DOM + static + HTTP payloads + `--browser`) |
| **U1** | `COMPLETADO` | Fuente unica `comun/constantes.py` + `comun/dependencias.py` + `.env.example` + `/api/config/constantes` + `js/lib/config_ui.js` + cableado en capa `web/` |
| **U2** | `COMPLETADO` | Unificacion visual en `css/tokens.css` (114 reemplazos en 11 CSS; `49 -> 0` `border-radius` literales, `hex 182->151`, `rgba 214->180`) |
| **U3** | `COMPLETADO` | Helpers declarativos `bindAsyncAction` / `bindClickMap` en `js/lib/api_ui.js`, extraccion de `js/feedback_ui.js` (`app.js` baja a `3,388` lin., `-53.0%`) y tests funcionales en `js_runtime` |
| **U4** | `COMPLETADO` | Repositorio SQL `comun/repositorio_sql.py`, lotes extraidos y `web/server.py` baja a `4,900` lin. (`-39.2%`) |
| **U5** | `COMPLETADO` | Regresion ejecutada (505 tests: 5 corregidos por rutas modulares, 0 regresiones reales de logica), **1.592/1.592 enlaces `docs/` validos (`0` rotos)** y checklist de validacion humana lista |

### Bloque A — Release Oficial (No prioritario / Final)

| ID | Bloque | Estado | Objetivo y criterio de cierre | Referencias |
| :--- | :--- | :---: | :--- | :--- |
| **P3-3** | **GPU Dedicada (`IDEA-003`) y Release Oficial `v0.2.0`** | `NO PRIORITARIO` | Ejecutar [`bench_perfiles_cd_gpu.py`](../herramientas/bench_perfiles_cd_gpu.py) en GPU dedicada y publicar release oficial al cierre de los bloques prioritarios. | [`IDEA-003`](IDEAS/PLANIFICADAS/IDEA-003-medicion-perfiles-cd-gpu-dedicada.md) · [`release.yml`](../.github/workflows/release.yml) |

> **Nota:** Todas las lineas de extensiones (`ADR-035`..`ADR-069`: Catalogo/RAG/Modelos, Seguridad Avanzada, Agentes/Capability Factory y Extensiones/UX Opt-In) han sido implementadas y verificadas (ver [`CHANGELOG.md`](HISTORIAL/CHANGELOG.md) y [`DECISIONES/README.md`](DECISIONES/README.md)).

---

## 3. Referencias Rapidas

- **Descartado (no repetir):** Motores `DynaLM`, `mistral.rs`, `OpenVINO GenAI` y motor propio N4 ([`IDEA-009`](IDEAS/DESCARTADAS/IDEA-009-motores-alternativos-n2-n4.md)).
- **Historial completo de hitos completados:** [`docs/HISTORIAL/CHANGELOG.md`](HISTORIAL/CHANGELOG.md).

[Volver al indice principal de documentacion](README.md) · [Ver Historial (CHANGELOG)](HISTORIAL/CHANGELOG.md)
