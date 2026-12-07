# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Motor transversal de permisos, politicas por riesgo y aprobacion humana (Human-in-the-Loop)
- **Identificador:** IDEA-043
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Seguridad / Permisos (Nivel 4, Prioridad 2)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta arquitectonica transversal (Prioridad 2 del Top-10).

**¿Qué necesidad o mejora aborda?**

Unifica en un unico guardian las autorizaciones de todas las herramientas (terminal, archivos, web, AD, Ansible, ERP, envio de correos o actuaciones oficiales).

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Clasificacion de acciones por nivel de riesgo (solo lectura, workspace, red/sistema, irreversible).
- Cola de aprobacion humana en Web UI/CLI con vista previa exacta de comando/diff/impacto y expiracion.

**Tecnologías y referentes Open Source asociados:** `Politicas declarativas JSON/YAML en GuarIdA + Web UI Fase 7/9`.

## 4. Beneficios esperados

- Garantiza control humano real sea cual sea el modelo o la herramienta invocada.

## 5. Riesgos, coste y dependencias

- Friccion UX si pide confirmacion para acciones triviales; calibrar bien niveles por perfil.

## 6. Alternativas o enfoques posibles

- 1) Listas blancas aisladas por modulo. 2) Motor centralizado de permisos por herramienta y perfil (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Disenar ADR conjunto con `IDEA-020` antes de habilitar terminal abierta o Playwright.
- **Referencias vinculadas:** `src/guarida_manager/security/sanitizer.py`, `IDEA-013`, `IDEA-014`, `IDEA-020`
