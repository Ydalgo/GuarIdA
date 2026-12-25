# IDEA-102 — Plan Maestro de Unificacion Arquitectonica, Constantes Centralizadas y Bateria de Verificacion Automatica

> **Estado:** `PLANIFICADAS`
> **Area:** Arquitectura / Calidad / CSS / JS / Python / Pruebas
> **Fecha:** 2026-12-25
> **Base verificada:** `main` (`6eb5d0a`)

---

## 1. Que es y que problema resuelve

Tras completar las **Tandas 11–44** de separacion estructural (`styles.css`: `4,050 -> 1,111`, `app.js`: `7,213 -> 3,534`, `server.py`: `8,055 -> 5,001`, y **149** `except Exception: pass` silenciosos eliminados fuera de `logger.py`), el repositorio esta **dividido**, pero todavia **no esta unificado**.

La auditoria exhaustiva del `2026-12-25` confirma **cuatro fuentes reales de deuda y riesgo de desincronizacion**:

| Capa | Evidencia real medida en el repo | Impacto |
| :--- | :--- | :--- |
| **Constantes y literales (Python/JS)** | Puerto `8083` (`27x`), puerto `8080` (`15x`), `timeout=<n>` (`79x`), URLs hardcoded (`174x`), preferencias `obtener_preferencia`/`guardar_preferencia` (`19x`/`26x`) | Cambiar un valor obliga a editar varios archivos; alto riesgo de divergencia entre backend y UI |
| **CSS (`4,542` lineas en 13 archivos)** | **126** colores hex unicos (`245` usos), **162** `rgba()` unicos (`234` usos), **20** valores distintos de `border-radius` (mezcla de `var(--radius-*)` y literales `5/6/8/10/12px`) | Inconsistencia visual entre modo claro/oscuro y mantenimiento costoso |
| **JS (`app.js` `3,534` lín. + 19 modulos)** | Solo en `app.js`: `126` `addEventListener(`, `90` `api(`, `50` `.disabled =`, `124` `showToast(` | Mucho boilerplate repetido (`try/catch/toast/disabled`), dificil de leer y ampliar |
| **Python (`src/guarida_manager/`)** | `web/server.py` (`5,001` lín.), `cache.py` (`2,519`), `downloader/models.py` (`2,412`), `proyectos.py` (`2,373`), `tuning/buscador.py` (`1,688`), `tuning/bateria.py` (`1,649`); SQL directo `configuraciones_optimas` (`31x`) y `bench_sesiones` (`16x`) | Logica de acceso a datos repetida y controladores demasiado extensos |

A esto se suma una necesidad prioritaria: aunque existen **66 archivos `tests/test_*.py`**, **no hay un unico comando/script verificador** que valide de golpe Python + JS + CSS + HTML + contratos HTTP + smoke tests sin obligar al usuario a arrancar manualmente GuarIdA tras cada cambio.

---

## 2. Por que existe esta propuesta (Valor esperado)

1. **Un solo punto de verdad (estilo configuracion declarativa de Docker):**
   - Constantes tecnicas versionadas en `src/guarida_manager/comun/constantes.py`.
   - Overrides locales no sensibles y sin secretos en `.env.example` (versionado) + `.env` (ignorado en Git).
   - Espejo automatico en frontend via endpoint `/api/config/constantes` o `js/lib/config_ui.js`.
   - Tokens visuales unificados en `css/tokens.css`.
2. **Reduccion real por unificacion (no solo cortar archivos):**
   - `styles.css`: `1,111 -> ~500-700` lín. (y eliminacion de literales duplicados en los 11 modulos `css/`).
   - `app.js`: `3,534 -> ~1,500-1,800` lín. (refactor declarativo de `wireActions()` y helpers async).
   - `web/server.py`: `5,001 -> ~3,200-3,600` lín. (repositorios SQL y extraccion de lotes restantes).
3. **Bateria prioritaria de verificacion automatica (`U0`):**
   - Un comando unico (`herramientas/verificar_todo.py`) que sustituye la comprobacion manual rutinaria antes de cada push a GitHub, reservando la prueba humana en vivo para el cierre de hitos.

---

## 3. Alternativas evaluadas

| Alternativa | Ventaja | Desventaja | Decision |
| :--- | :--- | :--- | :--- |
| **A. Solo un archivo `.env` global** | Muy familiar para usuarios de Docker | Mezcla constantes de arquitectura con overrides locales y aumenta el riesgo de subir secretos en `.env` | **Descartada** como unico mecanismo |
| **B. Refactorizar todo en un solo mega-commit** | Menos commits | Riesgo altisimo de regresiones dificiles de aislar | **Descartada** |
| **C. Fases incrementales `U0 -> U5` con verificador automatico primero** | Cada fase es reversible, verificada por scripts y subida a GitHub en verde | Requiere disciplina de fases y actualizar `ROADMAP.md` en cada hito | **Elegida** |

---

## 4. Diseno por fases (Roadmap de ejecucion)

```mermaid
flowchart LR
    U0["U0: Verificador Unico\nherramientas/verificar_todo.py"] --> U1["U1: Constantes Centralizadas\ncomun/constantes.py + .env.example\n+ espejo JS"]
    U1 --> U2["U2: Unificacion CSS\ntokens.css + limpieza\nstyles.css y css/*.css"]
    U2 --> U3["U3: Refactor JS\nbindAsyncAction + wireActions\napp.js -> ~1,600 lín."]
    U3 --> U4["U4: Unificacion Python\nRepositorios SQL + lotes\nserver.py -> ~3,400 lín."]
    U4 --> U5["U5: Regresion Total\ny Prueba Humana Final"]
```

### Fase U0 — Bateria Unificada de Verificacion Automatica (**PRIORIDAD 1**)
- **Objetivo:** Crear `herramientas/verificar_todo.py` (con salida JSON opcional y codigos de salida `0`/`1`) ejecutable con `.\runtime\python\python.exe herramientas\verificar_todo.py`:
  1. **Sintaxis Python:** `py_compile` sobre todo `src/guarida_manager/` y `herramientas/`.
  2. **Sintaxis JS:** `node --check` sobre `app.js`, `analytics.js`, `facil.js` y todo `js/**/*.js`.
  3. **Integridad CSS/HTML:** balance exacto de llaves `{}` en los 13 `.css`, verificacion de que todos los `<link href="/css/...">` y `<script src="/js/...">` de `index.html` y `facil.html` existen en disco, y deteccion de IDs HTML duplicados.
  4. **Calidad estatica rapida:** comprobar que no reaparecen `except Exception: pass` silenciosos fuera de `logger.py` ni archivos prohibidos (`.db`, `.log`, `.env`) rastreados por Git.
  5. **Smoke test HTTP real en memoria/loopback:** levantar el servidor en puerto efimero (`0`), validar `/api/status`, `/api/models`, `/api/tools`, `/api/calibration/progress`, `/api/downloads/progress`, `/api/metrics/specialties/catalog` y cerrarlo limpiamente.
  6. **Suite de tests automatizados:** ejecutar los **66** archivos `tests/test_*.py` (en modo rapido por bloques o completo con `--full`) y reportar tiempos/fallos exactos.
  7. **Integracion en CI:** invocar el script desde `.github/workflows/ci.yml`.
- **Criterio de cierre:** `verificar_todo.py --full` pasa al 100% en verde sobre `main` antes de iniciar `U1`.

### Fase U1 — Fuente Unica de Constantes y Variables (estilo Docker seguro)
- **Objetivo:** Centralizar valores repetidos en:
  1. `src/guarida_manager/comun/constantes.py` (versionado):
     - Puertos (`PUERTO_WEB_DEFECTO = 8080`, `PUERTO_LLAMA_DEFECTO = 8083`).
     - Limites termicos (`TEMP_CRITICA_C = 82.0`, `TEMP_REANUDACION_C = 68.0`).
     - Timeouts por categoria (`TIMEOUT_HTTP_CORTO_S`, `TIMEOUT_HTTP_INFERENCIA_S`, `TIMEOUT_SUBPROCESO_S`, etc. — sustituye progresivamente los `79` literales `timeout=`).
     - Claves canonicas de preferencias SQLite (sustituye strings sueltos en `obtener_preferencia` / `guardar_preferencia`).
     - Umbrales de evaluacion, niveles (`QUICK`, `STANDARD`, `DEEP`) y URLs oficiales permitidas (con auditoria de los `174` literales URL).
  2. `.env.example` (versionado) + soporte opcional de lectura de overrides desde `.env` (ignorado en `.gitignore`) sin guardar nunca tokens/claves en el repositorio.
  3. Endpoint `GET /api/config/constantes` y/o `src/guarida_manager/web/static/js/lib/config_ui.js` para compartir puertos, intervalos de polling, niveles y umbrales de velocidad con el frontend.
- **Criterio de cierre:** cero puertos magicos (`8080`/`8083`) y cero umbrales duplicados entre backend y frontend fuera de `comun/constantes.py`; `verificar_todo.py` en verde.

### Fase U2 — Unificacion Visual y de Tokens CSS
- **Objetivo:** Reducir los **126 hex unicos**, **162 `rgba()` unicos** y **20 `border-radius`** hacia un sistema coherente en `css/tokens.css`:
  1. Definir paleta semantica (`--color-accent`, `--color-ok`, `--color-warn`, `--color-err`, `--color-info`, variantes `-bg`/`-border`), escala de radios (`--radius-xs/sm/md/lg/pill`), sombras y espaciados.
  2. Sustituir colores y radios duplicados en `styles.css` y los 11 modulos `css/`.
  3. Unificar reglas repetidas de botones, badges, tarjetas y overrides `[data-theme="dark"]` / `[data-theme="light"]`.
  4. Objetivo cuantitativo: bajar `styles.css` de `1,111` hacia **`~500-700` lín.** y reducir en >50% los colores hex/`rgba` sueltos fuera de `tokens.css`.
- **Criterio de cierre:** `verificar_todo.py` en verde + auditoria automatizada de tokens (sin hex duplicados fuera de `tokens.css`).

### Fase U3 — Refactorizacion Declarativa de JavaScript
- **Objetivo:** Reducir `app.js` de `3,534` hacia **`~1,500-1,800` lín.** mediante abstraccion real:
  1. Anadir helpers en `js/lib/api_ui.js`: `bindAsyncAction(elOrId, asyncFn, opts)` (gestiona `disabled`, `try/catch`, `showToast`, refresco opcional) y `renderEmptyState(...)` / `renderBadge(...)`.
  2. Refactorizar `wireActions()` (`126` `addEventListener` y `50` `.disabled =` en `app.js`) a un mapa declarativo de acciones.
  3. Unificar los `90` usos de `api(` con manejo de errores consistente y extraer cualquier plantilla HTML repetida a `js/lib/`.
  4. Revisar `analytics.js` (`1,107` lín.) y `js/afinamiento.js` (`1,068` lín.) solo para eliminar duplicidades reales con `js/lib/`.
- **Criterio de cierre:** `verificar_todo.py` en verde + smoke tests Node para cada helper/modulo tocado.

### Fase U4 — Unificacion de Repositorios SQL y Servicios Python
- **Objetivo:** Bajar `web/server.py` de `5,001` hacia **`~3,200-3,600` lín.** y deduplicar SQL:
  1. Crear `src/guarida_manager/comun/repositorio_sql.py` (o submodulos en `cache/` / `web/servicios/`) para encapsular las consultas repetidas sobre `configuraciones_optimas` (`31x`), `bench_sesiones` (`16x`) y `modelos`.
  2. Mover `calibrar_precision_lote()`, `calibrar_embeddings_lote()`, `obtener_analitica_laboratorio()` y `afinar_modelos()` a `web/servicios/`.
  3. Revisar los 5 archivos Python grandes restantes (`cache.py` 2,519, `downloader/models.py` 2,412, `proyectos.py` 2,373, `tuning/buscador.py` 1,688, `tuning/bateria.py` 1,649) solo donde haya duplicacion clara.
- **Criterio de cierre:** `verificar_todo.py --full` en verde.

### Fase U5 — Regresion Completa, Auditoria de Enlaces y Validacion Humana
- **Objetivo:** Cierre integral:
  1. Ejecutar `verificar_todo.py --full` + auditoria `git status` (cero archivos locales/secretos).
  2. Verificar que el 100% de los enlaces relativos de `docs/` resuelven.
  3. Publicar informe final de metricas (antes vs despues) en `docs/PRUEBAS/estrategia_pruebas.md` y `docs/HISTORIAL/CHANGELOG.md`.
  4. Lista de comprobacion breve para la **verificacion humana en vivo** (Fase 1 Hardware/Descargas, Fase 2 Afinamiento + Auto 4-en-1, Fase 4 Chat + RAG, Modo Claro/Oscuro, Auto-actualizador).

---

## 5. Beneficios y riesgos principales

- **Beneficios:** fuente unica de configuracion y estilo, reduccion real de codigo duplicado (no solo repartido), deteccion automatica de fallos tras cada edit, menor coste de tokens y contexto en sesiones futuras.
- **Riesgos:**
  1. *Regresiones visuales en CSS* al sustituir colores/radios -> mitigado haciendo un diff acotado en `U2` y validando visualmente en `U5`.
  2. *Orden de carga o TDZ en JS* al refactorizar `wireActions()` -> mitigado con smoke tests Node y `verificar_todo.py` tras cada lote.
  3. *Sobredisenar `.env`* con secretos -> mitigado manteniendo `.env` estrictamente ignorado en Git y usando `comun/constantes.py` para constantes tecnicas.

---

## 6. Impacto en el proyecto y dependencias

- **No requiere dependencias externas nuevas** (solo Python estandar embebido en `runtime/python/` y `node` si esta disponible en el entorno para `node --check`).
- Se alinea 100% con [`AGENTS.md`](../../../AGENTS.md), `estandar-documentacion` y `estandar-proyectos`.
- **No rompe compatibilidad** con las bases de datos locales existentes en `datos/`.

---

## 7. Criterio de exito medible

| Metrica | Base (`6eb5d0a`) | Objetivo final (`U5`) |
| :--- | ---: | ---: |
| Script verificador unico (`herramientas/verificar_todo.py`) | No existe | **Operativo y en verde** |
| Literales de puerto (`8080`/`8083`) fuera de `constantes.py` | `42` (`15` + `27`) | **`0` (o solo docs/tests)** |
| Colores hex unicos fuera de `css/tokens.css` | `126` | **`< 40` (-68%)** |
| `styles.css` | `1,111` lín. | **`~500-700` lín.** |
| `app.js` | `3,534` lín. | **`~1,500-1,800` lín.** |
| `web/server.py` | `5,001` lín. | **`~3,200-3,600` lín.** |
| `except Exception: pass` silenciosos fuera de `logger.py` | `0` | **`0`** |
| Suite `tests/test_*.py` (66 archivos) | Pasar manualmente | **Integrada en `verificar_todo.py --full`** |

[Volver al indice de Ideas](../README.md) · [Ver Roadmap](../../ROADMAP.md)
