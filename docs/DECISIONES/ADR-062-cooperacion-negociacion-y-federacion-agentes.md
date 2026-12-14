# ADR-062: Cooperacion, Negociacion de Subtareas y Federacion A2A/MCP (`IDEA-042`, `049`)

## 1. Identificacion del componente
- **Nombre:** Protocolo de Negociacion por Capacidades y Federacion Multi-Agente
- **Identificador:** `ADR-062`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `roles.py` y `worker/adapters.py`)
- **Ubicacion en el proyecto:** `src/guarida_manager/roles.py`, `src/guarida_manager/worker/adapters.py`, `src/guarida_manager/mcp/server.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`Local Worker` Etapa 5 (`adapters.py`) ya soporta 5 clientes externos con aislamiento estricto `(requester_agent, project_id)`. Falta que agentes pares puedan anunciar sus capacidades, negociar subtareas y federarse con sistemas externos via A2A/MCP bajo `ADR-049`.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Mensajeria libre sin contrato ni verificacion de capacidades.
- **Alternativa B (elegida):** Extender `MensajeInterModelo` (`roles.py`) y `GestorContextoMultiAgente` (`adapters.py`) con tarjetas de capacidad (*Agent Card* JSON) y negociacion determinista de subtareas sujeta a `ADR-049` (sin delegacion de permisos).

## 4. Funcionamiento interno
Cada agente publica capacidades declaradas; el coordinador asigna subtareas segun coste/hardware/especialidad y valida entregables antes de integrar resultados.

## 5. Algoritmos y logica de decision
Emparejamiento determinista `capacidad_requerida -> agente_disponible` con desempate por menor latencia/mayor fiabilidad historica (`BCA-Worker`).

## 6. Eleccion tecnologica
Python 3.12, `MensajeInterModelo`, `GestorContextoMultiAgente` y MCP / A2A JSON-RPC.

## 7. Seguridad, rendimiento y mantenimiento
Aislamiento estricto `(requester_agent, project_id)` y limite `max_hop_depth` (`ADR-049`).

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de negociacion de subtarea entre dos agentes pares con aislamiento de contexto.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-062` consolidando `IDEA-042` y `049` sobre `adapters.py` | Interoperabilidad multi-sistema segura | Cooperacion estructurada |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-042`](../IDEAS/IMPLEMENTADAS/IDEA-042-negociacion-tareas-y-cooperacion-entre-agentes.md), [`IDEA-049`](../IDEAS/IMPLEMENTADAS/IDEA-049-comunicacion-entre-agentes-sistemas-diferentes.md)
- **ADRs relacionados:** [`ADR-049`](ADR-049-defensa-amenazas-multiagente-y-mcp.md)
