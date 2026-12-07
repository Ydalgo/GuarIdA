# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Gestion avanzada de documentos, OCR manuscrito, comparacion de versiones y bases de conocimiento
- **Identificador:** IDEA-022
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** RAG / Proyectos (proyectos.py)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Ampliacion del bloque documental de `IDEA-014`.

**¿Qué necesidad o mejora aborda?**

Complementa Docling/OCR con manuscritos, comparacion de versiones, deduplicacion semantica y vigilancia continua de carpetas.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Extraccion de tablas complejas, reconocimiento manuscrito y clasificacion documental automatica.
- Comparacion de versiones, extraccion de entidades/relaciones y deduplicacion semantica.
- Construccion de bases de conocimiento, expedientes e indexacion incremental por vigilancia.

**Tecnologías y referentes Open Source asociados:** `Apache Tika, Unstructured, Marker, Tesseract, PaddleOCR, OpenRefine`.

## 4. Beneficios esperados

- Ingesta documental de grado profesional 100 % offline.

## 5. Riesgos, coste y dependencias

- Peso de modelos OCR/layout adicionales; mantener como extras opcionales.

## 6. Alternativas o enfoques posibles

- 1) Solo chunking basico + Docling. 2) Pipeline modular con Marker/PaddleOCR/Unstructured bajo demanda (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Integrar tras `IDEA-012` (file watcher) y `IDEA-014` (Docling).
- **Referencias vinculadas:** `src/guarida_manager/proyectos.py`, `IDEA-012`, `IDEA-014`
