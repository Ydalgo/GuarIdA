# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** GuarIdA Security Core: Nucleo de seguridad determinista e independiente del modelo
- **Identificador:** IDEA-061
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Seguridad / Nucleo (security/, Nivel 4)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Pilar estrategico de autoproteccion (Fase 1 de seguridad, inspirado en OWASP Agentic AI).

**¿Qué necesidad o mejora aborda?**

El modelo de IA nunca debe ser la autoridad que decide si sus propias acciones son seguras. Se necesita un supervisor determinista y separado del proceso de inferencia.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Identity Manager: identidad criptografica unica por agente, servidor MCP y herramienta, con credenciales temporales y revocacion inmediata.
- Policy Engine: control estricto de que puede leer, modificar, ejecutar o instalar cada agente.
- Capability Security Broker: intermediario obligatorio entre modelo y herramientas (verificacion, validacion de parametros, limites y auditoria).
- Security Monitor y Recovery Manager: deteccion de anomalias, suspension de agentes y restauracion de estado.

**Tecnologías y referentes asociados:** `Supervisor determinista en Python (`security/`), RBAC/ABAC, JSON Schema validation`.

## 4. Beneficios esperados

- Incluso si el LLM sufre prompt injection o compromiso, el Security Broker bloquea operaciones no autorizadas.

## 5. Riesgos, coste y dependencias

- Latencia si el broker inspecciona cargas muy pesadas; mantener validaciones deterministas en memoria.

## 6. Alternativas o enfoques posibles

- 1) Confiar en system prompts de seguridad. 2) Security Broker determinista obligatorio (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Abrir ADR de Security Core como Fase 1 unificando `IDEA-043` y `security/sanitizer.py`.
- **Referencias vinculadas:** `src/guarida_manager/security/sanitizer.py`, `IDEA-043`, `IDEA-059`
