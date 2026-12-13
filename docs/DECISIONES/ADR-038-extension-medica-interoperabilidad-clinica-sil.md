# ADR-038: Extension Medica e Interoperabilidad Clinica sobre SIL (`IDEA-074`)

## 1. Identificacion del componente
- **Nombre:** Conectores Clinicos Interoperables (`FHIR-MCP`, `RxNorm/OpenFDA`, `CIE-11`, `SOAP`)
- **Identificador:** `ADR-038`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `ADR-025`, `ADR-026` y `ADR-032`)
- **Ubicacion en el proyecto:** `src/guarida_manager/apoyo_clinico.py`, `src/guarida_manager/servicios/`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/msda/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`ADR-025` (`apoyo_clinico.py`) y `ADR-026` (`rag_especialidades.py`) ya cubren psicologia/psiquiatria determinista y RAG basado en evidencia, y `MSDA-3` externalizo lexicones e informes a BD. Falta la capa medica interoperable (`HL7 FHIR`/`OpenEMR`, farmacovigilancia `RxNorm`/`OpenFDA`, codificacion `CIE-11`/`SNOMED-CT` y transcripcion local `whisper.cpp` para borradores SOAP).

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Reemplazar `apoyo_clinico.py` o usar LLM puro sin herramientas deterministicas.
- **Alternativa B (elegida):** Conservar `apoyo_clinico.py` + `MSDA-3` y anadir conectores clinicos como **conectores SIL (`ADR-032`)** en solo lectura por defecto bajo `GestorCentralizadoAutoridad` y sanitizacion `rgpd_estricto`.

## 4. Funcionamiento interno
1. `FHIR-MCP` consulta `Patient`/`Observation`/`Condition`/`MedicationRequest` en modo solo lectura (escritura exige firma/aprobacion humana).
2. `RxNorm`/`OpenFDA` valida interacciones en polifarmacia de forma determinista.
3. Transcripcion local (`whisper.cpp`) genera borrador SOAP usando plantillas de `MSDA` (`informe_clinico_base` extendida).

## 5. Algoritmos y logica de decision
Calculo determinista de escalas e interacciones fuera del LLM; avisos obligatorios de *Clinical Decision Support* (nunca diagnostico ni prescripcion autonoma).

## 6. Eleccion tecnologica
Python 3.12, `ServiceIntegrationLayer` (`ADR-032`), `SanitizadorPrivacidad` (`rgpd_estricto`), `MotorMSDA` y MCP `stdio`.

## 7. Seguridad, rendimiento y mantenimiento
Datos de salud (categoria especial RGPD) aislados de telemetria externa y herramientas con salida a internet.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** conectores sandbox `fhir.*` y `rxnorm.*` en `SIL` + tests de bloqueo de escritura sin aprobacion.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-038` adaptando `IDEA-074` tras `ADR-025`/`ADR-032`/`MSDA-3` | Evitar duplicar psicologia/psiquiatria ya implementada | Extension medica interoperable |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-074`](../IDEAS/PLANIFICADAS/IDEA-074-herramientas-apoyo-clinico-medico-psicologo-psiquiatra.md)
- **ADRs relacionados:** [`ADR-025`](ADR-025-herramientas-apoyo-clinico-psicologia-psiquiatria.md), [`ADR-026`](ADR-026-rag-curados-por-especialidad.md), [`ADR-032`](ADR-032-service-integration-layer-autoridad-y-bca-s.md)
