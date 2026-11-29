# ADR 0015: Optimización Adaptativa de Contexto y Memoria (*Context Cache Awareness*)

* **Estado:** Aceptado, Implementado y Validado (M1–M4 + *KV-preserving* validados empíricamente; listo para fusión a `main`)
* **Fecha:** 2026-11-28
* **Contexto:** Rama `feat/adr-0015-contexto-adaptativo`. Evolución del arnés de contexto y memoria sobre [ADR 0009](0009-arbol-nodos-ast-compresion-bpe-y-comparativa-modelos.md), [ADR 0011](0011-correcciones-auditoria-rag-proyectos.md), [ADR 0012](0012-arquitectura-persistencia-grafo-ast-y-vlm.md) y [ADR 0014](0014-optimizacion-motor-inferencia-n0-n1.md).

---

## 1. Contexto y regla invariante

Con el **ADR 0014** cerrado y fusionado en `main`, `llama-server b12823` junto al ensamblado por zonas (`T6+T17`) y `--spec-type ngram-mod` (`T9`) resuelven la eficiencia física del motor de inferencia. El siguiente cuello de botella en sesiones largas de programación y documentación es **qué entra en la ventana de contexto y cómo evoluciona la memoria** sin destruir la caché KV del servidor.

> **Regla invariante (*Context Cache Awareness*):** *ninguna optimización de contexto debe degradar silenciosamente la reutilización de la caché KV (`cache_n`).*

Para cumplirla, el prompt se mantiene segregado en zonas con ciclo de vida independiente:
1. **Zona 1 (`system` inmutable):** directivas base del entorno y del proyecto activo.
2. **Zona 2 (`memoria_proyecto` / `ficha_l1` versionada):** hechos declarativos activos y futura ficha consolidada. Si cambia Zona 2, se versiona `l1_version` sin mutar Zona 1.
3. **Zona 3 (dinámica por turno):** historial limpio + fragmentos RAG bajo presupuesto adaptativo + salidas de herramientas podadas.

---

## 2. Arquitectura modular (M1–M4)

El diseño se divide en cuatro módulos independientes e incrementales:

1. **M1 · *Adaptive Context Budget* (Prioridad #1 · en ejecución):**
   - Controlador determinista (cero llamadas extra al LLM) en `app/guarida_manager/contexto_adaptativo.py`.
   - Asigna presupuesto de tokens RAG (`512`, `1.500`, `3.000`, `6.000` tokens según complejidad `baja` / `media` / `alta` / `muy_alta` y espacio libre en ventana), ajusta `top_k` y la expansión multihop del grafo AST, deduplica y recorta bloques sin romper el presupuesto.
   - Política de poda de salidas de herramientas por categoría (`persistente`, `tarea_activa`, `recuperable`, `descartable`): nunca elimina información relevante para una tarea activa solo por antigüedad.
   - `EstadoCacheSesion`: mantiene `prefix_version`, `l1_version`, `slot`, `last_context_tokens`, `ultimo_cache_n` y `ultimo_cache_hit_ratio`.
2. **M2 · *Async Memory Distillation*:**
   - Consolidación asíncrona de `hechos_proyecto` (`activo`/`superseded`) en una `ficha_l1` compacta y versionada (`proyectos -> hechos_proyecto / ficha_l1 / historial_fichas`), ejecutada al cerrar sesión, por umbral de hechos o bajo petición.
3. **M3 · *Just-in-Time Retrieval & Prefetch*:**
   - Separación estricta entre recuperación disponible en segundo plano (incluyendo vigilancia de cambios en disco) e inyección al prompt, con cola de prioridades `P0–P4` para que ni el prefetch ni la consolidación compitan con la inferencia activa (`P0`).
4. **M4 · *Lightweight Reranking & Routing*:**
   - Reordenación determinista sobre el índice híbrido (`indice_hibrido.py`) y enrutamiento opcional por recursos cuando el equipo disponga de holgura real de RAM/VRAM.

---

## 3. Criterios de validación

Cada módulo se valida comparando **GuarIdA base (`ADR 0014`)** frente a **`ADR 0014 + ADR 0015`** sobre:
* **TTFT** y **Prefill** (sin regresiones por invalidación de prefijo).
* **`cache_hit_ratio`** (`cache_n / (cache_n + prompt_n)`).
* **Reducción de tokens RAG** y **latencia total**.
* **Recall@K** y **exactitud técnica** de las respuestas.

---

## 4. Resultados empíricos medidos (ADR 0014 vs ADR 0014 + ADR 0015)

Benchmark reproducible ejecutado con [`herramientas/bench_adr0015.py`](../../herramientas/bench_adr0015.py) sobre `llama-server b12823` y `Qwen3-4B-Q4_K_M.gguf` (`n_gpu_layers=99`, `ctx_size=4096`, `batch_size=512`, `ubatch_size=512`, corpus real de 7 archivos de GuarIdA, 20 hechos en 5 sujetos, salida de herramienta en Turno 2, prefetch JIT en Turno 3, servidor único con `--slot-save-path`, *warmup* previo y 2 rondas alternadas `A->B` / `B->A`):

### Media global (2 rondas alternadas · `R1` y `R2`)

| Métrica agregada (3 turnos) | ADR 0014 (base) | ADR 0014 + ADR 0015 (M1–M4 + KV) | Diferencia |
| :--- | ---: | ---: | ---: |
| Tokens de prompt evaluados (`prompt_n`) | `5295,5` | `3544,0` | **`-1751,5` (`-33,1%`)** |
| Ratio de acierto caché KV en T2–T3 (`cache_hit_ratio_t2_t3`) | `0,4724` (`47,2%`) | `0,5411` (`54,1%`) | **`+0,0687` (`+14,5%` rel.)** |
| Tiempo de prefill acumulado (`total_prompt_ms`) | `49442,94 ms` | `31172,95 ms` | **`-18269,99 ms` (`-37,0%`)** |
| Latencia total acumulada (`total_wall_ms`) | `82870,96 ms` | `60918,82 ms` | **`-21952,14 ms` (`-26,5%`)** |
| Velocidad media de decode (`media_predicted_per_second`) | `16,54 t/s` | `21,17 t/s` | **`+4,63 t/s` (`+28,0%`)** |
| Caracteres de memoria por turno | `2208` | `1465` (`ficha_l1` compacta) | **`-743` (`-33,7%`)** |
| Caracteres de contexto RAG (3 turnos) | `19423` | `10416` | **`-9007` (`-46,4%`)** |
| Bloques RAG deduplicados entre turnos (`bloques_rag_dedup_kv`) | `0` | `5` | **`+5`** |
| Aciertos de prefetch JIT (`prefetch_hits`) | `0` | `1` | **`+1`** |

### Ronda 1 en frío (`R1`: primer arranque de prompts sin caché previa en RAM)

| Métrica agregada (Ronda 1) | ADR 0014 (`R1`) | ADR 0014 + ADR 0015 (`R1`) | Diferencia |
| :--- | ---: | ---: | ---: |
| Tokens de prompt evaluados (`prompt_n`) | `8285` | `4444` | **`-3841` (`-46,4%`)** |
| Tokens reutilizados en caché KV (`cache_n`) | `1913` | `3117` | **`+1204` (`+62,9%`)** |
| Ratio caché KV en T2–T3 (`cache_hit_ratio_t2_t3`) | `0,2692` (`26,9%`) | `0,5411` (`54,1%`) | **`2,01×` mayor** |
| Tiempo de prefill (`total_prompt_ms`) | `77934,04 ms` | `37895,28 ms` | **`-40038,76 ms` (`-51,4%`)** |
| Latencia total (`total_wall_ms`) | `126264,38 ms` | `79853,53 ms` | **`-46410,85 ms` (`-36,8%`)** |
| Velocidad media de decode | `7,56 t/s` | `8,72 t/s` | **`+1,16 t/s` (`+15,3%`)** |

*(Nota metodológica: en la Ronda 2, `--cache-reuse 256` reutilizó bloques de prompts idénticos ya vistos en la Ronda 1; por ello la Ronda 1 refleja el comportamiento real en frío y la media global consolida ambas rondas alternadas.)*

---

## 5. Cierre de ajustes realizados sobre el diagnóstico inicial

Los 4 puntos abiertos tras la primera prueba han quedado resueltos y verificados:
1. **Latencia total y protocolo de medición (Resuelto):** `bench_adr0015.py` usa un único servidor con `--slot-save-path`, *warmup* previo y 2 rondas alternadas (`A->B` y `B->A`). La latencia total cae **`-36,8%`** en frío (`126,26 s -> 79,85 s`) y **`-26,5%`** en media global (`82,87 s -> 60,92 s`).
2. **Preservación de caché KV entre turnos (Resuelto):** `EstadoCacheSesion` (`app/guarida_manager/contexto_adaptativo.py`) incorpora `historial_kv`, `filtrar_rag_ya_en_kv` y `compactar_si_necesario` (con margen conservador `// 3` integrado en `chat.py` y `web/server.py`), elevando `cache_hit_ratio_t2_t3` en frío del **`26,9%` al `54,1%`** (`70,4%` en Turno 2) y evitando desbordamientos de `ctx_size`.
3. **Compresión de `ficha_l1` (Resuelto):** `DestiladorMemoriaL1.destilar_hechos_a_ficha` (`app/guarida_manager/destilador_memoria.py`) emite una sola línea compacta por sujeto deduplicada con techo `max_tokens`, reduciendo Zona 2 un **`-33,7%`** (`2208 -> 1465` chars en 20 hechos / 5 sujetos).
4. **Benchmark representativo (Resuelto):** `bench_adr0015.py` indexa 7 archivos reales de GuarIdA y ejercita M1–M4 completo (poda de herramientas en T2: `2122 -> 601` chars; prefetch JIT en T3: `1` hit; deduplicación KV: `5` bloques).
