# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Libro Web de 10 Fases, Mantenimiento Automático GGUF y Tests Automáticos de Embeddings
- **Identificador:** ADR-018
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-02
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Verificado
- **Ubicación en el proyecto:** `app/guarida_manager/downloader/models.py`, `tuning/bateria.py`, `web/server.py`, `web/static/index.html`, `web/static/app.js`, `web/static/styles.css`, `menu.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Al avanzar hacia la experiencia web completa de 10 fases surgieron cuatro problemas operativos reales:
1. La selección de modelos en Fase 2 no se sincronizaba automáticamente con la cola de descargas asíncronas en Fase 3, ni existía visibilidad global de velocidad/ETA ni bloqueo de descargas duplicadas o truncadas.
2. El usuario no veía en tiempo real qué ocurría internamente durante arranques, calibración, descargas o limpieza.
3. Archivos `.gguf` parcialmente descargados o truncados en disco quedaban marcados como válidos en `config.db` y provocaban fallos de carga en `llama-server`.
4. En Fase 4, los modelos de **embeddings** no tenían un benchmark automático objetivo que midiera cuál recupera mejor documentación multilingüe (`es`/`en`/`sv`) y código Python/AST.

**Objetivo principal:**

Unificar el flujo del libro web de 10 fases con telemetría transparente, blindar la integridad física de cada GGUF al arrancar GuarIdA e incorporar un benchmark empírico automático de embeddings con ganadores claros.

## 3. Análisis de alternativas y decisiones

**Soluciones elegidas:**

1. **Sincronización Fase 2 -> Fase 3 + Cola Asíncrona + Banner Global:** `ControladorWebGuarida` gestiona cola secuencial/asíncrona con bloqueo de duplicados, cálculo de `MB/s`, ETA del modelo actual y ETA total de cola, más `Content-Length` check en `DescargadorSeguro`.
2. **Consola de Logs Categorizados en Vivo:** Emisión estructurada con etiquetas `[SISTEMA]`, `[HARDWARE]`, `[CONFIG]`, `[FASE]`, `[DESCARGA]`, `[MOTOR]`, `[TESTS]`, `[RAG]`, `[MEMORIA]`, `[PRIVACIDAD]`, `[LIMPIEZA]`, `[TUNEL]`, `[CHAT]`, `[ERROR]`, `[MANTENIMIENTO]`.
3. **Validación Estricta GGUF v2/v3 y Mantenimiento al Arranque:** `validar_integridad_gguf_estricta()` parsea cabecera, metadatos KV (`general.alignment`) y todos los descriptores de tensores GGML para calcular `data_start + max(offset + nbytes)` y detectar truncamientos o exceso anómalo (> `max(4 MiB, 1%)`); `limpiar_archivos_modelos_danados()` se ejecuta automáticamente al iniciar GuarIdA (`iniciar_servidor_web` y `menu.py`) limpiando `.part` huérfanos, GGUF dañados y reseteando SQLite.
4. **Tests Automáticos de Embeddings RAG (Fase 4):** `ejecutar_escenario_embedding_rag()` en `bateria.py` evalúa un corpus de 12 documentos (6 localizados en `es`/`en`/`sv` + 6 de código Python/AST) frente a 8 consultas parafraseadas reales, calculando `Top-1`, `Recall@3`, `MRR`, margen coseno, velocidad (`emb/s`), `Score General` y eligiendo ganadores Global, Idioma y Código.

## 4. Funcionamiento interno

1. Al iniciar `GuarIdA` (web o CLI), se ejecuta mantenimiento GGUF automático y se registra en el log `[MANTENIMIENTO]`.
2. En Fase 2/3, el usuario selecciona y encola descargas observando el banner global y consola en vivo.
3. En Fase 4, los modelos generativos ejecutan calibración con progreso/ETA real persistiendo `tok_s_medido` y `exito` en `configuraciones_optimas`; los modelos de embeddings ejecutan el benchmark RAG automático mostrando tabla comparativa y ganadores.

## 5. Algoritmos y lógica de decisión

- Validación estructural GGUF v2/v3: ver `docs/ALGORITMOS/validacion_estricta_gguf.md`.
- Scoring de Embeddings RAG: `precision_pct = 0.45*mrr_pct + 0.30*top1_pct + 0.25*recall3_pct`; `score_general = 0.65*precision_pct + 0.20*vel_norm + 0.15*margen_norm` (detalle completo en `docs/ALGORITMOS/benchmark_embeddings_rag.md`).

## 6. Elección tecnológica

Python estándar (`struct`, `threading`, `http.server`, `sqlite3`, `math`) + Vanilla JS/HTML/CSS en `web/static/`.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad/Integridad:** Impide ejecutar archivos GGUF truncados o manipulados en tamaño respecto a su tabla de tensores; evita descargas truncadas silenciosas mediante verificación `Content-Length`.
- **Rendimiento:** La inspección estructural GGUF lee únicamente cabecera y descriptores (~KB/MB iniciales), ejecutándose en milisegundos al arranque.

## 8. Integración y pruebas

- `tests/test_downloader.py`: 9/9 OK (`1.202 s`) incluyendo pruebas de truncamiento GGUF y limpieza al arranque.
- `tests/test_tuning.py`: 22/22 OK (`3.221 s`) incluyendo scoring y benchmark RAG de embeddings.
- `tests/test_web.py`: 20/20 OK (`24.320 s`) incluyendo flujo 10 fases, logs categorizados, banner global, calibración y endpoints de embeddings.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-02 | Creación ADR 018 | Consolidar libro web 10 fases, mantenimiento GGUF y tests de embeddings | Estabilidad total de modelos y elección empírica de embeddings |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-007`, `ADR-008`, `ADR-016`
- **Módulos relacionados:** `docs/MODULOS/interfaz_web_y_tuneles.md`, `docs/MODULOS/aprovisionamiento_y_modelos.md`, `docs/MODULOS/motor_afinamiento_y_tuning.md`
- **Algoritmos relacionados:** `docs/ALGORITMOS/validacion_estricta_gguf.md`, `docs/ALGORITMOS/benchmark_embeddings_rag.md`
