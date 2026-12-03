# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Integración automatizada de OpenCode con el modelo servido por GuarIdA
- **Identificador:** IDEA-011
- **Fecha de propuesta:** 2026-12-03
- **Estado:** Planificada (Obligatoria)
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Motor de Inferencia (`src/guarida_manager/engine/`), Interfaz Web / CLI (`web/`, `menu.py`) y MCP (`src/guarida_manager/mcp/`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Solicitud directa del usuario tras reinstalar y comprobar la evolución reciente de **OpenCode** como cliente/agente de programación en terminal.

**¿Qué necesidad o mejora aborda?**

Permitir que OpenCode utilice de forma automática y sin configuración manual compleja el modelo local que GuarIdA esté sirviendo en cada momento (`llama-server` sobre `127.0.0.1`), aprovechando el afinamiento empírico, la caché KV y la privacidad 100 % offline del búnker.

## 3. Descripción de la propuesta

Implementar un conector/asistente automatizado en GuarIdA (accesible desde CLI y la interfaz web) que:
1. Detecte la instalación local de OpenCode en el equipo del usuario.
2. Publique o sincronice de forma no destructiva (con copia de seguridad previa) la configuración de proveedor compatible con OpenAI apuntando al endpoint local de GuarIdA (`http://127.0.0.1:<puerto>/v1`), incluyendo el identificador del modelo activo, su límite de contexto (`ctx_size`) y la gestión segura de la clave local.
3. Permita actualizar automáticamente el modelo activo cuando el usuario cambie de especialista en GuarIdA (por ejemplo, de un modelo general a uno de código) y, opcionalmente, registrar el servidor MCP local de GuarIdA (`src/guarida_manager/mcp/server.py`) para compartir RAG y grafo AST.

## 4. Beneficios esperados

- **Experiencia de usuario:** cero fricción manual editando ficheros JSON de proveedores o copiando puertos y claves.
- **Privacidad total:** OpenCode opera 100 % en local contra modelos calibrados por GuarIdA sin enviar código a la nube.
- **Rendimiento:** aprovechamiento directo de `n_gpu_layers`, `cache_prompt`, slots KV y `--spec-type ngram-mod` ya optimizados por GuarIdA.

## 5. Riesgos, coste y dependencias

- **Cambios de esquema en OpenCode:** el formato de configuración de proveedores de OpenCode puede evolucionar entre versiones; exige validar la estructura real de la versión instalada antes de escribir y hacer respaldo previo.
- **Gestión de `api_key`:** evitar exponer claves en logs o archivos rastreados por Git.
- **Ciclo de vida del servidor:** OpenCode fallará si intenta consultar mientras GuarIdA tiene `llama-server` detenido o cambiando de modelo; se debe informar estado claro o exponer un punto de entrada estable.

## 6. Alternativas o enfoques posibles

1. **Documentar configuración manual en `README.md`:** descartado porque obliga al usuario a editar rutas, puertos y modelos cada vez que cambia de modelo.
2. **Proxy estable en GuarIdA + sincronizador automático de config de OpenCode (Elegida):** GuarIdA expone un endpoint OpenAI-compatible consistente (o actualiza la config de OpenCode de forma atómica con backup) para que OpenCode siempre apunte al modelo activo.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a implementación:** requisito **obligatorio** en la hoja de ruta; iniciar diseño detallado inspeccionando la versión instalada de OpenCode y su esquema oficial de configuración de proveedores locales (`baseURL` / OpenAI-compatible).
- **Referencias vinculadas:** [`ADR-020`](../../DECISIONES/ADR-020-integracion-automatizada-opencode.md), [`ADR-006`](../../DECISIONES/ADR-006-motor-inferencia-local-y-control-de-procesos.md), [`ADR-012`](../../DECISIONES/ADR-012-arquitectura-persistencia-grafo-ast-y-vlm.md)
