# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Evaluacion continua, generacion de tests desde errores reales y fabrica aislada de Skills
- **Identificador:** IDEA-033
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Evaluacion / Evolucion (Nivel 5)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta arquitectonica de plataforma (Prioridad 8 del Top-10).

**¿Qué necesidad o mejora aborda?**

Permite medir periodicamente que tareas resuelve mal cada modelo/MCP, optimizar prompts, detectar skills obsoletas y probar mejoras en entorno aislado sin tocar el nucleo sin validacion.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Evaluacion periodica de capacidades, modelos y herramientas MCP; creacion de tests desde errores reales.
- Optimizacion de prompts, deteccion de habilidades obsoletas, aprendizaje de procedimientos y propuestas de nuevas Skills.
- Prueba obligatoria en sandbox aislado; prohibida la auto-modificacion del nucleo sin validacion humana.

**Tecnologías y referentes Open Source asociados:** `Promptfoo, DeepEval, Ragas, Inspect AI, MLflow`.

## 4. Beneficios esperados

- Mejora medible y continua de calidad y seleccion automatica de modelos/skills.

## 5. Riesgos, coste y dependencias

- Riesgo de sobreajuste o regresiones si se aplican cambios sin suite de regresion.

## 6. Alternativas o enfoques posibles

- 1) Calibracion estatica inicial solamente (`tuning/`). 2) Bucle continuo aislado sobre `tuning/` + Promptfoo/Inspect AI (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Conectar tras `IDEA-021` (observabilidad) e `IDEA-045` (enrutamiento).
- **Referencias vinculadas:** `src/guarida_manager/tuning/`, `IDEA-021`, `IDEA-045`
