# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Planificacion autonoma jerarquica (DAG) y ejecucion reanudable con verificacion obligatoria
- **Identificador:** IDEA-020
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Nucleo / Orquestador (orquestador_agentes.py)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta arquitectonica de plataforma (Prioridad 1 del Top-10).

**¿Qué necesidad o mejora aborda?**

`orquestador_agentes.py` ejecuta un ciclo lineal sobre `git worktree`, pero carece de grafo DAG, checkpoints reanudables y verificacion estricta antes de dar una tarea por terminada.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Descomposicion jerarquica (objetivo -> fases -> tareas) con dependencias y grafos de ejecucion.
- Replanificacion ante errores, ejecucion interrumpible/reanudable y puntos de control.
- Estimacion previa de tokens/recursos y verificacion obligatoria del resultado antes de cerrar.

**Tecnologías y referentes Open Source asociados:** `LangGraph, Temporal, Prefect, Dagster, OR-Tools`.

## 4. Beneficios esperados

- Fiabilidad operativa: el agente nunca afirma haber terminado sin comprobar el resultado real.

## 5. Riesgos, coste y dependencias

- Complejidad en gestion de estado distribuido o bucles de replanificacion; mitigar con presupuestos (`IDEA-050`).

## 6. Alternativas o enfoques posibles

- 1) Bucle lineal simple actual. 2) Motor DAG ligero persistente en SQLite inspirado en LangGraph/Temporal (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Disenar grafo de estados persistente en `orquestador_agentes.py` con validacion post-condicion obligatoria.
- **Referencias vinculadas:** `src/guarida_manager/orquestador_agentes.py`, `IDEA-005`, `IDEA-046`, `IDEA-050`
