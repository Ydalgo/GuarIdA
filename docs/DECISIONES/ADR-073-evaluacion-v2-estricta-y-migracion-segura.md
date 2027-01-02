# ADR-073 — Postmortem de Evaluación v1, Arquitectura `v2_estricta` (L1–L10) y Migración Segura

## 1. Identificación del componente

- **Nombre:** Motor de Evaluación `v2_estricta` (`evaluacion_v2`), Meta-Auditor Anti-Trampa y Migración Segura v1 → v2
- **Identificador:** `ADR-073`
- **Versión:** `2.2.0`
- **Fecha de creación:** `2026-12-31`
- **Última modificación:** `2027-01-02`
- **Estado:** Implementado, Unificado y Auditado (P0–P2)
- **Ubicación en el proyecto:** `src/guarida_manager/evaluacion_v2/` (`contrato.py`, `generador_seed.py`, `motor_escalera.py`, `sandbox_codigo.py`, `parseo_v2.py`, `regimenes_temperatura.py`, `cam_v2.py`, `embeddings_v2.py`, `persistencia_v2.py`, `migracion_v2.py`, `meta_auditoria.py`, `tecnicas/`, `creativas/`), `src/guarida_manager/tuning/barrido_progresivo.py`, `src/guarida_manager/web/servicios/` (`calibracion_v2.py`, `catalogo.py`) y UI Fase 2 (`afinamiento.js`, `afinamiento_inspector.js`, `afinamiento_export.js`, `afinamiento_reglas.js`, `roles_guia.js`, `archivo.js`, `index.html`)
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad (Postmortem transparente de `v1`)

Tras semanas de cómputo evaluando modelos locales en `GuarIdA`, una auditoría completa de `datos/metricas_especialidades.db`, `src/guarida_manager/evaluacion/especialidades.py`, `especialidades_creativas.py`, `calibracion/core/calibrator.py` y `tuning/bateria.py` reveló **fallos críticos de diseño** que invalidan los scores `v1`:

1. **Tamaño de muestra de 1 caso (`casos_totales = 1`):** en modo rápido, la mayoría de especialidades (`internet`, `mucho_contexto`, `codigo_parches`, `resumenes`, `rag_citas`, `memoria_multiturno`, `tool_calling_json`) se evaluaban con **una sola pregunta fija**. Resultado real medido en BD: entre **13 y 20 modelos de 26 empataban en `100%`**, incluyendo modelos de `0.4B–0.85B`.
2. **Efecto techo extremo y prompts triviales:**
   - `resumenes` (`res_1`): el texto original tenía **26 palabras** y el límite de resumen era **30 palabras** (copiar y pegar el texto íntegro daba `100%`).
   - `mucho_contexto` (`ctx_1`): 54 repeticiones de la misma frase (~800 palabras).
   - `abstencion_incertidumbre` (`abs_1`): en modo rápido solo ejecutaba el caso indecidible (responder siempre *"no sé"* daba `100%`).
   - `codigo_parches` (`cod_1`): siempre `def clamp(x, minimo, maximo)` con 3 tuplas.
3. **Verificadores permisivos y heurísticas creativas engañosas:** búsqueda de substrings sueltos (`"sql" in resp`), y métricas creativas basadas en `distinct-n`/comas/barras `|` que premiaban salidas telegráficas de modelos `0.5B` por encima de modelos coherentes.
4. **Defecto en CAM (`calibrator.py`):** `_evaluar_punto_optimizacion()` repetía una sola suma fija `(18 * 4) + 13 = 85` y validaba código con `"def " in txt and "return" in txt`.
5. **Bug grave en Embeddings (`bateria.py` L1150–1158):** los modos `standard`/`deep` añadían duplicados casi idénticos (`doc_rgpd_v2 = "Resumen técnico: " + doc_rgpd`) pero exigían `doc_rgpd` como único ganador, penalizando aciertos reales; además carecía de *Hard Negatives* léxicos.
6. **Defecto en `Score General` (`bateria.py` y `scoring.py`):** `calidad_json` incluía el JSON literal en el prompt; `edicion_codigo` usaba completion crudo sobre `def dividir(a, b)`; y `score_general` mezclaba calidad con velocidad y tamaño del fichero.

**Objetivo principal:** Diseñar desde cero una arquitectura de evaluación `v2_estricta` que nunca vuelva a sufrir efecto techo, falsos `100%` ni contaminación entre datos viejos y nuevos, sentando a la vez las bases para todas las modalidades futuras (Visión/VL, OCR, ASR, TTS, Sonido, Música, Difusión, Video, Tabular y Embeddings).

## 3. Análisis de alternativas y decisiones

- **Alternativa A (Descartada): parchear `v1` y migrar notas antiguas a la nueva escala.** Descartada porque cualquier dato dudoso de `v1` contaminaría rankings y decisiones futuras.
- **Alternativa B (Elegida): base de datos aislada `datos/evaluacion_v2.db` + migración segura no destructiva + motor `v2_estricta` `L1→L10` + Meta-Auditor en CI.**
  - Ninguna nota `v1` entra en `evaluacion_v2.db`.
  - Al actualizar en otros ordenadores con datos `v1`, `migracion_v2.py` crea una copia de respaldo en `datos/archivo_v1_legacy/` sin borrar `config.db` ni `metricas_especialidades.db` y registra un aviso transparente para el usuario.
  - Solo los parámetros físicos de arranque del Barrido HW (`ngl`, `ctx`, `KV`) permanecen disponibles como referencia separada (etiquetando la versión de `llama-server`).

## 4. Funcionamiento interno

- **Escalera `L1 → L10` con pesos progresivos:** `(4, 5, 7, 8, 10, 11, 12, 13, 15, 15)` (suma = `100`). Dominar solo `L1–L4` produce como máximo `24/100`.
- **Generación procedimental por `seed` (`generador_seed.py`):** entidades, cifras, fechas, códigos, párrafos de ruido semántico **sin repetición**, imágenes PNG sintéticas (stdlib) y clips WAV PCM (stdlib).
- **Consistencia `pass^k` y penalización a modelos fallones (`contrato.py`):** cada nivel se evalúa con `k >= 2` semillas. Un modelo inestable pierde `estabilidad_pass_k` y recibe penalización directa en `score_fiable`. Los fallos críticos (alucinación en `NO_CONSTA`, *prompt injection*, copia literal, valor derogado) restan penalización dura y vetan el `100%`.
- **Ejecución adaptativa eficiente (`motor_escalera.py`):** modo `escalera_adaptativa` (corte temprano honesto tras 2 niveles consecutivos `<30%`) y modo `certificacion_completa` (`L1→L10 × k=3`).
- **CAM v2 (`cam_v2.py`) y Embeddings v2 (`embeddings_v2.py`):** reconstruidos desde cero (CAM con aritmética, código ejecutado y abstención por `seed` + hold-out ciego; Embeddings sin duplicados `_v2` y con Hard Negatives léxicos, trampas de negación, código AST, cross-lingual y truncamiento).
- **Meta-Auditor en CI (`meta_auditoria.py`):** ejecuta 6 atacantes tontos (`siempre_vacio`, `siempre_no_consta`, `copia_prompt`, `volcado_tokens`, `json_basura`, `trampa_obsoleta`) contra toda batería `v2`; falla CI si alguno supera `15/100`.
- **Unificación raíz v1 → v2 (2027-01-02):**
  - **Ejecución aislada de código (`sandbox_codigo.py`):** sustituye `exec()` en proceso en `codigo_y_abstencion.py` y `cam_v2.py` por validación AST previa (bloqueo de `Import`/`ImportFrom`, atributos dunder y *builtins* peligrosos) + subproceso aislado `python -I -c` con `timeout` duro (anti-bucle infinito y anti-escape del proceso servidor).
  - **Parseo graduado de JSON (`parseo_v2.py`):** distingue JSON puro (`0` penalización), bloque Markdown único ```` ```json ... ``` ```` (`-15 pts` y `error_formato=True`) y prosa/JSON roto (rechazo `0`), eliminando el acantilado binario que arrojaba `0%` a modelos pequeños capaces de producir JSON válido envuelto en bloque.
  - **Trazabilidad diagnóstica por nivel:** `contrato.py` y `motor_escalera.py` persisten `errores_formato`, `motivos_criticos` y `trazas_fallo` acotadas (`<= 2` muestras/nivel) en `desglose_niveles_json` de `evaluacion_v2.db`, visibles en el inspector web sin abrir SQLite.
  - **CAM v2 real y sin colapso prematuro (`cam_v2.py`, `regimenes_temperatura.py`):** sonda creativa con semilla temática fija entre rondas y diversidad léxica real Jaccard sobre Ronda 1 + Ronda 2 (fin del `75.0` constante), `pass^k` calculado por caso y aritmética de rango calibrado en CAM técnico (fin del falso colapso `<40%` cuando pasan 2/3 casos), y eliminación de la puerta muerta `holdout >= 60%` en el rescate adaptativo `-1` de `calibracion_v2.py`.
  - **Contexto y verificadores calibrados (`barrido_progresivo.py`, `tecnicas/`, `creativas/`):** Fase 5 conserva `ctx=4096` hasta caída `<= 40%` (frente al `20%` previo que recortaba modelos 3B a `ctx=2048`), prompts de `mucho_contexto` y `continuidad_desborde_ctx` dimensionados al presupuesto real, `rag_citas`/`resumenes`/`orquestador`/`musica_piano` sin falsos negativos de formato y 5 especialidades creativas híbridas con progresión real `L1–L10` y detección crítica de prescripción clínica indebida.
  - **Contrato backend/frontend 100 % `v2_estricta` (`catalogo.py`, `calibracion_v2.py`, Fase 2 JS):** `desglose_v2` derivado directamente de `evaluacion_v2.db` (`JSON Estricto`, `Código (Tests)`, `Fidelidad`, `Instrucciones`, `Tools`, `Seguridad` desde `seguridad_revisor`, `CAM Hold-out` separado y `TTFT P95`), tarjetas con badges reales `HW · CAM v2 · 16 Téc · 10 Creat`, sin leyenda fantasma `0.65×Prec + 0.25×Vel + 0.10×Lat`, inspector consumiendo `GET /api/v2/results` en lugar del perfil `v1` y exportación CSV/Excel/JSON alineada.
- **Consolidación de Auditoría Externa P0–P2 (2027-01-02 · `v2.2.0`):**
  - **P0 (Integridad, validez y seguridad OS):** `run_id`, `estado_evaluacion` (`cribado_completo`, `certificado_completo`, `parcial_cancelado`, `parcial_error`), `cobertura_niveles`, rankings separados `certificacion` vs `cribado`, `nivel_techo` continuo (cierra tras 2 huecos consecutivos), semillas rotatorias reservadas (`generar_semillas_rotatorias`), equilibrio de etiquetas por semilla dentro de cada nivel en `validador_decisiones` y `seguridad_revisor`, validación estricta de `holdout >= 50%` y `min_p` homogéneo en `CAM v2` (sin inventar óptimos en empates planos ni elegir puntos podados en canario), límite duro de memoria OS en `sandbox_codigo.py` (**Windows Job Object** `256 MiB` + POSIX `RLIMIT_AS`) y aislamiento total de `evaluacion_v2.db` por controlador/caché (eliminando fugas de tests).
  - **P1 (Mediciones reales y barrido HW):** medición real de `ram_pico_mb` (RSS de procesos de inferencia en `telemetry.py`) y separación estricta entre `ttft_p95_ms` real (`prompt_ms`) y `latencia_total_p95_ms`; perfiles HW `perfil_completo` vs parciales con continuación incremental de parámetros faltantes; timeout de `llama-bench` acotado al presupuesto restante; pesos reales de `objetivo_scoring` en `puntuar_filas_bench`; exploración de `ubatch_sizes` en Fase 4; lectura sin carga de `*.context_length` (`n_ctx_train`) en `clasificador_gguf.py` y etiquetado explícito de `ruta_barrido`.
  - **P2 (UI Fase 2):** selectores visibles de perfil HW (`estandar` 16K / `rapido` 4K / `exhaustivo` 32K), objetivo HW y filtro de evidencia (`Certificados k=3` vs `Cribado k=2`) en rankings; corrección en `modelos_api.js` (fin de `temperatura: 0.0` forzado en lanzamientos manuales); `Score v2` ponderado `0.75×Téc + 0.25×Creat` con indicadores clave etiquetados y contexto cognitivo útil (`contexto_efectivo_tokens`); textos de guía reescritos para usuarios noveles; y separación DOM en `calibracion_ui.js` (`.cal-live-zone`, `.cal-guide-zone`, `.cal-history-zone`) para eliminar refrescos innecesarios.

## 5. Algoritmos y reglas clave

$$
\text{score\_fiable} = \max\Big(0,\; \text{score\_bruto} \times (0.50 + 0.50 \cdot \text{estabilidad\_pass\_k}) - \text{penalizacion\_critica}\Big)
$$

## 6. Tecnología utilizada

Python 3.12 embebido (100 % stdlib: `sqlite3` WAL + `contextlib.closing`, `ast`, `json`, `random`, `zlib`, `wave`, `struct`, `shutil`, `unittest`). Cero dependencias externas obligatorias y 100 % offline.

## 7. Riesgos y mitigaciones

- **Riesgo de coste de cómputo:** mitigado con `escalera_adaptativa` (corte temprano tras 2 fallos seguidos) y eliminando el barrido de 6 temperaturas sobre especialidades técnicas deterministas.
- **Riesgo de perder datos en PCs actualizados:** mitigado con `migracion_v2.py` (idempotente, copia append-only en `datos/archivo_v1_legacy/`, nunca modifica `v1`).
- **Riesgo de introducir baterías flojas en el futuro:** mitigado por `meta_auditoria.py` ejecutado obligatoriamente en tests unitarios / CI.

## 8. Plan de pruebas y verificación

- `tests/test_evaluacion_v2_nucleo.py`: pesos L1–L10, penalización a fallones/críticos, generadores texto/PNG/WAV, corte temprano, CAM v2, Embeddings v2 y gatekeeper estricto de `evaluacion_v2.db`.
- `tests/test_evaluacion_v2_tecnicas_y_migracion.py`: **Meta-Auditor de 6 atacantes tontos (`<= 15/100`)** sobre las 16 especialidades técnicas estrictas, oráculo positivo (`100/100`) y migración segura idempotente v1 → v2.
- `tests/test_v2_unificacion_y_sandbox.py`: sandbox AST + subproceso + timeout anti-bucle, parseo JSON graduado, CAM v2 con diversidad real y sin colapso en 2/3, persistencia de `trazas_fallo`, calibración de verificadores (`mucho_contexto`, `resumenes`, `orquestador`, `musica_piano`, `psicologia_psiquiatria`), retención de `ctx=4096` en `barrido_progresivo.py` y validación Node real de `catalogo.py` + `afinamiento.js` + `afinamiento_inspector.js` + `afinamiento_export.js`.
- `tests/test_v2_auditoria_externa_p0_p1_p2.py`: límite de memoria OS en `sandbox_codigo.py` (bomba RAM bloqueada con `limite_memoria_sandbox`), estados de evaluación + cancelaciones fuera de ranking + rankings separados `k=3` vs `k=2` + `nivel_techo` continuo + semillas rotatorias, CAM v2 con hold-out estricto/empate plano/`min_p` homogéneo, equilibrio por semilla en `validador_decisiones`/`seguridad_revisor`, perfil HW parcial vs completo + `objetivo_scoring` + `ubatch` + lectura GGUF `context_length`, aislamiento BD por controlador + ponderación `75/25`, y validación Node de zonas DOM sin refresco y `modelos_api.js`.

## 9. Referencias

- [`ADR-030`](ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md)
- [`ADR-031`](ADR-031-evaluacion-integral-combinaciones-y-bca.md)
- [`estrategia_pruebas.md`](../PRUEBAS/estrategia_pruebas.md)
- [`CHANGELOG.md`](../HISTORIAL/CHANGELOG.md)

## 10. Historial de cambios

- `2026-12-31`: Creación de `ADR-073` tras auditoría integral de `v1`, implementación del núcleo `evaluacion_v2/`, CAM v2, Embeddings v2, migración segura v1 → v2 y las 6 primeras especialidades `L1→L10` validadas con el Meta-Auditor.
- `2027-01-02`: Unificación raíz v1 → v2 (`v2.1.0`): sandbox AST+subproceso (`sandbox_codigo.py`), parseo JSON graduado (`parseo_v2.py`), trazas de fallo por nivel, CAM v2 con diversidad real y sin falso colapso, retención de `ctx=4096`, calibración de verificadores técnicos/creativos y migración completa de tarjetas, filtros, inspector y exportación de Fase 2 a `v2_estricta`.
- `2027-01-02`: Consolidación auditoría externa P0–P2 (`v2.2.0`): límite de memoria OS (Job Object/RLIMIT_AS), estados/rankings separados `k=3` vs `k=2`, validez estricta de CAM y `min_p` homogéneo, `validador_decisiones`/`seguridad_revisor` equilibrados por semilla, RAM/TTFT reales, perfil HW completo vs parcial, `ubatch`/`objetivo_scoring`/`n_ctx_train` GGUF, aislamiento de BD en tests, perfiles visibles en UI, `Score v2` ponderado `75/25`, textos para noveles y separación DOM sin refresco.
