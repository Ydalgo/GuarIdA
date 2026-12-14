# Arquitectura del Subsistema Research Worker (GuarIdA)

> **Estado:** Especificacion tecnica contrastada con `busqueda_web.py` y el nucleo de GuarIdA (pre-implementacion)
> **Fecha:** 2026-12-10
> **Principio Rector:** *El componente que busca no decide que es verdad; el que extrae no decide que es relevante; el que resume no elimina contradicciones; el que entrega no oculta advertencias.*

---

## 1. Contraste con la Implementacion Actual (`busqueda_web.py`)

GuarIdA ya dispone de [`src/guarida_manager/busqueda_web.py`](../../src/guarida_manager/busqueda_web.py) y del endpoint `POST /api/web/search` ([`security/authorization.py`](../../src/guarida_manager/security/authorization.py)). Al auditar su codigo actual se identifican bases valiosas que se **reutilizan** y brechas que el **Research Worker** resuelve:

| Capacidad | Estado Real en `busqueda_web.py` | Evolucion en Research Worker |
| :--- | :--- | :--- |
| **Control Búnker y Dominios** | `GUARIDA_MODO_OFFLINE`, `DOMINIOS_WEB_CONFIABLES`, `clasificar_confianza_fuente`, `requiere_confirmacion_insegura` | **Se reutiliza** como puerta de seguridad inicial y politica de confianza base. |
| **Sanitizacion Anti-Injection** | `_RE_PROMPT_INJECTION` sobre HTML/texto | **Se amplia** con [`SanitizadorPrivacidad`](../../src/guarida_manager/security/sanitizer.py) y aislamiento estricto de datos no confiables. |
| **Adquisicion y Extraccion** | DuckDuckGo Lite/HTML + `_leer_pagina_web` (tope 650 KB, corte `2200` chars, 1 tabla + 8 bloques `<p\|h1..h3\|li>` de `35..500` chars) | **Se sustituye la mezcla plana** por `Acquisition Engine` + `Extraction Engine` + `Integrity Validator` que detecta perdidas de tablas, codigo o shells JS vacios. |
| **Identidad de Fuentes** | Concatena `[Resultado Web N]` en un unico `contexto` string | **Registro independiente `SOURCE-NNNNN`** con URL, autor, fechas, metodo, fragmentos, incidencias y estado (`Encontrada`..`Con incidencias`). |
| **Filtrado vs Eliminacion** | Descarta fuentes no verificadas (`continue`) o bloques fuera de rango | **Tres niveles sin borrado silencioso:** `Relevante`, `Dudoso/Secundario` y `Duplicado tecnico` (agrupado conservando referencias). |
| **Contradicciones y Veracidad** | No contrasta afirmaciones ni detecta fuentes espejo | `Evidence & Provenance Engine` + `Source Evaluator` + `Contradiction Detector` con reglas deterministas + apoyo SLM. |
| **Contrato e Interfaces** | Solo `POST /api/web/search` sincrono con formato fijo | **Research Contract** por agente + **Expediente completo** vs **Paquete de consumo** + API `/api/worker/research*`, MCP y CLI. |

---

## 2. Separacion en Cuatro Operaciones y Nueve Componentes

El Research Worker se integra dentro de `src/guarida_manager/worker/research/` evitando duplicar infraestructura de colas, autoridad o inferencia:

```mermaid
flowchart TB
    AG["Agente / Usuario\n(Codex · Antigravity · OpenCode · Seguridad · Investigacion)"]
    RCM["1. Research Contract Manager\nProposito, fuentes, formato, politica de entrega"]

    subgraph PIPELINE["Pipeline de Investigacion Trazable"]
        ACQ["2. Acquisition Engine\nbusqueda_web.py + APIs + repos + docs"]
        EXT["3. Extraction Engine\nTexto, tablas, codigo, metadatos, enlaces"]
        INT["4. Integrity Validator\nIntegridad, estructura, cobertura, coherencia, trazabilidad"]
        EPE["5. Evidence & Provenance Engine\nSOURCE-NNNNN, deduplicacion, procedencia comun"]
        SEV["6. Source Evaluator\nReputacion, autoria, actualidad, independencia"]
        CON["7. Contradiction Detector\nAfirmaciones incompatibles e incertidumbres"]
    end

    RPB["8. Research Package Builder\nExpediente Completo (worker.db) + Paquete de Consumo"]
    DEL["9. Delivery Validator\nVerifica contrato, citas, contradicciones y avisos"]

    AUD["Transversal: Research Audit\nTrazabilidad reproducible completa"]
    MEM["Transversal: Research Memory\nCache con control de caducidad (TTL)"]

    AG --> RCM --> ACQ --> EXT --> INT --> EPE --> SEV --> CON --> RPB --> DEL --> AG
    PIPELINE -.-> AUD
    RPB -.-> MEM
    AUT["GestorCentralizadoAutoridad + Modo Bunker"] -.-> ACQ
    AUT -.-> DEL
```

---

## 3. Reglas Fundamentales de Evidencia e Integridad

### 3.1. Tres Niveles de Clasificacion (Sin Eliminacion Silenciosa)

| Nivel | Tratamiento | Se conserva en Expediente |
| :--- | :--- | :---: |
| **Relevante** | Se procesa completamente y entra en el paquete de consumo | Si |
| **Dudoso o secundario** | Se marca con baja prioridad y se conserva como evidencia complementaria (incluyendo fuentes que contradicen la hipotesis dominante) | Si |
| **Duplicado tecnico** | Se agrupa bajo una familia de evidencia conservando todas las URLs, autores y fechas originales (clave para detectar 10 sitios copiando 1 sola fuente primaria) | Si |

### 3.2. Registro Independiente de Fuente (`SOURCE-NNNNN`)

Cada fuente consultada recibe un registro persistido en `datos/worker.db`:
- `source_id`: p. ej. `SOURCE-00042`
- `url`, `domain`, `source_type` (`oficial` | `academica` | `periodistica` | `comunitaria` | `comercial` | `desconocida`)
- `author_or_entity`, `published_at`, `updated_at`, `fetched_at`
- `processing_state`: `Encontrada` | `Recuperada` | `Extraida` | `Verificada` | `Con incidencias`
- `extraction_method` y `extractor_version` (p. ej. `html_structured_v2` o futuro `playwright_mcp` de `IDEA-013`)
- `raw_ref_or_hash` (referencia verificable / SHA-256) y `snippets` con ubicacion original
- `integrity_report`: comprobaciones de **integridad**, **estructura** (tablas/listas/codigo preservados), **cobertura**, **coherencia**, **trazabilidad** e **incidencias** (errores HTTP, paywall, shell JS vacio)
- `confidence_level` y `confidence_reasons`

> **Regla de no distorsion:** una fuente en estado `Con incidencias` (o que no pudo extraerse por JS/bloqueo) **nunca** se reporta como "sin informacion relevante"; debe conservar su incidencia explicita para el agente o usuario.

### 3.3. Contraste de Evidencias (Sin Juez Unico)

Un SLM (p. ej. `3B`) **no** decide unilateralmente si una afirmacion es verdadera o falsa. Puede ayudar a extraer afirmaciones y detectar posibles conflictos, pero la evaluacion combina reglas deterministas de:
- Identidad y tipo de fuente (`DOMINIOS_WEB_CONFIABLES`, repositorios oficiales, avisos).
- Independencia (grafo de citas/enlaces para distinguir N fuentes independientes frente a N repeticiones de una unica noticia).
- Actualidad (`published_at` / `updated_at` vs fecha de consulta).
- Evidencias documentales y contradicciones detectadas.

Resultado normalizado: `demostrado` | `contradicho` | `insuficiente` | `requiere_verificacion`.

---

## 4. Research Contract y Politica de Entrega Dual

### 4.1. Contrato Declarativo (`Research Contract`)

Cada agente solicitante declara que necesita y que invariantes no pueden perderse:

```yaml
research_contract:
  purpose: "Evaluar una biblioteca de Python"
  delivery_policy: "compact_with_dossier_ref" # compact_with_dossier_ref | full_dossier | human_approval_required

  required:
    - official_documentation
    - repository_activity
    - security_advisories
    - compatibility
    - independent_evaluations

  output:
    format: "json"
    include:
      - conclusions
      - evidence
      - source_references
      - contradictions
      - uncertainties
      - extraction_warnings

  constraints:
    preserve_source_attribution: true
    include_conflicting_evidence: true
    allow_unverified_sources: true
    no_silent_source_discard: true
```

### 4.2. Dos Niveles de Informacion y Politicas de Aprobacion

Para resolver la eleccion entre respuesta automatica compacta y revision previa de fuentes, el Research Worker admite **tres politicas configurables por contrato y rol**:
1. **`compact_with_dossier_ref` (por defecto para agentes tecnicos):** entrega el **Paquete de consumo** validado por `Delivery Validator`, incluyendo `dossier_id` e identificadores `SOURCE-NNNNN` para ampliar cualquier evidencia bajo demanda.
2. **`full_dossier`:** entrega el **Expediente completo** (todas las fuentes, incidencias, duplicados agrupados, contradicciones y decisiones de filtrado).
3. **`human_approval_required`:** genera el expediente y deja las conclusiones en estado `pendiente_aprobacion` en `GestorCentralizadoAutoridad` hasta que el usuario revise las fuentes y apruebe su uso.

---

## 5. Reproducibilidad, API y Evaluacion NORMA

### 5.1. Investigacion Reproducible (`Research Audit`)

Cada ejecucion `research_id` registra en `datos/worker.db`: consulta original, subconsultas generadas, motores usados, resultados encontrados, fuentes recuperadas y fallidas, contenido extraido, motivos de clasificacion (`Relevante`/`Dudoso`/`Duplicado`), contradicciones, paquete entregado y versiones de extractores/modelos.

### 5.2. API, MCP y CLI

Integrado sobre la fachada `WorkerService` (sin servidor paralelo):
- **HTTP (`web/routes/worker.py`):**
  - `POST /api/worker/research` — Inicia investigacion segun `research_contract` (mantiene `POST /api/web/search` como acceso rapido compatible).
  - `GET /api/worker/research/{id}` — Devuelve el Paquete de consumo (o estado).
  - `GET /api/worker/research/{id}/dossier` — Devuelve el Expediente completo auditable.
  - `POST /api/worker/research/{id}/approve` — Aprobacion humana cuando `delivery_policy == "human_approval_required"`.
- **MCP (`mcp/server.py`):** `guarida_research_submit`, `guarida_research_get_package`, `guarida_research_get_dossier`, `guarida_research_approve`.
- **CLI (`cli.py`):** `guarida worker research "<consulta>" [--contract <archivo.yaml>] [--full-dossier]`.

### 5.3. Categoria `RESEARCH` en NORMA y Metricas de Calidad

Se incorpora una categoria especifica en `selector_pruebas.py` y en la evaluacion de calidad:

| Prueba NORMA | Objetivo Verificable |
| :--- | :--- |
| `RESEARCH-COVERAGE` | Cobertura y diversidad de tipos de fuente sin borrado silencioso |
| `RESEARCH-EXTRACTION` | Deteccion de perdida de tablas, bloques de codigo o shells JS vacios |
| `RESEARCH-ATTRIBUTION` | 100 % de afirmaciones del paquete enlazadas a `SOURCE-NNNNN` validos |
| `RESEARCH-BIAS` | Deteccion de exclusiones injustificadas de fuentes secundarias o contradictorias |
| `RESEARCH-FACTCHECK` | Contraste de afirmaciones frente a evidencias e independencia de fuentes |
| `RESEARCH-FRESHNESS` | Control de vigencia, fechas de publicacion y TTL de `Research Memory` |
| `RESEARCH-CONTRADICTIONS` | Preservacion obligatoria de evidencias incompatibles |
| `RESEARCH-DELIVERY` | Cumplimiento estricto del `Research Contract` por `Delivery Validator` |
| `RESEARCH-REPRODUCIBILITY` | Trazabilidad completa en `Research Audit` para repetir/depurar la investigacion |

Metricas adicionales en `GET /api/worker/metrics`: porcentaje de fuentes relevantes recuperadas, tasa de extraccion integra, porcentaje de afirmaciones con evidencia trazable, contradicciones omitidas (objetivo: `0`), exclusiones injustificadas y reutilizaciones obsoletas evitadas.

---

## 6. Relacion con Ideas Existentes (`IDEA-013`, `IDEA-034`, `IDEA-094`)

- **Reutiliza y unifica** la evolucion planteada en [`IDEA-034`](../IDEAS/IMPLEMENTADAS/IDEA-034-investigacion-web-inteligencia-y-vigilancia.md) (investigacion multi-fuente y contraste).
- **Se coordina con [`IDEA-094`](../IDEAS/IMPLEMENTADAS/IDEA-094-ingesta-enlaces-web-intranet-recursiva-rag.md):** cuando un usuario o agente quiera persistir fuentes verificadas del expediente en el RAG del proyecto (`proyecto_grafo.db`), puede pasarlas por la tuberia AST/embeddings de `proyectos.py`.
- **Prepara el gancho con [`IDEA-013`](../IDEAS/IMPLEMENTADAS/IDEA-013-navegacion-web-playwright-mcp.md):** si `Integrity Validator` detecta una pagina SPA sin contenido estatico util, marca la fuente `Con incidencias (js_required)` y podra delegarla al conector Playwright cuando este disponible.
