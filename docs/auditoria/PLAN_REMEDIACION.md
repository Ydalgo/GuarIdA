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
| **REM-P2-1** | **AUD-04** (`Host: 127.0.0.1:p.evil.example` y `[::1]:p`) — **COMPLETADO** | Reemplazado `host.split(":", 1)[0]` por parseo estricto con `urllib.parse.urlparse(f"http://{host}")` validando `hostname` y puerto numerico. | `src/guarida_manager/security/origin_policy.py` | `tests/security/test_auth_and_origin.py` (`test_host_spoofing_puerto_y_ipv6_loopback`). |
| **REM-P2-2** | **AUD-05** (Rate-limit en `Bearer` y DoS colateral) — **COMPLETADO** | Canal independiente `fallos_bearer_por_ip` (`429`) sin bloquear cookies HMAC legitimas previas. | `src/guarida_manager/security/authentication.py`, `src/guarida_manager/web/server.py` | `tests/security/test_auth_and_origin.py` (15 `Bearer` invalidos -> `429`, cookie previa -> `200`). |
| **REM-P2-3** | **AUD-06** (`permitir_inseguro=True` en modelos GGUF) — **COMPLETADO** | Eliminado `permitir_inseguro=True` por defecto en `models.py`, `provisioning.py`, `server.py`, `chat.py` y `menu.py`. | `src/guarida_manager/downloader/models.py`, `provisioning.py`, `web/server.py`, `chat.py`, `menu.py` | `tests/security/test_sandbox_and_toctou.py` (`test_descarga_modelo_fail_closed_sin_sha256`). |
| **REM-P2-4** | **AUD-07** (`pickle.load` en `proyectos.py`) — **COMPLETADO** | Sustituido `pickle.load`/`pickle.dump` en `cache_proyectos/` por formato JSON comprimido con `zlib` (`*.json.zlib`). | `src/guarida_manager/proyectos.py` | `tests/security/test_sandbox_and_toctou.py` (`test_snapshot_proyecto_sin_pickle_y_rechaza_pkl_manipulado`). |
| **REM-P2-5** | **AUD-08** (Slowloris / `timeout=None` en HTTP) — **COMPLETADO** | Configurado `timeout = 15` en `ManejadorHTTPGuarida` y `BoundedSemaphore(64)` en `ServidorWebGuarida`. | `src/guarida_manager/web/server.py` | `tests/security/test_auth_and_origin.py`. |

---

## P3 — Endurecimiento Preventivo y CI/CD

| ID | Hallazgo | Accion tecnica concreta | Archivo(s) |
| :--- | :--- | :--- | :--- |
| **REM-P3-1** | **AUD-09** (`latest` en `ast-grep` / `cloudflared`) — **COMPLETADO** | Creado `src/guarida_manager/downloader/manifest.py` con versiones fijadas (`0.38.1` y `2025.4.0`) y consumido desde `tools.py`. | `src/guarida_manager/downloader/manifest.py`, `src/guarida_manager/downloader/tools.py` |
| **REM-P3-2** | **AUD-10** (Token de tunel en URL/JSON) — **COMPLETADO** | Canje `one-time` (`/?code=...`) en `tunnel.py`/`server.py` y token enmascarado (`****`) en `/api/tunnel/status` y consola. | `src/guarida_manager/web/tunnel.py`, `web/server.py` |
| **REM-P3-3** | **AUD-11** (Cabeceras de seguridad web) — **COMPLETADO** | Anadidas `Content-Security-Policy`, `Referrer-Policy: no-referrer` y `Permissions-Policy`, moviendo el script de tema a `app.js`. | `src/guarida_manager/web/server.py`, `web/static/index.html`, `web/static/app.js` |
| **REM-P3-4** | **AUD-13** (CI/CD hardening) — **COMPLETADO** | `permissions` por job en `release.yml`, acciones externas fijadas por SHA en `ci.yml` y `release.yml`, y SBOM CycloneDX en `ci.yml`. | `.github/workflows/ci.yml`, `.github/workflows/release.yml` |
