# ADR-054: Bateria Continua de Pruebas Adversariales y AI Red Team (`IDEA-068`)

## 1. Identificacion del componente
- **Nombre:** Suite Adversarial Continua sobre Prompts, RAG, Capacidades y MCP
- **Identificador:** `ADR-054`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `tests/security/`, `test_security_critical.py` y `BANCO_GROUND_TRUTH`)
- **Ubicacion en el proyecto:** `tests/security/`, `src/guarida_manager/evaluacion/datasets/ground_truth.py`, `src/guarida_manager/worker/capabilities/evaluator.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Las defensas teoricas deben validarse continuamente frente a *prompt injection* directa/indirecta, envenenamiento RAG, *path traversal* y abuso de herramientas MCP tras cada cambio de modelo o plantilla.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Depender de herramientas externas pesadas en runtime para el usuario final.
- **Alternativa B (elegida):** Ampliar la suite propia `tests/security/` y la categoria `E_adversarial` de `BANCO_GROUND_TRUTH` (`MSDA-2`) con casos reproducibles de inyeccion indirecta, exfiltracion DLP, SSTI en plantillas y bypass de rutas.

## 4. Funcionamiento interno
Ejecucion automatizada via `unittest` en CI y opcionalmente desde `SelectorPruebas` (`SECURITY`) al modificar `security/`, `msda/`, `mcp/` o `worker/capabilities/`.

## 5. Algoritmos y logica de decision
Politica de regresion cero: cualquier caso adversarial que pase el filtro bloquea la promocion del cambio o modelo.

## 6. Eleccion tecnologica
Python 3.12 (`unittest`), `tests/security/` y `EvaluadorCapacidades`.

## 7. Seguridad, rendimiento y mantenimiento
100 % determinista y reproducible offline sin costes externos.

## 8. Integracion y pruebas
- **Base existente:** `tests/security/` + `test_security_critical.py` (`17/17 OK`).
- **Pendiente de ampliacion:** nuevos vectores de envenenamiento RAG y abuso MCP encadenado.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-054` formalizando `IDEA-068` sobre `tests/security/` y `BANCO_GROUND_TRUTH` | Consolidar pruebas adversariales continuas | Validacion ofensiva reproducible |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-068`](../IDEAS/IMPLEMENTADAS/IDEA-068-ai-red-team-y-pruebas-adversariales.md)
- **ADRs relacionados:** [`ADR-031`](ADR-031-evaluacion-integral-combinaciones-y-bca.md)
