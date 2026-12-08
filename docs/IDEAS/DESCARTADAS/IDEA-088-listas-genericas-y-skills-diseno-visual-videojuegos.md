# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Integración en el núcleo de listas genéricas (`awesome`, `developer-roadmap`, `free-programming-books`) y skills de diseño/VFX (`unslop`, `uxui-audit-skill`, `logo-design-skill`, `pixelfx`)
- **Identificador:** IDEA-088
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Descartada
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Skills externas y Catálogo de recursos

## 2. Origen y motivación

**¿De dónde surge la idea?**

Revisión de repositorios de referencia y skills comunitarias: `sindresorhus/awesome`, `nilbuild/developer-roadmap`, `EbookFoundation/free-programming-books`, `heydamir/unslop`, `GuidanceStudio/uxui-audit-skill`, `kaankiziltug/logo-design-skill` (MIT) y `patch-gg/pixelfx` (MIT).

**¿Qué necesidad o mejora aborda?**

Determinar si conviene integrarlos en el código/paquete base de GuarIdA o mantenerlos fuera del núcleo.

## 3. Descripción de la propuesta

Incorporar estas colecciones y skills creativas/visuales dentro del núcleo de GuarIdA.

## 4. Beneficios esperados

- Disponibilidad de referencias de logotipos, efectos pixel art o listas curadas de aprendizaje.

## 5. Riesgos, coste y dependencias

- **Desalineación de alcance:** las listas `awesome` / `developer-roadmap` / `free-programming-books` son catálogos documentales externos, no herramientas ejecutables ni capacidades MCP.
- **Nicho ajeno al núcleo:** `logo-design-skill` y `pixelfx` (spritesheets/VFX 2D) cubren diseño gráfico y videojuegos, fuera del foco principal de GuarIdA (inferencia local, código, RAG documental, seguridad y soporte clínico).

## 6. Alternativas o enfoques posibles

- Mantenerlos como referencias externas opcionales que el usuario puede consultar o cargar como *skill* puntual en su IDE si trabaja en un proyecto gráfico o formativo, sin incluirlos en el núcleo de GuarIdA.

## 7. Criterio de activación o cierre

- **Motivo de descarte:** Fuera del alcance funcional del núcleo de GuarIdA; los repositorios `unslop` / `uxui-audit-skill` pueden consultarse manualmente para mejoras puntuales de interfaz, sin integrarse como dependencias del producto.
- **Referencias vinculadas:** [`docs/IDEAS/README.md`](../README.md).
