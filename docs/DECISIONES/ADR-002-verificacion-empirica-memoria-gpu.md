# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Verificación Empírica y Prueba de Estrés de Memoria GPU/GTT
- **Identificador:** ADR-002
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-02
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `app/guarida_manager/hardware/`, `app/guarida_manager/verificar_vram.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

En APUs AMD Ryzen y gráficas integradas Intel Iris Xe, la VRAM se comparte dinámicamente con la RAM mediante WDDM (Windows) o DRM/GTT (Linux). Los drivers reportan pools teóricos (por ejemplo, 50 % de RAM), pero existen límites por buffer (`maxMemoryAllocationSize` / `maxStorageBufferRange`) donde asignar >2–3 GiB falla con `VK_ERROR_OUT_OF_DEVICE_MEMORY (-2)`, y el sistema operativo puede hacer overcommit virtual sin respaldo físico real.

**¿Por qué es necesario?**

Para impedir que `llama-server` intente descargar capas a GPU que provocarán caídas o activación del OOM killer durante la inferencia.

**¿Qué ocurriría si no existiese?**

Fallos silenciosos o crashes en tiempo de carga del modelo al confiar en valores estáticos del driver.

**Objetivo principal:**

Medir empíricamente la capacidad real asignable y utilizable de memoria GPU/GTT mediante asignación, mapeo y escritura/lectura por bloques.

**Objetivos secundarios:**

Desacoplar la prueba en un módulo invocable desde CLI, menú y tests automáticos.

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Lectura estática vía WMI / `dxdiag` / `vulkaninfo`:** Rápida pero engañosa; ignora límites de fragmentación y overcommit.
2. **Verificación empírica por bloques (*Chunking*) con escritura forzada (Elegida):** Asigna bloques de 1.0 a 1.5 GiB, los mapea (`vkMapMemory` / `bytearray`), escribe patrones en límites de página de 4 KB y verifica lectura antes de liberar.

**Solución elegida:**

Prohibición de asunciones estáticas; prueba activa por bloques en `memory_probe` / `verificar_vram.py`.

**Justificación de la elección:**

Fuerza al SO y a la MMU/GTT a comprometer páginas físicas reales (*page-table commit*) y detecta el techo exacto sin fallos posteriores en `llama-server`.

**Soluciones descartadas:**

Estimaciones estáticas basadas únicamente en porcentajes de RAM compartida.

**Consecuencias de la decisión:**

Añade unos segundos en la auditoría inicial de hardware a cambio de estabilidad garantizada.

## 4. Funcionamiento interno

1. Consulta el techo teórico reportado por el sistema.
2. Reserva bloques discretos de 1.0 a 1.5 GiB hasta alcanzar `VK_ERROR_OUT_OF_DEVICE_MEMORY` o el límite seguro.
3. Mapea cada buffer a espacio de usuario y escribe patrones deterministas cada 4 KB.
4. Lee y compara los patrones para descartar corrupción; libera y registra el máximo estable.

## 5. Algoritmos y lógica de decisión

**Nombre del algoritmo:** Sonda Empírica por Bloques y Escritura en Página (4 KB)

- **Variables:** Tamaño de bloque (1.0–1.5 GiB), paso de página (4096 bytes), contador de bloques confirmados.
- **Regla de decisión:** El techo útil es la suma de bloques cuya asignación, escritura y lectura determinista completan sin excepción ni error de memoria.
- **Casos especiales:** En ausencia de GPU compatible o fallo inicial de Vulkan, el techo GPU se fija en `0` y el sistema deriva a CPU.

## 6. Elección tecnológica

- Python estándar + llamadas nativas/utilidades de verificación Vulkan (`verificar_vram.py`).

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** No persiste datos sensibles en memoria; libera inmediatamente los buffers tras comprobarlos.
- **Rendimiento:** Ejecución puntual durante auditoría de hardware (Fase 1), no en cada inferencia.

## 8. Integración y pruebas

Consumido por `hardware/` y la Fase 1 web/CLI; validado mediante `tests/test_hardware.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-02 | ADR 0002 original | Evitar OOM en APUs/iGPUs | Estabilidad de carga GGUF |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-001`, `ADR-009`
- **Módulos relacionados:** `docs/MODULOS/deteccion_hardware.md`
- **Algoritmos relacionados:** `docs/ALGORITMOS/calculo_capas_gpu_y_vram.md`
