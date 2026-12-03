# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Arquitectura Multi-Rol Especializada, Aprovisionamiento Flexible y Comparador de Cuantizaciones
- **Identificador:** ADR-004
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-04
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/guarida_manager/roles/`, `src/guarida_manager/tuning/comparator.py`, `src/guarida_manager/downloader/models.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Un único modelo generativo rígido no cubre bien todas las necesidades: los modelos de código no deben desperdiciar contexto conversando extensamente, el análisis de grafos AST requiere embeddings dedicados, las tareas de auditoría de seguridad requieren modelos sin censura (*abliterated*), y en hardware modesto hay que comparar cuantizaciones (`Q3_K_M` vs `Q4_K_M`) para saber cuál alcanza 32k tokens sin desbordar VRAM/GTT.

**Objetivo principal:**

Desacoplar el sistema en roles especializados, permitir modelos personalizados de Hugging Face y ofrecer gobernanza informativa no bloqueante junto a un comparador de cuantizaciones.

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Modelo monolítico único + bloqueo normativo estricto:** Limita flexibilidad, impide auditoría en modelos sin censura y fuerza al usuario a usar un único tamaño.
2. **Arquitectura Multi-Rol + Cesta en lote + Comparador KV + Gobernanza no bloqueante (Elegida):**
   - **Rol Chat/Conversacional** (ej. `Qwen2.5-3B`): fluido en español, traduce requisitos a JSON (`MensajeInterModelo`).
   - **Rol Coder** (ej. `Qwen2.5-Coder-7B`): sintaxis, diffs y herramientas.
   - **Rol Embedding** (ej. `BGE-M3`, `Nomic Embed`): vectorización AST/RAG.
   - **Gobernanza no bloqueante:** informa riesgos EU AI Act/copyright sin impedir la descarga privada local.
   - **Cesta multi-rol y modelos custom:** descarga en lote verificando espacio libre en disco y registro de cualquier repo/GGUF de Hugging Face.
   - **Comparador de cuantizaciones (`comparator.py`):** suma peso del modelo + KV Cache dinámica para 4k, 16k y 32k frente a VRAM/GTT real.

## 4. Funcionamiento interno

Cada rol se configura con su modelo asignado y se coordina mediante mensajes JSON normalizados (`MensajeInterModelo`). Antes de descargar en lote, el sistema valida espacio en disco y permite comparar la viabilidad de memoria por cuantización y longitud de contexto.

## 5. Algoritmos y lógica de decisión

- Cálculo de huella total = tamaño de pesos GGUF + memoria KV estimada a 4k/16k/32k tokens comparada frente al límite empírico de VRAM/GTT.

## 6. Elección tecnológica

Python estándar (`dataclasses`, `json`) integrado con `CatalogoModelos` y `comparator.py`.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** El usuario mantiene soberanía total; los dictámenes normativos son transparentes pero nunca bloquean uso privado I+D.
- **Rendimiento:** Evita cargar modelos pesados para tareas conversacionales simples.

## 8. Integración y pruebas

Cubierto por `tests/test_roles.py`, `tests/test_comparator.py` y `tests/test_downloader.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-04 | ADR 0004 original | Especialización por roles y libertad de catálogo | Base multi-rol de GuarIdA |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-003`, `ADR-009`, `ADR-017`
- **Módulos relacionados:** `docs/MODULOS/roles_y_seguridad_bunker.md`, `docs/MODULOS/aprovisionamiento_y_modelos.md`
- **Algoritmos relacionados:** `docs/ALGORITMOS/comparativa_empirica_modelos.md`
