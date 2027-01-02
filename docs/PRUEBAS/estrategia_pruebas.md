# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Estrategia de Pruebas, Cobertura Unitaria y Benchmarks Reproducibles
- **Identificador:** TST-ESTRATEGIA-GLOBAL
- **Versión:** 1.1
- **Fecha de creación:** 2026-11-01
- **Última modificación:** 2027-01-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `tests/` y `herramientas/bench_adr0015.py`
- **Responsable:** Equipo GuarIdA

> **Registro 2027-01-02 (Fix `fecha_afinamiento` más reciente entre barrido HW y evaluación `v2_estricta` + refresco entre fases):**
> - Ampliada [`tests/test_v2_auditoria_externa_p0_p1_p2.py`](../../tests/test_v2_auditoria_externa_p0_p1_p2.py) (`seleccionar_fecha_mas_reciente_iso` y `ultima_fecha_utc`): **`7/7 OK`** (`3.471s`); regresión `test_v2_unificacion_y_sandbox.py` (**`7/7 OK`**, `4.391s`) y `test_v2_web_y_telemetria.py` (**`10/10 OK`**, `3.291s`) — total **`24/24 OK`**.
> - Verificación real sobre `datos/evaluacion_v2.db`: `qwen2.5-3b-chat-q4` resuelve `2027-01-02T15:48:10.565717+00:00` (`16:48` local) frente a la fecha previa del barrido HW (`13:15:28+00:00`).
> - Calidad estática y normativa: `ruff check --select E9,F63,F7,F82,S102` **`0` errores**, `node --check calibracion_ui.js` **`OK`**, `norma auditar documentacion` **`14/14 superados`** y `norma --detalle minimo ejecutar --flujo entrega` (`run_id: ad78abf31335447ca7f69c99aeca48a7`, `0` incidencias nuevas).

> **Registro 2027-01-02 (Claridad UX para usuarios noveles en Fase 2 y Descartes):**
> - Ampliada [`tests/test_v2_auditoria_externa_p0_p1_p2.py`](../../tests/test_v2_auditoria_externa_p0_p1_p2.py): **`7/7 OK`** (`4.279s`, verificando guías desplegables `#launcher-beginner-help`, `#study-beginner-help`, diccionario rápido en `#phase4-guide-details`, retirada de siglas crudas `T_prec`/`T_creat`/`gráficas DEEP` y explicaciones vivas en `calibracion_vista.js` para `(k=3)`, `(k=2)`, `CAM Técnica` y `mucho_contexto`).
> - Suites de regresión ejecutadas con `.\runtime\python\python.exe -m unittest discover -s tests ...`: `test_v2_unificacion_y_sandbox.py` (**`7/7 OK`**, `5.334s`), `test_regimenes_temperatura_cam_v2.py` (**`6/6 OK`**, `8.593s`), `test_barrido_progresivo_dos_niveles.py` (**`5/5 OK`**, `7.394s`) y `test_v2_web_y_telemetria.py` (**`10/10 OK`**, `5.525s`) — total **`35/35 OK`**.
> - Calidad estática, navegador real y normativa: `node --check` **`9/9 OK`** en todos los JS tocados, `ruff check --select E9,F63,F7,F82,S102` **`0` errores**, `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `26.62s`), `herramientas/e2e_playwright_cli.py --json` (**`ok: true`**, `49s`, `4/4` endpoints `200 OK`, `11/11` pasos `rc=0`, **`0` errores / `0` advertencias**), `norma auditar documentacion` **`14/14 superados`** y `norma --detalle minimo ejecutar --flujo entrega` (`run_id: ae44f1a574ed408c81605155eb37a412`, `0` incidencias nuevas).

> **Registro 2027-01-02 (Consolidación Auditoría Externa Fase 2 — P0, P1 y P2: sandbox OS, evidencia/rankings separados, CAM v2 estricto, RAM/TTFT reales, perfiles HW visibles y DOM sin refrescos):**
> - Nueva suite [`tests/test_v2_auditoria_externa_p0_p1_p2.py`](../../tests/test_v2_auditoria_externa_p0_p1_p2.py): **`7/7 OK`** (`4.894s`, cubriendo límite OS de memoria en `sandbox_codigo.py` mediante Windows Job Object / POSIX `RLIMIT_AS` contra bomba RAM, estados explícitos `cribado_adaptativo` / `certificado_completo` / `parcial_cancelado` y rankings separados `k=3` vs `k=2`, techo continuo y semillas rotatorias, etiquetas equilibradas por semilla en cada nivel de `validador_decisiones` y `seguridad_revisor`, puerta estricta de hold-out `>= 50%` + desempate conservador + `min_p` homogéneo en `CAM v2`, perfil HW parcial vs completo + objetivo de puntuación + `ubatch_sizes` + `*.context_length` en cabecera GGUF, aislamiento de BD por controlador + ponderación `75/25` de `Score v2`, y prueba real en Node del DOM en 3 zonas sin refresco de guía/historial, selectores visibles de perfil/objetivo HW y lanzador manual sin temperatura forzada).
> - Suites de regresión ejecutadas con `.\runtime\python\python.exe -m unittest discover -s tests ...`: `test_*v2*.py` (**`46/46 OK`**, `55.085s`; revalidado `test_v2_unificacion_y_sandbox.py` **`7/7 OK`**, `7.019s`), `test_barrido_progresivo*.py` (**`5/5 OK`**, `7.378s`), `test_tuning*.py` (**`30/30 OK`**, `31.402s`), `test_p0_p1_p2_saneamiento.py` (**`12/12 OK`**, `24.298s`), `test_security_critical.py` (**`17/17 OK`**, `20.245s`), `test_engine*.py` (**`32/32 OK`**, `3.536s`), `test_mejoras_afinamiento*.py` (**`3/3 OK`**, `1.231s`) y `test_web*.py` (**`41/41 OK`**, `164.372s`) — total **`186/186 OK`** con `0` fugas hacia `datos/evaluacion_v2.db` (`v2_embeddings: 0`, `v2_perfil_global_motor: 3`).
> - Calidad estática, navegador real y seguridad: `ruff check --select E9,F63,F7,F82,S102` **`0` errores** en todos los Python modificados, `node --check` **`8/8 OK`** en los JS modificados, `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `34.58s`), `herramientas/e2e_playwright_cli.py --json` (**`ok: true`**, `1m36s`, `4/4` endpoints `200 OK`, `11/11` pasos Playwright `rc=0`, **`0` errores / `0` advertencias** en escritorio `1440×900`, `/facil` y móvil `390×844`), `gitleaks` **`0` secretos**.
> - Verificación normativa: `norma auditar documentacion` **`14/14 superados`** (`0` fallidos, `0` advertencias) y `norma --detalle minimo ejecutar --flujo entrega` (`run_id: 46369027132a4688a8dbee630f4fd74d`) **`84/88 superados`** (`0` incidencias nuevas en archivos modificados; únicamente los `19` falsos positivos preexistentes `SEC-AI-005..023`).

> **Registro 2027-01-02 (Unificación raíz v1 → v2: sandbox AST+subproceso, parseo JSON graduado, CAM v2 real, contexto 4K y UI 100 % `v2_estricta`):**
> - Nueva suite [`tests/test_v2_unificacion_y_sandbox.py`](../../tests/test_v2_unificacion_y_sandbox.py): **`7/7 OK`** (`4.215s`, cubriendo sandbox AST + subproceso aislado con timeout anti-bucle infinito, parseo JSON graduado puro vs Markdown vs prosa, diversidad léxica real y no colapso en CAM v2, trazabilidad de fallos por nivel en SQLite, calibración de verificadores técnicos/creativos, retención de `ctx=4096` en Fase 5 y prueba real en Node de `catalogo.py` + `afinamiento.js` + `afinamiento_inspector.js` + `afinamiento_export.js`).
> - Suites de regresión ejecutadas con `.\runtime\python\python.exe -m unittest discover -s tests ...`: `test_*v2*.py` (**`39/39 OK`**, `19.646s`, incluyendo Meta-Auditor de 6 atacantes `<= 15/100` en las 26 especialidades), `test_barrido_progresivo*.py` (**`5/5 OK`**, `2.283s`), `test_p0_p1_p2_saneamiento.py` (**`12/12 OK`**, `11.085s`), `test_mejoras_afinamiento*.py` (**`3/3 OK`**, `0.819s`), `test_especialidades_metricas.py` (**`3/3 OK`**, `5.815s`), `test_tuning*.py` (**`30/30 OK`**, `14.657s`), `test_security_critical.py` (**`17/17 OK`**, `16.979s`), `test_engine*.py` (**`32/32 OK`**, `1.828s`) y `test_web*.py` (**`41/41 OK`**, `148.406s`) — total **`182/182 OK`**.
> - Calidad estática, navegador real y seguridad: `ruff check --select E9,F63,F7,F82,S102` **`0` errores** (`0` `exec()`), `node --check` **`6/6 OK`** en los JS modificados, `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `20.80s`), `herramientas/e2e_playwright_cli.py --json` (**`ok: true`**, `54s`, `4/4` endpoints `200 OK`, `11/11` pasos Playwright `rc=0`, **`0` errores / `0` advertencias** en escritorio `1440×900`, `/facil` y móvil `390×844`), `gitleaks` `8.30.1` **`0` secretos** en archivos modificados y `tests/`.
> - Verificación normativa: `norma auditar documentacion` **`14/14 superados`** (`0` fallidos, `0` advertencias) y `norma --detalle minimo ejecutar --flujo entrega` **`79/83 superados`** (`0` incidencias nuevas en archivos modificados; las alertas `SEC-AI-005..023` son falsos positivos preexistentes por mención literal de `prompt injection` en tests/etiquetas).

> **Registro 2027-01-02 (Filtro `LIKE (contiene)` con comodines en generativos/embeddings y carga diferida por fase/sección):**
> - Ampliada [`tests/test_regimenes_temperatura_cam_v2.py`](../../tests/test_regimenes_temperatura_cam_v2.py): **`6/6 OK`** (`2.437s`, validando en Node `=` y `LIKE (contiene)` con subcadena y comodín `%` en `afinamiento.js` y `afinamiento_embeddings.js`, diferido de `Estudio de Métricas` y `Modelos Especializados` sin llamada temprana a `/api/motores`, y render diferido por fase visible en `fases_ui.js`).
> - Regresiones y verificación integral: `test_v2_web_y_telemetria.py` (**`10/10 OK`**, `3.550s`), `node --check` en los 5 JS modificados (`OK`) y `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `21.03s`).

> **Registro 2027-01-02 (Telemetría viva paso a paso en CAM v2 / Escalera v2 y filtro `=` por nombre de modelo):**
> - Ampliada [`tests/test_regimenes_temperatura_cam_v2.py`](../../tests/test_regimenes_temperatura_cam_v2.py) (`test_telemetria_viva_en_cam_v2_escalera_y_filtro_nombre_modelo`): **`6/6 OK`** (`2.278s`, verificando trazas en vivo de `CAM Técnica`, podas tempranas, `CAM Creativa`, semillas `Hold-out 1/3..3/3`, progreso por nivel `L1..L10` con corte temprano en `EjecutorEscaleraV2`, y filtrado `=` / `contiene` por nombre/ID y `=` numérico en `afinamiento.js`).
> - Regresiones y verificación integral: `test_v2_web_y_telemetria.py` (**`10/10 OK`**, `3.015s`), `test_evaluacion_v2*.py` (**`9/9 OK`**, `0.697s`), `node --check` en `afinamiento.js` y `calibracion_ui.js` (`OK`) y `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `20.65s`).

> **Registro 2027-01-02 (Sincronización guía Auto v2 y orden/temperatura del lanzador manual):**
> - Ampliada [`tests/test_regimenes_temperatura_cam_v2.py`](../../tests/test_regimenes_temperatura_cam_v2.py) (`test_lanzador_manual_ejecuta_cam_antes_de_especialidades_y_sin_temp_fija`): **`5/5 OK`** (`2.041s`, verificando en Node que `ejecutarPlanParaModelos` encola `sweep → cam → tecnicas → creativas → individual` sin `temperatura: 0.7` fija, y que `index.html` ordena `CAM v2` antes de `16 Técnicas`).
> - Regresiones y verificación integral: `test_v2_web_y_telemetria.py` (**`10/10 OK`**, `3.917s`), `test_barrido_progresivo_dos_niveles.py` (**`5/5 OK`**, `2.486s`), `node --check` en `app.js` y `afinamiento_lanzador.js` (`OK`) y `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `23.70s`).

> **Registro 2027-01-02 (Fix continuidad de consola de afinamiento en cambios de fase Auto v2 y cola FIFO):**
> - Ampliada [`tests/test_v2_web_y_telemetria.py`](../../tests/test_v2_web_y_telemetria.py) (`test_auto_v2_y_cola_fifo_no_hacen_desaparecer_consola_en_cambios_de_fase`): **`10/10 OK`** (`2.892s`, validando `activa=True` ininterrumpido y `total_etapas=4` en todas las transiciones de `Auto v2`, tolerancia de error en `Barrido HW`, registro único `auto_v2` en historial, continuidad `activa=True` en relevo de cola FIFO sobre el mismo `modelo_id` y cierre inmediato tras `cancelar_calibracion_ctrl`).
> - Suites de regresión ejecutadas con `.\runtime\python\python.exe -m unittest discover -s tests ...`: `test_regimenes_temperatura_cam_v2.py` (**`4/4 OK`**, `1.694s`), `test_barrido_progresivo_dos_niveles.py` (**`5/5 OK`**, `2.137s`) y `test_p0_p1_p2_saneamiento.py` (**`12/12 OK`**, `11.359s`) — total **`31/31 OK`**, `node --check` en `calibracion_ui.js` (`OK`) y `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `20.49s`).

> **Registro 2027-01-02 (CAM v2 direccional con poda multi-fidelidad, sonda creativa, 3 regímenes de temperatura y `min_p`):**
> - Nueva suite [`tests/test_regimenes_temperatura_cam_v2.py`](../../tests/test_regimenes_temperatura_cam_v2.py): **`4/4 OK`** (`1.893s`, validando reparto exacto `11 + 5 + 10` en 3 regímenes, búsqueda direccional + filtro canario de 1 semilla + poda de acantilados, sonda de diversidad creativa en `CAM v2`, envío de `min_p=0.05` y rescate adaptativo `-1` en `calibracion_v2.py`).
> - Suites de regresión ejecutadas con `.\runtime\python\python.exe -m unittest discover -s tests ...`: `test_evaluacion_v2*.py` (**`9/9 OK`**, `0.739s`), `test_v2_web_y_telemetria.py` (**`9/9 OK`**, `2.868s`), `test_engine*.py` (**`32/32 OK`**, `2.768s`), `test_barrido_progresivo_dos_niveles.py` (**`5/5 OK`**, `5.068s`) y `test_p0_p1_p2_saneamiento.py` (**`12/12 OK`**, `14.711s`) — total **`71/71 OK`** y `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `34.05s`).

> **Registro 2027-01-02 (Rediseño barrido progresivo en dos niveles: perfil permanente HW/Motor + fases progresivas + multimotor + UI):**
> - Nueva suite [`tests/test_barrido_progresivo_dos_niveles.py`](../../tests/test_barrido_progresivo_dos_niveles.py): **`5/5 OK`** (`4.956s`, validando reutilización e invalidación por SHA-256 de `PerfilHardwareMotor`, corte temprano progresivo por OOM/degradación en `ngl` y `ctx -d`, `-ctk/-ctv` + `-nkvo`, conservación de `spec_type` sobre `ctx=4096` + persistencia/restauración de `load_mode` y `precision_pct`, poda progresiva en `stable-diffusion-cpp` y coherencia real de `extraer_paso_desde_mensaje` + `explicarParametroPaso` en Node).
> - Suites de regresión ejecutadas con `.\runtime\python\python.exe -m unittest discover -s tests ...`: `test_tuning*.py` (**`30/30 OK`**, `7.910s`), `test_motores_multimotor.py` (**`8/8 OK`**), `test_engine*.py` (**`32/32 OK`**, `2.032s`) y `test_v2_web_y_telemetria.py` (**`9/9 OK`**, `4.414s`) — total **`84/84 OK`**, `node --check` en `calibracion_ui.js` y `calibracion_vista.js` (`OK`) y `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `28.87s`).

> **Registro 2027-01-02 (Fix afinamiento nocturno: cola FIFO serializada, modo *thinking* b13895, aislamiento `ErrorInferenciaOffline` y descarga OCR sin MLX):**
> - Suites unitarias con `.\runtime\python\python.exe -m unittest discover -s tests ...`: `test_v2_web_y_telemetria.py` (**`9/9 OK`**, `5.655s`, incluyendo serialización FIFO de `Auto v2` con fallo tolerado de barrido HW, `enable_thinking=False` + limpieza `<think>`, aislamiento de `ErrorInferenciaOffline` / `exceed_context_size_error` y excepciones `NameError` en `codigo_parches`), `test_motores_multimotor.py` (**`8/8 OK`**, `2.561s`, incluyendo rechazo de `ollama-windows-amd64-mlx.zip`/`cuda.zip` y verificación post-extracción de ejecutable), `test_evaluacion_v2*.py` (**`9/9 OK`**, `2.780s`), `test_p0_p1_p2_saneamiento.py` (**`12/12 OK`**), `test_tuning*.py` (**`30/30 OK`**, `7.355s`), `test_web.py` (**`35/35 OK`**, `163.660s`), `test_engine*.py` (**`32/32 OK`**, `2.225s`) y `test_security_critical.py` (**`17/17 OK`**, `12.685s`) — total **`152/152 OK`**.
> - Verificación empírica en vivo contra `binarios/gpu/llama-server.exe` b13895 (`qwen3-4b-q4`, `hf-ccore-qwen3.5-4b-3d-coder-q4_k_m` y `qwen2.5-0.5b-chat-q4`): sin `chat_template_kwargs.enable_thinking=false` los modelos híbridos devolvían `content=""` agotando `max_tokens` en `reasoning_content`; con `enable_thinking=False` devuelven el JSON puro esperado en ~1.7 s sin regresiones en modelos no-thinking.
> - Verificación integral: `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `45.99s`: `dependencies`, `python_syntax`, `js_syntax`, `js_runtime`, `css_integrity`, `html_integrity`, `static_quality`, `http_smoke`).

> **Registro 2027-01-01 (Fix Fase 2 modelos ocultos, logs PowerShell/web en vivo y DeepSeek-OCR descargable):**
> - Suites unitarias con `.\runtime\python\python.exe -m unittest discover -s tests ...`: `test_web.py` (**`35/35 OK`**, `72.780s`), `test_motores_multimotor.py` (**`7/7 OK`**, `0.599s`, incluyendo selección `ollama/ollama` para Windows `.zip`, Linux `.tgz` y macOS `.tgz` y detección de `ollama.exe`), `test_p0_p1_p2_saneamiento.py` (**`12/12 OK`**, `7.494s`, incluyendo `leer_cola_log`, `-Encoding UTF8`, `close_fds=True` y guardia anti-regresión `infoMotor`), `test_downloader.py` (**`19/19 OK`**), `test_security_critical.py` (**`17/17 OK`**, `7.321s`) y `test_v2_web_y_telemetria.py` (**`6/6 OK`**, `1.365s`) — total **`96/96 OK`**.
> - Verificación integral: `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`**, `9.65s`), `node --check` en los 4 JS modificados (`OK`), prueba real de scripts PowerShell generados por `log_windows.py` en las 5 categorías (`0` errores stderr, UTF-8 íntegro sin mojibake y streaming en vivo verificado) y recorrido E2E real con `playwright-cli` (`0` errores / `0` advertencias en consola, `45` tarjetas generativas + `5` embeddings + `12` especializados renderizados, modal `#logs-viewer-modal` operativo con `150` líneas en `Descargas` y `14` en `Errores`, y botón activo «Descargar motor» para `ocr-dedicado` en Fase 1 y Fase 2).
> - Verificación normativa `norma --detalle minimo ejecutar --flujo entrega`: `39/43` superados y `0` incidencias en los archivos modificados (las alertas `SEC-AI-005..023` son falsos positivos preexistentes en ficheros de pruebas/filtros de inyección no tocados).

> **Registro 2026-12-31 (Saneamiento Integral Pre-v2 — Oleadas P0, P1 y P2):**
> - Nueva suite [`tests/test_p0_p1_p2_saneamiento.py`](../../tests/test_p0_p1_p2_saneamiento.py): **`12/12 OK`** (`8.223s`, cubriendo Búnker 3 estados + autocierre `finally:`, flags MoE/`--mmproj`/`-lv 4`/`kv_cache_type`, `GestorActualizacionGuarida` case-insensitive + SHA-1 + rollback, *path traversal*, HTTPS/symlinks ZIP, `EvaluadorCapacidades` fail-closed + `GeneradorWrapperCLI` + `OrquestadorWorker`, `GestorKillSwitch` >200 tareas, `BovedaCriptograficaPostcuantica`, búsqueda híbrida `int8` + dimensiones, compactación KV, diff sin Git + conservación de parches en `OrquestadorMultiAgente` y ventanas de logs `v2`).
> - Baterías de regresión ejecutadas con `.\runtime\python\python.exe -m unittest discover -s tests ...`: `test_web*.py` (**`41/41 OK`**, `79.736s`), `test_tuning*.py` (**`30/30 OK`**, `4.238s`), `test_*v2*.py` (**`22/22 OK`**, `1.925s`), `test_security*.py` (**`20/20 OK`**, `9.294s`), `test_downloader.py` (**`19/19 OK`**, `4.113s`), `test_contexto_adaptativo.py` (**`15/15 OK`**, `3.135s`), `test_indice_hibrido.py` (**`9/9 OK`**, `0.085s`), `test_gpu_driver_optimizer.py` (**`6/6 OK`**, `0.127s`), `test_self_updater.py` (**`6/6 OK`**, `2.034s`), `test_motores_multimotor.py` (**`5/5 OK`**, `0.006s`), `test_crypto.py` (**`5/5 OK`**, `3.838s`), `test_orquestador_agentes.py` (**`5/5 OK`**, `3.581s`), `test_worker_etapa3.py` (**`3/3 OK`**), `test_agentes_y_factory.py` (**`3/3 OK`**, `0.279s`) — total **201 tests `OK`, `0` fallos**.
> - **Fix registro de errores de descarga y `asr-dedicado` `.tar.bz2` (`2026-12-31`):** `test_motores_multimotor.py` (**`7/7 OK`**, `0.687s`, validando selección `.tar.bz2` Windows x64, búsqueda recursiva de binarios extraídos y `ocr-dedicado` `descargable_auto=False`), `test_p0_p1_p2_saneamiento.py` (`12/12 OK`), `test_downloader.py` (`19/19 OK`), `node --check` en `descargas_ui.js`/`herramientas_ui.js`/`afinamiento_metricas.js` (`3/3 OK`) y `herramientas/verificar_todo.py --skip-tests` **`8/8 OK` (`10.52s`)**.
> - **Ejecutor multimotor + E2E Playwright CLI + SBOM (`2026-12-31`):** `test_motores_multimotor.py` (**`6/6 OK`**, `0.808s`, barrido HW y test multimodal `v2` para `stable-diffusion-cpp` con validación PNG IHDR y persistencia en `v2_multimodal`/`v2_perfil_global_motor`), `herramientas/e2e_playwright_cli.py --json` (**`ok: true`**, `25s`, `4/4` endpoints `200 OK`, `11/11` pasos Playwright `rc=0`, **`0` errores / `0` advertencias** en escritorio `1440×900`, `/facil` y móvil `390×844`), `norma sbom generar` + `comprobar` (**`actualizado: true`**, `13` paquetes) y alineación de los 14 tests heredados en la suite global de `585` tests.
> - **Calidad estática y humo:** `herramientas/verificar_todo.py --skip-tests` **`8/8 OK` (`11.01s`)**, `ruff check --select E9,F63,F7,F82 src/guarida_manager/ tests/test_p0_p1_p2_saneamiento.py` **`0` errores**, `node --check` **`9/9 OK`** en JS modificados.
> - Sonda HTTP real sobre `ServidorWebGuarida`: `init=0.731s`, `/api/status=1.749s` (`vram_real_gb=0.0`), `/api/models=0.334s` (`en_disco=54`, `v1_leaked=0`), `/api/v2/status=0.108s`, `/api/phases=0.180s` (`fase2_req_ok=true`), `/api/motores` (`5` motores), `/api/system/gpu-drivers=200` y `POST /api/motores/descargar` en modo `autorizable` devuelve `HTTP 403` con `bunker_requiere_autorizacion=true`.

> **Registro 2026-12-31 (Evaluación v2 `v2_estricta`, telemetría real, migración `v0.x`/`v1.x` y Modo Web v2):**
> - `test_evaluacion_v2_nucleo.py` + `test_evaluacion_v2_tecnicas_y_migracion.py`: **`9/9 OK`** (`0.384s`, las 16 especialidades técnicas pasan Meta-Auditor de 6 atacantes `<= 15.0/100`).
> - `test_v2_dinamico_creativas_multimodal.py` + `test_v2_web_y_telemetria.py`: **`9/9 OK`** (`1.565s`, las 10 creativas pasan Meta-Auditor + Elo ciego, 9 suites multimodales, `llama-server.exe --help` real, `obtener_vram_usada_real_gb`, `activar_temporizador_1ms` opt-in, protección térmica + EcoQoS sin `UnicodeDecodeError`, `evaluar_necesidad_rebarrido_tras_update`, migración `v0.x`/`v1.x` y `/api/v2/*`).
> - `test_motores_multimotor.py` (`5/5`), `test_clasificador_gguf.py` (`4/4`), `test_taxonomia_hf.py` (`4/4`), `test_roadmap_f1_f9.py` (`6/6`), `test_web_*.py` (`6/6`): todos **`OK`**.
> - Sonda HTTP real sobre `ServidorWebGuarida`: `GET /`, `GET /api/v2/status` (`llama-server 1.2.0-dev`, 373 flags, `3.951` filas v1 archivadas, `evaluacion_v2.db` limpia), `GET /api/v2/results` y `GET /api/models` (`116` modelos con `evaluacion_v2`) **`OK`**; `node --check` **`6/6 OK`** en Fase 2 JS.
> - **Optimizador seguro de controladores GPU (`2026-12-31`):** `test_gpu_driver_optimizer.py` (**`6/6 OK`** en `0.159s`), `ruff check` `0` errores, AST PowerShell de `optimizar_sistema_admin.ps1` `0` errores, `node --check` en `app.js` y `estado_ui.js` `OK`, y sonda HTTP real `GET /api/system/gpu-drivers` verificada.

> **Registro 2026-12-30 (menú global Logs y fix contador `Cola`):** `node --check` OK en `layout_ui.js`, `descargas_ui.js` y `calibracion_ui.js`.

> **Registro 2026-12-30 (aislamiento de fallos por especialidad en `calibracion.py`):** `py_compile calibracion.py` en verde.

> **Registro 2026-12-30 (buscador abierto a ONNX/Safetensors/PT):** `py_compile search.py` OK y `node --check busqueda_modelos_ui.js` OK.

> **Registro 2026-12-30 (rangos de tamaño, limpieza de resultados y categorías multimodales):** `node --check busqueda_modelos_ui.js` OK y `py_compile search.py` OK.

> **Registro 2026-12-30 (ventanas independientes de logs Opción A):** `log_windows.py` verificado (`LOGS_DIR = D:\ydalgo\Escritorio\GuarIdA\datos\logs`, rechazo `ValueError` en entrada fuera de allowlist → `ALLOWLIST OK`); `herramientas/verificar_todo.py --skip-tests` **`8/8 OK` (`16.16s`)**.

> **Registro 2026-12-30 (fix `btn-refresh-catalog-pipeline` en `app.js`):** `node --check app.js` **`OK`**.

> **Registro 2026-12-30 (mantenimiento automático ampliado en `downloader/models.py`):** `py_compile models.py` OK y prueba aislada de los 6 casos (`Reference-Native-GGUF/`, `gguf/*.gguf`, `token-embd-bf16.gguf`, `leftover.tmp`, `.ov_cache/`, `smollm2-135m-safetensors/` sin `config.json`) → **`CLEANUP TEST OK`**.

> **Registro 2026-12-30 (tamaño honesto en `downloader/search.py`):** `py_compile search.py` OK y `test_mejoras_afinamiento_catalogo.py` **`3/3 OK` (`0.632s`)**.

> **Registro 2026-12-29 (fix `/api/phases/complete`, retirada wizard y catálogo multimodal):** `test_mejoras_afinamiento_catalogo.py` **`3/3 OK` (`0.685s`)**; `test_web.py` (`test_consola_transparente_registra_acciones` + `test_libro_10_fases_bloqueo_secuencial`) **`2/2 OK` (`3.928s`)**.

> **Registro 2026-12-29 (Fase 2 Afinamiento y Matriz visible IA × Embeddings):** `node --check afinamiento.js` OK y `herramientas/verificar_todo.py --skip-tests` **`8/8 OK` (`10.87s`)** tras retirar `#phase4-benchmark-level`/`#phase4-eval-profile` y añadir `#phase2-affinity-card` con carga/evaluación SQLite.

> **Registro 2026-12-29 (Fase 1 Descargas unificada):** `herramientas/verificar_todo.py --skip-tests` **`8/8 OK` (`11.24s`)** tras promover el buscador dinámico multi-repositorio en `index.html` y agrupar el catálogo cacheado local en `<details>`.

> **Registro 2026-12-29 (Release `1.0.0` — revisión cruzada):** Corregido `#form-fine-tuning` en `app.js` y puerta Fase 1 en `web/server.py` (`menu_actions.obtener_modelos_locales`); `test_web.py` **`35/35 OK`** (`33/35` en pasada completa + `2/2 OK` en `3.440s` tras ajustar fixtures); `herramientas/verificar_todo.py --skip-tests` **`8/8 OK` (`10.84s`)**; `tests/security/` **`21/21 OK` (`7.342s`)**; `test_mejoras_afinamiento_catalogo.py` **`3/3 OK` (`0.663s`)**.

> **Registro 2026-12-29 (Cierre E5 y E6 — Bloque E completo):** Auditoría AST en `src/guarida_manager/`: `206` archivos Python, `66,750` líneas, **`0` `except:` desnudos**. Ficha técnica [`capacidades_propias_guarida.md`](../MODULOS/capacidades_propias_guarida.md) creada.

> **Registro 2026-12-29 (Cierre E3 — Seguridad Fases 7 y 10):** `tests/security/` **`21/21 OK` (`7.342s`)** tras endurecer la poda de claves IP en `security/authentication.py`. Revisados `origin_policy.py`, `authorization.py`, `browser_guard.py`, `supply_chain.py` y `web/tunnel.py`.

> **Registro 2026-12-29 (Cierre E2 — E2E Playwright CLI):** `herramientas/verificar_todo.py --skip-tests` **`8/8 OK` (`11.22s`)**; `herramientas/e2e_playwright_cli.py --json` **`ok: true` (`56s`)** con `4/4` endpoints HTTP `200 OK` (`/api/phases`, `/api/models`, `/api/evaluation/b2-matrix`, `/api/downloads/progress`), `11/11` pasos Playwright CLI (`rc=0`), **`0` errores / `0` advertencias** en escritorio (`1440×900`), `/facil` y móvil (`390×844`).

> **Registro 2026-12-29 (puerta Fase 1 y persistencia B2):** `py_compile` OK en `catalog_pipeline.py`, `calibracion.py`, `routes/models.py` y `web/server.py`; `node --check` OK en `modelos_api.js`; `test_mejoras_afinamiento_catalogo.py` **`3/3 OK` (`0.663s`)**.

> **Registro 2026-12-29 (afinamiento 1–5 completo):** `test_mejoras_afinamiento_catalogo.py` **`3/3 OK` (`0.664s`)**; `py_compile` OK en `comun/metricas.py`, `calibracion/parameters/sampling.py` y `downloader/catalog_pipeline.py`; `node --check` OK en `afinamiento.js`, `afinamiento_embeddings.js`, `afinamiento_inspector.js`, `calibracion_vista.js` y `services/modelos_api.js`; verificación directa de `PROVEEDORES_CATALOGO_RESILIENTE` y `verificar_requisito_minimo_fase()` (`OK`).

> **Registro 2026-12-29 (temperaturas canónicas y UI 26 Especialidades):** Verificadas constantes únicas `TEMPERATURAS_CAM_DEFECTO = (0.1, 0.2, 0.4, 0.7, 1.0)` y `TEMPERATURAS_ESPECIALIDADES_DEFECTO = (0.0, 0.1, 0.2, 0.4, 0.7, 1.0)` con `ESCALA_TEMPERATURA_RAPIDA == TEMPERATURAS_CAM_DEFECTO` y `resolver_nivel_evaluacion(...)` (`OK`). Sintaxis JS validada con `node --check` en `afinamiento.js`, `afinamiento_inspector.js` y `calibracion_vista.js` (`OK`). Suite `test_mejoras_afinamiento_catalogo.py`: `3/3 OK` (`0.919s`).

> **Registro 2026-12-29:** Añadida [`tests/test_mejoras_afinamiento_catalogo.py`](../../tests/test_mejoras_afinamiento_catalogo.py) (3/3 `OK` en `2.790s` con `.\runtime\python\python.exe -m unittest discover -s tests -p "test_mejoras_afinamiento_catalogo.py" -v`) validando 2.000 hitos únicos en SQLite, respeto al búnker cerrado y motores de compatibilidad/ficha/descartes. Sintaxis JS validada con `node --check` (10/10 archivos OK) y Python con `py_compile` (5/5 OK).

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

GuarIdA coordina subprocesos nativos (`llama-server`), archivos GGUF de varios gigabytes, SQLite segregado, cifrado PQC-ready, RAG híbrido y una SPA web de 10 fases. Sin una suite automatizada offline con dobles de prueba deterministas, cualquier cambio en flags, SQLite o endpoints HTTP podría introducir regresiones silenciosas.

**Objetivo principal:**

Garantizar validación rápida, determinista y 100 % offline de todos los módulos usando exclusivamente `unittest` de la biblioteca estándar sobre `.\runtime\python\python.exe`.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** `pytest` como dependencia obligatoria o pruebas únicamente manuales con modelos GGUF de varios GB.
- **Solución elegida:** `unittest` nativo (`discover -s tests -v`) con mocks/dobles HTTP locales para `llama-server` y archivos sintéticos GGUF/ZIP, complementado con benchmarks reales (`herramientas/bench_adr0015.py` y `docs/estudio_inferencia/`).

## 4. Funcionamiento interno

**Comando oficial de ejecución (Windows portable):**

```powershell
.\runtime\python\python.exe -m unittest discover -s tests -v
```

*(Nota técnica: en Windows con Python embebido debe usarse `-m unittest discover -s tests ...`, evitando pasar rutas con `/` directamente como módulo).*

**Suites principales en `tests/`:**

- `test_downloader.py`: integridad GGUF estricta, truncamientos, mantenimiento automático, descargas y catálogo (verificado `18/18 OK`, `10.799s` el 2026-12-23).
- `test_binaries_cuda.py`: resolucion CUDA portable (`llama-*-bin-win-cuda-*` + `cudart`), preferencia `forzar_vulkan` / `GUARIDA_BACKEND_PREFERIDO`, extraccion de DLLs `cudart`, respaldo automatico a Vulkan ante fallo y deteccion de ramas CUDA en actualizaciones online (verificado `5/5 OK`, `0.371s` el 2026-12-23).
- `test_model_storage.py`: clasificacion de embeddings, rutas personalizadas independientes (`embeddings_dir`) y reubicacion en cascada de modelos (verificado `4/4 OK`, `1.963s` el 2026-12-23).
- `test_tuning.py`: descubrimiento de capacidades, búsqueda por etapas, scoring generativo y benchmark RAG de embeddings.
- `test_web.py`: libro de 5 fases (Hardware y Descargas, Afinamiento, Bunkerizado, Chat e IDE, Agentes y Descartes), logs categorizados, banner global de descargas, calibración, embeddings, RAG, memoria, chat SSE y túnel (verificado `35/35 OK`, `133.814s` el 2026-12-28 tras actualizar 3 aserciones/patches obsoletos por la modularización de `static/js/` y `web/servicios/catalogo.py`).
- `test_escanear_agentes_local.py`: escáner local incremental con caché SHA-256 (`herramientas/escanear_agentes_local.py`), detección de secretos/patrones de riesgo y validación de binarios/módulos MCP (`3/3 OK`, `0.037s` el 2026-12-28).
- `test_mcp_main.py`: contrato del entrypoint `python -m guarida_manager.mcp` (`2/2 OK`, `0.609s` el 2026-12-28) y respuesta real JSON-RPC `initialize` por `stdio`.
- `test_planes_energia_termico.py`: carga de `datos/planes_energia.json`, cambio temporal a `GuarIdA Enfriamiento` / `GuarIdA Turbo` con fallback a `Equilibrado` / `Alto rendimiento`, restauracion de plan previo y enfriamiento activo + EcoQoS en `comprobar_y_aplicar_proteccion_termica` (verificado `6/6 OK`, `0.071s` el 2026-12-23).
- `test_cache.py` / `test_core.py`: segregación SQLite, migraciones, telemetría rotativa y memoria inmutable `superseded`.
- `test_proyectos.py` / `test_arbol_nodos.py` / `test_bateria_arbol.py` / `test_indice_hibrido.py`: AST, BPE, seguridad de escaneo, RAG híbrido, VLM y servidor MCP.
- `test_chat.py` / `test_comparator.py` / `test_engine.py` / `test_hardware.py` / `test_security.py` / `test_roles.py`.
- `test_estructura_rutas.py`: verificacion post-migracion `app/ -> src/` (resolucion de raiz portable, imports desde `src/`, ejecucion real de `src/main.py --web --help` y `guarida_manager.tuning --help`, lanzadores `.bat`/`.sh`/`.ps1`, CI, Docker, `python312._pth`, nombres ASCII y enlaces relativos en `docs/`).

## 5. Algoritmos y lógica de decisión

No aplica algoritmo de negocio propio; se validan determinísticamente los algoritmos del sistema mediante aserciones exactas sobre salidas esperadas, esquemas SQLite, códigos HTTP y métricas simuladas.

## 6. Elección tecnológica

Python estándar (`unittest`, `unittest.mock`, `tempfile`, `sqlite3`, `http.client`).

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Las pruebas nunca descargan binarios reales de red ni exponen credenciales reales; operan sobre directorios temporales aislados (`tempfile.TemporaryDirectory`).
- **Deuda técnica conocida:** Ninguna en la suite unitaria actual (los 3 fallos heredados de `test_engine.py` y `test_indice_hibrido.py` quedaron saneados el 2026-12-03).

## 8. Integración y pruebas

**Resultado verificado de endurecimiento `security_core.py` y `web/tunnel.py` (`2026-12-28`):**

- `.\runtime\python\python.exe -m unittest discover -s tests/security -p "test_*.py" -v` → **`21/21 OK`** (`8.040s`, incluye `test_web_tunnel.py` `2/2` y casos fail-closed / sin comodin `"*"` en `test_security_advanced.py`).
- `.\runtime\python\python.exe -m unittest discover -s tests -p "test_guardia_ejecucion.py" -v` → **`6/6 OK`** (`0.001s`).

**Resultado verificado de recuperación automática Vulkan `ErrorDeviceLost` (`2026-12-13`):**

- `.\runtime\python\python.exe -m unittest discover -s tests -p "test_engine.py" -v` → **`32/32 OK`** (`2.718s`, incluye `test_deteccion_y_modo_seguro_cpu_vulkan_device_lost`).
- `.\runtime\python\python.exe -m unittest discover -s tests -p "test_web.py" -v` → **`31/31 OK`** (`78.085s`, incluye `test_calibracion_recupera_automaticamente_de_vulkan_device_lost`).
- `.\runtime\python\python.exe -m unittest discover -s tests -p "test_estructura_rutas.py" -v` → **`11/11 OK`** (`4.076s`).

**Resultado verificado de entorno compartido `LD_LIBRARY_PATH` y motor (`2026-12-10` — Issue #5):**

- Comando: `.\runtime\python\python.exe -m unittest discover -s tests -p "test_engine.py" -v` → **`31/31 OK`** (`1.540s`, incluye `test_construir_entorno_binario_llama_linux_y_filtro_n9`) y `test_tuning.py` → **`28/28 OK`** (`6.380s`).

**Resultado verificado de binarios `llama.cpp b13132` (`2026-12-10` — Issue #4):**

- Comando: `.\runtime\python\python.exe -m unittest discover -s tests -p "test_engine.py" -v` → **`30/30 OK`** (`1.584s`) y `test_actualizaciones.py` → **`7/7 OK`** (`1.768s`).

**Resultado verificado de protección `ENOSPC` y descargador (`2026-12-10` — Issue #3):**

- Comando: `.\runtime\python\python.exe -m unittest discover -s tests -p "test_downloader.py" -v`
- Resultado: **`14/14 OK`** (`2.386s`, incluye `test_proteccion_espacio_disco_y_limpieza_enospc`) y `test_cache.py`: **`13/13 OK`** (`3.304s`).

**Resultado verificado de actualizador incremental (`2026-12-10`):**

- Comando: `.\runtime\python\python.exe -m unittest discover -s tests -p "test_self_updater.py" -v`
- Resultado: **`5/5 OK`** (`0.443s`, modos `git` y `github_delta`, comparación por blob SHA-1, bloqueo de rutas protegidas/traversal y modo búnker cerrado).

**Resultado exacto de ejecución completa (`2026-12-10` — tras Issue #2 y alta `qwen4-9b-a3b-q4`):**

- Comando: `.\runtime\python\python.exe -m unittest discover -s tests -p "test_*.py" -v`
- Total ejecutado: **`348 tests` en `190.013s`**
- Resultado global: **`348 OK` (0 fallos, 0 errores)**

**Resultado exacto de ejecución completa (`2026-12-10` — previo):**

- Comando: `.\runtime\python\python.exe -m unittest discover -s tests -p "test_*.py" -v`
- Total ejecutado: **`346 tests` en `178.082s`**
- Resultado global: **`346 OK` (0 fallos, 0 errores)**

**Resultado exacto de ejecución completa (`2026-12-09`):**

- Comando: `.\runtime\python\python.exe -m unittest discover -s tests -p "test_*.py" -v`
- Total ejecutado: **`346 tests` en `147.671s`**
- Resultado global: **`346 OK` (0 fallos, 0 errores)**

**Resultado histórico de ejecución completa (`2026-12-03`):**

- Comando: `.\runtime\python\python.exe -m unittest discover -s tests`
- Total ejecutado: **`240 tests` en `123.374s`**
- Resultado global: **`240 OK` (0 fallos, 0 errores)**
- Suites clave verificadas individualmente al 100 %:
  - `test_cierre_adrs_restantes.py` (`2026-12-13`): **`3/3 OK`** (`0.536s`, cubre `ADR-039` gate empirico Bonsai, `ADR-040` `abliterated` auditados y exclusion de `Heretic`, `ADR-058` diff estructural de versiones y `ADR-060` investigacion multi-fuente con contraste).
  - `test_extensiones_ux_optin.py` (`2026-12-13`): **`5/5 OK`** (`0.105s`, cubre `ADR-038` clinica SIL/RxNorm/SOAP, `ADR-046` buzon anonimo offline-first/relay, `ADR-064` Hub MCP, `ADR-065` SQL solo lectura y protocolos opt-in, `ADR-066` SysAdmin/escritorio, `ADR-067` packs sectoriales MSDA, `ADR-068` perfil accesibilidad WCAG y `ADR-069` percepcion visual determinista).
  - `test_msda.py` (`2026-12-13`): **`10/10 OK`** (`3.579s`).
  - `test_acciones_so.py` (`2026-12-13`): **`6/6 OK`** (`1.995s`).
  - `test_engine.py`: **`30/30 OK`** (`1.552s`, incluye `test_optimizaciones_cpu_pura_adr017`)
  - `test_indice_hibrido.py`: **`9/9 OK`** (`0.152s`, incluye cuantizacion `int8` y `GIVQ1` `mmap`)
  - `test_downloader.py` (`2026-12-06`): **`10/10 OK`** (`1.940s`, incluye `test_cancelar_descarga_en_curso_y_en_cola`)
  - `test_contribucion_comunitaria.py` (`2026-12-06`): **`2/2 OK`** (`0.787s`, paquete anonimo sin PII/rutas locales, consentimiento explicito y envio HTTPS/GitHub Issue).
  - `test_json_estandar.py` (`2026-12-07`): **`6/6 OK`** (`0.268s`, reparacion determinista v2 con `<think>`, URLs/subcadenas `null`/`true` seguras, saltos literales en cadenas, claves sin comillas, coercion de tipos, `<tool_call>` universal y MCP compacto).
  - `test_arnes_modelo.py` (`2026-12-07`): **`4/4 OK`** (`0.445s`, `ast-grep` en herramientas bunker, analisis de consulta y poda extractiva por frases, busqueda de patron AST, lectura quirurgica de lineas, calculadora AST segura y verificador de citas/cifras en MCP).
  - `test_tools.py` (`2026-12-07`): **`3/3 OK`** (`0.660s`, incluye `ast-grep`, `github-token-manager` e integracion automatica `integracion_gtm.py`).
  - `test_acciones_so.py` (`2026-12-06`): **`3/3 OK`** (`0.385s`, lista blanca de acciones SO, bloqueo de `.env`/path traversal, aprobacion/denegacion previa en MCP y controlador web).
  - `test_idea012_codegraph.py` (`2026-12-07`): **`5/5 OK`** (`1.339s`, AST poliglota JS, blast radius/codigo muerto/ciclos, MCP `guarida_explorar`/`guarida_analizar_impacto`, watcher con debounce e instalador MCP multi-agente).
  - `test_proyectos.py` (`2026-12-07`): **`26/26 OK`** (`9.554s`, incluye `test_busqueda_hibrida_filtra_por_archivos_seleccionados`).
  - `test_servicios_bca_s.py` (`2026-12-08`): **`2/2 OK`** (`0.640s`, bloqueo de conectores reales con bunker cerrado, aprobacion humana previa, idempotencia sin duplicacion, colas diferidas `workflows.enqueue`/`resume`, benchmark `BCA-S01..S10` y `POST /api/evaluation/b3-services`)
  - `test_evaluacion.py` (`2026-12-08`): **`5/5 OK`** (`3.124s`, banco Ground-Truth `D1-D5` con particion `TRAIN/VALIDATION/TEST`, bloqueo de errores criticos/alucinaciones, matriz `Embedding x Generativo`, ablacion RAG, Benchmark Agentico `BCA-01..10`, runner funcional multiarchivo `B4` con ejecucion real `unittest`, categorias NORMA y endpoints `B2`/`B3`/`B4`)
  - `test_cam.py` (`2026-12-08`): **`4/4 OK`** (`6.526s`, filtrado de capacidades, creatividad util, limites, Lost in the Middle, Reflection/Self-Consistency, Successive Halving, seguridad adversarial, gestor de perfiles e invalidacion, 7 fases CAM con hold-out, chat adaptativo y endpoint web)
  - `test_tuning.py` (`2026-12-08`): **`26/26 OK`** (`3.693s`, incluye `test_oleada1_benchmark_multidimensional_y_corpus_ampliado`, `test_oleada2_codigo_funcional_instrucciones_y_herramientas`, `test_oleada3_perfil_capacidades_selector_tarea_y_registro_extensible` y `test_subetapa_ab_flags_avanzados_idea002`)
  - `test_execution_sandbox.py` (`2026-12-08`): **`4/4 OK`** (`6.072s`, aislamiento de `HOME`/`USERPROFILE`/`TEMP`, filtrado de secretos, terminacion de arbol de procesos descendientes en timeout, bloqueo de symlinks y ejecucion desde `OrquestadorMultiAgente.ejecutar_tester`)
  - `test_orquestador_agentes.py` (`2026-12-08`): **`3/3 OK`** (`1.593s`, worktree aislado, bloqueo de symlinks en ruta/padres, entorno saneado en `ejecutar_tester`, seguridad de rutas/comandos, deteccion de secretos en diff y perfil CAM)
  - `test_cache.py` (`2026-12-08`): **`13/13 OK`** (`test_metricas_globales_modelos_fusion_y_markdown`, `test_aislamiento_configuracion_optima_por_hardware`)
  - `test_downloader.py` (`2026-12-08`): **`11/11 OK`** (`1.710s`, incluye `qwen3-embedding-0.6b-q5`, `nomic-embed-text-v2-moe-q4` y `validar_archivo_safetensors`)
  - `test_tuning.py` (`2026-12-09`): **`28/28 OK`** (`4.994s`, incluye `test_pre_filtro_llama_bench_fast_path` y `test_clasificar_fallo_pretokenizer_no_soportado`)
  - `test_cam.py` (`2026-12-09`): **`5/5 OK`** (`9.213s`, escala CAM `0.1..1.0`, perfiles por categoria, chat hibrido, ETA Fase 4, `tiempos_calibracion` e `hitos_ia` secuenciales ES/EN)
  - `test_cache.py` (`2026-12-09`): **`13/13 OK`** (`3.366s`)
  - `test_downloader.py` (`2026-12-10`): **`12/12 OK`** (`2.349s`, incluye `test_resolver_sha256_remoto_hf_y_descarga_fail_closed` para resolucion SHA-256 LFS desde Hugging Face `paths-info` / `/raw/` y politica *fail-closed*)
  - `test_services_and_cli.py` (`2026-12-10`): **`4/4 OK`** (`3.352s`)
  - `test_security_critical.py` (`2026-12-10`): **`17/17 OK`** (`7.836s`)
  - `tests/security/` (`2026-12-10`): **`16/16 OK`** (`4.629s`, incluyendo `test_descarga_modelo_fail_closed_sin_sha256`)
  - `test_services_and_cli.py` (`2026-12-09`): **`4/4 OK`** (`5.754s`).
  - `test_web.py -k test_estaticos` (`2026-12-09`): **`1/1 OK`** (`1.404s`, valida `btn-toggle-assistant`, `#phase-copilot-box.hidden`, `is-chat-view` y `body:not(.is-chat-view)`).
  - `test_prioridad5.py` (`2026-12-12`): **`4/4 OK`** (`0.489s`, cubre `P5-1` sincronizacion SQLite `catalogo_verificado`, `P5-2` poda por hardware en `BuscadorAfinamientoEtapas`, `P5-3` viabilidad hardware y `P5-4` buscador multi-repositorio)
  - `test_worker_etapa1.py` (`2026-12-12`): **`6/6 OK`** (`1.424s`, Etapa 1 de GuarIdA Local Worker: cola SQLite persistente con idempotencia, prioridad reactiva/proactiva, cancelacion y reanudacion tras reinicio, `SelectorPruebas`, ejecucion determinista en `SandboxEjecucion` sin red, escalado sin LLM, rutas HTTP/RBAC `/api/worker/*`, herramientas MCP `guarida_worker_*` y CLI `guarida worker`)
  - `test_acciones_so.py` (`2026-12-12`): **`6/6 OK`** (`1.040s`, ejecucion de comandos SO `ejecutar_comando` con permiso previo obligatorio, bloqueo de encadenamiento shell, doble puerta usuario + autorizacion nativa del SO para privilegios elevados UAC/Polkit/sudo/osascript, despacho en chat `<tool_call>`, herramientas MCP `guarida_ejecutar_comando_so`/`guarida_listar_permisos_so` y RBAC `ROL_ADMIN` en `/api/os/permissions/approve`)
  - `test_downloader.py` (`2026-12-12`): **`14/14 OK`** (`2.943s`)
  - `test_tuning.py` (`2026-12-12`): **`29/29 OK`** (`8.017s`)
  - `test_tools.py` (`2026-12-22`): **`4/4 OK`** (`0.450s`)
  - `test_security_critical.py` (`2026-12-22`): **`17/17 OK`** (`6.047s`)
  - `test_actualizaciones.py` (`2026-12-22`): **`12/12 OK`** (`3.661s`)
  - `test_web.py` (`2026-12-22`): **`33/33 OK`** (`56.389s`, incluye `test_embeddings_auto_2_en_1_individual_y_lote` para `Auto 2-en-1` de embeddings individual y por lote)
  - `test_web.py` (`2026-12-12`): **`30/30 OK`** (`72.405s`)
  - `test_tuning.py` (`2026-12-10`): **`29/29 OK`** (`5.212s`, incluye `test_bateria_respeta_timeout_por_peticion_y_deadline`)
  - `test_security_critical.py` (`2026-12-10`): **`17/17 OK`** (`8.475s`, incluye resolucion SHA-256 por tag en `_resolver_sha256_remoto_github` para `ast-grep` `0.38.1`)
  - `test_web.py` (`2026-12-10`): **`30/30 OK`** (`82.247s`)
  - `test_web.py` (`2026-12-09`): **`30/30 OK`** (`69.810s`, incluye `test_cierre_inactividad_opcional_endpoint`)
  - `test_security_critical.py` (`2026-12-09`): **`17/17 OK`** (`6.225s`)
  - `test_estructura_rutas.py` (`2026-12-09`): **`11/11 OK`** (`5.638s`)
  - `test_actualizaciones.py` (`2026-12-09`): **`7/7 OK`** (`1.766s`, incluye `test_fallback_releases_cuando_latest_no_tiene_binario` ante tags sin assets como `v1.1.1`)
  - `test_actualizaciones.py` (`2026-12-08`): **`6/6 OK`** (`1.511s`, incluye `test_comprueba_todas_herramientas_y_radar_tecnologico`, rollback y exposicion en `/api/status`)
  - `test_tools.py` (`2026-12-08`): **`3/3 OK`** (`1.516s`, catalogo de herramientas del bunker e integracion `github-token-manager`)
  - `test_hardware.py` (`2026-12-08`): **`13/13 OK`** (`recomendar_motores_por_hardware` para `intel_igpu`, `nvidia_cuda`, `cpu_puro`)
  - `test_web.py` (`2026-12-08`): **`29/29 OK`** (`62.122s`, incluye `test_tunel_remoto_y_autenticacion`, corpus ampliado de embeddings, calibracion, selector RAG, reporte de fallos y rutas personalizadas)
  - `test_ideas_077_078_079.py` (`2026-12-07`): **`3/3 OK`** (`2.249s`, motor hibrido de contexto por perfil hardware `IDEA-078`, arnes *Zero-Turn* + `<tool_call>` + GBNF `IDEA-079` y asistente copiloto de fases en CPU `IDEA-077`)
  - `test_estructura_rutas.py` (`2026-12-07`): **`11/11 OK`** (`3.116s`, incluye migracion `binarios/`, `compilaciones/` y runner `IDEA-003`)
  - `tests/security/` (`2026-12-08`): **`16/16 OK`** (`3.879s`, `test_auth_and_origin.py`, `test_rce_and_tester.py` y `test_sandbox_and_toctou.py`: `AUTH`, `ORIGIN` estricto IPv6/`Host`, rate-limit `Bearer` sin DoS colateral, `CSP`/`Referrer-Policy`/`Permissions-Policy`, canje `one-time` de tunel, `CSRF`, `RBAC`, cierre bypass `python -c` en Tester, `project_runner.py` B4 en `SandboxEjecucion`, limite `JOB_OBJECT_LIMIT_JOB_MEMORY` en Windows, perfil `.wsb` sin red, bloqueo loopback durante sandbox activo, descarga GGUF *fail-closed* sin SHA-256, snapshots `.json.zlib` sin `pickle` y `TOCTOU` symlink concurrente)
  - `test_tools.py` (`2026-12-08`): **`4/4 OK`** (`1.589s`, incluye `test_manifiesto_herramientas_sin_latest`)
  - `test_security_critical.py` (`2026-12-08`): **`17/17 OK`** (`5.835s`)
  - `test_execution_sandbox.py` (`2026-12-08`): **`4/4 OK`** (`6.047s`)
  - `test_orquestador_agentes.py` (`2026-12-08`): **`5/5 OK`** (`3.613s`, worktree aislado, bloqueo symlinks, `GrafoPlanDAG` aciclico reanudable con verificacion post-condicion, `GestorTrazasAgentes` con deteccion de bucles y `GET /api/agents/traces`)
  - `test_evaluacion.py` (`2026-12-08`): **`5/5 OK`** (`5.326s`)
  - `test_estructura_rutas.py` (`2026-12-08`): **`11/11 OK`** (`3.447s`)
  - `test_services_and_cli.py` (`2026-12-08`): **`4/4 OK`** (`2.250s`, `ModelService`, `ProjectService`, `DiagnosticService`, `formatear_error_humano`, subcomandos CLI `models`/`doctor` `--json`, `GET /api/doctor` y elementos UX `Simple`/`Avanzado` + asistente de 5 pasos en `GET /`)
  - `test_web.py` (`2026-12-08`): **`29/29 OK`** (`66.165s`)
  - `test_security_critical.py` (`2026-12-08`): **`17/17 OK`** (`5.232s`, incluye `test_p0_seguridad_lan_rate_limit_y_bloqueo_rce_agentes`, `test_p0_3_tools_fail_closed_sin_sha256`, `test_p0_1b_csrf_origin_y_auth_antes_de_body` y `test_p1_2_roles_lectura_operador_admin_y_no_token_en_api_qs`: origen real TCP, CSRF, auth antes de leer cuerpo `POST`, roles `solo_lectura`/`operador`/`admin`, rechazo de `?token=` en `/api/*`, rate limit `429`, bloqueo RCE `403`, politica *fail-closed* SHA-256 y bloqueo `/refs/heads/`)
  - `test_opencode.py`: **`4/4 OK`** (`0.115s`)
  - `test_coordinador_cpu.py`: **`3/3 OK`** (`0.460s`)
  - `test_apoyo_clinico.py` (`2026-12-06`): **`10/10 OK`** (`2.885s`, incluye `test_bateria_afinamiento_clinico_diferenciado` con `razonamiento_clinico`).
  - `test_rag_especialidades.py` (`2026-12-07`): **`4/4 OK`** (`8.734s`, curacion cientifica/vigencia/pais, auto-aprovisionamiento al seleccionar modelo clinico, conservar/desestimar/borrar/incorporar documentos propios, MCP y controlador web).
  - `test_actualizaciones.py` (`2026-12-06`): **`5/5 OK`** (`5.404s`, deteccion de actualizaciones online de `llama.cpp` con `digest` SHA-256, respeto de `GUARIDA_MODO_OFFLINE=1`, promocion con flags nuevos, rollback automatico ante regresion/fallo y exposicion en `/api/status`).
  - `test_orquestador_agentes.py`: **`3/3 OK`** (`1.786s`)
  - `test_msda.py`: **`10/10 OK`** (`3.449s`, `MSDA-1..MSDA-4` completos: plantillas anti-SSTI, seed idempotente bloques 1–8, integridad SHA-256, DAG, puente `Local Worker` + `OpenCode` y rutas `/api/msda/*`)
  - `test_catalogo_rag_ingesta.py`: **`5/5 OK`** (`1.635s`, `ADR-035`, `ADR-036`, `ADR-044` y `ADR-045`: multidominio/BYOT, filtros ENS/AI Act, descatalogacion, segregacion de indices, reranker, benchmark A/B e ingesta web BFS anti-SSRF)
  - `test_worker_etapa1.py`..`test_worker_etapa5.py`: **`17/17 OK`** (`3.694s`, Etapas 1–5 completas: cola determinista, perfiles SLM en CPU, sandbox de capacidades, autoridad delegada, `ExecutionCache`, cola proactiva, aislamiento multi-agente, puente SIL y `BCA-Worker`)
  - `test_web.py`: **`30/30 OK`** (`93.529s`, integracion de `motor_msda` y `routes_msda` en `web/server.py`)

**Pendiente de verificar:**

- Validación manual end-to-end contra `llama-server b12823` real tras cambios de UI/embeddings.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-01 | Suite `unittest` base | Validación Fase 1–3 | Cobertura modular offline |
| 1.1 | 2026-12-02 | Ficha oficial + auditoría completa de 213 tests | Gobernanza documental | Trazabilidad real de cobertura |
| 1.2 | 2026-12-03 | Saneamiento de 3 tests heredados y suite 221/221 OK | Resolver deuda en `test_engine` e `indice_hibrido` | Suite unitaria 100 % en verde |
| 1.3 | 2026-12-03 | Auditoria completa y suite global `240/240 OK` | Incorporar cobertura `ADR-020`..`024` e `IDEA-003` | Verificacion integral sin fallos |
| 1.4 | 2026-12-08 | Aislamiento por hardware, catalogo Qwen 4 + Safetensors | Correccion multi-equipo y soporte de pesos | `cache`, `downloader`, `web`, `tuning`, `hardware` en verde |
| 1.5 | 2026-12-13 | Suites `test_msda.py` (`10/10 OK`, `3.449s`) y `test_web.py` (`30/30 OK`, `93.529s`) | Cierre completo del Bloque D (`MSDA-1..MSDA-4`) | Capa dinamica y rutas HTTP verificadas |
| 1.6 | 2026-12-13 | Suite `test_inference_server.py` (`4/4 OK`, `1.232s`) | Cierre de Prioridad 6 (`ADR-033`, `P6-1..P6-4`) | Gates, RAM, router hibrido A+B y OpenCode multi-alias verificados |
| 1.7 | 2026-12-13 | Suites `test_worker_etapa1.py` + `test_worker_etapa2.py` (`9/9 OK`, `2.519s`) | Cierre de Etapa 2 de `Local Worker` | Perfiles SLM, TTL RAM y escalado estructurado verificados |
| 1.8 | 2026-12-13 | Suites `test_worker_etapa1..3.py` (`12/12 OK`, `9.558s`) | Cierre de Etapa 3 de `Local Worker` | Sandbox de capacidades, AST, anti-auto-aprobacion y rollback verificados |
| 1.9 | 2026-12-13 | Suites `test_worker_etapa1..4.py` (`14/14 OK`, `3.098s`) | Cierre de Etapa 4 de `Local Worker` | `ExecutionCache`, eventos proactivos y prioridad reactiva verificados |
| 1.10 | 2026-12-13 | Suites `test_worker_etapa1..5.py` (`17/17 OK`, `3.694s`) | Cierre completo de `Local Worker` (Etapa 5) | Aislamiento multi-agente, SIL bajo aprobacion y `BCA-Worker` verificados |
| 1.11 | 2026-12-13 | Suite global completa (`394/394 OK`, `254.562s`) | Validacion integral tras Bloque D, Prioridad 6, Bloque C y `ADR-035..069` | Repositorio 100 % en verde |
| 1.12 | 2026-12-13 | Suite `test_catalogo_rag_ingesta.py` (`5/5 OK`, `1.635s`) + `test_indice_hibrido.py` (`9/9 OK`, `0.081s`) | Implementacion de `ADR-035`, `036`, `044` y `045` | Catalogo multidominio, ENS, reranker e ingesta web verificados |
| 1.13 | 2026-12-13 | Suites `tests/security/` (`19/19 OK`, `9.316s`) + `test_security_critical.py` (`17/17 OK`, `7.354s`) | Implementacion de Seguridad Avanzada (`ADR-047..055`) | Zero Trust, DLP, Kill-Switch, Snapshots PQC y SBOM verificados |
| 1.14 | 2026-12-13 | Suite `test_agentes_y_factory.py` (`3/3 OK`, `0.304s`) + `test_msda.py` (`10/10 OK`, `3.975s`) | Implementacion de Agentes y Capability Factory (`ADR-037`, `041..043`, `056`, `057`, `059`, `061..063`) | Wrappers CLI, ontologia, widgets anti-XSS, BrowserGuard y negociacion verificados |
| 1.15 | 2026-12-15 | Suite `test_easy_setup.py` (`3/3 OK`, `4.617s`) + `test_inference_server.py` (`4/4 OK`, `1.216s`) | Asistente Web Facil (`/facil`) y lanzamiento de worker con `perfil_servidor` guardado | Flujo automatico para usuarios noveles e integracion OpenCode verificados |
| 1.16 | 2026-12-15 | Suite `test_web.py` (`32/32 OK`, `93.150s`) | Fix de timeout de arranque en `iniciar_motor` para modelos grandes (`codestral-22b-q4`) y reporte `Timeout` en lugar de `None` | Cobertura regresiva de arranque de `llama-server` verificada |
| 1.17 | 2026-12-15 | Suites `test_cam.py` (`6/6 OK`, `17.153s`) y `test_tuning.py` (`29/29 OK`, `9.547s`) | Guia de fases/procesos, historico persistente de cola, configuracion ganadora y temperaturas por categoria (`para_que`) | Trazabilidad de afinamiento, cola y ficha de modelo verificadas |
| 1.18 | 2026-12-15 | Suite `test_actualizaciones.py` (`9/9 OK`, `7.897s`) | Fix `[WinError 5]` en `POST /api/updates/apply` deteniendo `llama-server` y persistencia de actualizaciones pendientes en SQLite | Actualizacion segura de `ggml-base.dll` y memoria entre reinicios verificadas |
| 1.19 | 2026-12-15 | Suite `test_bloque1_ui_y_temporales.py` (`5/5 OK`, `0.536s`) | Fix de buscador multi-repo con comodin `*` y filtro por tarea (`Embeddings`) | Busqueda remota por categoria verificada |
| 1.20 | 2026-12-15 | Suite `test_tuning.py` (`30/30 OK`, `7.299s`) | Fallback de Fase 5 desde `configuraciones_optimas` y tabla de descartes de Fase 6 con metricas y recomendacion | Informes y criterio de descarte verificados |
| 1.21 | 2026-12-15 | Suite `test_cam.py` (`7/7 OK`, `33.336s`) + `node --check app.js` | Coherencia de fases/subfases, progreso monotono y ETA en panel de cola (`Auto 3-en-1` / `CAM` / `Precision`) | Eliminadas contradicciones de fases y saltos de progreso |
| 1.22 | 2026-12-15 | Suites `test_cam.py` (`8/8 OK`, `73.429s`), `test_tuning.py` (`30/30 OK`, `23.511s`) + `node --check app.js` | Pausa termica en Barrido + Precision + CAM con descuento en cronometros y `deadline_ts` | Ni la nota ni los calculos de tiempo se ven penalizados por enfriamiento |
| 1.23 | 2026-12-15 | Suite `test_tuning.py` (`30/30 OK`, `19.013s`) + simulacion `recalcular_scores_desde_logs.py` | Columnas `temperatura_c` y `pausa_termica_s` en `bench_ejecuciones` y script de recalculo historico | Trazabilidad termica por ejecucion y recuperacion de scores sin repetir tests |
| 1.24 | 2026-12-15 | Suite `test_bloque1_ui_y_temporales.py` (`6/6 OK`, `0.473s`) + `node --check app.js` | Indice de fiabilidad (0-100) y badges de confianza en buscador online (`search.py`, `app.js`) | Prioriza publicadores oficiales/verificados frente a variantes alteradas |
| 1.25 | 2026-12-15 | Suites `test_bloque1_ui_y_temporales.py` (`7/7 OK`, `0.507s`) y `test_inference_server.py` (`4/4 OK`, `1.325s`) | Optimizaciones SO sin admin en ejecucion (`os_optimizer.py` + `OptimizerSO`): EcoQoS OFF, timer 1ms, `ABOVE_NORMAL`, plan energia temporal, `EmptyWorkingSet`, RAM hogs y lectura `TdrDelay` | Evita estrangulamiento en segundo plano, libera RAM y avisa si `TdrDelay < 10s` |
| 1.26 | 2026-12-15 | Validacion sintactica `Parser::ParseFile` (`PS1_SYNTAX_OK`) | Asistente unico UAC opcional (`Optimizar_Sistema_Admin.bat`, `optimizar_sistema_admin.ps1` e `instalar_windows.ps1`) con aviso de beneficios/riesgos y `-Revertir` | Configura `TdrDelay=30`, Defender y esquema Alto rendimiento una sola vez para todos los usuarios |
| 1.27 | 2026-12-15 | Suites `test_easy_setup.py` (`4/4 OK`, `6.936s`), `test_bloque1_ui_y_temporales.py` (`7/7 OK`, `0.515s`) + `node --check` (`app.js`, `facil.js`) | Exposicion en Web normal y Web Facil (`/facil`) de la optimizacion unica UAC (`apply`/`revert`) | Permite instalar y revertir desde ambas interfaces web |
| 1.28 | 2026-12-15 | Suites `test_actualizaciones.py` (`11/11 OK`, `8.164s`), `test_downloader.py` (`14/14 OK`, `2.887s`) y `test_security_critical.py` (`17/17 OK`, `7.009s`) | Despliegue en staging de `llama-server` + todas sus DLLs (`llama-common.dll`), verificacion de archivos desbloqueados y rollback tolerante en Windows | Evita corrupcion parcial de `binarios/gpu` y error de DLL faltante al actualizar |
| 1.29 | 2026-12-15 | Suites `test_actualizaciones.py` (`12/12 OK`, `9.962s`), `test_engine.py` (`32/32 OK`, `1.837s`) y `test_hardware.py` (`13/13 OK`, `0.567s`) | `ejecutar_binario_sin_popups` (`SEM_FAILCRITICALERRORS`) y logging de errores `0xC0000135` / bloqueos / rollback en `guarida.binarios` | Elimina el bucle de popups modales en arranque y deja traza exacta en `datos/logs/guarida.log` |
| 1.30 | 2026-12-15 | Suites `test_downloader.py` (`15/15 OK`, `2.906s`) y `test_bloque1_ui_y_temporales.py` (`7/7 OK`, `0.525s`) | Filtro de auxiliares (`mmproj`, `imatrix`, `mtp-`) y shards (`-00001-of-0000N.gguf`) en buscador y fallback Hugging Face | Evita descargar shards parciales de 10 MB como si fueran el modelo completo de 21.5 GB |
| 1.31 | 2026-12-15 | Suites `test_downloader.py` (`17/17 OK`, `3.154s`), `test_cam.py` (`9/9 OK`, `41.480s`) y `test_bloque1_ui_y_temporales.py` (`7/7 OK`, `0.598s`) | Resolucion OCI Ollama SHA-256, locks por ruta en descargas paralelas, nombres unicos por repo en `search.py` e implementacion de `IDEA-097` | Permite descargar modelos Ollama con SHA-256 real, evita corrupcion concurrente de `.part` y adapta el presupuesto RAG por temperatura |
| 1.32 | 2026-12-19 | Suite `test_bench_decisor_multilingue.py` (`4/4 OK`, `0.001s`) + baterias `bench_decisor_multilingue.py`, `bench_laya_y_encoders.py` y `bench_laya_onnx_y_mdeberta.py` (17 ejecuciones en CPU/GPU Vulkan/ONNX INT4/OpenVINO) | Estudio empirico completo de SLMs, `laya-multilingual`, `laya-onnx-int4`, `mDeBERTa-v3` y encoders GGUF | Verifica dataset, metricas y genera ranking historico por categorias en `estudio_decisor_binario_slm.md` |
| 1.33 | 2026-12-19 | Suite `test_dataset_examen_500.py` (`2/2 OK`) + `bench_4_estrategias.py` (500 train -> 120 exam / 8 categorias) | Entrenamiento y comparativa de 4 estrategias (Laya calibrada, Embeddings, Hibrido, Hibrido + Pre-etiquetador Python) | Verifica cero solapamiento textual train/exam y persistencia `.joblib`; **resultados de precision invalidados por fuga de datos regex/examen** (pendiente examen ciego) |
| 1.34 | 2026-12-19 | Suite `test_pretagger_v2_y_ciego.py` (`4/4 OK`, `0.020s`) + `bench_hibridos_cv.py` (StratifiedGroupKFold 5-fold OOF sobre 927 casos / 427 publicos `train`/`val`) | Parser estructural `pretagger_v2.py` (Mod-97, Luhn, Mod-23, AST/JSON/TOML, Aho-Corasick), `Model2Vec Potion-128M`, 14 sistemas hibridos y congelado SHA-256 (`IDEA-099`) | Verifica checksums reales, deduplicacion JSONL y finalistas congelados (`H8b` `91.80%` en publicos con `<1 GB` RAM y `P50=0.68 ms`) listos para examen ciego |
| 1.35 | 2026-12-19 | Ejecucion unica oficial `evaluar_examen_ciego.py` sobre 480 casos ciegos (`0` excluidos, SHA-256 verificado al 100%) | Evaluacion ciega de finalistas congelados (`H3`, `H7`, `H8b`, `H8c`, `H11`) y baselines (`B0`, `H1`) en `ES`/`EN`/`SV` | `H8b` `73.33%` (`86.7%` seguridad/grounding, `80.0%` routing, `71.9/73.8/74.4%` ES/EN/SV); `H1` `91.7%` codigo y `88.3%` PII en `0.06 ms` |
| 1.36 | 2026-12-19 | Recombinacion post-examen `bench_recombinacion_sin_reentrenar.py` (0 pesos reentrenados) + suites `test_*.py` (`10/10 OK`) | Intercambio de capas por dominio (`Pretagger v2` en PII/codigo, `Laya B0` en adversarial, `H8b`/`bge-m3` en routing/seguridad) | `Combo_B` `78.75%` (`61.7 ms` media, `920 MB`), `Combo_F` `78.96%` (`920 MB`), `Combo_C` `76.46%` (`360 MB` 100% CPU, `P50=0.17 ms`) |
| 1.37 | 2026-12-19 | Validacion en segundo examen ciego `blocks_v2` (480 casos, 0 duplicados, SHA-256 verificado) + suites `test_*.py` (`10/10 OK`) | Reevaluacion completa de congelados y `Combo_A..F` sobre muestra ciego v2 | `H11` `71.88%`, `Combo_B` `72.08%` (`920 MB`), `Combo_C` `69.79%` (`360 MB`), `Combo_E` `73.54%`; confirma ventaja sobre `H8b` (`68.33%`) |
| 1.38 | 2026-12-22 | Suite `test_web.py` (`33/33 OK`, `56.389s`) | Modo `Auto 2-en-1` (`Barrido llama.cpp -> Tests RAG`) para embeddings individual y en lote (`Probar todos`) | Verifica flujo `2-en-1` sin CAM en `/api/models/auto-calibrate` y `/api/embeddings/calibrate` |
| 1.39 | 2026-12-22 | Suites `test_tools.py` (`4/4 OK`, `0.450s`), `test_security_critical.py` (`17/17 OK`, `6.047s`), `test_actualizaciones.py` (`12/12 OK`, `3.661s`) + descarga real SHA-256 de `ast-grep` y `cloudflared` | Actualizacion de manifiesto (`ast-grep 0.51.4`, `cloudflared 2026.12.2`, `ripgrep 16.0.0`), ordenacion por `st_mtime` y resiliencia en descarga de herramientas | Desbloquea descarga segura *fail-closed* con SHA-256 y evita bloqueo de lote por herramientas opcionales sin release |
| 1.40 | 2026-12-22 | Suites `test_tools.py` (`4/4 OK`, `2.442s`), `test_security_critical.py` (`17/17 OK`, `6.398s`) + descarga real SHA-256 de `github-token-manager` | Pinning de commit inmutable `ffc8389b` + SHA-256 en `MANIFIESTO_HERRAMIENTAS` y `tools.py` para `github-token-manager` | Permite descarga segura y verificada de `GitHub Token Manager` en Windows y Linux |
| 1.41 | 2026-12-22 | Suites `test_bloque1_ui_y_temporales.py` (`7/7 OK`, `0.559s`), `test_web.py` (`34/34 OK`, `113.604s`) y `test_downloader.py` (`15/17 OK`, `test_filtro_shards_y_auxiliares_gguf_en_buscador_hf` `OK`; 2 errores por disco `D:` con `4.85 GB` libres) | Filtro de auxiliares `dflash` / `/mtp/` y rehidratacion de modelos remotos (`hf-*`, `ollama-*`) en `listar_catalogo_modelos` | Evita descargar borradores DFlash y recupera en la web todos los modelos remotos descargados tras reiniciar |
| 1.42 | 2026-12-22 | Suites `test_web.py` (`35/35 OK`, `74.985s`) y `test_security_critical.py` (`17/17 OK`, `6.743s`) | Importacion manual de `.gguf` locales (`POST /api/models/import-local`, `modo="gguf"` en `/api/fs/pick`) y normas en Fase 3 | Permite abrir/registrar modelos `.gguf` descargados manualmente validando cabecera GGUF y rechazando auxiliares |
| 1.43 | 2026-12-23 | Suites `test_model_storage.py` (`4/4 OK`, `0.744s`), `test_downloader.py` (`18/18 OK`, `3.324s`) y `test_web.py -k rutas` (`1/1 OK`, `1.578s`) | Carpeta separada `embeddings_dir`, servicio `mover_almacenamiento_modelos`, endpoint `POST /api/models/move-storage` y tarjeta en Fase 1 | Verifica movimiento selectivo (solo embeddings / solo generativos / todos) y actualizacion en cascada de SQLite, `rutas.json` y entorno |
| 1.44 | 2026-12-25 | Suites `test_doctor_y_db_sandbox.py` (`8/8 OK`, `0.151s`), `test_self_updater.py` (`6/6 OK`, `1.957s`), `src/main.py -V`, `doctor --compact` y `uninstall --dry-run --compact` (`guarida/v1`) | Fallback SQLite `?mode=ro&immutable=1` en `comun/db.py`, TTL 24 h / opt-out en `self_updater.py`, `-V`/`--version`, `--compact`/`--envelope`, `update --auto`, `uninstall` (`--dry-run`/`--purge`/`--keep-package`) y `doctor` `guarida/v1` | Verificacion aislada en `TemporaryDirectory` sin tocar `datos/` ni red |
| 1.45 | 2026-12-26 | `norma sbom comprobar` (`ok: true`, `actualizado: true`), `norma auditar seguridad` (`35 -> 19` incidencias, `0` secretos, `0` errores SBOM), `test_cam.py` (`9/9 OK`), `test_orquestador_agentes.py` (`5/5 OK`), `test_opencode.py` (`OK`), `test_security_critical.py` (`17/17 OK`), `test_security_advanced.py` (`3/3 OK`) | Regeneracion de `sbom.spdx.json` y ensamblado en ejecucion de 13 fixtures/canarios sinteticos en tests/benchmarks/demos | Elimina falsos positivos de secretos manteniendo comportamiento identico en runtime |
| 1.46 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `14.09s`**), `norma verificar` (`25/25` superados, `0` fallos), `norma auditar documentacion` (`14/14 OK`) | Refactor declarativo de `wireActions()` en `app.js` (`3,388 -> 3,286` lin., `-54.4%` vs `7,213`) con `bindClickMap`/`bindAsyncAction` y actualizacion `16 -> 26` especialidades en `verificar_todo.py` | Reduce boilerplate repetido en JS y alinea el smoke HTTP al catalogo real de 26 especialidades |
| 1.47 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.84s`**), `test_especialidades_metricas.py` (`3/3 OK`), `test_comun_librerias.py` (`4/4 OK`), `test_cam.py` (`9/9 OK`, `42.324s`) | Extraccion de `importar_modelo_gguf_local`, `_actualizar_progreso_calibracion`, `descargar_embeddings_conformes` y `descargar_modelos_seleccionados` (`server.py` `4,900 -> 4,548` lin., `-43.5%` vs `8,055`) | Deduplica la cola de descargas por lotes y aligera el controlador web |
| 1.48 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.12s`**), `test_especialidades_metricas.py` (`3/3 OK`), `test_apoyo_clinico.py` (`10/10 OK`), `test_cam.py` (`9/9 OK`, `42.397s`) | Extraccion de `_reiniciar_motor_modo_seguro_cpu`, `archivar_modelo_descartado`, `_registrar_trabajo_descarga` y `_ejecutar_turno_hibrido_cam` (`server.py` `4,548 -> 4,332` lin., `-46.2%` vs `8,055`) | Continua la modularizacion del controlador web sin regresiones |
| 1.49 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `12.50s`**), `test_actualizaciones.py` (`12/12 OK`), `test_especialidades_metricas.py` (`3/3 OK`), `test_comun_librerias.py` (`4/4 OK`) | Extraccion de `_obtener_precision_modelo_activo`, `obtener_analitica_laboratorio`, `actualizar_llama_server`, `evaluar_matriz_b2` y `evaluar_funcional_b4` (`server.py` `4,332 -> 4,118` lin., `-48.9%` vs `8,055`) | Deja `web/server.py` a 118 lineas de bajar de `4,000` sin regresiones |
| 1.50 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.72s`**), `test_especialidades_metricas.py` (`3/3 OK`), `test_comun_librerias.py` (`4/4 OK`) | Nuevos modulos `web/servicios/sistema_so.py` (`185` lin.) y `web/servicios/demo_ast.py` (`111` lin.); `server.py` `4,118 -> 3,886` lin. (`-51.8%` vs `8,055`) | Rompe la barrera de `4,000` lineas con modulos cohesivos nuevos |
| 1.51 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.69s`**), `test_web_servicios_modulos.py` (`3/3 OK`, `0.004s`), `test_actualizaciones.py` (`12/12 OK`, `9.358s`) | Nuevo modulo `web/servicios/telemetria_estado.py` (`126` lin.), extraccion de `comprobar_actualizaciones_sistema` y `_hidratar_modelos_locales_en_catalogo`, y suite directa `test_web_servicios_modulos.py`; `server.py` `3,886 -> 3,717` lin. (`-53.9%` vs `8,055`) | Ningun metodo de logica de negocio supera ya `57` lineas y los 3 nuevos modulos tienen test directo |
| 1.52 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `13.33s`**), `test_web_servicios_modulos.py` (`4/4 OK`, `0.006s`), `test_orquestador_agentes.py` (`5/5 OK`, `4.689s`), `test_cam.py` (`9/9 OK`, `53.070s`) | Nuevo modulo `web/servicios/orquestacion_agentes.py` (`97` lin.), extraccion de `_construir_resumen_config_ganadora`, `obtener_progreso_calibracion` y `evaluar_agentico_b3`; `server.py` `3,717 -> 3,579` lin. (`-55.6%` vs `8,055`) | **Objetivo `IDEA-102` alcanzado para `web/server.py` (`~3,200-3,600` lin.)** |
| 1.53 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `17.54s`**) | Nuevo modulo `static/js/integraciones_ui.js` (`388` lin., `GuarIdAIntegracionesUI`) registrado en `index.html` y `js_runtime`; `app.js` `3,286 -> 2,962` lin. (`-58.9%` vs `7,213`) | Rompe la barrera de `3,000` lineas en `app.js` con fabrica verificada en Node |
| 1.54 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `8.78s`**) | Nuevo modulo `static/js/calibracion_vista.js` (`238` lin., `GuarIdACalibracionVista`) registrado en `index.html` y `js_runtime`; `app.js` `2,962 -> 2,699` lin. (`-62.6%` vs `7,213`) | Extrae guias, historial y clasificadores puros de calibracion con tabla declarativa |
| 1.55 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `8.71s`**) | Nuevo modulo `static/js/cuadernos_ui.js` (`428` lin., `GuarIdACuadernosUI`) registrado en `index.html` y `js_runtime`; `app.js` `2,699 -> 2,319` lin. (`-67.8%` vs `7,213`) | Extrae cuadernos, fuentes RAG, RAGs guardados, sesiones y selector nativo |
| 1.56 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `8.87s`**) | Nuevos modulos `static/js/fases_ui.js` (`350` lin.) y `static/js/busqueda_modelos_ui.js` (`130` lin.) registrados en `index.html` y `js_runtime`; `app.js` `2,319 -> 1,938` lin. (`-73.1%` vs `7,213`) | Rompe la barrera de `2,000` lineas en `app.js` con fabricas verificadas en Node |
| 1.57 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `8.92s`**) | Nuevo modulo `static/js/layout_ui.js` (`224` lin., `GuarIdALayoutUI`) registrado en `index.html` y `js_runtime`; `app.js` `1,938 -> 1,745` lin. (`-75.8%` vs `7,213`) | **Objetivo `IDEA-102` alcanzado para `static/app.js` (`~1,500-1,800` lin.)** |
| 1.58 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.03s`**) | Nuevo modulo `static/js/analytics_charts.js` (`250` lin., `GuarIdAAnalyticsCharts`) extraido de `analytics.js` (`1,107 -> 890` lin., `-19.6%`) | Separa los 4 graficos SVG y deduplica el enlace de tooltips/clicks en `_bindChartPoints` |
| 1.59 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.14s`**) | Division de `js/afinamiento.js` (`1,068 -> 365` lin., `-65.8%`) en `afinamiento_inspector.js` (`435` lin.) y `afinamiento_embeddings.js` (`279` lin.) registrados en `index.html` y `js_runtime` | Elimina el tercer archivo JS >1,000 lineas manteniendo API publica intacta |
| 1.60 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.30s`**) | Nucleo JS `core/events.js`, `core/actions.js` y dominio puro `domain/afinamiento_reglas.js` integrados en `afinamiento_inspector.js` y `afinamiento_embeddings.js` con tests unitarios en Node (`js_runtime`) | Primer paso de separacion real por capas (dominio puro + delegacion unica de eventos + pub/sub) |
| 1.61 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.33s`**) | Capa de datos `services/modelos_api.js` y eventos `catalog:reload` / `status:refresh` / `calibration:poll` / `downloads:poll` en `app.js`, `busqueda_modelos_ui.js`, `afinamiento_embeddings.js` y `afinamiento_inspector.js` con test Node | Elimina URLs HTTP inline y callbacks cruzados entre vistas de modelos |
| 1.62 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.39s`**) | Capa de datos `services/proyectos_api.js` y eventos `projects:reload` / `sessions:reload` / `memory:reload` migrados en `cuadernos_ui.js` con test Node | Elimina 11 llamadas HTTP inline y el callback `loadMemory` de `cuadernos_ui.js` |
| 1.63 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.61s`**) | Capa de datos `services/sistema_api.js` y migracion de las 19 llamadas HTTP en `integraciones_ui.js` con test Node | Separa por completo la capa de transporte HTTP de las vistas de integracion |
| 1.64 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.61s`**) | Migracion completa de `js/afinamiento.js` (`365 -> 311` lin.) a `modelosApi` + `bus.emit("calibration:poll")` + `GuarIdAActions.delegateActions` | Todo el bloque de afinamiento (3 modulos) queda desacoplado de URLs inline y de re-enlaces por render |
| 1.65 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.49s`**) | Desacoplamiento de `js/fases_ui.js` (`350 -> 323` lin.) con `phase:opened`, `modelosApi` y `delegateActions` | Elimina 11 callbacks cruzados de `fases_ui.js` y centraliza el cambio de fase en `app.js` |
| 1.66 | 2026-12-26 | `norma versionar --comprobar` (`3/3 OK`), `norma versionar {parche,menor,mayor} --dry-run` (`3/3 OK`), `norma auditar documentacion` (`14/14 OK`), `test_comun_librerias.py` (`4/4 OK`, `0.199s`), `cli --version` (`guarida 0.2.0`), `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `15.61s`**) | Configuracion de `versionado` en `.norma/config.json`, `APP_VERSION` en `comun/dependencias.py`, `__version__` en `__init__.py` y eliminacion de literales en `cli.py`, `diagnostic_service.py` y `supply_chain.py` | Resuelve `VER-010` respetando `ADR-022` (`configuracion/pyproject.toml`) |
| 1.67 | 2026-12-26 | `norma versionar parche` (`0.2.0 -> 0.2.1`), `norma versionar --comprobar` (`3/3 OK`), `norma sbom generar` + `comprobar` (`ok: true, actualizado: true`), `cli --version` (`guarida 0.2.1`), `test_comun_librerias.py` (`4/4 OK`, `0.086s`) | Incremento de version parche a `0.2.1` en las 3 fuentes canonicas y regeneracion de `sbom.spdx.json` | Versionado y SBOM sincronizados en `0.2.1` |
| 1.68 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.65s`**), `test_web_servicios_modulos.py` (`4/4 OK`, `0.004s`) | Refactorizacion de `web/routes/integrations.py` y `web/routes/models.py` a tablas declarativas `_GET_ROUTES` / `_POST_ROUTES` | Elimina 4 incidencias `max_lineas_funcion` en `manejar_get`/`manejar_post` |
| 1.69 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.61s`**) | Migracion declarativa de `web/routes/easy.py`, `memory.py`, `msda.py` y `projects.py` a `_GET_ROUTES` / `_POST_ROUTES` / `_DELETE_ROUTES` | Todo `web/routes/` queda unificado bajo tablas declarativas de rutas |
| 1.70 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.75s`**) | Descomposicion de `crear(ctx)` en `actualizaciones_ui.js`, `herramientas_ui.js`, `permisos_so_ui.js` y `proyectos_ui.js` | Elimina 4 incidencias `max_lineas_funcion` en `crear()` sin alterar API publica |
| 1.71 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.67s`**) | Descomposicion de `crear(ctx)` en `feedback_ui.js`, `metricas_chat_ui.js`, `busqueda_modelos_ui.js`, `calibracion_vista.js` y `layout_ui.js` | 9 modulos JS ya con factoria `crear(ctx)` compacta y sin cambios de API publica |
| 1.72 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.73s`**) | Descomposicion de `crear(ctx)` en `navegacion_ui.js`, `estado_ui.js` y `calibracion_ui.js` | 12 modulos JS ya con factoria `crear(ctx)` compacta y helpers cohesionados |
| 1.73 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.69s`**) | Descomposicion de `crear(ctx)` en `afinamiento.js` (`311 -> 244` lin.) y `fases_ui.js` (`323 -> 287` lin.) | 14 modulos JS ya refactorizados sin alterar contratos ni `index.html` |
| 1.74 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.69s`**) | Descomposicion de `crear(ctx)` en `analytics_charts.js`, `afinamiento_embeddings.js` y `afinamiento_inspector.js` | 17 modulos JS ya con factoria `crear(ctx)` compacta |
| 1.75 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.69s`**) | Descomposicion de `crear(ctx)` en `archivo.js`, `chat_ui.js` y `cuadernos_ui.js` | 20 modulos JS ya refactorizados sin alterar contratos ni `index.html` |
| 1.76 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `15.55s`**) | Descomposicion de `crear(ctx)` en `descargas_ui.js` e `integraciones_ui.js` | Cierra el bloque 1 con **22/22 modulos JS** `crear(ctx)` refactorizados |
| 1.77 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `15.54s`**) | Descomposicion de `wireActions()` (`810 -> 12` lin., `-239` netas en `static/app.js`) en 4 funciones de dominio | Elimina el unico aviso de cohesion de entrypoint frontend en `norma verificar` |
| 1.78 | 2026-12-26 | `cli --help` (`OK`), `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.69s`**) | Descomposicion de `construir_parser` (`cli.py`, `82 -> 10` lin.) y `construir_comando` (`engine/server.py`, `173 -> 22` lin., `-40` netas) | Reduce la deuda de cohesion en 2 entrypoints Python clave |
| 1.79 | 2026-12-26 | `MCP tools: 29`, `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.72s`**) | Extraccion de `mcp/herramientas.py` (`mcp/server.py` `863 -> 507` lin.) y descomposicion de `ControladorWebGuarida.__init__` (`109 -> 27` lin.) | **5/5 entrypoints** (frontend + Python) señalados por `norma verificar` ya descompuestos |
| 1.80 | 2026-12-26 | Contrato MCP (`Defined: 29, List: 29, Unknown: True`), `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.69s`**) | Despacho declarativo en `_ejecutar_herramienta` (`mcp/server.py` `507 -> 440` lin.) y descomposicion de `init()` (`static/app.js` `250 -> 18` lin., total `1,454` lin.) | `app.js` rompe la barrera de `1,500` lin. (`-79.8%` vs `7,213`) |
| 1.81 | 2026-12-26 | `cli uninstall --dry-run --json` (`ok: true`), `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.71s`**) | Descomposicion de `_cmd_uninstall` (`cli.py`), `desde_afinamiento` (`engine/server.py` `157 -> 28` lin.) e `iniciar_servidor_web` (`web/server.py` `93 -> 28` lin.) | Cierra la tercera pasada de cohesion en entrypoints Python |
| 1.82 | 2026-12-26 | `cli worker status --json` (`ok: true`, `9` caps), `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.53s`**) | Descomposicion de `_cmd_worker` (`cli.py`), `aplicar_optimizaciones_seguras` (`engine/server.py`) y `_ejecutar_herramienta` (`mcp/server.py`) | **`-57` lin. netas** adicionales; listo para versionar y commitear cuando el usuario indique |
| 1.83 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.72s`**) | Descomposicion de `do_GET` (`web/server.py` `73 -> 25` lin.) y `wireModelsAndCatalogActions` (`static/app.js` `142 -> 5` lin.) | Cierra las 5 funciones de `cohesion_entrypoints` de la ronda actual |
| 1.84 | 2026-12-26 | `cli --help` (`OK`), `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.69s`**) | Extraccion de `cli_parser.py` (`cli.py` `496 -> 412` lin.) y division de `_mapa_herramientas` en `mcp/server.py` | Despeja ambos entrypoints de metodos extensos |
| 1.85 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.61s`**) | Descomposicion de `iniciar_servidor` (`engine/server.py`), `do_POST` (`web/server.py`) y `wireNavigationAndLayoutActions` (`static/app.js`) | **`-33` lin. netas** adicionales; 7 pasadas de cohesion completadas |
| 1.86 | 2026-12-26 | `herramientas/verificar_todo.py --skip-tests` (**`8/8 OK`, `9.85s`**), `test_services_and_cli.py` (**`4/4 OK`**), `test_cli_acciones.py` (**`2/2 OK`**), `MCP OK: 29 29 ping True` | Extraccion de `cli_acciones.py` (`cli.py` `412 -> 346` lin.) y `ejecutar_tool_explorar` (`mcp/server.py` `427 -> 387` lin.); descomposicion de `ejecutar_web_hasta_cierre` y `wireNotebookAndChatActions` | Despeja `cli.py` y `mcp/server.py` de `cohesion_entrypoints` (`fallidos: 371 -> 367`) |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-007`, `ADR-011`, `ADR-014`, `ADR-015`, `ADR-018`
- **Módulos relacionados:** Todos los módulos en `docs/MODULOS/`
