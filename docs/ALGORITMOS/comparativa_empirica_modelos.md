# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Comparativa Empírica de Modelos y Trade-offs de Cuantización (`comparator.py`)
- **Identificador:** ALG-COMPARATOR
- **Versión:** 1.1
- **Fecha de creación:** 2026-11-04
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/comparator.py` (`ComparadorModelosHardware`, `AnalisisCuantizacion`, `EstimacionRendimientoModelo`)
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Antes de descargar modelos pesados (4–18 GB) o elegir entre cuantizaciones (`Q3_K_M`, `Q4_K_M`, `Q8_0`), el usuario necesita saber si el modelo cabrá en GPU con contextos de 4k/16k/32k tokens y si su velocidad (`tok/s`) será fluida para programación o chat, priorizando mediciones empíricas reales cuando existan en `configuraciones_optimas`.

**Objetivo principal:**

Calcular la huella total VRAM/RAM (pesos + KV Cache + overhead) y estimar o recuperar `tok/s` real clasificando la viabilidad operativa del modelo.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Tablas estáticas rígidas por nombre de modelo sin considerar el hardware del usuario.
- **Solución elegida:** Modelo predictivo CanIRun/LLMFit ajustado al hardware local (`ADR-004`, `ADR-008`) con prioridad absoluta a mediciones reales guardadas en SQLite (`configuraciones_optimas`).

## 4. Funcionamiento interno

1. Obtiene `InformacionHardware` (`vram_disponible`, `vram_segura = max(0, vram_disponible - 1.2)`).
2. Estima el consumo KV por 1k tokens según el tamaño del modelo.
3. Calcula VRAM total requerida para 4k y 16k/32k sumando `runtime_overhead = 0.60 GB`.
4. Consulta SQLite por si existe `tok_s_medido` real (`es_medido_real = True`); si no, estima velocidad según estrategia (`GPU_COMPLETO`, `GPU_CON_KV_Q8`, `OFFLOAD_PARCIAL`, `CPU_PURO`).
5. Clasifica para Coding (`>=15`, `>=8`, `<8 t/s`) y Chat (`>=30`, `>=15`, `<15 t/s`).

## 5. Algoritmos y lógica de decisión

- **Nombre del algoritmo:** Evaluador Predictivo y Empírico de Viabilidad Hardware (`evaluar_modelo_completo`)
- **Variables y parámetros:**
  - `TOK_S_MINIMO_CODING = 8.0`, `TOK_S_RECOMENDADO_CODING = 15.0`.
  - `TOK_S_MINIMO_CHAT = 12.0`, `TOK_S_AGIL_CHAT = 20.0`, `TOK_S_OPTIMO = 35.0`.
  - `runtime_overhead = 0.60` GB.
- **Reglas de decisión:**
  - Si existe registro válido en `configuraciones_optimas`, `es_medido_real = True` y prevalece el `tok_s_medido` empírico.
  - Si no hay GPU o `vram_disponible < 1.0` -> `CPU_PURO`.
  - Si `total_4k <= vram_segura` -> `GPU_COMPLETO`.
- **Ejemplo práctico:** Modelo de `4.5 GB` (`factor_kv = 0.25 GB/1k`): `kv_4k = 1.0 GB`, `total_4k = 4.5 + 1.0 + 0.6 = 6.1 GB`. En GPU de `8 GB` (`vram_segura = 6.8 GB`) resulta `GPU_COMPLETO`.
- **Casos especiales y limitaciones:** Las estimaciones previas a calibración son aproximadas; tras calibrar en Fase 4 quedan sustituidas por métricas reales.

## 6. Elección tecnológica

Python estándar (`dataclasses`) integrado con `hardware.py` y `cache.py`.

## 7. Seguridad, rendimiento y mantenimiento

Cálculo instantáneo $O(1)$ sin red ni subprocesos pesados.

## 8. Integración y pruebas

Usado en Fase 2/5 web y `chat.py`. Cubierto por `tests/test_comparator.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-04 | Comparador de cuantizaciones y VRAM | ADR-004 | Previene descargas inviables |
| 1.1 | 2026-11-15 | Corrección de método en `chat.py` | ADR-011 | Integración estable |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-004`, `ADR-008`, `ADR-011`
- **Módulos relacionados:** `docs/MODULOS/motor_afinamiento_y_tuning.md`
