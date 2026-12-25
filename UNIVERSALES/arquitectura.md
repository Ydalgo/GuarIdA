# Norma Universal: Arquitectura — GuarIdA

> Referencia normativa de arquitectura para **GuarIdA**, alineada con [`docs/ARQUITECTURA.md`](../docs/ARQUITECTURA.md) y las decisiones en [`docs/DECISIONES/`](../docs/DECISIONES/README.md).

## 1. Principios arquitectonicos

- **Offline-first y ejecucion local:** la inferencia, la indexacion AST/RAG y la persistencia SQLite operan localmente sin depender de APIs en la nube.
- **Separacion modular en `src/`:** el codigo de aplicacion reside en `src/guarida_manager/` (`src/main.py` como punto de entrada), las pruebas en `tests/` y las utilidades en `herramientas/`.
- **Persistencia local aislada:** bases de datos, logs, modelos descargados y artefactos de ejecucion permanecen en `datos/`, `binarios/`, `runtime/` y `compilaciones/` (ignorados en Git).

## 2. Capas principales

- **Interfaz:** SPA web de 10 fases (`src/guarida_manager/web/static/`) y CLI (`menu.py`).
- **Servicio HTTP / API REST:** `src/guarida_manager/web/server.py`, rutas y servicios modulares.
- **Nucleo y seguridad:** configuracion, roles, `security/` y telemetria local.
- **Hardware y aprovisionamiento:** deteccion de CPU/RAM/VRAM (`hardware/`) y descargas verificadas (`downloader/`).
- **Motor y calibracion:** `engine/` (`llama.cpp` + cache KV) y `tuning/` / `calibracion/`.
- **Proyectos y RAG:** grafo AST, indice hibrido BM25 + vectorial y memoria persistente.

## 3. Reglas de evolucion

- Todo cambio estructural relevante debe documentarse con un ADR en `docs/DECISIONES/` usando [`docs/PLANTILLAS/FICHA_TECNICA.md`](../docs/PLANTILLAS/FICHA_TECNICA.md).
- Evitar literales de configuracion duplicados: centralizar constantes y dependencias en `src/guarida_manager/comun/constantes.py` y `src/guarida_manager/comun/dependencias.py`.
- Mantener compatibilidad con Windows y Linux sin acoplar rutas absolutas locales en el repositorio.
