# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Orquestador multi-agente paralelo (`Coder` / `Reviewer` / `Tester`) en worktrees Git aislados
- **Identificador:** IDEA-005
- **Fecha de propuesta:** 2026-11-04
- **Estado:** Implementada
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Roles (`roles.py`), Chat/Trabajo (Fase 9) y Herramientas (`git` worktree)

## 2. Origen y motivación

Desde `ADR-004` y `ADR-005`, GuarIdA está diseñado para separar roles (`Chat`, `Coder`, `Embedding`, `Visión`) y usar `git` portable para crear worktrees aislados donde aplicar y probar parches antes de tocar el código fuente del usuario.

## 3. Descripción de la propuesta

Implementar el bucle agéntico completo en Fase 9 usando `MensajeInterModelo` JSON: el coordinador descompone la tarea, el `Coder` genera el parche en un `git worktree` aislado, el `Tester` ejecuta `unittest`/`pytest` y el `Reviewer` valida calidad y seguridad antes de proponer la fusión al usuario.

## 4. Beneficios esperados

Automatización segura de edición, prueba y revisión de código 100 % offline sin riesgo de corromper la rama de trabajo principal.

## 5. Riesgos, coste y dependencias

Depende de la estabilidad de `git` portable (`ADR-005`), de la gestión multi-slot/swap de modelos o coordinador CPU (`ADR-017`) y de límites de seguridad en ejecución de comandos.

## 6. Alternativas o enfoques posibles

Ejecutar el bucle de forma secuencial (un solo modelo especialista activo en VRAM cada vez + coordinador ligero en CPU) en máquinas de 16 GB RAM.

## 7. Criterio de activación o cierre

- **Motivo de cierre:** Implementado en `src/guarida_manager/orquestador_agentes.py` con `GestorWorktreeAislado`, `OrquestadorMultiAgente`, validación de comandos/rutas/secretos, endpoints `/api/agents/status` y `/api/agents/run`, UI en Fase 9 y tests dedicados (`test_orquestador_agentes.py` + `test_web.py`).
- **Referencias vinculadas:** [`ADR-004`](../../DECISIONES/ADR-004-arquitectura-multi-rol-aprovisionamiento-flexible.md), [`ADR-005`](../../DECISIONES/ADR-005-persistencia-afinamiento-optimo-y-herramientas-bunker.md), [`ADR-017`](../../DECISIONES/ADR-017-adopcion-selectiva-llm-asm-y-coordinador-cpu.md), [`ADR-021`](../../DECISIONES/ADR-021-orquestador-multi-agente-worktree.md)
