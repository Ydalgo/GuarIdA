# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** GuarIdA Capability Factory: Fabrica autonoma de capacidades y autoampliacion de agentes
- **Identificador:** IDEA-051
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Plataforma / Capability Factory (Nivel 2-5)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Linea estrategica fundacional: convertir GuarIdA en una plataforma autoampliable (Self-Extending Agent).

**¿Qué necesidad o mejora aborda?**

Evita programar manualmente cada especialidad: cuando un agente detecta una carencia, solicita a la fabrica investigar, evaluar, adquirir, construir y validar la nueva capacidad bajo gobernanza.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Servicio de plataforma independiente (Capability Factory) al que recurren los agentes.
- Separacion estricta entre Capability (que hace), Implementation (como lo hace) y Policy (bajo que condiciones).
- Arbol de decision previo a instalar: Reutilizar -> Descubrir -> Conectar -> Instalar -> Construir -> Combinar -> Delegar.
- Capacidad avanzada para que un agente generalista cree, pruebe y registre agentes especialistas cuando detecte una necesidad recurrente.

**Tecnologías y referentes asociados:** `Hub MCP, entornos virtuales/contenedores aislados, registro declarativo SQLite/JSON`.

## 4. Beneficios esperados

- GuarIdA evoluciona funcionalmente ante problemas nuevos sin modificar continuamente su nucleo.

## 5. Riesgos, coste y dependencias

- Riesgo de explosion de dependencias o ejecucion de codigo externo no verificado; requiere niveles de autonomia (`IDEA-059`) y sandbox (`IDEA-056`).

## 6. Alternativas o enfoques posibles

- 1) Instalar todas las herramientas de antemano. 2) Fabrica bajo demanda gobernada por politicas (elegida).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Abrir ADR maestro de `Capability / Implementation / Policy` y construir el flujo sobre `IDEA-020`, `IDEA-041` y `IDEA-043`.
- **Referencias vinculadas:** `IDEA-033`, `IDEA-041`, `IDEA-043`, `IDEA-052`..`IDEA-060`
