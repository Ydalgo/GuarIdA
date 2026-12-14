# ADR-063: Generacion Dinamica de Widgets y Mini-Interfaces sobre MSDA (`IDEA-047`)

## 1. Identificacion del componente
- **Nombre:** Renderizador Seguro de Widgets Declarativos bajo Demanda
- **Identificador:** `ADR-063`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `MotorPlantillasMSDA` y `/api/msda/*`)
- **Ubicacion en el proyecto:** `src/guarida_manager/msda/templates.py`, `src/guarida_manager/web/routes/msda.py`, `src/guarida_manager/web/static/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Algunas tareas (comparativas, formularios clinicos, graficos de tuning) se benefician de mini-interfaces interactivas en la Web UI sin escribir HTML/JS manual por cada caso.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Permitir que el LLM genere `<script>` o HTML arbitrario sin sanitizar (riesgo XSS/SSTI).
- **Alternativa B (elegida):** El modelo unicamente elige una plantilla declarativa registrada en `msda_plantillas` (`MotorPlantillasMSDA` anti-SSTI, `ADR-034`) y rellena un JSON de datos tipado que la Web UI renderiza de forma segura.

## 4. Funcionamiento interno
1. El backend valida parametros via `MotorPlantillasMSDA.renderizar(...)` con escape HTML estricto.
2. La Web UI consume el descriptor JSON/plantilla desde `/api/msda/plantillas/render` sin ejecutar codigo dinamico.

## 5. Algoritmos y logica de decision
Lista blanca de componentes declarativos (`tabla`, `tarjeta_metrica`, `formulario_parametros`, `timeline`).

## 6. Eleccion tecnologica
Python 3.12 (`MotorPlantillasMSDA`), `/api/msda/*` y Vanilla JS en `web/static/`.

## 7. Seguridad, rendimiento y mantenimiento
Cero XSS y cero SSTI al prohibir `eval`, `<script>` dinamico e inyeccion de expresiones.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de escape XSS en `MotorPlantillasMSDA` y renderizado de widgets en `test_msda.py`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-063` adaptando `IDEA-047` sobre `MotorPlantillasMSDA` (`ADR-034`) | Evitar HTML/JS arbitrario del LLM | UX adaptativa segura |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-047`](../IDEAS/IMPLEMENTADAS/IDEA-047-generacion-interfaces-graficas-bajo-demanda.md)
- **ADRs relacionados:** [`ADR-034`](ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md)
