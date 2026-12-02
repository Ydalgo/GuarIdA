# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Adopción de Capacidades de Maya: Inspección GGUF, Caché Criptográfica y Telemetría
- **Identificador:** ADR-008
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-08
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/core/gguf_reader.py`, `verificador.py`, `hardware/telemetria.py`, `downloader/`, `engine/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

El motor C++ de Maya no es compatible con Intel Iris Xe/Vulkan ni con la política offline de GuarIdA, pero la auditoría detectó un hallazgo crítico (N1: referencias flotantes `main`/`latest` y validación fail-open) además de la necesidad de leer cabeceras GGUF sin `gguf-py`, acelerar verificaciones SHA-256 repetidas y obtener telemetría GPU en Windows para Intel Iris Xe.

**Objetivo principal:**

Integrar bajo GPL-3.0 (compatible con MIT original conservando autoría) un lector GGUF nativo, caché de hashes, política *fail-closed* con commit SHA fijo y telemetría DXGI/PDH en Windows.

## 3. Análisis de alternativas y decisiones

**Decisiones adoptadas:**

1. **Lector GGUF nativo (`gguf_reader.py`):** Parsing directo con `struct` y `os` de magic bytes, versión, tensores, shards, `general.architecture`, `context_length`, `block_count` y expertos MoE (`expert_count`, `expert_used_count`) para cálculo dinámico en `comparator.py`.
2. **Caché de verificación (`verificador.py`):** Mapeo `(ruta_absoluta, tamano_bytes, mtime_ns) -> sha256` en `.guarida_verified.json` para evitar re-hashear gigabytes en cada arranque.
3. **Endurecimiento del catálogo (Cierre N1):** Prohibición de referencias flotantes; fijación de commit SHA y SHA-256 por archivo/shard con política *fail-closed*.
4. **Telemetría Windows (`hardware/telemetria.py`):** DXGI + PDH (`pdh.dll` vía `ctypes`) para Intel Iris Xe y aislamiento de NVML en procesos hijos efímeros.
5. **Robustez HTTP:** Petición `HEAD`, manejo de `416 Range Not Satisfiable` y sanitización de cabeceras en redirecciones CDN (`add_unredirected_header`).
6. **Soporte MoE y `Protocol BackendInferencia`:** Whitelist de `--n-cpu-moe` y `-ot/--override-tensor`.

## 4. Funcionamiento interno

Al inspeccionar o descargar un modelo, el lector GGUF extrae geometría real, el verificador consulta `(ruta, tamaño, mtime_ns)` antes de recalcular SHA-256, y la telemetría consulta PDH/DXGI en Windows sin bloquear el proceso principal.

## 5. Algoritmos y lógica de decisión

- Cálculo de huella real en VRAM/RAM desde metadatos de tensores GGUF + invalidación de caché SHA-256 por cambio en `(ruta, tamaño, mtime_ns)`.

## 6. Elección tecnológica

Python estándar (`struct`, `ctypes`, `hashlib`, `urllib.request`).

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Cierre definitivo de N1 (*fail-closed*) y prevención de fuga de tokens en redirecciones HTTP.
- **Mantenimiento:** Actualizar parser GGUF si aparecen versiones upstream incompatibles.

## 8. Integración y pruebas

Cubierto por `tests/test_downloader.py`, `tests/test_hardware.py` y `tests/test_comparator.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-08 | ADR 0008 original | Cierre hallazgo N1 e inspección GGUF | Seguridad y telemetría Iris Xe |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-003`, `ADR-018`
- **Módulos relacionados:** `docs/MODULOS/aprovisionamiento_y_modelos.md`, `docs/MODULOS/telemetria_y_observabilidad.md`
- **Algoritmos relacionados:** `docs/ALGORITMOS/validacion_estricta_gguf.md`
