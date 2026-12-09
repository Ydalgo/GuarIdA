# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Ingesta de enlaces web/intranet con rastreo configurable (único, mismo dominio o profundidad X) integrada en el RAG y grafo AST
- **Identificador:** IDEA-094
- **Fecha de propuesta:** 2026-12-09
- **Estado:** Pendiente
- **Prioridad estimada:** Media-Alta
- **Área del sistema afectada:** RAG / Proyectos (`proyectos.py`, `arbol_nodos.py`, `indice_hibrido.py`, `busqueda_web.py`, Web UI Fase 6/8)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta directa del usuario durante la evolución de GuarIdA tras optimizar el flujo de trabajo con repositorios locales y calibración.

**¿Qué necesidad o mejora aborda?**

Actualmente el sistema RAG de proyectos indexa únicamente ficheros y directorios locales. Muchas documentaciones técnicas, wikis corporativas, portales de intranet o referencias oficiales viven en URLs (HTML, Markdown remoto, documentación API, OpenAPI/JSON, etc.) y obligan al usuario a descargarlas manualmente para poder indexarlas.

## 3. Descripción de la propuesta

Permitir vincular **enlaces (URLs)** directamente dentro de un proyecto/repositorio RAG de GuarIdA (internet o intranet local), con tres modos de alcance seleccionables por el usuario al añadir el enlace:

1. **Solo este enlace (por defecto):** descarga y extrae únicamente la URL indicada.
2. **Recursivo dentro del mismo dominio / subruta:** rastrea enlaces internos pertenecientes al mismo host/dominio (o prefijo de ruta) respetando límites de seguridad y tamaño.
3. **Recursivo con profundidad `X` niveles (`max_depth`):** permite configurar hasta `X` saltos desde la URL semilla (con tope de páginas, tamaño máximo y deduplicación por URL canónica y hash de contenido).

El contenido extraído (HTML limpio a texto/Markdown estructurado por encabezados, bloques de código embebidos, JSON/YAML/OpenAPI o documentos descargados) pasa por la tubería nativa de GuarIdA:
- Segmentación estructural y **árbol de nodos / AST** cuando el contenido incluya código o estructura jerárquica (`arbol_nodos.py`).
- Indexación híbrida **BM25 + embeddings vectoriales** (`indice_hibrido.py`) y deduplicación en caché.
- Registro de la URL origen y fecha de captura en `documentos_proyecto` para re-sincronización incremental bajo demanda.

## 4. Beneficios esperados

- **Flujo unificado:** combinar código fuente local + documentación web/intranet oficial en un mismo proyecto RAG sin pasos manuales.
- **Trazabilidad:** citas exactas con URL fuente, sección y fragmentos relevantes en el chat.
- **Control estricto de alcance:** por defecto solo indexa la URL puntual (rápido y predecible), evitando descargas masivas accidentales salvo que el usuario active recursividad y profundidad `X`.

## 5. Riesgos, coste y dependencias

- **Seguridad y Búnker 100% offline:**
  - Debe respetar el estado del Búnker (bloquear URLs externas si el Búnker está cerrado, o exigir apertura explícita / excepción controlada para intranet local).
  - Protección **SSRF** y validación de esquemas (`http://` / `https://` únicamente), tamaño máximo por página/lote, timeout por petición y respeto opcional de `robots.txt` o cabeceras de acceso.
  - Sanitización del HTML/scripts para evitar inyección de prompts ocultos (*indirect prompt injection*) en el texto extraído.
- **Dependencias:** reutiliza `busqueda_web.py`, `proyectos.py`, `arbol_nodos.py` e `indice_hibrido.py`, además de un extractor HTML limpio (std-lib `html.parser` o parser ligero sin JS pesado, con opción futura de `IDEA-013` Playwright para SPAs).

## 6. Alternativas o enfoques posibles

- **Enfoque A (Recomendado para MVP):** Crawler HTTP ligero síncrono/controlado en Python estándar (`urllib`/`html.parser`) para páginas estáticas, wikis, docs e intranets, con cola BFS por profundidad `0..X`, filtro de dominio y paso directo al indexador AST/híbrido de `proyectos.py`.
- **Enfoque B (SPAs con JS):** Delegar en `IDEA-013` (Playwright + Chromium Headless) solo cuando el usuario marque renderizado JS o la página devuelva un shell vacío.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** priorizar tras cerrar `P2-1` (benchmarks) y `P3-3` (GPU dedicada / release `v0.2.0`), definiendo primero el modelo de permisos Búnker/intranet y límites anti-SSRF.
- **Referencias vinculadas:** [`proyectos.py`](../../../src/guarida_manager/proyectos.py), [`arbol_nodos.py`](../../../src/guarida_manager/arbol_nodos.py), [`indice_hibrido.py`](../../../src/guarida_manager/indice_hibrido.py), [`IDEA-013`](IDEA-013-navegacion-web-playwright-mcp.md).
