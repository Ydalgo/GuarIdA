# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Telemetría Rotativa, Auditoría y Consola Categorizada
- **Identificador:** MOD-TELEMETRIA
- **Versión:** 1.2
- **Fecha de creación:** 2026-11-08
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `app/guarida_manager/telemetry.py`, `app/guarida_manager/logger.py`, `app/guarida_manager/web/server.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Registrar métricas de rendimiento, uso de GPU/RAM y eventos operativos en tiempo real sin bloquear SQLite (`ADR-012`) y ofrecer al usuario transparencia total en vivo sobre qué hace GuarIdA en cada fase.

**Objetivo principal:**

Combinar logs append-only JSONL rotativos (`telemetria_logs/`), telemetría GPU Windows DXGI/PDH y una consola categorizada en vivo consumida por la interfaz web y CLI.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Guardar cada métrica en SQLite o imprimir `print()` sin estructura.
- **Solución elegida:** Telemetría JSONL rotativa (con compresión zstd/zlib) + colector aislado + consola categorizada con 15 etiquetas (`[SISTEMA]`, `[HARDWARE]`, `[CONFIG]`, `[FASE]`, `[DESCARGA]`, `[MOTOR]`, `[TESTS]`, `[RAG]`, `[MEMORIA]`, `[PRIVACIDAD]`, `[LIMPIEZA]`, `[TUNEL]`, `[CHAT]`, `[ERROR]`, `[MANTENIMIENTO]`).

## 4. Funcionamiento interno

`telemetry.py` escribe eventos JSONL rotativos diarios sin cerrojos SQLite; `ControladorWebGuarida` mantiene un buffer circular en memoria de eventos categorizados con marca temporal expuesto vía `/api/logs` para la consola en vivo.

## 5. Algoritmos y lógica de decisión

Rotación por fecha de logs JSONL y buffer acotado FIFO para consola web en vivo.

## 6. Elección tecnológica

Python estándar (`json`, `logging`, `collections.deque`, `ctypes` para PDH/DXGI en Windows).

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Nunca registra claves API, tokens PAT ni contenido de bloques `<private>`.
- **Rendimiento:** Escritura append-only sin contención con bases de datos.

## 8. Integración y pruebas

Cubierto por `tests/test_cache.py` y `tests/test_web.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-08 | Telemetría GPU Windows e inicial | ADR-008 | Soporte Iris Xe |
| 1.1 | 2026-11-16 | Logs JSONL rotativos + zstd | ADR-012 | Cero bloqueos SQLite |
| 1.2 | 2026-12-02 | Consola en vivo con 15 categorías | ADR-018 | Transparencia total UX |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-008`, `ADR-012`, `ADR-018`
