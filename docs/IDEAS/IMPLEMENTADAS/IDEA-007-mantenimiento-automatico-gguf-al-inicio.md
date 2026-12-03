# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Mantenimiento automático de archivos GGUF dañados o truncados al inicio de GuarIdA
- **Identificador:** IDEA-007
- **Fecha de propuesta:** 2026-12-02
- **Estado:** Implementada
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Downloader (`downloader/models.py`), Web (`web/server.py`), CLI (`menu.py`)

## 2. Origen y motivación

Descargas interrumpidas dejaban archivos `.gguf` truncados o `.part` huérfanos en `datos/modelos/` que provocaban fallos tardíos al arrancar `llama-server`.

## 3. Descripción de la propuesta

Validación estructural estricta GGUF v2/v3 (`validar_integridad_gguf_estricta`) + limpieza automática al arranque (`limpiar_archivos_modelos_danados`) y botón manual en Fase 1, sincronizando `config.db`.

## 4. Beneficios esperados

Cero fallos de inferencia por modelos truncados y coherencia automática entre disco y SQLite.

## 5. Riesgos, coste y dependencias

Sin riesgo de pérdida de modelos sanos gracias a la tolerancia superior `max(4 MiB, 1%)`.

## 6. Alternativas o enfoques posibles

Implementado en arranque web, CLI y post-descarga (`ADR-018`).

## 7. Criterio de activación o cierre

- **Motivo de cierre:** Implementada y verificada en `tests/test_downloader.py` (9/9 OK) y `tests/test_web.py`.
- **Referencias vinculadas:** [`ADR-018`](../../DECISIONES/ADR-018-libro-10-fases-mantenimiento-gguf-y-tests-embeddings.md), [`validacion_estricta_gguf.md`](../../ALGORITMOS/validacion_estricta_gguf.md)
