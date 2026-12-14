# ADR-041: Adaptacion de Software Local a Wrappers CLI/MCP Auditados (`IDEA-082`)

## 1. Identificacion del componente
- **Nombre:** Pipeline `CLI-Anything` sobre `Local Worker` Etapa 3 y MCP
- **Identificador:** `ADR-041`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Se apoya en `Local Worker` Etapa 3)
- **Ubicacion en el proyecto:** `src/guarida_manager/worker/capabilities/` (`builder.py`, `evaluator.py`, `registry.py`), `src/guarida_manager/mcp/server.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Aplicaciones locales (LibreOffice, Blender, GIMP, etc.) carecen de servidor MCP nativo y su automatizacion por GUI es fragil.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Instalar conectores comunitarios sin verificar.
- **Alternativa B (elegida):** Reutilizar `ConstructorCapacidades`, `EvaluadorCapacidades` y `RegistroCapacidades` (`Local Worker` Etapa 3) + `GestorCentralizadoAutoridad` para generar wrappers CLI/JSON + `SKILL.md` en sandbox y exponerlos en MCP solo tras aprobacion humana.

## 4. Funcionamiento interno
1. Descubrimiento de binario local permitido.
2. Generacion en sandbox (`builder.py`) de wrapper CLI con salida JSON estandar (`json_estandar.py`).
3. Validacion AST y de ejecucion (`evaluator.py`) sin red.
4. Promocion a `ACTIVE` por actor humano (`registry.py`) y registro dinamico en `mcp/server.py`.

## 5. Algoritmos y logica de decision
Contrato JSON estandar obligatorio + bloqueo `fail-closed` en `EvaluadorCapacidades` ante imports/rutas prohibidas.

## 6. Eleccion tecnologica
Python 3.12, `worker/capabilities/`, `SandboxEjecucion` y `mcp/server.py`.

## 7. Seguridad, rendimiento y mantenimiento
Imposible auto-aprobar wrappers desde el Worker/SLM (`autoridad.py`).

## 8. Integracion y pruebas
- **Pendiente de implementacion:** generador de plantilla wrapper CLI-JSON + test de exposicion controlada en MCP.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-041` adaptando `IDEA-082` a `worker/capabilities/` ya implementado | Evitar duplicar fabrica de capacidades | Wrappers CLI/MCP auditados |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-082`](../IDEAS/IMPLEMENTADAS/IDEA-082-adaptacion-autonoma-software-cli-auditados-cli-anything.md)
- **Modulos:** [`local_worker.md`](../MODULOS/local_worker.md)
