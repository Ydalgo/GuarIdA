# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Descubrimiento dinamico y carga bajo demanda de herramientas MCP y servicios locales
- **Identificador:** IDEA-041
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Hub MCP / Transversal (Nivel 2, Prioridad 10)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Habilidad transversal clave para escalar sin saturar el contexto del modelo.

**¿Qué necesidad o mejora aborda?**

Evita cargar decenas de esquemas de herramientas en cada prompt; el agente descubre e inyecta solo las herramientas relevantes para la tarea actual.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Registro dinamico de capacidades (MCP, APIs, scripts, CLI) con busqueda semantica de herramientas.
- Carga/descarga bajo demanda en la sesion segun el perfil y la intencion detectada.

**Tecnologías y referentes Open Source asociados:** `MCP Registry, FastMCP, indice semantico local (IndiceVectorial)`.

## 4. Beneficios esperados

- Permite escalar a decenas de habilidades sin degradar modelos locales de 7B-32B.

## 5. Riesgos, coste y dependencias

- Riesgo de no encontrar la herramienta adecuada si la descripcion es ambigua; evaluar con `IDEA-033`.

## 6. Alternativas o enfoques posibles

- 1) Inyectar todas las herramientas siempre. 2) Descubrimiento semantico + perfiles (`IDEA-014`) (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Disenar junto al Hub MCP de `IDEA-014` reutilizando `IndiceVectorial` de GuarIdA.
- **Referencias vinculadas:** `src/guarida_manager/indice_hibrido.py`, `IDEA-014`, `IDEA-033`
