# ADR-059: Bucle de Evaluacion Continua, Recuperacion Adaptativa y Sustitucion A/B (`IDEA-033`, `046`, `060`)

## 1. Identificacion del componente
- **Nombre:** Autoevaluacion Continua, Reintentos Adaptativos y Optimizacion A/B de Capacidades
- **Identificador:** `ADR-059`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `BCA-Worker`, `BANCO_GROUND_TRUTH` y `RegistroCapacidades`)
- **Ubicacion en el proyecto:** `src/guarida_manager/evaluacion/`, `src/guarida_manager/worker/capabilities/registry.py`, `src/guarida_manager/msda/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Cuando una tarea o capacidad falla o aparece una implementacion mas rapida, el sistema debe aprender generando casos de regresion desde fallos reales, aplicar reintentos adaptativos y proponer sustituciones A/B seguras.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Auto-modificacion directa de codigo/pesos en produccion sin validacion.
- **Alternativa B (elegida):** Consolidar sobre `BCA-Worker` (`Etapa 5`), `BANCO_GROUND_TRUTH` (`MSDA-2`) y `RegistroCapacidades` (`Etapa 3`): (1) captura de fallos reales como nuevos casos de test en `ground_truth`, (2) reintentos con degradacion controlada o escalado, y (3) comparativa A/B entre implementaciones proponiendo al usuario la sustitucion ganadora.

## 4. Funcionamiento interno
`BCA-Worker` detecta capacidades con caida de fiabilidad o latencia alta, dispara comparativa A/B en sandbox y somete la sustitucion a aprobacion humana (`autoridad.py`).

## 5. Algoritmos y logica de decision
Umbral de degradacion (`fiabilidad < 0.85` o regresion `> 15%` en latencia) -> disparo de evaluacion A/B o `deshabilitar_y_revertir`.

## 6. Eleccion tecnologica
Python 3.12, `evaluar_bca_worker`, `MotorMSDA` y `RegistroCapacidades`.

## 7. Seguridad, rendimiento y mantenimiento
Cero auto-promocion sin aprobacion humana (`ADR-032` / `Local Worker` Etapa 3).

## 8. Integracion y pruebas
- **Pendiente de implementacion:** generador de casos `ground_truth` desde trazas fallidas y comparador A/B de capacidades.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-059` consolidando `IDEA-033`, `046` y `060` sobre `BCA-Worker` y `MSDA` | Unificar mejora continua sin auto-escalado | Fiabilidad evolutiva |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-033`](../IDEAS/IMPLEMENTADAS/IDEA-033-aprendizaje-continuo-y-autoevaluacion.md), [`IDEA-046`](../IDEAS/IMPLEMENTADAS/IDEA-046-gestion-errores-reintentos-y-recuperacion-autonoma.md), [`IDEA-060`](../IDEAS/IMPLEMENTADAS/IDEA-060-optimizacion-y-sustitucion-capacidades.md)
