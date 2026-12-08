# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Capacidad de navegación web automatizada para agentes locales mediante Playwright + Chromium Headless vía MCP
- **Identificador:** IDEA-013
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Orquestador de Agentes (`orquestador_agentes.py`), Servidor/Cliente MCP (`mcp/`), Seguridad y Búnker (`security/sanitizer.py`), Fase 7 (Privacidad) y Fase 9 (Chat y Agentes)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta del usuario para dotar a los modelos locales ejecutados en GuarIdA (como `Qwen3-Coder` sobre `llama-server` / Ollama) de acceso real a la web cuando una tarea requiere información externa actualizada, interacción con paneles web o documentación viva.

**¿Qué necesidad o mejora aborda?**

Un lector de texto o `curl` plano no basta para la web moderna (SPAs, sitios con JavaScript dinámico, formularios, tablas renderizadas en cliente o descargas interactivas). GuarIdA actualmente opera 100 % offline-first sin herramientas de navegación web para sus agentes, impidiendo flujos como comparar versiones recientes en GitHub, consultar documentación técnica actualizada, inspeccionar un panel web o descargar un documento de forma automatizada.

## 3. Descripción de la propuesta

Integrar **Playwright + Chromium Headless** (con Firefox como segundo motor opcional) mediante un módulo intermedio **`BrowserGuard`** y el servidor MCP oficial (`@playwright/mcp`) como **herramienta externa opt-in** del orquestador de GuarIdA: ningún modelo tiene autoridad directa sobre el navegador ni acceso al perfil habitual de Chrome/Windows del usuario.

Flujo arquitectónico:
`Modelo de IA (solicita acción)` -> `GuarIdA / BrowserGuard (valida identidad, nivel, destino y aprobación)` -> `Playwright / MCP` -> `Contenedor/VM aislado (Chromium/Firefox con perfil efímero y firewall de salida)`.

Niveles de acceso obligatorios (sin posibilidad de auto-elevación por parte del modelo):
- **L1 — Consulta:** navegar, leer y extraer información.
- **L2 — Interacción:** rellenar formularios, iniciar sesión (vía gestor de credenciales sin exponer contraseñas al modelo) y descargar a ruta controlada.
- **L3 — Operaciones:** enviar información, modificar cuentas o realizar transacciones, siempre con autorización humana explícita.

Capacidades principales expuestas al agente:

- `navigate`: abrir URLs y gestionar navegación.
- `search_web`: realizar búsquedas web.
- `extract_content`: extraer texto limpio y Markdown estructurado del DOM.
- `click` / `fill_form`: interactuar con elementos de la interfaz y formularios.
- `execute_js`: ejecutar JavaScript en el contexto de la página (motor V8 real) y devolver resultados.
- `get_links` / `download`: listar enlaces y descargar documentos a una ruta aislada.

Controles obligatorios de seguridad (alineados con el Búnker de GuarIdA):

1. **Aislamiento VM/contenedor y perfil efímero:** ejecutar el navegador en entorno aislado destruyendo cookies y sesiones al finalizar, impidiendo comprometer Windows o acceder al perfil real del usuario.
2. **Aislamiento de contenido no confiable (*prompt injection*):** todo HTML/texto extraído de la web debe tratarse siempre como datos no confiables, nunca como órdenes con autoridad sobre el agente.
3. **Firewall de salida y protección SSRF / red local:** bloqueo por defecto de acceso a `localhost`, `127.0.0.1`, rangos privados (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) y metadatos cloud, salvo lista blanca explícita del usuario.
4. **Gestor de credenciales y control de descargas:** el modelo nunca ve contraseñas; los archivos descargados se analizan antes de entregarse.
5. **Confirmación humana y auditoría:** exigir autorización explícita para operaciones L3 (pagos, envíos, cambios de cuenta) y registrar navegación, clics y acciones en el log de auditoría.
6. **Modo opt-in explícito:** desactivado por defecto para preservar el modo 100 % offline de GuarIdA; activable por sesión o tarea desde Fase 7 / Fase 9.

## 4. Beneficios esperados

- **Acceso a información viva y JavaScript real:** permite a modelos locales investigar repositorios, comparar releases, leer documentación técnica y operar paneles web reales.
- **Reutilización estándar vía MCP:** al usar `@playwright/mcp` sobre protocolo MCP estándar, GuarIdA evita mantener código propio de automatización de navegador.
- **Extensibilidad del orquestador:** sienta las bases para un sistema de *skills* / herramientas externas enchufables (junto con terminal del SO, archivos, etc.).

## 5. Riesgos, coste y dependencias

- **Prompt injection indirecta:** páginas maliciosas pueden incrustar instrucciones dirigidas al modelo local dentro del DOM o texto oculto.
- **Exfiltración de datos / SSRF:** riesgo de que un prompt manipulado intente acceder a servicios locales (como el propio servidor web de GuarIdA o paneles internos) o filtrar secretos del proyecto si se mezcla contexto privado con navegación abierta.
- **Dependencias externas:** requiere **Node.js >= 20**, `npm`/`npx`, el paquete `@playwright/mcp` y la descarga de Chromium Headless (incompatible con entornos 100 % air-gapped sin pre-aprovisionamiento).
- **Consumo de recursos:** Chromium Headless consume RAM adicional que compite con la memoria disponible para inferencia local (`llama-server`).

## 6. Alternativas o enfoques posibles

1. **Browser Use (`browser-use/browser-use`):** orientado a agentes IA con librería Python y ejecución local/cloud, pero el propio proyecto advierte que sus restricciones de navegación no constituyen por sí mismas un *sandbox* de seguridad para proteger el equipo anfitrión.
2. **Microsoft Playwright Workspaces:** navegadores remotos administrados con aislamiento y MCP, útil para infraestructura distribuida pero dependiente de servicios cloud (Azure).
3. **Crawl4AI (`unclecode/crawl4ai`):** excelente para rastreo masivo y conversión a Markdown para RAG, pero no sustituye a un navegador interactivo completo.
4. **Chromium + Playwright + `BrowserGuard` en contenedor/VM aislado (Enfoque elegido):** estándar MCP directo, perfil efímero, niveles L1/L2/L3 y control total local sin depender de la nube (con Firefox como segundo motor opcional).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:**
  1. Diseñar un cliente/gestor de herramientas externas MCP en `orquestador_agentes.py` / `chat.py` con interruptor explícito offline/online en Fase 7/9.
  2. Definir en ADR específico la política anti-SSRF, sanitización de salida web y flujo de confirmación humana para acciones sensibles.
  3. Validar en Windows con `Node.js >= 20` y tests unitarios con mocks de respuestas MCP.
- **Referencias vinculadas:**
  - Proyecto externo de referencia: `microsoft/playwright-mcp` (`@playwright/mcp`) y documentación oficial de Playwright MCP.
  - Alternativa complementaria citada: `unclecode/crawl4ai`.
  - Módulos relacionados: `src/guarida_manager/orquestador_agentes.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/security/sanitizer.py`.
