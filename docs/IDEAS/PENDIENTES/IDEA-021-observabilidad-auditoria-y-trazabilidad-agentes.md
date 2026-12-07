# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Observabilidad, auditoria de llamadas MCP y trazabilidad integral de agentes
- **Identificador:** IDEA-021
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Observabilidad / Telemetria (telemetry.py, web/server.py)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta arquitectonica de plataforma (Prioridad 3 del Top-10).

**¿Qué necesidad o mejora aborda?**

`telemetry.py` registra logs categorizados, pero faltan trazas paso a paso de herramientas MCP, deteccion de bucles, reproduccion de sesiones y comparativa de agentes.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Registro estructurado de acciones de agentes, llamadas MCP, tokens, latencia y RAM/CPU/GPU.
- Reproduccion de sesiones, deteccion de bucles/anomalias y auditoria de modificaciones en archivos.
- Trazabilidad de decisiones/fuentes y panel de rendimiento individual y colectivo.

**Tecnologías y referentes Open Source asociados:** `OpenTelemetry, Langfuse, Phoenix, Grafana, Prometheus`.

## 4. Beneficios esperados

- Diagnostico inmediato de fallos, comparacion objetiva entre modelos y auditoria completa en local.

## 5. Riesgos, coste y dependencias

- Sobrecarga de almacenamiento en `datos/`; requiere rotacion y retencion configurable.

## 6. Alternativas o enfoques posibles

- 1) Solo consola de texto actual. 2) Trazas compatibles OpenTelemetry en SQLite + exportador opcional Langfuse/Grafana (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Extender `telemetry.py` con `trace_id`/`span_id` por turno de agente y vista de trazas en Fase 9.
- **Referencias vinculadas:** `src/guarida_manager/telemetry.py`, `src/guarida_manager/web/server.py`
