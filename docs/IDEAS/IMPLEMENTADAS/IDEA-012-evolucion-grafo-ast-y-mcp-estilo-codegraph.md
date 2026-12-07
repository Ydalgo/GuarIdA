# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Evolución del grafo AST local y servidor MCP con capacidades de CodeGraph (Tree-sitter, watcher en vivo, exploración 1-turno, blast radius e instalador multi-agente)
- **Identificador:** IDEA-012
- **Fecha de propuesta:** 2026-12-04
- **Estado:** Implementada (ver [`ADR-028`](../../DECISIONES/ADR-028-evolucion-grafo-ast-y-mcp-codegraph.md))
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** RAG / Grafo AST (`arbol_nodos.py`, `proyectos.py`), Servidor MCP (`mcp/server.py`), Integraciones CLI/IDE (`opencode_integrator.py`), Herramientas de benchmark (`herramientas/`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Análisis comparativo entre la arquitectura actual de GuarIdA y el proyecto open-source **CodeGraph** (`colbymchenry/codegraph`), difundido como capa de contexto local para agentes de programación con IA (Claude Code, Codex CLI, Cursor, OpenCode, Gemini CLI).

**¿Qué necesidad o mejora aborda?**

GuarIdA ya dispone de grafo AST persistente en `proyecto_grafo.db` (`CONTIENE`, `IMPORTA`, `HEREDA_DE`, `LLAMA_A`), consultas recursivas `WITH RECURSIVE`, compresión BPE y un servidor MCP local (`ServidorMCPGuarida`) con 8 herramientas. Sin embargo, presenta seis brechas operativas frente a CodeGraph:

1. El parsing AST real está limitado a Python (`ast`); el resto de lenguajes usa `fragmentar_codigo_generico` (chunking de texto sin aristas reales).
2. No existe un *file watcher* nativo en segundo plano para actualizar el grafo al guardar archivos (solo re-escaneo incremental manual o invalidación bajo demanda por `mtime` en `verificar_cambios_y_prefetch_proyecto`).
3. El servidor MCP expone 8 herramientas separadas, obligando al agente cliente a realizar múltiples rondas de llamadas y consumir tokens extra en definiciones.
4. `guarida_expandir_grafo_ast` navega dependencias entrantes/salientes, pero no calcula *blast radius* (impacto transitivo), detección de código muerto ni clústeres/ciclos.
5. `opencode_integrator.py` configura únicamente el proveedor OpenAI-compatible en `opencode.json`, pero no registra el servidor `guarida-mcp` ni cubre otros clientes MCP (Claude Code, Codex CLI, Cursor, Gemini CLI).
6. No existe un benchmark A/B reproducible que mida el ahorro real de tokens y llamadas a herramientas de un agente externo usando `guarida-mcp` frente a exploración tradicional (`grep`/`read`).

## 3. Descripción de la propuesta

Ampliar de forma incremental el subsistema de grafo AST y MCP de GuarIdA en seis bloques independientes:

1. **Parsing AST multi-lenguaje con `tree-sitter` (opcional y progresivo):** Integrar gramáticas Tree-sitter para JS/TS, Go, Rust, C/C++ y otros lenguajes soportados, manteniendo `ast` de Python y `fragmentar_codigo_generico` como respaldo sin dependencias obligatorias.
2. **File Watcher nativo con debounce e indexación delta:** Añadir un observador de sistema de archivos (`ReadDirectoryChangesW` en Windows, `inotify` en Linux, `FSEvents` en macOS o `watchdog`) con ventana de debounce (~300 ms) que reindexe únicamente el archivo modificado en `proyecto_grafo.db`.
3. **Herramienta MCP consolidada `guarida_explorar`:** Exponer una herramienta única de exploración en 1 turno que, dada una consulta o símbolo, devuelva código fuente exacto con números de línea, cadena de llamadas (*call paths*) y resumen de impacto, reduciendo el número de turnos y el coste de contexto del agente.
4. **Análisis estructural sobre `proyecto_grafo.db`:**
   - **Blast radius:** cálculo de impacto transitivo (módulos, callers y tests afectados) y nivel de riesgo antes de refactorizar.
   - **Código muerto / huérfano:** detección de símbolos sin aristas entrantes desde puntos de entrada reales (distinguiendo uso exclusivo en `tests/`).
   - **Comunidades y ciclos:** detección de dependencias circulares y clústeres fuertemente acoplados.
5. **Instalador MCP multi-agente (`guarida mcp install` / `init`):** Extender la lógica de `opencode_integrator.py` y el CLI/Web UI para registrar de forma no destructiva (con backup `.bak`) el servidor `guarida-mcp` en OpenCode, Claude Code, Codex CLI, Cursor y Gemini CLI.
6. **Benchmark A/B de agentes MCP:** Crear un script en `herramientas/` que ejecute tareas controladas de exploración y análisis de impacto midiendo tokens consumidos, número de llamadas a herramientas y latencia con MCP activo vs. desactivado.

## 4. Beneficios esperados

- **Ahorro de tokens y turnos en agentes externos:** Reducción significativa de llamadas exploratorias (`read`/`grep`/`glob`) al entregar contexto estructural completo en una sola consulta `guarida_explorar`.
- **Soporte real para repositorios políglotas:** Grafos de llamadas e importaciones reales también en proyectos JS/TS, Go, Rust o mixtos (incluido el propio frontend JS + backend Python de GuarIdA).
- **Índice siempre actualizado:** Eliminación de resultados obsoletos entre ediciones sin necesidad de re-indexar manualmente todo el proyecto.
- **Refactorizaciones más seguras:** Visibilidad inmediata del radio de afectación (*blast radius*) y detección de código huérfano o ciclos antes de modificar código.
- **Adopción inmediata (Zero-friction):** Registro automático de `guarida-mcp` en los principales asistentes CLI/IDE del usuario, manteniendo el principio 100 % local y offline-first.

## 5. Riesgos, coste y dependencias

- **Dependencias nativas opcionales:** `tree-sitter` y `watchdog` requieren ruedas compiladas compatibles con el Python embebido (`runtime/python/` en Windows); deben tratarse como dependencias opcionales con fallback limpio a `ast` + polling/escaneo bajo demanda.
- **Consumo de CPU/I/O en repositorios grandes:** Un *file watcher* sin filtros estrictos puede dispararse con carpetas ignoradas (`node_modules/`, `.git/`, `datos/`, `compilaciones/`); requiere respetar `.gitignore` y exclusiones de seguridad de `proyectos.py`.
- **Compatibilidad de esquemas MCP externos:** Cada cliente (OpenCode, Claude Code, Codex, Cursor) usa rutas y formatos de configuración distintos que evolucionan con el tiempo; es imprescindible fusión no destructiva con backup `.bak` y validación estricta.
- **Complejidad técnica estimada:** Media-Alta en conjunto, pero altamente modularizable en fases independientes.

## 6. Alternativas o enfoques posibles

1. **Integrar el binario externo de `codegraph` (`npx @colbymchenry/codegraph`) como subproceso en `binarios/`:** Descartado como vía principal porque requeriría Node.js en tiempo de ejecución, duplicaría la base SQLite (`code-graph.db` vs. `proyecto_grafo.db`) y perdería la integración nativa con la caché vectorial, la sanitización `<private>`/RGPD y la memoria declarativa de GuarIdA.
2. **Implementación nativa por fases dentro de GuarIdA (Enfoque elegido):**
   - **Fase A (cero dependencias nuevas):** Herramienta `guarida_explorar` + *blast radius* + detección de código muerto/ciclos sobre el SQLite actual de `proyecto_grafo.db` + instalador MCP multi-agente.
   - **Fase B (dependencias opcionales):** `tree-sitter` multi-lenguaje + *file watcher* con debounce + benchmark A/B en `herramientas/`.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Aprobación para abrir ADR de diseño (recomendado iniciar por la Fase A: `guarida_explorar`, análisis de impacto sobre SQLite e instalador MCP multi-agente) con pruebas unitarias en `tests/test_proyectos.py` y `tests/test_mcp.py` (o equivalente).
- **Referencias vinculadas:**
  - Artículo de referencia: *Qué es CodeGraph: grafo local de código, instalación, uso y pruebas con Claude/Codex* (`knightli.com`, 2026-05-23) y repositorio `colbymchenry/codegraph`.
  - Módulo afectado: [`docs/MODULOS/proyectos_rag_y_grafo_ast.md`](../../MODULOS/proyectos_rag_y_grafo_ast.md)
  - Decisiones relacionadas: [`ADR-012`](../../DECISIONES/ADR-012-arquitectura-persistencia-grafo-ast-y-vlm.md), [`ADR-020`](../../DECISIONES/ADR-020-integracion-automatizada-opencode.md)
