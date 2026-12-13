# ADR-046: Buzon Anonimo de Reportes de Fallos sin Login en GitHub (`IDEA-095`)

## 1. Identificacion del componente
- **Nombre:** Canal Opcional de Envio Anonimo via Relay Externo (`/api/feedback`)
- **Identificador:** `ADR-046`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Condicionado a despliegue de relay externo)
- **Ubicacion en el proyecto:** `src/guarida_manager/reporte_fallos.py`, `src/guarida_manager/web/routes/integrations.py`, `src/guarida_manager/web/static/app.js`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`reporte_fallos.py` genera enlaces a `github.com/.../issues/new` que exigen cuenta e inicio de sesion en GitHub, frenando reportes de usuarios domesticos.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Incrustar un token bot de GitHub en el codigo cliente de GuarIdA.
- **Alternativa B (elegida):** Mantener el flujo voluntario con cuenta GitHub y anadir un boton opcional «Enviar anonimo» (solo con Modo Búnker abierto) que envia un JSON sanitizado por `POST` a un relay HTTPS externo (p. ej. Cloudflare Worker del mantenedor) que custodia el secreto en servidor.

## 4. Funcionamiento interno
1. `reporte_fallos.py` genera el payload tecnico sin datos personales ni secretos.
2. Si el usuario elige envio anonimo y el búnker esta abierto, hace `POST` al endpoint relay configurado.
3. El relay aplica rate-limit/anti-spam y crea el Issue en `Ydalgo/GuarIdA` con etiqueta `anonimo`.

## 5. Algoritmos y logica de decision
Politica offline-first: si búnker cerrado o sin URL relay configurada, solo exporta reporte local `.json`/`.md` y enlace manual.

## 6. Eleccion tecnologica
Python 3.12 (`urllib`), `reporte_fallos.py` y relay HTTPS externo (Cloudflare Worker).

## 7. Seguridad, rendimiento y mantenimiento
Cero tokens en el cliente; rate-limiting y validacion de tamano en el relay externo.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** endpoint cliente `/api/feedback/anonymous` y tests con servidor relay mockeado.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-046` formalizando `IDEA-095` | Facilitar feedback sin cuenta GitHub | Mayor tasa de reportes |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-095`](../IDEAS/PLANIFICADAS/IDEA-095-buzon-anonimo-reportes-sin-login.md)
