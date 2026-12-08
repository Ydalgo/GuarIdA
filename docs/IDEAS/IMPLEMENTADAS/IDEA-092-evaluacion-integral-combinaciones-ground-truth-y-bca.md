# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Evaluación Integral de Combinaciones (`Embedding × Generativo`), Banco Ground-Truth (`D1–D5`) y Benchmark Agéntico (`BCA`)
- **Identificador:** IDEA-092
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Implementada y Verificada (`ADR-031` Fases A, B y C)
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Nuevo paquete `evaluacion/` (coordinado con `calibracion/`, `tuning/`, `orquestador_agentes.py`, `json_estandar.py`, `integracion_gtm.py` y futura integración NORMA)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Evolución tras `IDEA-090` (benchmark multidimensional) y `ADR-030` (CAM): medir modelos por separado no captura la compatibilidad real `Embedding + Generativo`, ni valida proyectos multiarchivo ejecutables más allá de `ast.parse()`, ni descompone el uso real de herramientas en competencias auditables.

**¿Qué necesidad o mejora aborda?**

Pasar del modelo individual al **sistema completo que resuelve una tarea**, con un banco permanente de casos de referencia (`TRAIN/VALIDATION/TEST`), pruebas de ablación, matriz de compatibilidad y Benchmark de Capacidades Agénticas (`BCA-01` a `BCA-10`) incluyendo adaptación a herramientas desconocidas.

## 3. Descripción de la propuesta

1. **Tres niveles y cinco baterías (`B1`–`B5`):**
   - `B1`: Modelos individuales.
   - `B2`: Matriz de combinaciones (`Embedding × Generativo × Reranker`) + ablación.
   - `B3`: Capacidades agénticas (`BCA-01..10`, 10 familias, 7 escenarios `A–G`, 3 capas intrínseca/integración/operativa y herramientas desconocidas).
   - `B4`: Flujos funcionales completos con proyectos reales multiarchivo ejecutados en entorno aislado (tests unitarios, integración y regresión).
   - `B5`: Calibración y optimización (`calibracion/` CAM).
2. **Banco Ground-Truth versionado (`A–E`, `D1–D5`):**
   - Categorías: Documentación técnica, Código fuente, Documentación general, Datos estructurados y Casos adversariales.
   - Dificultades `D1` (literal) a `D5` (contradicciones, ambigüedades y rechazo honesto).
   - Partición estricta `TRAIN / VALIDATION / TEST` y criterios de evaluación con umbrales críticos de seguridad/fidelidad.
3. **Alineación con categorías NORMA:** `QUICK`, `CHANGES`, `CODE`, `SECURITY`, `DOCS`, `DATA`, `INTEGRATION`, `PERFORMANCE`, `REGRESSION`, `DEPLOY`, `COMPLIANCE`.

## 4. Beneficios esperados

- Descubre compatibilidades reales (`Embedding C + Generativo Y` superior a mejores individuales por separado).
- Cuantifica el valor real de cada componente mediante ablación (`reranking`, `json_estandar`, `arnes_modelo`, `GTM`).
- Diagnostica exactamente en qué competencia falla un agente (`BCA-01` a `BCA-10`) y si respeta permisos sin falsas afirmaciones.

## 5. Riesgos, coste y dependencias

- **Tiempo de ejecución de matrices y proyectos:** mitigado con modalidades `QUICK / STANDARD / DEEP` y *Successive Halving* en `calibracion/`.
- **Mantenimiento del corpus Ground-Truth:** mitigado externalizando datasets versionados en lugar de incrustarlos en scripts Python.
- **Dependencias:** `ADR-030` (CAM Fases 1–3 ya implementadas), `orquestador_agentes.py` (worktrees aislados), `json_estandar.py` v2, `integracion_gtm.py` y futura integración NORMA.

## 6. Alternativas o enfoques posibles

- Mantener evaluación individual y `ast.parse()` en `bateria.py` (descartado por insuficiencia funcional y falta de métricas de compatibilidad y herramientas).
- **Enfoque elegido (`ADR-031`):** construir `evaluacion/` por fases incrementales: Fase A (`Ground-Truth D1–D5` + `B2` matriz y ablación), Fase B (`B3` `BCA-01..10` + herramientas desconocidas), Fase C (`B4` proyectos multiarchivo + hooks NORMA).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a implementación:** Aprobación de prioridad entre Fase A (`B2` + `Ground-Truth`), Fase B (`BCA`) o Fase C (`B4` + NORMA).
- **Referencias vinculadas:** [`ADR-031`](../../DECISIONES/ADR-031-evaluacion-integral-combinaciones-y-bca.md), [`ADR-030`](../../DECISIONES/ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md).
