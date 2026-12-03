# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Optimización Adaptativa de Contexto y Memoria (*Context Cache Awareness*)
- **Identificador:** ADR-015
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-28
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Validado
- **Ubicación en el proyecto:** `src/guarida_manager/projects/contexto_adaptativo.py`, `destilador_memoria.py`, `cola_contexto.py`, `reranker_routing.py`, `herramientas/bench_adr0015.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

En sesiones largas de programación, inyectar RAG y memoria sin control satura la ventana de contexto o invalida el prefijo de la caché KV (`cache_n`), obligando a recomputar miles de tokens de prefill.

**Objetivo principal:**

Optimizar qué entra al contexto mediante presupuesto adaptativo, destilación asíncrona de hechos (`ficha_l1`), prefetch JIT con cola de prioridades y reranking determinista bajo la regla invariante: **ninguna optimización de contexto debe degradar silenciosamente `cache_n`**.

## 3. Análisis de alternativas y decisiones

**Arquitectura modular M1–M4:**

1. **M1 (`contexto_adaptativo.py`):** Presupuesto dinámico RAG (`512`, `1.500`, `3.000`, `6.000` tokens según complejidad), poda de herramientas por categoría (`persistente`, `tarea_activa`, `recuperable`, `descartable`) y `EstadoCacheSesion` (`filtrar_rag_ya_en_kv`, `compactar_si_necesario`).
2. **M2 (`destilador_memoria.py`):** Consolida `hechos_proyecto` en `ficha_l1` compacta por sujeto en Zona 2 versionada (`l1_version`) sin tocar Zona 1 (`system`).
3. **M3 (`cola_contexto.py`):** Cola `P0–P4` para que prefetch JIT y consolidación no compitan con la inferencia activa (`P0`).
4. **M4 (`reranker_routing.py`):** Reordenación determinista sobre `indice_hibrido.py` y enrutamiento por holgura real.

## 4. Funcionamiento interno

El prompt se segrega en Zona 1 (inmutable), Zona 2 (`ficha_l1` versionada) y Zona 3 (dinámica filtrando bloques RAG ya presentes en KV).

## 5. Algoritmos y lógica de decisión

Ver `docs/ALGORITMOS/planificador_contexto_adaptativo.md` y `docs/ALGORITMOS/destilador_memoria_y_compresion.md`.

## 6. Elección tecnológica

Python puro determinista (cero llamadas extra al LLM para planificar contexto).

## 7. Seguridad, rendimiento y mantenimiento

**Resultados empíricos verificados (`herramientas/bench_adr0015.py` sobre `Qwen3-4B-Q4_K_M`, 2 rondas alternadas):**
- Tokens `prompt_n`: `5295,5 -> 3544,0` (**`-33,1 %`**; en frío `-46,4 %`).
- `cache_hit_ratio_t2_t3`: `47,2 % -> 54,1 %` (en frío `26,9 % -> 54,1 %`, `2,01x`).
- Tiempo prefill: `49442,94 ms -> 31172,95 ms` (**`-37,0 %`**).
- Latencia total: `82870,96 ms -> 60918,82 ms` (**`-26,5 %`**; en frío `-36,8 %`).
- Decode medio: `16,54 -> 21,17 t/s` (**`+28,0 %`**).
- Caracteres memoria/turno: `2208 -> 1465` (`-33,7 %`); RAG: `19423 -> 10416` (`-46,4 %`).

## 8. Integración y pruebas

Validado con `herramientas/bench_adr0015.py` y tests en `tests/test_proyectos.py` y `tests/test_cache.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-28 | ADR 0015 original | Context Cache Awareness M1–M4 | -37% prefill y -26,5% latencia |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-014`, `ADR-012`, `ADR-009`
- **Módulos relacionados:** `docs/MODULOS/contexto_adaptativo_y_memoria.md`, `docs/MODULOS/cache_kv_y_slots.md`
- **Algoritmos relacionados:** `docs/ALGORITMOS/planificador_contexto_adaptativo.md`
