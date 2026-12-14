# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Generacion dinamica de mini-interfaces HTML/widgets interactivos bajo demanda en la Web UI
- **Identificador:** IDEA-047
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Web UI / UX (web/static/, Nivel 2)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Habilidad transversal para presentar tablas, formularios, mapas o graficas sin programar pantallas fijas.

**¿Qué necesidad o mejora aborda?**

Cuando una tarea devuelve datos complejos (rutas, comparativas, formularios de aprobacion o graficas), el agente genera una vista interactiva segura dentro de la interfaz de GuarIdA.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Componentes declarativos seguros (tablas, formularios, graficos, mapas) renderizados en sandbox iframe/CSP.
- Sin ejecucion de scripts arbitrarios no sanitizados fuera del contrato UI.

**Tecnologías y referentes Open Source asociados:** `Web Components / JSON Schema Forms / Chart.js / Leaflet en sandbox CSP`.

## 4. Beneficios esperados

- Experiencia visual rica para cualquier nueva habilidad sin reescribir `index.html`.

## 5. Riesgos, coste y dependencias

- Riesgo XSS si se renderiza HTML sin aislamiento; usar esquema declarativo o iframe sandbox.

## 6. Alternativas o enfoques posibles

- 1) Solo texto Markdown en chat. 2) Widgets declarativos JSON en panel Fase 9 (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Definir catalogo minimo de widgets seguros en `web/static/`.
- **Referencias vinculadas:** `src/guarida_manager/web/static/app.js`, `IDEA-006`
