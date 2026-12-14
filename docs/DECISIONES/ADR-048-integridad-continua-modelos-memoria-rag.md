# ADR-048: Integridad Continua de Modelos GGUF, Memoria e Indices RAG (`IDEA-063`)

## 1. Identificacion del componente
- **Nombre:** Verificacion Continua de Integridad de Modelos, Memoria L1 e Indices RAG
- **Identificador:** `ADR-048`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `ADR-008`, `P5-1` y `MSDA`)
- **Ubicacion en el proyecto:** `src/guarida_manager/downloader/models.py`, `src/guarida_manager/destilador_memoria.py`, `src/guarida_manager/indice_hibrido.py`, `src/guarida_manager/msda/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`GuarIdA` ya valida cabeceras GGUF (`ADR-008`) y SHA-256 en descargas (`P5-1`) y catalogos `MSDA` (`ADR-034`), pero no reverifica sistematicamente la integridad de fichas de memoria `fichas_l1` ni de indices vectoriales antes de cargarlos en contexto.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Re-hashear archivos GGUF completos de varios GB en cada turno de chat (latencia inaceptable).
- **Alternativa B (elegida):** Verificacion de firma/SHA-256 ligera en SQLite para `fichas_l1`, `hechos_memoria` e `indice_hibrido` en cada carga, mas verificacion de cabecera + muestra/SHA-256 de GGUF al arranque o cambio de modelo.

## 4. Funcionamiento interno
Al leer `fichas_l1` o cargar un indice, se valida el digest almacenado; ante discrepancia, se aisla el registro como no confiable y se bloquea su inyeccion al prompt.

## 5. Algoritmos y logica de decision
Deteccion `fail-closed` de manipulacion en memoria/RAG; separacion estricta entre datos recuperados y directivas `system`.

## 6. Eleccion tecnologica
Python 3.12 (`hashlib`, `sqlite3`), `GestorCache` y `MotorMSDA`.

## 7. Seguridad, rendimiento y mantenimiento
Coste < 2 ms en lecturas de memoria/indices; protege contra envenenamiento persistente.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de rechazo ante manipulacion de `fichas_l1` o `embeddings_cache`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-048` adaptando `IDEA-063` sobre `MSDA` y `cache.py` | Extender integridad SHA-256 a memoria e indices | Proteccion anti-envenenamiento |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-063`](../IDEAS/IMPLEMENTADAS/IDEA-063-model-security-e-integridad-ia.md)
- **ADRs relacionados:** [`ADR-008`](ADR-008-adopcion-capacidades-maya-inspeccion-gguf-cache-y-telemetria.md), [`ADR-034`](ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md)
