# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Revisión autónoma de código y seguridad Git con bajo consumo de tokens (`Open Code Review`)
- **Identificador:** IDEA-084
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Orquestador Multi-Agente (`orquestador_agentes.py`), Grafo AST (`arbol_nodos.py`) y CLI/CI

## 2. Origen y motivación

**¿De dónde surge la idea?**

Evaluación de **Alibaba Open Code Review** (código abierto, licencia Apache 2.0), diseñada para revisar cambios de Git línea por línea o repositorios completos detectando fallos lógicos, de concurrencia, seguridad e inyección SQL consumiendo ~9 veces menos tokens que enfoques convencionales.

**¿Qué necesidad o mejora aborda?**

Los modelos locales (4B–35B) en CPU/iGPU tienen ventanas de contexto y velocidad limitadas; reducir el consumo de tokens en revisión de código y seguridad multiplica la viabilidad de auditorías locales exhaustivas.

## 3. Descripción de la propuesta

1. Evaluar la integración directa o adaptación del flujo de `Open Code Review` (Apache 2.0) conectado al endpoint local OpenAI-compatible de GuarIdA.
2. Combinar el análisis de `git diff` y grafo AST (`IDEA-012` / `ast-grep`) en el rol `Reviewer` de `orquestador_agentes.py` para auditar parches en *worktrees* aislados antes de fusionar a `main`.

## 4. Beneficios esperados

- Detección temprana de vulnerabilidades (inyección SQL, *race conditions*, fugas) 100 % offline.
- Ahorro significativo de tokens y tiempo de inferencia en hardware modesto.

## 5. Riesgos, coste y dependencias

- Falsos positivos si se ejecuta sobre código sin contexto de proyecto; se mitiga combinando con `guarida_explorar` / AST.

## 6. Alternativas o enfoques posibles

- Invocar `Open Code Review` como herramienta externa en `binarios/`/`herramientas/` o portar su estrategia de *chunking* de diffs al rol `Reviewer`.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Verificar repositorio oficial de `Open Code Review`, probarlo contra `llama-server` local y medir precisión/tokens en `tests/`.
- **Referencias vinculadas:** [`src/guarida_manager/orquestador_agentes.py`](../../../src/guarida_manager/orquestador_agentes.py), [`IDEA-005`](../IMPLEMENTADAS/IDEA-005-orquestador-multi-agente-fase9.md), [`IDEA-012`](../IMPLEMENTADAS/IDEA-012-evolucion-grafo-ast-y-mcp-estilo-codegraph.md).
