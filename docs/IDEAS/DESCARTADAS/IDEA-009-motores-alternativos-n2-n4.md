# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Sustitución de `llama-server` por motores alternativos N2 (`DynaLM`, `mistral.rs`, `OpenVINO`) o motor propio N4
- **Identificador:** IDEA-009
- **Fecha de propuesta:** 2026-11-28
- **Estado:** Descartada
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Motor de Inferencia (`engine/`)

## 2. Origen y motivación

Evaluado en el estudio de arquitectura de inferencia (`ADR-013` y `ADR-014`) frente a `llama-server b12823` sobre `Qwen3-4B-Q4_K_M` en Perfil B.

## 3. Descripción de la propuesta

Reemplazar o añadir como segundo runtime obligatorio motores como `DynaLM v0.6.0`, `mistral.rs v0.9.5`, `OpenVINO GenAI 2026.4.1`, `llm.asm` como motor principal o un motor propio C++/Rust (Nivel N4).

## 4. Beneficios esperados

Posibles mejoras puntuales en hardware específico, que no se materializaron en Perfil B.

## 5. Riesgos, coste y dependencias

- `DynaLM`: `4,8/10` (sin *tool calling*, menor decode).
- `OpenVINO`: `4,1/10` (arranque `24,5–30,5 s`, RAM `8,4–9,6 GB`, formato IR).
- `mistral.rs`: `<3,5/10` (`TTFT 57,96 s` en CPU).
- `llm.asm`: sin GPU/Vulkan, solo Linux x86-64 AVX2 y un único modelo (`ADR-017`).

## 6. Alternativas o enfoques posibles

Mantener `llama-server b12823` (`9,6/10`) como motor único por defecto y adoptar selectivamente optimizaciones CPU / coordinador ligero (`IDEA-001`).

## 7. Criterio de activación o cierre

- **Motivo de descarte:** Derrotados empíricamente en Perfil B en el laboratorio F4 (`ADR-014`). Solo se reabriría N2 si una medición futura en GPU dedicada (Perfil C/D) demuestra >25 % de mejora neta manteniendo puerta de calidad `Q`.
- **Referencias vinculadas:** [`ADR-013`](../../DECISIONES/ADR-013-estudio-arquitectura-inferencia.md), [`ADR-014`](../../DECISIONES/ADR-014-optimizacion-motor-inferencia-n0-n1.md), [`ADR-017`](../../DECISIONES/ADR-017-adopcion-selectiva-llm-asm-y-coordinador-cpu.md)
