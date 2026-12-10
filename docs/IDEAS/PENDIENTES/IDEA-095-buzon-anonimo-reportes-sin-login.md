# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Buzón anónimo de reportes de fallos y sugerencias sin login obligatorio en GitHub
- **Identificador:** IDEA-095
- **Fecha de propuesta:** 2026-12-10
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Web UI (`reporte_fallos.py`, `/api/feedback`), integraciones externas y soporte a usuarios

## 2. Origen y motivación

**¿De dónde surge la idea?**

Durante pruebas reales en un equipo doméstico se detectó que el flujo actual de `reporte_fallos.py` genera un enlace `https://github.com/<repo>/issues/new?...` que exige iniciar sesión en GitHub y puede fallar o resultar incómodo para usuarios sin cuenta de GitHub.

**¿Qué necesidad o mejora aborda?**

Permitir que cualquier usuario envíe reportes de fallos o sugerencias de forma anónima y sin necesidad de crear ni iniciar sesión en GitHub, manteniendo de manera **voluntaria** la opción de abrir el Issue con su propia cuenta si desea hacer seguimiento.

## 3. Descripción de la propuesta

Añadir un canal opcional de envío anónimo en el módulo de reportes (`/api/feedback` y pestaña de reportes en `app.js`):

1. **Envío anónimo mediante relay externo (Cloudflare Worker / endpoint HTTPS propio):** GuarIdA enviaría el reporte en JSON (título, descripción, pasos, contexto técnico opcional sin datos personales) por `POST` a un endpoint configurado cuando el usuario pulse «Enviar anónimo» (requiriendo Modo Búnker abierto). El relay externo custodiaría de forma privada el token de bot en el servidor (nunca en el código cliente de GuarIdA), aplicaría control anti-spam/rate-limit y crearía el Issue en `Ydalgo/GuarIdA` con etiqueta `anonimo`.
2. **Login voluntario:** Mantener el botón opcional «Abrir en GitHub con mi cuenta» para usuarios que sí quieran identificarse o adjuntar capturas manualmente en el hilo.

## 4. Beneficios esperados

- Elimina la fricción de registro/login en GitHub para usuarios finales no técnicos.
- Aumenta la tasa de reportes reales recibidos desde entornos domésticos o equipos modestos.
- Mantiene intacta la seguridad del repositorio al no incrustar ningún token ni credencial en el cliente.

## 5. Riesgos, coste y dependencias

- **Dependencias previas:** Requiere disponer de un dominio/servicio web o Cloudflare Worker desplegado por el mantenedor para alojar el endpoint relay y custodiar el secreto de GitHub.
- **Riesgos:** Posible spam automatizado sobre el endpoint público si no se añaden límites de tamaño, rate-limit por IP o validación básica en el relay; en Modo Búnker cerrado el envío remoto debe seguir bloqueado por política offline.
- **Coste técnico:** Bajo en el cliente GuarIdA; requiere mantenimiento mínimo del Worker externo.

## 6. Alternativas o enfoques posibles

- **Alternativa A (Recomendada cuando exista web/endpoint):** Relay ligero en Cloudflare Workers + botón voluntario de GitHub Issues.
- **Alternativa B:** Solo exportación local en `.json`/`.md` + enlace manual a GitHub Issues (estado actual, sin envío anónimo automático).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Disponer de un sitio web o endpoint público (p. ej. Cloudflare Worker) desplegado y operativo para recibir los `POST` anónimos.
- **Referencias vinculadas:** [`reporte_fallos.py`](../../../src/guarida_manager/reporte_fallos.py), [`ROADMAP.md`](../../ROADMAP.md).
