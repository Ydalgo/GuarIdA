# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Detección de Hardware y Sonda Empírica de VRAM/GTT
- **Identificador:** MOD-HARDWARE
- **Versión:** 1.1
- **Fecha de creación:** 2026-11-02
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/hardware.py`, `src/guarida_manager/hardware_detectors.py`, `src/guarida_manager/memory_probe.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Conocer con precisión el procesador (núcleos físicos vs lógicos, ISA AVX2/AVX-512), RAM libre/total, GPUs disponibles (NVIDIA, AMD, Intel Iris Xe) y la memoria gráfica **realmente asignable** sin sufrir overcommit ni límites de buffer Vulkan (`VK_ERROR_OUT_OF_DEVICE_MEMORY`).

**Objetivo principal:**

Proveer un perfil de hardware unificado (`hash_hardware` + capacidad real VRAM/GTT) para alimentar al catálogo, comparador, motor de inferencia y Fase 1 web.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Confiar solo en `wmic`/WMI o `psutil`.
- **Solución elegida:** Combinación de detectores por plataforma (`hardware_detectors.py`), telemetría DXGI/PDH en Windows y sonda activa por bloques (`memory_probe.py`) con escritura forzada en páginas de 4 KB (`ADR-002`).

## 4. Funcionamiento interno

1. Detecta CPU, núcleos físicos/lógicos, RAM total y disponible (`psutil`).
2. Enumera GPUs dedicadas e integradas y consulta capacidad reportada.
3. Si se solicita verificación empírica, `memory_probe.py` asigna bloques discretos de 1.0–1.5 GiB y verifica escritura/lectura por página de 4 KB.
4. Genera el `hash_hardware` SHA-256 y guarda snapshot en `config.db`.

## 5. Algoritmos y lógica de decisión

Ver detalle matemático en `docs/ALGORITMOS/calculo_capas_gpu_y_vram.md`.

## 6. Elección tecnológica

Python estándar (`ctypes`, `subprocess`, `platform`, `hashlib`) + `psutil`.

## 7. Seguridad, rendimiento y mantenimiento

- **Rendimiento:** Los buffers de prueba se liberan inmediatamente al finalizar la sonda.
- **Mantenimiento:** Detectores separados por SO en `hardware_detectors.py`.

## 8. Integración y pruebas

Consumido en Fase 1 (`/api/hardware`), `engine/server.py` y `tuning/`. Cubierto por `tests/test_hardware.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-02 | Sonda empírica y detección base | ADR-002 | Prevención de OOM Vulkan |
| 1.1 | 2026-11-28 | Detección ISA y telemetría Iris Xe | ADR-008 / ADR-014 | Precisión en Windows iGPU |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-001`, `ADR-002`, `ADR-008`, `ADR-014`
- **Algoritmos relacionados:** `docs/ALGORITMOS/calculo_capas_gpu_y_vram.md`
