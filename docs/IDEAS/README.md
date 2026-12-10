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
| **IDEA-013** | `PENDIENTES` | Navegacion web automatizada para agentes locales mediante Playwright + Chromium Headless (MCP) | Agentes / MCP / Seguridad | [`IDEA-013`](PENDIENTES/IDEA-013-navegacion-web-playwright-mcp.md) |
| **IDEA-014** | `PENDIENTES` | Pack completo de habilidades para el agente local basado en referentes Open Source y MCP | Orquestador / MCP / Sandbox | [`IDEA-014`](PENDIENTES/IDEA-014-pack-habilidades-agente-mcp-open-source.md) |
| **IDEA-015** | `PENDIENTES` | Habilidades especializadas: Ciberseguridad/DFIR, Redes/AD, Ficheros, Reversing, Sandbox y Mapas/Flotas | SecOps / NetOps / Geo / MCP | [`IDEA-015`](PENDIENTES/IDEA-015-habilidades-especializadas-ciberseguridad-redes-reversing-flotas.md) |
| **IDEA-016** | `PENDIENTES` | Habilidades transversales: Domotica/IoT, Finanzas, 3D/CAD, Ciencia/GIS, n8n y Traduccion offline | IoT / Finanzas / Ciencia / MCP | [`IDEA-016`](PENDIENTES/IDEA-016-habilidades-iot-finanzas-3d-ciencia-automatizacion-traduccion.md) |
| **IDEA-017** | `PENDIENTES` | Habilidades creativas y de ingenieria: Voz/Clonacion, Musica/Solfeo, Video/Imagen, Electronica y Averias | Multimedia / EDA / MCP | [`IDEA-017`](PENDIENTES/IDEA-017-habilidades-voz-clonacion-musica-video-imagen-electronica-averias.md) |
| **IDEA-018** | `PENDIENTES` | Habilidades por disciplinas: Salud, Biologia, Derecho, Arquitectura/BIM, Videojuegos, Escritura y Esoterismo | Disciplinas / RAG / MCP | [`IDEA-018`](PENDIENTES/IDEA-018-habilidades-ciencias-salud-derecho-arquitectura-videojuegos-literatura.md) |
| **IDEA-019** | `PENDIENTES` | Memoria persistente multicapa y conocimiento personal independiente del modelo | Nucleo / Memoria | [`IDEA-019`](PENDIENTES/IDEA-019-memoria-persistente-y-conocimiento-personal.md) |
| **IDEA-020** | `IMPLEMENTADAS` | Planificacion autonoma jerarquica (DAG) y ejecucion reanudable verificable | Nucleo / Orquestador | [`IDEA-020`](IMPLEMENTADAS/IDEA-020-planificacion-autonoma-y-ejecucion-verificable.md) |
| **IDEA-021** | `IMPLEMENTADAS` | Observabilidad, auditoria de llamadas MCP y trazabilidad integral de agentes | Observabilidad / Telemetria | [`IDEA-021`](IMPLEMENTADAS/IDEA-021-observabilidad-auditoria-y-trazabilidad-agentes.md) |
| **IDEA-022** | `PENDIENTES` | Gestion avanzada de documentos, OCR manuscrito, versiones y conocimiento | RAG / Documentos | [`IDEA-022`](PENDIENTES/IDEA-022-gestion-avanzada-documentos-y-conocimiento.md) |
| **IDEA-023** | `PENDIENTES` | Gestion integral de sistemas, hardware, virtualizacion, backups y Active Directory | SysAdmin / MCP | [`IDEA-023`](PENDIENTES/IDEA-023-gestion-sistemas-y-administracion-informatica.md) |
| **IDEA-024** | `PENDIENTES` | Conectores multi-motor de bases de datos, ETL/ELT y normalizacion de datos | Datos / MCP | [`IDEA-024`](PENDIENTES/IDEA-024-bases-de-datos-y-tratamiento-informacion.md) |
| **IDEA-025** | `PENDIENTES` | Desarrollo de software y DevOps avanzado (CI/CD, SAST/DAST, cobertura, releases) | DevOps / Calidad | [`IDEA-025`](PENDIENTES/IDEA-025-desarrollo-software-y-devops-avanzado.md) |
| **IDEA-026** | `PENDIENTES` | Comunicacion e interoperabilidad multi-protocolo (REST, GraphQL, MQTT, Kafka, OPC UA) | Conectividad / MCP | [`IDEA-026`](PENDIENTES/IDEA-026-comunicacion-e-interoperabilidad-protocolos.md) |
| **IDEA-027** | `PENDIENTES` | Automatizacion nativa de escritorio Windows/Linux, UI Automation y ofimatica | Automatizacion / GUI | [`IDEA-027`](PENDIENTES/IDEA-027-automatizacion-escritorio-y-productividad.md) |
| **IDEA-028** | `PENDIENTES` | Investigacion cientifica, estadistica, simulacion y gestion bibliografica | Ciencia / Investigacion | [`IDEA-028`](PENDIENTES/IDEA-028-investigacion-cientifica-y-analisis-experimental.md) |
| **IDEA-029** | `PENDIENTES` | Seguridad avanzada, boveda de secretos, identidad OIDC, SBOM y RBAC entre agentes | Seguridad / Bunker | [`IDEA-029`](PENDIENTES/IDEA-029-seguridad-privacidad-e-identidad-digital.md) |
| **IDEA-030** | `PENDIENTES` | Analisis geoespacial avanzado, teledeteccion, LiDAR, MDT e hidrologia | Geo / GIS | [`IDEA-030`](PENDIENTES/IDEA-030-geoespacial-cartografia-y-observacion-territorial.md) |
| **IDEA-031** | `PENDIENTES` | Accesibilidad universal, interfaces adaptativas, lectura asistida y traduccion | Accesibilidad / UX | [`IDEA-031`](PENDIENTES/IDEA-031-accesibilidad-y-asistencia-universal.md) |
| **IDEA-032** | `PENDIENTES` | Gestion empresarial integral (ERP, CRM, RRHH, contabilidad y facturacion) | Empresa / ERP | [`IDEA-032`](PENDIENTES/IDEA-032-gestion-empresarial-y-administrativa.md) |
| **IDEA-033** | `PENDIENTES` | Evaluacion continua, tests desde errores reales y fabrica aislada de Skills | Evaluacion / Evolucion | [`IDEA-033`](PENDIENTES/IDEA-033-aprendizaje-continuo-y-autoevaluacion.md) |
| **IDEA-034** | `PENDIENTES` | Investigacion web autonoma multi-fuente, contraste y vigilancia de cambios | Web / Inteligencia | [`IDEA-034`](PENDIENTES/IDEA-034-investigacion-web-inteligencia-y-vigilancia.md) |
| **IDEA-035** | `PENDIENTES` | Monitorizacion energetica, optimizacion fotovoltaica y mantenimiento predictivo | Energia / IoT | [`IDEA-035`](PENDIENTES/IDEA-035-energia-instalaciones-y-edificios-inteligentes.md) |
| **IDEA-036** | `PENDIENTES` | Asistencia administrativa real: boletines, plazos, expedientes, alegaciones y eIDAS | Legal / Admin Publica | [`IDEA-036`](PENDIENTES/IDEA-036-gestion-juridica-y-administracion-publica.md) |
| **IDEA-037** | `PENDIENTES` | Atencion al cliente multicanal, telefonia VoIP local, chatbots RAG y escalado | Conversacional / Soporte | [`IDEA-037`](PENDIENTES/IDEA-037-atencion-al-cliente-y-agentes-conversacionales.md) |
| **IDEA-038** | `PENDIENTES` | Modulo transversal de percepcion visual (objetos, pantallas, defectos y 3D) | Vision / Percepcion | [`IDEA-038`](PENDIENTES/IDEA-038-inteligencia-visual-y-percepcion-entorno.md) |
| **IDEA-039** | `PENDIENTES` | Gestion de almacenes, picking/packing, trazabilidad, demanda y suministro | Logistica / Supply Chain | [`IDEA-039`](PENDIENTES/IDEA-039-logistica-almacenes-y-cadena-suministro.md) |
| **IDEA-040** | `PENDIENTES` | Simulacion de sistemas complejos y gemelos digitales para experimentacion segura | Simulacion / Gemelos | [`IDEA-040`](PENDIENTES/IDEA-040-simulacion-gemelos-digitales-y-sistemas-complejos.md) |
| **IDEA-041** | `PENDIENTES` | Descubrimiento dinamico y carga bajo demanda de herramientas MCP y servicios | Hub MCP / Transversal | [`IDEA-041`](PENDIENTES/IDEA-041-descubrimiento-automatico-herramientas-y-servicios.md) |
| **IDEA-042** | `PENDIENTES` | Negociacion de subtareas, delegacion por capacidades y consenso entre agentes | Multi-Agente / Transversal | [`IDEA-042`](PENDIENTES/IDEA-042-negociacion-tareas-y-cooperacion-entre-agentes.md) |
| **IDEA-043** | `PENDIENTES` | Motor transversal de permisos, politicas por riesgo y aprobacion humana | Seguridad / Permisos | [`IDEA-043`](PENDIENTES/IDEA-043-gestion-permisos-autorizaciones-y-aprobacion-humana.md) |
| **IDEA-044** | `PENDIENTES` | Motor de eventos, cron local y triggers para ejecucion proactiva de agentes | Automatizacion / Transversal | [`IDEA-044`](PENDIENTES/IDEA-044-ejecucion-tareas-mediante-eventos-y-desencadenantes.md) |
| **IDEA-045** | `PENDIENTES` | Enrutamiento inteligente y dinamico de modelos por dificultad, modalidad y coste | Motor / Coordinador | [`IDEA-045`](PENDIENTES/IDEA-045-seleccion-dinamica-modelos-dificultad-y-coste.md) |
| **IDEA-046** | `PENDIENTES` | Diagnostico automatico de fallos, reintentos adaptativos y recuperacion autonoma | Orquestador / Resiliencia | [`IDEA-046`](PENDIENTES/IDEA-046-gestion-errores-reintentos-y-recuperacion-autonoma.md) |
| **IDEA-047** | `PENDIENTES` | Generacion dinamica de mini-interfaces HTML/widgets interactivos bajo demanda | Web UI / UX | [`IDEA-047`](PENDIENTES/IDEA-047-generacion-interfaces-graficas-bajo-demanda.md) |
| **IDEA-048** | `PENDIENTES` | Ontologias de dominio y glosarios compartidos entre proyectos, RAG y agentes | Conocimiento / RAG | [`IDEA-048`](PENDIENTES/IDEA-048-gestion-conocimiento-compartido-y-ontologias.md) |
| **IDEA-049** | `PENDIENTES` | Interoperabilidad y federacion entre agentes de distintos sistemas (A2A / MCP) | Protocolos / Federacion | [`IDEA-049`](PENDIENTES/IDEA-049-comunicacion-entre-agentes-sistemas-diferentes.md) |
| **IDEA-050** | `PENDIENTES` | Control estricto de presupuestos de ejecucion (tokens, tiempo, RAM/VRAM y coste) | Nucleo / Recursos | [`IDEA-050`](PENDIENTES/IDEA-050-gestion-presupuestos-recursos-y-limites-ejecucion.md) |
| **IDEA-051** | `PENDIENTES` | GuarIdA Capability Factory: Fabrica autonoma de capacidades (Self-Extending Agent) | Plataforma / Capability Factory | [`IDEA-051`](PENDIENTES/IDEA-051-fabrica-autonoma-capacidades-self-extending.md) |
| **IDEA-052** | `PENDIENTES` | Descubrimiento inteligente de herramientas, repositorios y servicios MCP | Capability Factory / Descubrimiento | [`IDEA-052`](PENDIENTES/IDEA-052-descubrimiento-inteligente-herramientas-y-servicios.md) |
| **IDEA-053** | `PENDIENTES` | Evaluador y selector tecnologico multi-criterio (licencia, hardware y seguridad) | Capability Factory / Evaluacion | [`IDEA-053`](PENDIENTES/IDEA-053-evaluador-y-selector-tecnologico.md) |
| **IDEA-054** | `PENDIENTES` | Instalador y configurador autonomo en entornos aislados con verificacion SHA-256 | Capability Factory / Aprovisionamiento | [`IDEA-054`](PENDIENTES/IDEA-054-instalador-y-configurador-autonomo-entornos.md) |
| **IDEA-055** | `PENDIENTES` | Constructor autonomo de Skills, wrappers MCP y perfiles de agentes especialistas | Capability Factory / Construccion | [`IDEA-055`](PENDIENTES/IDEA-055-constructor-skills-y-conectores-reutilizables.md) |
| **IDEA-056** | `PENDIENTES` | Validador en sandbox de capacidades adquiridas (funcionamiento, seguridad y consumo) | Capability Factory / Validacion | [`IDEA-056`](PENDIENTES/IDEA-056-validador-capacidades-seguridad-y-rendimiento.md) |
| **IDEA-057** | `PENDIENTES` | Gestor de ciclo de vida de capacidades (actualizar, desinstalar y revertir) | Capability Factory / Mantenimiento | [`IDEA-057`](PENDIENTES/IDEA-057-gestor-ciclo-vida-capacidades.md) |
| **IDEA-058** | `PENDIENTES` | Registro dinamico compartido (`Capability -> Implementation -> Policy`) | Capability Factory / Registro | [`IDEA-058`](PENDIENTES/IDEA-058-registro-dinamico-capacidades-compartidas.md) |
| **IDEA-059** | `PENDIENTES` | Gestor de autonomia en 4 niveles para autoampliacion (Investigacion a Admin) | Seguridad / Gobernanza | [`IDEA-059`](PENDIENTES/IDEA-059-gestor-autonomia-y-permisos-capability-factory.md) |
| **IDEA-060** | `PENDIENTES` | Optimizacion continua y sustitucion de implementaciones por alternativas mejores | Capability Factory / Evolucion | [`IDEA-060`](PENDIENTES/IDEA-060-optimizacion-y-sustitucion-capacidades.md) |
| **IDEA-061** | `PENDIENTES` | GuarIdA Security Core: Nucleo de seguridad determinista e independiente del modelo | Seguridad / Nucleo | [`IDEA-061`](PENDIENTES/IDEA-061-guarida-security-core-independiente.md) |
| **IDEA-062** | `PENDIENTES` | Host Protection: Supervision del equipo anfitrion y autoproteccion de GuarIdA | Seguridad / Host | [`IDEA-062`](PENDIENTES/IDEA-062-host-protection-y-autoproteccion-equipo.md) |
| **IDEA-063** | `PENDIENTES` | Model Security & Integrity: Proteccion de GGUF, memoria, RAG e inferencia | Seguridad / Modelos | [`IDEA-063`](PENDIENTES/IDEA-063-model-security-e-integridad-ia.md) |
| **IDEA-064** | `PENDIENTES` | Post-Quantum Readiness: Agilidad criptografica y estandares NIST (FIPS 203/204/205) | Seguridad / Postcuantica | [`IDEA-064`](PENDIENTES/IDEA-064-preparacion-criptografica-postcuantica.md) |
| **IDEA-065** | `PENDIENTES` | Agent Threat Defense: Defensa frente a ataques autonomos y escalada multiagente | Seguridad / Multi-Agente | [`IDEA-065`](PENDIENTES/IDEA-065-agent-threat-defense-contra-agentes-maliciosos.md) |
| **IDEA-066** | `PENDIENTES` | Threat Intelligence: Inteligencia de amenazas, feeds de IOCs y vigilancia | Seguridad / Inteligencia | [`IDEA-066`](PENDIENTES/IDEA-066-threat-intelligence-y-vigilancia-amenazas.md) |
| **IDEA-067** | `PENDIENTES` | Autonomous Incident Response: Deteccion, contencion automatica y aislamiento | Seguridad / Respuesta | [`IDEA-067`](PENDIENTES/IDEA-067-autonomous-incident-response-contencion.md) |
| **IDEA-068** | `PENDIENTES` | AI Red Team & Security Testing: Pruebas adversariales continuas en sandbox | Seguridad / Evaluacion | [`IDEA-068`](PENDIENTES/IDEA-068-ai-red-team-y-pruebas-adversariales.md) |
| **IDEA-069** | `PENDIENTES` | Supply Chain Security: SBOM, firmas y verificacion de Skills/MCP/dependencias | Seguridad / Aprovisionamiento | [`IDEA-069`](PENDIENTES/IDEA-069-supply-chain-security-skills-y-dependencias.md) |
| **IDEA-070** | `PENDIENTES` | Zero Trust Architecture: Confianza cero entre agentes, servicios y herramientas | Seguridad / Arquitectura | [`IDEA-070`](PENDIENTES/IDEA-070-zero-trust-architecture-entre-agentes.md) |
| **IDEA-071** | `PENDIENTES` | Data Loss Prevention (DLP): Control de trafico saliente y prevencion de fugas | Seguridad / Privacidad | [`IDEA-071`](PENDIENTES/IDEA-071-data-loss-prevention-y-control-exfiltracion.md) |
| **IDEA-072** | `PENDIENTES` | Secure Recovery: Copias inmutables, restauracion y recuperacion ante incidentes | Seguridad / Resiliencia | [`IDEA-072`](PENDIENTES/IDEA-072-secure-recovery-y-copias-protegidas.md) |
| **IDEA-073** | `PENDIENTES` | Vigilancia, evaluacion e integracion controlada de mejoras en drivers GPU y backends | Hardware / Tuning / Seguridad | [`IDEA-073`](PENDIENTES/IDEA-073-vigilancia-e-integracion-mejoras-drivers-gpu-inferencia.md) |
| **IDEA-074** | `PENDIENTES` | Pack de herramientas de apoyo clinico para medicos, psicologos y psiquiatras | Salud / MCP / RGPD | [`IDEA-074`](PENDIENTES/IDEA-074-herramientas-apoyo-clinico-medico-psicologo-psiquiatra.md) |
| **IDEA-075** | `PENDIENTES` | Expansion de `CatalogoModelos` con GGUF especializados (Medicina, Derecho, Mates, Finanzas) | Modelos / Roles / Fase 2 | [`IDEA-075`](PENDIENTES/IDEA-075-catalogo-modelos-gguf-especializados-por-dominio.md) |
| **IDEA-076** | `PENDIENTES` | Catalogo dinamico en SQLite con filtros, auditoria ENS/IA, tools y descatalogacion | Modelos / Compliance / Fase 2 | [`IDEA-076`](PENDIENTES/IDEA-076-catalogo-dinamico-filtros-ens-y-descatalogacion-modelos.md) |
| **IDEA-077** | `IMPLEMENTADAS` | Asistente hiperrapido en CPU (`0.5B-1.5B`) para configurar las 10 fases en lenguaje natural | Coordinador / Web UI / UX | [`IDEA-077`](IMPLEMENTADAS/IDEA-077-asistente-rapido-lenguaje-natural-configuracion-fases.md) |
| **IDEA-078** | `IMPLEMENTADAS` | Motor hibrido integral de sintetizacion, indexacion, recuperacion y envio de contexto por perfil hardware | RAG / Hardware / Web UI | [`IDEA-078`](IMPLEMENTADAS/IDEA-078-hibridacion-avanzada-indexacion-y-compresion-contexto.md) |
| **IDEA-079** | `IMPLEMENTADAS` | Arnes Cognitivo Programatico universal para elevar precision y recuperacion activa de cualquier modelo | Arnes / Motor / MCP / Chat | [`IDEA-079`](IMPLEMENTADAS/IDEA-079-arnes-cognitivo-herramientas-programaticas-mejora-modelos.md) |
| **IDEA-080** | `PENDIENTES` | Modelos ternarios de alta compresion (`Ternary Bonsai 2.5 27B / 4B`, Apache 2.0) | Modelos / Tuning / CPU | [`IDEA-080`](PENDIENTES/IDEA-080-modelos-ternarios-alta-compresion-bonsai.md) |
| **IDEA-081** | `PENDIENTES` | Modelos `Abliterated` / `Heretic` (`Qwen3.5-9B / 4B / Qwen3-8B`) y herramienta local | Modelos / Sin censura / I+D | [`IDEA-081`](PENDIENTES/IDEA-081-modelos-abliterated-y-herramienta-heretic-local.md) |
| **IDEA-082** | `PENDIENTES` | Adaptacion autonoma de software a CLI/MCP auditados (metodologia `CLI-Anything`) | Capability Factory / MCP | [`IDEA-082`](PENDIENTES/IDEA-082-adaptacion-autonoma-software-cli-auditados-cli-anything.md) |
| **IDEA-083** | `PENDIENTES` | Capa semantica de ontologia y certificacion de capacidades (`NVIDIA Auto Ontology`) | RAG / Capacidades / MCP | [`IDEA-083`](PENDIENTES/IDEA-083-capa-semantica-ontologia-y-certificacion-capacidades.md) |
| **IDEA-084** | `PENDIENTES` | Revision autonoma de codigo y seguridad Git con bajo consumo de tokens (`Open Code Review`) | Agentes / AST / Calidad | [`IDEA-084`](PENDIENTES/IDEA-084-revision-autonoma-codigo-bajo-consumo-open-code-review.md) |
| **IDEA-085** | `PENDIENTES` | Jerarquia de agentes especialistas, hooks automaticos y Quality Gates | Orquestador / Roles | [`IDEA-085`](PENDIENTES/IDEA-085-jerarquia-agentes-hooks-y-quality-gates.md) |
| **IDEA-086** | `DESCARTADAS` | Adopcion de `tensorfish/squid5090` como motor de inferencia (sin licencia OSI y solo RTX 5090) | Motor / Inferencia | [`IDEA-086`](DESCARTADAS/IDEA-086-adopcion-motor-squid5090.md) |
| **IDEA-087** | `DESCARTADAS` | Servicios cloud `Heretics.fun` y despliegue completo de `NVIDIA Auto Ontology` | Seguridad / Bunker | [`IDEA-087`](DESCARTADAS/IDEA-087-servicios-cloud-abliteration-y-stack-completo-auto-ontology.md) |
| **IDEA-088** | `DESCARTADAS` | Integracion en nucleo de listas genericas (`awesome`) y skills visuales/VFX (`logo-design`, `pixelfx`) | Skills / Alcance | [`IDEA-088`](DESCARTADAS/IDEA-088-listas-genericas-y-skills-diseno-visual-videojuegos.md) |
| **IDEA-089** | `PENDIENTES` | Reranker local (`Qwen3-Reranker-0.6B`), benchmark A/B de embeddings y separacion de indices | RAG / Embeddings / Tuning | [`IDEA-089`](PENDIENTES/IDEA-089-reranker-qwen3-y-benchmark-ab-embeddings.md) |
| **IDEA-090** | `IMPLEMENTADAS` | Benchmark multidimensional, reproducible y adaptativo (Calidad/Rendimiento/Eficiencia) | Tuning / Evaluacion / Web | [`IDEA-090`](IMPLEMENTADAS/IDEA-090-benchmark-multidimensional-reproducible-adaptativo.md) |
| **IDEA-091** | `PLANIFICADAS` | Calibracion Adaptativa de Modelos (CAM) y Descubrimiento de Capacidades (8 areas) | Calibracion / Tuning / Agentes | [`IDEA-091`](PLANIFICADAS/IDEA-091-calibracion-adaptativa-modelos-cam.md) |
| **IDEA-092** | `IMPLEMENTADAS` | Evaluacion Integral de Combinaciones, Banco Ground-Truth (`D1-D5`) y Benchmark Agentico (`BCA`) | Evaluacion / RAG / Agentes | [`IDEA-092`](IMPLEMENTADAS/IDEA-092-evaluacion-integral-combinaciones-ground-truth-y-bca.md) |
| **IDEA-093** | `PLANIFICADAS` | Service Integration Layer (SIL), Gestor de Autoridad y Benchmark `BCA-S` | Servicios / Seguridad / Agentes | [`IDEA-093`](PLANIFICADAS/IDEA-093-service-integration-layer-sil-y-benchmark-bca-s.md) |
| **IDEA-094** | `PENDIENTES` | Ingesta de enlaces web/intranet (unico, mismo dominio o profundidad X) en RAG y grafo AST | RAG / Proyectos / Web | [`IDEA-094`](PENDIENTES/IDEA-094-ingesta-enlaces-web-intranet-recursiva-rag.md) |
| **IDEA-095** | `PENDIENTES` | Buzon anonimo de reportes de fallos y sugerencias sin login obligatorio en GitHub | Web UI / Reportes | [`IDEA-095`](PENDIENTES/IDEA-095-buzon-anonimo-reportes-sin-login.md) |

[Volver al indice principal de documentacion](../README.md)
