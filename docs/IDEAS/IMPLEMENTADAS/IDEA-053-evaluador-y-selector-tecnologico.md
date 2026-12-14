# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Evaluador y selector tecnologico multi-criterio (licencia, seguridad, hardware y mantenimiento)
- **Identificador:** IDEA-053
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Capability Factory / Evaluacion

## 2. Origen y motivación

**¿De dónde surge la idea?**

Subsistema de comparacion de `IDEA-051`.

**¿Qué necesidad o mejora aborda?**

Antes de instalar cualquier libreria o servidor MCP, el agente debe comparar alternativas de forma objetiva para evitar software abandonado, incompatible o inseguro.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Matriz de evaluacion: funcionalidad, licencia Open Source compatible, mantenimiento activo, compatibilidad SO/Python, consumo RAM/VRAM y seguridad.
- Verificacion de compatibilidad con `hardware.py` (CPU/RAM/VRAM disponible) y `runtime/python/`.

**Tecnologías y referentes asociados:** `Scoring multi-criterio sobre metadatos de paquetes, licencias SPDX y perfil `hardware.py``.

## 4. Beneficios esperados

- Evita instalar dependencias pesadas incompatibles con el equipo del usuario o con licencias restrictivas.

## 5. Riesgos, coste y dependencias

- Metadatos incompletos o repositorios enganosos; exigir umbral minimo de confianza y revision en Nivel 3/4.

## 6. Alternativas o enfoques posibles

- 1) Elegir el primer resultado de busqueda. 2) Scoring determinista + aprobacion por politica (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Definir rubrica de scoring y lista de licencias/fuentes permitidas en `Capability Factory`.
- **Referencias vinculadas:** `src/guarida_manager/hardware.py`, `IDEA-051`, `IDEA-059`
