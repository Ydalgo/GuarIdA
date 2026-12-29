# FICHA DE DOCUMENTACIÓN TÉCNICA — Las 6 Capacidades Propias de GuarIdA (`E6`)

## 1. Identificación del componente

- **Identificador:** MOD-CAPACIDADES-PROPIAS
- **Nombre:** Mapa de las 6 Capacidades Propias Objetivo de `GuarIdA`
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-29
- **Última modificación:** 2026-12-29
- **Estado:** Implementado / Documentado (cierre `E6`)
- **Ubicación en el proyecto:** `src/guarida_manager/`
- **Referencias:** [`docs/ROADMAP.md`](../ROADMAP.md) (sección 3.2), [`ADR-072`](../DECISIONES/ADR-072-estudio-grafo-ast-rag-hibrido-y-protocolos-mcp.md)

## 2. Problema y necesidad

En lugar de acumular decenas de *skills* genéricas o reglas duplicadas, `GuarIdA` consolida sus principios en **6 capacidades propias** verificables, desacopladas y compatibles con ejecución 100 % local y permisos controlados.

## 3. Catálogo de las 6 capacidades propias

| # | Capacidad | Ámbito y responsabilidad | Módulos reales verificados | Verificación / Estado |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **`orquestacion_multiagente`** | Asignación de tareas, cola persistente, dependencias, paralelismo y cancelación cooperativa. | `orquestador_agentes.py`, `worker/`, `web/routes/worker.py`, `mcp/server.py` | Operativo (`tests/test_cli_acciones.py`, `mcp/__main__.py`) |
| 2 | **`politicas_autoridad`** | Roles (`solo_lectura`, `operador`, `admin`), *deny-by-default*, Broker Zero-Trust y DLP *fail-closed*. | `security/authorization.py`, `security/authentication.py`, `security/security_core.py`, `security/lineas_rojas.py` | Verificado (`tests/security/`: `21/21 OK`) |
| 3 | **`evaluacion_modelos`** | Pruebas ciegas, constantes únicas de temperatura (`CAM` y `26 Especialidades`), afinidad `IA × Embedding` persistente. | `comun/metricas.py`, `tuning/bateria.py`, `evaluacion/especialidades.py`, `evaluacion/integration/embedding_matrix.py` | Verificado (`GET/POST /api/evaluation/b2-matrix`) |
| 4 | **`rag_hibrido`** | Grafo AST SQLite (`proyecto_grafo.db`), BM25Okapi + vectorial + RRF y notación posicional `HYB2[P1>P2]` / `HYB3[P1>P2>P3]`. | `indice_hibrido.py`, `arbol_nodos.py`, `proyectos.py`, `rag_especialidades.py` | Documentado en `ADR-072` |
| 5 | **`optimizacion_inferencia`** | Detección de hardware, barrido `llama-server` tolerante a fallos, caché KV/slots y selección de modelos por memoria. | `hardware.py`, `tuning/buscador.py`, `engine/server.py`, `downloader/catalog_pipeline.py` | Verificado (`test_mejoras_afinamiento_catalogo.py`: `3/3 OK`) |
| 6 | **`seguridad_agentes`** | Aislamiento de navegador (`BrowserGuard`), prefiltro anti-inyección, SBOM CycloneDX y túnel con código one-time. | `security/browser_guard.py`, `security/prefiltro_inyeccion.py`, `security/supply_chain.py`, `web/tunnel.py` | Verificado (`tests/security/`: `21/21 OK`) |

## 4. Alternativas consideradas y decisiones

- **Alternativa descartada:** crear una colección masiva de prompts/skills monolíticas sin contrato de prueba ni separación de autoridad.
- **Decisión:** cada capacidad reside en módulos Python comprobables sobre `.\runtime\python\python.exe` con pruebas deterministas offline y trazabilidad en `docs/`.

## 5. Flujo de interoperabilidad en el ecosistema

```mermaid
flowchart LR
    N["NORMA\n(preflight / entrega)"] --> G["GuarIdA\n(6 capacidades propias)"]
    G --> M["GTM\n(Git/GitHub autenticado)"]
    G --> T["GT\n(lectura / ahorro de contexto)"]
    G --> A["AntiFugas\n(detección / contención)"]
```

## 6. Riesgos y mitigaciones

- **Riesgo:** acoplar módulos nuevos a herramientas externas opcionales.
- **Mitigación:** degradación limpia y 100 % offline cuando `numpy`, `rank_bm25` o utilidades externas no estén disponibles.

## 7. Métricas de mantenibilidad (`E5` — 2026-12-29)

- **Archivos Python en `src/guarida_manager/`:** `206`
- **Líneas totales:** `66,750`
- **`except:` desnudos (`bare except`):** **`0`**
- **Mayores módulos (candidatos futuros a descomposición incremental):** `web/server.py` (`3,646` L), `cache.py` (`2,523` L), `downloader/models.py` (`2,413` L), `proyectos.py` (`2,374` L), `web/servicios/calibracion.py` (`1,829` L).

## 8. Tecnología y dependencias

- Biblioteca estándar de Python sobre `.\runtime\python\python.exe` (Windows) y SQLite segregado.

## 9. Pruebas y evidencias

- `herramientas/verificar_todo.py --skip-tests`: `8/8 OK` (`11.22s`).
- `herramientas/e2e_playwright_cli.py --json`: `ok: true` (`11/11` pasos, `0` errores/advertencias consola).
- `tests/security/`: `21/21 OK` (`7.342s`).
- `tests/test_mejoras_afinamiento_catalogo.py`: `3/3 OK` (`0.663s`).

## 10. Historial de cambios

| Versión | Fecha | Cambio | Autor |
| :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-29 | Creación de la ficha de las 6 capacidades propias (`E6`) y métricas `E5` | Equipo GuarIdA |
