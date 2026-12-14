# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Data Loss Prevention (DLP): Control de trafico saliente y prevencion de filtraciones
- **Identificador:** IDEA-071
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Seguridad / Privacidad (security/sanitizer.py, web/tunnel.py)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Extension natural del Bunker de privacidad de GuarIdA frente a agentes con acceso web/red.

**¿Qué necesidad o mejora aborda?**

Si un agente manipulado lee un secreto o archivo privado y tiene acceso a red/Playwright/HTTP, puede exfiltrar datos codificados en URLs o peticiones.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Inspeccion DLP obligatoria en toda salida hacia red, herramientas externas o servidores MCP remotos.
- Bloqueo de dominios no autorizados (egress filtering), deteccion de tokens/PII y cuarentena ante sospecha.

**Tecnologías y referentes asociados:** ``security/sanitizer.py`, reglas DLP/regex/entropia, proxy/egress allowlist`.

## 4. Beneficios esperados

- Cierra la brecha entre lectura de archivos locales y herramientas con conectividad.

## 5. Riesgos, coste y dependencias

- Exfiltracion esteganografica o muy fragmentada es dificil de detectar al 100 %; combinar con `IDEA-043` (aislar sesiones privadas de navegacion abierta).

## 6. Alternativas o enfoques posibles

- 1) Sanitizar solo prompts al LLM. 2) DLP en todo trafico saliente + separacion estricto-offline vs online (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Extender `security/sanitizer.py` hacia salidas de herramientas y conectar con `IDEA-013` / `IDEA-061`.
- **Referencias vinculadas:** `src/guarida_manager/security/sanitizer.py`, `IDEA-013`, `IDEA-061`
