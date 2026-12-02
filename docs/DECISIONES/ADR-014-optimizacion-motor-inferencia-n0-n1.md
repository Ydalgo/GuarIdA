# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Optimización del Motor de Inferencia (Niveles N0 y N1) y Hoja de Ruta F6
- **Identificador:** ADR-014
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-28
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/downloader/binaries.py`, `engine/server.py`, `engine/client.py`, `engine/base.py`, `tuning/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Cerrar el estudio `ADR-013` con evidencia empírica medida en Perfil B (`Intel Core i5-1135G7`, `31,64 GB RAM`, `Intel Iris Xe Graphics` Vulkan `15,82 GB` GTT) comparando `llama.cpp b12017`, `llama.cpp b12823`, `DynaLM v0.6.0`, `mistral.rs v0.9.5` y `OpenVINO GenAI 2026.4.1` sobre `Qwen3-4B-Q4_K_M.gguf`.

**Objetivo principal:**

Consolidar `llama-server b12823` (N1) y optimizaciones de arnés/flags (N0), descartando motores N2/N4 que empeoraban rendimiento o compatibilidad.

## 3. Análisis de alternativas y decisiones

**Resultados ponderados (`P1 30%`, `P2 25%`, `P4 15%`, `P6 30%`):**

- **`llama-server b12823` (Vulkan) — Ganador `9,6/10`:** `+51 %` en `B` (`8,57 -> 12,96 t/s`), `+95 %` en `C` (`7,41 -> 14,42 t/s`), `G` `42,16 t/s` con `--spec-type ngram-mod`, arranque `4,2 s`, MIT, GGUF único y *tool calling*.
- `llama-server b12017`: `8,3/10` (desplazado).
- `DynaLM v0.6.0`: `4,8/10` (descartado, sin *tool calling*, `C 6,20 t/s`).
- `OpenVINO GenAI 2026.4.1`: `4,1/10` (descartado, arranque `24,5–30,5 s`, RAM `8,4–9,6 GB`).
- `mistral.rs v0.9.5` (CPU): `<3,5/10` (descartado, `TTFT 57,96 s`).

**Decisiones cerradas:**

1. Actualizar `BUILD_PREDETERMINADO` a `b12823` con SHA-256 verificados.
2. Migrar flags (`-lm none`, `--no-ui`, `--spec-type ngram-mod`, `--slot-save-path`, `-ctk`/`-ctv`, MoE) con comprobación defensiva en `--help`.
3. *Cache-aware prompting* (`T6+T17`): eliminar contadores dinámicos del `prompt_sistema` (reduciendo TTFT turno 3 de `37,71 s` a `0,72 s`, >52×), exponer `id_slot=0` y `cache_prompt=True` + `/slots/{id}?action=save|restore|erase` (~50 ms para 5.396 tokens) y suprimir llamadas redundantes a `/tokenize`.
4. No activar `-fa` + KV `q8_0` por defecto cuando sobre memoria en Iris Xe (penaliza ~33 % decode en F2).
5. Puerto ligero `MotorInferencia` + `TimingsNormalizados` en `engine/base.py`.

## 4. Funcionamiento interno

Ejecutado en 3 lotes verificables: Lote 1 (`binaries.py`, `server.py`, `client.py`, `chat.py`, `web/server.py`), Lote 2 (`tuning/`) y Lote 3 (`engine/base.py`).

## 5. Algoritmos y lógica de decisión

Matriz de decisión multicriterio y protocolo de preservación de prefijo KV estable.

## 6. Elección tecnológica

Python estándar + `llama-server b12823` (Vulkan/CPU).

## 7. Seguridad, rendimiento y mantenimiento

- **Riesgo mitigado:** Incompatibilidad de flags entre builds de `llama.cpp` comprobada dinámicamente contra `--help`.
- **Criterio futuro:** Reabrir N2 solo si en GPU dedicada (Perfil C/D) un motor supera >25 % con puerta `Q` aprobada.

## 8. Integración y pruebas

Verificado con tests unitarios y mediciones empíricas en `docs/estudio_inferencia/`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-28 | ADR 0014 original | Cierre estudio inferencia | +51% a +95% rendimiento y >52x TTFT |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-013`, `ADR-015`, `ADR-016`
- **Módulos relacionados:** `docs/MODULOS/motor_inferencia_llama.md`, `docs/MODULOS/cache_kv_y_slots.md`
