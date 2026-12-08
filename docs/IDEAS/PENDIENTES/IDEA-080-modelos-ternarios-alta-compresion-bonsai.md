# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Modelos ternarios de alta compresión (`Ternary Bonsai 2.5 27B / 4B / 1.7B`)
- **Identificador:** IDEA-080
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Catálogo de modelos (`downloader/models.py`), Tuning (`tuning/`) y Coordinador CPU

## 2. Origen y motivación

**¿De dónde surge la idea?**

Evaluación de la familia **Ternary Bonsai** de Prism ML (`prism-ml/Ternary-Bonsai-2.5-27B-GGUF` y `PrismML-Eng/Bonsai-demo`, licencia Apache 2.0), basada en `Qwen3.8 27B` comprimido mediante representación ternaria (`-1, 0, +1`) hasta ~5,93 GB en GGUF.

**¿Qué necesidad o mejora aborda?**

Permite ejecutar modelos de 27B parámetros en equipos sin GPU dedicada (p. ej. 32 GB RAM en CPU o iGPU), donde un `27B Q4` convencional (~16,5 GB) resulta demasiado pesado o lento en RAM/GTT.

## 3. Descripción de la propuesta

1. Verificar compatibilidad real del formato GGUF ternario de `Ternary-Bonsai-2.5-27B` y `Ternary-Bonsai-4B` (~1,02 GB) con el binario `llama-server` / `llama-bench` de GuarIdA.
2. Ejecutar una batería comparativa (`bench_perfiles_cd_gpu.py` / Fase 4) en CPU con 32 GB RAM midiendo `tok/s`, TTFT, consumo de RAM/KV cache (8K y 16K) y precisión JSON/AST/factual.
3. Si la velocidad en CPU y la precisión son competitivas, incorporar `ternary-bonsai-2.5-27b` y `ternary-bonsai-4b` a `CatalogoModelos.MODELOS`.

## 4. Beneficios esperados

- Acceso a razonamiento y *tool calling* de escala 27B en ~6 GB de peso en disco.
- Licencia permisiva Apache 2.0 compatible con el estándar de cumplimiento de GuarIdA.

## 5. Riesgos, coste y dependencias

- **Rendimiento en CPU:** que quepa en RAM no garantiza buena latencia (`tok/s`); requiere benchmark empírico real antes de recomendarlo por defecto.
- **Soporte de cuantización ternaria:** depende de que el build de `llama.cpp` incluido en `binarios/` soporte los tensores ternarios sin degradación.

## 6. Alternativas o enfoques posibles

- Mantener únicamente cuantizaciones estándar `Q4_K_M` / `IQ4_XS` en modelos MoE (`Qwen4-35B-A3B`, `GLM-4.7-Flash`).
- **Enfoque viable:** validar empíricamente primero `Bonsai 2.5 27B` y `Bonsai 4B` sobre nuestro `llama-server` antes de añadirlos al catálogo estable.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Benchmark real exitoso (`>= 5 tok/s` en CPU de referencia y `precision_pct >= 80 %` en Fase 4).
- **Referencias vinculadas:** [`src/guarida_manager/downloader/models.py`](../../../src/guarida_manager/downloader/models.py), `PrismML-Eng/Bonsai-demo` (Apache 2.0).
