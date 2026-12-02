# Arquitectura Técnica de GuarIdA

> **Propósito:** Visión global de capas, flujo operativo del asistente web de 10 fases, dependencias internas y esquema de persistencia local de **GuarIdA**.

---

## 1. Capas del Sistema

GuarIdA está diseñado como un sistema modular **100 % local y offline-first** en Python (`src/guarida_manager/`), sin dependencias de servicios en la nube para inferencia o indexación:

```mermaid
flowchart TD
    UI["Interfaz Web SPA (10 Fases) / CLI\nsrc/guarida_manager/web/static/ + menu.py"]
    WEB["Servidor HTTP & API REST\nsrc/guarida_manager/web/server.py + tunnel.py"]
    CORE["Núcleo, Config, Roles y Seguridad\ncore.py + roles/ + security/ + telemetry.py"]
    HW["Detección de Hardware y VRAM\nhardware/ + verificar_vram.py"]
    DL["Aprovisionamiento Seguro & GGUF\ndownloader/models.py + downloader/engine.py"]
    TUN["Afinamiento Empírico & Embeddings\ntuning/bateria.py + scoring.py + comparator.py"]
    ENG["Motor llama.cpp + Caché KV\nengine/server.py + client.py + cache.py"]
    RAG["Proyectos, Grafo AST, RAG & Memoria\nprojects/proyectos.py + arbol_nodos.py + indice_hibrido.py"]
    DB[("SQLite Local (datos/)\nconfig.db | proyecto_grafo.db | sesiones_chat.db")]

    UI <--> WEB
    WEB --> CORE
    WEB --> HW
    WEB --> DL
    WEB --> TUN
    WEB --> ENG
    WEB --> RAG
    TUN --> ENG
    RAG --> ENG
    CORE --> DB
    DL --> DB
    TUN --> DB
    RAG --> DB
```

---

## 2. Flujo Operativo: El Libro Web de 10 Fases

La interfaz principal (`web/static/index.html` y `web/static/app.js`) guía al usuario paso a paso mediante una arquitectura de "libro interactivo" de 10 fases sincronizada con `ControladorWebGuarida` (`web/server.py`):

| Fase | Nombre en Interfaz | Responsabilidad Técnica | Endpoints Clave |
| :--- | :--- | :--- | :--- |
| **1** | Hardware y Sistema | Auditoría de CPU, RAM, GPU, VRAM real y mantenimiento automático de GGUF dañados al arranque | `GET /api/hardware`, `GET /api/estado`, `POST /api/limpiar_modelos` |
| **2** | Selección de Modelos | Catálogo GGUF por rol (`general`, `codigo`, `rapido`, `razonamiento`, `embedding`, `vision`), selección activa | `GET /api/modelos`, `POST /api/seleccionar_modelo` |
| **3** | Descargas | Cola asíncrona multi-modelo con reintentos, verificación `Content-Length`, SHA-256 y barra global de velocidad/ETA | `POST /api/descargar`, `GET /api/descargas/estado` |
| **4** | Tests y Calibración | Calibración empírica multi-objetivo generativa (`calidad_json`, `edicion_codigo`, `precision_factual`) y tests automáticos de embeddings RAG | `POST /api/calibrar`, `POST /api/tests_embeddings`, `GET /api/calibracion/estado` |
| **5** | Comparativa de Modelos | Ranking comparativo reproducible entre modelos locales y selección automática del ganador | `POST /api/comparar`, `GET /api/comparativa` |
| **6** | RAG y Proyectos | Indexación de repositorios locales, árbol de nodos AST, búsqueda híbrida BM25 + coseno y reranking | `POST /api/proyectos/*`, `POST /api/rag/buscar` |
| **7** | Privacidad y Búnker | Gestión de bóveda de secretos, sanitización de prompts, auditoría offline y firmas postcuánticas | `GET /api/seguridad/*`, `POST /api/seguridad/*` |
| **8** | Memoria | Cola de contexto adaptativo, destilación de memoria de sesión y compresión BPE | `GET /api/memoria/*`, `POST /api/memoria/*` |
| **9** | Chat y Trabajo | Inferencia streaming SSE con slots KV reutilizables, soporte de herramientas y contexto RAG | `POST /api/chat`, `GET /api/sesiones` |
| **10** | Acceso Remoto / Túnel | Exposición segura opcional mediante túnel controlado por contraseña/PIN local | `POST /api/tunel/iniciar`, `POST /api/tunel/detener` |

---

## 3. Persistencia Local (`datos/`)

Toda la persistencia de GuarIdA reside en bases de datos SQLite bajo `datos/` (excluidas de Git en `.gitignore`):

1. **`datos/config.db`** (`core.py`):
   - `hardware_snapshot`: perfil detectado de CPU, RAM, GPU y VRAM.
   - `modelos`: estado de descarga, ruta local, tamaño real e integridad de cada modelo GGUF.
   - `configuraciones_optimas`: parámetros calibrados por modelo y objetivo (`n_gpu_layers`, `n_ctx`, `n_batch`, `tok_s_medido`, `exito`, puntuación).
   - `estado_sistema`: preferencia de idioma (`es`/`en`/`sv`), selección de modelos activos por rol, parámetros del usuario.
2. **`datos/proyecto_grafo.db`** (`projects/arbol_nodos.py` y `projects/proyectos.py`):
   - Nodos AST persistentes (`proyecto_nodos`), relaciones de dependencia/llamadas, hashes de archivo para reindexación incremental, chunks y embeddings asociados.
3. **`datos/sesiones_chat.db`** (`web/server.py` / `projects/`):
   - Historial de conversaciones, sesiones, memorias destiladas por proyecto y resúmenes de contexto.

---

## 4. Transparencia Operativa y Mantenimiento Automático

- **Consola de logs categorizados en vivo:** `ControladorWebGuarida` emite eventos clasificados (`[SISTEMA]`, `[HARDWARE]`, `[CONFIG]`, `[FASE]`, `[DESCARGA]`, `[MOTOR]`, `[TESTS]`, `[RAG]`, `[MEMORIA]`, `[PRIVACIDAD]`, `[LIMPIEZA]`, `[TUNEL]`, `[CHAT]`, `[ERROR]`, `[MANTENIMIENTO]`) consumidos por el panel de consola web y CLI.
- **Mantenimiento GGUF al inicio:** Al arrancar GuarIdA (`iniciar_servidor_web` y `menu.py`), `limpiar_archivos_modelos_danados()` inspecciona `datos/modelos/`, elimina descargas truncadas (`*.part` huérfanos y GGUF con cabecera/tensores incompletos según `validar_integridad_gguf_estricta`) y resetea los registros huérfanos en `config.db`.
