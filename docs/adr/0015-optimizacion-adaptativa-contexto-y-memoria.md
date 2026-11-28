# ADR 0015: Optimización Adaptativa de Contexto y Memoria (*Context Cache Awareness*)

* **Estado:** Aceptado (en ejecución: M1, M2 y M3 completados; siguiente: M4)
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
