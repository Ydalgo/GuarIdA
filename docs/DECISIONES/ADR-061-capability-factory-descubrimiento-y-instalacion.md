# ADR-061: Descubrimiento, Evaluacion Multicriterio e Instalacion Aislada de Capacidades (`IDEA-041`, `051..054`)

## 1. Identificacion del componente
- **Nombre:** Capa Superior de `Capability Factory` (Descubrimiento, Selector e Instalador)
- **Identificador:** `ADR-061`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Completa `Local Worker` Etapa 3 y `MSDA`)
- **Ubicacion en el proyecto:** `src/guarida_manager/worker/capabilities/`, `src/guarida_manager/msda/`, `src/guarida_manager/mcp/server.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`Local Worker` Etapa 3 ya implementa `ConstructorCapacidades`, `EvaluadorCapacidades` y `RegistroCapacidades` con bloqueo de auto-aprobacion. Falta la capa previa de **descubrimiento inteligente** de herramientas/MCP, **evaluador multicriterio** (licencia, RAM, seguridad) e **instalador aislado** con SHA-256 y carga bajo demanda.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Cargar todos los servidores MCP posibles en memoria al arranque.
- **Alternativa B (elegida):** Descubrimiento bajo demanda + evaluador multicriterio determinista + instalacion en entornos aislados con verificacion SHA-256 (`ADR-050`), entregando candidatos a `ConstructorCapacidades` -> `EvaluadorCapacidades` -> aprobacion humana.

## 4. Funcionamiento interno
1. Ante una necesidad no cubierta, el descubridor consulta el catalogo `MSDA` (y fuentes autorizadas si Búnker abierto).
2. El selector evalua licencia OSI, requisitos hardware y riesgos antes de proponer instalacion.
3. El instalador aprovisiona en directorio aislado con SHA-256 y registra en `RegistroCapacidades` como `SANDBOXED`.

## 5. Algoritmos y logica de decision
Scoring multicriterio (`viabilidad_hw * 0.4 + seguridad_licencia * 0.4 + madurez * 0.2`) con rechazo `fail-closed` ante licencias incompatibles o sin SHA-256.

## 6. Eleccion tecnologica
Python 3.12, `MotorMSDA`, `worker/capabilities/` y `mcp/server.py`.

## 7. Seguridad, rendimiento y mantenimiento
Carga lazy de MCPs para no agotar RAM; cero auto-instalacion de privilegios (`autoridad.py`).

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de seleccion multicriterio, rechazo por licencia no OSI e instalacion aislada.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-061` consolidando `IDEA-041` y `051..054` sobre `Local Worker` Etapa 3 | Conectar descubrimiento con fabrica ya creada | Autoampliacion segura |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-041`](../IDEAS/IMPLEMENTADAS/IDEA-041-descubrimiento-automatico-herramientas-y-servicios.md), [`IDEA-051`](../IDEAS/IMPLEMENTADAS/IDEA-051-fabrica-autonoma-capacidades-self-extending.md), [`IDEA-052`](../IDEAS/IMPLEMENTADAS/IDEA-052-descubrimiento-inteligente-herramientas-y-servicios.md), [`IDEA-053`](../IDEAS/IMPLEMENTADAS/IDEA-053-evaluador-y-selector-tecnologico.md), [`IDEA-054`](../IDEAS/IMPLEMENTADAS/IDEA-054-instalador-y-configurador-autonomo-entornos.md)
