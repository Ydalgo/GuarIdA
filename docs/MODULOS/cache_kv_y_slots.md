# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Gestión de Caché KV, Slots de Contexto y Preservación de Prefijos
- **Identificador:** MOD-KV-SLOTS
- **Versión:** 1.1
- **Fecha de creación:** 2026-11-28
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Validado
- **Ubicación en el proyecto:** `app/guarida_manager/engine/client.py`, `app/guarida_manager/contexto_adaptativo.py` (`EstadoCacheSesion`)
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

En sesiones agénticas multiturno, recomputar todo el prefijo del sistema y los fragmentos RAG ya leídos dispara el TTFT y el tiempo de prefill (`PP`). Además, cambiar dinámicamente contadores dentro del `prompt_sistema` invalida el KV cache completo del servidor (`cache_n = 0`).

**Objetivo principal:**

Preservar el prefijo estable por zonas, reutilizar `id_slot=0` con `cache_prompt=True`, guardar/restaurar slots en disco mediante `/slots/{id}?action=save|restore` y evitar reinyectar bloques RAG ya presentes en la caché KV de la sesión.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Recomposición completa de prompt en cada turno (`cache_prompt=False`).
- **Solución elegida:** Segregación estricta Zona 1 / Zona 2 (`l1_version`) / Zona 3 + `EstadoCacheSesion` + `--slot-save-path` en `llama-server b12823` (`ADR-014`, `ADR-015`).

## 4. Funcionamiento interno

1. Zona 1 (`system`) permanece inmutable durante toda la sesión.
2. Zona 2 (`ficha_l1` de proyecto) solo cambia cuando `l1_version` avanza.
3. `EstadoCacheSesion` registra `prefix_version`, `l1_version`, `slot`, `ultimo_cache_n`, `ultimo_cache_hit_ratio` y `historial_kv`.
4. `filtrar_rag_ya_en_kv()` evita duplicar bloques RAG que siguen dentro de la ventana activa KV, y `compactar_si_necesario()` protege el presupuesto `ctx_size`.

## 5. Algoritmos y lógica de decisión

- Cálculo de `cache_hit_ratio = cache_n / (cache_n + prompt_n)`.
- Deduplicación de bloques RAG ya presentes en `historial_kv`.

## 6. Elección tecnológica

HTTP local contra `/slots` de `llama-server b12823` y estructuras de control deterministas en Python.

## 7. Seguridad, rendimiento y mantenimiento

- **Rendimiento verificado:** Reducción de TTFT turno 3 de `37,71 s` a `0,72 s` (`ADR-014`); subida de `cache_hit_ratio_t2_t3` en frío de `26,9 %` a `54,1 %` y `-37,0 %` tiempo de prefill en `ADR-015`.

## 8. Integración y pruebas

Integrado en `chat.py`, `web/server.py` y validado con `herramientas/bench_adr0015.py` y `tests/test_engine.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-28 | `id_slot`, `cache_prompt`, `/slots` save/restore | ADR-014 | TTFT >52x más rápido |
| 1.1 | 2026-11-28 | `EstadoCacheSesion` y deduplicación RAG KV | ADR-015 | 2,01x acierto KV en frío |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-014`, `ADR-015`
- **Módulos relacionados:** `docs/MODULOS/motor_inferencia_llama.md`, `docs/MODULOS/contexto_adaptativo_y_memoria.md`
