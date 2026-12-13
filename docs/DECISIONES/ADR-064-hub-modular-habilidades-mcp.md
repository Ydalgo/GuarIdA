# ADR-064: Hub Modular de Habilidades MCP del Agente (`IDEA-014`)

## 1. Identificacion del componente
- **Nombre:** Hub/Cliente MCP Modular y Catalogo de Habilidades del Agente
- **Identificador:** `ADR-064`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `mcp/server.py`, `acciones_so.py` y `Local Worker` Etapa 3)
- **Ubicacion en el proyecto:** `src/guarida_manager/mcp/`, `src/guarida_manager/orquestador_agentes.py`, `src/guarida_manager/msda/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`GuarIdA` ya expone su propio servidor MCP (`mcp/server.py`), comandos SO bajo doble puerta (`ADR-027`) y fabrica de capacidades (`Worker` Etapa 3), pero le falta un **cliente/hub MCP unificado** para enchufar habilidades open-source externas (SQLite, Git avanzado, edicion quirurgica, parsing documental) bajo permisos por nivel.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Integrar todas las habilidades directamente dentro del nucleo de `orquestador_agentes.py`.
- **Alternativa B (elegida):** Hub/Cliente MCP modular con registro en `MSDA` (`ADR-034`) y control por 3 niveles de autoridad (`Solo lectura`, `Workspace`, `Confirmacion humana` via `autoridad.py`).

## 4. Funcionamiento interno
El Hub carga dinamicamente unicamente los conectores MCP habilitados para la sesion/rol activo y enruta cada llamada por el broker `ADR-047`.

## 5. Algoritmos y logica de decision
Carga bajo demanda + verificacion de permisos por dominio de riesgo antes de ejecutar.

## 6. Eleccion tecnologica
Python 3.12, protocolo MCP `stdio`/JSON-RPC, `MotorMSDA` y `GestorCentralizadoAutoridad`.

## 7. Seguridad, rendimiento y mantenimiento
Evita cargar servidores MCP innecesarios en RAM; politica `fail-closed` ante servidores no verificados.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** cliente MCP ligero y tests de enrutado por nivel de permiso.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-064` adaptando `IDEA-014` sobre `mcp/`, `ADR-027` y `MSDA` | Ecosistema modular sin inflar nucleo | Hub MCP extensible |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-014`](../IDEAS/PLANIFICADAS/IDEA-014-pack-habilidades-agente-mcp-open-source.md)
- **ADRs relacionados:** [`ADR-027`](ADR-027-acciones-so-con-permiso-previo.md), [`ADR-047`](ADR-047-security-core-zero-trust-y-boveda.md)
