# ADR 0014: Optimización del motor de inferencia (niveles N0 y N1) y hoja de ruta F6

* **Estado:** Aceptado e Implementado (Fase 6 completada: Lotes 1, 2 y 3)
* **Fecha:** 2026-11-28
* **Contexto:** Cierre del estudio de arquitectura de inferencia abierto en [ADR 0013](0013-estudio-arquitectura-inferencia.md). Rama `estudio/motores-inferencia`.

---

## 1. Contexto y evidencias (F0–F4)

Para decidir si GuarIdA debía sustituir `llama-server`, adoptar motores alternativos o exprimir su propio stack, se ejecutó el protocolo definido en [02_protocolo_benchmark.md](../estudio_inferencia/02_protocolo_benchmark.md) sobre hardware doméstico real (**Perfil B**):

* **Hardware medido:** `11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz` (4C/8T), `31,64 GB RAM`, `Intel(R) Iris(R) Xe Graphics` (`Vulkan0`, `15,82 GB` GTT compartida), Windows 11.
* **Fase 2 (línea base + experimentos N0):** 88 mediciones sobre `qwen2.5-3b-instruct-q4_k_m.gguf` con `llama-server b12017` ([04_resultados_f2_linea_base.md](../estudio_inferencia/04_resultados_f2_linea_base.md)).
* **Fase 3 (análisis de 20 técnicas `T1–T20`):** mapeo frente al código real de GuarIdA ([03_catalogo_tecnicas.md](../estudio_inferencia/03_catalogo_tecnicas.md)).
* **Fase 4 (laboratorio multimotor):** comparativa directa de 8 perfiles sobre el mismo archivo `Qwen3-4B-Q4_K_M.gguf` (`2.381,59 MiB`, sufijo `/no_think` uniforme) entre `llama.cpp b12017`, `llama.cpp b12823` (`v1.1.0-dev`), `DynaLM v0.6.0`, `mistral.rs v0.9.5` y `OpenVINO GenAI 2026.4.1` ([05_resultados_f4_laboratorio.md](../estudio_inferencia/05_resultados_f4_laboratorio.md)).

---

## 2. Matriz de decisión ponderada (Perfil B · `Qwen3-4B Q4_K_M`)

Pesos alineados con las preguntas de investigación del estudio:
* **P1 · Rendimiento / recurso (30 %):** velocidad en `B`/`C`, arranque y RAM pico.
* **P2 · Carga de agente y prefijos (25 %):** TTFT multiturno (`F_estable`) y reutilización de caché KV.
* **P4 · Especulación en código (15 %):** aceleración sin pérdida en edición de código (`G`).
* **P6 · Coste para GuarIdA (30 %):** licencia compatible GPL-3.0, offline, formato único GGUF, soporte de *tool calling* y mantenimiento en Windows/Linux.

| Motor (Perfil B) | P1 (30 %) | P2 (25 %) | P4 (15 %) | P6 (30 %) | Veredicto |
|---|---|---|---|---|---|
| **`llama-server b12823` (`v1.1.0-dev` Vulkan)** | **9,5/10** (`B 12,96 t/s` +51 %, `C 14,42 t/s` +95 %, arranque `4,2 s`) | **9,5/10** (`F T3 2,64 s`, `id_slot`, `cache_prompt`, `--slot-save-path`) | **10/10** (`G 42,16 t/s` con `--spec-type ngram-mod`, bit-idéntico) | **9,5/10** (MIT, GGUF único, *tool calling*, Win/Linux) | **Ganador (9,6/10)** |
| `llama-server b12017` (actual GuarIdA, Vulkan) | 6,5/10 (`B 8,57 t/s`, `C 7,41 t/s`) | 9,0/10 (`F T3 2,48 s`) | 9,5/10 (`G 40,19 t/s`) | 9,0/10 (flags antiguos sin actualizar) | Desplazado por `b12823` (8,3/10) |
| `DynaLM v0.6.0` (Vulkan / CPU) | 5,0/10 (arranque `1,6 s`, pero `C 6,20` Vulkan / `1,60 t/s` CPU) | 7,0/10 (`F T3 1,84 s` Vulkan) | 2,0/10 (`G 5,58 t/s`) | 4,0/10 (sin *tool calling* en `v0.6.0`) | Descartado (4,8/10) |
| `OpenVINO GenAI 2026.4.1` (GPU/CPU, GGUF directo) | 3,5/10 (arranque `24,5–30,5 s`, RAM `8,4–9,6 GB`, `C 6,50 / 3,53 t/s`) | 5,5/10 (`F T3 4,45 s`) | 2,0/10 (`G 5,42 t/s`) | 4,5/10 (GGUF subóptimo; exigiría duplicar catálogo a IR) | Descartado (4,1/10) |
| `mistral.rs v0.9.5` (CPU) | 2,0/10 (`B TTFT 57,96 s`, `>7 min` en `C`, RAM `8,90 GB`) | — | — | 6,5/10 (MIT, pero sin ventaja en Perfil B) | Descartado (<3,5/10) |

> **Nota sobre Perfiles C/D (GPU dedicada NVIDIA/AMD y MoE grandes):** `ik_llama.cpp`, `Strata`, `RustingStrata`, `MLC LLM`, `KTransformers` y `ExLlamaV3` no aplican a Perfil B Intel CPU/iGPU y no justifican hoy el coste de mantener un segundo runtime N2. Quedan documentados en [01_inventario_candidatos.md](../estudio_inferencia/01_inventario_candidatos.md) como referencia diferida.

---

## 3. Decisión arquitectónica por niveles (N0–N4)

### Nivel N0 + N1 · Aprobado (eje principal de GuarIdA)
1. **Mantener `llama-server` como motor único por defecto y GGUF como formato único del catálogo.**
2. **Actualizar el binario distribuido (`N1`):** cambiar `GestorBinariosLlama.BUILD_PREDETERMINADO` en `app/guarida_manager/downloader/binaries.py` de `b12017` a **`b12823`** (o release equivalente `v1.1.0-dev+` con SHA-256 oficiales verificados para Windows, Linux y macOS). En `Qwen3-4B Q4_K_M` sobre Iris Xe Vulkan aporta **+51 %** en `B` (`8,57 -> 12,96 t/s`), **+95 %** en `C` (`7,41 -> 14,42 t/s`) y recorta el TTFT de `Q` de `10,81 s` a `1,67 s`.
3. **Actualizar flags en `LlamaServerConfig` (`app/guarida_manager/engine/server.py`):** F2 detectó flags eliminados o deprecados respecto a `b12017`/`b12823`. Se migra con comprobación defensiva contra `--help`:
   * `-lm none` (**T1**, sustituyendo `--no-mmap` eliminado) en carga GTT Windows.
   * `--no-ui` (frente a `--no-webui` deprecado).
   * `--spec-type ngram-mod` (**T9**) y `--spec-draft-n-max` / `--spec-draft-n-min` / `--spec-draft-p-min` (sustituyendo `--draft-max` / `--lookup-cache`).
   * `--slot-save-path` (**T6**), `-ctk` / `-ctv` independientes (**T4**) y flags MoE (`-cmoe`, `--moe-cache-mib`, `--moe-cache-cpu-share`, **T10**).
4. **Aplicar *cache-aware prompting* (`T6 + T17`) en el arnés:**
   * Eliminar `{len(docs_idx)} archivos indexados` de `prompt_sistema` en `chat.py` y `web/server.py` (en F2 estabilizar el prefijo redujo el TTFT del turno 3 de **37,71 s a 0,72 s**, >52× más rápido).
   * Mover `ctx_memoria` del final del mensaje de usuario a un bloque estable tras `prompt_sistema`.
   * Exponer `id_slot` y `cache_prompt` en `engine/client.py` (`id_slot=0`, `cache_prompt=True` en sesión monousuario) y añadir `guardar_slot` / `restaurar_slot` / `borrar_slot` vía `/slots/{id}?action=save|restore|erase` (`N0-4` midió ~50 ms de restauración con 5.396 tokens recuperados).
   * Suprimir las 2 llamadas redundantes a `/tokenize` previas a cada turno cuando el presupuesto de contexto ya esté acotado.
5. **Activar `--spec-type ngram-mod` (`T9`) en perfil de código/agente:** 0 VRAM extra, salida **bit-idéntica** en greedy (SHA-256 verificado en F2) y aceleración de **4,1×** en F2 (`46,33 t/s`) y **`42,16 t/s`** en F4 (`G`).
6. **Corrección empírica sobre `T5 + T4` (`-fa` + KV `q8_0`):** frente a la hipótesis teórica de F3, F2 midió en Intel Iris Xe Vulkan una penalización de ~33 % en decode (`8,34` vs `12,44 t/s`) y menor prefill (`48,2` vs `78,9 t/s`) a cambio de ahorrar ~600–1.000 MB de memoria. **Decisión:** NO activar `-fa` + KV `q8_0` por defecto cuando exista holgura de memoria; habilitarlo solo como perfil de ahorro de VRAM/GTT o cuando el afinador empírico (`tuning/`) demuestre ganancia neta en la GPU concreta del usuario.
7. **Evolución del afinador (`app/guarida_manager/tuning/`):** incorporar escenarios cortos `F` (multiturno) y `G` (edición de código), puerta de calidad previa al scoring (**T13**), métrica de tiempo total hasta acierto y detección de inflación `<think>` (**T20**), además de detección ISA (**T2**).

### Nivel N2 · Descartado para Perfil B
No se integran `DynaLM`, `mistral.rs`, `OpenVINO GenAI` ni formatos distintos de GGUF.

### Nivel N3 ligero · Aprobado (`T16`)
Introducir un puerto mínimo `MotorInferencia` + `TimingsNormalizados` en `app/guarida_manager/engine/base.py` con `AdaptadorLlamaServer`, manteniendo el código simple y sin capas especulativas para otros motores.

### Nivel N4 · Descartado
No desarrollar motor ni kernels propios. Mantener `T8` (DFlash2/EAGLE-3/MTP), `T11`, `T12`, `T14`, `T18` (KVMem) y `T19` (KV eviction) como referencia de estudio únicamente.

---

## 4. Plan de ejecución para Fase 6 (3 lotes verificables)

1. **Lote 1 · Ganancia inmediata en `app/` (prioridad #1):**
   * `app/guarida_manager/downloader/binaries.py`: actualizar `BUILD_PREDETERMINADO` a `b12823` y sus SHA-256 oficiales.
   * `app/guarida_manager/engine/server.py`: migrar flags (`-lm none`, `--no-ui`, `--spec-type`, `--slot-save-path`, `-ctk`/`-ctv`, MoE) con verificación en `--help`.
   * `app/guarida_manager/engine/client.py`: añadir `id_slot`, `cache_prompt`, `/props` y `guardar_slot`/`restaurar_slot`/`borrar_slot`.
   * `app/guarida_manager/chat.py` y `app/guarida_manager/web/server.py`: prefijo estable (`T6+T17`), `id_slot=0`, `cache_prompt=True`, eliminar las 2 llamadas redundantes a `/tokenize`.
   * Tests unitarios y verificación empírica en Perfil B.
2. **Lote 2 · Afinador y puertas de calidad:**
   * `app/guarida_manager/tuning/` (`capacidades.py`, `bateria.py`, `buscador.py`, `scoring.py`, `perfiles.py`): `-fa` + KV `q8_0` (`T5+T4`) condicional por holgura de memoria o ganancia medida, puerta de calidad y auditoría `<think>` (`T13+T20`), escenarios `F`/`G`, y detección ISA (`T2`).
3. **Lote 3 · Desacoplamiento ligero y Perfiles C/D:**
   * `app/guarida_manager/engine/base.py`: interfaz `MotorInferencia` + `TimingsNormalizados` (`T16`).
   * Soporte condicional opt-in para `T10` (reparto MoE) y `T7` (`-md` solo con holgura en GPU dedicada).

---

## 5. Consecuencias y criterios de revisión futura

* **Positivas:** mejora inmediata y medida en Perfil B sin multiplicar binarios ni formatos; eliminación de flags rotos en `engine/server.py`; base limpia para tests unitarios.
* **Negativas / riesgos:** dependencia de los cambios de CLI entre builds de `llama.cpp` (mitigada mediante detección en `--help` y actualización controlada de `CHECKSUMS_CONOCIDOS`); falta medición empírica propia en **Perfil C/D** (GPU dedicada NVIDIA/AMD).
* **Cuándo reabrir N2 o `T8`:** solo si una medición futura en Perfil C/D demuestra una ventaja clara (>25 % en tiempo total a acierto con puerta de calidad `Q` aprobada) frente a `llama-server` actualizado, o si `llama.cpp` consolida DFlash2/EAGLE-3 sin pérdida en hardware de consumo.
