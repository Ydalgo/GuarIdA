# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Adopción Selectiva de Técnicas de `llm.asm` y Coordinador CPU Ultraligero
- **Identificador:** ADR-017
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-02
- **Última modificación:** 2026-12-02
- **Estado:** Propuesto (en backlog de desarrollo)
- **Ubicación en el proyecto:** `app/guarida_manager/engine/server.py`, `engine/base.py`, futuro `engine/llm_asm_client.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

`alesha-pro/llm.asm` en Linux x86-64 logra entre 18 % y 36 % más velocidad en CPU que `llama.cpp` (`-ngl 0`) ejecutando `Qwen3-0.6B` en `Q8_0` gracias a kernels `INT8xINT8` AVX2 (`FAST_Q8=1`), *spin-barriers* propios y KV cache contiguo. Aunque no sirve como motor principal (sin GPU/Vulkan, limitado a x86-64 AVX2 Linux ELF y un único modelo), sí aporta lecciones valiosas para escenarios solo-CPU y coordinadores ligeros.

**Objetivo principal:**

Adoptar selectivamente las optimizaciones de CPU pura en `llama-server` y diseñar un coordinador ultraligero (`0.5B–0.6B` `Q8_0`) residente en CPU para liberar el 100 % de VRAM/GTT a los especialistas GPU.

## 3. Análisis de alternativas y decisiones

1. **Sustituir `llama.cpp` por `llm.asm`:** Descartado (pierde GPU/Vulkan, Windows, multi-modelo y *tool calling*).
2. **Ignorar `llm.asm` completamente:** Descartado (desaprovecharía mejoras medibles en CPU pura y enrutamiento).
3. **Adopción selectiva en 3 frentes (Elegida):**
   - **A. Modo CPU puro en `llama-server` (`n_gpu_layers == 0`):** `--poll 50..100`, `-t` = núcleos físicos reales (sin SMT) y `--mlock` opcional si sobra RAM.
   - **B. Coordinador ultraligero en CPU + Especialistas en GPU:** `0.5B–0.6B Q8_0` (~650 MB RAM) + futuro `BackendLlmAsm` opcional solo en Linux x86-64/WSL2 con fallback transparente a `llama-server`.
   - **C. Referencia de techo de silicio CPU en Laboratorio (Fase 4/5).**

## 4. Funcionamiento interno

Pendiente de implementación: al detectar `n_gpu_layers == 0`, `server.py` aplicará perfil CPU spin-wait y núcleos físicos; en Fase 9 de agentes, un coordinador ligero en CPU enrutará hacia especialistas GPU sin desalojar VRAM.

## 5. Algoritmos y lógica de decisión

Regla de selección CPU vs GPU y enrutamiento por coste de tarea (`BackendLlmAsm` en Linux AVX2/FMA -> fallback `llama-server`).

## 6. Elección tecnológica

Python estándar + `llama-server` + eventual adaptador binario ELF `llm.asm` en Linux x86-64.

## 7. Seguridad, rendimiento y mantenimiento

- **Riesgo mitigado:** Cero ruptura en Windows o CPUs sin AVX2/FMA gracias al fallback obligatorio a `llama-server`.

## 8. Integración y pruebas

Pendiente de implementación; criterios de aceptación definidos en `IDEA-001`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-02 | Creación ADR 0017 | Análisis de `alesha-pro/llm.asm` | Hoja de ruta CPU y coordinador ligero |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-014`, `ADR-016`
- **Ideas relacionadas:** `docs/IDEAS/PLANIFICADAS/IDEA-001-coordinador-cpu-y-backend-llm-asm.md`
