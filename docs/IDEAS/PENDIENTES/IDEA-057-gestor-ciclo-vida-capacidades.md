# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Gestor de ciclo de vida de capacidades (actualizar, mantener, desinstalar y revertir)
- **Identificador:** IDEA-057
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Capability Factory / Mantenimiento

## 2. Origen y motivación

**¿De dónde surge la idea?**

Subsistema de higiene operativa de `IDEA-051`.

**¿Qué necesidad o mejora aborda?**

Si el agente puede instalar capacidades, tambien debe poder limpiar dependencias obsoletas, actualizar versiones y revertir instalaciones defectuosas.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Snapshots/rollback atomico ante fallos de instalacion o regresiones tras actualizar.
- Deteccion de capacidades sin uso, limpieza de entornos huerfanos y desinstalacion limpia.

**Tecnologías y referentes asociados:** `Registro de manifiestos en SQLite, rollback de entornos virtuales/contenedores`.

## 4. Beneficios esperados

- Evita que el disco y el registro de GuarIdA se llenen de basura experimental.

## 5. Riesgos, coste y dependencias

- Desinstalar una dependencia compartida por otra Skill; resolver mediante manifiestos aislados por capacidad.

## 6. Alternativas o enfoques posibles

- 1) Solo acumulacion incremental. 2) Ciclo de vida completo con rollback y poda (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Asociar cada entorno de `IDEA-054` a un manifiesto versionado con contador de uso.
- **Referencias vinculadas:** `IDEA-051`, `IDEA-054`, `IDEA-058`
