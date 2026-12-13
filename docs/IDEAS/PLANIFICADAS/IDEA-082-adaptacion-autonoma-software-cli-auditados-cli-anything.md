# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Adaptación autónoma de software a CLI/MCP auditados (metodología `CLI-Anything`)
- **Identificador:** IDEA-082
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** `Capability Factory` (`IDEA-051`..`060`), Servidor MCP (`mcp/server.py`) y Seguridad

## 2. Origen y motivación

**¿De dónde surge la idea?**

Análisis de `HKUDS/CLI-Anything` (código abierto), que transforma aplicaciones convencionales (Blender, LibreOffice, GIMP, Godot, Draw.io, etc.) en interfaces CLI estructuradas con salida JSON, gestión de estado, tests y `SKILL.md`.

**¿Qué necesidad o mejora aborda?**

No todas las aplicaciones locales tienen un servidor MCP nativo. Adoptar la metodología de `CLI-Anything` permite que GuarIdA encapsule aplicaciones o APIs locales en conectores CLI deterministas y auditables.

## 3. Descripción de la propuesta

No incorporar conectores comunitarios sin verificar de forma masiva, sino adoptar el *pipeline* arquitectónico dentro de `Capability Factory`:
1. **Descubrimiento:** detectar aplicación, API o CLI disponible localmente.
2. **Adaptación:** generar wrapper CLI/JSON estructurado + `SKILL.md`.
3. **Validación en sandbox:** ejecutar pruebas automatizadas de parámetros, errores y efectos secundarios.
4. **Autorización y registro:** exponer la herramienta al catálogo MCP solo tras aprobación humana y con permisos acotados por rol.

## 4. Beneficios esperados

- Control programático y determinista de herramientas externas sin automatización frágil de GUI.
- Separación estricta entre descubrimiento, validación técnica y autorización de uso.

## 5. Riesgos, coste y dependencias

- Riesgo de ejecución de comandos inseguros si un wrapper generado automáticamente no pasa por sandbox y lista blanca.
- Depende de la infraestructura de `IDEA-055` (constructor de skills/conectores) y `IDEA-056` (validador en sandbox).

## 6. Alternativas o enfoques posibles

- Instalar conectores de `CLI-Hub` manualmente caso por caso vs. integrarlos en el flujo auditado de `Capability Factory` (opción recomendada).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Definir contrato JSON estándar de conectores generados y reglas de aislamiento en sandbox.
- **Referencias vinculadas:** [`IDEA-051`](IDEA-051-fabrica-autonoma-capacidades-self-extending.md), [`IDEA-055`](..\IMPLEMENTADAS\IDEA-055-constructor-skills-y-conectores-reutilizables.md), [`IDEA-056`](..\IMPLEMENTADAS\IDEA-056-validador-capacidades-seguridad-y-rendimiento.md).
