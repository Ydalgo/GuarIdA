# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Gestion empresarial integral (ERP, CRM, RRHH, contabilidad, licitaciones y facturacion)
- **Identificador:** IDEA-032
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Empresa / ERP (Nivel 3B)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Ampliacion empresarial de `IDEA-014` e `IDEA-016` (finanzas).

**¿Qué necesidad o mejora aborda?**

Conecta el agente local con sistemas autoalojados de gestion de proyectos, CRM, contabilidad, inventario, proveedores, licitaciones y facturacion electronica.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Proyectos, CRM, RRHH, contabilidad, inventario, proveedores e incidencias.
- Gestion documental, contratacion/licitaciones, control de gastos, facturacion electronica y cumplimiento.

**Tecnologías y referentes Open Source asociados:** `ERPNext, Odoo, Dolibarr, Invoice Ninja, OpenProject, Plane`.

## 4. Beneficios esperados

- Automatizacion administrativa de pymes y autonomos manteniendo datos contables en servidor propio.

## 5. Riesgos, coste y dependencias

- Requiere ERP externo desplegado y permisos estrictos en operaciones contables/fiscales.

## 6. Alternativas o enfoques posibles

- 1) Solo hojas de calculo. 2) Conectores MCP a APIs de Odoo/ERPNext/Dolibarr (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Activar cuando exista despliegue ERP destino y control de permisos (`IDEA-043`).
- **Referencias vinculadas:** `IDEA-014`, `IDEA-016`, `IDEA-043`
