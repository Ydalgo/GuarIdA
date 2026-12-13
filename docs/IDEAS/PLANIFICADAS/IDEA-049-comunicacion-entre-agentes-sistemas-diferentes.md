# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Interoperabilidad y federacion entre agentes de distintos sistemas (A2A / MCP distribuido)
- **Identificador:** IDEA-049
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Protocolos / Federacion (Nivel 2)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Habilidad transversal para colaborar con agentes externos o instancias remotas de GuarIdA.

**¿Qué necesidad o mejora aborda?**

Permite delegar o recibir tareas desde otros agentes (OpenCode, Claude, Codex o un GuarIdA en otro servidor) mediante un protocolo estandarizado y autenticado.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Contrato de mensajes entre agentes externos, autenticacion mutua y politicas de intercambio.
- Filtrado estricto Búnker (`sanitizer.py`) antes de compartir contexto fuera del nodo local.

**Tecnologías y referentes Open Source asociados:** `Protocolo A2A (Agent2Agent), MCP over Streamable HTTP/SSE, mTLS/OIDC`.

## 4. Beneficios esperados

- Permite arquitecturas distribuidas (p. ej. nodo ligero en portatil delegando a nodo GPU en oficina).

## 5. Riesgos, coste y dependencias

- Riesgo de fuga de datos entre nodos; requiere cifrado y sanitizacion obligatoria.

## 6. Alternativas o enfoques posibles

- 1) Solo agentes locales en un proceso. 2) Pasarela A2A/MCP autenticada opcional (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Evaluar tras consolidar `IDEA-029` (identidad/cifrado) e `IDEA-042`.
- **Referencias vinculadas:** `IDEA-029`, `IDEA-042`, `src/guarida_manager/web/tunnel.py`
