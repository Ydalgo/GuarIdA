# FICHA DE DOCUMENTACION TECNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre que es, por que existe, que alternativas hubo, que se eligio, como funciona realmente, que algoritmos usa, con que tecnologia esta hecho, que riesgos tiene, que pruebas pasa y como evoluciono.

## 1. Identificacion del componente

- **Nombre:** Evolucion del Grafo AST Local y Servidor MCP estilo CodeGraph (`IDEA-012`)
- **Identificador:** ADR-028
- **Version:** 1.0
- **Fecha de creacion:** 2026-12-07
- **Ultima modificacion:** 2026-12-07
- **Estado:** Implementado y Verificado
- **Ubicacion en el proyecto:** `src/guarida_manager/arbol_nodos.py`, `src/guarida_manager/cache.py`, `src/guarida_manager/proyectos.py`, `src/guarida_manager/vigilante_archivos.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/opencode_integrator.py`, `herramientas/bench_mcp_codegraph.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**Que problema queremos resolver?**

Aunque GuarIdA ya contaba con grafo AST en `proyecto_grafo.db` para Python y un servidor MCP local (`ServidorMCPGuarida`), presentaba brechas frente a soluciones especializadas tipo CodeGraph: falta de extraccion AST para lenguajes no Python (JS/TS, Go, Rust, C/C++, Java), ausencia de un *file watcher* con debounce, necesidad de multiples llamadas MCP para explorar un simbolo, ausencia de analisis estructural (*blast radius*, codigo muerto, ciclos) e integracion MCP limitada solo al proveedor LLM de OpenCode.

## 3. Analisis de alternativas y decisiones

- **Alternativa A:** Integrar el binario externo `@colbymchenry/codegraph` via Node.js. Descartado porque duplicaria la base SQLite (`code-graph.db` vs. `proyecto_grafo.db`), anadiria dependencia obligatoria de Node.js y perderia la integracion con la cache vectorial `mmap` y sanitizacion `<private>`/RGPD.
- **Alternativa B (Elegida):** Implementacion nativa dentro de GuarIdA en Python estandar sin dependencias obligatorias, manteniendo compatibilidad con futuras gramaticas `tree-sitter`.

## 4. Funcionamiento interno

1. **Parsing AST poliglota ([`arbol_nodos.py`](../../src/guarida_manager/arbol_nodos.py)):** `ArbolNodosCodigo.construir_desde_codigo_poliglota` extrae modulos, clases, funciones, metodos y aristas (`IMPORTA`, `HEREDA_DE`, `LLAMA_A`) para JS/TS, Go, Rust, C/C++ y Java, invocado desde [`proyectos.py`](../../src/guarida_manager/proyectos.py) al indexar `codigo_generico`.
2. **Analisis estructural en SQLite ([`cache.py`](../../src/guarida_manager/cache.py)):** `buscar_nodos_ast`, `calcular_blast_radius` (recorrido `WITH RECURSIVE` de callers/importers/tests afectados y nivel de riesgo), `detectar_codigo_muerto` y `detectar_ciclos_ast`.
3. **File watcher con debounce ([`vigilante_archivos.py`](../../src/guarida_manager/vigilante_archivos.py)):** `VigilanteArchivosProyecto` observa cambios respetando `DIRECTORIOS_IGNORADOS` con ventana de debounce configurable (300 ms por defecto).
4. **MCP consolidado ([`mcp/server.py`](../../src/guarida_manager/mcp/server.py)):** `guarida_explorar` resuelve en 1 turno busqueda hibrida, simbolos coincidentes, `call_paths` y `blast_radius`; `guarida_analizar_impacto` expone `blast_radius`, `codigo_muerto` y `ciclos`.
5. **Instalador MCP multi-agente ([`opencode_integrator.py`](../../src/guarida_manager/opencode_integrator.py)):** `sincronizar_config_opencode` registra `guarida-mcp` y `instalar_mcp_multi_agente` configura de forma no destructiva (con backup `.bak`) OpenCode, Claude Code, Codex CLI, Cursor y Gemini CLI.

## 5. Algoritmos y logica de decision

- **Blast radius transitivo:** consulta recursiva inversa `WITH RECURSIVE` sobre `relaciones_ast_grafo` filtrando aristas `LLAMA_A`, `HEREDA_DE`, `IMPORTA` y `CONTIENE`, con prevencion de ciclos mediante cadena `visitados` y clasificacion de riesgo (`bajo`, `medio`, `alto`).
- **Deteccion de ciclos:** DFS iterativo por estados (`0=no visitado`, `1=en pila`, `2=cerrado`) con deduplicacion canonica.
- **Codigo muerto:** anti-join (`NOT EXISTS`) sobre `nodos_ast_grafo` para clases/funciones/metodos sin referencias entrantes ni metodos dunder.

## 6. Eleccion tecnologica

Python 3.12 estandar, SQLite (`proyecto_grafo.db`), expresiones regulares estructurales con conteo de llaves para parsing poliglota y JSON-RPC 2.0 sobre stdio (MCP).

## 7. Seguridad, rendimiento y mantenimiento

- El vigilante respeta `DIRECTORIOS_IGNORADOS` para evitar E/S sobre `node_modules/`, `.git/`, `datos/` o `compilaciones/`.
- El instalador MCP multi-agente realiza fusion no destructiva mediante escritura atomica (`.tmp` + `replace`) y respaldo `.bak`.

## 8. Integracion y pruebas

- Suite unitaria dedicada: [`tests/test_idea012_codegraph.py`](../../tests/test_idea012_codegraph.py) (**5/5 OK** en `1.339s`).
- Benchmark A/B reproducible: [`herramientas/bench_mcp_codegraph.py`](../../herramientas/bench_mcp_codegraph.py).

## 9. Historial de cambios y evolucion

| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-07 | Implementacion completa de `IDEA-012` | Paridad y mejora frente a CodeGraph | Exploracion MCP en 1 turno, AST poliglota y analisis de impacto |

## 10. Referencias y trazabilidad

- **Idea origen:** [`IDEA-012`](../IDEAS/IMPLEMENTADAS/IDEA-012-evolucion-grafo-ast-y-mcp-estilo-codegraph.md)
- **Decisiones relacionadas:** [`ADR-012`](ADR-012-arquitectura-persistencia-grafo-ast-y-vlm.md), [`ADR-020`](ADR-020-integracion-automatizada-opencode.md)
