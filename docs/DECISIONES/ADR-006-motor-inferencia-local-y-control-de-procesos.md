# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Motor de Inferencia Local y Control de Procesos (Fase 2)
- **Identificador:** ADR-006
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-06
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `app/guarida_manager/engine/server.py`, `app/guarida_manager/engine/client.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Desacoplar el ciclo de vida del subproceso `llama-server` del resto de la aplicación y proporcionar un cliente HTTP 100 % offline sin dependencias externas (`requests`/`httpx`) para operar en entornos bunkerizados.

**Objetivo principal:**

Crear `LlamaServerConfig`, `GestorLlamaServer` y `ClienteLlamaOffline` usando exclusivamente la biblioteca estándar de Python.

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Bindings Python (`llama-cpp-python`):** Exige compilación C++/CMake en el equipo del usuario o wheels frágiles con Vulkan en Windows.
2. **`requests` / `openai` SDK:** Añade dependencias externas innecesarias y acopla a formatos de nube.
3. **Subproceso `llama-server` + `ClienteLlamaOffline` sobre `urllib.request` (Elegida):**
   - `LlamaServerConfig` estructura y valida flags (`-m`, `--host`, `--port`, `-ngl`, `-c`, `-b`, `-t`, `--cache-type-k`, etc.) y `desde_afinamiento` carga el perfil óptimo desde SQLite.
   - `GestorLlamaServer` gestiona arranque sin ventana en Windows (`CREATE_NO_WINDOW`), salud y parada controlada (`terminate` -> `kill`).
   - `ClienteLlamaOffline` expone `/health`, `/slots`, `/v1/chat/completions`, `/completion`, `/tokenize`, `/detokenize` y `/embedding`.

## 4. Funcionamiento interno

1. `LlamaServerConfig.desde_afinamiento()` consulta `configuraciones_optimas` en `config.db` para `(modelo_id, hash_hardware)`.
2. `GestorLlamaServer.iniciar()` lanza el binario en `127.0.0.1:<puerto>` y espera a que `/health` devuelva estado operativo.
3. `ClienteLlamaOffline` envía peticiones JSON locales por `urllib.request` y parsea respuestas o streams SSE.

## 5. Algoritmos y lógica de decisión

No aplica algoritmo numérico complejo; aplica mapeo determinista de parámetros afinados y política de reintentos/timeouts sobre `/health`.

## 6. Elección tecnológica

Python estándar (`subprocess`, `urllib.request`, `json`, `dataclasses`). Cero dependencias de `pip`.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Enlace exclusivo a `127.0.0.1`; sin exposición pública por defecto.
- **Rendimiento:** Comunicación HTTP local de baja latencia directamente contra el servidor C++ nativo.

## 8. Integración y pruebas

Cubierto por `tests/test_engine.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-06 | ADR 0006 original | Desacoplar motor llama.cpp | Base de Fase 2 |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-001`, `ADR-005`, `ADR-010`, `ADR-014`
- **Módulos relacionados:** `docs/MODULOS/motor_inferencia_llama.md`
