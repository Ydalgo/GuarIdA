# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Dimensionamiento Seguro de Capas GPU (`n_gpu_layers`) y Verificación de VRAM/GTT
- **Identificador:** ALG-VRAM-CAPAS
- **Versión:** 1.1
- **Fecha de creación:** 2026-11-02
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/memory_probe.py`, `src/guarida_manager/comparator.py`, `src/guarida_manager/engine/server.py`, `src/guarida_manager/tuning/buscador.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

En APUs e iGPUs (Intel Iris Xe / AMD Radeon), la memoria gráfica es compartida (GTT/WDDM) y tiene límites de asignación por buffer y de overcommit físico. Si se intenta descargar todo un modelo pesado (`ngl=99`) o un contexto largo sin margen de seguridad, Vulkan falla con `ErrorOutOfDeviceMemory` o el sistema entra en swapping severo.

**Objetivo principal:**

Estimar con margen conservador qué estrategia de carga es viable (`GPU_COMPLETO`, `GPU_CON_KV_Q8`, `OFFLOAD_PARCIAL`, `CPU_PURO`) y validar empíricamente la memoria real y el `ngl` máximo estable.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Usar `ngl=99` fijo siempre o fórmulas puramente teóricas sin sonda.
- **Solución elegida:** Doble defensa: (1) Sonda empírica por bloques en `memory_probe.py` (`ADR-002`), (2) cálculo de huella pesos + KV + overhead en `comparator.py` y `desde_afinamiento()` (`ADR-009`), y (3) búsqueda directa si `< 85 %` VRAM/GTT o búsqueda binaria en `etapa_1_ngl` (`ADR-016`).

## 4. Funcionamiento interno

1. `memory_probe.py` reserva bloques de 1.0–1.5 GiB y confirma escritura/lectura en límites de página (4 KB).
2. `ComparadorModelosHardware` suma `tamano_gb + kv_gb + 0.60 GB` (`runtime_overhead`) frente a `vram_segura = max(0.0, vram_disponible - 1.2)`.
3. `LlamaServerConfig.desde_afinamiento()` degrada automáticamente a `-ngl 0 -nkvo` si el `.gguf` supera la GTT real disponible.
4. En calibración (`buscador.py`), si el modelo cabe con `< 85 %` de VRAM/GTT prueba directamente `ngl=99`; si no, ejecuta búsqueda binaria sobre `n_gpu_layers`.

## 5. Algoritmos y lógica de decisión

- **Nombre del algoritmo:** Sonda Empírica + Dimensionamiento Conservador de VRAM/GTT y Búsqueda Binaria `ngl`
- **Variables y parámetros:**
  - `vram_disponible`: VRAM/GTT disponible en GB.
  - `vram_segura = max(0.0, vram_disponible - 1.2)` GB (reserva 1.2 GB para SO/compositor).
  - `runtime_overhead = 0.60` GB (buffers de activación Vulkan/CUDA).
  - `FACTOR_KV_CACHE_1K`: `0.04` (<1 GB), `0.10` (1–3 GB), `0.25` (3–8 GB), `0.50` (8–16 GB), `0.85` (>=16 GB) GB por cada 1k tokens FP16.
- **Fórmulas:**
  - $\text{total}_{4k} = \text{tamano\_gb} + 4 \cdot \text{factor\_kv\_1k} + 0.60$.
  - $\text{total}_{16k} = \text{tamano\_gb} + 16 \cdot \text{factor\_kv\_1k} + 0.60$.
- **Reglas de decisión:**
  - Si `!tiene_aceleracion_gpu` o `vram_disponible < 1.0` -> `CPU_PURO` (`ngl=0`).
  - Si `total_4k <= vram_segura` -> viable carga GPU (y si `< 85 %`, prueba directa `ngl=99`).
  - Si el archivo físico supera GTT -> fallback seguro `-ngl 0 -nkvo`.
  - En `buscador.py`, ante OOM en `ngl` alto, la búsqueda binaria acota el máximo `ngl` estable en $O(\log_2 L)$ intentos.
- **Ejemplo práctico:**
  - `Qwen3-4B-Q4_K_M` (`2.38 GB`) en Perfil B (`15.82 GB` GTT): `vram_segura = 14.62 GB`, `factor_kv_1k = 0.10`, `total_4k = 2.38 + 0.40 + 0.60 = 3.38 GB <= 14.62 GB` (<85%) -> prueba directa `ngl=99` exitosa.
  - Un modelo MoE `17.7 GB` en `8 GB` GTT -> `17.7 > 8.0` -> degradación automática a CPU (`-ngl 0 -nkvo`) sin crash Vulkan.
- **Casos especiales y limitaciones:** Modelos híbridos/MoE permiten además offload parcial de expertos (`--n-cpu-moe` / `-ot`) para mantener atención en GPU.

## 6. Elección tecnológica

Python estándar + `psutil` + `llama-server` CLI.

## 7. Seguridad, rendimiento y mantenimiento

Evita caídas del driver gráfico y congelamientos del sistema operativo por agotamiento de RAM/GTT.

## 8. Integración y pruebas

Cubierto por `tests/test_hardware.py`, `tests/test_comparator.py` y `tests/test_tuning.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-02 | Sonda VRAM y heurística `comparator.py` | ADR-002 / ADR-004 | Cero OOM iniciales |
| 1.1 | 2026-11-29 | Prueba directa `<85%` + búsqueda binaria `ngl` | ADR-016 | Calibración mucho más rápida |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-002`, `ADR-004`, `ADR-009`, `ADR-016`
- **Módulos relacionados:** `docs/MODULOS/deteccion_hardware.md`, `docs/MODULOS/motor_inferencia_llama.md`
