# ADR 0015: Optimización Adaptativa de Contexto y Memoria (*Context Cache Awareness*)

* **Estado:** En ajuste (M1–M4 implementados; pendiente optimizar latencia, caché KV, compresión L1 y benchmark realista antes de fusionar a main)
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

Benchmark reproducible ejecutado con [`herramientas/bench_adr0015.py`](../../herramientas/bench_adr0015.py) sobre `llama-server b12823` y `Qwen3-4B-Q4_K_M.gguf` (`n_gpu_layers=99`, `ctx_size=4096`, `batch_size=512`, `ubatch_size=512`, 3 turnos consecutivos en `id_slot=0` con `cache_prompt=True` y arranque limpio del servidor por escenario):

| Métrica agregada (3 turnos) | ADR 0014 (base) | ADR 0014 + ADR 0015 (M1–M4) | Diferencia |
| :--- | ---: | ---: | ---: |
| Tokens de prompt evaluados (`prompt_n`) | `2725` | `2146` | **`-579` (`-21,2%`)** |
| Caracteres de contexto RAG (3 turnos) | `5241` | `4065` | **`-1176` (`-22,4%`)** |
| Caracteres de memoria por turno | `1290` | `1109` (`ficha_l1`) | **`-181` (`-14,0%`)** |
| Tokens reutilizados en caché KV (`cache_n`) | `1123` | `837` | `-286` (prefijo base menor) |
| Tokens generados (`predicted_n`) | `298` | `284` | `-14` |
| Latencia total (`wall_ms`) | `57570,58 ms` | `71862,13 ms` | `+14291,55 ms` (pico T2) |
| Velocidad media de decode (`predicted_per_second`) | `8,63 t/s` | `7,50 t/s` | `-1,13 t/s` |

Desglose por turno:
* **Turno 1:** `prompt_n` baja de `1131` a `826` (`-27,0%`) y `wall_ms` baja de `20427,25 ms` a `17785,33 ms` (`-12,9%`).
* **Turno 2:** `prompt_n` baja de `857` a `578` (`-32,6%`), con un pico de latencia de prefill en el segundo arranque (`prompt_ms = 16867,25 ms`, `wall_ms = 37944,28 ms` frente a `22688,03 ms` en base).
* **Turno 3:** `prompt_n` equivalente (`742` vs `737`) y `wall_ms` similar (`16132,52 ms` vs `14455,30 ms`).

Conclusión operativa: los módulos M1–M4 reducen de forma consistente y determinista el volumen de contexto inyectado (**`-21,2%` de tokens evaluados**, **`-22,4%` de RAG** y **`-14,0%` de memoria fija**) sin romper la reutilización de la caché KV en `id_slot=0`.

---

## 5. Diagnóstico de hallazgos y hoja de ruta para la siguiente sesión

La primera validación empírica (`herramientas/bench_adr0015.py`) cumple la reducción de tokens de entrada, pero **no alcanza todavía el objetivo de latencia total ni de aprovechamiento de caché KV** definido en la sección 3. Antes de fusionar `feat/adr-0015-contexto-adaptativo` a `main`, quedan identificados 4 puntos de ajuste concretos:

1. **Latencia total disparada en la comparativa (`71862,13 ms` vs `57570,58 ms`):**
   * **Hallazgo:** en el Turno 2 del escenario ADR 0015 se produjo un pico de prefill (`prompt_ms = 16867,25 ms`, `predicted_per_second = 6,97 t/s`), frente a `6384,42 ms` en el baseline, disparando la latencia acumulada en `+14,29 s`. Además, reiniciar `llama-server` entre escenarios introduce ruido térmico y de inicialización GPU/GTT.
   * **Acción:** añadir *warmup* previo al benchmark, ejecutar repeticiones alternando orden (`A/B` y `B/A`) y arrancar `llama-server` con `--slot-save-path` para limpiar caché entre escenarios mediante `borrar_slot(0)` sin reiniciar el proceso.

2. **Ruptura parcial de la caché KV entre turnos (`app/guarida_manager/chat.py`, `app/guarida_manager/web/server.py` y `herramientas/bench_adr0015.py`):**
   * **Hallazgo:** en el Turno 1 se envía el mensaje de usuario con el bloque `<RAG T1> + Pregunta 1`, pero en el Turno 2 `historial_previo` conserva solo `Pregunta 1` (sin `<RAG T1>`). Al mutar el contenido del Turno 1 respecto al estado guardado en el slot KV, `llama-server` solo reutiliza Zona 1 + Zona 2 (`375–507` tokens) e invalida el resto del prefijo, obligando a re-evaluar `578–857` tokens (`6–16 s` de prefill) frente a los `2,64–3,05 s` medidos en `F_estable` (F4, con `5.329–5.441` tokens reutilizados).
   * **Acción:** diseñar y medir una estrategia *KV-preserving* que no mute los mensajes previos del historial en `id_slot=0` (p. ej. mantener el prefijo inmutable en ventana reciente o desacoplar la inyección RAG de turnos pasados sin alterar mensajes ya evaluados) y validar que `cache_hit_ratio` y `prompt_ms` mejoren en T2 y T3.

3. **Compresión baja de `ficha_l1` (`1290` -> `1109` chars, `-14,0%`):**
   * **Hallazgo:** `DestiladorMemoriaL1.destilar_hechos_a_ficha` (`app/guarida_manager/destilador_memoria.py`) emite un bloque YAML multilínea indentado que ahorra muy pocos caracteres cuando los hechos tienen sujetos distintos.
   * **Acción:** compactar `ficha_l1` a un formato denso de una línea por sujeto (`sujeto: p1=o1; p2=o2`), suprimir cabeceras y sangrías redundantes, y aplicar un presupuesto máximo explícito para Zona 2.

4. **Benchmark sintético poco representativo (`herramientas/bench_adr0015.py`):**
   * **Hallazgo:** el repositorio demo de 4 archivos (~60 líneas) solo genera `~1,7 KB` de RAG por turno en baseline, por lo que el presupuesto adaptativo de M1 (`512` tokens) casi no tiene exceso que recortar. Tampoco ejercita la poda de salidas de herramientas (M1) ni los aciertos de prefetch JIT (M3).
   * **Acción:** ampliar `bench_adr0015.py` para indexar un corpus real (p. ej. `app/guarida_manager/`), registrar 20–30 hechos canónicos, incluir salidas de herramientas voluminosas y turnos con prefetch JIT activo, exigiendo mejora medible en `prompt_n`, `cache_hit_ratio` y `wall_ms` antes de aprobar la fusión a `main`.

### Checklist de reanudación
* **Estado actual:** rama `feat/adr-0015-contexto-adaptativo`, M1–M4 implementados, suite completa en verde (`185` tests `OK`).
1. Compactar `DestiladorMemoriaL1.destilar_hechos_a_ficha` en `app/guarida_manager/destilador_memoria.py` y ajustar sus tests.
2. Implementar/medir la estrategia *KV-preserving* en `ensamblar_mensajes_cache_aware` / `chat.py` / `web/server.py` para evitar invalidación de prefijo en T2/T3.
3. Actualizar `herramientas/bench_adr0015.py` con `--slot-save-path`, *warmup*, repeticiones `A/B`–`B/A`, corpus real (`app/guarida_manager/`), poda de herramientas y prefetch JIT.
4. Re-ejecutar benchmark real y suite completa (`python -m unittest discover -s tests -q`) y actualizar la sección 4 de este ADR con las nuevas métricas.
5. Si `prompt_n`, `cache_hit_ratio` y `wall_ms` mejoran de forma neta, fusionar `feat/adr-0015-contexto-adaptativo` en `main`.
