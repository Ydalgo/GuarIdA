# ADR-033: Modo Servidor de Inferencia Dedicado, Perfiles de Servicio y Modo Hibrido con Gates

## 1. Identificacion del componente

- **Nombre:** Modo Servidor de Inferencia Dedicado (`guarida serve`) y Configurador de Perfiles
- **Identificador:** `ADR-033`
- **Version:** `1.0.0` (Diseno aprobado pre-implementacion)
- **Fecha de creacion:** `2026-12-12`
- **Ultima modificacion:** `2026-12-13`
- **Estado:** Implementado y Verificado (`P6-1..P6-4`)
- **Ubicacion en el proyecto:** `src/guarida_manager/inference_server/` (nuevo paquete ligero), `src/guarida_manager/cache.py`, `src/guarida_manager/comparator.py`, `src/guarida_manager/opencode_integrator.py`, `src/guarida_manager/cli.py`, `src/guarida_manager/web/server.py`, `src/guarida_manager/web/routes/models.py`, `src/guarida_manager/web/static/`
- **Responsable:** Equipo GuarIdA

---

## 2. Problema y necesidad

**Que problema queremos resolver?**
Cuando el usuario utiliza GuarIdA unicamente para descargar, afinar, calibrar y servir modelos locales hacia clientes externos como **OpenCode** (sin usar el chat web propio, RAG clinico ni orquestadores internos):
1. No existe una ultima fase en la Web UI que traslade automaticamente lo configurado y evaluado en la sesion web a un perfil persistido de servidor dedicado.
2. No existe un modo de arranque ligero (`guarida serve`) que levante unicamente los motores necesarios sin cargar la SPA ni servicios prescindibles.
3. No existe separacion por **3 modos operativos** (`guarida-rapido`, `guarida-chat`, `guarida-potente`) con **gates obligatorios** de calidad y presupuesto real de RAM (`Pesos + KV(ctx) + Margen SO`).

**Objetivo principal:**
Convertir la Web UI en el configurador oficial de un perfil `servidor_inferencia` en `config.db` y anadir el modo `guarida serve` con seleccion automatica por ranking, gates estrictos de admision, cero cierre por inactividad y sincronizacion directa de los 3 alias en `opencode.json`.

---

## 3. Analisis de alternativas y decisiones

- **Alternativa A (descartada):** Eliminar la Web UI y configurar por ficheros YAML/JSON manuales. *Inconveniente:* pierde el afinamiento empirico (`llama-bench` + CAM) y la comodidad visual.
- **Alternativa B (descartada):** Alternar modelos automaticamente en mitad de un turno en equipos modestos. *Inconveniente:* destruye el `KV cache` / `prompt cache` y anade segundos de carga desde disco en cada cambio.
- **Alternativa C (elegida):** Mantener la Web UI como configurador + anadir una ultima fase/panel **"Servidor de Inferencia"** que persiste el perfil en `config.db` y alimenta un comando ligero `guarida serve` con 3 modos fijos (`guarida-rapido`, `guarida-chat`, `guarida-potente`) y opcion hibrida A+B condicionada por gates estrictos.

**Consecuencias de la decision:**
- Si el cliente externo no usa RAG (caso habitual con OpenCode), **no se carga ningun modelo de embeddings**.
- En `guarida serve`, `cierre_inactividad_activo` queda desactivado por defecto (`False`).
- Dentro de un mismo turno sincrono en OpenCode, el modelo elegido atiende todo el turno hasta la respuesta final (conservando `KV cache` y evitando recargas).

---

## 4. Funcionamiento interno

### 4.1. Los 3 Modos / Perfiles de Servicio

Cada modo es un perfil completo compuesto por: **modelo GGUF** (por defecto el `#1` del ranking que supere el gate), **parametros de motor** (`configuracion_optima`: `ngl`, `ctx_size`, `kv_cache_type`, `batch`, `threads`, `extra_args`), **parametros de inferencia** (`temperature`, `top_p`, `repeat_penalty` de CAM) y **prompt madre** (`system_prompt` por defecto cuando el cliente no envia uno o cuando se activa `forzar_perfil`):

| Alias en OpenCode / API | Proposito | Comportamiento por defecto |
| :--- | :--- | :--- |
| **`guarida-potente`** | Refactor, codigo complejo, analisis multiarchivo | Mejor modelo por `Score General` en codigo/razonamiento; fijo todo el turno. |
| **`guarida-chat`** | Conversacion general fluida sin herramientas de codigo | Mejor modelo conversacional segun `Score General` + temperatura natural (`0.6-0.7`). |
| **`guarida-rapido`** | Respuestas veloces o modo hibrido dual (A+B) | Si supera los gates duales (calidad + RAM dual): mantiene residente ligero (`8084`) + potente (`8083`). Si no: modo ligero puro. |

### 4.2. Modo Hibrido `guarida-rapido` (A + B) "sin tocar la parte del otro"

Cuando `guarida-rapido` opera en modo hibrido dual autorizado:
1. **Capa determinista (Opción A, 0 ms):** inspecciona la peticion entrante en el router `/v1/chat/completions`. Las consultas simples van al ligero (`8084`); las peticiones de codigo/refactor complejo van directamente al potente (`8083`).
2. **Ejecucion separada en consultas mixtas (Opción B):** si el modelo ligero detecta que una parte requiere analisis/codigo avanzado (via llamada estructurada validada), el router solicita esa parte al modelo potente (`8083`) y entrega la salida del potente **integra en la respuesta final sin que el modelo pequeno la reescriba ni recorte**.

### 4.3. Flujo de Configuracion Web -> `guarida serve` -> OpenCode

```mermaid
flowchart LR
    WEB["Web UI (Configurador)\nHardware + Descargas + Afinamiento/CAM\n+ Fase Servidor de Inferencia"] --> DB["config.db\nconfiguracion_optima + perfil_servidor"]
    DB --> SERVE["guarida serve\n(sin SPA, sin embeddings si no hay RAG,\ncierre_inactividad=False)"]
    SERVE --> OP["opencode_integrator.py\nRegistra guarida-rapido / guarida-chat / guarida-potente"]
    SERVE --> M1["llama-server :8083 (potente)"]
    SERVE --> M2["CoordinadorCPU :8084 (ligero, si aplica)"]
```

---

## 5. Algoritmos, Gates Obligatorios y Presupuesto de RAM

### 5.1. Regla Universal de Presupuesto de RAM (en TODOS los modos)

Ningun modo (`guarida-rapido`, `guarida-chat`, `guarida-potente` ni hibrido) puede activarse ni seleccionar un `ctx_size` si no cumple estrictamente:

- **Modo de un modelo:**
  `Pesos_GGUF + KV_cache(ctx_size, kv_cache_type) + Margen_SO_y_Cliente <= RAM_total`
- **Modo hibrido dual (ambos residentes):**
  `Pesos_ligero + KV_ligero(ctx_1) + Pesos_potente + KV_potente(ctx_2) + Margen_SO_y_Cliente <= RAM_total`

Si la suma supera la RAM fisica disponible (sin swap), el configurador bloquea esa combinacion (o reduce `ctx_size` maximo permitido) explicando el motivo exacto.

### 5.2. Gates de Calidad Minima por Modo (prohibicion de modelos no aptos)

El configurador **prohibe expresamente** asignar un modelo a un modo si no supera las puntuaciones minimas registradas en `config.db` (afinamiento + CAM + `BCA`):

| Modo | Gate Obligatorio de Admision |
| :--- | :--- |
| **`guarida-potente`** | `Score General >= umbral_potente` + puntuacion minima en codigo/instrucciones y `tool_calling`/JSON valido. |
| **`guarida-chat`** | `Score General >= umbral_chat` + coherencia/seguridad minima (no exige `tool_calling`). |
| **`guarida-rapido` (puro)** | Velocidad minima (`tok/s`) + precision basica minima. |
| **`guarida-rapido` (hibrido dual)** | **Todo lo anterior** + superar test especifico de **deteccion/enrutamiento + `tool_calling` limpio** + pasar el **presupuesto dual de RAM** (`Pesos + KV + Margen SO` de ambos modelos). |

### 5.3. Seleccion Automatica por Ranking

Cuando el usuario deja un modo en `"Automatico (mejor ranking)"`, GuarIdA consulta `config.db` filtrado por:
1. Modelos instalados en disco + calibrados en el `hash_hardware` actual.
2. Que cumplan los gates de calidad y RAM del modo.
3. Ordenados descendentemente por `Score General` (o `Score` de la categoria correspondiente).

---

## 6. Tecnologia utilizada

- **Persistencia:** SQLite en `config.db` (preferencia/tabla `perfil_servidor` en `cache.py`).
- **Motores:** `GestorLlamaServer` (`8083`) y `CoordinadorCPU` (`8084`), reutilizando `LlamaServerConfig.desde_afinamiento(...)` y `Comparator` para estimacion de VRAM/RAM/KV.
- **Integracion OpenCode:** `opencode_integrator.py` ampliado para registrar los 3 alias (`guarida-rapido`, `guarida-chat`, `guarida-potente`) apuntando al router/servidor local.
- **CLI:** nuevo subcomando `guarida serve [--port 8083] [--with-mcp] [--solo-modo <modo>]`.

---

## 7. Seguridad, limites y riesgos

- **Cero carga innecesaria:** sin RAG activo no se carga ningun modelo de embeddings; en `guarida serve` no se levantan SPA, colas de chat ni worker salvo flag explicito.
- **Sin espera falsa en OpenCode:** en un mismo turno HTTP de OpenCode el cliente espera hasta recibir la respuesta completa (no existe *push* espontaneo del servidor tras cerrar el turno; la delegacion asincrona solo aplica si se usa MCP con `task_id` y recogida en un turno posterior).
- **Politica fail-closed en gates:** si ningun modelo cumple el umbral minimo de un modo, no se permite activarlo silenciosamente con un modelo degradado; se muestra el motivo exacto y que test/calibracion falta ejecutar.

---

## 8. Plan de Implementacion por Pasos (Listo para ejecutar)

1. **Paso 1 — Presupuesto RAM + Gates (`cache.py`, `comparator.py`, `inference_server/gates.py`):**
   - Implementar `calcular_memoria_total_perfil(modelo, ctx_size, kv_type)` y `evaluar_admision_modo(modelo_id, modo, hash_hardware)`.
   - Implementar `seleccionar_mejor_por_ranking(modo, hash_hardware)` y persistencia de `perfil_servidor` en `config.db`.
2. **Paso 2 — Router / Proxy OpenAI ligero (`inference_server/router.py`):**
   - Endpoint `/v1/chat/completions` y `/v1/models` que resuelve el alias (`guarida-rapido`, `guarida-chat`, `guarida-potente`), mantiene `cierre_inactividad=False` y ejecuta el enrutado hibrido A+B sin reescritura de salida del potente.
3. **Paso 3 — CLI `guarida serve` + `opencode_integrator.py`:**
   - Anadir `guarida serve` en `cli.py` y soporte multi-alias (`guarida-rapido`, `guarida-chat`, `guarida-potente`) en `opencode_integrator.py`.
4. **Paso 4 — Configurador final en Web UI (`web/routes/models.py`, `index.html`, `app.js`):**
   - Anadir la seccion/paso final **"Servidor de Inferencia"** con selector `"Automatico (mejor ranking)"` / manual filtrado por gates, edicion de temperatura/prompt madre/contexto, validacion RAM en vivo y boton **"Guardar y sincronizar OpenCode"**.
5. **Paso 5 — Pruebas (`tests/test_inference_server.py`):**
   - Verificar bloqueo por gate de calidad, bloqueo por presupuesto RAM (`Pesos + KV + Margen SO`), seleccion #1 por ranking, enrutado hibrido sin reescritura y generacion de `opencode.json` con los 3 alias.

---

## 9. Pruebas y verificacion realizadas

- [`tests/test_inference_server.py`](../../tests/test_inference_server.py): **`4/4 OK`** (`1.232s`) ejecutada con `.\runtime\python\python.exe -m unittest discover -s tests -p test_inference_server.py -v`.
- Regresion de [`tests/test_opencode.py`](../../tests/test_opencode.py) y [`tests/test_services_and_cli.py`](../../tests/test_services_and_cli.py).

---

## 10. Evolucion y roadmap

- Registrado en [`docs/ROADMAP.md`](../ROADMAP.md) como bloque **Prioridad 6 (`P6-1..P6-4`)** para implementacion inmediata al retomar.
