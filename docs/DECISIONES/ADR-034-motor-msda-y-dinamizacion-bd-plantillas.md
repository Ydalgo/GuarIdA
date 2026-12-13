# FICHA DE DOCUMENTACION TECNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Este documento explica que es, por que existe, que alternativas hubo, que se eligio, como funciona realmente, que algoritmos usa, con que tecnologia esta hecho, que riesgos tiene, que pruebas pasara y como evoluciono el diseno del **Motor MSDA** y la dinamizacion mediante **Base de Datos + Plantillas**.

---

## 1. Identificacion del componente

- **Nombre:** Motor de Sincronizacion, Dependencias y Automatizacion (**MSDA**) y Capa Dinamica de Base de Datos + Plantillas
- **Identificador:** ADR-034
- **Version:** 1.0
- **Fecha de creacion:** 2026-12-13
- **Ultima modificacion:** 2026-12-13
- **Estado:** Implementado y Verificado (`MSDA-1..MSDA-4`)
- **Ubicacion en el proyecto (planificada):**
  - `src/guarida_manager/msda/` (`engine.py`, `sync.py`, `dependencies.py`, `automation.py`, `templates.py`, `seed.py`)
  - Integracion con `src/guarida_manager/cache.py`, `src/guarida_manager/worker/`, `src/guarida_manager/downloader/`, `src/guarida_manager/calibracion/`, `src/guarida_manager/tuning/`, `src/guarida_manager/rag_especialidades.py`, `src/guarida_manager/apoyo_clinico.py`, `src/guarida_manager/orquestador_agentes.py` y `src/guarida_manager/web/`.
- **Responsable:** Equipo de Arquitectura GuarIdA

---

## 2. Problema y necesidad

**¿Que problema queremos resolver?**

En la auditoria estructural de `src/guarida_manager/` se identificaron **8 bloques estaticos** con catalogos, plantillas, reglas y manifiestos embebidos directamente en codigo Python o HTML:
1. **Modelos y roles:** `CatalogoModelos.MODELOS` (`downloader/models.py`) y `RolAgente`/`AsignacionRoles` (`roles.py`).
2. **Manifiestos y dependencias externas:** `MANIFIESTO_HERRAMIENTAS` (`downloader/manifest.py`), `GestorHerramientasBunker.HERRAMIENTAS` (`downloader/tools.py`), `CHECKSUMS_CONOCIDOS` (`downloader/binaries.py`) y `PAQUETES_PINNED` (`downloader/packages.py`).
3. **Prompts madre y perfiles CAM:** `PLANTILLAS_PROMPT_MADRE` (`calibracion/prompts/templates.py`), `PERFILES_COMPORTAMIENTO_BASE` (`calibracion/parameters/sampling.py`) y regex/mapeos de clasificacion (`calibracion/core/profile_manager.py`).
4. **Tuning, escenarios y Ground Truth:** `PerfilBarrido`/`PerfilBateria` (`tuning/perfiles.py`), registro base (`tuning/escenarios.py`) y `BANCO_GROUND_TRUTH` (`evaluacion/datasets/ground_truth.py`).
5. **Criterios RAG por especialidad:** `CRITERIOS_ESPECIALIDADES` (`rag_especialidades.py`).
6. **Lexicones e informes clinicos:** conjuntos lexicos deterministas (`_PALABRAS_*`, `_ABSOLUTISMOS`, `_FRASES_RUMIACION`) y estructura de informe en `apoyo_clinico.py`.
7. **Politicas y flujos de agentes:** `_PATRONES_ARCHIVO_PROHIBIDO`, `_EXT_PROHIBIDAS`, `_RE_SECRETOS_DIFF` en `orquestador_agentes.py`.
8. **Interfaz web estatica:** fases, paneles y textos fijos en `web/static/index.html`.

Ademas, cuando cambia un modelo, un binario, una especialidad o la configuracion del hardware, hoy no existe un motor unico que **sincronice** todos los consumidores, **valide dependencias** en grafo y **automatice** las reacciones del sistema.

**¿Por que es necesario?**

Sin dinamizacion ni MSDA, cada nuevo modelo, especialidad, perfil o regla exige editar codigo Python y publicar una nueva version, y la sincronizacion entre `config.db`, `opencode.json`, `worker.db` y la Web UI queda repartida en llamadas ad-hoc.

**Objetivo principal:**

Transformar los 8 bloques estaticos en registros versionados en **SQLite + Plantillas** gobernados por un **Motor MSDA** unico, determinista y seguro para el entorno offline.

**Objetivos secundarios:**

- Mantener compatibilidad total con las APIs actuales mediante carga inicial idempotente (*seeding*) desde los valores por defecto.
- Unificar la resolucion de prerequisitos (hardware, SHA-256, binarios, paquetes, modelos) en un grafo DAG auditable.
- Delegar en `GuarIdA Local Worker` las automatizaciones en segundo plano sin bloquear el servidor web ni el motor de inferencia.

---

## 3. Analisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Alternativa 1 — Mantener diccionarios estaticos en Python:**
   - *Ventajas:* Cero complejidad adicional.
   - *Inconvenientes:* No escala; obliga a modificar codigo para cualquier alta o ajuste; propenso a desincronizacion.
2. **Alternativa 2 — Archivos YAML/JSON sueltos en disco sin BD:**
   - *Ventajas:* Editables manualmente.
   - *Inconvenientes:* Sin transacciones ACID, sin consultas relacionales de dependencias, alto riesgo de corrupcion parcial y dificil auditoria de integridad.
3. **Alternativa 3 — SQLite + Plantillas + Motor MSDA (Elegida):**
   - *Ventajas:* Aprovecha `GestorCache` (`sqlite3` WAL) ya existente en `GuarIdA`, permite versionado e integridad SHA-256 por registro, soporta plantillas parametrizables e integra un DAG de dependencias y automatizacion sobre `Local Worker`.
   - *Inconvenientes:* Requiere migracion por oleadas (`MSDA-1..MSDA-4`) y disciplina en migraciones de esquema.

**Solución elegida:**

**Alternativa 3: Capa Dinamica (SQLite + Plantillas) controlada por el Motor MSDA.**

**Consecuencias de la decision:**

- Los valores actuales en Python pasan a ser **semillas iniciales (`seed`)** versionadas que pueblan SQLite en el primer arranque o migracion si la tabla esta vacia o tiene una version inferior.
- Cualquier cambio en un catalogo, plantilla o estado de dependencia genera un evento trazable que MSDA propaga a los subsistemas suscritos.

---

## 4. Funcionamiento interno

**Descripcion general:**

El **Motor MSDA** se estructura en 4 subcomponentes acoplados por eventos internos y persistencia SQLite:

```mermaid
flowchart TB
    SEED["Semillas Iniciales\n(8 bloques actuales)"] --> DB["SQLite Dinamico\n(catalogos, plantillas, reglas, deps)"]
    DB --> MSDA["Motor MSDA"]
    subgraph MSDA_CORE["Nucleo MSDA"]
        SYNC["1. Sincronizador\n(DB <-> FS <-> OpenCode <-> Web UI)"]
        DEP["2. Resolvedor DAG de Dependencias\n(Hardware, SHA-256, Binarios, Modelos)"]
        TPL["3. Motor de Plantillas\n(Prompts, Informes, Flujos, UI)"]
        AUTO["4. Reglas de Automatizacion\n(Triggers -> Local Worker)"]
    end
    MSDA --> SYNC
    MSDA --> DEP
    MSDA --> TPL
    MSDA --> AUTO
    AUTO --> WORKER["GuarIdA Local Worker\n(worker/queue_store.py)"]
```

**Flujo de ejecucion:**

1. **Arranque / Seed:** `MSDA.inicializar()` verifica el esquema en SQLite, aplica migraciones pendientes y ejecuta `seed` idempotente de los bloques faltantes manteniendo sus hashes SHA-256.
2. **Resolucion de Dependencias (DAG):** Antes de activar un perfil, especialidad RAG, herramienta o flujo multi-agente, `DependenciasMSDA.verificar(nodo_id)` recorre sus aristas (`requiere_hardware`, `requiere_binario`, `requiere_paquete`, `requiere_modelo`, `requiere_pack_rag`) y devuelve estado (`LISTO`, `BLOQUEADO_HARDWARE`, `FALTA_DEPENDENCIA`, `HASH_INVALIDO`).
3. **Renderizado de Plantillas:** `MotorPlantillasMSDA.renderizar(plantilla_id, contexto)` sustituye variables declaradas (`{{...}}`) aplicando sanitizacion estricta y validacion de esquema.
4. **Sincronizacion:** `SincronizadorMSDA.propagar(evento)` actualiza vistas materializadas, regenera `opencode.json` si cambian perfiles (`ADR-033`), invalida caches obsoletas de CAM y notifica a la Web UI.
5. **Automatizacion:** `AutomatizadorMSDA.evaluar_evento(evento)` evalua reglas declarativas almacenadas en BD (ej. *"al abrir búnker -> sincronizar catalogo_verificado"*, *"al cambiar hardware/driver -> invalidar perfiles CAM"*, *"al anadir documento a proyecto -> encolar reindexado en Local Worker"*) y envia tareas idempotentes a `worker/queue_store.py`.

---

## 5. Algoritmos y logica de decision

**Nombre del algoritmo:** Ordenacion Topologica con Validacion de Integridad y Podado por Hardware (`DAG-MSDA`)

**Objetivo:** Determinar en tiempo lineal si una capacidad, perfil, modelo o plantilla es ejecutable en el equipo actual y en que orden deben aprovisionarse o activarse sus prerequisitos.

**Principio de funcionamiento:**

1. Se construye el subgrafo dirigido aciclico desde el nodo objetivo hasta sus hojas (`hardware`, `binario`, `paquete`, `modelo`, `plantilla`).
2. Se detectan ciclos en el registro (si existe ciclo, se rechaza el alta de la dependencia en BD).
3. Se evalua cada nodo hoja a raiz:
   - Integridad: `sha256_actual == sha256_esperado` (cuando aplique).
   - Hardware: `ram_disponible >= ram_minima` y backend compatible (`ADR-033`).
4. Si un nodo padre tiene dependencias opcionales y alguna falla, se degrada limpiamente; si falla una dependencia critica, el nodo queda `BLOQUEADO` con motivo legible para la Web UI y CLI.

**Limitaciones conocidas:**

- Las reglas de automatizacion complejas no deterministas (ej. generar codigo nuevo) no las ejecuta MSDA directamente, sino que las escala a `Local Worker` / orquestador.

---

## 6. Eleccion tecnologica

- **Lenguaje:** Python 3.12 (runtime embebido oficial de `GuarIdA`).
- **Persistencia:** `sqlite3` en modo WAL reutilizando `GestorCache` (`src/guarida_manager/cache.py`).
- **Plantillas:** Motor ligero propio en Python puro (sin dependencias externas obligatorias ni `eval`/`exec`, usando sustitucion segura de marcadores `{{clave}}` y validacion de tipos) o renderizado declarativo JSON/HTML seguro para evitar SSTI (*Server-Side Template Injection*).
- **Ejecucion asincrona:** `GuarIdA Local Worker` (`worker/service.py` y `worker/queue_store.py`).

---

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:**
  - **Cero ejecucion de codigo desde BD/plantillas:** prohibido `eval()`, `exec()` o `jinja2` sin sandbox sobre entradas de BD.
  - **Integridad de manifiestos y listas blancas:** las tablas de `paquetes_pip`, `manifiestos_herramientas`, `checksums_binarios` y `politicas_seguridad` requieren firma/hash SHA-256 verificado y permiso `ROL_ADMIN` para mutaciones.
  - **Proteccion contra Prompt Injection:** las plantillas de prompts conservan separacion estricta de zonas (`system` inmutable vs `contexto_usuario` en `chat.py`).
- **Rendimiento:** Lecturas cacheadas en memoria con invalidacion por `version` / `etag` en SQLite; resolucion DAG en $O(V + E)$ sobre grafos pequeños (< 500 nodos).
- **Mantenimiento y deuda tecnica:** Migracion planificada en 4 hitos (`MSDA-1` a `MSDA-4`) para evitar regresiones en la suite existente.

---

## 8. Integracion y pruebas

- **Integracion con otros componentes:**
  - `cache.py` (esquema y sesiones SQLite), `worker/` (cola idempotente de automatizaciones), `opencode_integrator.py` (sincronizacion de perfiles), `web/routes/` (endpoints CRUD/consulta de plantillas y estado de dependencias).
- **Pruebas verificadas (`MSDA-1`..`MSDA-4`):**
  - [`tests/test_msda.py`](../../tests/test_msda.py): **`10/10 OK`** (`3.449s`) cubriendo plantillas anti-SSTI y tipos, seed idempotente de los 8 bloques (`56` modelos, `4` manifiestos, `15` checksums, `4` paquetes pip, `8` perfiles CAM, `6` escenarios, `8` casos Ground Truth, `3` especialidades RAG base + alta dinamica, `11` lexicones clinicos + plantilla `informe_clinico_base`, politicas/flujo multi-agente, `10` fases UI + `ui_panel_fase` y reglas base), deteccion SHA-256, DAG, puente `PuenteIntegracionMSDA` (`Local Worker` + `opencode_integrator`) y endpoints HTTP `/api/msda/*`.
  - [`tests/test_web.py`](../../tests/test_web.py): **`30/30 OK`** (`93.529s`) verificando integracion sin regresiones en `web/server.py`.

---

## 9. Historial de cambios y evolucion

| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion inicial de `ADR-034` | Documentar dinamizacion de los 8 bloques estaticos y arquitectura del motor MSDA | Base arquitectonica para Bloque D del Roadmap |

---

## 10. Referencias y trazabilidad

- **Decisiones relacionadas (ADR):** [`ADR-030`](ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md), [`ADR-032`](ADR-032-service-integration-layer-autoridad-y-bca-s.md), [`ADR-033`](ADR-033-modo-servidor-inferencia-y-perfiles.md)
- **Modulos relacionados:** [`core_y_persistencia.md`](../MODULOS/core_y_persistencia.md), [`local_worker.md`](../MODULOS/local_worker.md), [`aprovisionamiento_y_modelos.md`](../MODULOS/aprovisionamiento_y_modelos.md)
- **Ideas relacionadas:** [`IDEA-096`](../IDEAS/IMPLEMENTADAS/IDEA-096-dinamizacion-bd-plantillas-y-motor-msda.md)
- **Roadmap:** [`ROADMAP.md`](../ROADMAP.md)
