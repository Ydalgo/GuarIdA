# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Arquitectura del Subsistema de Calibración Adaptativa de Modelos (CAM)
- **Identificador:** ADR-030
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-08
- **Última modificación:** 2026-12-08
- **Estado:** Implementado (Fases 1, 2 y 3)
- **Ubicación en el proyecto:** `src/guarida_manager/calibracion/` (planificado), integrado con `src/guarida_manager/tuning/escenarios.py`, `src/guarida_manager/tuning/scoring.py` y `src/guarida_manager/cache.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

El benchmark actual (`IDEA-090`) evalúa qué modelo rinde mejor bajo una temperatura y un prompt madre fijos, pero no descubre automáticamente cómo configurar cada modelo (muestreo, prompt, contexto, técnicas de razonamiento y herramientas) ni en qué punto empieza a degradarse.

**¿Por qué es necesario?**

Un modelo puede perder precisión o creatividad útil simplemente por usar una temperatura o un prompt inadecuados, y usar un único perfil estático impide aprovecharlo tanto en tareas deterministas (código/JSON) como en análisis o exploración creativa.

**¿Qué ocurriría si no existiese?**

Se seguiría ajustando temperatura y prompt madre manualmente sin curvas de degradación ni validación *hold-out*, o se sobrecargaría `bateria.py` mezclando evaluación con optimización.

**Objetivo principal:**

Establecer una arquitectura modular (`calibracion/`) que separe el **Benchmark** (mide rendimiento) del **Calibrador/Optimizador** (descubre perfiles óptimos y límites por tarea y modelo).

**Objetivos secundarios:**

- Generar una ficha de calibración reproducible por modelo, versión, backend y `hash_hardware`.
- Distinguir optimización **intrínseca** (Nivel 1), **aumentada** con herramientas/RAG/verificadores (Nivel 2) y **del sistema** (Nivel 3).

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Ampliar `tuning/bateria.py` con bucles de temperatura/prompts:**
   - *Ventajas:* rápido inicialmente.
   - *Inconvenientes:* acoplamiento fuerte, archivo monolítico difícil de mantener y probar.
2. **Subsistema desacoplado `calibracion/` por capas (`core/`, `parameters/`, `prompts/`, `evaluation/`, `profiles/`) (Elegido):**
   - *Ventajas:* separa responsabilidades, reutiliza escenarios de `tuning/escenarios.py` y `EvaluadorScoring`, permite optimización por fases y *hold-out* sin ensuciar el benchmark base.
   - *Inconvenientes:* requiere definir contratos claros de entrada/salida antes de codificar.

**Solución elegida:**

Arquitectura modular `calibracion/` apoyada en `REGISTRO_ESCENARIOS` (`IDEA-090`) y persistencia en SQLite (`config.db`) con invalidación automática al cambiar modelo, cuantización o versión de backend.

**Soluciones descartadas:**

- Búsqueda cartesiana exhaustiva de todos los parámetros ($5^{10}$ combinaciones) por coste computacional inviable en CPU/iGPU.
- Auto-evaluación subjetiva donde el propio modelo elige qué prompt le gusta más, por sesgo de confirmación.

**Consecuencias de la decisión:**

- `tuning/bateria.py` permanece enfocado en escenarios de medición y `calibracion/` orquesta experimentos adaptativos sobre esos escenarios.

## 4. Funcionamiento interno

**Descripción general y flujo de 7 fases:**

1. **Reconocimiento:** detectar modelo, cuantización, backend, parámetros soportados (`DescubridorCapacidades`) y límites técnicos.
2. **Barrido de temperatura:** valores escalonados dentro del rango admitido (p. ej. `0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2`).
3. **Optimización de muestreo:** `top_p`, `top_k`, `min_p`, `repeat_penalty`, `presence_penalty`, `frequency_penalty` sin variar todo a la vez.
4. **Optimización de prompt madre:** comparar variantes `P0–P4` y estilos usando evaluadores objetivos.
5. **Búsqueda del punto dulce y límites:** identificar los 4 perfiles (`precisión`, `equilibrado`, `creatividad`, `exploración`) y los límites de degradación de fiabilidad y coherencia.
6. **Validación independiente (*hold-out*):** repetir sobre un conjunto reservado que no participó en la búsqueda y con múltiples semillas.
7. **Persistencia:** guardar perfiles ganadores, curva completa, `hash_hardware` y versión de modelo/backend.

**Diagrama de arquitectura:**

```text
calibracion/
├── core/        (calibrator.py, experiment_runner.py, optimizer.py, profile_manager.py)
├── parameters/  (temperature.py, sampling.py, constraints.py)
├── prompts/     (prompt_generator.py, prompt_evaluator.py, prompt_templates.py)
├── evaluation/  (precision.py, creativity.py, diversity.py, coherence.py, reliability.py)
└── profiles/    (precision/, balanced/, creative/, experimental/)
```

## 5. Algoritmos y lógica de decisión

- **Nombre del algoritmo:** Optimizador Adaptativo por Fases con *Successive Halving* y Curva de Degradación.
- **Principio de funcionamiento:** En lugar de evaluar todas las combinaciones, ejecuta barrido univariante/por fases y descarta configuraciones deficientes pronto (*Successive Halving*), refinando alrededor del punto dulce.
- **Métricas compuestas:**
  - *Precisión / Fiabilidad:* `json_pct`, `codigo_pct` funcional, `factual_pct`, `instrucciones_pct`, `herramientas_pct` y consistencia entre repeticiones.
  - *Creatividad útil:* diversidad semántica, originalidad no redundante y variedad de soluciones ponderadas por coherencia y utilidad (penalizando alucinaciones).
- **Regla de decisión y límites:** Una configuración inestable (alta varianza entre semillas) nunca se promueve como óptima; se registran por separado `temp_min_efectiva`, `punto_dulce`, `limite_fiabilidad`, `limite_coherencia` y `max_tecnico`.

## 6. Tecnología utilizada

- Python 3.12 (biblioteca estándar + `tuning/escenarios.py` y `tuning/scoring.py`).
- `llama-server` / `MotorTensoresLocales` como backends instrumentados.
- SQLite (`config.db`) para almacenamiento de curvas, perfiles e invalidación por versión/hardware.

## 7. Riesgos y mitigaciones

- **Sobreajuste de prompts:** mitigado con conjunto de validación *hold-out* separado.
- **Tiempo excesivo en CPU:** mitigado con *Successive Halving*, presupuesto máximo por experimento y orden de prioridades (empezando por temperatura/sampling + prompts `P0–P4`).
- **Seguridad:** no eliminar protecciones durante la calibración; incluir pruebas de *prompt injection* y respeto de permisos.

## 8. Pruebas y validación

- **Estado actual:** implementadas Fases 1, 2 y 3 (`sampling.py`, `templates.py`, `metrics.py`, `context_eval.py`, `reasoning_eval.py`, `security_eval.py`, `optimizer.py` con *Successive Halving*, `profile_manager.py` con invalidacion por backend/hardware, `CalibradorAdaptativoCAM`, integracion en tiempo real en chat `web/server.py` y `orquestador_agentes.py`, `POST /api/models/calibrate-cam` y UI en Fase 4) verificadas con `test_cam.py` (`4/4 OK`), `test_tuning.py` (`26/26 OK`) y `test_orquestador_agentes.py` (`3/3 OK`).

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-08 | Diseño inicial de CAM (`ADR-030` / `IDEA-091`) | Separar calibración adaptativa de `bateria.py` | Base modular para las 8 áreas de optimización |
| 1.1 | 2026-12-08 | Implementación Fases 1, 2 y 3 de CAM | Cubrir sampling, prompts, contexto/LIM, razonamiento, seguridad adversarial y especialización automática en chat/orquestador | Perfiles aplicados en tiempo real e invalidación por backend/hardware |

## 10. Referencias y trazabilidad

- **Idea vinculada:** [`IDEA-091`](../IDEAS/IMPLEMENTADAS/IDEA-091-calibracion-adaptativa-modelos-cam.md)
- **Base previa:** [`IDEA-090`](../IDEAS/IMPLEMENTADAS/IDEA-090-benchmark-multidimensional-reproducible-adaptativo.md), [`ADR-023`](ADR-023-subetapa-ab-flags-avanzados-tuning.md)
