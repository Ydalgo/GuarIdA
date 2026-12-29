# Modulos del Sistema (`docs/MODULOS/`)

> Cada modulo de `src/guarida_manager/` esta documentado con la ficha oficial de 10 secciones [`FICHA_TECNICA.md`](../PLANTILLAS/FICHA_TECNICA.md).

| Modulo | Responsabilidad Principal | Codigo Fuente | Ficha |
| :--- | :--- | :--- | :--- |
| **Core y Persistencia** | SQLite segregado (`config.db`, `sesiones_chat.db`, `proyecto_grafo.db`) | `cache.py`, `downloader/core.py` | [`core_y_persistencia.md`](core_y_persistencia.md) |
| **Deteccion de Hardware** | CPU, RAM, ISA y sonda empirica VRAM/GTT | `hardware.py`, `memory_probe.py` | [`deteccion_hardware.md`](deteccion_hardware.md) |
| **Aprovisionamiento y Modelos** | Catalogo GGUF, descargas seguras y limpieza al arranque | `downloader/models.py`, `binaries.py` | [`aprovisionamiento_y_modelos.md`](aprovisionamiento_y_modelos.md) |
| **Motor de Inferencia** | Subproceso `llama-server b12823` y cliente HTTP offline | `engine/server.py`, `client.py`, `base.py` | [`motor_inferencia_llama.md`](motor_inferencia_llama.md) |
| **Cache KV y Slots** | Preservacion de prefijos por zonas y `/slots` | `engine/client.py`, `contexto_adaptativo.py` | [`cache_kv_y_slots.md`](cache_kv_y_slots.md) |
| **Motor de Afinamiento** | Exploracion por etapas, bateria de estres, scoring y embeddings | `tuning/*.py`, `comparator.py` | [`motor_afinamiento_y_tuning.md`](motor_afinamiento_y_tuning.md) |
| **Contexto Adaptativo y Memoria** | Presupuesto RAG, cola `P0-P4` y `DestiladorMemoriaL1` | `contexto_adaptativo.py`, `destilador_memoria.py` | [`contexto_adaptativo_y_memoria.md`](contexto_adaptativo_y_memoria.md) |
| **Proyectos, RAG y Grafo AST** | AST, BPE, BM25 + coseno, VLM y servidor MCP `stdio` | `proyectos.py`, `arbol_nodos.py`, `mcp/server.py` | [`proyectos_rag_y_grafo_ast.md`](proyectos_rag_y_grafo_ast.md) |
| **Roles y Seguridad Bunker** | Roles especializados, cifrado PQC-ready y sanitizacion RGPD | `roles.py`, `security/sanitizer.py` | [`roles_y_seguridad_bunker.md`](roles_y_seguridad_bunker.md) |
| **Telemetria y Observabilidad** | Logs JSONL rotativos, DXGI/PDH y consola categorizada | `telemetry.py`, `logger.py` | [`telemetria_y_observabilidad.md`](telemetria_y_observabilidad.md) |
| **Interfaz Web y Tuneles** | Libro web SPA de 10 fases, CLI y acceso remoto por tunel | `web/server.py`, `static/`, `menu.py` | [`interfaz_web_y_tuneles.md`](interfaz_web_y_tuneles.md) |
| **Apoyo Clinico Offline** | Analisis psicolinguistico, seguimiento longitudinal, diferencial y plan conductual | `apoyo_clinico.py`, `mcp/server.py`, `web/server.py` | [`apoyo_clinico.md`](apoyo_clinico.md) |
| **RAG Curados por Especialidad** | Packs RAG con curacion cientifica/vigencia y control de usuario | `rag_especialidades.py`, `mcp/server.py`, `web/server.py` | [`rag_especialidades.md`](rag_especialidades.md) |
| **Arnes de Modelos y JSON Estandar** | Reparacion JSON v2, `ast-grep` externo, poda por frases, calculadora y verificador | `arnes_modelo.py`, `json_estandar.py`, `downloader/tools.py` | [`arnes_modelo_y_json_estandar.md`](arnes_modelo_y_json_estandar.md) |
| **GuarIdA Local Worker (Etapa 1)** | Cola persistente SQLite, selector selectivo de pruebas, ejecutor determinista y adaptadores Web/MCP/CLI | `worker/*.py`, `web/routes/worker.py`, `mcp/server.py`, `cli.py` | [`local_worker.md`](local_worker.md) |
| **Motor MSDA (`MSDA-1`)** | Nucleo dinamico SQLite + Plantillas anti-SSTI, DAG de dependencias y sincronizacion/automatizacion | `msda/*.py` | [`msda.md`](msda.md) |
| **Especialidades y Metricas (`IDEA-101`)** | 16 baterias deterministas, triple metrica (`score`, `fiabilidad`, `eficiencia`), historico SQLite y recomendaciones de rol | `evaluacion/especialidades.py`, `web/routes/integrations.py` | [`especialidades_metricas.md`](especialidades_metricas.md) |
| **Las 6 Capacidades Propias (`E6`)** | Mapa de orquestacion, autoridad, evaluacion, RAG hibrido, inferencia y seguridad de agentes | `src/guarida_manager/` | [`capacidades_propias_guarida.md`](capacidades_propias_guarida.md) |

[Volver al indice principal de documentacion](../README.md)
