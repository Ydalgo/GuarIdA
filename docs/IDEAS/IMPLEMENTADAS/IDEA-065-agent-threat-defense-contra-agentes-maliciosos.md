# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Agent Threat Defense: Proteccion contra ataques autonomos de IA, MCP maliciosos y escalada multiagente
- **Identificador:** IDEA-065
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Seguridad / Multi-Agente (mcp/, orquestador_agentes.py)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Fase 2 del pilar de seguridad (defensa frente a agentes externos o comprometidos).

**¿Qué necesidad o mejora aborda?**

Al interactuar con agentes o servidores MCP externos, estos pueden estar comprometidos o intentar contaminar la memoria compartida y escalar privilegios.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Regla estricta: ningun agente puede transmitir a otro permisos que el mismo no tenga autorizados.
- Aislamiento de memoria entre agentes, validacion de mensajes, reputacion de herramientas y limite de llamadas encadenadas.
- Deteccion de instrucciones sospechosas en respuestas de herramientas o agentes pares.

**Tecnologías y referentes asociados:** `Identidades por agente (`IDEA-061`), aislamiento de memoria (`IDEA-019`), OWASP Agentic AI`.

## 4. Beneficios esperados

- Frena ataques laterales, manipulacion en cadena y contaminacion entre agentes.

## 5. Riesgos, coste y dependencias

- Complejidad en flujos colaborativos legitimos; resolver con contratos de mensaje claros.

## 6. Alternativas o enfoques posibles

- 1) Confianza implicita entre agentes locales/MCP. 2) Cero escalada de delegacion + validacion mutua (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Implementar junto con `IDEA-061` y `IDEA-042` / `IDEA-049`.
- **Referencias vinculadas:** `IDEA-042`, `IDEA-049`, `IDEA-061`, `IDEA-070`
