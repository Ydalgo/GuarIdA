# Historial de Cambios y Evolucion (CHANGELOG) — GuarIdA

> Registro cronologico de hitos arquitectonicos, mejoras funcionales, correcciones y decisiones documentadas.

---

## [Sin publicar — `feat/streaming-kv-slots-m3m4`] — 2026-12-03

### Anadido / Mejorado
- **Preparacion automatizada para Perfiles C/D en GPU dedicada (`IDEA-003` -> `PLANIFICADAS/`):** creado el runner [`herramientas/bench_perfiles_cd_gpu.py`](../../herramientas/bench_perfiles_cd_gpu.py) (`--plan`, `--ejecutar`, `--ingestar` con telemetria `nvidia-smi`/`rocm-smi`) y el protocolo [`07_protocolo_perfiles_cd_gpu.md`](../estudio_inferencia/07_protocolo_perfiles_cd_gpu.md), verificados en `tests/test_estructura_rutas.py`.
- **Cuantizacion escalar `int8` en `IndiceVectorial` (`ADR-024`, `IDEA-004`):** modo `auto`/`int8`/`float32`, formato binario `GIVQ1` compatible con `mmap`, reduccion ~4x de RAM y respaldo puro Python sin NumPy (`tests/test_indice_hibrido.py`).
- **Sub-etapa A/B para `--ctx-shift`, `--lookup-cache` y `-md` (`ADR-023`, `IDEA-002`):** deteccion en `capacidades.py`, activacion en perfil `exhaustivo` (`perfiles.py`), `evaluar_ab_flags_avanzados()` en `buscador.py` y verificacion en `tests/test_tuning.py`.
- **Alineacion `binarios/` y `compilaciones/` (`ADR-022`, `IDEA-010`):** migracion automatica segura desde `datos/bin/` a `binarios/` al arranque en `src/guarida_manager/__init__.py`, `.gitignore` actualizado y empaquetado/CI (`crear_portable_win64.ps1`, `crear_msi_offline.ps1`, `release.yml`) redirigido a `compilaciones/`.
- **Orquestador Multi-Agente sobre `git worktree` aislado (`ADR-021`, `IDEA-005`):** creado `orquestador_agentes.py` (bucle `Coordinador -> Coder -> Tester -> Reviewer` con validacion AST, lista blanca de comandos de test y deteccion de secretos en `diff`), endpoints `/api/agents/status` y `/api/agents/run`, panel en Fase 9 y `tests/test_orquestador_agentes.py` (`3/3 OK`).
- **Coordinador ultraligero en CPU y `BackendLlmAsm` (`ADR-017` Parte B, `IDEA-001`):** creados `coordinador_cpu.py` y `engine/llm_asm_client.py` (con fallback transparente a `llama-server`), `RolAgente.COORDINADOR`, endpoints `/api/coordinador/status` y `/api/coordinador/route`, visor/probador en Fase 9 y `tests/test_coordinador_cpu.py` (`3/3 OK`).
- **Optimizacion modo CPU pura (`ADR-017` Parte A):** en `src/guarida_manager/engine/server.py`, cuando `n_gpu_layers == 0`, `aplicar_optimizaciones_seguras()` fija `poll=50`, `threads=nucleos_fisicos` y activa `--mlock` si `ram_libre_gb >= tamano_modelo_gb + 4.0` GB (`test_engine.py` `30/30 OK`).
- **Roadmap vivo ([`ROADMAP.md`](../ROADMAP.md)):** creado documento de apoyo operativo enlazado con ADRs, ideas, modulos y pruebas para seguir el proyecto de un vistazo entre sesiones.
- **Integracion automatizada con OpenCode** ([`ADR-020`](../DECISIONES/ADR-020-integracion-automatizada-opencode.md), [`IDEA-011`](../IDEAS/IMPLEMENTADAS/IDEA-011-integracion-automatizada-opencode.md)): nuevo modulo `opencode_integrator.py` (esquemas `v1` y `v2`, fusion no destructiva con backup `.bak`), endpoints `/api/opencode/status` y `/api/opencode/sync`, tarjeta en Fase 9 y tests `tests/test_opencode.py` (`4/4 OK`).

### Corregido y Verificado
- **Pulido UX Fases 6, 7 y 10 del libro web** (`index.html`, `app.js`): resumen de uso de disco, etiquetas de categoría/ganador y confirmación de último modelo en Fase 6; tarjeta visible con URL/código y copia directa del túnel HTTPS en Fase 7; selector de proyecto AST, estado vacío guiado y botón `Ver todo` en Fase 10.
- **Respaldo puro Python en `IndiceVectorial`** (`src/guarida_manager/indice_hibrido.py`): soporte completo sin `numpy` para `construir`, `guardar_mmap`, `cargar_mmap` y `consultar`.
- **Saneamiento de suite unitaria (`221/221 OK`):** corregidos `test_construir_comando_optimizaciones_avanzadas` y `test_desde_afinamiento_con_cache_optima` en `tests/test_engine.py`, dejando la suite completa al 100 % en verde ([`estrategia_pruebas.md`](../PRUEBAS/estrategia_pruebas.md)).

---

## [Sin publicar — `feat/streaming-kv-slots-m3m4`] — 2026-12-02

### Estructura del proyecto
- **Migracion `app/` -> `src/`** ([`ADR-019`](../DECISIONES/ADR-019-migracion-app-a-src-y-estandar-de-estructura.md)): todo el codigo fuente reside ahora en `src/`; actualizados lanzadores `.bat`/`.sh`, instaladores PowerShell, herramientas de benchmark, `release.yml` (`PYTHONPATH: src`), `servidor/Dockerfile`, `AGENTS.md`, `README.md` y fichas de `docs/`. Alineado posteriormente en [`IDEA-010`](../IDEAS/IMPLEMENTADAS/IDEA-010-alinear-binarios-y-estructura-con-estandar.md).

### Documentacion y Gobernanza
- Integrada la rama `vision/aprendizaje-y-agentes` en [`VISION_FUTURA/`](../VISION_FUTURA/README.md) y consolidada la rama `feat/streaming-kv-slots-m3m4` sobre `main`.
- Establecida la gobernanza obligatoria en [`AGENTS.md`](../../AGENTS.md) y plantillas oficiales en [`docs/PLANTILLAS/`](../PLANTILLAS/README.md).
- Estructurada la documentacion en espanol ASCII compatible con GitHub (`DECISIONES/`, `MODULOS/`, `ALGORITMOS/`, `PRUEBAS/`, `IDEAS/`, `HISTORIAL/`, `ARQUITECTURA.md`, `README.md`), migrando los ADRs `0001..0017` al formato completo de 10 secciones y creando `ADR-018`.
- Anadido `ADR-017` sobre adopcion selectiva de conceptos de `llm.asm` y coordinador exclusivo CPU.

### Anadido / Mejorado
- **Libro web de 10 fases sincronizado:** Sincronizacion de modelos seleccionados entre Fase 2 y Fase 3 con cola asincrona multi-descarga.
- **Banner global de descargas:** Indicador persistente con progreso, velocidad (`MB/s`), ETA del archivo actual y ETA total de cola.
- **Consola en vivo categorizada:** Logs con etiquetas `[SISTEMA]`, `[HARDWARE]`, `[CONFIG]`, `[FASE]`, `[DESCARGA]`, `[MOTOR]`, `[TESTS]`, `[RAG]`, `[MEMORIA]`, `[PRIVACIDAD]`, `[LIMPIEZA]`, `[TUNEL]`, `[CHAT]`, `[ERROR]`, `[MANTENIMIENTO]`.
- **Calibracion Fase 4 con progreso y persistencia real:** Calculo de ETA en tiempo real y guardado exacto de `tok_s_medido` y `exito` en `configuraciones_optimas`.
- **Integridad GGUF estricta y mantenimiento automatico al arranque:** Validacion estructural completa de cabecera, metadatos KV y offsets/tamanos de tensores GGML (`validar_integridad_gguf_estricta`) mas limpieza automatica de `.part` y GGUF truncados al iniciar GuarIdA.
- **Tests automaticos de Embeddings RAG (Fase 4):** Evaluacion multilingue (`es`/`en`/`sv`) y de codigo/AST con metricas `Top-1`, `Recall@3`, `MRR`, margen coseno, velocidad (`emb/s`) y ganadores Global, Idioma y Codigo.

### Corregido
- Proteccion contra descargas truncadas en `DescargadorSeguro` verificando `Content-Length` real vs bytes recibidos y bloqueo de descargas duplicadas concurrentes.

---

## Hitos Historicos Anteriores (ADRs 0001-0016)

- **Fase 14-16 (N0/N1, Contexto Adaptativo y Afinamiento Universal):** Estudio empirico de inferencia ([`estudio_inferencia/`](../estudio_inferencia/README.md)), optimizaciones N0/N1 de `llama-server`, planificador de contexto adaptativo, cola de prioridad y destilador de memoria.
- **Fase 8-12 (Capacidades MAYA, AST, BPE, RAG y Vision):** Inspeccion GGUF, cache KV y telemetria (`ADR-008`), arbol de nodos AST y compresion BPE (`ADR-009`), RAG hibrido BM25 + vectorial y proyectos (`ADR-010`, `ADR-011`), grafo AST persistente en `proyecto_grafo.db` y soporte VLM (`ADR-012`).
- **Fase 1-7 (Base, Hardware, Seguridad Bunker, Multi-Rol y Tuning):** Arquitectura base (`ADR-001`), verificacion empirica VRAM (`ADR-002`), seguridad offline y gobernanza postcuantica (`ADR-003`), multi-rol (`ADR-004`), persistencia y bunker (`ADR-005`), motor `llama.cpp` (`ADR-006`) y bateria de estres reproducible (`ADR-007`).

[Volver al indice principal de documentacion](../README.md)
