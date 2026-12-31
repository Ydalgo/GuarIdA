# GuarIdA

> **IA local offline para desarrollo.** Un agente de programación que corre en tu máquina, sin internet, sin telemetría, con permisos por rol aplicados fuera del modelo.
>
> **Transparencia (*Vibecoding*):** GuarIdA es un proyecto de *vibecoding* construido mediante programación asistida por Inteligencia Artificial, guiado por diseño, revisión humana, pruebas unitarias automatizadas y auditorías de seguridad.

[![Licencia: EUPL-1.2 OR AGPL-3.0-only](https://img.shields.io/badge/License-EUPL--1.2%20OR%20AGPL--3.0--only-blue.svg)](LICENSING.md)
[![DCO](https://img.shields.io/badge/DCO-1.1-blue.svg)](DCO)
![Estado](https://img.shields.io/badge/estado-Libro%20Web%2010%20Fases%20%2B%20OpenCode-brightgreen)
![Plataforma](https://img.shields.io/badge/plataforma-Linux%20%7C%20Windows-lightgrey)
[![Invítame a un café](https://img.shields.io/badge/%E2%98%95%20Inv%C3%ADtame%20a%20un%20caf%C3%A9-PayPal-00457C?logo=paypal&logoColor=white)](https://paypal.me/ydalgo)

---

## Índice

- [Descargas y Versiones en GitHub](#descargas-y-versiones-en-github)
- [De dónde viene el proyecto](#de-dónde-viene-el-proyecto)
- [El nombre](#el-nombre)
- [Qué es y qué no es](#qué-es-y-qué-no-es)
- [Primer enfoque: programación](#primer-enfoque-programación)
- [Estado actual](#estado-actual)
- [Hoja de ruta y Roadmap Vivo](#hoja-de-ruta-y-roadmap-vivo)
- [Líneas de evolución integradas](#líneas-de-evolución-integradas)
- [Instalación y Uso](#instalación-y-uso)
- [Estructura del proyecto y rutas](#estructura-del-proyecto-y-rutas)
- [Licencia](#licencia)
- [Créditos y Agradecimientos](#créditos-y-agradecimientos)
- [Invítame a un café](#invítame-a-un-café)

---

## Descargas y Versiones en GitHub

En la sección **Releases** de GitHub y en el repositorio dispones de **tres formatos** según tu necesidad. Ninguno requiere tener Python instalado previamente en el equipo:

| Versión | Archivo en GitHub | Qué incluye | Cuándo usarla |
|---|---|---|---|
| **A. Portable (Todo preparado)** | `GuarIdA-Portable-win64-vX.Y.Z.zip` *(Releases)* | Código + Python embebido (`runtime/`) + dependencias + herramientas (`llama-server`, `MinGit`, `ripgrep` en `datos/bin/`). | **Recomendada en Windows 10/11.** Descomprimir y doble clic en `Iniciar_GuarIdA.bat` o `Iniciar_Web.bat`. |
| **B. Desde cero (Código fuente)** | `git clone` o `Source code (zip)` | Solo código fuente y scripts de instalación (`Instalar_Desde_Cero.bat` / `instalar_desde_cero.sh`). | Para compilar/descargar todo desde el principio en **Windows, Linux o macOS** (los scripts descargan Python portable, dependencias y herramientas). |
| **C. Instalador MSI Offline** | `GuarIdA-Offline-Setup-x64-vX.Y.Z.msi` *(Releases)* | Todo el paquete preparado dentro de un instalador nativo de Windows sin conexión. | Para instalar en equipos Windows sin internet (crea accesos directos en Menú Inicio y Escritorio en `%LocalAppData%\Programs\GuarIdA`). |

> **Nota sobre modelos `.gguf`:** Debido al límite de 2 GB por archivo en GitHub Releases, los modelos de IA no van incluidos en el `.zip` ni en el `.msi`. Puedes descargarlos una sola vez desde el propio menú de GuarIdA o copiar tus archivos `.gguf` a la carpeta `datos/models/`.

---

## De dónde viene el proyecto

GuarIdA nace de un proyecto anterior basado en KoboldCpp que quedó en *stand-by* porque se estaba centrando demasiado esfuerzo en la interfaz y dejando de lado lo básico. En lugar de seguir parcheando, se vuelve al punto 0 con la experiencia ya adquirida.

El problema de fondo: la IA se ha democratizado con un éxito enorme, pero conforme ha crecido en potencia y conocimiento han aparecido nuevos problemas — déficit de stock y subida de precios en RAM, NVMe de quinta generación y, sobre todo, GPUs capaces de mover modelos con soltura. Cualquier usuario doméstico, pequeño empresario o autónomo puede usar IA por Internet, pero a costa de perder **control y privacidad**. Y eso no es un problema menor.

## El nombre

*GuarIdA* parece esconderse, pero debe leerse con una mirada más amplia. Una guarida es un sitio protegido: puede ser cualquier cosa, y en nuestro caso es **cualquier hardware doméstico**, con sus gráficas integradas. El proyecto está pensado para ordenadores modernos que puedan comprarse o ampliarse ligeramente para IA local y offline. Nadie debería saber qué pasa en nuestra guarida, qué documentos compartimos ni qué se habla en ella.

## Qué es y qué no es

- **No** nace con la intención de ser un software cerrado ni un asistente en la nube.
- **Sí** es, en esta primera etapa, una serie de programas y configuraciones para democratizar las IAs locales offline en hardware modesto.
- Quizás tarde, pero lo tendremos tarde y controlado. Quizás sea lento, pero es *nuestro* lento. El objetivo es un producto eficaz, aunque no sea el más rápido.

## Primer enfoque: programación

El primer dominio es la programación. Cualquier modelo en la nube tendrá mejores resultados y será mucho más rápido; no es el deseo del proyecto competir en esos parámetros. Se compite en **seguridad, privacidad y capacidad de uso en cualquier situación**, incluso sin conexión. Solo se necesita el sistema operativo, el hardware y un punto de luz que alimente ese PC modesto.

## Estado actual

El proyecto está enfocado en exprimir hardware doméstico real (APUs, gráficas integradas de portátiles o GPUs modestas), funcionando 100 % en local y sin conexión a internet tras el aprovisionamiento inicial. Todo el desarrollo reciente está consolidado en `main` (`src/`):

- **Evaluación `v2_estricta` y Postmortem transparente de `v1` ([ADR-073](docs/DECISIONES/ADR-073-evaluacion-v2-estricta-y-migracion-segura.md)):** las baterías iniciales (`v1`) sufrían efecto techo (1 caso por especialidad, texto fijo memorizable y umbrales permisivos que otorgaban `100 %` a modelos de `0.4 GB`). En lugar de ocultar el fallo, se documentó íntegramente en [ADR-073](docs/DECISIONES/ADR-073-evaluacion-v2-estricta-y-migracion-segura.md), se archivaron los datos `v1` sin migrar ningún valor dudoso y se rediseñó desde cero `evaluacion_v2/` (`datos/evaluacion_v2.db`): **escalera L1→L10 parametrizada por seed**, multi-seed con penalización de estabilidad (`pass^k`), `16` especialidades técnicas + `10` creativas (con Elo ciego) + `9` suites multimodales, **CAM v2** con hold-out ciego, **Embeddings v2** con hard-negatives/negación y **Meta-Auditor automático** (6 atacantes tontos `<= 15/100`).
- **Búnker de 3 estados (`cerrado` / `autorizable` / `abierto`) y seguridad endurecida:** aislamiento 100 % offline por defecto, modo **`autorizable`** que solicita confirmación explícita puntual antes de cualquier acción de red y vuelve a cerrarse automáticamente en `finally:`, autoactualizador con verificación Git blob SHA-1 y rollback, `trust_remote_code=False`, protección contra *path traversal*, `EvaluadorCapacidades` *fail-closed* y cifrado AEAD AES-256-GCM + `scrypt`.
- **Diagnóstico real, telemetría honesta y optimización GPU/SO:** detección de CPU/RAM/VRAM/GTT compartida con caché TTL, VRAM usada real (sin estimaciones falsas), lector térmico persistente sin *spawns* repetidos, EcoQoS en pausas térmicas y optimizador reversible de controladores GPU (`gpu_driver_optimizer.py`).
- **Motores `llama-server` dinámico + especializados multimodales:** descubrimiento automático de flags desde `--help` real (`adaptador_dinamico.py`), cuarentena de flags incompatibles, auto-emparejado `--mmproj`, bloqueo preventivo de arquitecturas no-`llama` y descarga/barrido HW/tests dedicados para **`stable-diffusion.cpp`**, **`llama-mllama`**, **`asr-dedicado`** y **`ocr-dedicado`** directamente desde Fase 1 Herramientas y Fase 2.
- **Libro Web interactivo + Contexto Adaptativo, AST, RAG Vectorial real y Agentes:** búsqueda híbrida BM25 + vectorial (`float32`/`int8`/Python), caché KV con compactación y expulsión segura, integración **OpenCode (`ADR-020`)**, persistencia segregada en SQLite (`datos/`) y orquestador multi-agente en `git worktree` aislado con auditoría de secretos y exportación de parches.

<details>
<summary>Histórico: comparativa previa de inferencia (fase inicial del proyecto)</summary>

Datos de rendimiento medidos en pruebas iniciales previas con APU/Vulkan:

| Caso | KoboldCpp Vulkan | llama.cpp CPU | llama.cpp Vulkan |
|---|---:|---:|---:|
| Generar función | 13,05 t/s | 7,51 t/s | 11,99 t/s |
| Corregir bug | 12,01 t/s | 8,20 t/s | 13,01 t/s |
| Explicar código | 10,50 t/s | 6,89 t/s | 12,68 t/s |
| Contexto largo | 0,53 t/s | 0,11 t/s | **0,80 t/s** |

Conclusiones de la comparativa:
- `llama-server` Vulkan rinde mejor en contextos largos, que es lo que devora un agente con iteraciones sucesivas.
- No delegar seguridad en el modelo: la seguridad la gestiona el arnés del sistema, no el prompt.
</details>

## Hoja de ruta y Roadmap Vivo

> Consulta el mapa operativo detallado y actualizado en **[docs/ROADMAP.md](docs/ROADMAP.md)**.

- [x] **Base de hardware, diagnóstico, SQLite segregado y aprovisionamiento offline** (`ADR-001`–`005`, `ADR-008`).
- [x] **Motor `llama-server b12823`, Afinador Empírico Universal y Estudio de Inferencia** (`ADR-006`–`007`, `ADR-013`–`014`, `ADR-016`).
- [x] **AST, BPE, RAG Híbrido, Grafo Recursivo, Contexto Adaptativo M1–M4 y Memoria L1** (`ADR-009`–`012`, `ADR-015`).
- [x] **Libro Web de 10 Fases, Mantenimiento GGUF al arranque y Tests Automáticos de Embeddings** (`ADR-018`).
- [x] **Migración a `src/`, Gobernanza Documental, OpenCode (`ADR-020`) y Coordinador CPU (`ADR-017`)** (`ADR-017`, `ADR-019`, `ADR-020`).
- [x] **Orquestador Multi-Agente en Fase 9** (`Coder` / `Tester` / `Reviewer` en `git worktree` aislados, [ADR-021](docs/DECISIONES/ADR-021-orquestador-multi-agente-worktree.md) · [IDEA-005](docs/IDEAS/IMPLEMENTADAS/IDEA-005-orquestador-multi-agente-fase9.md)).
- [x] **Alineación `binarios/`/`compilaciones/`, Sub-etapa A/B y Cuantización `int8`** (`ADR-022`–`024`, `IDEA-010`, `IDEA-002`, `IDEA-004`).
- [ ] **En curso / Próximo:** validación manual en vivo con `llama-server b12823` + OpenCode + Orquestador Multi-Agente, y ejecución de [IDEA-003](docs/IDEAS/PLANIFICADAS/IDEA-003-medicion-perfiles-cd-gpu-dedicada.md) cuando se disponga de GPU dedicada.

## Líneas de evolución integradas

Todas las ramas históricas de estudio y diseño han sido consolidadas en `main` para mantener una única línea estable y trazable:

| Línea / Carpeta | Documentación en `main` | Estado | Propósito |
|---|---|---|---|
| **Rama principal `main`** | [docs/ROADMAP.md](docs/ROADMAP.md) · [docs/README.md](docs/README.md) | Activa (única rama) | Código fuente en `src/`, libro web de 10 fases, afinador, RAG/AST, OpenCode y Coordinador CPU. |
| **Estudio de Inferencia** | [docs/estudio_inferencia/README.md](docs/estudio_inferencia/README.md) | Integrada (`ADR-014`) | Benchmarks empíricos `N0/N1` que consolidaron `llama-server b12823` frente a alternativas. |
| **Visión Futura** | [docs/VISION_FUTURA/README.md](docs/VISION_FUTURA/README.md) | Integrada (`Fase 5+`) | Aprendizaje adaptativo local (memoria procedimental, LoRA) y red de agentes multimodales. |

## Instalación y Uso

### Opción A: Versión Portable (Windows 11 / Win64, sin instalar nada)
1. Descarga `GuarIdA-Portable-win64-vX.Y.Z.zip` desde **Releases** y descomprímelo en cualquier carpeta.
2. Haz doble clic en:
   - `Iniciar_GuarIdA.bat` para abrir el menú interactivo en terminal.
   - `Iniciar_Web.bat` para abrir la interfaz web local.

### Opción B: Desde cero (Windows, Linux y macOS — no requiere Python previo)
1. Clona o descarga el código fuente:
   ```bash
   git clone git@github.com:Ydalgo/GuarIdA.git
   cd GuarIdA
   ```
2. Ejecuta el instalador automático según tu sistema operativo (descarga Python embebido en `runtime/`, instala dependencias y descarga `llama-server`, `git` y `ripgrep` en `datos/bin/`):
   - **Windows:** doble clic en `Instalar.bat` (o directamente `Iniciar_Web.bat` / `Iniciar_GuarIdA.bat`).
   - **Linux / macOS:**
     ```bash
     chmod +x herramientas/linux/*.sh
     ./herramientas/linux/instalar_unix.sh
     ./herramientas/linux/iniciar_web.sh   # o ./herramientas/linux/iniciar_guarida.sh
     ```

### Opción C: Generar o publicar el `.zip` portable, `.msi` offline y Docker (GHCR)
Al hacer push de un tag `v*` (por ejemplo `git tag v0.2.0 && git push origin v0.2.0`), el workflow [release.yml](.github/workflows/release.yml) ejecuta los tests, compila `GuarIdA-Portable-win64` + `GuarIdA-Offline-Setup-x64.msi` + `SHA256SUMS.txt` para **GitHub Releases**, y publica la imagen Docker en **GitHub Packages (`ghcr.io/ydalgo/guarida`)**.

En local también puedes construir los paquetes manualmente:
```powershell
# 1. Generar GuarIdA-Portable-win64-vX.Y.Z.zip en dist\
powershell -ExecutionPolicy Bypass -File scripts\crear_portable_win64.ps1

# 2. Generar GuarIdA-Offline-Setup-x64-vX.Y.Z.msi en dist\ (requiere WiX Toolset: dotnet tool install --global wix)
powershell -ExecutionPolicy Bypass -File scripts\crear_msi_offline.ps1
```

### GuarIdA como servicio (Red local, Docker y acceso desde Internet)
- **Red local (Wi-Fi / LAN):** ejecuta `Iniciar_Servicio.bat` (Windows) o `./iniciar_servicio.sh` (Linux/macOS) para escuchar en `0.0.0.0:8080` y acceder desde móviles o tablets con la IP local mostrada en consola.
- **Desde Internet sin abrir puertos ni dominio:** pulsa **Acceso Remoto** en la barra superior de la web o arranca con `--remoto` (`Iniciar_Servicio.bat --remoto`). Usa `cloudflared` (Apache-2.0, gratuito) y protege el acceso con un código aleatorio.
- **Docker / GitHub Packages:**
  ```bash
  docker compose up -d
  ```

## Estructura del proyecto y rutas

```text
GuarIdA/
├── Iniciar_GuarIdA.bat / Iniciar_Web.bat / Iniciar_Servicio.bat   # Arranque CLI, Web y servicio (usan runtime/ embebido)
├── Instalar.bat
├── src/                                       # Código fuente versionado
│   ├── main.py
│   └── guarida_manager/                       # Paquete principal
├── tests/                                     # Suite de pruebas
├── herramientas/                              # Instaladores, benchmarks y generadores de Release (.zip / .msi)
├── configuracion/                             # pyproject.toml y configuración de empaquetado
├── servidor/                                  # Dockerfile y docker-compose
├── docs/                                      # Documentación técnica estándar (ver docs/README.md)
├── runtime/                                   # Python embebido + dependencias (ignorado en Git)
└── datos/                                     # Modo portable: bin/, models/, logs/, *.db, config.json (ignorado en Git)
```

**Resolución de rutas (`DIRECTORIO_RAIZ_GUARIDA`):**
1. Si existe la variable de entorno `GUARIDA_HOME`, se usa esa ruta.
2. Si existe `.portable`, `runtime/` o `datos/` en la raíz del proyecto (**modo portable**), todo se guarda dentro de `datos/`.
3. En instalaciones globales con `pip`, se usa `~/.guarida`.

### Uso avanzado (Entorno de desarrollo con Python del sistema)
Si prefieres usar tu propio Python 3.10+ del sistema en lugar del runtime embebido:
```bash
pip install -e .
python src/main.py
```

### 3. Comandos directos por submódulo
Si prefieres ejecutar una función específica sin pasar por el menú interactivo:

- **Diagnóstico del Hardware (CPU, RAM, GPU, hash SHA-256):**
  ```bash
  python -m guarida_manager.hardware
  ```

- **Prueba de Asignación y Estrés Real de Memoria (GPU VRAM + RAM):**
  ```bash
  python -m guarida_manager.memory_probe
  ```

- **Estado de Caché y Base de Datos (SQLite local):**
  ```bash
  python -m guarida_manager.cache
  ```

- **Catálogo de Modelos y Auditoría Legal (EU AI Act):**
  ```bash
  python -m guarida_manager.downloader.models
  ```

- **Comparador de Cuantizaciones y Memoria de Contexto:**
  ```bash
  python -m guarida_manager.comparator
  ```

- **Estado y Descarga de Herramientas del Búnker (llama-server, git, ripgrep):**
  ```bash
  python -m guarida_manager.downloader.tools
  ```

- **Aprovisionamiento Único del Búnker (Setup 100% Offline):**
  ```bash
  python -m guarida_manager.downloader.provisioning
  ```

- **Ejecutar Suite de Pruebas Unitarias:**
  ```bash
  python -m unittest discover tests
  ```

### 4. Separación de roles (ahorro de memoria y tokens)
En vez de cargar un modelo gigante para todo, dividimos las tareas:
- **Chat / Interacción:** Modelo ligero y rápido en español (ej. Qwen2.5-3B) para entenderte y coordinar sin ensuciar la ventana de contexto con bloques de código.
- **Coder:** Modelo técnico especializado en código y parches diff (ej. Qwen2.5-Coder-7B en Q4 o Q3).
- **Embeddings:** Vectorización de código y árboles sintácticos (ej. BGE-M3 o Nomic Embed) para buscar rápido en el repositorio sin enviar archivos enteros al modelo.
- **Sin Censura / Desalineado (Opcional):** Modelos sin filtros para auditorías de seguridad y pentesting local.

### 5. Memoria de afinamiento en hardware
Afinar un modelo en hardware modesto lleva tiempo. Cuando encontramos el punto dulce de capas GPU (`n_gpu_layers`), contexto y memoria, se guarda en `guarida.db`:
- Si borras un archivo `.gguf` de 8 GB para hacer hueco en el disco, **la configuración afinada se queda guardada**.
- Si vuelves a descargar ese modelo en el futuro, el búnker ya sabe exactamente cómo correrlo en tu máquina sin tener que repetir pruebas.

### 6. Herramientas portables
El agente funciona desconectado gracias a herramientas locales (detecta las del sistema o las descarga en su carpeta):
- **`llama-server`:** El motor de inferencia con soporte Vulkan/CPU.
- **`git`:** Para crear ramas y *worktrees* aislados donde el agente prueba los parches sin tocar tu código principal.
- **`ripgrep` (`rg`):** Para buscar en el código en milisegundos en vez de devorar tokens indexando archivos enteros.

### 7. Auditoría legal y normativa (EU AI Act)
Para saber qué metemos en la máquina, el catálogo revisa licencias y datos de entrenamiento según la ley europea de IA (Reglamento UE 2024/1689):
- Muestra el estado legal y las fuentes públicas de entrenamiento.
- **Es informativo, no restrictivo:** te avisa de la situación legal del modelo, pero no te impide usar lo que quieras en tu máquina.

### 8. Seguridad y cifrado
El estado del búnker y los datos locales se aseguran con derivación SHAKE-256 / SHA3 y comprobaciones HMAC para evitar manipulaciones locales.

### 9. Afinador Empírico, Punto Dulce y Árbol de Nodos AST (Compresión BPE + KV Cache)
Sistema automatizado para encontrar el **Punto Dulce** de cualquier modelo sobre el hardware local y acelerar la inferencia de código mediante poda sintáctica AST:
- **Descubrimiento de capacidades:** Detección dinámica de flags de `llama-server` y `llama-bench`.
- **Búsqueda por etapas con guardado progresivo en SQLite:** Exploración guiada ($ngl \to threads \to batch/ubatch/poll \to kv/fa \to spec/cache\text{-}ram/reasoning \to ctx$) que parte de una Base Universal empírica, valida objetivamente todas las opciones compatibles en el hardware de cada usuario, persiste la mejor configuración en `configuraciones_optimas` y `bench_configs`, y genera un informe explicativo en lenguaje sencillo (`GeneradorInformesTuning`).
- **Árbol de Nodos AST + Compresión BPE + Búsqueda Híbrida RRF (`guarida_manager/arbol_nodos.py`):** Descompone archivos de código en nodos sintácticos (`MODULO`, `CLASE`, `FUNCION`, `METODO`), indexa embeddings con caché `SHA-256`, fusiona similitud coseno con símbolos AST (RRF) y construye un esqueleto minificado consciente de BPE reutilizando la caché KV (`cache_prompt=True`).
- **Resultados empíricos medidos en Intel Core i5-1135G7 + Iris Xe (`qwen2.5-coder-7b` + `nomic-embed-text-v1.5`):**
  - **Ahorro de tokens:** de `629` a `164 tokens` (**73.93% de ahorro / `3.84x` menos tokens**).
  - **Aceleración (Speedup):** latencia reducida de `8363 ms` a `3193 ms` (**`2.62x` más rápido**).
  - **Calidad técnica:** incremento del `75.0%` al **`87.5%`** al eliminar ruido contextual.
- **Uso vía CLI:**
  ```bash
  python -m guarida_manager.tuning --modelo qwen2.5-coder-7b-q4 --perfil rapido --objetivo coder_ast
  ```

### 10. Proyectos y chat con tu repositorio (RAG 100% local)
Menú principal → `[7] Proyectos y Documentos`:
- **Proyectos:** registra una carpeta (código y/o documentación). Se indexa al abrir el chat: Python por árbol AST; Markdown/texto por fragmentos de ~256 tokens; JS/TS/Go/Rust/Java/C/C++ por definiciones.
- **Indexación incremental:** los embeddings se guardan en `guarida.db` (clave = modelo + SHA-256 del texto); reindexar solo vectoriza lo nuevo o modificado.
- **Búsqueda:** Reciprocal Rank Fusion (coseno + coincidencia léxica de identificadores). Sin servidor de embeddings degrada a ranking léxico, avisando.
- **Citas:** cada respuesta lista `archivo:líneas` de las fuentes usadas. El contexto recuperado solo viaja en el turno actual para no inflar la ventana.
- **Sesiones:** los chats se guardan por proyecto y se pueden reanudar.
- **Seguridad:** no se indexan `.env*`, claves (`*.pem`, `*.key`, `id_rsa*`), `*.db`, modelos, enlaces simbólicos, rutas fuera del proyecto ni archivos > 1 MB.

### 11. Documentación, Gobernanza y Decisiones de Arquitectura (ADRs)

Todo cambio en GuarIdA se rige de forma obligatoria por [`AGENTS.md`](AGENTS.md) y queda trazado mediante las plantillas oficiales en [`docs/PLANTILLAS/`](docs/PLANTILLAS/README.md) dentro del centro documental [`docs/README.md`](docs/README.md) (`ROADMAP.md`, `ARQUITECTURA.md`, `HISTORIAL/CHANGELOG.md`, `DECISIONES/`, `MODULOS/`, `ALGORITMOS/`, `PRUEBAS/`, `IDEAS/` y `VISION_FUTURA/`):

- [ADR-001: Arquitectura Base y Gestor de Inferencia Local](docs/DECISIONES/ADR-001-arquitectura-base-fase-1.md)
- [ADR-002: Verificación Empírica y Prueba de Estrés de Memoria GPU/GTT](docs/DECISIONES/ADR-002-verificacion-empirica-memoria-gpu.md)
- [ADR-003: Aprovisionamiento Único Offline, Gobernanza Regional y Seguridad Postcuántica](docs/DECISIONES/ADR-003-aprovisionamiento-offline-gobernanza-postcuantica.md)
- [ADR-004: Arquitectura Multi-Rol Especializada, Aprovisionamiento Flexible y Comparador de Cuantizaciones](docs/DECISIONES/ADR-004-arquitectura-multi-rol-aprovisionamiento-flexible.md)
- [ADR-005: Persistencia de Perfiles de Afinamiento Óptimo y Ecosistema de Herramientas Portables](docs/DECISIONES/ADR-005-persistencia-afinamiento-optimo-y-herramientas-bunker.md)
- [ADR-006: Motor de Inferencia Local y Control de Procesos](docs/DECISIONES/ADR-006-motor-inferencia-local-y-control-de-procesos.md)
- [ADR-007: Afinamiento Empírico y Benchmarking Reproducible](docs/DECISIONES/ADR-007-afinamiento-empirico-y-benchmarking-reproducible.md)
- [ADR-008: Adopción Selectiva de Capacidades Maya (Inspección GGUF, Caché y Telemetría)](docs/DECISIONES/ADR-008-adopcion-capacidades-maya-inspeccion-gguf-cache-y-telemetria.md)
- [ADR-009: Árbol de Nodos AST, Compresión BPE, Búsqueda Híbrida RRF y Comparativa Cara a Cara](docs/DECISIONES/ADR-009-arbol-nodos-ast-compresion-bpe-y-comparativa-modelos.md)
- [ADR-010: Optimizaciones Avanzadas de Inferencia, Subsistema de Proyectos y RAG de Repositorio Local](docs/DECISIONES/ADR-010-optimizaciones-motor-proyectos-y-rag-repositorio.md)
- [ADR-011: Correcciones de Auditoría del RAG de Proyectos (Fase 3)](docs/DECISIONES/ADR-011-correcciones-auditoria-rag-proyectos.md)
- [ADR-012: Persistencia de Grafo AST y VLM](docs/DECISIONES/ADR-012-arquitectura-persistencia-grafo-ast-y-vlm.md)
- [ADR-013: Estudio de Arquitectura de Inferencia](docs/DECISIONES/ADR-013-estudio-arquitectura-inferencia.md)
- [ADR-014: Optimización del Motor de Inferencia (N0 y N1)](docs/DECISIONES/ADR-014-optimizacion-motor-inferencia-n0-n1.md)
- [ADR-015: Optimización Adaptativa de Contexto y Memoria (*Context Cache Awareness*)](docs/DECISIONES/ADR-015-optimizacion-adaptativa-contexto-y-memoria.md)
- [ADR-016: Afinamiento Universal Empírico y Explicación para Usuario No Avanzado](docs/DECISIONES/ADR-016-afinamiento-universal-empirico-y-explicacion-usuario.md)
- [ADR-017: Adopción Selectiva de Técnicas de `llm.asm` y Coordinador CPU Ultraligero](docs/DECISIONES/ADR-017-adopcion-selectiva-llm-asm-y-coordinador-cpu.md)
- [ADR-018: Libro Web de 10 Fases, Mantenimiento Automático GGUF y Tests Automáticos de Embeddings](docs/DECISIONES/ADR-018-libro-10-fases-mantenimiento-gguf-y-tests-embeddings.md)
- [ADR-019: Migración del código fuente de `app/` a `src/` y Estándar de Estructura](docs/DECISIONES/ADR-019-migracion-app-a-src-y-estandar-de-estructura.md)
- [ADR-020: Integración Automatizada de OpenCode con el Servidor de Modelos de GuarIdA](docs/DECISIONES/ADR-020-integracion-automatizada-opencode.md)

## Licencia

<p>
  <a href="https://eupl.eu/"><img src="recursos/licencias/eupl.png" alt="EUPL v. 1.2" height="32" /></a>
  <a href="https://www.gnu.org/licenses/agpl-3.0.html"><img src="recursos/licencias/agplv3.png" alt="GNU AGPLv3" height="32" /></a>
</p>

GuarIdA se distribuye bajo **doble licencia libre disyuntiva** sobre una unica base de codigo: puedes elegir **[EUPL-1.2](LICENSES/EUPL-1.2.txt)** (*European Union Public Licence v. 1.2*, promovida por la Comision Europea) o **[AGPL-3.0-only](LICENSES/AGPL-3.0-only.txt)** (*GNU Affero General Public License v3.0*, estrictamente version 3):

```text
SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
```

Ambas opciones garantizan las libertades del software libre e incluyen obligaciones respecto a la comunicacion/interaccion por red, diferenciandose en su regimen de compatibilidad e interoperabilidad. Todas las contribuciones aceptadas se incorporan bajo ambas licencias y requieren certificacion **[DCO 1.1](DCO)** (`Signed-off-by`).

Consulta [LICENSING.md](LICENSING.md), [CONTRIBUTING.md](CONTRIBUTING.md), [LICENSE](LICENSE), [REUSE.toml](REUSE.toml) y [EUPL [European Union Public Licence]](https://eupl.eu/) (para consultar la EUPL en más idiomas) para el detalle completo.

---

## Créditos y Agradecimientos

**GuarIdA es un proyecto de *vibecoding***: nace y evoluciona mediante desarrollo asistido por Inteligencia Artificial, guiado por diseño humano, pruebas automatizadas y auditorías de seguridad continuas.

Nada de esto existiría sin el trabajo abierto de comunidades, mantenedores y proyectos que permiten ejecutar IA en local con privacidad real:

### Plataforma, Control de Versiones y Empaquetado
- **GitHub:** Por ofrecer de forma gratuita el hogar del repositorio, la gestión de *Issues*, las *Releases* y el espacio de colaboración abierta.
- **Git y MinGit:** Por el control de versiones distribuido y los *worktrees* aislados que permiten a los agentes trabajar sin poner en riesgo la rama principal.
- **Docker:** Por facilitar entornos reproducibles y aislados mediante `Dockerfile` y `docker-compose.yml`.
- **Empaquetado y lanzadores:** **Python embebido**, **`setuptools`**, **WiX Toolset** (instalador MSI offline), **Batch (`.bat`)**, **PowerShell** y **Shell** por hacer posible que GuarIdA arranque en Windows y Linux sin configuraciones previas complejas.

### Motores de Inferencia, Modelos y Herramientas del Búnker
- **llama.cpp (`llama-server` y `llama-bench`) y el formato GGUF:** Por democratizar la inferencia local en CPU y GPU domésticas.
- **OpenVINO (`optimum-intel`) y PyTorch:** Por la aceleración local de modelos en formato Safetensors.
- **OpenCode:** Por la integración fluida de asistencia de programación conectada al servidor local de GuarIdA.
- **ripgrep, ast-grep (Tree-sitter), cloudflared y GitHub Token Manager:** Por aportar búsqueda ultrarrápida, análisis estructural del código, túnel HTTPS opcional y autenticación segura sin exponer credenciales.

### Lenguajes, Estándares y Stack de Software
- **Python, JavaScript, HTML y CSS:** La base del núcleo, el arnés de seguridad, los endpoints locales (incluyendo **SSE** y **MCP**) y la interfaz web de 10 fases.
- **SQLite, `unittest`, `cryptography` y `psutil`:** Por la persistencia local segregada, las pruebas deterministas sin conexión, el cifrado y la telemetría de hardware.
- **Ecosistema opcional y calidad (`pyproject.toml`):** **Ruff**, **Mypy**, **pytest**, **pip-audit**, **FastAPI**, **Uvicorn**, **ReportLab** y **PyQt6**.
- **Estándares abiertos y documentación:** **SPDX**, **REUSE**, **DCO 1.1**, **EUPL-1.2**, **GNU AGPL-3.0**, **Markdown / Mermaid** y **shields.io**.

### Modelos de IA Colaboradores (*Vibecoding*)
- **DeepSeek:** Por su valiosa colaboración en los inicios del proyecto, ayudando a plantear los primeros experimentos y la conceptualización de la inferencia local offline.
- **Claude:** Por su apoyo fundamental en la definición de la arquitectura, el enfoque de seguridad desacoplado del modelo y la estructuración del diseño general.
- **Gemini:** Por la ingeniería de software y el desarrollo técnico activo de la Fase 1 (detección de hardware nativo, persistencia en SQLite, gestión de binarios y construcción del entorno).
- **ChatGPT:** Por sus auditorías técnicas y de seguridad independientes sobre el repositorio público, la detección de vectores críticos (LAN/túnel, cadena RCE, integridad de descargas) y la definición de la arquitectura modular objetivo.

---

## Invítame a un café

GuarIdA es software libre (**EUPL-1.2 OR AGPL-3.0-only**), 100 % local y sin telemetría. Si el proyecto te resulta útil y quieres apoyar de forma voluntaria su desarrollo y las pruebas en hardware doméstico, puedes invitarme a un café:

[![Invítame a un café](https://img.shields.io/badge/%E2%98%95%20Inv%C3%ADtame%20a%20un%20caf%C3%A9-PayPal-00457C?logo=paypal&logoColor=white)](https://paypal.me/ydalgo)
[![Volver arriba](https://img.shields.io/badge/%E2%AC%86%EF%B8%8F%20Volver%20arriba-Inicio-555555)](#guarida)
