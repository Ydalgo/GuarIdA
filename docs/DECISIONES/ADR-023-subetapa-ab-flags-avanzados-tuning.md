# ADR-023: Sub-etapa A/B para `--ctx-shift`, `--lookup-cache` y `-md` en Tuning (`IDEA-002`)

## 1. Identificacion y metadatos

- **Identificador:** ADR-023
- **Fecha:** 2026-12-03
- **Estado:** Aceptada e implementada
- **Modulo o area afectada:** `src/guarida_manager/tuning/` (`capacidades.py`, `perfiles.py`, `buscador.py`)
- **Responsable:** Equipo GuarIdA

## 2. Que es

Sub-etapa A/B automatizada (`etapa_5b_ab_*`) dentro del perfil `exhaustivo` de `BuscadorAfinamientoEtapas` que compara frente a la mejor configuracion base la activacion de `--ctx-shift`, `--lookup-cache` y decodificacion especulativa con modelo borrador (`-md`).

## 3. Por que existe

Tal como se documento en [`ADR-011`](ADR-011-correcciones-auditoria-rag-proyectos.md) y [`ADR-014`](ADR-014-optimizacion-motor-inferencia-n0-n1.md), estos tres flags pueden acelerar la generacion en hardware compatible o degradar calidad/causar contencion de memoria en otros equipos, por lo que debian evaluarse con medicion A/B y puerta de calidad antes de adoptarse.

## 4. Alternativas consideradas

1. **Mantenerlos exclusivamente como flags manuales opt-in:** seguro, pero desaprovecha ganancias posibles en perfil `exhaustivo` cuando hay borrador `0.5B` o GPU dedicada.
2. **Sub-etapa A/B condicionada en perfil `exhaustivo` (Elegida):** los prueba de forma aislada solo si el binario soporta el flag (`DescubridorCapacidades`) y, para `-md`, solo tras superar `evaluar_viabilidad_borrador()` (>= 8 GB VRAM dedicada con holgura).

## 5. Como funciona realmente

1. `CapacidadesBinario` detecta `soporta_ctx_shift` y `soporta_lookup_cache` desde `llama-server --help`.
2. `PerfilBarrido` incorpora `probar_ab_flags_avanzados: bool = False`, activo por defecto unicamente en el perfil `exhaustivo`.
3. `BuscadorAfinamientoEtapas.evaluar_ab_flags_avanzados()` ejecuta hasta tres intentos A/B (`etapa_5b_ab_ctx_shift`, `etapa_5b_ab_lookup_cache`, `etapa_5b_ab_draft`) sobre la configuracion ganadora de Etapa 5; solo adopta cada flag si supera `mejor_score_global` con `estado == "ok"`.
4. El resultado ganador se propaga a Etapa 6 (`ctx_size`) y se guarda en `extra_args_json` de `ConfiguracionOptimaRegistro`.

## 6. Tecnologias y dependencias

- `src/guarida_manager/tuning/buscador.py` (`BuscadorAfinamientoEtapas`)
- `src/guarida_manager/tuning/capacidades.py` (`CapacidadesBinario`)
- `src/guarida_manager/tuning/perfiles.py` (`PerfilBarrido`)
- `src/guarida_manager/engine/server.py` (`LlamaServerConfig`)

## 7. Riesgos y limitaciones

- En equipos con iGPU/CPU (`evaluar_viabilidad_borrador` = `False`) la prueba con `-md` se omite automaticamente para evitar contencion de RAM compartida.
- El perfil `exhaustivo` anade hasta 3 iteraciones adicionales de bateria respecto a `estandar`.

## 8. Pruebas y verificacion

- Verificado en [test_tuning.py](../../tests/test_tuning.py) mediante `test_subetapa_ab_flags_avanzados_idea002`.

## 9. Historial de cambios y evolucion

| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-03 | Sub-etapa A/B (`--ctx-shift`, `--lookup-cache`, `-md`) en `exhaustivo` | Cerrar `IDEA-002` con evidencia empirica | Decision automatica segura sin OOM |

## 10. Referencias y trazabilidad

- [`ADR-011`](ADR-011-correcciones-auditoria-rag-proyectos.md)
- [`ADR-014`](ADR-014-optimizacion-motor-inferencia-n0-n1.md)
- [`IDEA-002`](../IDEAS/IMPLEMENTADAS/IDEA-002-ab-testing-flags-llama-bench.md)
