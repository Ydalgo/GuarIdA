# Traspaso del estudio (léeme primero)

> Documento para que cualquier persona u otro modelo pueda continuar el estudio sin el historial de la conversación. **Actualízalo al terminar cada sesión de trabajo.**

## Estado actual

- **Fecha de la última actualización:** 2026-11-28
- **Rama:** `estudio/motores-inferencia` (sale de `main` en `b0a4ef7`, ya subida a `origin`). **No fusionar en `main`** hasta que exista el ADR de decisión (F5) aceptado por el responsable del proyecto.
- **Fases cerradas:**
  - **F0 · Encuadre** (`0dc95b8`).
  - **F1 + Mini-F1b · Verificación de fuentes** (`927c629`, `4b8a872`).
  - **F3 · Estudio de técnicas `T1–T20`** (`9257cb0`).
  - **F2 · Línea base GuarIdA + N0** (`0c4a5f2`).
  - **F4 · Laboratorio multimotor en Perfil B** (`Qwen3-4B-Q4_K_M.gguf` en `i5-1135G7` + `Intel Iris Xe`, 8 perfiles medidos en `05_resultados_f4_laboratorio.md`).
  - **F5 · Síntesis y decisión** ([ADR 0014](../DECISIONES/ADR-014-optimizacion-motor-inferencia-n0-n1.md), `Aceptado`).
  - **F6 · Lote 1** (`b33f2d6`: `llama.cpp b12823`, flags modernos, `id_slot`/`cache_prompt`/`slots`/`timings`, `T6+T17` por zonas y `T9` `ngram-mod`).
  - **F6 · Lote 2** (`a63eb33`: `tuning/` con detección ISA `T2`, capacidades `b12823`, escenarios `F`/`G`, puerta `T13`, auditoría `<think>` `T20` y `T5+T4` condicional).
  - **F6 · Lote 3** (`engine/base.py` `MotorInferencia` ligero `T16`, `T10` MoE y `T7` `-md` opt-in).
- **Siguiente paso:** revisión/fusión ordenada de `estudio/motores-inferencia` en `main` o arranque del **ADR 0015 (M1–M4 · Contexto y Memoria)**.
- **No se ha modificado código de producción** de GuarIdA en esta rama (solo runners de estudio en `herramientas/`).

## Conclusión ejecutiva de F4 (cifras medidas reales en `Qwen3-4B Q4_K_M`)

1. **`llama.cpp b12823` (`v1.1.0-dev` Vulkan) gana en toda la línea:**
   - `B`: **`12,96 t/s`** (TTFT `7,49 s`) vs `8,57 t/s` (`b12017`), `8,68` (`DynaLM Vulkan`), `7,04` (`OpenVINO GPU`), `6,40` (`mistral.rs CPU`), `5,78` (`llama CPU`).
   - `C`: **`14,42 t/s`** (casi **2×** sobre `b12017` `7,41 t/s`, y >2,2× sobre `DynaLM Vulkan` `6,20` y `OpenVINO GPU` `6,50`).
   - `G` (edición de código con `--spec-type ngram-mod`): **`42,16 t/s`** (`b12823`) / **`40,19 t/s`** (`b12017`) frente a `5,58` (`DynaLM Vulkan`) y `5,42` (`OpenVINO GPU`).
   - `Q` (`Q_json` y `Q_python`): `ok` en `llama b12823`, `b12017`, `DynaLM Vulkan` y `OpenVINO GPU`.
2. **Los motores alternativos en Perfil B Intel no compensan:**
   - `DynaLM CPU` (`1,60 t/s`, TTFT `144,5 s` en `C`), `mistral.rs CPU` (TTFT `58,0 s` en `B`, `8,90 GB` RAM) y `OpenVINO GenAI` en GGUF directo (`24,5–30,5 s` arranque, `8,4–9,6 GB` RAM, `3,5–6,5 t/s` en `C`) quedan claramente por detrás de `llama-server`.
3. **Veredicto hacia F5:** mantener **`llama-server` como motor único por defecto**, actualizarlo de `b12017` a `b12823`+ (`v1.1.0-dev`), aplicar las mejoras **N0/N1** validadas en F2 (`T6+T17` prefijo estable + `id_slot`/`cache_prompt` + quitar 2 `/tokenize`, `T9` `ngram-mod`, `T1` `-lm none`, `T5/T4` según holgura GTT, `T13+T20` calidad) y dejar `MotorInferencia` (`T16`) desacoplado de forma ligera.

## Orden de lectura

1. [05_resultados_f4_laboratorio.md](05_resultados_f4_laboratorio.md): resultados de F4.
2. [04_resultados_f2_linea_base.md](04_resultados_f2_linea_base.md): resultados N0 de F2.
3. [03_catalogo_tecnicas.md](03_catalogo_tecnicas.md): técnicas `T1–T20` y diseño `MotorInferencia`.
4. [01_inventario_candidatos.md](01_inventario_candidatos.md): fichas primarias de todos los motores.

## Siguiente tarea concreta: F6 · Implementación por lotes (tras aprobar ADR 0014)

1. **Lote 1 (prioridad #1 · ganancia inmediata en `src/guarida_manager/`):**
   - `downloader/binaries.py`: actualizar `BUILD_PREDETERMINADO` de `b12017` a `b12823` con sus SHA-256 oficiales.
   - `engine/server.py`: migrar flags con comprobación en `--help` (`-lm none`, `--no-ui`, `--spec-type ngram-mod`, `--spec-draft-n-*`, `--slot-save-path`, `-ctk`/`-ctv`, flags MoE).
   - `engine/client.py`: añadir `id_slot`, `cache_prompt`, `/props` y `guardar_slot`/`restaurar_slot`/`borrar_slot`.
   - `chat.py` y `web/server.py`: prefijo estable (`T6+T17`), `id_slot=0`, `cache_prompt=True` y quitar las 2 llamadas redundantes a `/tokenize`.
   - Tests unitarios en `tests/` y verificación empírica.
2. **Lote 2 (`src/guarida_manager/tuning/`):** `-fa` + KV `q8_0` (`T5+T4`) condicional por holgura de memoria o ganancia medida, puerta de calidad y auditoría `<think>` (`T13+T20`), escenarios `F`/`G` y detección ISA (`T2`).
3. **Lote 3 (`src/guarida_manager/engine/base.py` y Perfiles C/D):** interfaz ligera `MotorInferencia` + `TimingsNormalizados` (`T16`), y soporte condicional opt-in para `T10` (MoE) y `T7` (`-md`).

## Hoja de ruta posterior a F6 (futuro ADR 0015 · Contexto y Memoria)

Una vez cerrados los lotes de F6 y medida la reutilización real de caché KV (`cache_n`), se diseñará el **ADR 0015** sobre `proyecto_grafo.db`, `indice_hibrido.py` y `hechos_proyecto` con cuatro módulos independientes:
- **M1 · Adaptive Context Budget:** controlador determinista de presupuesto RAG (`512–6.000` tokens según complejidad) y poda de salidas de herramientas sin perder información necesaria para la tarea activa.
- **M2 · Async Memory Distillation:** consolidación asíncrona de `hechos_proyecto` en `ficha_l1` estable/versionada (en Zona 2 del prefijo, sin invalidar Zona 1).
- **M3 · Just-in-Time Retrieval & Prefetch:** separación entre recuperación e inyección al prompt + cola de prioridades `P0–P4` (indexación y prefetch pasivo sin competir con la inferencia activa `P0`).
- **M4 · Lightweight Reranking & Routing:** reordenación determinista y selección de modelo/motor solo cuando los recursos lo justifiquen.
- **Regla de diseño (Context Cache Awareness):** *ninguna optimización de contexto debe degradar silenciosamente la reutilización de la caché KV.*

## Bitácora

| Fecha | Quién | Qué se hizo | Siguiente paso |
|---|---|---|---|
| 2026-11-28 | Antigravity (Claude Opus) | F0 (`0dc95b8`) | F1 |
| 2026-11-28 | Antigravity (Gemini) | F1 (`927c629`) + Mini-F1b (`4b8a872`) + F3 (`9257cb0`) + F2 (`0c4a5f2`) | F4 |
| 2026-11-28 | Antigravity (Gemini) | F4 cerrada (`24c3541`): comparativa de 8 perfiles sobre `Qwen3-4B-Q4_K_M.gguf` en Perfil B Intel (`05_resultados_f4_laboratorio.md`) | F5 |
| 2026-11-28 | Antigravity (Gemini) | F5 cerrada (`4038489`): `ADR 0014` con matriz F1–F4, reglas empíricas N0/N1 y plan F6 en 3 lotes | F6 · Lote 1 |
| 2026-11-28 | Antigravity (Gemini) | F6 Lote 1 (`b33f2d6`): `b12823`, flags modernos, `id_slot`/`cache_prompt`/`slots`/`timings`, `T6+T17` por zonas, `T9` `ngram-mod` | F6 · Lote 2 |
| 2026-11-28 | Antigravity (Gemini) | F6 Lote 2 (`a63eb33`): `tuning/` con detección ISA (`T2`), capacidades `b12823`, escenarios `F`/`G`, puerta `T13`, auditoría `<think>` (`T20`) y `T5+T4` condicional | F6 · Lote 3 |
| 2026-11-28 | Antigravity (Gemini) | **F6 Lote 3 cerrada:** `engine/base.py` (`MotorInferencia` `T16`), `T10` MoE y `T7` `-md` opt-in; ADR 0014 `Aceptado e Implementado` | **Fusión a `main` o ADR 0015** |
| 2026-11-28 | Antigravity (Gemini) | Corrección lanzamiento (`9296a16`) + anexo sin GGUF `OpenVINO/Qwen3-4B-int4-ov` (`B 8,48`, `C 8,27 t/s`, `5.615 MB` RAM; ratifica `llama-server b12823`) | **Fusión a `main` o ADR 0015** |
