# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Adopción de `tensorfish/squid5090` como motor de inferencia local
- **Identificador:** IDEA-086
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Descartada
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Motor de inferencia (`engine/`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Evaluación del repositorio `https://github.com/tensorfish/squid5090`, un motor de inferencia en Zig + kernels CUDA para texto y visión.

**¿Qué necesidad o mejora aborda?**

Explorar si su rendimiento en GPU NVIDIA podía aprovecharse dentro de GuarIdA como motor alternativo a `llama.cpp`.

## 3. Descripción de la propuesta

Integrar `squid5090` como binario/backend de inferencia dentro de `binarios/` y `engine/`.

## 4. Beneficios esperados

- Alta velocidad de inferencia (~500+ tok/s) y ventana de 1M de contexto en hardware muy específico.

## 5. Riesgos, coste y dependencias

- **Ausencia de licencia Open Source:** el repositorio no incluye archivo de licencia estándar (MIT/Apache-2.0), por lo que legalmente aplica *All Rights Reserved* por defecto, impidiendo su redistribución o integración segura.
- **Acoplamiento extremo de hardware y modelo:** optimizado exclusivamente para una única **NVIDIA RTX 5090** (Blackwell) y orientado al modelo `Inkling-2-Mini`; incompatible con CPU, Intel Iris Xe, AMD iGPU y el parque heterogéneo de GuarIdA.

## 6. Alternativas o enfoques posibles

- Mantener `llama.cpp` (`llama-server` / `llama-bench`) + `MotorTensoresLocales` (Safetensors/PyTorch) como motores oficiales multi-hardware.

## 7. Criterio de activación o cierre

- **Motivo de descarte:** Descartado por ausencia de licencia libre verificable y acoplamiento exclusivo a NVIDIA RTX 5090 + `Inkling-2-Mini`, en línea con la decisión previa [`IDEA-009`](IDEA-009-motores-alternativos-n2-n4.md). Solo se reevaluaría si el autor publicara una licencia OSI permisiva y soporte multi-GPU/modelo.
- **Referencias vinculadas:** [`IDEA-009`](IDEA-009-motores-alternativos-n2-n4.md).
