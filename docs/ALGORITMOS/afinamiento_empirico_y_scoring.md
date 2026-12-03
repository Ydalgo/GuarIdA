# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Afinamiento Empírico por Etapas, Batería Generativa y Scoring Multi-Objetivo
- **Identificador:** ALG-TUNING-SCORING
- **Versión:** 1.2
- **Fecha de creación:** 2026-11-07
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Verificado
- **Ubicación en el proyecto:** `src/guarida_manager/tuning/` (`buscador.py`, `bateria.py`, `scoring.py`), `src/guarida_manager/web/server.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Elegir objetivamente la mejor configuración de ejecución y evaluar modelos generativos en Fase 4 equilibrando tres dimensiones en conflicto: precisión real (`calidad_json`, `edicion_codigo`, `precision_factual`), velocidad de generación (`TG`) y latencia al primer token (`TTFT`), sin quedar sesgado por modelos rápidos que alucinan o rompen JSON/código.

**Objetivo principal:**

Combinar exploración guiada `etapa_0..etapa_6` con puerta de calidad previa y scoring normalizado reproducible.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Rankear únicamente por `tok/s` (premia modelos pequeños imprecisos) o barrido cartesiano completo (demasiado lento).
- **Solución elegida:** Búsqueda secuencial por etapas con poda temprana (`ADR-007`, `ADR-016`) + batería de estrés con 3 escenarios de precisión verificables y scoring ponderado (`ADR-014`, `ADR-018`).

## 4. Funcionamiento interno

1. `buscador.py` ejecuta `etapa_0_baseline` -> `etapa_0_base_universal` -> `etapa_1_ngl` -> `etapa_2_threads` -> `etapa_3_batch/poll` -> `etapa_4_kv_fa` -> `etapa_5_spec/cache_ram/reasoning` -> `etapa_6_ctx`.
2. `bateria.py` mide `PP`, `TG`, `TTFT` (con calentamiento descartado, repeticiones adaptativas si $CV > 5\%$ e IC 95% bootstrap) y ejecuta 3 escenarios deterministas:
   - `calidad_json`: valida JSON estricto y claves requeridas.
   - `edicion_codigo`: valida AST Python y ejecución sandboxed con `exec`.
   - `precision_factual`: exige respuesta `NO_CONSTA` cuando un dato no aparece en el contexto (anti-alucinación).
3. `scoring.py` y `web/server.py` calculan el `Score General` de Fase 4 y persisten `tok_s_medido` y `exito` reales en `configuraciones_optimas`.

## 5. Algoritmos y lógica de decisión

- **Nombre del algoritmo:** Scoring Multi-Objetivo Generativo y Exploración por Etapas
- **Variables y parámetros:**
  - `precision_pct`: media porcentual de acierto en los 3 escenarios (`0..100`).
  - `tg_mediana`: velocidad mediana de generación en `tok/s`.
  - `ttft_ms`: latencia al primer token en milisegundos.
- **Ponderaciones y fórmulas (Calibración Fase 4):**
  - $\text{vel\_norm} = \min\left(100.0,\; \frac{\text{tg\_mediana}}{30.0} \times 100.0\right)$
  - $\text{lat\_norm} = \max\left(0.0,\; \min\left(100.0,\; 100.0 - \frac{\text{ttft\_ms} - 300.0}{40.0}\right)\right)$
  - $\text{score\_general} = 0.65 \cdot \text{precision\_pct} + 0.25 \cdot \text{vel\_norm} + 0.10 \cdot \text{lat\_norm}$
- **Reglas de decisión:**
  - En `scoring.py` (afinamiento por objetivos `chat`, `batch`, `agente_contexto_largo`, `equilibrado`), la puerta de calidad exige superar el umbral de precisión antes de optar al primer puesto y desempata por menor consumo de memoria ante solapamiento de IC 95%.
  - En `buscador.py`, una etapa se poda si queda por debajo del umbral del mejor candidato actual.
- **Ejemplo práctico:**
  - Modelo con `precision_pct = 88.0`, `tg_mediana = 15.0 tok/s`, `ttft_ms = 1100 ms`:
    - `vel_norm = min(100, (15 / 30) * 100) = 50.0`
    - `lat_norm = 100 - (1100 - 300) / 40 = 80.0`
    - `score_general = 0.65 * 88.0 + 0.25 * 50.0 + 0.10 * 80.0 = 57.2 + 12.5 + 8.0 = 77.7`
- **Casos especiales:** Respuestas `<think>` infladas se auditan para detectar consumo excesivo de tokens sin mejora de acierto; `tg_mediana <= 0` fija `vel_norm = 0.0`.
- **Limitaciones conocidas:** `vel_norm` satura a partir de `30 tok/s` y `lat_norm` llega a `0` a partir de `4300 ms`.

## 6. Elección tecnológica

Python estándar (`statistics`, `random`, `ast`, `json`) + `psutil`.

## 7. Seguridad, rendimiento y mantenimiento

Los tests de código se validan con `ast.parse` y ejecución aislada acotada sin red ni acceso destructivo a disco.

## 8. Integración y pruebas

Cubierto por `tests/test_tuning.py` (22/22 OK) y `tests/test_web.py` (20/20 OK).

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-07 | Búsqueda por etapas y bootstrap | ADR-007 | Afinamiento reproducible |
| 1.1 | 2026-11-28 | Puerta de calidad y escenarios | ADR-014 | Evita premiar respuestas erróneas |
| 1.2 | 2026-12-02 | Persistencia real `tok_s_medido` + ETA en Fase 4 | ADR-018 | Datos reales en SQLite |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-007`, `ADR-014`, `ADR-016`, `ADR-018`
- **Módulos relacionados:** `docs/MODULOS/motor_afinamiento_y_tuning.md`
