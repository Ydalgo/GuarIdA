# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** AI Red Team & Security Testing: Pruebas adversariales continuas contra prompts, RAG y MCP
- **Identificador:** IDEA-068
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Seguridad / Evaluacion (tests/, Nivel 5)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Fase 4 del pilar de seguridad (complemento de `IDEA-033`).

**¿Qué necesidad o mejora aborda?**

No basta con disenar defensas teoricas: hay que atacar continuamente a GuarIdA en sandbox con casos reales de prompt injection, exfiltracion y abuso de herramientas.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Suite automatizada de pruebas adversariales (inyeccion directa/indirecta, envenenamiento RAG/memoria, bypass de rutas y abuso MCP).
- Evaluacion periodica tras cambiar modelos, prompts de sistema o nuevas Skills (`IDEA-056`).

**Tecnologías y referentes asociados:** `Garak, Promptfoo Red Team, PyRIT, `pytest`/`unittest``.

## 4. Beneficios esperados

- Mide empiricamente si las barreras arquitectonicas resisten modelos comprometidos.

## 5. Riesgos, coste y dependencias

- Coste de tiempo/tokens de ejecucion; ejecutar en perfil nocturno o antes de releases.

## 6. Alternativas o enfoques posibles

- 1) Pruebas unitarias funcionales solamente. 2) Suite adversarial reproducible en `tests/`/`herramientas/` (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Crear bateria base de prompt injection y bypass contra el Security Broker (`IDEA-061`).
- **Referencias vinculadas:** `IDEA-033`, `IDEA-056`, `IDEA-061`
