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

[Volver al indice principal de documentacion](../README.md)
