# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Árbol de Nodos AST, Compresión BPE, Búsqueda Híbrida RRF y Comparativa Cara a Cara
- **Identificador:** ADR-009
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-08
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `app/guarida_manager/projects/arbol_nodos.py`, `app/guarida_manager/engine/server.py`, `app/guarida_manager/downloader/models.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

En iGPUs con memoria compartida GTT, enviar archivos completos de código dispara el tiempo de prefill (`PP`), el consumo de caché KV, el TTFT y el ruido contextual que degrada modelos `Q4_K_M`. Además, los modelos de embeddings (BERT/Nomic/Jina/BGE) solo exponen `/embedding` y requieren ejecutarse en paralelo sin colisionar con el servidor generativo.

**Objetivo principal:**

Reducir drásticamente los tokens enviados por turno manteniendo precisión sintáctica mediante AST, poda de esqueleto, compresión BPE y búsqueda híbrida con caché SHA-256.

## 3. Análisis de alternativas y decisiones

**Solución elegida:**

1. **`ArbolNodosCodigo` (`arbol_nodos.py`):** Descompone Python vía `ast` en `NodoAST` (`MODULO`, `CLASE`, `FUNCION`, `METODO`) con firma, docstring, rango de líneas, jerarquía y `texto_para_embedding`.
2. **Poda de Esqueleto AST + `minificar_codigo_bpe`:** Para un método objetivo solo incluye la cabecera de su clase y el método; elimina comentarios `#`, docstrings redundantes, líneas en blanco y comprime indentación de 4 espacios a 1 espacio (~35–50 % ahorro BPE).
3. **Caché `_CACHE_EMBEDDINGS_AST` por SHA-256 + Fusión Híbrida:** Reutiliza vectores sin cambios en `0.0 ms` y combina coseno denso (70 %) + identificadores AST (30 %).
4. **Arquitectura dual de servidores + protección OOM Vulkan:** Instancia ligera `llama-server --embedding` en CPU en puerto dinámico; si el `.gguf` supera GTT disponible asigna `-ngl 0 -nkvo` (fallback `--device none`).

## 4. Funcionamiento interno

El código se parsea a AST, se extrae el subárbol relevante y se comprime antes de enviarlo al servidor generativo con `cache_prompt=True`.

## 5. Algoritmos y lógica de decisión

- Puntuación combinada inicial (70 % coseno + 30 % coincidencia léxica AST), posteriormente evolucionada a RRF real en `ADR-011` y BM25Okapi en `ADR-012`.

## 6. Elección tecnológica

Módulo estándar `ast` de Python, `hashlib` y protocolo HTTP local `/embedding`.

## 7. Seguridad, rendimiento y mantenimiento

**Resultados empíricos verificados (Intel Core i5-1135G7 + Intel Iris Xe, `qwen2.5-coder-7b-abliterated-q4` + `nomic-embed-text-v1.5`):**
- Tokens de prompt: `629` -> `164` (`163` en KV Cache, `1` evaluado) = **73,93 % ahorro (`3,84x` menos tokens)**.
- Overhead búsqueda AST: `0,20 ms`.
- Latencia total: `8363,49 ms` -> `3193,02 ms` (**`2,62x` más rápido**).
- Calidad de respuesta: `75,0 %` -> `87,5 %` (**+12,5 pp**).

## 8. Integración y pruebas

Cubierto por `tests/test_proyectos.py` y `tests/test_comparator.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-08 | ADR 0009 original | Reducción de contexto e iGPU | Aceleración >2.6x en Perfil B |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-010`, `ADR-011`, `ADR-012`, `ADR-015`
- **Módulos relacionados:** `docs/MODULOS/proyectos_rag_y_grafo_ast.md`, `docs/MODULOS/contexto_adaptativo_y_memoria.md`
- **Algoritmos relacionados:** `docs/ALGORITMOS/destilador_memoria_y_compresion.md`
