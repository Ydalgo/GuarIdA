# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Búsqueda Híbrida BM25 + Vectorial, Fusión RRF, Expansión AST y Reranking Determinista
- **Identificador:** ALG-RAG-HIBRIDO
- **Versión:** 1.2
- **Fecha de creación:** 2026-11-15
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/indice_hibrido.py`, `src/guarida_manager/reranker_routing.py`, `src/guarida_manager/proyectos.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

La búsqueda puramente vectorial falla al buscar nombres exactos de funciones o constantes (`calcular_embedding`, `VK_ERROR_OUT_OF_DEVICE_MEMORY`), mientras que la búsqueda puramente léxica falla ante sinónimos o preguntas conceptuales. Además, un fragmento de código aislado sin sus clases/dependencias vecinas pierde contexto.

**Objetivo principal:**

Fusionar ranking léxico (`BM25Okapi`) y ranking denso (similitud coseno en caché `float32`) mediante Reciprocal Rank Fusion (RRF), expandir dependencias en el grafo AST y reordenar con `RerankerDeterminista` sin llamadas extra al LLM.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Suma lineal directa de scores no normalizados (`ADR-010`, corregido en `ADR-011`) o reranking mediante LLM cross-encoder pesado.
- **Solución elegida:** `IndiceBM25` (`k1=1.5, b=0.75`) + `IndiceVectorial` + RRF real (`1/(60+rank)`) + `WITH RECURSIVE` AST (`ADR-012`) + `RerankerDeterminista` (`ADR-015`).

## 4. Funcionamiento interno

1. `IndiceBM25.consultar()` calcula relevancia léxica (`k1=1.5, b=0.75`, con fallback propio si `rank_bm25` no está o corpus < 4).
2. `IndiceVectorial` calcula similitud coseno sobre vectores `float32`.
3. `MotorBusquedaHibrida` fusiona ambas listas mediante RRF real.
4. `GestorProyectos` expande nodos relacionados (`IMPORTA`, `HEREDA_DE`, `LLAMA_A`) en `proyecto_grafo.db`.
5. `RerankerDeterminista.puntuar_candidato()` ajusta el orden final premiando coincidencias exactas en ruta/símbolo y penalizando exceso frente a `presupuesto_tokens`.

## 5. Algoritmos y lógica de decisión

- **Nombre del algoritmo:** Fusión RRF (`BM25Okapi` + Coseno) + Reranking Determinista
- **Fórmulas:**
  - IDF propio (fallback): $\text{IDF}(t) = \ln\left(1 + \frac{N - \text{df}(t) + 0.5}{\text{df}(t) + 0.5}\right)$.
  - RRF: $\text{Score}_{\text{RRF}}(d) = \frac{1}{60 + r_{\text{denso}}(d)} + \frac{1}{60 + r_{\text{BM25}}(d)}$.
  - `RerankerDeterminista`: combina `relevancia_base`, `ratio_texto` (coincidencia de tokens únicos en cuerpo), `ratio_meta` (coincidencia en ruta o símbolo AST) y `penalizacion_tamano` si supera `presupuesto_tokens`.
- **Ejemplo práctico:** Un documento en posición `1` en BM25 y `2` en vectorial obtiene $1/61 + 1/62 = 0.01639 + 0.01613 = 0.03252$, superando a otro que solo aparece `1` en una sola lista ($1/61 = 0.01639$).
- **Casos especiales:** Sin servidor de embeddings activo, degrada limpiamente a ranking léxico BM25 sin lanzar excepciones silenciosas.

## 6. Elección tecnológica

Python estándar (`re`, `math`, `sqlite3`) con aceleración opcional `numpy` / `rank_bm25` si están presentes.

## 7. Seguridad, rendimiento y mantenimiento

Excluye secretos y symlinks antes de indexar (`ADR-011`) y respeta delimitadores `<private>` (`ADR-012`).

## 8. Integración y pruebas

Cubierto por `tests/test_proyectos.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-15 | RRF real unificado | ADR-011 | Precisión léxica + semántica |
| 1.1 | 2026-11-16 | BM25Okapi + grafo multihop | ADR-012 | Contexto estructural completo |
| 1.2 | 2026-11-28 | `RerankerDeterminista` (M4) | ADR-015 | Mejor orden sin coste LLM |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-011`, `ADR-012`, `ADR-015`
- **Módulos relacionados:** `docs/MODULOS/proyectos_rag_y_grafo_ast.md`
