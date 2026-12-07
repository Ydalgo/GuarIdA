# Roadmap Vivo de GuarIdA (Mapa de Ruta y Estado Actual)

> **Documento de apoyo operativo** para no perder el hilo entre sesiones ni tener que revisar toda la carpeta `docs/`. Resume donde estamos, que esta terminado, que toca hacer ahora y enlaza directamente con cada ficha tecnica e idea.

---

## 1. Foto Rapida: Donde Estamos Hoy (2026-12-03)

- **Rama activa:** `main` (unica rama activa; historial previo consolidado)
- **Estructura del codigo:** Migrada a `src/` ([`ADR-019`](DECISIONES/ADR-019-migracion-app-a-src-y-estandar-de-estructura.md)) y alineada con `binarios/` y `compilaciones/` ([`ADR-022`](DECISIONES/ADR-022-alineacion-binarios-y-compilaciones-estandar.md)) bajo gobernanza [`AGENTS.md`](../AGENTS.md).
- **Motor por defecto:** `llama-server b12823` (Vulkan / CPU) con Base Universal + validacion empirica por hardware ([`ADR-014`](DECISIONES/ADR-014-optimizacion-motor-inferencia-n0-n1.md), [`ADR-016`](DECISIONES/ADR-016-afinamiento-universal-empirico-y-explicacion-usuario.md), [`ADR-023`](DECISIONES/ADR-023-subetapa-ab-flags-avanzados-tuning.md)).
- **Interfaz Web (Libro de 10 Fases):** Fases 1 a 10 implementadas y pulidas, incluyendo mantenimiento GGUF al arranque, tests automaticos de embeddings en Fase 4 ([`ADR-018`](DECISIONES/ADR-018-libro-10-fases-mantenimiento-gguf-y-tests-embeddings.md)), OpenCode, Coordinador CPU y Orquestador Multi-Agente en Fase 9 ([`ADR-020`](DECISIONES/ADR-020-integracion-automatizada-opencode.md), [`ADR-021`](DECISIONES/ADR-021-orquestador-multi-agente-worktree.md)).
- **Estado de pruebas:** Suite global verificada al 100 % (**`240/240 OK`** en `123.374s` en [`estrategia_pruebas.md`](PRUEBAS/estrategia_pruebas.md)).

```mermaid
flowchart LR
    DONE["COMPLETADO EN MAIN\n- Fases 1-10 Web + OpenCode\n- CPU Coordinador + Multi-Agente\n- Binarios/Compilaciones + A/B + int8"]
    NEXT1["PENDIENTE 1\nPrueba en vivo real\nllama-server b12823"]
    NEXT2["PENDIENTE 2\nIDEA-003 (GPU dedicada)\nbench_perfiles_cd_gpu.py"]
    REL["RELEASE\nPaquete v0.2.0\nen compilaciones/"]

    DONE --> NEXT1 --> NEXT2 --> REL
```

---

## 2. Que Nos Toca Hacer Ahora (Orden Recomendado)

| Prioridad | Bloque | Que hay que hacer | Referencias |
| :---: | :--- | :--- | :--- |
| **1** | **Validacion en vivo (Manual)** | Probar en la web real con `llama-server b12823`: descarga y mantenimiento GGUF (Fases 1-3), tests de embeddings (Fase 4), descartes/tunel/AST (Fases 6-10) y probar `Sincronizar OpenCode` con tu instalacion local de `opencode`. | [`ADR-018`](DECISIONES/ADR-018-libro-10-fases-mantenimiento-gguf-y-tests-embeddings.md) · [`ADR-020`](DECISIONES/ADR-020-integracion-automatizada-opencode.md) · [`estrategia_pruebas.md`](PRUEBAS/estrategia_pruebas.md) |
| **2A** | **Optimizacion CPU pura en `llama-server`** | **Completado (2026-12-03):** `poll=50`, `threads=nucleos_fisicos` y `--mlock` con holgura `>= modelo + 4 GB` cuando `n_gpu_layers == 0` (`test_engine.py` `30/30 OK`). | [`ADR-017`](DECISIONES/ADR-017-adopcion-selectiva-llm-asm-y-coordinador-cpu.md) · [`motor_inferencia_llama.md`](MODULOS/motor_inferencia_llama.md) |
| **2B** | **Coordinador ultraligero en CPU (Fase 9)** | **Completado (2026-12-03):** `CoordinadorCPU` (`coordinador_cpu.py`) + `BackendLlmAsm` (`llm_asm_client.py` con fallback transparente), enrutamiento `MensajeInterModelo`, endpoints `/api/coordinador/*` y tarjeta en Fase 9 (`test_coordinador_cpu.py` `3/3 OK`). | [`ADR-017`](DECISIONES/ADR-017-adopcion-selectiva-llm-asm-y-coordinador-cpu.md) · [`IDEA-001`](IDEAS/IMPLEMENTADAS/IDEA-001-coordinador-cpu-y-backend-llm-asm.md) |
| **3** | **Orquestador Multi-Agente (Fase 9)** | **Completado (2026-12-03):** `OrquestadorMultiAgente` + `GestorWorktreeAislado` (`orquestador_agentes.py`), endpoints `/api/agents/*` y panel en Fase 9 (`test_orquestador_agentes.py` `3/3 OK`). | [`ADR-021`](DECISIONES/ADR-021-orquestador-multi-agente-worktree.md) · [`IDEA-005`](IDEAS/IMPLEMENTADAS/IDEA-005-orquestador-multi-agente-fase9.md) · [`VISION_FUTURA`](VISION_FUTURA/README.md) |

---

## 3. Backlog Secundario y Mejoras Opcionales

| ID | Estado | Objetivo | Cuando abordarlo |
| :--- | :--- | :--- | :--- |
| [`IDEA-010`](IDEAS/IMPLEMENTADAS/IDEA-010-alinear-binarios-y-estructura-con-estandar.md) | `IMPLEMENTADAS` | Mover ejecutables de `datos/bin/` a `binarios/` y empaquetados a `compilaciones/` | **Completado (2026-12-03):** [`ADR-022`](DECISIONES/ADR-022-alineacion-binarios-y-compilaciones-estandar.md) con migracion automatica al arranque |
| [`IDEA-002`](IDEAS/IMPLEMENTADAS/IDEA-002-ab-testing-flags-llama-bench.md) | `IMPLEMENTADAS` | Sub-etapa A/B para `--lookup-cache`, `-md` y `--ctx-shift` | **Completado (2026-12-03):** [`ADR-023`](DECISIONES/ADR-023-subetapa-ab-flags-avanzados-tuning.md) en perfil `exhaustivo` |
| [`IDEA-003`](IDEAS/PLANIFICADAS/IDEA-003-medicion-perfiles-cd-gpu-dedicada.md) | `PLANIFICADAS` | Mediciones de inferencia en GPU dedicada NVIDIA/AMD (Perfiles C y D) | Runner [`bench_perfiles_cd_gpu.py`](../herramientas/bench_perfiles_cd_gpu.py) y [`07_protocolo_perfiles_cd_gpu.md`](estudio_inferencia/07_protocolo_perfiles_cd_gpu.md) listos; solo falta ejecutar en GPU dedicada |
| [`IDEA-004`](IDEAS/IMPLEMENTADAS/IDEA-004-indice-vectorial-hnsw-y-cuantizacion-vectores.md) | `IMPLEMENTADAS` | Escalar `IndiceVectorial` con cuantizacion `int8` | **Completado (2026-12-03):** [`ADR-024`](DECISIONES/ADR-024-cuantizacion-int8-indice-vectorial.md) (`int8` + `GIVQ1` `mmap`) |

---

## 4. Vision de Plataforma Independiente del Modelo (5 Niveles y Top-10)

Para evolucionar GuarIdA sin convertirlo en un monolito ni saturar el contexto de modelos locales pequenos, las nuevas ideas (`IDEA-012` a `IDEA-050`) se organizan en **5 niveles**:

1. **Nivel 1 — Nucleo de GuarIdA:** Coordinacion, memoria multicapa, planificacion DAG, enrutamiento de modelos y presupuestos.
2. **Nivel 2 — Sistema de Habilidades:** Hub MCP, descubrimiento bajo demanda, triggers y compatibilidad entre modelos.
3. **Nivel 3A y 3B — Capacidades Universales y Especialidades:** Herramientas base (archivos, terminal, web, Git, BD) y packs opcionales por disciplina.
4. **Nivel 4 — Ejecucion y Aislamiento:** Sandbox, motor de permisos y aprobacion humana (*Human-in-the-Loop*).
5. **Nivel 5 — Evaluacion y Evolucion:** Observabilidad, tests automaticos desde errores, recuperacion y mejora continua aislada.

**Top-10 de prioridades para las proximas implementaciones:**

1. [`IDEA-020`](IDEAS/PENDIENTES/IDEA-020-planificacion-autonoma-y-ejecucion-verificable.md) — Planificacion DAG y ejecucion verificable
2. [`IDEA-043`](IDEAS/PENDIENTES/IDEA-043-gestion-permisos-autorizaciones-y-aprobacion-humana.md) — Permisos y aprobacion humana
3. [`IDEA-021`](IDEAS/PENDIENTES/IDEA-021-observabilidad-auditoria-y-trazabilidad-agentes.md) — Observabilidad y trazabilidad
4. [`IDEA-019`](IDEAS/PENDIENTES/IDEA-019-memoria-persistente-y-conocimiento-personal.md) — Memoria persistente multicapa
5. [`IDEA-045`](IDEAS/PENDIENTES/IDEA-045-seleccion-dinamica-modelos-dificultad-y-coste.md) — Enrutamiento inteligente de modelos
6. [`IDEA-046`](IDEAS/PENDIENTES/IDEA-046-gestion-errores-reintentos-y-recuperacion-autonoma.md) — Recuperacion autonoma de errores
7. [`IDEA-014`](IDEAS/PENDIENTES/IDEA-014-pack-habilidades-agente-mcp-open-source.md) — Pack base de habilidades MCP
8. [`IDEA-033`](IDEAS/PENDIENTES/IDEA-033-aprendizaje-continuo-y-autoevaluacion.md) — Evaluacion y mejora continua
9. [`IDEA-012`](IDEAS/IMPLEMENTADAS/IDEA-012-evolucion-grafo-ast-y-mcp-estilo-codegraph.md) — Grafo AST y MCP estilo CodeGraph *(Implementada en `ADR-028`)*
10. [`IDEA-041`](IDEAS/PENDIENTES/IDEA-041-descubrimiento-automatico-herramientas-y-servicios.md) — Descubrimiento dinamico de herramientas

**Pilar Estrategico de Autoampliacion (`GuarIdA Capability Factory`):** [`IDEA-051`](IDEAS/PENDIENTES/IDEA-051-fabrica-autonoma-capacidades-self-extending.md) a [`IDEA-060`](IDEAS/PENDIENTES/IDEA-060-optimizacion-y-sustitucion-capacidades.md) introducen una fabrica de capacidades como servicio de plataforma (desacoplando `Capability`, `Implementation` y `Policy`), con arbol de decision (*Reutilizar -> Descubrir -> Conectar -> Instalar -> Construir -> Combinar -> Delegar*) y 4 niveles de autonomia gobernados por sandbox y aprobacion humana.

**Pilar Estrategico de Seguridad, Autoproteccion y Postcuantica (`GuarIdA Security Core`):** [`IDEA-061`](IDEAS/PENDIENTES/IDEA-061-guarida-security-core-independiente.md) a [`IDEA-072`](IDEAS/PENDIENTES/IDEA-072-secure-recovery-y-copias-protegidas.md) establecen un `Security Supervisor` determinista e independiente del modelo (5 fases: Seguridad arquitectonica -> Proteccion de agentes/modelos -> Proteccion del host -> Deteccion/respuesta/Red Team -> Agilidad criptografica postcuantica NIST FIPS 203/204/205), con `GuarIdA Security Center` y *kill-switch* externo.

---

## 5. Lo Ya Construido (Mapa Rapido de Referencia)

- **Nucleo, Hardware y Seguridad:** [`ADR-001`](DECISIONES/ADR-001-arquitectura-base-fase-1.md), [`ADR-002`](DECISIONES/ADR-002-verificacion-empirica-memoria-gpu.md), [`ADR-003`](DECISIONES/ADR-003-aprovisionamiento-offline-gobernanza-postcuantica.md), [`ADR-004`](DECISIONES/ADR-004-arquitectura-multi-rol-aprovisionamiento-flexible.md), [`ADR-005`](DECISIONES/ADR-005-persistencia-afinamiento-optimo-y-herramientas-bunker.md) -> Modulos [`core_y_persistencia.md`](MODULOS/core_y_persistencia.md), [`deteccion_hardware.md`](MODULOS/deteccion_hardware.md), [`roles_y_seguridad_bunker.md`](MODULOS/roles_y_seguridad_bunker.md).
- **Descargas y Validacion GGUF:** [`ADR-008`](DECISIONES/ADR-008-adopcion-capacidades-maya-inspeccion-gguf-cache-y-telemetria.md), [`ADR-018`](DECISIONES/ADR-018-libro-10-fases-mantenimiento-gguf-y-tests-embeddings.md) -> Modulo [`aprovisionamiento_y_modelos.md`](MODULOS/aprovisionamiento_y_modelos.md) + Algoritmo [`validacion_estricta_gguf.md`](ALGORITMOS/validacion_estricta_gguf.md).
- **Motor y Afinamiento Empirico:** [`ADR-006`](DECISIONES/ADR-006-motor-inferencia-local-y-control-de-procesos.md), [`ADR-007`](DECISIONES/ADR-007-afinamiento-empirico-y-benchmarking-reproducible.md), [`ADR-013`](DECISIONES/ADR-013-estudio-arquitectura-inferencia.md), [`ADR-014`](DECISIONES/ADR-014-optimizacion-motor-inferencia-n0-n1.md), [`ADR-016`](DECISIONES/ADR-016-afinamiento-universal-empirico-y-explicacion-usuario.md) -> Modulos [`motor_inferencia_llama.md`](MODULOS/motor_inferencia_llama.md), [`motor_afinamiento_y_tuning.md`](MODULOS/motor_afinamiento_y_tuning.md) + [`afinamiento_empirico_y_scoring.md`](ALGORITMOS/afinamiento_empirico_y_scoring.md) + [`benchmark_embeddings_rag.md`](ALGORITMOS/benchmark_embeddings_rag.md).
- **AST, RAG Hibrido, Memoria L1 y KV Cache:** [`ADR-009`](DECISIONES/ADR-009-arbol-nodos-ast-compresion-bpe-y-comparativa-modelos.md), [`ADR-010`](DECISIONES/ADR-010-optimizaciones-motor-proyectos-y-rag-repositorio.md), [`ADR-011`](DECISIONES/ADR-011-correcciones-auditoria-rag-proyectos.md), [`ADR-012`](DECISIONES/ADR-012-arquitectura-persistencia-grafo-ast-y-vlm.md), [`ADR-015`](DECISIONES/ADR-015-optimizacion-adaptativa-contexto-y-memoria.md) -> Modulos [`proyectos_rag_y_grafo_ast.md`](MODULOS/proyectos_rag_y_grafo_ast.md), [`contexto_adaptativo_y_memoria.md`](MODULOS/contexto_adaptativo_y_memoria.md), [`cache_kv_y_slots.md`](MODULOS/cache_kv_y_slots.md).
- **Interfaz Web 10 Fases y OpenCode:** [`ADR-018`](DECISIONES/ADR-018-libro-10-fases-mantenimiento-gguf-y-tests-embeddings.md), [`ADR-020`](DECISIONES/ADR-020-integracion-automatizada-opencode.md) -> [`interfaz_web_y_tuneles.md`](MODULOS/interfaz_web_y_tuneles.md) + [`IDEA-006`](IDEAS/IMPLEMENTADAS/IDEA-006-libro-web-10-fases-y-consola-en-vivo.md), [`IDEA-007`](IDEAS/IMPLEMENTADAS/IDEA-007-mantenimiento-automatico-gguf-al-inicio.md), [`IDEA-008`](IDEAS/IMPLEMENTADAS/IDEA-008-tests-automaticos-embeddings-rag.md), [`IDEA-011`](IDEAS/IMPLEMENTADAS/IDEA-011-integracion-automatizada-opencode.md).
- **Descartado (no repetir):** Motores `DynaLM`, `mistral.rs`, `OpenVINO GenAI` y motor propio N4 ([`IDEA-009`](IDEAS/DESCARTADAS/IDEA-009-motores-alternativos-n2-n4.md)).

---

## 6. Como Usar Este Roadmap Entre Sesiones

Al empezar una sesion nueva, basta con leer este archivo para saber exactamente que esta hecho y que toca; y al cerrar cada hito importante, actualizar la tabla de la Seccion 2 y enlazar el nuevo ADR o idea correspondiente.

[Volver al indice principal de documentacion](README.md) · [Ver Historial (CHANGELOG)](HISTORIAL/CHANGELOG.md)
