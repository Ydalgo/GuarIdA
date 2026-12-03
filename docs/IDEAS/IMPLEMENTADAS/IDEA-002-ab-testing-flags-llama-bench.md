# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Pruebas A/B empíricas de `--lookup-cache`, `-md` (draft) y `--ctx-shift` con `llama-bench`
- **Identificador:** IDEA-002
- **Fecha de propuesta:** 2026-11-15
- **Estado:** Implementada
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Motor de Afinamiento (`tuning/`) y `engine/server.py`

## 2. Origen y motivación

Surge de las limitaciones registradas en `ADR-011` y `ADR-014`: activar `--cache-reuse` y `-tb` fue seguro, pero `--lookup-cache`, `-md` (modelo borrador) y `--ctx-shift` requieren medición A/B rigurosa porque su beneficio depende del hardware y del modelo.

## 3. Descripción de la propuesta

Añadir una sub-etapa A/B automatizada en `tuning/buscador.py` que mida `tok/s`, TTFT, memoria pico y puerta de calidad (`Q`) activando y desactivando `--ctx-shift` y decodificación especulativa con borrador (`-md` cuando exista holgura de VRAM).

## 4. Beneficios esperados

Decidir con evidencia empírica por máquina si conviene activar `-md` o `--ctx-shift` sin degradar calidad ni provocar OOM.

## 5. Riesgos, coste y dependencias

Aumenta ligeramente el tiempo de calibración en perfil `exhaustivo`; requiere tener descargado un modelo borrador compatible (`0.5B`).

## 6. Alternativas o enfoques posibles

Mantenerlos únicamente como flags opt-in avanzados o integrarlos solo en perfil `exhaustivo`.

## 7. Criterio de activación o cierre

- **Motivo de cierre:** Implementada en `tuning/capacidades.py`, `tuning/perfiles.py` (`probar_ab_flags_avanzados=True` en perfil `exhaustivo`) y `tuning/buscador.py` (`evaluar_ab_flags_avanzados`), verificada en `tests/test_tuning.py`.
- **Referencias vinculadas:** [`ADR-011`](../../DECISIONES/ADR-011-correcciones-auditoria-rag-proyectos.md), [`ADR-014`](../../DECISIONES/ADR-014-optimizacion-motor-inferencia-n0-n1.md), [`ADR-023`](../../DECISIONES/ADR-023-subetapa-ab-flags-avanzados-tuning.md)
