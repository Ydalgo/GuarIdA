# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Benchmark Automático y Scoring de Motores de Embeddings RAG
- **Identificador:** ALG-EMBEDDINGS-RAG
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-02
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Verificado
- **Ubicación en el proyecto:** `app/guarida_manager/tuning/bateria.py` (`_obtener_corpus_embedding_rag`, `ejecutar_escenario_embedding_rag`), `app/guarida_manager/web/server.py`, `app/guarida_manager/web/static/app.js`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

En modelos de embeddings (`nomic-embed-text`, `bge-m3`, `jina-code`, `snowflake-arctic`, `all-minilm`), la velocidad pura en `emb/s` no mide si el modelo recupera realmente el documento correcto cuando el usuario pregunta con sinónimos o paráfrasis en varios idiomas o busca símbolos de código Python/AST.

**Objetivo principal:**

Medir objetivamente cada modelo de embeddings descargado sobre un corpus RAG controlado y determinar automáticamente tres ganadores: **Ganador Global**, **Ganador Idioma** y **Ganador Código**.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Medir solo latencia `/embedding` con textos genéricos o elegir un modelo fijo en el catálogo.
- **Solución elegida:** Corpus sintético controlado de 12 documentos (6 localizados en `es`/`en`/`sv` + 6 fragmentos Python/AST reales) evaluado con 8 consultas parafraseadas (4 de idioma + 4 de código), sin coincidencia literal exacta de palabras clave triviales (`ADR-018`).

## 4. Funcionamiento interno

1. Se arranca temporalmente `llama-server --embedding` con el modelo candidato.
2. Se vectorizan los 12 documentos del corpus (`es`/`en`/`sv` + código) y las 8 consultas midiendo el tiempo total para calcular `emb_por_s`.
3. Para cada consulta, se ordenan los 12 documentos por similitud coseno descendente.
4. Se calculan posición del documento esperado (`rank`), acierto `Top-1`, `Recall@3`, `MRR`, margen coseno frente al mejor distractor, desglose `idioma_pct` / `codigo_pct` y `score_general`.
5. Al comparar todos los modelos disponibles en Fase 4, se eligen los ganadores `global`, `idioma` y `codigo`.

## 5. Algoritmos y lógica de decisión

- **Nombre del algoritmo:** Evaluación RAG Multi-Métrica de Embeddings (`MRR`, `Top-1`, `Recall@3`, Margen Coseno)
- **Objetivo:** Medir calidad de recuperación semántica, separación de señal/ruido y velocidad.
- **Principio de funcionamiento:** Similitud coseno $\cos(\vec{q}, \vec{d}) = \frac{\vec{q}\cdot\vec{d}}{\|\vec{q}\|\|\vec{d}\|}$ sobre corpus de 12 documentos (6 idioma + 6 código) y 8 queries (4 idioma + 4 código).
- **Variables y parámetros:**
  - $N = 8$ consultas ($4$ de idioma, $4$ de código).
  - $\text{rank}_i \in \{1..12\}$: posición del documento objetivo en el ranking coseno de la consulta $i$.
  - $\text{margen}_i = \text{sim}_{\text{objetivo}} - \max_{j \neq \text{objetivo}} \text{sim}_j$.
  - $\text{emb\_por\_s}$: embeddings procesados por segundo (`20` llamadas totales / tiempo).
- **Criterios de evaluación y ponderaciones:**
  - $\text{top1\_pct} = 100 \cdot \frac{1}{N}\sum \mathbb{I}(\text{rank}_i = 1)$
  - $\text{recall3\_pct} = 100 \cdot \frac{1}{N}\sum \mathbb{I}(\text{rank}_i \le 3)$
  - $\text{mrr\_pct} = 100 \cdot \frac{1}{N}\sum \frac{1}{\text{rank}_i}$
  - $\text{precision\_pct} = 0.45 \cdot \text{mrr\_pct} + 0.30 \cdot \text{top1\_pct} + 0.25 \cdot \text{recall3\_pct}$
  - $\text{vel\_norm} = \min\left(100.0,\; \frac{\text{emb\_por\_s}}{40.0} \times 100.0\right)$
  - $\text{margen\_norm} = \max\left(0.0,\; \min\left(100.0,\; \frac{\text{margen\_coseno}}{0.20} \times 100.0\right)\right)$
  - $\text{score\_general} = 0.65 \cdot \text{precision\_pct} + 0.20 \cdot \text{vel\_norm} + 0.15 \cdot \text{margen\_norm}$
- **Reglas de decisión (Ganadores):**
  - **Ganador Global:** mayor `score_general` (desempate por `mrr_pct`).
  - **Ganador Idioma:** mayor `idioma_pct` (desempate por `score_general`).
  - **Ganador Código:** mayor `codigo_pct` (desempate por `score_general`).
- **Ejemplo práctico:**
  - Si un modelo acierta 7/8 en Top-1 (`87.5%`), 8/8 en Top-3 (`100%`), `mrr_pct = 93.75%`, `margen_coseno = 0.16`, `emb_por_s = 32.0`:
    - `precision_pct = 0.45*93.75 + 0.30*87.5 + 0.25*100 = 42.1875 + 26.25 + 25.0 = 93.4375`
    - `vel_norm = min(100, (32/40)*100) = 80.0`
    - `margen_norm = min(100, (0.16/0.20)*100) = 80.0`
    - `score_general = 0.65*93.4375 + 0.20*80.0 + 0.15*80.0 = 60.734 + 16.0 + 12.0 = 88.73`
- **Casos especiales:** Si un vector tiene norma cero o falla `/embedding`, su similitud se trata como `0.0` y se registra el fallo explícitamente sin abortar el resto de modelos.
- **Limitaciones conocidas:** Corpus acotado a 12 documentos representativos para mantener la ejecución rápida en Fase 4 (<1 minuto por modelo).

## 6. Elección tecnológica

Python estándar (`math`, `time`) + endpoint `/embedding` de `llama-server`.

## 7. Seguridad, rendimiento y mantenimiento

100 % offline; el servidor de embeddings temporal se detiene siempre en bloque `finally` tras evaluar cada modelo.

## 8. Integración y pruebas

Cubierto por `tests/test_tuning.py` (22/22 OK) y `tests/test_web.py` (20/20 OK).

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-02 | Benchmark RAG automático de embeddings | ADR-018 | Selección empírica Global/Idioma/Código |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-009`, `ADR-018`
- **Módulos relacionados:** `docs/MODULOS/motor_afinamiento_y_tuning.md`, `docs/MODULOS/interfaz_web_y_tuneles.md`
