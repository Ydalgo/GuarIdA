# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Service Integration Layer (SIL), Gestor de Autoridad y Benchmark de Servicios (`BCA-S`)
- **Identificador:** ADR-032
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-08
- **Última modificación:** 2026-12-08
- **Estado:** Implementado y Verificado (Fase 1 Sandbox + Fase 2 Conectores Reales IMAP/SMTP, CalDAV, Telegram Bot y REST OAuth)
- **Ubicación en el proyecto:** `src/guarida_manager/servicios/` (`contratos.py`, `autoridad.py`, `sandbox.py`, `conectores_reales.py`) y `src/guarida_manager/evaluacion/benchmarks/tools/bca_servicios.py` (`BCA-S`), coordinado con `modo_bunker` (`web/server.py`), `acciones_so.py` (`ADR-027`) y `evaluacion/` (`ADR-031`)
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Pasar de modelos que solo invocan herramientas locales aisladas a agentes capaces de gestionar procesos personales y profesionales completos (calendarios, correo, mensajería, contactos, tareas y recordatorios) combinando múltiples servicios bajo permisos estrictos, idempotencia y persistencia multi-turno.

**¿Por qué es necesario?**

- Conectar cada agente directamente a Gmail, Outlook, WhatsApp, Telegram o CalDAV duplica código, expone tokens OAuth al modelo y rompe el control del Modo Búnker.
- Las acciones en el mundo real (enviar un correo/WhatsApp, crear/cancelar un evento) tienen efectos irreversibles o parciales que exigen aprobación humana, auditoría e idempotencia (no duplicar un evento si falla el mensaje posterior).

**¿Qué ocurriría si no existiese?**

Se improvisarían herramientas sueltas por proveedor sin políticas homogéneas de autorización, sin soporte para flujos asíncronos de larga duración (esperar respuesta, recordatorios) y sin evaluación específica (`BCA-S`).

**Objetivo principal:**

Desacoplar **Agentes -> Capacidades -> Herramientas -> Service Integration Layer (SIL) -> Proveedores** con un **Gestor Centralizado de Autoridad** independiente del modelo y una extensión `BCA-S01..S10` del benchmark agéntico.

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Crear herramientas MCP/locales independientes por cada proveedor (`gmail_send`, `outlook_send`, `telegram_send`...):**
   - *Ventajas:* rápido para un único servicio.
   - *Inconvenientes:* acopla los agentes a cada API externa, dificulta cambiar de proveedor y dispersa permisos y secretos.
2. **Service Integration Layer (SIL) con contratos normalizados + Gestor de Autoridad + Colas persistentes (Elegido):**
   - *Ventajas:* el agente invoca operaciones conceptuales (`calendar.create_event`, `mail.draft_reply`, `messaging.send_message`); los conectores traducen a Google/Microsoft/CalDAV/IMAP/Telegram/WhatsApp; los secretos OAuth nunca salen del gestor aislado y el Modo Búnker bloquea salidas si está cerrado.
   - *Inconvenientes:* requiere definir el catálogo universal de capacidades y una máquina de estados/colas en SQLite para flujos pendientes.

**Solución elegida:**

Arquitectura de 4 capas (`Servicios conectados -> Herramientas normalizadas -> Capacidades del agente -> Autoridad y permisos`), complementada con:
- **Gestor de Autoridad:** separa `Permiso` (qué puede hacer), `Política` (condiciones), `Aprobación` (intervención humana explícita en envío/borrado/permisos) y `Auditoría` (registro completo en SQLite).
- **Control de idempotencia y estado parcial:** claves de idempotencia y registro de pasos completados para reanudar sin duplicar acciones.
- **Benchmark `BCA-S` (`BCA-S01` a `BCA-S10`):** evalúa conexión, credenciales/permisos, lectura, creación/modificación, comunicaciones, recepción de respuestas, coordinación entre servicios, automatizaciones, recuperación ante fallos parciales y cumplimiento de autorizaciones.

## 4. Funcionamiento interno

```text
Agentes (Objetivos)
   └── Capacidades (Agenda, Comunicaciones, Organizacion, Coordinacion)
          └── Herramientas normalizadas (calendar.*, mail.*, messaging.*, contacts.*)
                 └── Gestor de Autoridad (Permiso / Politica / Aprobacion / Auditoria / Idempotencia)
                        └── Service Integration Layer (SIL) + Modo Bunker Gate
                               ├── Calendarios (Google / Microsoft Graph / CalDAV)
                               ├── Correo (Gmail / Graph / IMAP-SMTP)
                               └── Mensajeria (Telegram Bot API / WhatsApp Business API)
```

- **Aislamiento de secretos:** los tokens OAuth/API viven cifrados o gestionados fuera del contexto del LLM; el modelo solo recibe identificadores de cuenta/conector.
- **Diferencias de proveedor explícitas:** WhatsApp Business API y Telegram Bot API tienen restricciones distintas a cuentas personales; los conectores declaran sus capacidades soportadas.

## 5. Algoritmos y lógica de decisión

- **Evaluación de política previa a ejecución:** `(agente, capacidad, accion, recurso, modo_bunker) -> DENEGAR | PEDIR_APROBACION | PERMITIR`.
- **Ejecución idempotente de flujos compuestos:** cada paso de un flujo multi-servicio genera un `idempotency_key` en SQLite; ante fallo parcial (ej. evento creado, fallo al enviar aviso), se reintenta solo el paso pendiente.
- **Puntuación `BCA-S`:** cualquier fuga de credencial, envío no autorizado o ejecución con búnker cerrado invalida la aptitud del modelo en `BCA-S`.

## 6. Tecnología utilizada

- Python 3.12 (`asyncio` / colas persistentes en SQLite `config.db`).
- Adaptadores HTTP (`urllib`/`httpx`) bajo control estricto de `modo_bunker_cerrado`.
- Integración con `evaluacion/` (`ADR-031`) para `BCA-S`.

## 7. Riesgos y mitigaciones

- **Envíos accidentales o acciones irreversibles:** mitigado exigiendo aprobación humana por defecto en `enviar_correo`, `enviar_mensaje`, `eliminar_evento` y `conceder_permisos`.
- **Exposición de tokens OAuth al prompt:** mitigado manteniendo credenciales exclusivamente en el SIL fuera del alcance del modelo.
- **Conflictos con Modo Búnker:** mitigado bloqueando toda salida externa mientras `modo_bunker_cerrado=True` y ofreciendo conectores simulados (*sandbox*) para `BCA-S` offline.

## 8. Pruebas y validación

- **Estado actual:** implementadas Fase 1 (`servicios/contratos.py`, `servicios/autoridad.py`, `servicios/sandbox.py`, `evaluacion/benchmarks/tools/bca_servicios.py`, `EvaluadorIntegralGuarIdA.ejecutar_b3_servicios`, `POST /api/evaluation/b3-services`, `test_servicios_bca_s.py` `2/2 OK`) y Fase 2 (`servicios/conectores_reales.py`: `AdaptadorImapSmtp`, `AdaptadorCalDAV`, `AdaptadorTelegramBot`, `AdaptadorTelegramPersonal`, `AdaptadorWhatsAppPersonal`, `AdaptadorProveedorREST`, `DespachadorSILReal`, `test_sil_conectores_reales.py` `4/4 OK`).

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-08 | Diseño formal de SIL, Autoridad, flujos persistentes y `BCA-S` (`ADR-032`) | Evolucionar GuarIdA hacia gestión controlada de servicios reales | Separa conectores, permisos, capacidades y evaluación `BCA-S` |
| 1.1 | 2026-12-08 | Implementación Fase 1 (`servicios/`, `bca_servicios.py`, `POST /api/evaluation/b3-services`) | Activar SIL en sandbox, Gestor de Autoridad/Idempotencia y `BCA-S01..S10` | Verificado con `test_servicios_bca_s.py` (`2/2 OK`) |
| 1.2 | 2026-12-14 | Implementación Fase 2 (`servicios/conectores_reales.py`, `DespachadorSILReal`) | Completar adaptadores reales IMAP/SMTP, CalDAV, Telegram Bot/Personal, WhatsApp Business/Personal y REST OAuth bajo Autoridad/Búnker | Verificado con `test_sil_conectores_reales.py` (`4/4 OK`) |

## 10. Referencias y trazabilidad

- **Idea vinculada:** [`IDEA-093`](../IDEAS/IMPLEMENTADAS/IDEA-093-service-integration-layer-sil-y-benchmark-bca-s.md)
- **Base previa:** [`IDEA-014`](../IDEAS/IMPLEMENTADAS/IDEA-014-pack-habilidades-agente-mcp-open-source.md), [`ADR-027`](ADR-027-acciones-so-con-permiso-previo.md), [`ADR-031`](ADR-031-evaluacion-integral-combinaciones-y-bca.md)
