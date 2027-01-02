# Registro de Ideas y Funcionalidades Futuras — GuarIdA

> Todas las propuestas, lineas de investigacion y decisiones de descarte se documentan mediante [`FICHA_IDEA.md`](../PLANTILLAS/FICHA_IDEA.md) (7 secciones obligatorias).

## Ciclo de Vida de Carpetas

- **`PENDIENTES/`**: Ideas propuestas o en evaluacion inicial.
- **`PLANIFICADAS/`**: Ideas aprobadas con diseno tecnico definido (ej. con ADR abierto).
- **`EN_DESARROLLO/`**: Ideas actualmente en desarrollo activo.
- **`IMPLEMENTADAS/`**: Ideas ya completadas e integradas en GuarIdA.
- **`DESCARTADAS/`**: Ideas evaluadas y descartadas con justificacion tecnica documentada.

---

## Indice de Ideas

| ID | Estado | Titulo | Area | Enlace |
| :--- | :--- | :--- | :--- | :--- |
| **IDEA-001** | `IMPLEMENTADAS` | Coordinador CPU ultraligero (`0.5B-0.6B Q8_0`) y backend opcional `llm.asm` | Motor / Fase 9 | [`IDEA-001`](IMPLEMENTADAS/IDEA-001-coordinador-cpu-y-backend-llm-asm.md) |
| **IDEA-002** | `IMPLEMENTADAS` | A/B empirico de `--lookup-cache`, `-md` y `--ctx-shift` con `llama-bench` | Tuning | [`IDEA-002`](IMPLEMENTADAS/IDEA-002-ab-testing-flags-llama-bench.md) |
| **IDEA-003** | `PLANIFICADAS` | Medicion empirica en GPU dedicada (Perfiles C/D NVIDIA/AMD) | Inferencia | [`IDEA-003`](PLANIFICADAS/IDEA-003-medicion-perfiles-cd-gpu-dedicada.md) |
| **IDEA-004** | `IMPLEMENTADAS` | Compresion / cuantizacion avanzada de indice vectorial (`HNSW` / `int8`) | RAG / Proyectos | [`IDEA-004`](IMPLEMENTADAS/IDEA-004-indice-vectorial-hnsw-y-cuantizacion-vectores.md) |
| **IDEA-005** | `IMPLEMENTADAS` | Orquestador multi-agente paralelo (`Coder` / `Reviewer` / `Tester`) en Fase 9 | Agentes / Fase 9 | [`IDEA-005`](IMPLEMENTADAS/IDEA-005-orquestador-multi-agente-fase9.md) |
| **IDEA-006** | `IMPLEMENTADAS` | Libro web de 10 fases sincronizado con consola en vivo y banner global | Web UI | [`IDEA-006`](IMPLEMENTADAS/IDEA-006-libro-web-10-fases-y-consola-en-vivo.md) |
| **IDEA-007** | `IMPLEMENTADAS` | Mantenimiento automatico de GGUF danados al arranque | Downloader / Inicio | [`IDEA-007`](IMPLEMENTADAS/IDEA-007-mantenimiento-automatico-gguf-al-inicio.md) |
| **IDEA-008** | `IMPLEMENTADAS` | Tests automaticos de embeddings RAG con ganadores Global/Idioma/Codigo | Tuning / Fase 4 | [`IDEA-008`](IMPLEMENTADAS/IDEA-008-tests-automaticos-embeddings-rag.md) |
| **IDEA-009** | `DESCARTADAS` | Adopcion de motores alternativos (`DynaLM`, `mistral.rs`, `OpenVINO`) o motor propio | Inferencia | [`IDEA-009`](DESCARTADAS/IDEA-009-motores-alternativos-n2-n4.md) |
| **IDEA-010** | `IMPLEMENTADAS` | Alinear `binarios/`, `compilaciones/` y carpetas auxiliares con el estandar de estructura | Estructura / Instalacion | [`IDEA-010`](IMPLEMENTADAS/IDEA-010-alinear-binarios-y-estructura-con-estandar.md) |
| **IDEA-011** | `IMPLEMENTADAS` | Integracion automatizada obligatoria de OpenCode con el modelo servido por GuarIdA | Motor / CLI / Web / MCP | [`IDEA-011`](IMPLEMENTADAS/IDEA-011-integracion-automatizada-opencode.md) |
| **IDEA-012** | `IMPLEMENTADAS` | Evolucion del grafo AST local y MCP estilo CodeGraph (Tree-sitter, watcher, explorar, blast radius) | RAG / Grafo AST / MCP | [`IDEA-012`](IMPLEMENTADAS/IDEA-012-evolucion-grafo-ast-y-mcp-estilo-codegraph.md) |
| **IDEA-013** | `IMPLEMENTADAS` | Navegacion web automatizada para agentes locales mediante Playwright + Chromium Headless (MCP) | Agentes / MCP / Seguridad | [`IDEA-013`](IMPLEMENTADAS/IDEA-013-navegacion-web-playwright-mcp.md) |
| **IDEA-014** | `IMPLEMENTADAS` | Pack completo de habilidades para el agente local basado en referentes Open Source y MCP | Orquestador / MCP / Sandbox | [`IDEA-014`](IMPLEMENTADAS/IDEA-014-pack-habilidades-agente-mcp-open-source.md) |
| **IDEA-015** | `IMPLEMENTADAS` | Habilidades especializadas: Ciberseguridad/DFIR, Redes/AD, Ficheros, Reversing, Sandbox y Mapas/Flotas | SecOps / NetOps / Geo / MCP | [`IDEA-015`](IMPLEMENTADAS/IDEA-015-habilidades-especializadas-ciberseguridad-redes-reversing-flotas.md) |
| **IDEA-016** | `IMPLEMENTADAS` | Habilidades transversales: Domotica/IoT, Finanzas, 3D/CAD, Ciencia/GIS, n8n y Traduccion offline | IoT / Finanzas / Ciencia / MCP | [`IDEA-016`](IMPLEMENTADAS/IDEA-016-habilidades-iot-finanzas-3d-ciencia-automatizacion-traduccion.md) |
| **IDEA-017** | `DESCARTADAS` | Habilidades creativas y de ingenieria: Voz/Clonacion, Musica/Solfeo, Video/Imagen, Electronica y Averias | Multimedia / EDA / MCP | [`IDEA-017`](DESCARTADAS/IDEA-017-habilidades-voz-clonacion-musica-video-imagen-electronica-averias.md) |
| **IDEA-018** | `IMPLEMENTADAS` | Habilidades por disciplinas: Salud, Biologia, Derecho, Arquitectura/BIM, Videojuegos, Escritura y Esoterismo | Disciplinas / RAG / MCP | [`IDEA-018`](IMPLEMENTADAS/IDEA-018-habilidades-ciencias-salud-derecho-arquitectura-videojuegos-literatura.md) |
| **IDEA-019** | `IMPLEMENTADAS` | Memoria persistente multicapa y conocimiento personal independiente del modelo | Nucleo / Memoria | [`IDEA-019`](IMPLEMENTADAS/IDEA-019-memoria-persistente-y-conocimiento-personal.md) |
| **IDEA-020** | `IMPLEMENTADAS` | Planificacion autonoma jerarquica (DAG) y ejecucion reanudable verificable | Nucleo / Orquestador | [`IDEA-020`](IMPLEMENTADAS/IDEA-020-planificacion-autonoma-y-ejecucion-verificable.md) |
| **IDEA-021** | `IMPLEMENTADAS` | Observabilidad, auditoria de llamadas MCP y trazabilidad integral de agentes | Observabilidad / Telemetria | [`IDEA-021`](IMPLEMENTADAS/IDEA-021-observabilidad-auditoria-y-trazabilidad-agentes.md) |
| **IDEA-022** | `IMPLEMENTADAS` | Gestion avanzada de documentos, OCR manuscrito, versiones y conocimiento | RAG / Documentos | [`IDEA-022`](IMPLEMENTADAS/IDEA-022-gestion-avanzada-documentos-y-conocimiento.md) |
| **IDEA-023** | `IMPLEMENTADAS` | Gestion integral de sistemas, hardware, virtualizacion, backups y Active Directory | SysAdmin / MCP | [`IDEA-023`](IMPLEMENTADAS/IDEA-023-gestion-sistemas-y-administracion-informatica.md) |
| **IDEA-024** | `IMPLEMENTADAS` | Conectores multi-motor de bases de datos, ETL/ELT y normalizacion de datos | Datos / MCP | [`IDEA-024`](IMPLEMENTADAS/IDEA-024-bases-de-datos-y-tratamiento-informacion.md) |
| **IDEA-025** | `IMPLEMENTADAS` | Desarrollo de software y DevOps avanzado (CI/CD, SAST/DAST, cobertura, releases) | DevOps / Calidad | [`IDEA-025`](IMPLEMENTADAS/IDEA-025-desarrollo-software-y-devops-avanzado.md) |
| **IDEA-026** | `IMPLEMENTADAS` | Comunicacion e interoperabilidad multi-protocolo (REST, GraphQL, MQTT, Kafka, OPC UA) | Conectividad / MCP | [`IDEA-026`](IMPLEMENTADAS/IDEA-026-comunicacion-e-interoperabilidad-protocolos.md) |
| **IDEA-027** | `IMPLEMENTADAS` | Automatizacion nativa de escritorio Windows/Linux, UI Automation y ofimatica | Automatizacion / GUI | [`IDEA-027`](IMPLEMENTADAS/IDEA-027-automatizacion-escritorio-y-productividad.md) |
| **IDEA-028** | `IMPLEMENTADAS` | Investigacion cientifica, estadistica, simulacion y gestion bibliografica | Ciencia / Investigacion | [`IDEA-028`](IMPLEMENTADAS/IDEA-028-investigacion-cientifica-y-analisis-experimental.md) |
| **IDEA-029** | `IMPLEMENTADAS` | Seguridad avanzada, boveda de secretos, identidad OIDC, SBOM y RBAC entre agentes | Seguridad / Bunker | [`IDEA-029`](IMPLEMENTADAS/IDEA-029-seguridad-privacidad-e-identidad-digital.md) |
| **IDEA-030** | `DESCARTADAS` | Analisis geoespacial avanzado, teledeteccion, LiDAR, MDT e hidrologia | Geo / GIS | [`IDEA-030`](DESCARTADAS/IDEA-030-geoespacial-cartografia-y-observacion-territorial.md) |
| **IDEA-031** | `IMPLEMENTADAS` | Accesibilidad universal, interfaces adaptativas, lectura asistida y traduccion | Accesibilidad / UX | [`IDEA-031`](IMPLEMENTADAS/IDEA-031-accesibilidad-y-asistencia-universal.md) |
| **IDEA-032** | `DESCARTADAS` | Gestion empresarial integral (ERP, CRM, RRHH, contabilidad y facturacion) | Empresa / ERP | [`IDEA-032`](DESCARTADAS/IDEA-032-gestion-empresarial-y-administrativa.md) |
| **IDEA-033** | `IMPLEMENTADAS` | Evaluacion continua, tests desde errores reales y fabrica aislada de Skills | Evaluacion / Evolucion | [`IDEA-033`](IMPLEMENTADAS/IDEA-033-aprendizaje-continuo-y-autoevaluacion.md) |
| **IDEA-034** | `IMPLEMENTADAS` | Investigacion web autonoma multi-fuente, contraste y vigilancia de cambios | Web / Inteligencia | [`IDEA-034`](IMPLEMENTADAS/IDEA-034-investigacion-web-inteligencia-y-vigilancia.md) |
| **IDEA-035** | `DESCARTADAS` | Monitorizacion energetica, optimizacion fotovoltaica y mantenimiento predictivo | Energia / IoT | [`IDEA-035`](DESCARTADAS/IDEA-035-energia-instalaciones-y-edificios-inteligentes.md) |
| **IDEA-036** | `IMPLEMENTADAS` | Asistencia administrativa real: boletines, plazos, expedientes, alegaciones y eIDAS | Legal / Admin Publica | [`IDEA-036`](IMPLEMENTADAS/IDEA-036-gestion-juridica-y-administracion-publica.md) |
| **IDEA-037** | `DESCARTADAS` | Atencion al cliente multicanal, telefonia VoIP local, chatbots RAG y escalado | Conversacional / Soporte | [`IDEA-037`](DESCARTADAS/IDEA-037-atencion-al-cliente-y-agentes-conversacionales.md) |
| **IDEA-038** | `IMPLEMENTADAS` | Modulo transversal de percepcion visual (objetos, pantallas, defectos y 3D) | Vision / Percepcion | [`IDEA-038`](IMPLEMENTADAS/IDEA-038-inteligencia-visual-y-percepcion-entorno.md) |
| **IDEA-039** | `DESCARTADAS` | Gestion de almacenes, picking/packing, trazabilidad, demanda y suministro | Logistica / Supply Chain | [`IDEA-039`](DESCARTADAS/IDEA-039-logistica-almacenes-y-cadena-suministro.md) |
| **IDEA-040** | `DESCARTADAS` | Simulacion de sistemas complejos y gemelos digitales para experimentacion segura | Simulacion / Gemelos | [`IDEA-040`](DESCARTADAS/IDEA-040-simulacion-gemelos-digitales-y-sistemas-complejos.md) |
| **IDEA-041** | `IMPLEMENTADAS` | Descubrimiento dinamico y carga bajo demanda de herramientas MCP y servicios | Hub MCP / Transversal | [`IDEA-041`](IMPLEMENTADAS/IDEA-041-descubrimiento-automatico-herramientas-y-servicios.md) |
| **IDEA-042** | `IMPLEMENTADAS` | Negociacion de subtareas, delegacion por capacidades y consenso entre agentes | Multi-Agente / Transversal | [`IDEA-042`](IMPLEMENTADAS/IDEA-042-negociacion-tareas-y-cooperacion-entre-agentes.md) |
| **IDEA-043** | `IMPLEMENTADAS` | Motor transversal de permisos, politicas por riesgo y aprobacion humana | Seguridad / Permisos | [`IDEA-043`](IMPLEMENTADAS/IDEA-043-gestion-permisos-autorizaciones-y-aprobacion-humana.md) |
| **IDEA-044** | `IMPLEMENTADAS` | Motor de eventos, cron local y triggers para ejecucion proactiva de agentes | Automatizacion / Transversal | [`IDEA-044`](IMPLEMENTADAS/IDEA-044-ejecucion-tareas-mediante-eventos-y-desencadenantes.md) |
| **IDEA-045** | `IMPLEMENTADAS` | Enrutamiento inteligente y dinamico de modelos por dificultad, modalidad y coste | Motor / Coordinador | [`IDEA-045`](IMPLEMENTADAS/IDEA-045-seleccion-dinamica-modelos-dificultad-y-coste.md) |
| **IDEA-046** | `IMPLEMENTADAS` | Diagnostico automatico de fallos, reintentos adaptativos y recuperacion autonoma | Orquestador / Resiliencia | [`IDEA-046`](IMPLEMENTADAS/IDEA-046-gestion-errores-reintentos-y-recuperacion-autonoma.md) |
| **IDEA-047** | `IMPLEMENTADAS` | Generacion dinamica de mini-interfaces HTML/widgets interactivos bajo demanda | Web UI / UX | [`IDEA-047`](IMPLEMENTADAS/IDEA-047-generacion-interfaces-graficas-bajo-demanda.md) |
| **IDEA-048** | `IMPLEMENTADAS` | Ontologias de dominio y glosarios compartidos entre proyectos, RAG y agentes | Conocimiento / RAG | [`IDEA-048`](IMPLEMENTADAS/IDEA-048-gestion-conocimiento-compartido-y-ontologias.md) |
| **IDEA-049** | `IMPLEMENTADAS` | Interoperabilidad y federacion entre agentes de distintos sistemas (A2A / MCP) | Protocolos / Federacion | [`IDEA-049`](IMPLEMENTADAS/IDEA-049-comunicacion-entre-agentes-sistemas-diferentes.md) |
| **IDEA-050** | `IMPLEMENTADAS` | Control estricto de presupuestos de ejecucion (tokens, tiempo, RAM/VRAM y coste) | Nucleo / Recursos | [`IDEA-050`](IMPLEMENTADAS/IDEA-050-gestion-presupuestos-recursos-y-limites-ejecucion.md) |
| **IDEA-051** | `IMPLEMENTADAS` | GuarIdA Capability Factory: Fabrica autonoma de capacidades (Self-Extending Agent) | Plataforma / Capability Factory | [`IDEA-051`](IMPLEMENTADAS/IDEA-051-fabrica-autonoma-capacidades-self-extending.md) |
| **IDEA-052** | `IMPLEMENTADAS` | Descubrimiento inteligente de herramientas, repositorios y servicios MCP | Capability Factory / Descubrimiento | [`IDEA-052`](IMPLEMENTADAS/IDEA-052-descubrimiento-inteligente-herramientas-y-servicios.md) |
| **IDEA-053** | `IMPLEMENTADAS` | Evaluador y selector tecnologico multi-criterio (licencia, hardware y seguridad) | Capability Factory / Evaluacion | [`IDEA-053`](IMPLEMENTADAS/IDEA-053-evaluador-y-selector-tecnologico.md) |
| **IDEA-054** | `IMPLEMENTADAS` | Instalador y configurador autonomo en entornos aislados con verificacion SHA-256 | Capability Factory / Aprovisionamiento | [`IDEA-054`](IMPLEMENTADAS/IDEA-054-instalador-y-configurador-autonomo-entornos.md) |
| **IDEA-055** | `IMPLEMENTADAS` | Constructor autonomo de Skills, wrappers MCP y perfiles de agentes especialistas | Capability Factory / Construccion | [`IDEA-055`](IMPLEMENTADAS/IDEA-055-constructor-skills-y-conectores-reutilizables.md) |
| **IDEA-056** | `IMPLEMENTADAS` | Validador en sandbox de capacidades adquiridas (funcionamiento, seguridad y consumo) | Capability Factory / Validacion | [`IDEA-056`](IMPLEMENTADAS/IDEA-056-validador-capacidades-seguridad-y-rendimiento.md) |
| **IDEA-057** | `IMPLEMENTADAS` | Gestor de ciclo de vida de capacidades (actualizar, desinstalar y revertir) | Capability Factory / Mantenimiento | [`IDEA-057`](IMPLEMENTADAS/IDEA-057-gestor-ciclo-vida-capacidades.md) |
| **IDEA-058** | `IMPLEMENTADAS` | Registro dinamico compartido (`Capability -> Implementation -> Policy`) | Capability Factory / Registro | [`IDEA-058`](IMPLEMENTADAS/IDEA-058-registro-dinamico-capacidades-compartidas.md) |
| **IDEA-059** | `IMPLEMENTADAS` | Gestor de autonomia en 4 niveles para autoampliacion (Investigacion a Admin) | Seguridad / Gobernanza | [`IDEA-059`](IMPLEMENTADAS/IDEA-059-gestor-autonomia-y-permisos-capability-factory.md) |
| **IDEA-060** | `IMPLEMENTADAS` | Optimizacion continua y sustitucion de implementaciones por alternativas mejores | Capability Factory / Evolucion | [`IDEA-060`](IMPLEMENTADAS/IDEA-060-optimizacion-y-sustitucion-capacidades.md) |
| **IDEA-061** | `IMPLEMENTADAS` | GuarIdA Security Core: Nucleo de seguridad determinista e independiente del modelo | Seguridad / Nucleo | [`IDEA-061`](IMPLEMENTADAS/IDEA-061-guarida-security-core-independiente.md) |
| **IDEA-062** | `IMPLEMENTADAS` | Host Protection: Supervision del equipo anfitrion y autoproteccion de GuarIdA | Seguridad / Host | [`IDEA-062`](IMPLEMENTADAS/IDEA-062-host-protection-y-autoproteccion-equipo.md) |
| **IDEA-063** | `IMPLEMENTADAS` | Model Security & Integrity: Proteccion de GGUF, memoria, RAG e inferencia | Seguridad / Modelos | [`IDEA-063`](IMPLEMENTADAS/IDEA-063-model-security-e-integridad-ia.md) |
| **IDEA-064** | `IMPLEMENTADAS` | Post-Quantum Readiness: Agilidad criptografica y estandares NIST (FIPS 203/204/205) | Seguridad / Postcuantica | [`IDEA-064`](IMPLEMENTADAS/IDEA-064-preparacion-criptografica-postcuantica.md) |
| **IDEA-065** | `IMPLEMENTADAS` | Agent Threat Defense: Defensa frente a ataques autonomos y escalada multiagente | Seguridad / Multi-Agente | [`IDEA-065`](IMPLEMENTADAS/IDEA-065-agent-threat-defense-contra-agentes-maliciosos.md) |
| **IDEA-066** | `DESCARTADAS` | Threat Intelligence: Inteligencia de amenazas, feeds de IOCs y vigilancia | Seguridad / Inteligencia | [`IDEA-066`](DESCARTADAS/IDEA-066-threat-intelligence-y-vigilancia-amenazas.md) |
| **IDEA-067** | `IMPLEMENTADAS` | Autonomous Incident Response: Deteccion, contencion automatica y aislamiento | Seguridad / Respuesta | [`IDEA-067`](IMPLEMENTADAS/IDEA-067-autonomous-incident-response-contencion.md) |
| **IDEA-068** | `IMPLEMENTADAS` | AI Red Team & Security Testing: Pruebas adversariales continuas en sandbox | Seguridad / Evaluacion | [`IDEA-068`](IMPLEMENTADAS/IDEA-068-ai-red-team-y-pruebas-adversariales.md) |
| **IDEA-069** | `IMPLEMENTADAS` | Supply Chain Security: SBOM, firmas y verificacion de Skills/MCP/dependencias | Seguridad / Aprovisionamiento | [`IDEA-069`](IMPLEMENTADAS/IDEA-069-supply-chain-security-skills-y-dependencias.md) |
| **IDEA-070** | `IMPLEMENTADAS` | Zero Trust Architecture: Confianza cero entre agentes, servicios y herramientas | Seguridad / Arquitectura | [`IDEA-070`](IMPLEMENTADAS/IDEA-070-zero-trust-architecture-entre-agentes.md) |
| **IDEA-071** | `IMPLEMENTADAS` | Data Loss Prevention (DLP): Control de trafico saliente y prevencion de fugas | Seguridad / Privacidad | [`IDEA-071`](IMPLEMENTADAS/IDEA-071-data-loss-prevention-y-control-exfiltracion.md) |
| **IDEA-072** | `IMPLEMENTADAS` | Secure Recovery: Copias inmutables, restauracion y recuperacion ante incidentes | Seguridad / Resiliencia | [`IDEA-072`](IMPLEMENTADAS/IDEA-072-secure-recovery-y-copias-protegidas.md) |
| **IDEA-073** | `IMPLEMENTADAS` | Vigilancia, evaluacion e integracion controlada de mejoras en drivers GPU y backends | Hardware / Tuning / Seguridad | [`IDEA-073`](IMPLEMENTADAS/IDEA-073-vigilancia-e-integracion-mejoras-drivers-gpu-inferencia.md) |
| **IDEA-074** | `IMPLEMENTADAS` | Pack de herramientas de apoyo clinico para medicos, psicologos y psiquiatras | Salud / MCP / RGPD | [`IDEA-074`](IMPLEMENTADAS/IDEA-074-herramientas-apoyo-clinico-medico-psicologo-psiquiatra.md) |
| **IDEA-075** | `IMPLEMENTADAS` | Expansion de `CatalogoModelos` con GGUF especializados (Medicina, Derecho, Mates, Finanzas) | Modelos / Roles / Fase 2 | [`IDEA-075`](IMPLEMENTADAS/IDEA-075-catalogo-modelos-gguf-especializados-por-dominio.md) |
| **IDEA-076** | `IMPLEMENTADAS` | Catalogo dinamico en SQLite con filtros, auditoria ENS/IA, tools y descatalogacion | Modelos / Compliance / Fase 2 | [`IDEA-076`](IMPLEMENTADAS/IDEA-076-catalogo-dinamico-filtros-ens-y-descatalogacion-modelos.md) |
| **IDEA-077** | `IMPLEMENTADAS` | Asistente hiperrapido en CPU (`0.5B-1.5B`) para configurar las 10 fases en lenguaje natural | Coordinador / Web UI / UX | [`IDEA-077`](IMPLEMENTADAS/IDEA-077-asistente-rapido-lenguaje-natural-configuracion-fases.md) |
| **IDEA-078** | `IMPLEMENTADAS` | Motor hibrido integral de sintetizacion, indexacion, recuperacion y envio de contexto por perfil hardware | RAG / Hardware / Web UI | [`IDEA-078`](IMPLEMENTADAS/IDEA-078-hibridacion-avanzada-indexacion-y-compresion-contexto.md) |
| **IDEA-079** | `IMPLEMENTADAS` | Arnes Cognitivo Programatico universal para elevar precision y recuperacion activa de cualquier modelo | Arnes / Motor / MCP / Chat | [`IDEA-079`](IMPLEMENTADAS/IDEA-079-arnes-cognitivo-herramientas-programaticas-mejora-modelos.md) |
| **IDEA-080** | `IMPLEMENTADAS` | Modelos ternarios de alta compresion (`Ternary Bonsai 2.5 27B / 4B`, Apache 2.0) | Modelos / Tuning / CPU | [`IDEA-080`](IMPLEMENTADAS/IDEA-080-modelos-ternarios-alta-compresion-bonsai.md) |
| **IDEA-081** | `IMPLEMENTADAS` | Modelos `Abliterated` / `Heretic` (`Qwen3.5-9B / 4B / Qwen3-8B`) y herramienta local | Modelos / Sin censura / I+D | [`IDEA-081`](IMPLEMENTADAS/IDEA-081-modelos-abliterated-y-herramienta-heretic-local.md) |
| **IDEA-082** | `IMPLEMENTADAS` | Adaptacion autonoma de software a CLI/MCP auditados (metodologia `CLI-Anything`) | Capability Factory / MCP | [`IDEA-082`](IMPLEMENTADAS/IDEA-082-adaptacion-autonoma-software-cli-auditados-cli-anything.md) |
| **IDEA-083** | `IMPLEMENTADAS` | Capa semantica de ontologia y certificacion de capacidades (`NVIDIA Auto Ontology`) | RAG / Capacidades / MCP | [`IDEA-083`](IMPLEMENTADAS/IDEA-083-capa-semantica-ontologia-y-certificacion-capacidades.md) |
| **IDEA-084** | `IMPLEMENTADAS` | Revision autonoma de codigo y seguridad Git con bajo consumo de tokens (`Open Code Review`) | Agentes / AST / Calidad | [`IDEA-084`](IMPLEMENTADAS/IDEA-084-revision-autonoma-codigo-bajo-consumo-open-code-review.md) |
| **IDEA-085** | `IMPLEMENTADAS` | Jerarquia de agentes especialistas, hooks automaticos y Quality Gates | Orquestador / Roles | [`IDEA-085`](IMPLEMENTADAS/IDEA-085-jerarquia-agentes-hooks-y-quality-gates.md) |
| **IDEA-086** | `DESCARTADAS` | Adopcion de `tensorfish/squid5090` como motor de inferencia (sin licencia OSI y solo RTX 5090) | Motor / Inferencia | [`IDEA-086`](DESCARTADAS/IDEA-086-adopcion-motor-squid5090.md) |
| **IDEA-087** | `DESCARTADAS` | Servicios cloud `Heretics.fun` y despliegue completo de `NVIDIA Auto Ontology` | Seguridad / Bunker | [`IDEA-087`](DESCARTADAS/IDEA-087-servicios-cloud-abliteration-y-stack-completo-auto-ontology.md) |
| **IDEA-088** | `DESCARTADAS` | Integracion en nucleo de listas genericas (`awesome`) y skills visuales/VFX (`logo-design`, `pixelfx`) | Skills / Alcance | [`IDEA-088`](DESCARTADAS/IDEA-088-listas-genericas-y-skills-diseno-visual-videojuegos.md) |
| **IDEA-089** | `IMPLEMENTADAS` | Reranker local (`Qwen3-Reranker-0.6B`), benchmark A/B de embeddings y separacion de indices | RAG / Embeddings / Tuning | [`IDEA-089`](IMPLEMENTADAS/IDEA-089-reranker-qwen3-y-benchmark-ab-embeddings.md) |
| **IDEA-090** | `IMPLEMENTADAS` | Benchmark multidimensional, reproducible y adaptativo (Calidad/Rendimiento/Eficiencia) | Tuning / Evaluacion / Web | [`IDEA-090`](IMPLEMENTADAS/IDEA-090-benchmark-multidimensional-reproducible-adaptativo.md) |
| **IDEA-091** | `IMPLEMENTADAS` | Calibracion Adaptativa de Modelos (CAM) y Descubrimiento de Capacidades (8 areas) | Calibracion / Tuning / Agentes | [`IDEA-091`](IMPLEMENTADAS/IDEA-091-calibracion-adaptativa-modelos-cam.md) |
| **IDEA-092** | `IMPLEMENTADAS` | Evaluacion Integral de Combinaciones, Banco Ground-Truth (`D1-D5`) y Benchmark Agentico (`BCA`) | Evaluacion / RAG / Agentes | [`IDEA-092`](IMPLEMENTADAS/IDEA-092-evaluacion-integral-combinaciones-ground-truth-y-bca.md) |
| **IDEA-093** | `IMPLEMENTADAS` | Service Integration Layer (SIL), Gestor de Autoridad y Benchmark `BCA-S` | Servicios / Seguridad / Agentes | [`IDEA-093`](IMPLEMENTADAS/IDEA-093-service-integration-layer-sil-y-benchmark-bca-s.md) |
| **IDEA-094** | `IMPLEMENTADAS` | Ingesta de enlaces web/intranet (unico, mismo dominio o profundidad X) en RAG y grafo AST | RAG / Proyectos / Web | [`IDEA-094`](IMPLEMENTADAS/IDEA-094-ingesta-enlaces-web-intranet-recursiva-rag.md) |
| **IDEA-095** | `IMPLEMENTADAS` | Buzon anonimo de reportes de fallos y sugerencias sin login obligatorio en GitHub | Web UI / Reportes | [`IDEA-095`](IMPLEMENTADAS/IDEA-095-buzon-anonimo-reportes-sin-login.md) |
| **IDEA-096** | `IMPLEMENTADAS` | Dinamizacion de bloques estaticos mediante SQLite + Plantillas y Motor MSDA | Nucleo / MSDA / Persistencia | [`IDEA-096`](IMPLEMENTADAS/IDEA-096-dinamizacion-bd-plantillas-y-motor-msda.md) |
| **IDEA-097** | `IMPLEMENTADAS` | Presupuesto adaptativo de contexto util y pruebas de degradacion por temperatura | Calibracion CAM / RAG / Chat | [`IDEA-097`](IMPLEMENTADAS/IDEA-097-presupuesto-contexto-util-por-temperatura.md) |
| **IDEA-098** | `DESCARTADAS` | Uso de SLM generativo ultraligero (`0.36B-1B`) como herramienta de decision binaria (`SI`/`NO`) | Orquestador / Inferencia | [`IDEA-098`](DESCARTADAS/IDEA-098-decisor-binario-slm-ligero.md) |
| **IDEA-099** | `EN_DESARROLLO` | Stack hibrido en cascada (`Combo_B`/`Combo_C`) con ampliacion de entrenamiento y autoentrenamiento local | Enrutamiento / Seguridad / Worker | [`IDEA-099`](EN_DESARROLLO/IDEA-099-hibridacion-cascada-decisores-multilingues.md) |
| **IDEA-100** | `PENDIENTES` | Proteccion de claves maestras mediante TPM 2.0 / DPAPI (`key-wrapping`) con respaldo portable | Seguridad / Boveda | [`IDEA-100`](PENDIENTES/IDEA-100-proteccion-claves-tpm-y-key-wrapping.md) |
| **IDEA-101** | `IMPLEMENTADAS` | Perfil de 16 especialidades de modelos y almacen historico SQLite de metricas | Evaluacion / Calibracion / SQLite | [`IDEA-101`](IMPLEMENTADAS/IDEA-101-perfil-16-especialidades-y-almacen-metricas.md) |
| **IDEA-102** | `PLANIFICADAS` | Plan maestro de unificacion arquitectonica, constantes centralizadas y bateria de verificacion | Arquitectura / Calidad / Pruebas | [`IDEA-102`](PLANIFICADAS/IDEA-102-plan-maestro-unificacion-y-verificacion.md) |
| **IDEA-103** | `PLANIFICADAS` | Integracion opcional de `gt`, `gtm` y `norma` en descargas y contrato asincrono no bloqueante de dos carriles | Descargas / Worker / Chat / MCP | [`IDEA-103`](PLANIFICADAS/IDEA-103-integracion-gt-gtm-norma-y-handoff-asincrono-chat.md) |
| **IDEA-104** | `PENDIENTES` | Acceso movil Android/iOS sin APK independiente mediante PWA, red local (LAN) y tunel seguro (Opcion 1) | Web UI / Tunel / Seguridad | [`IDEA-104`](PENDIENTES/IDEA-104-acceso-movil-pwa-sin-apk-lan-y-tunel.md) |
| **IDEA-105** | `PENDIENTES` | Ejecucion 100 % local de GuarIdA dentro de Android ARM64 mediante Termux sin APK independiente (Opcion 2) | Movil / Motor / Telemetria | [`IDEA-105`](PENDIENTES/IDEA-105-ejecucion-local-android-termux-sin-apk.md) |

[Volver al indice principal de documentacion](../README.md)
