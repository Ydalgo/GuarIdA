# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Investigacion web autonoma multi-fuente, contraste y vigilancia continua de cambios
- **Identificador:** IDEA-034
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Web / Inteligencia (Nivel 3B)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Evolucion de `IDEA-013` (Playwright) hacia vigilancia e inteligencia continua.

**¿Qué necesidad o mejora aborda?**

Pasa de navegar bajo demanda a monitorizar webs, repositorios, normativas, precios y publicaciones cientificas generando alertas e informes periodicos.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Busquedas simultaneas multi-fuente, comparacion y verificacion de afirmaciones.
- Monitorizacion de webs/repos/precios/normativas/patentes, extraccion estructurada, informes y alertas.

**Tecnologías y referentes Open Source asociados:** `SearXNG, Scrapy, RSS, Changedetection.io, Firecrawl, Crawl4AI, OpenAlex`.

## 4. Beneficios esperados

- Vigilancia tecnologica y contraste automatizado 100 % autoalojado.

## 5. Riesgos, coste y dependencias

- Consumo de red/almacenamiento y riesgo de *prompt injection* web; aplicar aislamiento de `IDEA-013`.

## 6. Alternativas o enfoques posibles

- 1) Busquedas manuales puntuales. 2) Pipeline SearXNG + Changedetection.io + Crawl4AI con triggers (`IDEA-044`) (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Implementar sobre `IDEA-013`, `IDEA-044` (eventos) e `IDEA-050` (presupuesto).
- **Referencias vinculadas:** `IDEA-013`, `IDEA-018`, `IDEA-044`, `IDEA-050`
