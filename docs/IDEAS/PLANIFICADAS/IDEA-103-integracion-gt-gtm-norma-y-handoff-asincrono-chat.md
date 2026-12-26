# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificacion de la idea

- **Titulo:** Integracion opcional de `gt`, `gtm` y `norma` en la zona de descargas y contrato asincrono no bloqueante de dos carriles para Chat/IDE
- **Identificador:** IDEA-103
- **Fecha de propuesta:** 2026-12-25
- **Estado:** Planificada
- **Prioridad estimada:** Alta
- **Area del sistema afectada:** Descargas/Aprovisionamiento (`downloader/tools.py`, `downloader/manifest.py`), `Local Worker` (`worker/queue_store.py`, `worker/events.py`), Chat/Web (`chat.py`, `web/routes/integrations.py`) y servidor MCP (`mcp/server.py`)

## 2. Origen y motivacion

**De donde surge la idea?**

De la revision arquitectonica sobre como la version Chat/IDE de GuarIdA debe integrar `gt` (Guarda Tokens), `gtm` (GitHub Token Manager) y `norma` sin repetir el fallo habitual de otros clientes IDE (como Antigravity), donde lanzar una CLI externa bloquea el turno del chat o se pierde el hilo al recibir el resultado.

**Que necesidad o mejora aborda?**

1. Tratar las tres herramientas (`gt`, `gtm`, `norma`) de forma homogenea como herramientas externas opcionales dentro de la zona de descargas, facilitando su configuracion guiada solo si el usuario decide instalarlas.
2. Delegar su ejecucion en segundo plano dejando el **chat completamente libre**, con un contrato de dos carriles independientes que registre de forma obligatoria `t_chat_released` sin bloquear ni al modelo ni a la herramienta, permitiendo recuperar la tarea exacta al terminar y medir el paralelismo real.

## 3. Descripcion de la propuesta

1. **Catalogo y configuracion guiada en Descargas:**
   - Reutilizar `GestorHerramientasBunker.HERRAMIENTAS` ([`downloader/tools.py`](../../../src/guarida_manager/downloader/tools.py)) donde ya existe `github-token-manager` (`es_critica=False`).
   - Registrar `guarda-tokens` (`gt`) y `norma` como herramientas externas opcionales (`es_critica=False`), detectadas tanto en el bunker (`herramientas/`) como en `PATH`, reutilizando la comprobacion `ecosistema_opcional` de `doctor`.
   - Anadir configuracion guiada en 1 clic por proyecto activo (para `gtm`: `bind` + `backup status` + respeto de `GUARIDA_MODO_OFFLINE`; para `gt`: deteccion/ruta de cache y fallback a AST/RAG interno; para `norma`: inicializacion/deteccion de `.norma/config.json` y toggles de auditoria).
2. **Contrato asincrono no bloqueante de dos carriles (handoff):**
   - Al delegar `gt`, `gtm` o `norma`, el host crea un `job_id` en `worker/queue_store.py` con `correlacion` y `estado_reanudacion` (*checkpoint*) y **arranca la herramienta inmediatamente en paralelo** (`t_dispatch`).
   - **La herramienta nunca espera a que el modelo termine de generar texto**; y **el modelo nunca espera a que la herramienta termine**.
   - El host tiene la **obligacion de registrar** `t_chat_released` (evento ligero fuera de banda) en cuanto cierra el turno y libera el chat.
   - Al finalizar, la herramienta persiste resultado + identidad (`job_id`, `herramienta`, `correlacion`, `t_job_finished`) en el buzon persistente de la sesion (`worker/events.py`).
   - En el siguiente turno, el chat inyecta `(estado_reanudacion + resultado)` de forma idempotente, completa `t_result_injected` y retoma la tarea exactamente donde la dejo.
   - Un conciliador determinista cruza las marcas (`t_dispatch`, `t_chat_released`, `t_job_finished`, `t_result_injected`, `turnos_chat_en_paralelo`, `jobs_en_paralelo`) para calcular y reportar metricas reales de tiempo ahorrado y paralelismo.

## 4. Beneficios esperados

- **Experiencia de usuario fluida:** cero congelaciones del chat al lanzar auditorias `norma`, operaciones `gtm` o busquedas/verificaciones `gt`.
- **Continuidad de tarea:** recuperacion exacta mediante `job_id` + `estado_reanudacion` sin obligar al usuario a recordar que estaba haciendo.
- **Metricas honestas y verificables:** separacion real entre ventana libre potencial (`max(0, t_job_finished - t_chat_released)`) y paralelismo aprovechado (`turnos_chat_en_paralelo > 0` o `jobs_en_paralelo > 0`).
- **Alineacion con el modo offline/bunker:** las tres son opt-in, sin descargas forzadas ni dependencias obligatorias del nucleo.

## 5. Riesgos, coste y dependencias

- **Complejidad media:** requiere esquema de marcas de tiempo y buzon por sesion en `worker/queue_store.py`, evento ligero de ACK `t_chat_released` y reconciliacion fuera de banda.
- **Riesgo de overhead en comandos muy rapidos:** si un comando tarda menos que el coste de encolado/reanudacion, conviene conservar un umbral `fast_sync` calibrable con las propias metricas recolectadas.
- **Riesgo de reloj:** usar `monotonic_ms` junto con UTC ISO-8601 cuando host y worker comparten maquina para evitar desviaciones por ajustes NTP.
- **Dependencias previas:** `Local Worker` (`queue_store.py`, `events.py`), `json_estandar.py` v2, `integracion_gtm.py` y `evaluacion/core/orchestrator.py` (ya implementados).

## 6. Alternativas o enfoques posibles

1. **Integracion sincrona con espera en turno HTTP:** descartada porque bloquea el chat y reproduce la limitacion actual de otros IDE.
2. **Incluir `t_chat_released` antes de lanzar la herramienta:** descartada porque obligaria a esperar el fin de generacion del modelo y retrasaria inutilmente el arranque de `gt`/`gtm`/`norma`.
3. **Contrato de dos carriles independientes con registro obligatorio de `t_chat_released` (elegida):** arranque inmediato `fire-and-forget`, eventos independientes unidos por `job_id` y reconciliacion de metricas fuera de banda.

## 7. Criterio de activacion o cierre

- **Condiciones para pasar a implementacion:** aprobacion del diseno en [`ADR-071`](../../DECISIONES/ADR-071-herramientas-externas-gt-gtm-norma-y-contrato-asincrono.md) y definicion del payload compartido con `gt`, `gtm` y `norma`.
- **Referencias vinculadas:** [`ADR-071`](../../DECISIONES/ADR-071-herramientas-externas-gt-gtm-norma-y-contrato-asincrono.md), [`ADR-020`](../../DECISIONES/ADR-020-integracion-automatizada-opencode.md), [`ADR-028`](../../DECISIONES/ADR-028-evolucion-grafo-ast-y-mcp-codegraph.md), [`ADR-031`](../../DECISIONES/ADR-031-evaluacion-integral-combinaciones-y-bca.md), [`ADR-033`](../../DECISIONES/ADR-033-modo-servidor-inferencia-y-perfiles.md), [`ADR-041`](../../DECISIONES/ADR-041-wrappers-cli-mcp-auditados-sobre-worker.md).
