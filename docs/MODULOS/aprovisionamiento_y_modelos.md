# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Aprovisionamiento Seguro, Catálogo GGUF y Mantenimiento Automático
- **Identificador:** MOD-DOWNLOADER
- **Versión:** 1.3
- **Fecha de creación:** 2026-11-03
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Verificado
- **Ubicación en el proyecto:** `src/guarida_manager/downloader/` (`models.py`, `binaries.py`, `compliance.py`, `crypto.py`, `core.py`, `provisioning.py`, `tools.py`, `packages.py`)
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Gestionar descargas offline seguras de binarios `llama.cpp` (`b12823`), herramientas portables (`git`, `ripgrep`) y modelos GGUF multi-rol (con commits/SHA-256 fijados, reanudación HTTP, verificación `Content-Length`, cumplimiento EU AI Act no bloqueante e integridad estructural GGUF al arranque).

**Objetivo principal:**

Garantizar descargas íntegras, verificadas criptográfica y estructuralmente, y limpiar automáticamente cualquier artefacto truncado o `.part` huérfano al iniciar GuarIdA.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** `huggingface_hub` + `git-lfs` sin control estrictamente offline o validación ligera solo por extensión `.gguf`.
- **Solución elegida:** `DescargadorSeguro` propio sobre `urllib.request` con `HEAD`, `Range`, sanitización de redirecciones CDN, verificación `Content-Length`, SHA-256/SHA3-512, validación estructural GGUF v2/v3 (`validar_integridad_gguf_estricta`) y limpieza automática al arranque (`limpiar_archivos_modelos_danados`).

## 4. Funcionamiento interno

**Flujo de descarga y mantenimiento:**

1. Al arrancar GuarIdA (`web/server.py` o `menu.py`), `limpiar_archivos_modelos_danados()` escanea `datos/modelos/`, borra `.part` huérfanos y todo `.gguf` que falle `validar_integridad_gguf_estricta()`, limpiando registros inconsistentes en `config.db`.
2. Durante descargas (`DescargadorModelos`), resuelve automáticamente el hash SHA-256 LFS desde Hugging Face (`_resolver_sha256_remoto_hf` vía `/api/models/{repo}/paths-info/{rev}` y respaldo `/raw/{rev}/{archivo}`), consulta `Content-Length`, descarga a `.part` verificando bytes recibidos frente a tamaño esperado, valida SHA-256 (*fail-closed* si falta) y comprueba la cabecera/tensores GGUF antes de promover el archivo final.

## 5. Algoritmos y lógica de decisión

Ver detalle completo de parsing de cabecera, `general.alignment` y cálculo `data_start + max(offset + nbytes)` en `docs/ALGORITMOS/validacion_estricta_gguf.md`.

## 6. Elección tecnológica

Python estándar (`urllib.request`, `struct`, `hashlib`, `pathlib`, `zipfile`/`tarfile`).

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Política *fail-closed* contra commits flotantes (N1 en `ADR-008`), sanitización de cabeceras en redirecciones y rechazo de descargas truncadas.
- **Rendimiento:** Validación GGUF estructural en milisegundos leyendo solo metadatos iniciales y descriptores de tensores.

## 8. Integración y pruebas

Cubierto por `tests/test_downloader.py` (9/9 OK en `1.202 s`) y `tests/test_web.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-03 | Catálogo, PQC y cumplimiento EU AI Act | ADR-003/004 | Aprovisionamiento soberano |
| 1.1 | 2026-11-08 | Cierre N1 y robustez HTTP | ADR-008 | Sin hashes flotantes |
| 1.2 | 2026-11-28 | Binario predeterminado `b12823` | ADR-014 | +51% a +95% rendimiento |
| 1.3 | 2026-12-02 | `Content-Length` guard + GGUF estricto + limpieza arranque | ADR-018 | Cero GGUF truncados |
| 1.4 | 2026-12-10 | Resolución automática SHA-256 LFS desde Hugging Face (`_resolver_sha256_remoto_hf`) | Issue #1 | Descargas *fail-closed* operativas sin hashes estáticos en catálogo |
| 1.5 | 2026-12-10 | Alta de `qwen4-9b-a3b-q4` (`Theunixroot/Qwen4-9B-A3B`), corrección de `qwen3.8-27b-q4` (`unsloth/Qwen3.8-27B-GGUF`) y resolución SHA-256 sobre espejos fallback | Issue #2 | Evita rechazos *fail-closed* cuando el repo primario no existe y amplía catálogo Qwen4 compacto |
| 1.6 | 2026-12-10 | Actualizador incremental multiplataforma de GuarIdA (`downloader/self_updater.py`, `GestorActualizacionGuarida`) para Windows y Linux | Solicitud de usuario | Descarga solo archivos nuevos/modificados desde GitHub (`git` o `github_delta`), preservando `datos/`, `runtime/`, `binarios/` y `compilaciones/` |
| 1.7 | 2026-12-10 | Verificación previa de espacio en disco, limpieza inmediata `.part` ante `ENOSPC` y tolerancia `OperationalError` en SQLite WAL | Issue #3 | Evita llenar el disco al 100 % y protege `/api/status`, `/api/phases` y `/api/models` frente a `disk I/O error` |
| 1.8 | 2026-12-10 | Actualización de `BUILD_PREDETERMINADO` de `llama.cpp` a `b13132` con checksums SHA-256 oficiales | Issue #4 | Soporte nativo para arquitectura `qwen4exp` (`Qwen4-9B-A3B`) en Windows, Ubuntu y macOS |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-003`, `ADR-004`, `ADR-008`, `ADR-014`, `ADR-018`
- **Algoritmos relacionados:** `docs/ALGORITMOS/validacion_estricta_gguf.md`
