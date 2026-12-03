# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Motor de Inferencia Local (`llama-server`) y Cliente Offline
- **Identificador:** MOD-ENGINE
- **Versión:** 1.3
- **Fecha de creación:** 2026-11-06
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/engine/server.py`, `client.py`, `base.py`, `tensors_engine.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Orquestar el proceso nativo `llama-server b12823` de forma segura en Windows/Linux, aplicar automáticamente la configuración óptima persistida en SQLite, proteger la VRAM/GTT contra OOM en iGPUs y comunicarse offline con soporte streaming SSE, embeddings y gestión de slots KV.

**Objetivo principal:**

Desacoplar completamente el ciclo de vida del motor (`GestorLlamaServer`) y su protocolo HTTP (`ClienteLlamaOffline`) detrás del contrato mínimo `MotorInferencia` (`engine/base.py`).

## 3. Análisis de alternativas y decisiones

- **Alternativas:** `llama-cpp-python` embebido en proceso Python, SDK de OpenAI externo.
- **Solución elegida:** Subproceso `llama-server` aislado en `127.0.0.1` + cliente `urllib.request` sin dependencias externas (`ADR-006`), actualizado a flags `b12823` (`-lm none`, `--no-ui`, `--spec-type`, `--cache-ram`, `--poll`, `--reasoning`, `--slot-save-path`) validados defensivamente contra `--help` (`ADR-014`, `ADR-016`).

## 4. Funcionamiento interno

1. `LlamaServerConfig.desde_afinamiento()` lee `configuraciones_optimas` en `config.db` (o aplica Base Universal segura).
2. `aplicar_optimizaciones_seguras()` ajusta flags compatibles según `llama-server --help` y RAM libre.
3. Si el GGUF supera la GTT real, degrada automáticamente a CPU (`-ngl 0 -nkvo`).
4. `GestorLlamaServer` lanza el subproceso ocultando `api_key` en `LLAMA_ARG_API_KEY` / `LLAMA_API_KEY` y espera `/health`.
5. `ClienteLlamaOffline` atiende `/v1/chat/completions`, `/completion`, `/embedding`, `/tokenize`, `/slots` y `/props`.

## 5. Algoritmos y lógica de decisión

- Protección OOM en carga iGPU/GTT y selección de Base Universal (`ngram-simple`/`ngram-mod`, `--cache-ram`, `--poll 0` GPU).

## 6. Elección tecnológica

Python estándar (`subprocess`, `urllib.request`, `json`, `secrets`) + binario nativo `llama-server b12823`.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** `api_key` nunca expuesta en `argv`; lista blanca estricta `FLAGS_PERMITIDOS_EXTRA_ARGS`.
- **Deuda técnica conocida:** Parte A de `ADR-017` (`--poll 50`, `threads=nucleos_fisicos` y `--mlock` con holgura `>= modelo + 4 GB` cuando `n_gpu_layers == 0`) ya implementada; queda pendiente el coordinador CPU ultraligero (`IDEA-001`).

## 8. Integración y pruebas

Cubierto por `tests/test_engine.py` (**30/30 OK** en `1.552 s`).

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-06 | `GestorLlamaServer` y `ClienteLlamaOffline` | ADR-006 | Motor local offline |
| 1.1 | 2026-11-15 | Ocultación `api_key` y flags seguros | ADR-010/011 | Seguridad operativa |
| 1.2 | 2026-11-28 | Migración a `b12823` + `engine/base.py` | ADR-014 | +51% a +95% velocidad |
| 1.3 | 2026-11-29 | Base Universal `aplicar_optimizaciones_seguras` | ADR-016 | Arranque seguro multi-equipo |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-006`, `ADR-010`, `ADR-014`, `ADR-016`, `ADR-017`
