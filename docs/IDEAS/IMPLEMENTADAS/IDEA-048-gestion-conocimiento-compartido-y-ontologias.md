# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Ontologias de dominio y glosarios compartidos entre proyectos, RAG y agentes
- **Identificador:** IDEA-048
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Conocimiento / RAG (Nivel 1-3)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Complemento semantico de `IDEA-019` (memoria) y `proyectos.py`.

**¿Qué necesidad o mejora aborda?**

Define vocabularios controlados, entidades canonicas y relaciones de negocio por dominio para que todos los agentes usen los mismos conceptos.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Esquemas de entidades y relaciones reutilizables por dominio (software, legal, clinico, logistica).
- Mapeo automatico entre terminos del usuario, esquema de BD y grafo de conocimiento.

**Tecnologías y referentes Open Source asociados:** `JSON-LD, RDF/OWL ligero o tablas de ontologia en SQLite`.

## 4. Beneficios esperados

- Reduce ambiguedades semanticas entre agentes especialistas y mejora el RAG.

## 5. Riesgos, coste y dependencias

- Sobrecarga de mantenimiento si se exigen ontologias rigidas; usar esquemas ligeros evolutivos.

## 6. Alternativas o enfoques posibles

- 1) Solo texto libre en RAG. 2) Ontologias ligeras opcionales por proyecto (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Abordar tras consolidar la memoria semantica de `IDEA-019`.
- **Referencias vinculadas:** `IDEA-019`, `src/guarida_manager/proyectos.py`
