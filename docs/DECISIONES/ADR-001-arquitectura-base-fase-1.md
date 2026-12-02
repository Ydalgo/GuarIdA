# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Arquitectura Base y Gestor de Inferencia Local (Fase 1)
- **Identificador:** ADR-001
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-01
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `app/guarida_manager/` (`core.py`, `menu.py`, `hardware/`, `downloader/`, `engine/`)
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

GuarIdA nace como un Entorno de Desarrollo Agéntico Local (LADE) concebido bajo filosofía de "búnker digital": soberano, privado, portable y ejecutable desde APUs modestas de 16 GB de RAM compartida hasta estaciones con GPU dedicada. En la Fase 1 se necesitaba establecer la base arquitectónica del Gestor de Inferencia Local sin introducir sobrecarga de virtualización, dependencias de sistema operativo específicas ni compilación pesada en local.

**¿Por qué es necesario?**

Sin una base portable y determinista, el despliegue en hardware de consumo fallaría por consumo excesivo de RAM o por incompatibilidad con drivers gráficos híbridos (Vulkan/GTT).

**¿Qué ocurriría si no existiese?**

Dependencia de contenedores pesados, imposibilidad de usar la GPU integrada de forma directa y acoplamiento a un único sistema operativo.

**Objetivo principal:**

Establecer una arquitectura portable en Python puro + binarios nativos oficiales de `llama.cpp` con persistencia transaccional en SQLite.

**Objetivos secundarios:**

- Garantizar portabilidad homogénea entre Windows, Linux y macOS.
- Permitir automatización completa desde terminal/CLI antes de construir interfaces gráficas.
- Indexar benchmarks por huella de hardware (`hash_hardware`).

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Docker / Contenedores:**
   - *Descripción:* Empaquetar Python y el motor en una imagen Docker.
   - *Ventajas:* Aislamiento estándar en servidores.
   - *Inconvenientes:* Sobrecarga de RAM, dificultad de acceso directo a GPU/GTT vía Vulkan en APUs y necesidad de demonio con privilegios elevados.
   - *Coste/Compatibilidad:* Alto en hardware modesto; incompatible con filosofía búnker ligera.
2. **LM Studio / KoboldCpp como dependencias:**
   - *Descripción:* Delegar la inferencia en aplicaciones de terceros con GUI propia.
   - *Ventajas:* Rápido de probar inicialmente.
   - *Inconvenientes:* Intermediarios cerrados o con control limitado sobre flags (`--ctx-size`, `--n-gpu-layers`, `--port`, `--host`).
3. **Paquete Portable Python + `llama.cpp` oficial + `sqlite3` (Elegida):**
   - *Descripción:* Distribución portable de Python con binarios nativos oficiales de `llama.cpp`, control de procesos vía `subprocess.Popen` y persistencia en SQLite.
   - *Ventajas:* Cero sobrecarga de contenedores, control total de flags, portabilidad multi-SO y descargas GGUF precompiladas de Hugging Face sin requerir >60 GB de RAM para cuantizar `safetensors`.

**Solución elegida:**

Paquete portable en Python, `subprocess.Popen` para `llama-server`, binarios oficiales de `llama.cpp` (Vulkan/CPU), descarga exclusiva de GGUF precompilados, enfoque "Terminal Primero" (CLI), SQLite para estado y `watchdog`/`psutil` para seguridad activa.

**Justificación de la elección:**

Maximiza el aprovechamiento real de RAM/VRAM en equipos modestos y mantiene soberanía y portabilidad total.

**Soluciones descartadas:**

Docker, `systemd`, LM Studio/KoboldCpp, compilación/cuantización local desde `safetensors` y `auditd`.

**Consecuencias de la decisión:**

Requiere gestionar explícitamente descargas binarias por plataforma y mantener compatibilidad con los cambios de CLI de `llama.cpp`.

## 4. Funcionamiento interno

**Descripción general:**

El núcleo inicializa `datos/config.db` en SQLite, detecta CPU/RAM/GPU para generar un `hash_hardware` SHA-256, descarga binarios y modelos GGUF en local y lanza `llama-server` mediante `subprocess.Popen`.

**Flujo de ejecución:**

1. Detección de hardware y cálculo de `hash_hardware`.
2. Inicialización de tablas SQLite (`hardware_snapshot`, `modelos`, `configuraciones_optimas`, `estado_sistema`).
3. Aprovisionamiento de binarios `llama.cpp` y modelos GGUF.
4. Ejecución de CLI o servidor web local y lanzamiento de `llama-server`.

**Entradas / Procesamiento / Salidas:**

- **Entradas:** Parámetros CLI/UI, perfil hardware, catálogo de modelos.
- **Procesamiento:** Validación de rutas, cálculo de hash hardware, generación de argumentos CLI.
- **Salidas:** Estado persistido en SQLite y proceso local `llama-server` escuchando en `127.0.0.1`.

**Dependencias internas y externas:**

Biblioteca estándar de Python (`sqlite3`, `subprocess`, `hashlib`, `json`) y `psutil` / `watchdog`.

## 5. Algoritmos y lógica de decisión

**Nombre del algoritmo:** Identificación de Hardware por Hash Determinista (`hash_hardware`)

**Objetivo:** Evitar reutilizar benchmarks o parámetros óptimos en máquinas distintas.

**Principio de funcionamiento:** Se calcula un digest `SHA-256` combinando modelo de CPU, RAM total del sistema y dispositivo GPU detectado.

**Casos especiales:** Si cambia la GPU o se amplía la RAM, el hash cambia automáticamente e invalida la caché previa de afinamiento para forzar nueva calibración.

## 6. Elección tecnológica

- **Lenguaje de programación:** Python 3 (embebido portable en Windows en `runtime/python/python.exe`).
- **Tecnologías y bibliotecas:** `sqlite3` (integrado), `subprocess`, `psutil`.
- **Motivo de utilizar una tecnología diferente:** No aplica; todo el núcleo base sigue Python estándar + binario nativo C++ (`llama.cpp`).

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Sin demonio Docker ni privilegios root; vigilancia de integridad con `psutil`/`watchdog`.
- **Rendimiento:** Cero overhead de virtualización; acceso directo a Vulkan/GTT y CPU.
- **Mantenimiento:** Centralizado en paquetes desacoplados bajo `app/guarida_manager/`.

## 8. Integración y pruebas

Conecta el arranque CLI (`menu.py`) con `core.py`, `hardware/` y `engine/`. Cubierto por `tests/test_core.py`, `tests/test_hardware.py` y `tests/test_engine.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-01 | ADR 0001 original | Definición de arquitectura base Fase 1 | Base estructural de GuarIdA |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-002`, `ADR-005`, `ADR-006`
- **Módulos relacionados:** `docs/MODULOS/core_y_persistencia.md`, `docs/MODULOS/deteccion_hardware.md`
