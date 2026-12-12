# GuarIdA Local Worker — Documentacion Tecnica y Contraste Arquitectonico

> **Estado:** Diseno tecnico contrastado contra el codigo real de GuarIdA (pre-implementacion)
> **Fecha:** 2026-12-10
> **Objetivo:** Definir la arquitectura definitiva del subsistema **GuarIdA Local Worker** reutilizando los cimientos ya implementados en `src/guarida_manager/` y evitando duplicidades.

---

## Documentos del Paquete

| Documento | Proposito | Acceso |
| :--- | :--- | :--- |
| **Arquitectura Definitiva** | Vision general, principios, matriz *Reutilizar / Ampliar / Desarrollar / Descartar* y encaje en `src/guarida_manager/` | [`LOCAL_WORKER_ARCHITECTURE.md`](LOCAL_WORKER_ARCHITECTURE.md) |
| **Componentes e Interfaces** | Responsabilidades por subsistema, contratos internos, endpoints HTTP, herramientas MCP y CLI | [`LOCAL_WORKER_COMPONENTS.md`](LOCAL_WORKER_COMPONENTS.md) |
| **Seguridad y Autoridad** | Autoridad delegada sobre `GestorCentralizadoAutoridad`, dominios de ejecucion, sandbox y modelo de amenazas | [`LOCAL_WORKER_SECURITY.md`](LOCAL_WORKER_SECURITY.md) |
| **Roadmap y Pruebas** | Fases incrementales (`Etapa 1..5`), criterios de aceptacion y pruebas por categorias (NORMA / `BCA` / `unittest`) | [`LOCAL_WORKER_ROADMAP.md`](LOCAL_WORKER_ROADMAP.md) |
| **Research Worker** | Subsistema de adquisicion, integridad, trazabilidad (`SOURCE-NNNNN`), contradicciones, `Research Contract` y API | [`RESEARCH_WORKER_ARCHITECTURE.md`](RESEARCH_WORKER_ARCHITECTURE.md) |

---

## Resumen Ejecutivo del Contraste

La propuesta original de **GuarIdA Local Worker** encaja de forma natural con la evolucion de GuarIdA, pero el analisis del repositorio real demuestra que **gran parte de la infraestructura base ya existe y esta auditada**:

- **No se crea un segundo orquestador ni un segundo sandbox:** se reutilizan [`orquestador_agentes.py`](../../src/guarida_manager/orquestador_agentes.py) (`GrafoPlanDAG`), [`coordinador_cpu.py`](../../src/guarida_manager/coordinador_cpu.py), [`execution/sandbox.py`](../../src/guarida_manager/execution/sandbox.py) y [`execution/process_manager.py`](../../src/guarida_manager/execution/process_manager.py).
- **No se crea un segundo motor de autoridad ni otro servidor HTTP paralelo:** se amplia [`servicios/autoridad.py`](../../src/guarida_manager/servicios/autoridad.py) (`GestorCentralizadoAutoridad`), [`security/`](../../src/guarida_manager/security/authorization.py) y [`web/server.py`](../../src/guarida_manager/web/server.py) junto a [`mcp/server.py`](../../src/guarida_manager/mcp/server.py) y [`cli.py`](../../src/guarida_manager/cli.py).
- **Lo verdaderamente nuevo a desarrollar** se concentra en: (1) el **Gestor de Capacidades** con ciclo de vida verificable, (2) la **Cola Persistente Dual (reactiva/proactiva)** conectada a eventos, (3) la **Cache de Ejecuciones Deterministas**, y (4) el **Evaluador Separado** con metricas de *economia de inteligencia*.

[Volver al indice principal de documentacion](../README.md)
