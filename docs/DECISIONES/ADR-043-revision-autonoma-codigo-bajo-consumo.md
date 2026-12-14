# ADR-043: Revision Autonoma de Codigo con Bajo Consumo de Tokens (`IDEA-084`)

## 1. Identificacion del componente
- **Nombre:** Estrategia `Open Code Review` en `OrquestadorMultiAgente` (`Reviewer`)
- **Identificador:** `ADR-043`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `ADR-021`, `ADR-028` y `ADR-029`)
- **Ubicacion en el proyecto:** `src/guarida_manager/orquestador_agentes.py`, `src/guarida_manager/arnes_modelo.py`, `src/guarida_manager/worker/orchestrator.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Los modelos locales (4B–35B) tienen ventanas limitadas; revisar `git diff` completos o repositorios enteros sin segmentacion agota el contexto y dispara la latencia.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Enviar archivos completos al rol `Reviewer`.
- **Alternativa B (elegida):** Portar la estrategia de *chunking* de diffs + contexto AST acotado (`ast-grep` / `arbol_nodos.py`) al rol `Reviewer` de `OrquestadorMultiAgente` y a `check_git_changes` del `Local Worker`.

## 4. Funcionamiento interno
1. Extraer `git diff` por *hunks* modificados en el worktree aislado.
2. Enriquecer cada *hunk* unicamente con los simbolos AST directamente afectados (`guarida_explorar` / `leer_ventana_lineas_segura`).
3. Auditar seguridad (SQLi, *race conditions*, secretos) y logica en una sola pasada compacta.

## 5. Algoritmos y logica de decision
Poda por relevancia AST + priorizacion de archivos criticos (`security/`, `routes/`, `execution/`) antes de revisar archivos auxiliares.

## 6. Eleccion tecnologica
Python 3.12, `ast-grep`, `OrquestadorMultiAgente` (`ADR-021`) y `arnes_modelo.py` (`ADR-029`).

## 7. Seguridad, rendimiento y mantenimiento
100 % offline; reduce drasticamente tokens consumidos por revision.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** benchmark de tokens/precision en `tests/test_orquestador_agentes.py`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-043` integrando `IDEA-084` en `Reviewer` + AST | Optimizar tokens en modelos locales | Auditoria Git rapida |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-084`](../IDEAS/IMPLEMENTADAS/IDEA-084-revision-autonoma-codigo-bajo-consumo-open-code-review.md)
- **ADRs relacionados:** [`ADR-021`](ADR-021-orquestador-multi-agente-worktree.md), [`ADR-028`](ADR-028-evolucion-grafo-ast-y-mcp-codegraph.md)
