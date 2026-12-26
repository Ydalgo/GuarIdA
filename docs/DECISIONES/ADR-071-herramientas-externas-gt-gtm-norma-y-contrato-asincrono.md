# ADR-071: Herramientas Externas (`gt`, `gtm`, `norma`) y Contrato Asincrono No Bloqueante de Dos Carriles

## 1. Identificacion del componente

- **Nombre:** Catalogo opcional de `gt`/`gtm`/`norma` y contrato de delegacion asincrona con metrica obligatoria `t_chat_released`
- **Identificador:** ADR-071
- **Version:** 1.0
- **Fecha de creacion:** 2026-12-25
- **Ultima modificacion:** 2026-12-25
- **Estado:** Propuesto
- **Ubicacion en el proyecto:** `src/guarida_manager/downloader/tools.py`, `src/guarida_manager/downloader/manifest.py`, `src/guarida_manager/integracion_gtm.py`, `src/guarida_manager/evaluacion/core/orchestrator.py`, `src/guarida_manager/worker/queue_store.py`, `src/guarida_manager/worker/events.py`, `src/guarida_manager/web/routes/integrations.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/chat.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**Que problema queremos resolver?**

En la arquitectura actual de GuarIdA:
- `github-token-manager` (`gtm`) ya esta registrado en `GestorHerramientasBunker` y cableado en `integracion_gtm.py` y `web/routes/integrations.py`.
- `norma` ya se integra en CI (`.github/workflows/verificar.yml`) y en `evaluacion/core/orchestrator.py` (`ejecutar_suite_norma`), pero no figura como herramienta externa configurable en la zona de descargas.
- `gt` (`guarda-tokens`) no esta registrado en el catalogo de herramientas externas ni en `src/` (solo se comprueba como `ecosistema_opcional` en `doctor`).
- Cuando un chat o IDE lanza una CLI externa larga (`gt`, `gtm`, `norma`), el patron sincrono bloquea el turno del usuario o pierde el contexto de reanudacion cuando termina la ejecucion. Ademas, las herramientas no conocen si el chat quedo realmente liberado mientras corrian, por lo que no pueden calcular metricas reales de tiempo ahorrado ni paralelismo.

**Por que es necesario?**

Unificar las tres herramientas como componentes opt-in descargables/configurables y definir desde el principio un contrato asincrono no bloqueante evita bloquear al usuario, evita acoplar el nucleo offline a dependencias externas y habilita metricas empiricas reales tanto en GuarIdA como en las propias herramientas.

**Que ocurriria si no existiese?**

- Configuracion fragmentada y manual por herramienta.
- Turnos de chat congelados durante busquedas, auditorias o flujos Git/GitHub.
- Metricas de "tiempo ahorrado" basadas en estimaciones ciegas en lugar de tiempos reales de liberacion del chat.

**Objetivo principal:**

Registrar `gt`, `gtm` y `norma` como herramientas externas opcionales con configuracion guiada en la zona de descargas y establecer el contrato asincrono de dos carriles independientes con registro obligatorio de `t_chat_released` y recuperacion automatica de la tarea en el chat.

**Objetivos secundarios:**

- Preservar el modo 100% offline/bunker (`GUARIDA_MODO_OFFLINE=1`) y la degradacion elegante cuando alguna herramienta no este instalada.
- Mantener compatibilidad con `opencode_integrator.py` (`ADR-020`), `mcp/server.py` (`ADR-028`, `ADR-041`) y `json_estandar.py` v2 (`ADR-029`).

## 3. Analisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Alternativa A — Ejecucion sincrona con espera en el turno HTTP/chat:**
   - *Descripcion:* el agente ejecuta el subproceso y espera su salida antes de responder.
   - *Ventajas:* implementacion trivial.
   - *Inconvenientes:* bloquea el chat durante toda la ejecucion y no permite trabajo en paralelo.
2. **Alternativa B — Incluir `t_chat_released` en la peticion de lanzamiento:**
   - *Descripcion:* esperar a que el modelo termine de generar su respuesta para conocer `t_chat_released` y solo entonces lanzar `gt`/`gtm`/`norma`.
   - *Ventajas:* un unico payload inicial completo.
   - *Inconvenientes:* **inaceptable**: retrasa el arranque de la herramienta durante toda la generacion del modelo y desperdicia tiempo real.
3. **Alternativa C — Contrato asincrono de dos carriles independientes (elegida):**
   - *Descripcion:* `t_chat_released` forma parte **obligatoria del esquema del contrato**, pero se emite como evento independiente fuera de banda vinculado por `job_id`. El lanzamiento de la herramienta ocurre al instante (`t_dispatch`) sin esperar al modelo, y el modelo continua/cierra su turno sin esperar a la herramienta.

**Solucion elegida:**

Alternativa C: catalogo unificado opt-in en `downloader/tools.py` + contrato de dos carriles independientes en `worker/queue_store.py` / `worker/events.py` con conciliacion de metricas fuera de banda.

**Justificacion de la eleccion:**

Es la unica opcion que cumple simultaneamente tres invariantes:
1. Cero espera del chat por la herramienta.
2. Cero espera de la herramienta por el modelo.
3. Metricas reales y auditables del instante exacto de liberacion del chat (`t_chat_released`).

**Soluciones descartadas:**

- Alternativa A (bloqueo sincrono).
- Alternativa B (barrera previa al lanzamiento para capturar `t_chat_released`).
- Descarga automatica obligatoria de `gt`/`gtm`/`norma` al instalar GuarIdA (incompatible con politica opt-in y bunker).

**Consecuencias de la decision:**

- Requiere persistir marcas temporales y `estado_reanudacion` en `queue_store.py` (SQLite WAL).
- Las herramientas externas (`gt`, `gtm`, `norma`) deben aceptar/registrar un reporte de cierre o evento de metricas opcional sin bloquear su ejecucion.

## 4. Funcionamiento interno

**Descripcion general:**

1. **Zona de descargas y configuracion guiada:**
   - `GestorHerramientasBunker.HERRAMIENTAS` gestionara `github-token-manager` (ya existente), `guarda-tokens` (`gt`) y `norma` con `es_critica=False`.
   - Resolucion hibrida: primero carpeta aislada en `herramientas/<id>/`, despues `PATH` del sistema (reutilizando la deteccion `ecosistema_opcional` de `doctor`).
   - Asistente minimo por herramienta en la UI de Descargas/Integraciones:
     - `gtm`: vinculacion de perfil (`bind`), comprobacion `backup status` y guarda de `GUARIDA_MODO_OFFLINE`.
     - `gt`: verificacion de ejecutable/cache y fallback transparente a `arbol_nodos.py` / RAG hibrido.
     - `norma`: deteccion/inicializacion de `.norma/config.json` y seleccion de auditorias (`documentacion`, `seguridad`, `verificar`).

2. **Flujo de ejecucion asincrona (dos carriles):**
   - **Paso 1 (`t_dispatch`):** el chat/orquestador crea el registro en `worker/queue_store.py` con `job_id`, `herramienta`, `sesion_id`, `correlacion` y `estado_reanudacion` (*checkpoint* compacto: objetivo, paso pendiente y accion esperada al recibir el resultado).
   - **Paso 2 (Carril A — herramienta, inmediato):** el `Local Worker` arranca el subproceso `gt`/`gtm`/`norma` al instante sin esperar al modelo. Al terminar, persiste el resultado compactado + `t_job_finished` + identidad (`job_id`, `herramienta`, `correlacion`).
   - **Paso 3 (Carril B — chat, en paralelo):** el modelo termina de emitir su respuesta. En el instante exacto en que el chat vuelve a estar disponible para el usuario, el host persiste `t_chat_released` en `queue_store.py` (evento ligero fuera de banda) y deja el chat libre.
   - **Paso 4 (Reconciliacion de metricas):** cuando coexisten las marcas del `job_id`, un conciliador determinista calcula las metricas reales y las expone/notifica fuera de banda a la herramienta y al registro interno de GuarIdA.
   - **Paso 5 (Recuperacion exacta):** en el siguiente turno de la sesion (sin interrumpir al usuario si esta escribiendo), el orquestador inyecta `(estado_reanudacion + resultado)` identificado con `[JOB <job_id> | tool=<herramienta> | correlacion=<etiqueta> | estado=<ok|error>]`, registra `t_result_injected` y marca el buzon como consumido de forma idempotente.

**Entradas (contrato minimo):**

```json
{
  "job_id": "job_...",
  "herramienta": "gt | gtm | norma",
  "sesion_id": "ses_...",
  "correlacion": "etiqueta_legible",
  "modo": "async_no_bloqueante",
  "estado_reanudacion": {
    "paso_pendiente": "descripcion breve del siguiente paso",
    "accion_esperada": "que hacer al recibir el resultado"
  },
  "timing": {
    "t_dispatch_utc": "2026-12-25T15:08:00.120Z",
    "t_chat_released_utc": "2026-12-25T15:08:00.290Z",
    "t_job_finished_utc": "2026-12-25T15:08:24.810Z",
    "t_result_injected_utc": "2026-12-25T15:08:31.050Z",
    "monotonic_ms": {
      "dispatch": 0,
      "chat_released": 170,
      "job_finished": 24690,
      "result_injected": 30930
    },
    "turnos_chat_en_paralelo": 2,
    "jobs_en_paralelo": 1
  }
}
```

**Salidas:**

- Resultado persistido de la herramienta (JSON compacto o salida acotada + codigo de retorno).
- Evento de notificacion en `worker/events.py` vinculado a `sesion_id` y `job_id`.
- Registro reconciliado de metricas de paralelismo (consumible por GuarIdA y notificable fuera de banda a `gt`/`gtm`/`norma`).

**Dependencias internas y externas:**

- Internas: `downloader/tools.py`, `downloader/manifest.py`, `integracion_gtm.py`, `evaluacion/core/orchestrator.py`, `worker/queue_store.py`, `worker/events.py`, `json_estandar.py`, `mcp/server.py`.
- Externas (todas opcionales): `gt`, `gtm`, `norma`.

**Diagrama de funcionamiento:**

```mermaid
sequenceDiagram
    participant C as Chat / Modelo
    participant Q as queue_store (contrato job_id)
    participant T as Herramienta (gt / gtm / norma)

    Note over C,T: t_dispatch — Arranque inmediato en paralelo
    C->>Q: Crea job_id + checkpoint (no bloquea)
    Q->>T: Lanza subproceso al instante
    par Carril A: herramienta
        T->>T: Ejecuta sin esperar al modelo
        T->>Q: Guarda resultado + t_job_finished
    and Carril B: chat
        C->>C: Sigue generando / cierra respuesta
        C->>Q: Registra t_chat_released (evento ligero)
    end
    Note over Q: Concilia metricas cuando existan ambas marcas<br/>(sin frenar chat ni herramienta)
    Q-->>C: En el siguiente turno inyecta resultado + checkpoint
```

## 5. Algoritmos y logica de decision

**Nombre del algoritmo:** Conciliacion determinista de ventanas paralelas (`reconciliar_metricas_handoff`).

**Objetivo:**

Cuantificar con precision el bloqueo real del chat, la ventana en paralelo y el aprovechamiento efectivo sin mezclar espera pasiva con trabajo real.

**Principio de funcionamiento:**

| Metrica | Formula | Interpretacion |
| :--- | :--- | :--- |
| `bloqueo_chat_ms` | `max(0, t_chat_released - t_dispatch)` | Tiempo real que el usuario espero antes de recuperar el chat. |
| `ventana_libre_ms` | `max(0, t_job_finished - t_chat_released)` | Tiempo en que el chat estuvo libre mientras la herramienta seguia corriendo (`0` si la herramienta termino antes que el modelo). |
| `solapamiento_generacion_ms` | `max(0, min(t_job_finished, t_chat_released) - t_dispatch)` | Trabajo de la herramienta que ocurrio mientras el modelo aun estaba generando texto. |
| `latencia_reanudacion_ms` | `max(0, t_result_injected - t_job_finished)` | Tiempo que el resultado espero en el buzon antes de re-entrar al chat. |
| `paralelismo_aprovechado` | `(turnos_chat_en_paralelo > 0) or (jobs_en_paralelo > 0)` | Distingue tiempo libre potencial de tiempo realmente aprovechado por el usuario o por otro job. |

**Variables y parametros:**

- Reloj dual: UTC ISO-8601 para trazabilidad entre procesos + `monotonic_ms` (`perf_counter_ns` normalizado) cuando host y worker comparten equipo.
- Umbral de rentabilidad (`umbral_fast_sync_ms`, configurable): si el historico de un comando muestra que su ejecucion media es menor que el overhead de encolado y reanudacion, puede elegirse ejecucion rapida directa en lugar de delegacion asincrona.

**Casos limite:**

- Si la herramienta termina antes que el modelo (`t_job_finished <= t_chat_released`): `ventana_libre_ms = 0`, `solapamiento_generacion_ms = t_job_finished - t_dispatch`, y el resultado queda listo para el siguiente paso inmediato sin retraso.
- Si el host aun no ha emitido `t_chat_released` al finalizar la herramienta: el conciliador deja las metricas en estado `pendiente_ack_host` y las cierra cuando llega el evento.

## 6. Eleccion tecnologica

- Python 3.12 (stdlib + infraestructura existente de GuarIdA).
- SQLite en modo WAL (`worker/queue_store.py`) para persistencia transaccional de jobs, checkpoints, buzon por sesion y marcas temporales.
- Contratos JSON deterministas (`json_estandar.py` v2).
- Exposicion modular en `web/routes/integrations.py` y `mcp/server.py` siguiendo `ADR-041`.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad y modo bunker:** nunca exponer tokens PAT ni credenciales en payloads de `job_id`, checkpoints o metricas; `gtm` mantiene el bloqueo de subcomandos remotos cuando `GUARIDA_MODO_OFFLINE=1` ([`integracion_gtm.py`](../../src/guarida_manager/integracion_gtm.py)).
- **Idempotencia:** cada `job_id` en el buzon se marca como consumido una sola vez para evitar re-inyecciones duplicadas en turnos posteriores.
- **Privacidad de metricas:** el reporte de tiempos hacia `gt`/`gtm`/`norma` solo contiene identificadores tecnicos, timestamps y contadores numericos (cero contenido de mensajes del usuario).
- **Rendimiento:** el evento `t_chat_released` debe ser O(1) y no bloqueante; la conciliacion no interfiere con el hilo de inferencia ni con el subproceso CLI.
- **Mantenimiento:** desacoplar el adaptador de cada herramienta externa detras de un contrato comun para facilitar su evolucion independiente.

## 8. Integracion y pruebas

- **Pendiente de implementacion** (siguiente fase tras aprobacion de este ADR):
  1. Registrar `guarda-tokens` (`gt`) y `norma` en `downloader/manifest.py` y `downloader/tools.py` junto a `github-token-manager`.
  2. Anadir tarjeta/configuracion guiada de las tres herramientas en la zona de descargas/integraciones de la Web UI.
  3. Extender `worker/queue_store.py` y `worker/events.py` con `estado_reanudacion`, marcas de contrato (`t_dispatch`, `t_chat_released`, `t_job_finished`, `t_result_injected`), contadores de paralelismo y buzon idempotente por sesion.
  4. Cubrir con tests unitarios offline:
     - Lanzamiento inmediato sin esperar `t_chat_released`.
     - Caso `t_chat_released < t_job_finished` (ventana libre real > 0).
     - Caso `t_job_finished <= t_chat_released` (solapamiento con generacion, sin retraso).
     - Consumo idempotente del buzon y recuperacion exacta del `estado_reanudacion`.
     - Bloqueo de `gtm` remoto con `GUARIDA_MODO_OFFLINE=1`.
     - Ausencia de fugas de secretos/mensajes en el reporte de metricas.

## 9. Historial de cambios y evolucion

| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-25 | Creacion de `ADR-071` | Formalizar integracion opcional de `gt`/`gtm`/`norma` en descargas y contrato asincrono de dos carriles con metrica obligatoria `t_chat_released` | Define arquitectura sin bloqueos ni perdidas de contexto para Chat/IDE |

## 10. Referencias y trazabilidad

- **Ideas relacionadas:** [`IDEA-103`](../IDEAS/PLANIFICADAS/IDEA-103-integracion-gt-gtm-norma-y-handoff-asincrono-chat.md)
- **Decisiones relacionadas:** [`ADR-020`](ADR-020-integracion-automatizada-opencode.md), [`ADR-028`](ADR-028-evolucion-grafo-ast-y-mcp-codegraph.md), [`ADR-029`](ADR-029-json-estandar-universal-ast-externo-y-arnes-modelo.md), [`ADR-031`](ADR-031-evaluacion-integral-combinaciones-y-bca.md), [`ADR-033`](ADR-033-modo-servidor-inferencia-y-perfiles.md), [`ADR-041`](ADR-041-wrappers-cli-mcp-auditados-sobre-worker.md)
- **Modulos base existentes:** [`integracion_gtm.py`](../../src/guarida_manager/integracion_gtm.py), [`downloader/tools.py`](../../src/guarida_manager/downloader/tools.py), [`evaluacion/core/orchestrator.py`](../../src/guarida_manager/evaluacion/core/orchestrator.py), [`local_worker.md`](../MODULOS/local_worker.md)
