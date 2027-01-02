# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Ejecución 100 % local de GuarIdA dentro de Android ARM64 mediante Termux (sin APK independiente · Opción 2)
- **Identificador:** IDEA-105
- **Fecha de propuesta:** 2027-01-02
- **Estado:** Pendiente
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Empaquetado/instalación (`herramientas/`), motor de inferencia (`src/guarida_manager/engine/`, `src/guarida_manager/motores/`), telemetría (`src/guarida_manager/telemetry.py`), utilidades de SO (`src/guarida_manager/os_optimizer.py`, `gpu_driver_optimizer.py`, `web/servicios/log_windows.py`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

De la consulta operativa del usuario (2027-01-02) sobre ejecutar GuarIdA en un teléfono móvil Android sin desarrollar una APK propia, manteniendo la filosofía 100 % local y sin dependencias de PC encendido.

**¿Qué necesidad o mejora aborda?**

Permite llevar una instancia autónoma y offline de GuarIdA directamente en el bolsillo (dentro de un teléfono Android moderno ARM64), reutilizando el núcleo actual de Python estándar + SQLite + `llama-server` + interfaz web servida en `http://127.0.0.1:8080` abierta desde Chrome en el propio dispositivo.

## 3. Descripción de la propuesta

Habilitar un perfil de ejecución oficial para **Android ARM64 (`aarch64`) sobre Termux** sin crear ninguna APK específica de GuarIdA:

1. **Instalador reproducible para Termux (`herramientas/instalar_termux.sh`):**
   - Instala dependencias base de Termux (`python`, `git`, `cmake`, `clang`, `opencl-headers` o `vulkan-headers` si el SoC lo soporta) y verifica `aarch64`.
   - Compila o descarga `llama-server` y `llama-bench` nativos para `aarch64` (CPU ARM64 con `NEON`/`dotprod`/`i8mm`, con opción de backend Vulkan/OpenCL en Snapdragon/Adreno compatibles) y los coloca en `binarios/cpu/` o `binarios/gpu/`.
   - Crea un lanzador ligero (`arrancar_termux.sh`) que activa `termux-wake-lock` (si está disponible), levanta `python src/main.py --web` en `127.0.0.1:8080` y abre la URL en el navegador móvil (o en modo PWA combinada con [`IDEA-104`](IDEA-104-acceso-movil-pwa-sin-apk-lan-y-tunel.md)).
2. **Adaptaciones ligeras y guardas de plataforma Android en GuarIdA:**
   - **Detección de plataforma Android/Termux:** identificar `PREFIX` de Termux / `android` para desactivar limpiamente utilidades exclusivas de Windows (`os_optimizer.py`, `gpu_driver_optimizer.py`, ventanas PowerShell en `log_windows.py`), derivando toda la observación de logs al visor web integrado (`/api/logs/tail` + `#logs-viewer-modal`).
   - **Telemetría nativa Linux/Android (`telemetry.py`):** leer memoria disponible desde `/proc/meminfo`, carga desde `/proc/stat` y sensores térmicos desde `/sys/class/thermal/thermal_zone*/temp` (con fallback seguro si SELinux restringe la lectura de alguna zona térmica).
   - **Aprovisionamiento binario ARM64 (`motores/descargador.py` y `engine/`):** reconocer arquitectura `aarch64` en Android para no intentar descargar binarios `win-x64` ni `linux-x64` incompatibles y respetar binarios compilados localmente en `binarios/`.
3. **Perfil hardware «Móvil ligero»:**
   - Limitar recomendaciones por defecto a modelos compactos (`0.5B–3B Q4_K_M`, hasta `4B–7B` solo en dispositivos con `>= 12 GB` RAM).
   - Poda agresiva de contextos y lotes en el barrido progresivo (`ctx <= 2048/4096`, `batch <= 512`), modo `escalera_adaptativa` por defecto y protección térmica conservadora para evitar sobrecalentamiento y *throttling* del SoC.
   - Marcar motores pesados de escritorio (`stable-diffusion-cpp`, `ollama` x64) como no aplicables en perfil móvil salvo compilación explícita.

## 4. Beneficios esperados

- **Autonomía total 100 % offline en el móvil:** chat privado, RAG local sobre documentos del dispositivo y pruebas ligeras sin depender de internet ni de tener el PC encendido.
- **Cero deuda de APK/Play Store:** no obliga a mantener código Kotlin/Java/NDK ni flujos de compilación Gradle ni firmas de tienda.
- **Reutilización casi íntegra del núcleo actual:** Python estándar, SQLite (`evaluacion_v2.db`), `llama.cpp` y la SPA web ya responsive (`390×844`) y con carga diferida.

## 5. Riesgos, coste y dependencias

- **Complejidad técnica estimada:** Media (instalador Termux + telemetría `/proc` y `/sys` + detección `aarch64` + pruebas reales en dispositivo Android).
- **Riesgos y limitaciones físicas de Android:**
  - **Phantom Process Killer (Android 12+):** Android puede terminar procesos hijos intensivos en CPU/RAM cuando Termux queda en segundo plano; requiere `termux-wake-lock` y, en algunos fabricantes, desactivar el límite de procesos fantasma una vez por ADB/Opciones de desarrollador.
  - **Térmica y batería:** ejecutar barridos largos o las 26 especialidades completas sobre un móvil genera calor sostenido y alto drenaje de batería; el uso recomendado en teléfono es inferencia y evaluaciones puntuales en modelos `<= 3B`.
  - **Acceso al almacenamiento:** las carpetas del usuario fuera de `$HOME` de Termux requieren `termux-setup-storage` y sufren menor velocidad de I/O en `/sdcard` frente al almacenamiento interno privado de Termux.
  - **Ausencia de binarios precompilados oficiales para Termux:** compilar `llama.cpp` en el dispositivo consume varios minutos y ~1–2 GB temporales de espacio.
- **Dependencias previas:**
  - Dispositivo Android ARM64 de pruebas con Termux instalado desde F-Droid/GitHub (no Google Play, obsoleto).
  - Separación limpia de módulos Windows-only (ya parcialmente modularizados) y carga diferida de la UI web (ya implementada el 2027-01-02).

## 6. Alternativas o enfoques posibles

- **Enfoque elegido (Termux + `llama.cpp` ARM64 + Chrome local):** preserva el 100 % de la arquitectura Python/SQLite/Web de GuarIdA sin construir una APK propia.
- **Alternativa 1 — GuarIdA en PC + PWA en Android ([`IDEA-104`](IDEA-104-acceso-movil-pwa-sin-apk-lan-y-tunel.md)):** superior en potencia, velocidad, batería y sencillez cuando el PC está disponible; ambas opciones son complementarias.
- **Alternativa 2 — App Android nativa (APK con `llama.cpp` vía JNI/NDK):** mayor integración con el SO móvil (servicio en primer plano sin Termux), pero exigiría reescribir o empaquetar todo el ecosistema Python/SQLite/RAG en una app separada.
- **Alternativa 3 — WebGPU/WebLLM en navegador puro:** descartada para el GuarIdA completo por imposibilidad de ejecutar backend Python, `llama-server`, tests AST y SQLite local persistente de gran volumen.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:**
  - Interés confirmado en ejecutar modelos locales directamente en un móvil sin PC encendido.
  - Disponibilidad de un dispositivo Android ARM64 físico con Termux (F-Droid/GitHub) para verificar empíricamente compilación de `llama-server`, sensores térmicos, `termux-wake-lock` y pruebas de estabilidad.
- **Referencias vinculadas:**
  - [`IDEA-104`](IDEA-104-acceso-movil-pwa-sin-apk-lan-y-tunel.md) (acceso móvil sin APK vía PWA + LAN/túnel)
  - [`src/guarida_manager/telemetry.py`](../../../src/guarida_manager/telemetry.py)
  - [`src/guarida_manager/tuning/barrido_progresivo.py`](../../../src/guarida_manager/tuning/barrido_progresivo.py)
