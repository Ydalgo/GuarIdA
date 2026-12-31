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
| **ADR-033** | Modo Servidor de Inferencia Dedicado, Perfiles de Servicio y Modo Hibrido con Gates | Implementado y Verificado | [`ADR-033`](ADR-033-modo-servidor-inferencia-y-perfiles.md) |
| **ADR-034** | Motor MSDA (Sincronizacion, Dependencias y Automatizacion) y Dinamizacion BD + Plantillas | Implementado y Verificado | [`ADR-034`](ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md) |
| **ADR-035** | Expansion de Catalogo Dinamico por Dominio y Flujo BYOT (`IDEA-075`) | Implementado y Verificado | [`ADR-035`](ADR-035-catalogo-modelos-multidominio-y-byot.md) |
| **ADR-036** | Filtrado Programatico, Auditoria ENS/AI Act y Ciclo de Vida de Catalogo (`IDEA-076`) | Implementado y Verificado | [`ADR-036`](ADR-036-filtrado-ens-capacidades-y-descatalogacion-catalogo.md) |
| **ADR-037** | Vigilancia y Validacion A/B de Drivers GPU y Backends de Inferencia (`IDEA-073`) | Implementado y Verificado | [`ADR-037`](ADR-037-vigilancia-y-validacion-ab-drivers-gpu-backends.md) |
| **ADR-038** | Extension Medica e Interoperabilidad Clinica sobre SIL (`IDEA-074`) | Implementado y Verificado | [`ADR-038`](ADR-038-extension-medica-interoperabilidad-clinica-sil.md) |
| **ADR-039** | Validacion Empirica e Integracion de Modelos Ternarios Bonsai (`IDEA-080`) | Implementado y Verificado | [`ADR-039`](ADR-039-validacion-modelos-ternarios-bonsai.md) |
| **ADR-040** | Modelos Abliterated Auditados en MSDA y Exclusion de Heretic del Nucleo (`IDEA-081`) | Implementado y Verificado | [`ADR-040`](ADR-040-modelos-abliterated-auditados-y-exclusion-heretic.md) |
| **ADR-041** | Adaptacion de Software Local a Wrappers CLI/MCP Auditados (`IDEA-082`) | Implementado y Verificado | [`ADR-041`](ADR-041-wrappers-cli-mcp-auditados-sobre-worker.md) |
| **ADR-042** | Capa Semantica de Ontologia y Certificacion de Capacidades (`IDEA-083`) | Implementado y Verificado | [`ADR-042`](ADR-042-capa-semantica-ontologia-y-certificacion.md) |
| **ADR-043** | Revision Autonoma de Codigo con Bajo Consumo de Tokens (`IDEA-084`) | Implementado y Verificado | [`ADR-043`](ADR-043-revision-autonoma-codigo-bajo-consumo.md) |
| **ADR-044** | Reranker Local, Benchmark A/B de Embeddings y Segregacion de Indices (`IDEA-089`) | Implementado y Verificado | [`ADR-044`](ADR-044-reranker-local-y-segregacion-indices-vectoriales.md) |
| **ADR-045** | Ingesta de Enlaces Web/Intranet Recursiva en RAG y Grafo AST (`IDEA-094`) | Implementado y Verificado | [`ADR-045`](ADR-045-ingesta-enlaces-web-intranet-rag.md) |
| **ADR-046** | Buzon Anonimo de Reportes de Fallos sin Login en GitHub (`IDEA-095`) | Implementado y Verificado | [`ADR-046`](ADR-046-buzon-anonimo-reportes-sin-login.md) |
| **ADR-047** | Unificacion de Security Core, Zero Trust y Boveda de Secretos (`IDEA-061`, `070`, `029`) | Implementado y Verificado | [`ADR-047`](ADR-047-security-core-zero-trust-y-boveda.md) |
| **ADR-048** | Integridad Continua de Modelos GGUF, Memoria e Indices RAG (`IDEA-063`) | Implementado y Verificado | [`ADR-048`](ADR-048-integridad-continua-modelos-memoria-rag.md) |
| **ADR-049** | Defensa frente a Amenazas Multi-Agente y Encadenamiento MCP (`IDEA-065`) | Implementado y Verificado | [`ADR-049`](ADR-049-defensa-amenazas-multiagente-y-mcp.md) |
| **ADR-050** | Supply Chain Security, SBOM y Auditoria `pip-audit` en CI (`IDEA-069`) | Implementado y Verificado | [`ADR-050`](ADR-050-supply-chain-security-sbom-y-ci.md) |
| **ADR-051** | Data Loss Prevention (DLP) y Egress Allowlist en Salidas de Red (`IDEA-071`) | Implementado y Verificado | [`ADR-051`](ADR-051-data-loss-prevention-y-egress-allowlist.md) |
| **ADR-052** | Snapshots Cifrados y Recuperacion Segura de Bases SQLite (`IDEA-072`) | Implementado y Verificado | [`ADR-052`](ADR-052-snapshots-cifrados-y-recuperacion-segura.md) |
| **ADR-053** | Agilidad Criptografica y Preparacion Postcuantica NIST (`IDEA-064`) | Implementado y Verificado | [`ADR-053`](ADR-053-agilidad-criptografica-y-postcuantica-nist.md) |
| **ADR-054** | Bateria Continua de Pruebas Adversariales y AI Red Team (`IDEA-068`) | Implementado y Verificado | [`ADR-054`](ADR-054-bateria-adversarial-continua-red-team.md) |
| **ADR-055** | Kill-Switch Local, Integridad del Nucleo y Contencion de Incidentes (`IDEA-062`, `067`) | Implementado y Verificado | [`ADR-055`](ADR-055-kill-switch-integridad-y-contencion-incidentes.md) |
| **ADR-056** | Navegacion Web Automatizada con `BrowserGuard` y Playwright MCP (`IDEA-013`) | Implementado y Verificado | [`ADR-056`](ADR-056-navegacion-web-browserguard-playwright-mcp.md) |
| **ADR-057** | Memoria Persistente Multicapa Independiente del Modelo (`IDEA-019`) | Implementado y Verificado | [`ADR-057`](ADR-057-memoria-persistente-multicapa-agnostica.md) |
| **ADR-058** | Gestion Avanzada de Documentos, OCR y Comparacion de Versiones (`IDEA-022`) | Implementado y Verificado | [`ADR-058`](ADR-058-gestion-avanzada-documentos-ocr-y-versiones.md) |
| **ADR-059** | Bucle de Evaluacion Continua, Recuperacion y Sustitucion A/B (`IDEA-033`, `046`, `060`) | Implementado y Verificado | [`ADR-059`](ADR-059-evaluacion-continua-recuperacion-y-sustitucion-ab.md) |
| **ADR-060** | Investigacion Web Autonoma Multi-Fuente y Contraste (`IDEA-034`) | Implementado y Verificado | [`ADR-060`](ADR-060-investigacion-web-multifuente-y-contraste.md) |
| **ADR-061** | Capa Superior de `Capability Factory`: Descubrimiento e Instalacion (`IDEA-041`, `051..054`) | Implementado y Verificado | [`ADR-061`](ADR-061-capability-factory-descubrimiento-y-instalacion.md) |
| **ADR-062** | Cooperacion, Negociacion de Subtareas y Federacion A2A/MCP (`IDEA-042`, `049`) | Implementado y Verificado | [`ADR-062`](ADR-062-cooperacion-negociacion-y-federacion-agentes.md) |
| **ADR-063** | Generacion Dinamica de Widgets y Mini-Interfaces sobre MSDA (`IDEA-047`) | Implementado y Verificado | [`ADR-063`](ADR-063-widgets-y-mini-interfaces-dinamicas-msda.md) |
| **ADR-064** | Hub Modular de Habilidades MCP del Agente (`IDEA-014`) | Implementado y Verificado | [`ADR-064`](ADR-064-hub-modular-habilidades-mcp.md) |
| **ADR-065** | Conectores Opt-In de Datos/SQL, DevOps SAST/DAST y Protocolos (`IDEA-024`, `025`, `026`) | Implementado y Verificado | [`ADR-065`](ADR-065-conectores-optin-datos-devops-protocolos.md) |
| **ADR-066** | Habilidades SysAdmin y Automatizacion de Escritorio bajo Doble Puerta (`IDEA-023`, `027`) | Implementado y Verificado | [`ADR-066`](ADR-066-sysadmin-y-automatizacion-escritorio-doble-puerta.md) |
| **ADR-067** | Packs Sectoriales Opt-In sobre MSDA y RAG Especialidades (`IDEA-015`, `016`, `018`, `028`, `036`) | Implementado y Verificado | [`ADR-067`](ADR-067-packs-sectoriales-optin-sobre-msda.md) |
| **ADR-068** | Accesibilidad Universal, Lectura Asistida y Traduccion Offline (`IDEA-031`) | Implementado y Verificado | [`ADR-068`](ADR-068-accesibilidad-universal-y-lectura-offline.md) |
| **ADR-069** | Percepcion Visual Determinista Opcional sobre MCP/SIL (`IDEA-038`) | Implementado y Verificado | [`ADR-069`](ADR-069-percepcion-visual-determinista-opcional.md) |
| **ADR-070** | Modos Bunker Activo vs Semi-Bunker Seguro y Prefiltro Determinista Anti-Inyeccion | Implementado y Verificado | [`ADR-070`](ADR-070-modos-bunker-semi-bunker-y-prefiltro-inyeccion.md) |
| **ADR-071** | Herramientas Externas (`gt`, `gtm`, `norma`) y Contrato Asincrono No Bloqueante de Dos Carriles | Propuesto | [`ADR-071`](ADR-071-herramientas-externas-gt-gtm-norma-y-contrato-asincrono.md) |
| **ADR-072** | Estudio de Grafo AST, RAG Hibrido Posicional (`HYB2/HYB3`) y Protocolos MCP (`E4`) | Aceptado | [`ADR-072`](ADR-072-estudio-grafo-ast-rag-hibrido-y-protocolos-mcp.md) |
| **ADR-073** | Postmortem de Evaluacion v1, Arquitectura `v2_estricta` (L1–L10) y Migracion Segura | Implementado | [`ADR-073`](ADR-073-evaluacion-v2-estricta-y-migracion-segura.md) |

[Volver al indice principal de documentacion](../README.md)
