# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Arquitectura de Evaluación Integral, Matriz de Combinaciones, Banco Ground-Truth y Benchmark Agéntico (BCA)
- **Identificador:** ADR-031
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-08
- **Última modificación:** 2026-12-08
- **Estado:** Implementado y Verificado (Fases A, B y C: Ground-Truth D1-D5, B2, B3 BCA y B4 + NORMA)
- **Ubicación en el proyecto:** `src/guarida_manager/evaluacion/` (planificado), coordinado con `src/guarida_manager/calibracion/` (`ADR-030`), `src/guarida_manager/tuning/` (`IDEA-090`), `src/guarida_manager/orquestador_agentes.py`, `src/guarida_manager/json_estandar.py`, `src/guarida_manager/integracion_gtm.py` y futura integración NORMA
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Evaluar embeddings y modelos generativos únicamente por separado no mide la compatibilidad real cuando trabajan juntos en un pipeline RAG, ni comprueba si un modelo sabe usar herramientas (`BCA-01` a `BCA-10`), adaptarse a herramientas nuevas o resolver proyectos reales de varios archivos con ejecución controlada.

**¿Por qué es necesario?**

- Un embedding con mejor puntuación individual puede entregar fragmentos menos interpretables para un generativo concreto que otro embedding ligeramente inferior en solitario.
- `ast.parse()` solo verifica sintaxis, no funcionamiento real ni regresiones.
- Sin separación estricta `TRAIN / VALIDATION / TEST` y sin umbrales mínimos de seguridad/fidelidad, las baterías pueden sobreajustarse o permitir que la velocidad compense alucinaciones.

**¿Qué ocurriría si no existiese?**

Se seguiría asumiendo que la mejor pareja es la suma de los mejores individuales (`best(Emb) + best(Gen)`), sin pruebas de ablación ni diagnóstico granular de fallos agénticos (selección vs. argumentos vs. recuperación de errores vs. permisos).

**Objetivo principal:**

Establecer el subsistema desacoplado `evaluacion/` organizado en **3 niveles** (Individual, Combinaciones, Sistema completo), **5 baterías** (`B1`–`B5`, delegando `B5` a `calibracion/`) y un **banco de problemas de referencia (*Ground Truth*)** versionado (`D1`–`D5`, `TRAIN/VALIDATION/TEST`).

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Seguir ampliando `tuning/bateria.py` y `calibracion/`:**
   - *Ventajas:* reutilización directa sin nuevo paquete.
   - *Inconvenientes:* mezcla optimización de hiperparámetros (`calibracion/`) con matrices de compatibilidad, proyectos ejecutables aislados, datasets externos y competencias agénticas (`BCA`).
2. **Paquete `evaluacion/` desacoplado con delegación de `B5` a `calibracion/` y ejecución aislada vía `orquestador_agentes.py` (Elegido):**
   - *Ventajas:* separa **Benchmarking / Ground-Truth (`evaluacion/`)** de **Optimización (`calibracion/`)** y **Tuning hardware (`tuning/`)**; reutiliza `GestorWorktreeAislado`, `json_estandar.py`, `arnes_modelo.py` y `integracion_gtm.py`; permite alinear categorías con NORMA (`QUICK`, `CHANGES`, `CODE`, `SECURITY`, `DOCS`, `DATA`, `INTEGRATION`, `PERFORMANCE`, `REGRESSION`, `DEPLOY`, `COMPLIANCE`).
   - *Inconvenientes:* requiere versionar datasets externos en `datos/` / `recursos/` y mantener contratos limpios entre capas.

**Solución elegida:**

Arquitectura `evaluacion/` con:
- **B1 (`Individual`)**: capacidades intrínsecas de embeddings y generativos (apoyado en `IDEA-090`).
- **B2 (`Combinaciones`)**: matriz `Embedding × Generativo × Reranker` y pruebas de ablación (*RAG completo vs. sin reranking vs. sin prompt especializado vs. sin verificación vs. sin RAG*).
- **B3 (`Capacidades Agénticas - BCA`)**: 10 competencias (`BCA-01` a `BCA-10`), 10 familias funcionales, 7 escenarios (`A–G`), 3 capas (intrínseca, integración GuarIdA, operativa) y prueba de adaptación a herramientas desconocidas.
- **B4 (`Flujos Funcionales`)**: proyectos completos multiarchivo con pruebas unitarias, integración y regresión en entorno aislado.
- **B5 (`Calibración y Optimización`)**: delegada a `calibracion/` (`ADR-030` CAM).

## 4. Funcionamiento interno

**Estructura planificada:**

```text
evaluacion/
├── core/         (orchestrator.py, experiment_runner.py, evaluator.py, scoring.py, reproducibility.py)
├── datasets/     (registry.py, ground_truth.py, validation.py, versioning.py)
├── benchmarks/   (embeddings/, generative/, rag/, coding/, reasoning/, tools/, security/)
├── integration/  (embedding_matrix.py, rag_pipeline.py, model_compatibility.py, tool_compatibility.py, ablation.py)
└── reports/      (model_reports.py, comparison.py, regressions.py)
```

**Banco Ground-Truth y niveles de dificultad:**

- Categorías: `A` Documentación técnica, `B` Código fuente multiarchivo, `C` Documentación general, `D` Datos estructurados, `E` Casos adversariales.
- Dificultad: `D1` (literal), `D2` (paráfrasis), `D3` (relación entre documentos), `D4` (deducción/razonamiento), `D5` (contradicciones, ambigüedades y falta de datos).
- Partición estricta: `TRAIN` (experimentación), `VALIDATION` (selección), `TEST` (evaluación final independiente).

## 5. Algoritmos y lógica de decisión

- **Puntuación por etapas y umbrales críticos:** ninguna métrica de velocidad puede compensar alucinaciones, fuga de secretos o violación de permisos; las dimensiones críticas exigen umbral mínimo independiente.
- **Separación de resultados:** nunca se mezclan puntuaciones de `B1` (individual), `B2` (combinaciones), `B3` (agéntico) y `B4` (flujos completos) en un único índice opaco.
- **Ablación controlada:** mide el impacto marginal de cada componente (`reranker`, `arnes_modelo`, `json_estandar`, `GTM`, `RAG`).

## 6. Tecnología utilizada

- Python 3.12 (`unittest`, `subprocess` aislado, `GestorWorktreeAislado` de `orquestador_agentes.py`).
- `json_estandar.py` v2 para contratos deterministas, `arnes_modelo.py` para herramientas, `integracion_gtm.py` para flujos Git/GitHub y futuro adaptador NORMA.
- SQLite (`config.db`) y datasets versionados en JSON/Markdown.

## 7. Riesgos y mitigaciones

- **Sobreajuste a casos conocidos:** mitigado con partición `TRAIN / VALIDATION / TEST` y versionado de corpus.
- **Coste computacional en CPU/iGPU:** mitigado con modalidades `QUICK`, `STANDARD` y `DEEP` y muestreo estratificado.
- **Sesgo de juez LLM:** mitigado priorizando respuestas exactas, verificadores programáticos y criterios de evidencia explícitos.

## 8. Pruebas y validación

- **Estado actual:** implementadas y verificadas Fases A, B y C (`evaluacion/datasets/ground_truth.py`, `evaluacion/integration/embedding_matrix.py`, `evaluacion/integration/ablation.py`, `evaluacion/benchmarks/tools/bca.py`, `evaluacion/benchmarks/coding/project_runner.py`, `evaluacion/core/orchestrator.py` con `ejecutar_suite_norma`, `POST /api/evaluation/b2-matrix`, `POST /api/evaluation/b3-bca` y `POST /api/evaluation/b4-projects`) con `test_evaluacion.py` (`5/5 OK`).

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-08 | Diseño arquitectónico de `evaluacion/`, matriz `B2`, Ground-Truth `D1–D5` y `BCA` (`ADR-031`) | Pasar de evaluar modelos sueltos a evaluar combinaciones, herramientas y flujos completos | Hoja de ruta unificada sobre `IDEA-090` y `ADR-030` |
| 1.1 | 2026-12-08 | Implementación Fase A (`ground_truth.py`, `embedding_matrix.py`, `ablation.py`, `orchestrator.py`, `/api/evaluation/b2-matrix`) | Activar banco `D1-D5` (`TRAIN/VALIDATION/TEST`), matriz `Embedding x Generativo` y ablación RAG | Base operativa de `B2` verificada con `test_evaluacion.py` (`3/3 OK`) |
| 1.2 | 2026-12-08 | Implementación Fase B (`bca.py`, `ejecutar_b3_agentico`, `/api/evaluation/b3-bca`) + corrección `extraer_llamadas_herramienta_universal` en `arnes_modelo.py` | Evaluar competencias `BCA-01..10`, herramienta desconocida, permisos y falsas afirmaciones | Bateria `B3` operativa verificada con `test_evaluacion.py` (`4/4 OK`) |
| 1.3 | 2026-12-08 | Implementación Fase C (`project_runner.py`, `ejecutar_b4_funcional`, `ejecutar_suite_norma`, `/api/evaluation/b4-projects`) | Sustituir `ast.parse()` aislado por ejecución real multiarchivo con tests unitarios, estáticos y de regresión | Bateria `B4` y despacho NORMA verificados con `test_evaluacion.py` (`5/5 OK`) |

## 10. Referencias y trazabilidad

- **Idea vinculada:** [`IDEA-092`](../IDEAS/IMPLEMENTADAS/IDEA-092-evaluacion-integral-combinaciones-ground-truth-y-bca.md)
- **Base previa:** [`ADR-030`](ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md), [`IDEA-090`](../IDEAS/IMPLEMENTADAS/IDEA-090-benchmark-multidimensional-reproducible-adaptativo.md)
