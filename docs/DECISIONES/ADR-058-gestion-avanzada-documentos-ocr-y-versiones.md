# ADR-058: Gestion Avanzada de Documentos, OCR y Comparacion de Versiones (`IDEA-022`)

## 1. Identificacion del componente
- **Nombre:** Pipeline Documental Avanzado (Tablas, OCR y Diff de Versiones)
- **Identificador:** `ADR-058`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `proyectos.py` y `VigilanteArchivosProyecto`)
- **Ubicacion en el proyecto:** `src/guarida_manager/proyectos.py`, `src/guarida_manager/indice_hibrido.py`, `src/guarida_manager/worker/events.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`proyectos.py` indexa documentos locales y `VigilanteArchivosProyecto` + `Worker` Etapa 4 detectan cambios, pero falta extraccion estructurada de tablas complejas, OCR manuscrito offline y comparacion semantica/estructural entre versiones de un documento.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Servicios cloud de OCR/documentos.
- **Alternativa B (elegida):** Integrar extractores locales opcionales (Docling/OCR en `binarios/`) y comparacion de versiones por hash + diff de secciones en `proyectos.py`, disparando reindexacion incremental via `GestorEventosProactivos` (`Worker` Etapa 4).

## 4. Funcionamiento interno
Cada documento versionado conserva historial de hash y secciones; ante `FILE_MODIFIED`, se calcula delta de fragmentos y se actualiza unicamente lo modificado en `indice_hibrido.py`.

## 5. Algoritmos y logica de decision
Deduplicacion semantica por similitud coseno `int8` + diff estructural de encabezados Markdown/tablas.

## 6. Eleccion tecnologica
Python 3.12, `proyectos.py`, `indice_hibrido.py` y `VigilanteArchivosProyecto`.

## 7. Seguridad, rendimiento y mantenimiento
100 % offline; binarios OCR verificados con SHA-256.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de diff entre versiones de PDF/Markdown y deduplicacion en `test_proyectos.py`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-058` formalizando `IDEA-022` sobre `proyectos.py` y `Worker` Etapa 4 | Mejorar ingesta documental compleja | RAG documental preciso |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-022`](../IDEAS/PLANIFICADAS/IDEA-022-gestion-avanzada-documentos-y-conocimiento.md)
- **ADRs relacionados:** [`ADR-010`](ADR-010-optimizaciones-motor-proyectos-y-rag-repositorio.md), [`ADR-024`](ADR-024-cuantizacion-int8-indice-vectorial.md)
