# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Pack completo de habilidades para el agente local de GuarIdA basado en referentes Open Source y MCP
- **Identificador:** IDEA-014
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Orquestador de Agentes (`orquestador_agentes.py`), Cliente/Servidor MCP (`mcp/`), Seguridad y Búnker (`security/sanitizer.py`), Fases 6, 7 y 9

## 2. Origen y motivación

**¿De dónde surge la idea?**

Continuación directa de `IDEA-012` (grafo de código) e `IDEA-013` (navegación web con Playwright MCP), tras analizar qué capacidades adicionales necesita un modelo local en GuarIdA (p. ej. `Qwen3-Coder`) para operar como agente autónomo completo de desarrollo y productividad sin perder la filosofía **100 % local, offline-first y Búnker de seguridad**.

**¿Qué necesidad o mejora aborda?**

Actualmente `orquestador_agentes.py` se limita a aplicar cambios de código en un `git worktree` y ejecutar comandos de test en lista blanca (`validar_comando_test_seguro`), sin un ecosistema unificado de habilidades (*skills*) enchufables para terminal del SO, edición quirúrgica, sandbox de ejecución, Git avanzado, SQLite, parsing documental avanzado o cliente/hub MCP.

## 3. Descripción de la propuesta

Dotar a GuarIdA de un **Hub de Habilidades MCP / Herramientas del Orquestador** modular y con control de permisos por nivel (Solo lectura / Workspace / Confirmación humana), tomando como referencia o integración directa el mejor proyecto open source por cada habilidad, organizado en cuatro bloques:

#### Bloque 1: Desarrollo, Código y Seguridad Estática

| Habilidad del Agente | Proyecto Open Source de Referencia / Uso | Modo de Adopción en GuarIdA | Controles de Seguridad / Búnker |
| :--- | :--- | :--- | :--- |
| **Hub MCP y Tool Runtime** | `FastMCP` / `modelcontextprotocol/python-sdk` | **Uso / Referencia** para cliente MCP en `orquestador_agentes.py` y servidor en `mcp/server.py` | Lista blanca de servidores MCP habilitados y límites de tamaño de respuesta |
| **Edición quirúrgica y búsqueda** | `Aider` (`SEARCH/REPLACE` diffs) + `@modelcontextprotocol/server-filesystem` + `ripgrep` | **Referencia** de formato diff en Python nativo + `rg` opcional en `binarios/` | Validación estricta de rutas dentro del proyecto (`validar_ruta_relativa_segura`) |
| **Control de Git local** | `mcp-server-git` (Anthropic) | **Uso / Referencia** sobre `GestorWorktreeAislado` | Permitir `status`/`diff`/`log`; exigir confirmación para `commit` y bloquear `push` |
| **Grafo de código e impacto** | `colbymchenry/codegraph` (`IDEA-012`) | **Referencia** nativa sobre `proyecto_grafo.db` y `guarida-mcp` | Exclusión de secretos (`.env*`, `*.key`, `*.db`) |
| **Auditoría SAST y secretos** | `Semgrep` (`semgrep-mcp`) + `Gitleaks` | **Uso opcional** para auditar código generado o diffs antes de aprobar cambios | Ejecución 100 % local sin subir código a nubes externas |

#### Bloque 2: Sistema Operativo, Escritorio (GUI) y DevOps

| Habilidad del Agente | Proyecto Open Source de Referencia / Uso | Modo de Adopción en GuarIdA | Controles de Seguridad / Búnker |
| :--- | :--- | :--- | :--- |
| **Terminal del SO controlada** | `wonderwhy-er/desktop-commander` | **Referencia** (o uso opt-in) para sesiones shell con `stdout`/`stderr`, timeouts y lista blanca | Política en 3 niveles (lectura, dev workspace, confirmación humana) + bloqueo de secretos |
| **Sandbox de ejecución de código** | `Microsandbox` (`msb`) / `OpenHands` (Docker/WSL2) | **Uso opcional** para ejecutar scripts/código no confiable en microVM o contenedor aislado | Sin acceso a red ni a rutas sensibles del host por defecto |
| **Control de escritorio (Computer Use / GUI)** | `Microsoft OmniParser` + `PyAutoGUI` / `UI-TARS` | **Referencia / Uso opt-in** para automatizar apps Windows sin CLI/API (detecta elementos UI y ejecuta clics/teclado) | Pausas obligatorias y confirmación humana antes de acciones destructivas o fuera de ventana autorizada |
| **Contenedores y servicios locales** | `docker-mcp` (MCP de Docker) + `psutil` (telemetría SO) | **Uso opcional** para inspeccionar contenedores, logs y puertos locales | Solo lectura (`ps`, `logs`, `inspect`) por defecto; confirmación para `start`/`stop`/`rm` |

#### Bloque 3: Datos, Documentos, Voz y Multimedia

| Habilidad del Agente | Proyecto Open Source de Referencia / Uso | Modo de Adopción en GuarIdA | Controles de Seguridad / Búnker |
| :--- | :--- | :--- | :--- |
| **Consultas DB / SQLite** | `mcp-sqlite` (`jparkerweb/mcp-sqlite`) | **Referencia / Uso** para inspeccionar esquemas y datos de proyectos | Montaje en modo **solo lectura** (`?mode=ro`) por defecto y límite de filas |
| **Analítica de datos (CSV, Parquet, JSON)** | `DuckDB` (MCP SQL analítico local) | **Uso opcional** para consultar datasets locales masivos sin cargarlos en el prompt | Consultas solo lectura sobre carpetas autorizadas |
| **Documentos complejos y OCR** | `docling` (`docling-mcp`) + `RapidOCR` (ONNX) | **Uso opcional** complementando `proyectos.py` y VLM `mmproj` | Procesamiento 100 % local sin subida a nube |
| **Voz local bidireccional (STT + TTS)** | `whisper.cpp` / `faster-whisper` (STT) + `Kokoro-82M` / `Piper` (TTS) | **Uso opcional** (conectores tipo `Speaches` compatibles con OpenAI audio) | Audio procesado íntegramente en local; micrófono solo bajo activación explícita |
| **Multimedia (Audio/Video)** | `FFmpeg` (wrapper MCP) | **Uso opcional** para extraer audio, convertir formatos o inspeccionar metadatos | Rutas acotadas a carpeta de trabajo y límites de tiempo/tamaño |

#### Bloque 4: Web, Memoria Temporal y Productividad Personal

| Habilidad del Agente | Proyecto Open Source de Referencia / Uso | Modo de Adopción en GuarIdA | Controles de Seguridad / Búnker |
| :--- | :--- | :--- | :--- |
| **Navegación web y scraping** | `microsoft/playwright-mcp` (`IDEA-013`) + `unclecode/crawl4ai` | **Uso opt-in** (Playwright para interacción JS; Crawl4AI para ingesta Markdown) | Desactivado en modo offline, anti-SSRF y aislamiento anti-*prompt injection* |
| **Memoria episódica / temporal** | `Graphiti` (Zep, Apache 2.0) / `Mem0` (`mem0-mcp`) | **Referencia** para enriquecer la memoria declarativa con `superseded` que ya posee `proyectos.py` | Persistencia local cifrada/sanitizada en `datos/` |
| **Notas / PKM local** | `mcp-obsidian` (`@bitbonsai/mcp-obsidian`) | **Uso opcional** para leer, buscar y etiquetar bóvedas Markdown locales | Alcance restringido a la ruta de la bóveda configurada |
| **Correo y Calendario** | Conectores MCP `IMAP/SMTP` y `CalDAV` locales | **Uso opcional** para resumir correos, buscar citas y preparar borradores | Lectura y creación de **borradores** permitida; prohibido enviar correos o borrar eventos sin confirmación |

## 4. Beneficios esperados

- **Agente verdaderamente polivalente:** pasa de ser un asistente conversacional con RAG a un agente capaz de investigar, editar, probar, depurar bases de datos y automatizar tareas reales en el SO.
- **Menor tasa de errores en modelos locales:** usar parches `SEARCH/REPLACE` (estilo Aider) y herramientas acotadas reduce alucinaciones y consumo de tokens frente a reescribir archivos completos.
- **Adopción incremental sin reinventar la rueda:** se aprovechan estándares MCP y proyectos maduros probados por la comunidad, manteniendo Python estándar como núcleo ligero cuando no se instalen extras opcionales.

## 5. Riesgos, coste y dependencias

- **Superficie de ataque ampliada:** dar acceso a terminal del SO y navegador requiere una capa estricta de autorización (*Human-in-the-Loop*), sandboxing y aislamiento de rutas/secretos.
- **Dependencias heterogéneas en Windows:** varios servidores MCP de referencia usan Node.js (`npx`), Docker/WSL2 o binarios nativos; deben ser **opcionales** para no romper la portabilidad del paquete base de GuarIdA (`runtime/python/`).
- **Saturación de contexto del modelo:** exponer demasiadas herramientas simultáneas degrada la selección de herramientas en modelos pequeños (7B–32B); se debe activar solo el perfil de habilidades necesario por tarea.

## 6. Alternativas o enfoques posibles

1. **Adoptar un harness externo completo (p. ej. OpenHands o Aider sin orquestador propio):** descartado como única vía porque rompería la integración nativa con la privacidad Búnker, la memoria declarativa, el coordinador CPU y la interfaz web de 10 fases de GuarIdA.
2. **Arquitectura híbrida modular (Enfoque elegido):** GuarIdA actúa como **orquestador y guardián de seguridad**, implementando de forma nativa las habilidades ligeras (edición `SEARCH/REPLACE`, Git local, SQLite solo lectura, terminal acotada) y conectándose vía **cliente MCP estándar** a capacidades pesadas opcionales (`playwright-mcp`, `docling-mcp`, `desktop-commander`, `microsandbox`).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:**
  1. Abrir un ADR de arquitectura de **Cliente/Hub MCP y Permisos de Herramientas** en `orquestador_agentes.py` y Fase 7/9.
  2. Priorizar la primera oleada nativa sin nuevas dependencias pesadas: Terminal controlada en 3 niveles + edición por parches `SEARCH/REPLACE` + SQLite solo lectura + Git local.
  3. Añadir perfiles de habilidades (*Solo lectura*, *Desarrollador*, *Investigador Web*) para no saturar la ventana de contexto de modelos locales.
- **Referencias vinculadas:**
  - Ideas relacionadas: [`IDEA-012`](../IMPLEMENTADAS/IDEA-012-evolucion-grafo-ast-y-mcp-estilo-codegraph.md), [`IDEA-013`](IDEA-013-navegacion-web-playwright-mcp.md).
  - Módulos relacionados: `src/guarida_manager/orquestador_agentes.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/security/sanitizer.py`.
