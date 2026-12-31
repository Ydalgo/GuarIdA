# ADR-073 — Postmortem de Evaluación v1, Arquitectura `v2_estricta` (L1–L10) y Migración Segura

## 1. Identificación del componente

- **Nombre:** Motor de Evaluación `v2_estricta` (`evaluacion_v2`), Meta-Auditor Anti-Trampa y Migración Segura v1 → v2
- **Identificador:** `ADR-073`
- **Versión:** `2.0.0`
- **Fecha de creación:** `2026-12-31`
- **Última modificación:** `2026-12-31`
- **Estado:** Implementado (Oleadas 1 y 2)
- **Ubicación en el proyecto:** `src/guarida_manager/evaluacion_v2/` (`contrato.py`, `generador_seed.py`, `motor_escalera.py`, `cam_v2.py`, `embeddings_v2.py`, `persistencia_v2.py`, `migracion_v2.py`, `meta_auditoria.py`, `tecnicas/`)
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
- `tests/test_evaluacion_v2_tecnicas_y_migracion.py`: **Meta-Auditor de 6 atacantes tontos (`<= 15/100`)** sobre las 6 especialidades estrictas (`internet`, `resumenes`, `mucho_contexto`, `rag_citas`, `codigo_parches`, `abstencion_incertidumbre`), oráculo positivo (`100/100`) y migración segura idempotente v1 → v2.

## 9. Referencias

- [`ADR-030`](ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md)
- [`ADR-031`](ADR-031-evaluacion-integral-combinaciones-y-bca.md)
- [`estrategia_pruebas.md`](../PRUEBAS/estrategia_pruebas.md)
- [`CHANGELOG.md`](../HISTORIAL/CHANGELOG.md)

## 10. Historial de cambios

- `2026-12-31`: Creación de `ADR-073` tras auditoría integral de `v1`, implementación del núcleo `evaluacion_v2/`, CAM v2, Embeddings v2, migración segura v1 → v2 y las 6 primeras especialidades `L1→L10` validadas con el Meta-Auditor.
