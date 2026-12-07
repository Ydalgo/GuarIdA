# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Threat Intelligence: Inteligencia de amenazas, feeds de IOCs y vigilancia de exposicion
- **Identificador:** IDEA-066
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Seguridad / Inteligencia (Nivel 3B-4)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Fase 4 del pilar de seguridad (evolucion defensiva de `IDEA-015`).

**¿Qué necesidad o mejora aborda?**

Mantiene actualizado el conocimiento defensivo sobre vulnerabilidades, paquetes maliciosos (PyPI/npm/MCP) y campanas activas que afecten al entorno.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Correlacion de IOCs, CVEs y avisos de seguridad con el inventario local de GuarIdA y proyectos del usuario.
- Alertas tempranas ante dependencias vulnerables o repositorios comprometidos.

**Tecnologías y referentes asociados:** `MISP, OpenCTI, OSV.dev / NVD feeds, `IDEA-015``.

## 4. Beneficios esperados

- Anticipa riesgos de supply chain y vulnerabilidades antes de que sean explotadas.

## 5. Riesgos, coste y dependencias

- Requiere conectividad controlada para actualizar feeds; modo offline con snapshots locales.

## 6. Alternativas o enfoques posibles

- 1) Revision manual de CVEs. 2) Correlacion automatizada contra inventario local (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Conectar tras consolidar `IDEA-062` (host) e `IDEA-069` (SBOM/supply chain).
- **Referencias vinculadas:** `IDEA-015`, `IDEA-062`, `IDEA-069`
