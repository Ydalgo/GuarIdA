# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Registro dinamico de capacidades (Capability -> Implementation -> Policy) compartido entre agentes
- **Identificador:** IDEA-058
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Capability Factory / Registro (Nivel 2)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Pieza central de desacoplamiento tecnologico de `IDEA-051`.

**¿Qué necesidad o mejora aborda?**

Permite que distintas implementaciones (p. ej. `OpenCV` vs `YOLO` vs API) satisfagan una misma `Capability`, y que distintos agentes compartan implementaciones bajo politicas diferentes.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Catalogo centralizado en SQLite que separa `Capability`, `Implementation` y `Policy`.
- Publicacion inmediata de capacidades validadas (`IDEA-056`) para todos los agentes autorizados.

**Tecnologías y referentes asociados:** `SQLite (`config.db` / `capacidades.db`), JSON Schema, `IDEA-041``.

## 4. Beneficios esperados

- Desacopla el conocimiento del agente de una libreria concreta y evita duplicar instalaciones.

## 5. Riesgos, coste y dependencias

- Inconsistencias de esquema si cambian contratos de entrada/salida; versionar contratos por `Capability`.

## 6. Alternativas o enfoques posibles

- 1) Acoplar cada agente a herramientas concretas. 2) Registro desacoplado Capability/Implementation/Policy (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Definir el modelo de datos de `Capability`, `Implementation` y `Policy` como primer ADR de la Capability Factory.
- **Referencias vinculadas:** `IDEA-041`, `IDEA-051`, `IDEA-059`, `IDEA-060`
