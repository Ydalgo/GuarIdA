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

## 3. Bloque E — Ecosistema de Capacidades Propias y Mejora Integral de GuarIdA

> **Criterio rector (enfoque hibrido):** estudiar referencias externas de calidad para extraer principios verificables, **no** acumular 50 skills genericas ni duplicar reglas normativas en decenas de `SKILL.md`. Separar tres capas: **Universal** (ingenieria, seguridad, testing, evidencias), **Especializada** (agentes, gobernanza, credenciales, contexto, ciberseguridad) y **Operativa** (`SKILL.md` ligeros de activacion).

```mermaid
flowchart LR
    E0["E0: Puesta a punto\nPlaywright + SNYK_TOKEN"] --> E1["E1: UI/UX\n10 fases + modo facil"]
    E1 --> E2["E2: E2E Real\nPlaywright + SSE + logs"]
    E0 --> E3["E3: Seguridad\nFases 7 (Bunker) y 10 (Tunel)"]
    E2 --> E4["E4: Grafo AST y RAG\nGraphify / Archify / MCP"]
    E3 --> E5["E5: Mantenibilidad\nmodern-python + Ponytail"]
    E4 --> E6["E6: Capacidades Propias\n6 modulos de GuarIdA"]
    E5 --> E6
```

### 3.1. Paso a Paso Detallado para `GuarIdA`

| Fase | Estado | Paso concreto / Alcance en `GuarIdA` | Herramientas / Referencias | Criterio de cierre |
| :--- | :---: | :--- | :--- | :--- |
| **E0** | `COMPLETADO` | **Puesta a punto de herramientas locales:** (1) `playwright-cli` operativo fuera del sandbox (`0.1.27`); (2) `SNYK_TOKEN` y `uv` (`0.14.0`) configurados en variables de usuario de Windows; (3) escaner local determinista incremental con cache SHA-256 (`herramientas/escanear_agentes_local.py`, excluyendo directorios temporales `.tmp` y manejando `OSError` de lectura) para auditar `SKILL.md` y configs MCP sin quemar cuota diaria de Snyk (con `--snyk-new --max-snyk N` solo para archivos nuevos/modificados); (4) integracion futura del motor completo en **`AntiFugas`** (`seguridad_mcp`). | `@playwright/cli 0.1.27`, `herramientas/escanear_agentes_local.py`, `snyk-agent-scan 0.7.5` (opcional) | **Cerrado (2026-12-29):** escaner local en verde (`40` objetivos reales, `0` hallazgos, `ok: true`) y `playwright-cli` con `0` errores JS / `0` advertencias en `/` y `/facil`. |
| **E1** | `COMPLETADO` | **Auditoria y pulido UI/UX (libro web de 10 fases + modo facil):** inspeccionar `src/guarida_manager/web/static/` (`index.html`, `app.js`, `styles.css`, `css/tokens.css`, `css/`, `js/`, `facil.*`). Revisar jerarquia visual, contraste, tipografia, accesibilidad, estados vacios/de error y consistencia entre fases sin anadir frameworks ni romper el enfoque 100% offline/ligero. *(Solo consultar `Hallmark` si se plantea un rediseno desde cero.)* | Plugin `diseno-ui` (`ui-ux-pro-max`, `impeccable`) | **Cerrado (2026-12-29):** 6 fallos criticos de contraste WCAG 2.1 en tema claro (`1.09:1`–`1.52:1`) corregidos con tokens segregados claro/oscuro (`5.46:1`–`13.30:1`), `--muted` de `facil.css` elevado a `#4b5563` (`>= 7.05:1`), favicon SVG inline en `facil.html` y `herramientas/verificar_todo.py --skip-tests` en verde (`8/8 OK`, `10.10s`). |
| **E2** | `COMPLETADO` | **Testing E2E real en navegador:** automatizar recorridos funcionales y visuales contra `src/guarida_manager/web/server.py` (`ControladorWebGuarida`) cubriendo: (a) navegacion por las 10 fases, (b) **streaming SSE** en `POST /api/chat`, (c) consola de logs categorizados en vivo y (d) capturas en escritorio y movil. | Plugin `qa-navegador` (`playwright-cli`) + [`herramientas/e2e_playwright_cli.py`](../herramientas/e2e_playwright_cli.py) | **Cerrado (2026-12-29):** runner reproducible `herramientas/e2e_playwright_cli.py` en verde (`ok: true`, `11/11` pasos Playwright CLI, `4/4` endpoints `200 OK` incluyendo `GET /api/evaluation/b2-matrix`, `0` errores y `0` advertencias de consola en escritorio `1440×900` y móvil `390×844`). |
| **E3** | `COMPLETADO` | **Endurecimiento defensivo de Fases 7 (Privacidad/Bunker) y 10 (Tunel):** construir contexto de auditoria y revisar `src/guarida_manager/security/` (`authentication.py`, `authorization.py`, `browser_guard.py`, `guardia_ejecucion.py`, `lineas_rojas.py`, `origin_policy.py`, `prefiltro_inyeccion.py`, `recovery_integrity.py`, `sanitizer.py`, `security_core.py`, `supply_chain.py`) y `src/guarida_manager/web/tunnel.py`. Buscar defaults inseguros, *sharp edges*, fallos de politica de origen/autenticacion, integridad de descargas GGUF y riesgos de cadena de suministro. | Plugin `seguridad-auditoria` (`audit-context-building`, `sharp-edges`, `differential-review`, `supply-chain-risk-auditor`) + ref. `OWASP Cheat Sheet Series` | **Cerrado (2026-12-29):** revisados `origin_policy.py`, `authentication.py`, `authorization.py`, `browser_guard.py`, `supply_chain.py` y `web/tunnel.py`; aplicada poda de claves IP obsoletas en `authentication.py` (`>256` entradas, ventana `120s`); suite `tests/security/` **`21/21 OK` (`7.342s`)**; documentado hallazgo bajo en `origin_policy.py` (`es_peticion_https`). |
| **E4** | `COMPLETADO` | **Estudio de Grafo AST, RAG hibrido y protocolos:** contrastar `datos/proyecto_grafo.db` (`projects/arbol_nodos.py`, `projects/proyectos.py`, `indice_hibrido.py`) y las herramientas MCP frente a referencias externas (`Graphify`, `Archify`, `Superpowers`, `MCP Servers`). Evaluar mejoras de visualizacion de dependencias y descomposicion estructurada de tareas. | Referencias de estudio (`Graphify`, `Archify`, `Superpowers`, `MCP Servers`) | **Cerrado (2026-12-29):** documentado en [`ADR-072`](DECISIONES/ADR-072-estudio-grafo-ast-rag-hibrido-y-protocolos-mcp.md) con esquema verificado de `proyecto_grafo.db`, mejoras seleccionadas (`HYB2/HYB3` posicional, subgrafos Mermaid/SVG 1–2 saltos, paginacion MCP), descartes justificados y plan acotado. |
| **E5** | `COMPLETADO` | **Mantenibilidad y simplificacion Python:** auditar `src/guarida_manager/` para detectar sobre-abstracciones, helpers redundantes y oportunidades de limpieza manteniendo compatibilidad con Python embebido (`runtime/python/python.exe`). | Skill `modern-python` + principios de `Ponytail` | **Cerrado (2026-12-29):** auditoría AST sobre `src/guarida_manager/`: `206` archivos, `66,750` líneas, **`0` `except:` desnudos**; top hotspots registrados en [`capacidades_propias_guarida.md`](MODULOS/capacidades_propias_guarida.md) y `verificar_todo.py --skip-tests` en verde (`8/8 OK`). |
| **E6** | `COMPLETADO` | **Diseno de las 6 capacidades propias de `GuarIdA`:** destilar principios de E1–E5 en modulos/capacidades propias adaptadas a hardware local y permisos controlados (ver lista en 3.2). | Arquitectura propia + `NORMA` | **Cerrado (2026-12-29):** creada ficha técnica [`docs/MODULOS/capacidades_propias_guarida.md`](MODULOS/capacidades_propias_guarida.md) mapeando las 6 capacidades a módulos reales verificados, suites de prueba y métricas. |

### 3.2. Las 6 Capacidades Propias Objetivo de `GuarIdA`

1. **`orquestacion_multiagente`**: asignacion de tareas, dependencias, paralelismo y aislamiento.
2. **`politicas_autoridad`**: permisos, capacidades y limites independientes del modelo.
3. **`evaluacion_modelos`**: pruebas ciegas, conjuntos independientes, prevencion de contaminacion y metricas.
4. **`rag_hibrido`**: AST, busqueda lexica (BM25), embeddings y recuperacion contextual.
5. **`optimizacion_inferencia`**: CPU, RAM, VRAM, cuantizacion y seleccion de modelos.
6. **`seguridad_agentes`**: aislamiento, validacion de herramientas y proteccion frente a instrucciones maliciosas.

### 3.3. Estrategia Transversal del Ecosistema (5 Proyectos Interoperables)

> Los 5 proyectos conservan su propia autoridad y responsabilidad, sin acoplarse como dependencias obligatorias entre si. `NORMA` gobierna y verifica de forma determinista; `GuarIdA` ejecuta agentes bajo permisos controlados; `GTM` gestiona identidad y credenciales; `GT` mide y optimiza contexto; `AntiFugas` detecta y contiene amenazas.

| Orden | Proyecto | Referencias prioritarias a estudiar | Primeras capacidades propias a disenar |
| :---: | :--- | :--- | :--- |
| **1** | **GuarIdA** | `Superpowers`, `Anthropic Skills`, `Trail of Bits Skills`, `MCP Servers`, `Playwright CLI` | `orquestacion_multiagente`, `politicas_autoridad`, `evaluacion_modelos`, `rag_hibrido`, `optimizacion_inferencia`, `seguridad_agentes` |
| **2** | **NORMA** | `Superpowers`, `Trail of Bits Skills`, `Anthropic Skills`, `OpenSSF Scorecard`, `OpenSSF Criticality Score` | `analisis_requisitos`, `arquitectura_modular`, `seleccion_normativa`, `planificacion_dag`, `auditoria_evidencias`, `calidad_multilenguaje`, `gobernanza_licencias`, `auditoria_impacto` |
| **3** | **AntiFugas** | `Trail of Bits Skills`, `Semgrep`, `YARA Rules`, `OpenSSF Scorecard`, `OWASP Cheat Sheet Series` | `analisis_malware`, `deteccion_exfiltracion`, `auditoria_red`, `sandbox_seguro`, `auditoria_dependencias`, `analisis_archivos`, `seguridad_mcp`, `clasificacion_hallazgos` |
| **4** | **GT** | `Superpowers`, `Anthropic Skills`, `Tree-sitter`, `ccusage`, `SQLite` | `lectura_contextual`, `compresion_contexto`, `analisis_ast`, `busqueda_eficiente`, `gestion_cache`, `medicion_consumo`, `orquestacion_asincrona`, `deteccion_fugas` |
| **5** | **GTM** | `Trail of Bits Skills`, `OWASP Cheat Sheet Series`, `OpenSSF Scorecard`, `GitHub Spec Kit`, `Superpowers` | `gestion_credenciales`, `autenticacion_github`, `almacenamiento_seguro`, `autorizacion_minimo_privilegio`, `integracion_git`, `conformidad_gtm`, `auditoria_secretos` |

#### Estructura conceptual del catalogo gobernado (`CAPACIDADES/`)

```text
CAPACIDADES/
├── UNIVERSALES/      # ingenieria, arquitectura, testing, seguridad, evidencias, documentacion
├── ESPECIALIZADAS/   # agentes, gobernanza, credenciales, contexto, ciberseguridad
├── PROYECTOS/        # GUARIDA, NORMA, GTM, GT, ANTIFUGAS
└── CATALOGO/         # capacidades.json, dependencias.json, compatibilidad.json, procedencia.json, evaluaciones.json
```

Cada capacidad registrada debe documentar: identificador estable, objetivo y ambito, condiciones de activacion, entradas/salidas, dependencias, permisos requeridos, nivel de riesgo, compatibilidad con agentes, version y procedencia, pruebas de conformidad y consumo aproximado de contexto.

#### Flujo determinista de ejemplo (tarea sensible: modificar autenticacion)

```mermaid
flowchart LR
    N1["1. NORMA\npreflight"] --> G1["2. GuarIdA\nautoridad y agente"]
    G1 --> M1["3. GTM\ncredenciales autorizadas"]
    M1 --> A1["4. AntiFugas\nauditoria de seguridad"]
    A1 --> N2["5. NORMA\nverificacion final"]
    N2 --> T1["6. GT\nmedicion de eficiencia"]
```

---

## 4. Referencias Rapidas

- **Descartado (no repetir):** Motores `DynaLM`, `mistral.rs`, `OpenVINO GenAI` y motor propio N4 ([`IDEA-009`](IDEAS/DESCARTADAS/IDEA-009-motores-alternativos-n2-n4.md)).
- **Historial completo de hitos completados:** [`docs/HISTORIAL/CHANGELOG.md`](HISTORIAL/CHANGELOG.md).

[Volver al indice principal de documentacion](README.md) · [Ver Historial (CHANGELOG)](HISTORIAL/CHANGELOG.md)
