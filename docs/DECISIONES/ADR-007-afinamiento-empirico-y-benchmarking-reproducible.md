# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Afinamiento Empírico y Benchmarking Reproducible
- **Identificador:** ADR-007
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-07
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `app/guarida_manager/tuning/` (`capacidades.py`, `perfiles.py`, `buscador.py`, `ejecutor.py`, `bateria.py`, `scoring.py`, `informes.py`, `__main__.py`)
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

El lanzamiento por defecto de `llama-server` desaprovecha la aceleración Vulkan/CUDA/CPU, pero un barrido por fuerza bruta de todas las combinaciones ($ngl \times t \times c \times b \times ub \times kv \times fa$) exigiría miles de arranques inviables en tiempo.

**Objetivo principal:**

Construir un subsistema de afinamiento por etapas con poda temprana, descubrimiento dinámico de capacidades del binario y batería de estrés estadísticamente reproducible.

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Rejilla cartesiana completa:** Inviable por tiempo de ejecución (miles de ejecuciones).
2. **Heurísticas estáticas por tabla:** No reflejan peculiaridades reales del driver Vulkan/GTT ni de cada versión de `llama-server`.
3. **Búsqueda por etapas + poda temprana + estadística bootstrap (Elegida):**
   - `capacidades.py`: inspecciona `--version`, `--help`, `--list-devices` y persiste en `capacidades_binario`.
   - `perfiles.py`: `PerfilBarrido` y `PerfilBateria` versionados por SHA-256 canónico (`rapido` ~10 min, `estandar` ~45 min, `exhaustivo`).
   - `buscador.py`: Etapas 0..5 (baseline -> búsqueda binaria `ngl` -> hilos CPU -> `batch`/`ubatch` -> FlashAttention + KV `f16`/`q8_0`/`q4_0` -> contexto 2k..32k) con poda temprana.
   - `ejecutor.py` y `bateria.py`: puerto dinámico, monitor de RAM/VRAM daemon, pruebas PP/TG/TTFT/mixto/JSON, `cache_prompt=False`, `temperature=0`, `ignore_eos=True`, repeticiones adaptativas si $CV > 5\%$ e IC 95% bootstrap.
   - `scoring.py` e `informes.py`: objetivos `chat`, `batch`, `agente_contexto_largo`, `equilibrado`, frente de Pareto y exportación CSV/JSON.

## 4. Funcionamiento interno

1. Detecta capacidades reales del binario en `capacidades_binario`.
2. Ejecuta etapas secuenciales conservando el mejor candidato parcial.
3. Lanza pruebas en puerto libre monitorizando memoria y clasificando fallos (`OOM`, `flag desconocido`, `timeout`).
4. Calcula scoring multi-objetivo y persiste sesiones en `bench_sesiones`, `bench_configs`, `bench_ejecuciones` y `configuraciones_optimas`.

## 5. Algoritmos y lógica de decisión

- Búsqueda binaria de `ngl` máximo estable + exploración coordinada por etapas + poda temprana frente al umbral del mejor candidato + remuestreo bootstrap no paramétrico para IC 95% + desempate por menor memoria cuando solapan ICs.

## 6. Elección tecnológica

100 % biblioteca estándar de Python (`subprocess`, `statistics`, `random`, `json`, `csv`) + `psutil` para monitorización de árbol de procesos.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Lista blanca `FLAGS_CANDIDATOS_EXPLORABLES` contra inyección de flags y puertos dinámicos sin colisión.
- **Rendimiento:** Presupuesto temporal acotado por perfil.

## 8. Integración y pruebas

Accesible vía CLI (`python -m guarida_manager.tuning`), menú y API web Fase 4. Cubierto por `tests/test_tuning.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-07 | ADR 0007 original | Afinamiento empírico reproducible | Optimización automática por hardware |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-005`, `ADR-014`, `ADR-016`
- **Módulos relacionados:** `docs/MODULOS/motor_afinamiento_y_tuning.md`
- **Algoritmos relacionados:** `docs/ALGORITMOS/afinamiento_empirico_y_scoring.md`
