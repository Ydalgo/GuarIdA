# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Vigilancia, evaluación e integración controlada de mejoras en drivers de GPU y backends de inferencia
- **Identificador:** IDEA-073
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Hardware (`hardware.py`, `hardware_detectors.py`), Aprovisionamiento (`downloader/binaries.py`, `downloader/crypto.py`), Tuning (`tuning/`), Seguridad (`IDEA-059`, `IDEA-069`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta del usuario ante el ritmo acelerado de mejoras en drivers gráficos y *runtimes* de GPU (optimizaciones de Vulkan *cooperative matrix*, CUDA/cuBLAS, ROCm/HIP, Intel SYCL, nuevos kernels de atención y cuantización) que multiplican la velocidad de inferencia local (`tok/s`) y reducen el uso de VRAM.

**¿Qué necesidad o mejora aborda?**

Actualmente `hardware.py` detecta la GPU instalada y `downloader/binaries.py` gestiona binarios de `llama-server`, pero GuarIdA no vigila automáticamente nuevas versiones de drivers ni de backends de compilación específicos para la GPU del usuario, ni evalúa empíricamente (antes/después) si una actualización mejora realmente la inferencia o introduce regresiones.

## 3. Descripción de la propuesta

Dotar a GuarIdA de un flujo en cuatro pasos conectado con `hardware.py`, `tuning/` y el gestor de autonomía (`IDEA-059`):

1. **Vigilancia dirigida por hardware detectado (`hardware.py`):**
   - Monitorizar (en modo online *opt-in* o bajo consulta) *release notes* oficiales de **NVIDIA** (drivers + CUDA), **AMD** (Adrenalin + ROCm/HIP), **Intel** (Arc/oneAPI/SYCL), **Vulkan** y nuevos *builds* de `llama.cpp` con soporte para la arquitectura exacta del equipo.
   - Filtrar mejoras relevantes para inferencia LLM/VLM (soporte FP8/INT4, FlashAttention, *cooperative matrix*, gestión de VRAM compartida, corrección de cuelgues).
2. **Evaluación de compatibilidad y seguridad (`IDEA-053` + `IDEA-069`):**
   - Comprobar compatibilidad con la versión de Windows/Linux, modelo exacto de GPU y versión de `llama-server`.
   - Descargar exclusivamente desde fuentes oficiales del fabricante o *releases* verificadas, validando **SHA-256 y firma digital**.
3. **Despliegue en dos carriles según nivel de riesgo (`IDEA-059`):**
   - **Carril A — Backends y binarios en espacio de usuario (Nivel 2-3):** descargar y probar nuevas compilaciones de `llama-server` (Vulkan/CUDA/ROCm/SYCL) en `binarios/` conservando la versión anterior para *rollback* inmediato.
   - **Carril B — Drivers del sistema operativo (Nivel 4 Administración):** requiere **aprobación humana explícita**, creación previa de punto de restauración / snapshot y ejecución controlada del instalador oficial.
4. **Verificación empírica A/B post-actualización (`tuning/`):**
   - Ejecutar la batería de `tuning/` (`tok/s`, TTFT, VRAM pico y estabilidad) comparando **antes vs. después** y registrar el resultado en `config.db`; si hay regresión, ofrecer *rollback* inmediato.

## 4. Beneficios esperados

- **Rendimiento óptimo sin investigación manual:** el usuario aprovecha mejoras reales de drivers y kernels de GPU en cuanto están disponibles y verificadas.
- **Cero actualizaciones a ciegas:** toda actualización de backend/driver se valida con métricas empíricas reales de GuarIdA (`tok/s` y calidad) antes de consolidarse.
- **Seguridad garantizada:** separa actualizaciones seguras en `binarios/` de cambios críticos en el sistema operativo (Nivel 4 con firma verificada y punto de restauración).

## 5. Riesgos, coste y dependencias

- **Riesgo de inestabilidad en el sistema operativo:** un driver defectuoso puede provocar pantallazos, pérdida de aceleración o incompatibilidad con versiones previas de CUDA/ROCm; por ello los drivers de SO son siempre **Nivel 4** (aprobación humana + punto de restauración).
- **Riesgo de cadena de suministro:** nunca descargar drivers ni binarios desde espejos no oficiales; exigir HTTPS, firma del fabricante y SHA-256 (`downloader/crypto.py`).
- **Requiere conectividad puntual:** en entornos *air-gapped*, limitar la capacidad a detectar la versión instalada y recomendar el paquete oficial offline correspondiente.

## 6. Alternativas o enfoques posibles

1. **Permitir que el agente descargue e instale drivers automáticamente sin confirmación:** descartado por riesgo crítico sobre la estabilidad y seguridad del host (`IDEA-062`).
2. **Vigilancia inteligente + validación A/B en `binarios/` + instalación de drivers de SO en Nivel 4 con aprobación humana (Enfoque elegido):** maximiza la ganancia de rendimiento manteniendo control total del propietario del equipo.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:**
  1. Integrar comprobador de versión de driver/backend actual en `hardware_detectors.py` y soporte multi-versión con *rollback* en `downloader/binaries.py`.
  2. Conectar con `tuning/` para benchmark comparativo A/B automático y con el motor de permisos (`IDEA-043` / `IDEA-059`) para instalaciones Nivel 4.
- **Referencias vinculadas:**
  - Módulos relacionados: `src/guarida_manager/hardware.py`, `src/guarida_manager/hardware_detectors.py`, `src/guarida_manager/downloader/binaries.py`, `src/guarida_manager/downloader/crypto.py`.
  - Ideas relacionadas: [`IDEA-003`](../PLANIFICADAS/IDEA-003-medicion-perfiles-cd-gpu-dedicada.md), [`IDEA-034`](IDEA-034-investigacion-web-inteligencia-y-vigilancia.md), [`IDEA-054`](IDEA-054-instalador-y-configurador-autonomo-entornos.md), [`IDEA-059`](..\IMPLEMENTADAS\IDEA-059-gestor-autonomia-y-permisos-capability-factory.md), [`IDEA-069`](IDEA-069-supply-chain-security-skills-y-dependencias.md).
