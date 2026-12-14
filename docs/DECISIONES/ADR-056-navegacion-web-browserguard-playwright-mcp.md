# ADR-056: Navegacion Web Automatizada con BrowserGuard y Playwright MCP (`IDEA-013`)

## 1. Identificacion del componente
- **Nombre:** `BrowserGuard` y Conector Opt-In `@playwright/mcp`
- **Identificador:** `ADR-056`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Complementa `ADR-045` y `ADR-051`)
- **Ubicacion en el proyecto:** `src/guarida_manager/mcp/`, `src/guarida_manager/security/`, `src/guarida_manager/busqueda_web.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
El crawler HTTP ligero de `ADR-045` (`IDEA-094`) no renderiza SPAs con JavaScript dinamico ni permite interacciones en formularios cuando el usuario autoriza navegacion externa.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Dar acceso directo al modelo al perfil de navegador habitual del usuario.
- **Alternativa B (elegida):** Modulo intermedio `BrowserGuard` con Chromium Headless efimero (perfil aislado desechable) via `@playwright/mcp`, bloqueado por defecto en Modo Búnker cerrado y filtrado por DLP (`ADR-051`).

## 4. Funcionamiento interno
1. Solo activo con Búnker abierto + permiso explicito.
2. `BrowserGuard` valida dominio contra *egress allowlist*, aisla cookies/sesion en directorio temporal y sanitiza el DOM extraido contra *indirect prompt injection*.
3. Acciones de envio/escritura en formularios exigen aprobacion humana (`GestorCentralizadoAutoridad`).

## 5. Algoritmos y logica de decision
Politica `fail-closed`: si búnker cerrado o dominio no permitido, aborta antes de lanzar navegador.

## 6. Eleccion tecnologica
Python 3.12 (`BrowserGuard`), Node/Playwright (`@playwright/mcp` opt-in en `binarios/`) y `SanitizadorPrivacidad`.

## 7. Seguridad, rendimiento y mantenimiento
Cero acceso a credenciales/perfiles reales del usuario; destruccion del perfil temporal al cerrar sesion.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de aislamiento de perfil, bloqueo con búnker cerrado y sanitizacion de DOM.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-056` adaptando `IDEA-013` con `ADR-045` y `ADR-051` | Navegacion segura en SPAs | Navegacion web controlada |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-013`](../IDEAS/IMPLEMENTADAS/IDEA-013-navegacion-web-playwright-mcp.md)
- **ADRs relacionados:** [`ADR-045`](ADR-045-ingesta-enlaces-web-intranet-rag.md), [`ADR-051`](ADR-051-data-loss-prevention-y-egress-allowlist.md)
