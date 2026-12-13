# ADR-060: Investigacion Web Autonoma Multi-Fuente y Contraste de Evidencias (`IDEA-034`)

## 1. Identificacion del componente
- **Nombre:** Motor de Investigacion Web Multi-Fuente con Contraste y Citas Verificables
- **Identificador:** `ADR-060`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `busqueda_web.py`, `ADR-045` y `ADR-051`)
- **Ubicacion en el proyecto:** `src/guarida_manager/busqueda_web.py`, `src/guarida_manager/worker/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Cuando el usuario abre el Búnker para investigar un tema tecnico o normativo, una consulta web aislada no contrasta fuentes ni verifica vigencia o sesgos.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Confiar en un unico fragmento devuelto por buscador sin contraste.
- **Alternativa B (elegida):** Pipeline de investigacion sobre `busqueda_web.py` + `ADR-045` (crawler) + `ADR-051` (DLP) ejecutado como tarea `RESEARCH` en `Local Worker`, exigiendo >= 2 fuentes independientes cuando existan y trazabilidad exacta de URL y fecha.

## 4. Funcionamiento interno
Descompone la consulta en subpreguntas, recupera fuentes permitidas, contrasta contradicciones y entrega informe estructurado con citas `[URL | fecha]`.

## 5. Algoritmos y logica de decision
Puntuacion de frescura y concordancia entre fuentes; marcado explicito de incertidumbre si hay contradiccion.

## 6. Eleccion tecnologica
Python 3.12, `busqueda_web.py`, `MotorMSDA` (plantilla de informe) y `Local Worker`.

## 7. Seguridad, rendimiento y mantenimiento
Solo activo con Búnker abierto; protegido contra SSRF (`ADR-045`) y DLP (`ADR-051`).

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de contraste multi-fuente y deteccion de contradicciones con fuentes simuladas.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-060` formalizando `IDEA-034` sobre `busqueda_web.py` y `ADR-045` | Investigacion rigurosa con citas | Menor riesgo de alucinacion web |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-034`](../IDEAS/PLANIFICADAS/IDEA-034-investigacion-web-inteligencia-y-vigilancia.md)
- **ADRs relacionados:** [`ADR-045`](ADR-045-ingesta-enlaces-web-intranet-rag.md), [`ADR-051`](ADR-051-data-loss-prevention-y-egress-allowlist.md)
