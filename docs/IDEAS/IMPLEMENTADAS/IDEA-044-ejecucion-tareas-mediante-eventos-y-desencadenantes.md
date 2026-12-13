# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Motor de eventos, cron local y triggers (archivo, webhook, alerta o cambio web) para agentes
- **Identificador:** IDEA-044
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Automatizacion / Transversal (Nivel 1-2)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Habilidad transversal para pasar de agentes reactivos a agentes proactivos controlados.

**¿Qué necesidad o mejora aborda?**

Permite disparar flujos de GuarIdA ante eventos locales (cambio en carpeta, webhook de Traccar/Wazuh, cron programado o alerta de vigilancia).

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Bus de eventos ligero en Python con triggers temporales (cron), de filesystem, webhooks y colas.
- Ejecucion sujeta a presupuestos (`IDEA-050`) y politicas de permisos (`IDEA-043`).

**Tecnologías y referentes Open Source asociados:** `APScheduler / Temporal / Prefect / watchdog`.

## 4. Beneficios esperados

- Automatizacion desatendida segura para vigilancia, backups, informes y alertas.

## 5. Riesgos, coste y dependencias

- Bucle infinito de eventos si un trigger modifica aquello que observa; usar debounce y limites.

## 6. Alternativas o enfoques posibles

- 1) Solo ejecucion manual desde chat/web. 2) Bus de triggers acotado por presupuesto (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Implementar tras `IDEA-020` (ejecucion reanudable) e `IDEA-043` (permisos).
- **Referencias vinculadas:** `IDEA-012`, `IDEA-020`, `IDEA-034`, `IDEA-043`
