# ADR-065: Conectores Opt-In de Datos/SQL, DevOps SAST/DAST y Protocolos (`IDEA-024`, `025`, `026`)

## 1. Identificacion del componente
- **Nombre:** Skills Opt-In de Ingenieria de Datos, DevOps y Protocolos (`REST`/`GraphQL`/`MQTT`)
- **Identificador:** `ADR-065`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Sobre Hub MCP `ADR-064` y `SIL` `ADR-032`)
- **Ubicacion en el proyecto:** `src/guarida_manager/mcp/`, `src/guarida_manager/servicios/`, `src/guarida_manager/msda/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Equipos tecnicos necesitan consultar bases de datos externas (Postgres/SQLite/DuckDB), ejecutar analisis SAST/DAST o interactuar con APIs REST/GraphQL/MQTT sin salir del entorno local controlado.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Incorporar drivers de BBDD, brokers Kafka/MQTT y escaneres DevOps en el runtime base portable.
- **Alternativa B (elegida):** Publicarlos como conectores **opt-in** sobre `ADR-064` (Hub MCP) y `ADR-032` (`SIL`), en solo lectura por defecto para BBDD y bajo Modo Búnker abierto + DLP (`ADR-051`) para protocolos de red.

## 4. Funcionamiento interno
Cada conector declara su esquema en `MSDA`, opera en solo lectura o sandbox por defecto y exige aprobacion humana para escrituras o despliegues CI/CD.

## 5. Algoritmos y logica de decision
Validacion de consultas SQL (`SELECT`-only por defecto) y limites de filas/timeout en ETL/protocolos.

## 6. Eleccion tecnologica
Python 3.12 + conectores MCP/SIL opcionales aprovisionados bajo demanda (`ADR-061`).

## 7. Seguridad, rendimiento y mantenimiento
Mantiene ligero el instalador base de GuarIdA sin dependencias pesadas obligatorias.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** conector SQL de solo lectura y tests de bloqueo de `INSERT`/`DROP`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-065` consolidando `IDEA-024`, `025` y `026` como conectores opt-in | Preservar ligereza del nucleo portable | Extensibilidad tecnica |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-024`](../IDEAS/PLANIFICADAS/IDEA-024-bases-de-datos-y-tratamiento-informacion.md), [`IDEA-025`](../IDEAS/PLANIFICADAS/IDEA-025-desarrollo-software-y-devops-avanzado.md), [`IDEA-026`](../IDEAS/PLANIFICADAS/IDEA-026-comunicacion-e-interoperabilidad-protocolos.md)
