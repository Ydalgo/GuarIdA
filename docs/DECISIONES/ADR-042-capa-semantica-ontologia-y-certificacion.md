# ADR-042: Capa Semantica de Ontologia y Certificacion de Capacidades (`IDEA-083`)

## 1. Identificacion del componente
- **Nombre:** Ontologia Ligera de Capacidades y Recursos en `MSDA` + `MCP`
- **Identificador:** `ADR-042`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `ADR-034` y `Local Worker` Etapa 3)
- **Ubicacion en el proyecto:** `src/guarida_manager/msda/catalogos.py`, `src/guarida_manager/worker/capabilities/registry.py`, `src/guarida_manager/mcp/server.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Distintos agentes pueden interpretar de forma ambigua esquemas de datos, metricas o capacidades disponibles si no existe una capa semantica certificada.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Desplegar el stack multi-servicio de `NVIDIA/auto-ontology` (descartado en `IDEA-087`).
- **Alternativa B (elegida):** Persistir definiciones ontologicas ligeras en `msda_catalogos` (`categoria="ontologia"`) vinculadas a los estados certificados de `RegistroCapacidades` (`EVALUATED -> APPROVED -> ACTIVE`) y exponer consultas MCP de solo lectura trazables.

## 4. Funcionamiento interno
Cada termino/metrica/capacidad almacena su definicion canonica, origen verificado, restricciones y estado de certificacion; las consultas MCP devuelven valor + fuente exacta verificada.

## 5. Algoritmos y logica de decision
Separacion estricta entre recurso `borrador`, `probado` y `certificado` reutilizando `RegistroCapacidades`.

## 6. Eleccion tecnologica
Python 3.12, `MotorMSDA` (`msda.db`) y MCP `stdio`.

## 7. Seguridad, rendimiento y mantenimiento
Solo lectura desde MCP; certificacion progresiva para evitar burocracia en recursos triviales.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** esquema ontologico en `CatalogoDinamicoMSDA` y herramienta MCP de consulta trazable.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-042` adaptando `IDEA-083` a `MSDA` y `RegistroCapacidades` | Reutilizar SQLite MSDA sin stack externo | Consultas semanticas trazables |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-083`](../IDEAS/IMPLEMENTADAS/IDEA-083-capa-semantica-ontologia-y-certificacion-capacidades.md), [`IDEA-087`](../IDEAS/DESCARTADAS/IDEA-087-servicios-cloud-abliteration-y-stack-completo-auto-ontology.md)
- **ADRs relacionados:** [`ADR-034`](ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md)
