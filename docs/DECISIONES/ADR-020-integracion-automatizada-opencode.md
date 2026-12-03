# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Integración Automatizada de OpenCode con el Servidor de Modelos de GuarIdA
- **Identificador:** ADR-020
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-03
- **Última modificación:** 2026-12-03
- **Estado:** Implementado y Verificado
- **Ubicación en el proyecto:** `src/guarida_manager/opencode_integrator.py`, `src/guarida_manager/web/server.py`, `src/guarida_manager/web/static/index.html`, `src/guarida_manager/web/static/app.js`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

GuarIdA ya gestiona descargas seguras, afinamiento empírico por hardware (`n_gpu_layers`, `ctx_size`, `KV cache`) y ejecución local de `llama-server` con API compatible con OpenAI (`/v1/chat/completions`, `/v1/models`). Sin embargo, conectar clientes agénticos externos en terminal como **OpenCode** requiere actualmente configurar manualmente URLs locales, claves, nombres de modelo y capacidades.

**¿Por qué es necesario?**

OpenCode se ha consolidado como una herramienta potente para flujos de programación asistida. Integrarlo de forma automatizada convierte a GuarIdA en el proveedor local de inferencia plug-and-play para OpenCode sin sacrificar privacidad ni optimización de hardware.

**¿Qué ocurriría si no existiese?**

El usuario tendría que reconfigurar manualmente OpenCode cada vez que cambie de puerto, de modelo activo o de clave local, aumentando errores de configuración y fricción operativa.

**Objetivo principal:**

Garantizar como requisito obligatorio del proyecto una integración automatizada, segura e idempotente para que OpenCode consuma el modelo que esté sirviendo GuarIdA.

**Objetivos secundarios:**

- Preservar configuraciones previas de OpenCode mediante respaldo automático antes de modificar archivos del usuario.
- Permitir opcionalmente exponer las capacidades RAG/AST de GuarIdA vía MCP (`src/guarida_manager/mcp/server.py`).

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Configuración manual documentada:**
   - *Descripción:* Indicar al usuario en el `README.md` qué JSON escribir en OpenCode.
   - *Ventajas:* Cero código adicional.
   - *Inconvenientes:* Alta fricción, propenso a errores cuando cambia el modelo o el puerto.
2. **Integración automatizada desde GuarIdA (Elegida):**
   - *Descripción:* Módulo de detección/sincronización que configura el proveedor local OpenAI-compatible en OpenCode (con respaldo previo y sin sobrescribir otros proveedores del usuario) y lo mantiene alineado con el modelo activo servido por GuarIdA.
   - *Ventajas:* Plug-and-play, reproducible, seguro y reversible.
   - *Inconvenientes:* Requiere validar el esquema de configuración de OpenCode instalado y cubrirlo con tests unitarios usando directorios temporales.

**Solución elegida:**

Integración automatizada obligatoria con sincronización no destructiva de configuración de OpenCode y enlace al endpoint local `127.0.0.1` servido por GuarIdA.

**Consecuencias de la decisión:**

- Se incorpora como entregable obligatorio antes de cerrar la evolución de agentes/integraciones externas.
- Exige mantener aislamiento estricto de credenciales locales y compatibilidad con Windows/Linux.

## 4. Funcionamiento interno

**Flujo previsto (pendiente de implementación):**

1. GuarIdA comprueba si hay un servidor de inferencia activo (o prepara un endpoint local estable en `127.0.0.1`).
2. El integrador localiza la configuración de OpenCode del usuario (respetando variables de entorno / rutas estándar del SO) y crea copia de seguridad si ya existe.
3. Fusiona de forma idempotente el bloque de proveedor local apuntando a `http://127.0.0.1:<puerto>/v1` con el modelo servido actualmente y parámetros seguros (`ctx_size`, capacidades).
4. Opcionalmente, registra el servidor MCP de GuarIdA y reporta en consola (`[SISTEMA]` / `[MOTOR]`) el estado listo para lanzar `opencode`.

## 5. Algoritmos y lógica de decisión

No aplica algoritmo numérico complejo; la lógica se basa en fusión JSON idempotente con preservación de claves existentes y detección de cambio de modelo activo.

## 6. Elección tecnológica

Python estándar (`json`, `pathlib`, `shutil`, `os`) reutilizando `GestorLlamaServer` y `ControladorWebGuarida` sin dependencias externas.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** enlace exclusivo a `127.0.0.1`; copia de seguridad previa antes de editar configuraciones del usuario; prohibido registrar claves/tokens en logs o en el repositorio Git.
- **Mantenimiento:** desacoplar el adaptador de esquema de OpenCode en un módulo dedicado para facilitar ajustes si cambia su formato de configuración.

## 8. Integración y pruebas

Implementado y verificado con pruebas unitarias offline en `tests/test_opencode.py` (`4/4 OK`) y `tests/test_web.py` (`/api/opencode/status` y `/api/opencode/sync`):
- Creación desde cero en esquemas OpenCode `v1` (`provider`) y `v2` (`providers`).
- Fusión no destructiva preservando proveedores existentes y generando copia `.bak`.
- Rechazo seguro ante JSON corrupto sin sobrescribir el archivo del usuario.
- Detección automática respetando `XDG_CONFIG_HOME`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-03 | Creación de ADR-020 | Compromiso obligatorio de integración automatizada con OpenCode | Define requisito y arquitectura base antes de programar |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-006`, `ADR-012`, `ADR-014`
- **Módulos relacionados:** `docs/MODULOS/motor_inferencia_llama.md`, `docs/MODULOS/proyectos_rag_y_grafo_ast.md`, `docs/MODULOS/interfaz_web_y_tuneles.md`
- **Ideas relacionadas:** [`IDEA-011`](../IDEAS/IMPLEMENTADAS/IDEA-011-integracion-automatizada-opencode.md)
