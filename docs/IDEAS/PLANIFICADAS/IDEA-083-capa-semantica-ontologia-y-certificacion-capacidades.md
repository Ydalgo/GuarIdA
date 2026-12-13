# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Capa semántica de ontología y certificación de capacidades (inspirado en `NVIDIA Auto Ontology`)
- **Identificador:** IDEA-083
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** RAG / Conocimiento (`IDEA-048`), Registro de Capacidades (`IDEA-058`) y MCP

## 2. Origen y motivación

**¿De dónde surge la idea?**

Estudio de `NVIDIA/auto-ontology` (licencia Apache 2.0), que construye una capa semántica entre consultas en lenguaje natural y bases de datos reales con borradores revisables, métricas certificadas, trazabilidad y servidor MCP de solo lectura.

**¿Qué necesidad o mejora aborda?**

Evita que distintos agentes o consultas interpreten de forma ambigua conceptos de negocio, esquemas de datos o capacidades disponibles, y establece que el conocimiento descubierto debe certificarse antes de usarse en producción.

## 3. Descripción de la propuesta

Adoptar únicamente el patrón conceptual y de datos (descartando el despliegue de su stack pesado multi-servicio; ver `IDEA-087`):
1. **Ontología de capacidades y recursos:** describir semánticamente cada herramienta, requisito, límite y salida esperada en SQLite.
2. **Flujo borrador -> validación -> certificación:** distinguir entre capacidad descubierta, capacidad probada y capacidad certificada/autorizada.
3. **Consultas MCP de solo lectura trazables:** devolver resultado junto con la fuente/consulta exacta verificada.

## 4. Beneficios esperados

- Menor ambigüedad en enrutamiento multi-agente y consultas sobre datos estructurados.
- Trazabilidad completa de por qué un agente eligió un recurso o métrica.

## 5. Riesgos, coste y dependencias

- Sobrecarga de mantenimiento si se obliga a certificar manualmente recursos triviales; debe ser progresivo.

## 6. Alternativas o enfoques posibles

- Desplegar el stack completo de `NVIDIA/auto-ontology` (descartado en `IDEA-087` por peso y puertos internos sin auth) vs. implementar la capa ontológica ligera sobre el SQLite actual de GuarIdA (viable).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Alinear el esquema con `IDEA-048` (ontologías) e `IDEA-058` (registro dinámico de capacidades).
- **Referencias vinculadas:** [`IDEA-048`](IDEA-048-gestion-conocimiento-compartido-y-ontologias.md), [`IDEA-058`](..\IMPLEMENTADAS\IDEA-058-registro-dinamico-capacidades-compartidas.md), [`IDEA-087`](../DESCARTADAS/IDEA-087-servicios-cloud-abliteration-y-stack-completo-auto-ontology.md).
