# Registro de Decisiones de Arquitectura (`docs/DECISIONES/`)

> Cada ADR sigue la plantilla de 10 secciones [`FICHA_TECNICA.md`](../PLANTILLAS/FICHA_TECNICA.md).

| ID | Titulo | Estado | Documento |
| :--- | :--- | :--- | :--- |
| **ADR-001** | Arquitectura Base y Gestor de Inferencia Local (Fase 1) | Implementado | [`ADR-001`](ADR-001-arquitectura-base-fase-1.md) |
| **ADR-002** | Verificacion Empirica de Memoria GPU/GTT | Implementado | [`ADR-002`](ADR-002-verificacion-empirica-memoria-gpu.md) |
| **ADR-003** | Aprovisionamiento Offline, EU AI Act y Seguridad Postcuantica | Implementado | [`ADR-003`](ADR-003-aprovisionamiento-offline-gobernanza-postcuantica.md) |
| **ADR-004** | Arquitectura Multi-Rol, Aprovisionamiento Flexible y Comparador | Implementado | [`ADR-004`](ADR-004-arquitectura-multi-rol-aprovisionamiento-flexible.md) |
| **ADR-005** | Persistencia de Afinamiento Optimo y Herramientas Bunker | Implementado | [`ADR-005`](ADR-005-persistencia-afinamiento-optimo-y-herramientas-bunker.md) |
| **ADR-006** | Motor de Inferencia Local y Control de Procesos (Fase 2) | Implementado | [`ADR-006`](ADR-006-motor-inferencia-local-y-control-de-procesos.md) |
| **ADR-007** | Afinamiento Empirico y Benchmarking Reproducible | Implementado | [`ADR-007`](ADR-007-afinamiento-empirico-y-benchmarking-reproducible.md) |
| **ADR-008** | Adopcion de Capacidades Maya: GGUF, Cache y Telemetria | Implementado | [`ADR-008`](ADR-008-adopcion-capacidades-maya-inspeccion-gguf-cache-y-telemetria.md) |
| **ADR-009** | Arbol de Nodos AST, Compresion BPE y Comparativa de Modelos | Implementado | [`ADR-009`](ADR-009-arbol-nodos-ast-compresion-bpe-y-comparativa-modelos.md) |
| **ADR-010** | Optimizaciones de Motor, Proyectos y RAG de Repositorio | Implementado (ver ADR-011) | [`ADR-010`](ADR-010-optimizaciones-motor-proyectos-y-rag-repositorio.md) |
| **ADR-011** | Correcciones de Auditoria del RAG de Proyectos | Implementado | [`ADR-011`](ADR-011-correcciones-auditoria-rag-proyectos.md) |
| **ADR-012** | Persistencia Segregada, Grafo AST y Pipeline VLM/MCP | Implementado | [`ADR-012`](ADR-012-arquitectura-persistencia-grafo-ast-y-vlm.md) |
| **ADR-013** | Estudio de Arquitectura de Inferencia | Cerrado (ver ADR-014) | [`ADR-013`](ADR-013-estudio-arquitectura-inferencia.md) |
| **ADR-014** | Optimizacion del Motor de Inferencia (Niveles N0 y N1) | Implementado | [`ADR-014`](ADR-014-optimizacion-motor-inferencia-n0-n1.md) |
| **ADR-015** | Optimizacion Adaptativa de Contexto y Memoria | Implementado y Validado | [`ADR-015`](ADR-015-optimizacion-adaptativa-contexto-y-memoria.md) |
| **ADR-016** | Afinamiento Universal Empirico y Explicacion Sencilla | Implementado y Validado | [`ADR-016`](ADR-016-afinamiento-universal-empirico-y-explicacion-usuario.md) |
| **ADR-017** | Adopcion Selectiva de `llm.asm` y Coordinador CPU | Implementado (Partes A/B OK) | [`ADR-017`](ADR-017-adopcion-selectiva-llm-asm-y-coordinador-cpu.md) |
| **ADR-018** | Libro Web de 10 Fases, Mantenimiento GGUF y Tests Embeddings | Implementado y Verificado | [`ADR-018`](ADR-018-libro-10-fases-mantenimiento-gguf-y-tests-embeddings.md) |
| **ADR-019** | Migracion de `app/` a `src/` y Estandar de Estructura | Implementado | [`ADR-019`](ADR-019-migracion-app-a-src-y-estandar-de-estructura.md) |
| **ADR-020** | Integracion Automatizada de OpenCode (Obligatoria) | Implementado y Verificado | [`ADR-020`](ADR-020-integracion-automatizada-opencode.md) |
| **ADR-021** | Orquestador Multi-Agente sobre Git Worktree Aislado | Implementado y Verificado | [`ADR-021`](ADR-021-orquestador-multi-agente-worktree.md) |
| **ADR-022** | Alineacion de `binarios/`, `compilaciones/` y Migracion Automatica (`IDEA-010`) | Implementado y Verificado | [`ADR-022`](ADR-022-alineacion-binarios-y-compilaciones-estandar.md) |
| **ADR-023** | Sub-etapa A/B para `--ctx-shift`, `--lookup-cache` y `-md` (`IDEA-002`) | Implementado y Verificado | [`ADR-023`](ADR-023-subetapa-ab-flags-avanzados-tuning.md) |
| **ADR-024** | Cuantizacion Escalar `int8` en `IndiceVectorial` (`IDEA-004`) | Implementado y Verificado | [`ADR-024`](ADR-024-cuantizacion-int8-indice-vectorial.md) |
| **ADR-025** | Herramientas de Apoyo Clinico Offline para Psicologia y Psiquiatria | Implementado y Verificado | [`ADR-025`](ADR-025-herramientas-apoyo-clinico-psicologia-psiquiatria.md) |
| **ADR-026** | Paquetes RAG Curados por Especialidad con Control de Usuario | Implementado y Verificado | [`ADR-026`](ADR-026-rag-curados-por-especialidad.md) |
| **ADR-027** | Interaccion Controlada con el Sistema Operativo bajo Permiso Previo | Implementado y Verificado | [`ADR-027`](ADR-027-acciones-so-con-permiso-previo.md) |
| **ADR-028** | Evolucion del Grafo AST Local y Servidor MCP estilo CodeGraph (`IDEA-012`) | Implementado y Verificado | [`ADR-028`](ADR-028-evolucion-grafo-ast-y-mcp-codegraph.md) |
| **ADR-029** | Estandarizacion JSON Universal v2, Integracion Externa `ast-grep` y Arnes Programatico de Modelos | Implementado y Verificado | [`ADR-029`](ADR-029-json-estandar-universal-ast-externo-y-arnes-modelo.md) |
| **ADR-030** | Arquitectura del Subsistema de Calibracion Adaptativa de Modelos (CAM) | Implementado (Fases 1, 2 y 3) | [`ADR-030`](ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md) |
| **ADR-031** | Arquitectura de Evaluacion Integral, Matriz de Combinaciones, Ground-Truth y BCA | Implementado y Verificado | [`ADR-031`](ADR-031-evaluacion-integral-combinaciones-y-bca.md) |
| **ADR-032** | Service Integration Layer (SIL), Gestor de Autoridad y Benchmark `BCA-S` | Implementada Fase 1 | [`ADR-032`](ADR-032-service-integration-layer-autoridad-y-bca-s.md) |
| **ADR-033** | Modo Servidor de Inferencia Dedicado, Perfiles de Servicio y Modo Hibrido con Gates | Propuesto / Listo para implementar | [`ADR-033`](ADR-033-modo-servidor-inferencia-y-perfiles.md) |

[Volver al indice principal de documentacion](../README.md)
