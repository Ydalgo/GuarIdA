# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Estudio de la Arquitectura de Inferencia (Motores y Técnicas)
- **Identificador:** ADR-013
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-28
- **Última modificación:** 2026-12-02
- **Estado:** Revisado / Cerrado (decisión final en `ADR-014`)
- **Ubicación en el proyecto:** `docs/estudio_inferencia/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

GuarIdA dependía de un único motor (`llama-server b12017`) mientras surgían proyectos alternativos (`llm.asm`, `ik_llama.cpp`, `Ghost Infer`, `DynaLM`, `KTransformers`, `OpenVINO`, `MLC LLM`, `mistral.rs`, `Herbert-rs`) con promesas de aceleración en consumo no verificadas bajo la carga real de GuarIdA (agente de código con prefijos repetidos en APU/iGPU).

**Objetivo principal:**

Abrir un estudio empírico por fases (`F0` -> `F6`) con protocolo común y niveles de adopción (`N0`..`N4`) manteniendo `llama-server` como línea base hasta obtener datos propios.

## 3. Análisis de alternativas y decisiones

1. **Migrar a otro motor sin medición propia:** Riesgo alto de regresión en soporte Vulkan, GGUF o *tool calling*.
2. **Estudio estructurado F0–F6 + marco N0–N4 (Elegida):**
   - `N0` exprimir configuración actual -> `N1` actualizar binario -> `N2` motor alternativo enchufable -> `N3` técnica reimplementada -> `N4` motor propio.
   - Protocolo común con puerta de calidad (`Q`) y pruebas de reutilización de prefijo (`F`) y edición de código (`G`).

## 4. Funcionamiento interno

El estudio ejecutó las fases `F0..F5` documentadas en `docs/estudio_inferencia/`, desembocando en las decisiones ejecutables de `ADR-014`.

## 5. Algoritmos y lógica de decisión

Marco ponderado de evaluación multicriterio (`P1`, `P2`, `P4`, `P6`) y niveles de adopción `N0–N4` priorizando el menor coste de mantenimiento.

## 6. Elección tecnológica

Protocolo reproducible en Python + `docs/estudio_inferencia/`.

## 7. Seguridad, rendimiento y mantenimiento

Evitó introducir dependencias o binarios incompatibles con Windows/Intel Iris Xe antes de medir empíricamente.

## 8. Integración y pruebas

Resultados completos registrados en `docs/estudio_inferencia/04_resultados_f2_linea_base.md` y `05_resultados_f4_laboratorio.md`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-28 | ADR 0013 original | Apertura del estudio de inferencia | Metodología empírica de motores |
| 1.1 | 2026-11-28 | Cierre por ADR 0014 | Conclusión de laboratorio F4 | Adopción N0+N1 |
| 1.2 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-014`, `ADR-016`, `ADR-017`
- **Módulos relacionados:** `docs/MODULOS/motor_inferencia_llama.md`
