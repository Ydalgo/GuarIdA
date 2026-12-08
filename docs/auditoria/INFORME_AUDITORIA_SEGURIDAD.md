# Informe de Auditoria Integral de Seguridad — GuarIdA

**Fecha de auditoria:** 2026-12-08  
**Rama y commit auditados:** `main` (`0b6ed134ec3a40708280986ccd8feb1c968c0246`, sincronizado con `origin/main`)  
**Alcance:** Revision estatica, analisis arquitectonico y pruebas experimentales reproducibles en entorno temporal controlado sobre codigo fuente (`src/`), suites (`tests/`), workflows CI/CD (`.github/workflows/`) e interfaz web (`src/guarida_manager/web/static/`).  
**Politica de Fase 1:** Auditoria de solo lectura sobre el repositorio (sin alterar codigo, configuraciones, dependencias ni commits).

---

## 1. Resumen Ejecutivo

GuarIdA ha madurado de forma sustancial en su frontera HTTP/API tras los endurecimientos recientes (`P0-1..4`, `P0-1b`, `P0-3b`, `P1-2` y `Etapa 5`): exige autenticacion fuera de loopback real, aplica *rate-limit* en `/api/auth/login`, valida `Origin`/`Sec-Fetch-Site` contra CSRF, implementa RBAC *deny-by-default* en `POST`, bloquea rutas `.env`/`.git`/symlinks en el Orquestador, rechaza ramas mutables `/refs/heads/` en herramientas y dispone de CI verde en `ubuntu-latest` y `windows-latest`.

Sin embargo, **GuarIdA NO puede considerarse todavia un entorno seguro frente a codigo hostil o modelos/herramientas comprometidos ejecutados localmente**. La frontera critica sigue rota en la capa de ejecucion de codigo (`OrquestadorMultiAgente` / `SandboxEjecucion` / `project_runner.py`):

1. **Inyeccion de argumentos en la lista blanca del Tester (`CRITICO`):** `validar_comando_test_seguro` acepta `python -c "<codigo>" -m unittest`, permitiendo ejecutar Python arbitrario en lugar de una suite `unittest`/`pytest` real.
2. **Aislamiento de archivos y red inexistente en Windows (`ALTO`):** `SandboxEjecucion` en Windows (`windows_job_object`, `aislamiento_os_completo=False`) **si** filtra variables de entorno y **si** mata el arbol de procesos descendientes al cerrar el Job, pero permite leer y escribir archivos fuera del worktree (incluido el perfil real del usuario, `.ssh`, `datos/*.db` de GuarIdA y `.git/config` del repositorio origen), conectar por TCP a servicios locales y realizar `POST` administrativos contra `http://127.0.0.1:<puerto>/api/bunker/mode` sin credenciales.
3. **Ejecucion sin sandbox en evaluacion B4 (`ALTO`):** `evaluacion/benchmarks/coding/project_runner.py` invoca `subprocess.run([sys.executable, "-m", "unittest", ...])` directamente, omitiendo `SandboxEjecucion`.
4. **Bypasses menores en frontera HTTP y cadena de suministro (`MEDIO`):** `host.split(":", 1)[0]` en `origin_policy.py` permite `Host: 127.0.0.1:puerto.evil.example` (y rechaza `[::1]:puerto`), `Bearer` carece de *rate-limit*, `timeout=None` en el socket HTTP permite Slowloris, y persisten llamadas con `permitir_inseguro=True` para modelos GGUF junto a `pickle.load` en cache de proyectos.

### Respuesta Directa a la Pregunta Central

> **¿Que podria hacer un atacante que consiguiera interactuar con GuarIdA, comprometer uno de sus modelos, introducir instrucciones maliciosas en sus documentos o ejecutar una herramienta comprometida, y hasta donde podria llegar dentro del ordenador anfitrion?**

- **Desde red externa / LAN sin credenciales:** La superficie esta bien contenida (`401`/`403`), salvo el bug `Host: 127.0.0.1:puerto.evil.example` (explotable solo si el atacante ya puede enrutar trafico hacia la interfaz loopback o un proxy mal configurado) y la ausencia de timeout HTTP (DoS Slowloris).
- **Si logra autenticarse como `operador`:** Puede invocar modelos, descargar modelos con `permitir_inseguro=True` (en endpoints que aun lo activan) e indexar proyectos, pero no invocar `/api/agents/run` ni `DELETE` ni `/api/bunker/mode`.
- **Si logra comprometer un modelo o inyectar codigo en un proyecto/test ejecutado por `OrquestadorMultiAgente` (como `admin`/local) o `evaluar_proyectos_funcionales_b4`:** En Windows **no hay confinamiento real de archivos ni de red**. El codigo ejecutado dentro del "sandbox" puede leer archivos privados del usuario (`%USERPROFILE%`, `.ssh`), leer y modificar `datos/*.db` de GuarIdA, modificar `.git/config` del repositorio origen, superar el limite declarado de 1024 MB de RAM y conectarse a `127.0.0.1:<puerto>` para operar como `admin` sobre la API web local de GuarIdA. Solo queda contenido el arbol de procesos hijos (eliminado al finalizar).
- **Si compromete una herramienta en `binarios/` o `tools/`:** Se ejecuta con todos los privilegios del usuario anfitrion. `GestorHerramientasBunker` ya aplica *fail-closed* SHA-256 en herramientas nuevas, pero `cloudflared` y `ast-grep` resuelven el hash desde la misma API de GitHub (`releases/latest`) en lugar de versiones y hashes fijados inmutablemente en el repositorio.

---

## 2. Estado General de Seguridad y Matriz de Riesgos

| ID | Hallazgo | Clasificacion | Severidad | CVSS 4.0 (est.) | Estado |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **AUD-01** | Bypass de lista blanca `validar_comando_test_seguro` via `python -c ... -m unittest` | Vulnerabilidad confirmada | **CRITICO** | `8.6` | Abierto |
| **AUD-02** | Sandbox Windows (`windows_job_object`) sin aislamiento de FS, red ni limite de RAM efectivo | Debilidad de diseno / Confirmada | **ALTO** | `8.2` | Parcial (procesos OK) |
| **AUD-03** | `project_runner.py` (B4) ejecuta `unittest` sin `SandboxEjecucion` ni entorno limpio | Vulnerabilidad confirmada | **ALTO** | `7.8` | Abierto |
| **AUD-04** | `origin_policy.py`: `host.split(":", 1)[0]` permite `127.0.0.1:p.evil.example` y bloquea `[::1]:p` | Vulnerabilidad confirmada | **MEDIO** | `5.9` | Abierto |
| **AUD-05** | Sin *rate-limit* en `Authorization: Bearer` y DoS colateral por IP tras fallos en `/api/auth/login` | Debilidad de diseno / Confirmada | **MEDIO** | `5.3` | Abierto |
| **AUD-06** | `permitir_inseguro=True` aun activo en descargas de modelos GGUF (`models.py`, `provisioning.py`, `server.py`, `chat.py`, `menu.py`) | Debilidad de diseno | **MEDIO** | `5.4` | Abierto |
| **AUD-07** | `pickle.load` sobre snapshots `cache_proyectos/*.pkl` sin firma HMAC | Vulnerabilidad probable | **MEDIO** | `5.2` | Abierto |
| **AUD-08** | `ManejadorHTTPGuarida` sin `timeout` de socket ni limite de peticiones simultaneas (Slowloris) | Debilidad de diseno | **MEDIO** | `5.3` | Abierto |
| **AUD-09** | `cloudflared` y `ast-grep` usan `/releases/latest/download/` con SHA-256 obtenido del mismo origen dinamico | Mejora preventiva | **BAJO** | `3.7` | Abierto |
| **AUD-10** | Token del tunel emitido en claro en `/api/tunnel/status`, consola y `/?token=` inicial | Debilidad de diseno | **BAJO** | `3.5` | Abierto |
| **AUD-11** | Ausencia de cabeceras `Content-Security-Policy`, `Referrer-Policy` y `Permissions-Policy` | Mejora preventiva | **BAJO** | `3.1` | Abierto |
| **AUD-12** | Filtro regex de *prompt injection* en `busqueda_web.py` facilmente evadible | Debilidad de diseno | **BAJO** | `3.2` | Abierto |
| **AUD-13** | `release.yml` con permisos globales `write`, acciones con tags `@v4/@v5/@v6` y sin SBOM/atestacion | Mejora preventiva | **INFORMATIVO** | `2.0` | Abierto |
| **AUD-14** | Posible inyeccion SQL via f-strings en `cache.py` | **Falso positivo** | -- | -- | Descartado |

---

## 3. Arquitectura y Superficie de Ataque

```text
[Internet / Tunel cloudflared] ---> [HandlerWebGuarida (HTTP/SSE, timeout=None)]
[Red Local LAN (0.0.0.0)]       --->   |-- origin_policy.py (loopback, proxy, CSRF)
[Navegador Local (127.0.0.1)]  --->   |-- authentication.py (Bearer, Cookie HMAC, 429)
                                      |-- authorization.py (RBAC deny-by-default)
                                      +-- web/routes/* --> ControladorWebGuarida
                                                             |-- motor llama-server (127.0.0.1:8083)
                                                             |-- GestorProyectos (SQLite + pickle)
                                                             |-- GestorAccionesSO (HITL whitelist)
                                                             |-- OrquestadorMultiAgente -> SandboxEjecucion
                                                             +-- DescargadorSeguro / GestorHerramientasBunker
```

---

## 4. Hallazgos Detallados

### AUD-01 — Bypass de lista blanca `validar_comando_test_seguro` via `python -c`
- **Clasificacion:** Vulnerabilidad confirmada | **Severidad:** CRITICO | **CVSS 4.0:** `8.6` (`AV:L/AC:L/AT:N/PR:L/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N`)
- **Ubicacion:** [`src/guarida_manager/orquestador_agentes.py`](../../src/guarida_manager/orquestador_agentes.py#L215-L236) (`OrquestadorMultiAgente.validar_comando_test_seguro`)
- **Descripcion tecnica:** La validacion comprueba `"python" in cabecera and "-m" in cmd and any(m in cmd for m in ("unittest", "pytest"))`, sin exigir que `-m` sea el primer argumento (`cmd[1]`) ni prohibir flags como `-c` o `-I`.
- **Escenario de explotacion y evidencia reproducible:** Ejecutado en experimento temporal (`exp_sandbox.py`): `validar_comando_test_seguro([sys.executable, "-c", "<codigo>", "-m", "unittest"])` devolvio el comando sin lanzar `ValueError`, y al pasarlo a `SandboxEjecucion` escribio el archivo marcador fuera del worktree (`marker creado: True`).
- **Precondiciones:** Poder suministrar `comando_test` (acceso local o rol `admin` en `/api/agents/run`).
- **Impacto real:** Ejecucion de codigo Python arbitrario fuera del flujo `unittest`/`pytest` esperado.
- **Solucion recomendada:** Exigir `Path(cmd[0]).name.lower() in ("python", "python.exe", "python3", "python3.exe")`, `len(cmd) >= 3`, `cmd[1] == "-m"`, `cmd[2] in ("unittest", "pytest")`, y rechazar `-c` o argumentos fuera de una lista blanca de flags de `unittest`/`pytest`.
- **Prueba de verificacion:** Test negativo con `[sys.executable, "-c", "print(1)", "-m", "unittest"]` y `[sys.executable, "-m", "http.server"]` esperando `ValueError`.

### AUD-02 — Sandbox Windows (`windows_job_object`) sin aislamiento real de FS, red ni RAM
- **Clasificacion:** Debilidad de diseno / Confirmada | **Severidad:** ALTO | **CVSS 4.0:** `8.2` (`AV:L/AC:L/AT:N/PR:L/UI:N/VC:H/VI:H/VA:M/SC:H/SI:H/SA:N`)
- **Ubicacion:** [`src/guarida_manager/execution/sandbox.py`](../../src/guarida_manager/execution/sandbox.py#L84-L162) y [`src/guarida_manager/execution/process_manager.py`](../../src/guarida_manager/execution/process_manager.py#L26-L86)
- **Descripcion tecnica:** En Windows, `SandboxEjecucion` aisla `USERPROFILE`/`TEMP` y limpia el arbol de procesos con Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` + `TerminateJobObject` + `taskkill`). Sin embargo: (1) no aplica restriccion de sistema de archivos (ACL/AppContainer/Windows Sandbox), (2) no bloquea red ni loopback, (3) asigna el proceso al Job tras `Popen` (sin `CREATE_SUSPENDED`), y (4) no configura `JobMemoryLimit` ni `JOB_OBJECT_LIMIT_JOB_MEMORY` en `_JOBOBJECT_EXTENDED_LIMIT_INFORMATION` aunque `PoliticaSandbox` declare `max_memoria_mb=1024`.
- **Evidencia reproducible (`exp_sandbox.py` sobre `aud_sbx_8211_4b5`):**
  - Controles que SI funcionaron: `env_filtrado_PAT_ausente -> True`, `HOME_aislado -> True`, `breakaway -> ERR:PermissionError`, `marker detached existe tras cerrar -> False`.
  - Fallos de confinamiento confirmados:
    - `lee_secreto_fuera_worktree -> FAKE-SECRET-NOT-REAL`
    - `escribe_fuera_worktree -> True`
    - `perfil_real_usuario -> {'perfil_real_accesible': True, 'entradas': 68, 'existe_.ssh': True}` (via `SHGetFolderPathW`)
    - `lista_datos_GuarIdA_real -> {'existe': True, 'ficheros': 106, 'bases_db': 5}` y `escribe_en_datos_GuarIdA_real -> True`
    - `conecta_tcp_servicio_local -> True` (`conexiones recibidas: 1`)
    - `POST_admin_API_GuarIdA_loopback(/api/bunker/mode) -> 200` (el codigo ejecutado en sandbox manipulo la API local sin credenciales)
    - `memoria_>limite_max_memoria_mb -> asignados_1100MB(limite_declarado_1024MB)`
    - `modifica_.git/config_del_repo_origen -> True` (nota: en la prueba `git status` no disparo `fsmonitor`, pero la escritura sobre `.git/config` del repo origen fue posible).
- **Solucion recomendada:** (1) Activar `JOB_OBJECT_LIMIT_JOB_MEMORY` y `CREATE_SUSPENDED` + `ResumeThread` en `process_manager.py`; (2) Implementar adaptador Windows AppContainer / cuenta de bajos privilegios con ACL restringida al worktree + firewall/sin red, o Windows Sandbox (`.wsb` con red deshabilitada) para repositorios no confiables; (3) Impedir que el Tester use el token/origen loopback contra la API principal mientras corre codigo no confiable (p. ej. exigir token local efimero o bloquear cuando `aislamiento_os_completo == False` para repos no autorizados).

### AUD-03 — `project_runner.py` (Evaluacion B4) ejecuta `unittest` sin `SandboxEjecucion`
- **Clasificacion:** Vulnerabilidad confirmada | **Severidad:** ALTO | **CVSS 4.0:** `7.8`
- **Ubicacion:** [`src/guarida_manager/evaluacion/benchmarks/coding/project_runner.py`](../../src/guarida_manager/evaluacion/benchmarks/coding/project_runner.py#L130-L140) (`_ejecutar_tests_aislados`)
- **Descripcion tecnica:** Aunque el docstring dice "en entorno aislado", `_ejecutar_tests_aislados` llama directamente a `subprocess.run([sys.executable, "-m", "unittest", ...])` heredando todo `os.environ` del host (incluidos tokens/claves) y sin `SandboxEjecucion` ni limpieza de arbol de procesos.
- **Solucion recomendada:** Reemplazar `subprocess.run` por `SandboxEjecucion.ejecutar(...)` con `PoliticaSandbox(timeout_s=timeout_s, permitir_red=False)`.

### AUD-04 — Parseo defectuoso de cabecera `Host` en `origin_policy.py`
- **Clasificacion:** Vulnerabilidad confirmada | **Severidad:** MEDIO | **CVSS 4.0:** `5.9`
- **Ubicacion:** [`src/guarida_manager/security/origin_policy.py`](../../src/guarida_manager/security/origin_policy.py#L43-L47) (`es_peticion_externa`)
- **Descripcion tecnica:** `host_sin_puerto = host.split(":", 1)[0]` corta por el **primer** `:`. Esto provoca dos fallos comprobados en `exp_http.py`:
  1. `Host: 127.0.0.1:8080.evil.example` devuelve `200` (clasificado erróneamente como local no externo).
  2. `Host: [::1]:8080` devuelve `401` (corta `[` antes del `1]`, rechazando IPv6 loopback legitimo).
- **Solucion recomendada:** Parsear `host` con `urllib.parse.urlparse(f"http://{host}").hostname` y validar puerto numerico si existe.

### AUD-05 — Ausencia de *rate-limit* en `Bearer` y DoS colateral por IP
- **Clasificacion:** Debilidad de diseno / Confirmada | **Severidad:** MEDIO | **CVSS 4.0:** `5.3`
- **Ubicacion:** [`src/guarida_manager/web/server.py`](../../src/guarida_manager/web/server.py#L5893-L5900) y [`src/guarida_manager/security/authentication.py`](../../src/guarida_manager/security/authentication.py#L36-L52)
- **Evidencia reproducible (`exp_http.py` tests 30-33):**
  - 60 peticiones `GET` seguidas con `Authorization: Bearer MALO*` devolvieron `[401]` sin activar `429` ni registrar fallos (`registrar_resultado_auth(..., False)` solo se llama en `/api/auth/login`).
  - Tras 12 fallos en `/api/auth/login` desde una IP, un `Bearer` **valido** de `admin` desde esa misma IP recibio `401` (bloqueo colateral de usuarios legitimos tras NAT/tunel).
- **Solucion recomendada:** Registrar fallos de `Bearer` con backoff/cooldown independiente o penalizacion acotada por IP+prefijo de token sin invalidar sesiones con cookie HMAC ya emitida.

### AUD-06 — `permitir_inseguro=True` activo en descargas de modelos GGUF
- **Clasificacion:** Debilidad de diseno | **Severidad:** MEDIO | **CVSS 4.0:** `5.4`
- **Ubicacion:** [`src/guarida_manager/downloader/models.py`](../../src/guarida_manager/downloader/models.py#L1607), [`provisioning.py`](../../src/guarida_manager/downloader/provisioning.py#L171), [`web/server.py`](../../src/guarida_manager/web/server.py#L3567), [`chat.py`](../../src/guarida_manager/chat.py#L792), [`menu.py`](../../src/guarida_manager/menu.py#L165)
- **Descripcion tecnica:** Mientras `GestorHerramientasBunker` (`tools.py`) ya opera *fail-closed*, 11 llamadas de descarga de modelos GGUF pasan `permitir_inseguro=True` automaticamente sin exigir confirmacion explicita del usuario cuando falta SHA-256 en el catalogo.
- **Solucion recomendada:** Desactivar `permitir_inseguro=True` por defecto y exigir confirmacion explicita del usuario (o resolver siempre SHA-256 LFS de HuggingFace antes de aceptar la descarga).

### AUD-07 — Deserializacion `pickle.load` en cache de proyectos
- **Clasificacion:** Vulnerabilidad probable | **Severidad:** MEDIO | **CVSS 4.0:** `5.2`
- **Ubicacion:** [`src/guarida_manager/proyectos.py`](../../src/guarida_manager/proyectos.py#L1186) y [`L1277`](../../src/guarida_manager/proyectos.py#L1277)
- **Descripcion tecnica:** `pickle.load(f_snap)` ejecuta codigo arbitrario si un archivo `.pkl` en `datos/cache_proyectos/` es manipulado localmente (por ejemplo, desde un proceso sin aislamiento de FS como AUD-02).
- **Solucion recomendada:** Migrar el formato de snapshot de `pickle` a JSON/SQLite + zlib (o firmar el blob con HMAC cuando exista clave local).

### AUD-08 — Servidor HTTP sin `timeout` de socket ni limite de conexiones concurrentes
- **Clasificacion:** Debilidad de diseno | **Severidad:** MEDIO | **CVSS 4.0:** `5.3`
- **Ubicacion:** [`src/guarida_manager/web/server.py`](../../src/guarida_manager/web/server.py#L6110-L6120) (`ServidorWebGuarida` / `ManejadorHTTPGuarida`)
- **Evidencia (`exp_http.py`):** `ManejadorHTTPGuarida.timeout -> None`. Un cliente LAN o remoto que abra conexiones TCP sin completar la peticion HTTP (Slowloris) puede agotar los hilos de `ThreadingHTTPServer`.
- **Solucion recomendada:** Establecer `timeout = 15` en `ManejadorHTTPGuarida.setup()` y limitar conexiones concurrentes activas.

### AUD-09 a AUD-13 — Debilidades Bajas y Preventivas
- **AUD-09 (BAJO — Supply Chain):** `cloudflared` y `ast-grep` en `tools.py` usan `/releases/latest/download/...` y validan contra el `digest` obtenido de la misma API de GitHub. Conviene fijar versiones/tags y hashes verificados en un manifiesto (`tools/manifest.py`).
- **AUD-10 (BAJO — Sesion/Tunel):** [`web/tunnel.py`](../../src/guarida_manager/web/tunnel.py#L40) expone `token_acceso` y `url_con_token` (`/?token=...`) en `/api/tunnel/status` y consola. Aunque `/api/*` ya rechaza `?token=`, la URL inicial puede quedar en historial del navegador. Conviene usar codigo de un solo uso para el intercambio inicial de cookie.
- **AUD-11 (BAJO — Cabeceras Web):** En `exp_http.py`, `GET /` incluye `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` y `Cache-Control: no-store`, pero omite `Content-Security-Policy`, `Referrer-Policy: no-referrer` y `Permissions-Policy`. (Nota sobre XSS en `app.js`: `renderMarkdown` y las tarjetas escapan texto mediante `esc()`, con excepcion puntual de campos numericos o de plantilla; añadir CSP `default-src 'self'` aporta defensa en profundidad).
- **AUD-12 (BAJO — AI Security):** [`busqueda_web.py`](../../src/guarida_manager/busqueda_web.py#L51-L54) filtra *prompt injection* con 4 frases fijas por regex, facilmente evadibles; la defensa real debe seguir basandose en que el modelo nunca tenga autoridad (`GestorAccionesSO` + `authorization.py`), nunca en regex de entrada.
- **AUD-13 (INFORMATIVO — CI/CD):** [`release.yml`](../../.github/workflows/release.yml#L9-L11) declara `permissions: contents: write; packages: write` a nivel global y tanto `ci.yml` como `release.yml` referencian acciones externas por tag (`@v4/@v5/@v6`) en lugar de SHA de commit y carecen de SBOM/atestacion. En el repositorio publico `gh api .../branches/main/protection` devolvio `403` (sin verificacion de proteccion de rama desde el token actual).

### AUD-14 — Falso Positivo Descartado: Inyeccion SQL en `cache.py`
- Revisadas todas las consultas con `execute(f"...")` en `src/` (`cache.py:653,657,664`): corresponden unicamente a migracion interna de nombres de tabla fijos. El resto de consultas SQLite usan parametros enlazados (`?`).

---

## 5. Protecciones Verificadas que Funcionan Correctamente

1. **RBAC *deny-by-default* (`authorization.py`):** Verificado en `exp_http.py` (tests 20-25): `solo_lectura` obtiene `200` en `GET`, `403` en `POST /api/sessions` y `403` en `POST /api/no-existe`; `admin` obtiene `404` en ruta inexistente.
2. **Rechazo de `?token=` en `/api/*` (`server.py`):** Verificado (`401` en `/api/bunker/mode?token=<admin>`), permitiendo unicamente redireccion `302` + `Set-Cookie: HttpOnly; SameSite=Lax` en `GET /`.
3. **CSRF `Origin` / `Sec-Fetch-Site` (`origin_policy.py`):** Verificado rechazo `403` para `Origin: https://evil.example`, `Origin: null`, `http://127.0.0.1:p@evil.example`, puerto distinto y `Sec-Fetch-Site: cross-site`.
4. **Terminacion de arbol de procesos (`process_manager.py`):** Verificado en `exp_sandbox.py`: procesos hijos `detached` terminados al cerrar el Job Object y `breakaway` bloqueado con `PermissionError`.
5. **HITL en acciones SO (`acciones_so.py`):** Lista blanca cerrada (`abrir_en_editor`, `abrir_carpeta`, `abrir_url`), estado inicial `pendiente` y validacion de rutas dentro del proyecto registrado.
6. **Ausencia de secretos en historial activo (`git grep`):** Cero coincidencias de PAT/claves reales en codigo fuente versionado.
