# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Descubrimiento inteligente de herramientas, repositorios Open Source y servicios MCP
- **Identificador:** IDEA-052
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Capability Factory / Descubrimiento

## 2. Origen y motivación

**¿De dónde surge la idea?**

Subsistema de investigacion de `IDEA-051`.

**¿Qué necesidad o mejora aborda?**

Permite que el agente no necesite conocer de antemano todas las herramientas del mercado, sino localizarlas cuando surge una carencia.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Consulta de catalogo local de GuarIdA antes de buscar fuera (estrategia Reutilizar).
- Busqueda controlada en registros MCP, PyPI/npm, GitHub y documentacion oficial (sujeto a modo online/opt-in).

**Tecnologías y referentes asociados:** `Registro MCP, GitHub API, PyPI/npm metadata, SearXNG / Playwright (`IDEA-013`/`034`)`.

## 4. Beneficios esperados

- Reduce instalaciones redundantes y encuentra soluciones actualizadas bajo demanda.

## 5. Riesgos, coste y dependencias

- En entornos 100 % air-gapped debe limitarse al catalogo local y repositorios internos pre-aprovisionados.

## 6. Alternativas o enfoques posibles

- 1) Lista estatica hardcodeada. 2) Descubrimiento hibrido local + web opt-in (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Integrar con `IDEA-041` (descubrimiento de herramientas) y politica offline del Bunker.
- **Referencias vinculadas:** `IDEA-013`, `IDEA-034`, `IDEA-041`, `IDEA-051`
