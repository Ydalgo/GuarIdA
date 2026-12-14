# ADR-049: Defensa frente a Amenazas Multi-Agente y Encadenamiento MCP (`IDEA-065`)

## 1. Identificacion del componente
- **Nombre:** Politica Anti-Delegacion de Privilegios y Limites de Encadenamiento MCP
- **Identificador:** `ADR-049`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `Local Worker` Etapas 3 y 5 y `orquestador_agentes.py`)
- **Ubicacion en el proyecto:** `src/guarida_manager/servicios/autoridad.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/worker/adapters.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`Local Worker` Etapa 5 aisla colas por `(requester_agent, project_id)` y Etapa 3 bloquea auto-aprobacion. Falta limitar la profundidad de llamadas encadenadas entre agentes/MCP e impedir que un agente delegue permisos que no posee.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Confiar en los prompts del sistema para evitar bucles o escaladas entre agentes.
- **Alternativa B (elegida):** Control determinista en `autoridad.py` + `mcp/server.py`: interseccion estricta de permisos (`permisos_efectivos = emisor ∩ receptor`), limite `max_hop_depth` y escaneo de respuestas de herramientas buscando patrones de *indirect prompt injection*.

## 4. Funcionamiento interno
Cada mensaje/invocacion inter-agente lleva `hop_depth` y `scope_emisor`; si `hop_depth > max_hop_depth` o solicita un permiso fuera de `scope_emisor`, se deniega y registra en auditoria.

## 5. Algoritmos y logica de decision
Regla determinista: `permitido = (permiso in scope_emisor) and (hop_depth <= MAX_HOPS)`.

## 6. Eleccion tecnologica
Python 3.12, `GestorCentralizadoAutoridad`, `MensajeInterModelo` (`roles.py`) y `mcp/server.py`.

## 7. Seguridad, rendimiento y mantenimiento
Overhead nulo; previene bucles infinitos y escalada horizontal entre servidores MCP.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de corte por `max_hop_depth` y rechazo de delegacion de permisos no poseidos.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-049` adaptando `IDEA-065` sobre `autoridad.py` y `adapters.py` | Completar defensa inter-agente | Cero escalada lateral |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-065`](../IDEAS/IMPLEMENTADAS/IDEA-065-agent-threat-defense-contra-agentes-maliciosos.md)
- **ADRs relacionados:** [`ADR-032`](ADR-032-service-integration-layer-autoridad-y-bca-s.md)
