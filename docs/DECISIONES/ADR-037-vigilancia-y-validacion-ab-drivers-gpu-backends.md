# ADR-037: Vigilancia y Validacion A/B de Drivers GPU y Backends de Inferencia (`IDEA-073`)

## 1. Identificacion del componente
- **Nombre:** Vigilancia de Drivers GPU y Backends con Validacion Empirica A/B
- **Identificador:** `ADR-037`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto
- **Ubicacion en el proyecto:** `src/guarida_manager/hardware_detectors.py`, `src/guarida_manager/downloader/binaries.py`, `src/guarida_manager/tuning/`, `src/guarida_manager/acciones_so.py`, `src/guarida_manager/msda/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Las optimizaciones en `llama.cpp` y drivers GPU (Vulkan *cooperative matrix*, CUDA, ROCm, SYCL) mejoran notablemente `tok/s`, pero actualizar a ciegas puede introducir regresiones o inestabilidad en el SO.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Auto-instalacion silenciosa de drivers de SO.
- **Alternativa B (elegida, adaptada a `ADR-027` y `ADR-034`):** Separar en dos carriles: **Carril A** (binarios `llama.cpp` en `binarios/` gestionados por manifiestos `MSDA` con *rollback* inmediato) y **Carril B** (drivers de SO via `acciones_so.py` con doble puerta: aprobacion humana + UAC/pkexec y punto de restauracion previo), siempre seguidos de benchmark A/B (`antes vs. despues`) en `tuning/`.

## 4. Funcionamiento interno
1. En modo búnker abierto (opt-in), MSDA consulta releases oficiales del fabricante segun GPU detectada.
2. Verifica HTTPS, firma del fabricante y SHA-256 (`downloader/crypto.py`).
3. Ejecuta bateria `tuning/` comparando `tok/s`, TTFT y VRAM pico antes/despues y ofrece *rollback* inmediato ante regresion.

## 5. Algoritmos y logica de decision
Politica de dos carriles + comparativa delta A/B: si `tok/s_nuevo < tok/s_anterior * 0.95` o falla estabilidad, marca regresion y restaura binario previo.

## 6. Eleccion tecnologica
Python 3.12, `hardware_detectors.py`, `GestorBinariosLlama`, `GestorAccionesSO` (`ADR-027`) y `MotorMSDA`.

## 7. Seguridad, rendimiento y mantenimiento
Prohibidos espejos no oficiales; en entornos *air-gapped* solo informa version actual y paquete offline oficial recomendado.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de deteccion de version de driver/backend, comparativa A/B simulada y *rollback* en `binarios/`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-037` integrando `IDEA-073` con `ADR-027` (`acciones_so.py`) y `MSDA` | Reutilizar doble puerta SO ya implementada | Actualizaciones seguras con A/B |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-073`](../IDEAS/IMPLEMENTADAS/IDEA-073-vigilancia-e-integracion-mejoras-drivers-gpu-inferencia.md)
- **ADRs relacionados:** [`ADR-027`](ADR-027-acciones-so-con-permiso-previo.md), [`ADR-034`](ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md)
