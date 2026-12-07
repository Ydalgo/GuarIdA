# ADR-027: Interaccion Controlada con el Sistema Operativo bajo Permiso Previo

## 1. Identificacion del componente
- **Nombre:** Gestor de Acciones SO con Permiso Previo (`acciones_so`)
- **Identificador:** `ADR-027`
- **Version:** `1.0.0`
- **Fecha de creacion:** 2026-12-06
- **Ultima modificacion:** 2026-12-06
- **Estado:** Implementado y Verificado
- **Ubicacion en el proyecto:** `src/guarida_manager/acciones_so.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/web/server.py`, `tests/test_acciones_so.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Permitir que el modelo solicite abrir un fichero en Visual Studio Code (u otro editor permitido), abrir una carpeta de proyecto o abrir una URL local/HTTPS para verificacion del usuario, sin exponer nunca ejecucion arbitraria de comandos ni saltar la aprobacion humana previa.

## 3. Analisis de alternativas y decisiones
Se descarta ejecutar comandos libres o abrir aplicaciones directamente desde el modelo. Se elige una cola de solicitudes (`GestorAccionesSO`) con lista blanca cerrada (`abrir_en_editor`, `abrir_carpeta`, `abrir_url`), validacion de ruta dentro del proyecto (`validar_ruta_relativa_segura`) y aprobacion humana obligatoria antes de lanzar `subprocess.Popen(..., shell=False)`.

## 4. Funcionamiento interno
1. El modelo o cliente invoca `guarida_solicitar_accion_so` (MCP) o `POST /api/os/permissions/request`, generando una `SolicitudAccionSO` en estado `pendiente`.
2. El usuario consulta `GET /api/os/permissions` y decide con `POST /api/os/permissions/approve` (`aprobado: true | false`).
3. Solo tras aprobacion explicita se ejecuta la accion validada y se registra en consola `[SEGURIDAD]`.

## 5. Algoritmos y logica aplicada
Lista blanca de acciones y editores (`vscode`, `notepad`) + validacion anti-path-traversal y exclusion de archivos sensibles (`.env`, `.git`, `.key`, `.pem`, `.db`).

## 6. Tecnologia y dependencias
Python 3.12 (`subprocess` con `shell=False`, `shutil.which`, `webbrowser`).

## 7. Riesgos y limitaciones
El modelo nunca puede auto-aprobar solicitudes (`resolver_solicitud` no esta expuesta en MCP).

## 8. Pruebas y verificacion
- `tests/test_acciones_so.py`: **3/3 OK**.

## 9. Historial de cambios
- `2026-12-06`: Implementacion inicial.

## 10. Referencias cruzadas
- Codigo: [`src/guarida_manager/acciones_so.py`](../../src/guarida_manager/acciones_so.py)
- Seguridad: [`src/guarida_manager/orquestador_agentes.py`](../../src/guarida_manager/orquestador_agentes.py)
