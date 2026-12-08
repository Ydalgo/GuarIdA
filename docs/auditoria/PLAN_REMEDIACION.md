# Plan de Remediacion Priorizado — GuarIdA

> Basado en los hallazgos verificados en [`INFORME_AUDITORIA_SEGURIDAD.md`](INFORME_AUDITORIA_SEGURIDAD.md) (commit `0b6ed13`).  
> **Nota:** Fase 2 pendiente de autorizacion explicita antes de modificar codigo fuente.

---

## P0 — Criticos y Bloqueantes (Ejecutar Primero)

| ID | Hallazgo | Accion tecnica concreta | Archivo(s) | Prueba de verificacion propuesta |
| :--- | :--- | :--- | :--- | :--- |
| **REM-P0-1** | **AUD-01** (`python -c ... -m unittest`) — **COMPLETADO** | Exigido `cmd[1] == "-m"` y `cmd[2] in ("unittest", "pytest")` (o `pytest` en `cmd[0]`), rechazando `-c`, `--eval` y flags no permitidos antes y despues del modulo. | `src/guarida_manager/orquestador_agentes.py` (`validar_comando_test_seguro`) | `tests/security/test_rce_and_tester.py` (`2/2 OK`). |
| **REM-P0-2** | **AUD-03** (`project_runner.py` sin sandbox) — **COMPLETADO** | Sustituido `subprocess.run` en `_ejecutar_tests_aislados` por `SandboxEjecucion.ejecutar(..., PoliticaSandbox(timeout_s=timeout_s, permitir_red=False))`. | `src/guarida_manager/evaluacion/benchmarks/coding/project_runner.py` | `tests/security/test_sandbox_and_toctou.py` (`test_project_runner_b4_ejecuta_en_sandbox_aislado`). |

---

## P1 — Riesgos Altos (Aislamiento Efectivo y Contencion)

| ID | Hallazgo | Accion tecnica concreta | Archivo(s) | Prueba de verificacion propuesta |
| :--- | :--- | :--- | :--- | :--- |
| **REM-P1-1** | **AUD-02** (Sandbox Windows sin limite de RAM, sin `CREATE_SUSPENDED` y sin FS/red) — **COMPLETADO** | 1) Activado `JOB_OBJECT_LIMIT_JOB_MEMORY` (`JobMemoryLimit = max_memoria_mb * 1024**2`) y creacion en `CREATE_SUSPENDED` + `ResumeThread` en `process_manager.py`.<br>2) Incorporado generador de perfil Windows Sandbox `.wsb` sin red (`generar_configuracion_wsb`, `detectar_windows_sandbox`) en `sandbox.py`.<br>3) Bloqueadas mutaciones HTTP loopback sin credenciales en `server.py` mientras `SandboxEjecucion.hay_sandbox_sin_red_activo()` es `True`. | `src/guarida_manager/execution/process_manager.py`, `src/guarida_manager/execution/sandbox.py`, `src/guarida_manager/web/server.py` | `tests/security/test_sandbox_and_toctou.py` (`MemoryError` al exceder `max_memoria_mb`, `.wsb` sin red y `401` en `POST /api/bunker/mode` loopback durante sandbox activo). |

---

## P2 — Riesgos Medios (Frontera HTTP, Supply Chain y Persistencia)

| ID | Hallazgo | Accion tecnica concreta | Archivo(s) | Prueba de verificacion propuesta |
| :--- | :--- | :--- | :--- | :--- |
| **REM-P2-1** | **AUD-04** (`Host: 127.0.0.1:p.evil.example` y `[::1]:p`) | Reemplazar `host.split(":", 1)[0]` por parseo estricto con `urllib.parse.urlparse(f"http://{host}")`, validando `hostname` y puerto numerico. | `src/guarida_manager/security/origin_policy.py` | `tests/security/test_auth_and_origin.py`: comprobar `127.0.0.1:8080.evil.example -> 401` y `[::1]:8080 -> 200`. |
| **REM-P2-2** | **AUD-05** (Rate-limit en `Bearer` y DoS colateral) | Contabilizar fallos de `Bearer` por IP con ventana independiente sin bloquear cookies HMAC legitimas ni mezclar canales; limitar coste por IP. | `src/guarida_manager/security/authentication.py`, `src/guarida_manager/web/server.py` | 15 `Bearer` invalidos -> `429`, mientras una sesion valida con cookie previa sigue operando. |
| **REM-P2-3** | **AUD-06** (`permitir_inseguro=True` en modelos GGUF) | Eliminar `permitir_inseguro=True` por defecto en `models.py`, `provisioning.py`, `server.py`, `chat.py` y `menu.py`; exigir SHA-256 LFS o confirmacion explicita del usuario. | `src/guarida_manager/downloader/models.py`, `provisioning.py`, `web/server.py`, `chat.py`, `menu.py` | Test verificando rechazo `ValueError` cuando falta SHA-256 y no hay confirmacion explicita. |
| **REM-P2-4** | **AUD-07** (`pickle.load` en `proyectos.py`) | Sustituir `pickle.load`/`pickle.dump` en `cache_proyectos/` por formato JSON/SQLite comprimido (o validacion HMAC estricta durante transicion). | `src/guarida_manager/proyectos.py` | Test con archivo `.pkl` manipulado rechazado sin ejecutar codigo. |
| **REM-P2-5** | **AUD-08** (Slowloris / `timeout=None` en HTTP) | Configurar `timeout = 15` en `ManejadorHTTPGuarida.setup()` y tope de conexiones concurrentes. | `src/guarida_manager/web/server.py` | Conexion TCP abierta sin enviar datos se cierra de forma controlada por timeout. |

---

## P3 — Endurecimiento Preventivo y CI/CD

| ID | Hallazgo | Accion tecnica concreta | Archivo(s) |
| :--- | :--- | :--- | :--- |
| **REM-P3-1** | **AUD-09** (`latest` en `ast-grep` / `cloudflared`) | Fijar versiones/tags y hashes SHA-256 verificados en manifiesto `tools/manifest.py`. | `src/guarida_manager/downloader/tools.py` |
| **REM-P3-2** | **AUD-10** (Token de tunel en URL/JSON) | Usar codigo de intercambio de un solo uso (`POST /api/auth/login` o canje `one-time` en `/`) y ocultar secreto completo en logs. | `src/guarida_manager/web/tunnel.py`, `web/server.py` |
| **REM-P3-3** | **AUD-11** (Cabeceras de seguridad web) | Anadir `Content-Security-Policy: default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:`, `Referrer-Policy: no-referrer` y `Permissions-Policy`. | `src/guarida_manager/web/server.py` |
| **REM-P3-4** | **AUD-13** (CI/CD hardening) | Mover `permissions` de `release.yml` a nivel de *job*, fijar acciones externas por SHA de commit en `ci.yml` y `release.yml`, y generar SBOM/atestacion de artefactos. | `.github/workflows/ci.yml`, `.github/workflows/release.yml` |
