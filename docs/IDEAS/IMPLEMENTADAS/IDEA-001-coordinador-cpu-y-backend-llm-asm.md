# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Coordinador CPU ultraligero (`0.5B–0.6B Q8_0`) y backend opcional `llm.asm` en Linux
- **Identificador:** IDEA-001
- **Fecha de propuesta:** 2026-12-02
- **Estado:** Implementada
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Motor de Inferencia (`engine/server.py`, `engine/base.py`) y Fase 9 (Agentes)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Del análisis de `alesha-pro/llm.asm` documentado en `ADR-017`, donde `llm.asm` supera a `llama.cpp` en CPU pura (`-ngl 0`) entre un 18 % y 36 % en Linux x86-64 gracias a kernels INT8×INT8 AVX2, *spin-barriers* y KV cache contiguo.

**¿Qué necesidad o mejora aborda?**

Evitar que tareas simples de enrutamiento/clasificación de intención desalojen de VRAM/GTT al modelo especialista pesado (`Coder` o `Visión`), y acelerar el modo CPU puro cuando no hay GPU disponible.

## 3. Descripción de la propuesta

1. En `engine/server.py`, cuando `n_gpu_layers == 0`, aplicar automáticamente `--poll 50..100`, `-t` igual a núcleos físicos reales y `--mlock` opcional si sobra RAM.
2. En Fase 9, mantener un modelo coordinador `0.5B–0.6B Q8_0` residente en CPU (~650 MB RAM) y ofrecer en Linux x86-64/WSL2 un adaptador opcional `BackendLlmAsm` con fallback transparente a `llama-server`.
3. Añadir referencia opcional de ancho de banda CPU en el laboratorio Fase 4/5.

## 4. Beneficios esperados

- 100 % de VRAM/GTT libre para especialistas pesados.
- Respuestas instantáneas en chat ligero y clasificación de intención.
- Mejora directa de rendimiento en equipos sin GPU dedicada o en fallback CPU.

## 5. Riesgos, coste y dependencias

- `llm.asm` requiere Linux x86-64 con AVX2/FMA y formato `.asmbin` específico de `Qwen3-0.6B Q8_0`.
- Mitigación: fallback automático e invisible a `llama-server` en Windows o CPUs sin AVX2.

## 6. Alternativas o enfoques posibles

Aplicar primero la optimización de flags CPU pura en `llama-server` (coste muy bajo, multiplataforma) antes de construir el adaptador opcional `BackendLlmAsm` para Linux.

## 7. Criterio de activación o cierre

- **Motivo de cierre:** Implementada en `src/guarida_manager/coordinador_cpu.py`, `src/guarida_manager/engine/llm_asm_client.py`, endpoints `/api/coordinador/*` y Fase 9 (`test_coordinador_cpu.py` `3/3 OK`).
- **Referencias vinculadas:** [`ADR-017`](../../DECISIONES/ADR-017-adopcion-selectiva-llm-asm-y-coordinador-cpu.md)
