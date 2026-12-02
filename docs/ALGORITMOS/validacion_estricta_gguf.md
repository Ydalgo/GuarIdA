# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Validación Estricta Estructural de Archivos GGUF v2/v3
- **Identificador:** ALG-GGUF-VALIDACION
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-02
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Verificado
- **Ubicación en el proyecto:** `src/guarida_manager/downloader/models.py` (`validar_integridad_gguf_estricta`, `limpiar_archivos_modelos_danados`)
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Comprobar solo los 4 magic bytes `"GGUF"` al inicio de un archivo no detecta descargas HTTP cortadas a mitad, archivos truncados en disco ni ficheros corruptos en su tabla de tensores. Cuando `llama-server` intenta mapear un `.gguf` truncado, falla tarde en tiempo de ejecución o provoca lecturas fuera de rango.

**Objetivo principal:**

Verificar en milisegundos, sin leer los gigabytes de pesos completos ni depender de `gguf-py`, que el tamaño físico en disco coincide con la geometría real declarada por su cabecera, metadatos KV y todos sus tensores GGML.

## 3. Análisis de alternativas y decisiones

- **Alternativas:**
  1. Verificar solo magic bytes `"GGUF"` (insuficiente ante truncamientos).
  2. Recalcular SHA-256 completo en cada arranque (costoso en archivos de 4–18 GB y no aplica si un modelo custom no tiene hash previo).
  3. **Parsing binario estricto de cabecera + KV + descriptores de tensores (Elegida):** calcula la frontera física mínima esperada (`expected_size`) en milisegundos.

## 4. Funcionamiento interno

1. Abre el archivo en binario y lee la cabecera (`magic == b"GGUF"`, `version in {2, 3}`, `tensor_count`, `kv_count`).
2. Recorre secuencialmente las `kv_count` entradas KV respetando tipos escalares, strings y arrays anidados; extrae `general.alignment` si existe (por defecto `32`).
3. Recorre los `tensor_count` descriptores de tensor (`name`, `n_dims`, `dims`, `ggml_type`, `offset`), calculando `nbytes` exacto por bloque GGML (`GGML_TYPE_BLOCK_INFO`).
4. Alinea el final de metadatos a `alignment` para obtener `data_start`.
5. Calcula `expected_size = data_start + max(offset + nbytes)` sobre todos los tensores.
6. Compara `file_size` real frente a `expected_size`.

## 5. Algoritmos y lógica de decisión

- **Nombre del algoritmo:** Validación Estricta de Offset y Tamaño de Tensores GGUF v2/v3
- **Objetivo:** Determinar si un archivo `.gguf` está completo o truncado/corrupto estructuralmente.
- **Principio de funcionamiento:** Un GGUF válido almacena los pesos contiguos a partir de `data_start` alineado; el último byte requerido por los tensores es `data_start + max_i(offset_i + nbytes_i)`.
- **Variables y parámetros:**
  - `version`: entero `uint32` (`2` o `3`).
  - `tensor_count`, `kv_count`: enteros `uint64`.
  - `alignment`: entero positivo (default `32`).
  - `block_size`, `type_size` de `GGML_TYPE_BLOCK_INFO`: tamaño de bloque y bytes por bloque del tipo GGML.
  - `file_size`: tamaño físico real en disco (bytes).
- **Criterios de evaluación y fórmulas:**
  - Número de elementos del tensor: $E = \prod_{d=0}^{n\_dims-1} \text{dim}_d$.
  - Bytes del tensor: $\text{nbytes} = \lceil E / \text{block\_size} \rceil \times \text{type\_size}$.
  - `data_start = ((pos + alignment - 1) // alignment) * alignment`.
  - `expected_size = data_start + max(offset_i + nbytes_i)`.
  - Tolerancia superior permitida para metadatos/padding: $\text{tol} = \max(4\text{ MiB}, 0.01 \times \text{expected\_size})$.
- **Reglas de decisión:**
  - Rechazar si `magic != b"GGUF"` o `version not in (2, 3)`.
  - Rechazar si `EOF` ocurre durante cabecera, KV o descriptores de tensores.
  - Rechazar si `file_size < expected_size` (archivo truncado).
  - Rechazar si `file_size > expected_size + max(4 * 1024 * 1024, int(expected_size * 0.01))` (exceso anómalo / corrupción).
  - Aceptar en caso contrario.
- **Orden de ejecución:** Cabecera -> KV loop (`general.alignment`) -> Tensor descriptors loop -> Cálculo `data_start` -> Cálculo `expected_size` -> Comparación con `file_size`.
- **Ejemplo práctico:**
  - Archivo con 1 tensor `Q4_K` (`block_size=256`, `type_size=144`) de `[256, 4]` = `1024` elementos -> `(1024 // 256) * 144 = 576` bytes.
  - Si `data_start = 128` y `offset = 0`, `expected_size = 128 + 576 = 704` bytes.
  - Si el archivo en disco mide `500` bytes (`500 < 704`), se marca truncado y `limpiar_archivos_modelos_danados()` lo elimina.
- **Casos especiales:**
  - `tensor_count == 0` -> inválido (modelo vacío sin pesos).
  - Tipo `ggml_type` desconocido -> inválido.
  - `n_dims == 0` o dimensión `<= 0` -> inválido.
  - Archivos `.part` huérfanos en `datos/modelos/` -> eliminados siempre al inicio.
- **Limitaciones conocidas:**
  - Verifica integridad estructural y de tamaño completo, no reemplaza el hash SHA-256 criptográfico para detectar bit-flips internos dentro de pesos ya completos.

## 6. Elección tecnológica

Python estándar (`struct`, `pathlib`, `os`). Cero dependencias externas.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Previene lecturas fuera de rango o crashes en `llama-server` por archivos truncados; limpia registros huérfanos en SQLite al inicio.
- **Rendimiento:** $O(N_{kv} + N_{tensores})$ leyendo únicamente cabecera/metadatos (~KB/MB iniciales).

## 8. Integración y pruebas

Invocado en `iniciar_servidor_web`, `menu.py` y post-descarga. Validado en `tests/test_downloader.py` (9/9 OK).

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-02 | Validación estricta GGUF + limpieza arranque | ADR-018 | Cero modelos truncados en arranque |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-008`, `ADR-018`
- **Módulos relacionados:** `docs/MODULOS/aprovisionamiento_y_modelos.md`
