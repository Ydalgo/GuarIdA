# ADR-024: Cuantizacion Escalar `int8` en `IndiceVectorial` (`IDEA-004`)

## 1. Identificacion y metadatos

- **Identificador:** ADR-024
- **Fecha:** 2026-12-03
- **Estado:** Aceptada e implementada
- **Modulo o area afectada:** `src/guarida_manager/indice_hibrido.py`
- **Responsable:** Equipo GuarIdA

## 2. Que es

Soporte de cuantizacion escalar simetrica `float32 -> int8` por vector dentro de `IndiceVectorial` (y `MotorBusquedaHibrida`), con modo `"auto"` activado automaticamente a partir de `umbral_auto_int8 = 5000` fragmentos, persistencia binaria `GIVQ1` compatible con `mmap` y respaldo puro Python sin dependencias C++.

## 3. Por que existe

Tal como se recogio en [`ADR-011`](ADR-011-correcciones-auditoria-rag-proyectos.md), almacenar todos los embeddings en `float32` cuadruplica el consumo de RAM cuando los repositorios indexados crecen por encima de miles de fragmentos.

## 4. Alternativas consideradas

1. **Integrar libreria HNSW externa en C++ (`hnswlib` / `faiss`):** mayor latencia de compilacion en Windows y riesgo de incompatibilidad con Python embebido.
2. **Cuantizacion escalar `int8` con NumPy + respaldo puro Python (Elegida):** cero dependencias nuevas, reduccion ~4x de memoria (`1 byte/dim` + 1 escala `float32`), precision practicamente identica en Top-K y carga instantanea `mmap`.

## 5. Como funciona realmente

1. Tras normalizar cada vector a norma unitaria L2, calcula su escala simetrica `escala_i = max(|v_i|) / 127.0` y cuantiza `q_i = clip(round(v_i / escala_i), -127, 127)` en `int8` (`struct` binario en Python puro o `np.int8` en NumPy).
2. En `consultar()`, proyecta la consulta normalizada contra los vectores `int8` y multiplica por `escala_i` para recuperar la similitud coseno aproximada.
3. `guardar_mmap()` escribe el formato compacto `GIVQ1` (`magic + filas + cols + escalas + matriz int8`) y `cargar_mmap()` lo mapea en `mode="r"` sin copiar memoria.

## 6. Tecnologias y dependencias

- Biblioteca estandar Python (`struct`, `math`, `pathlib.Path`).
- `numpy` opcional cuando esta disponible (con respaldo 100 % funcional en Python puro).

## 7. Riesgos y limitaciones

- Introduce un error de cuantizacion minimo (< 1 % tipico en similitud coseno) compensado en `MotorBusquedaHibrida` por el reranking hibrido con `IndiceBM25` y RRF.

## 8. Pruebas y verificacion

- Verificado en [test_indice_hibrido.py](../../tests/test_indice_hibrido.py) mediante `test_indice_vectorial_cuantizacion_int8_y_mmap` (consumo < 40 % de `float32`, Top-1 equivalente, persistencia `GIVQ1` `mmap` y cambio automatico por umbral).

## 9. Historial de cambios y evolucion

| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-03 | Cuantizacion escalar `int8` + formato `GIVQ1` `mmap` en `IndiceVectorial` | Cerrar `IDEA-004` sin dependencias C++ | Reduccion ~4x de RAM en indices grandes |

## 10. Referencias y trazabilidad

- [`ADR-011`](ADR-011-correcciones-auditoria-rag-proyectos.md)
- [`IDEA-004`](../IDEAS/IMPLEMENTADAS/IDEA-004-indice-vectorial-hnsw-y-cuantizacion-vectores.md)
