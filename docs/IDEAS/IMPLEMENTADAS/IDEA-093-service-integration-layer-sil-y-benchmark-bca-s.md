# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Service Integration Layer (SIL), Gestor de Autoridad y Benchmark de Gestión de Servicios (`BCA-S`)
- **Identificador:** IDEA-093
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Implementada (Fase 1 Sandbox + Fase 2 Conectores Reales IMAP/SMTP, CalDAV, Telegram Bot y REST OAuth)
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Nuevo subsistema `servicios/` (SIL + Autoridad + Colas persistentes), `evaluacion/` (`BCA-S01..S10`), `web/server.py` (Modo Búnker y aprobaciones)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Evolución respecto a la mención inicial de conectores IMAP/Calendario en `IDEA-014` y al Benchmark Agéntico `BCA` (`ADR-031`): pasar de invocar herramientas locales aisladas a orquestar procesos personales y profesionales completos entre calendarios, correo, mensajería, contactos y tareas bajo permisos estrictos.

**¿Qué necesidad o mejora aborda?**

Evitar conectores ad-hoc por agente, aislar los secretos OAuth del modelo, controlar acciones irreversibles mediante políticas/aprobaciones/auditoría e idempotencia, y medir la gestión de servicios reales y flujos prolongados mediante `BCA-S`.

## 3. Descripción de la propuesta

1. **Separación en 4 capas:** Servicios conectados -> Herramientas normalizadas (`calendar.*`, `mail.*`, `messaging.*`, `contacts.*`) -> Capacidades del agente -> Autoridad y permisos.
2. **Service Integration Layer (SIL):** adaptadores intercambiables (Google Workspace, Microsoft Graph, CalDAV, IMAP/SMTP, Telegram Bot API, WhatsApp Business API) respetando `modo_bunker_cerrado`.
3. **Gestor Centralizado de Autoridad:** `Permiso`, `Política`, `Aprobación` humana explícita, `Auditoría` e idempotencia ante fallos parciales.
4. **Ejecución persistente multi-turno:** colas de trabajo y eventos en SQLite para flujos asíncronos (esperar respuesta, recordatorios programados, detectar correos).
5. **Subcategoría `BCA-S` (`BCA-S01` a `BCA-S10`):** evaluación reproducible (con sandbox offline) de flujos multi-servicio y recuperación ante operaciones parciales.

## 4. Beneficios esperados

- Añadir nuevos proveedores (p. ej. CalDAV o Proton/Nextcloud) sin reescribir agentes ni evaluaciones.
- Cero exposición de credenciales OAuth al contexto del modelo.
- Trazabilidad y seguridad ante envíos accidentales o duplicados.

## 5. Riesgos, coste y dependencias

- **Restricciones de APIs externas (WhatsApp Business vs personal, Telegram Bot API):** mitigado declarando capacidades explícitas por conector.
- **Fugas o acciones no deseadas con búnker abierto:** mitigado con aprobaciones obligatorias por defecto en escritura/envío y bloqueo total cuando `modo_bunker_cerrado=True`.
- **Dependencias:** `ADR-027` (aprobación de acciones), `ADR-031` (`evaluacion/` BCA) y `ADR-032`.

## 6. Alternativas o enfoques posibles

- Conectar servicios mediante scripts o herramientas MCP sueltas sin capa normalizada ni autoridad central (descartado por duplicación y riesgo de seguridad).
- **Enfoque elegido (`ADR-032`):** catálogo universal de capacidades/contratos SIL + Gestor de Autoridad + sandbox `BCA-S` primero, conectores reales después.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a implementación:** Aprobación de `ADR-032` e inicio por Fase 1 (contratos SIL + Gestor de Autoridad + sandbox `BCA-S01..S10` offline).
- **Referencias vinculadas:** [`ADR-032`](../../DECISIONES/ADR-032-service-integration-layer-autoridad-y-bca-s.md), [`ADR-031`](../../DECISIONES/ADR-031-evaluacion-integral-combinaciones-y-bca.md).
