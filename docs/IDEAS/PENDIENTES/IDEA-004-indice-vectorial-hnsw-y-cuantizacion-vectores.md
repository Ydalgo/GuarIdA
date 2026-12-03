# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Escalado del índice vectorial RAG mediante HNSW o cuantización `int8`
- **Identificador:** IDEA-004
- **Fecha de propuesta:** 2026-11-15
- **Estado:** Pendiente
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** RAG y Proyectos (`indice_hibrido.py`, `proyectos.py`)

## 2. Origen y motivación

Tal como recoge `ADR-011`, la búsqueda vectorial actual compara vectores `float32` por producto escalar matricial/fuerza bruta en memoria, lo cual es instantáneo para repositorios pequeños o medianos pero crecería linealmente en proyectos de >50.000 chunks.

## 3. Descripción de la propuesta

Incorporar particionado jerárquico (`HNSW` ligero o IVF) o cuantización escalar `int8` sobre los vectores almacenados en `proyecto_grafo.db` manteniendo cero dependencias C++ obligatorias o usando `numpy` cuando esté disponible.

## 4. Beneficios esperados

Mantener latencias <10 ms en repositorios masivos reduciendo a la cuarta parte el consumo de RAM del índice vectorial.

## 5. Riesgos, coste y dependencias

Mayor complejidad en inserciones/borrados incrementales; para repositorios típicos (<10.000 chunks) la ganancia es marginal frente al coste de mantenimiento.

## 6. Alternativas o enfoques posibles

Cuantización escalar `float32 -> int8` en `numpy` puro sin grafo HNSW (mucho más simple de mantener y compatible con SQLite incremental).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación:** Cuando se indexen repositorios reales que superen los ~20.000 fragmentos y la búsqueda supere 100 ms.
- **Referencias vinculadas:** [`ADR-011`](../../DECISIONES/ADR-011-correcciones-auditoria-rag-proyectos.md)
