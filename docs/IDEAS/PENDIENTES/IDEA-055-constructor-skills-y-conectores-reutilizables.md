# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Constructor autonomo de Skills, wrappers MCP y perfiles de agentes especializados
- **Identificador:** IDEA-055
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Capability Factory / Construccion

## 2. Origen y motivación

**¿De dónde surge la idea?**

Subsistema de construccion de `IDEA-051` y Seccion 6 (agentes que crean agentes).

**¿Qué necesidad o mejora aborda?**

Tras instalar o descubrir una herramienta, el sistema necesita empaquetarla como una Skill/conector MCP reutilizable con esquema claro, ejemplos y limites.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Generacion automatica de wrapper MCP / Skill declarativa separando `Capability`, `Implementation` y `Policy`.
- Plantillas para crear nuevos perfiles de agentes especializados (instrucciones, herramientas permitidas y pruebas de competencia).

**Tecnologías y referentes asociados:** `FastMCP, plantillas JSON Schema, `orquestador_agentes.py``.

## 4. Beneficios esperados

- Convierte soluciones puntuales en piezas reutilizables para cualquier modelo compatible con GuarIdA.

## 5. Riesgos, coste y dependencias

- Codigo generado con bugs o esquemas ambiguos; obligatorio pasar `IDEA-056` antes de registrar.

## 6. Alternativas o enfoques posibles

- 1) Scripts sueltos de un solo uso. 2) Contratos MCP/Skill estandarizados y validados (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Implementar generador de plantillas Skill/MCP sobre `FastMCP` tras `IDEA-014`.
- **Referencias vinculadas:** `IDEA-014`, `IDEA-051`, `IDEA-056`, `IDEA-058`
