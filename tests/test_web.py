# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias para el servidor web autoalojado de GuarIdA (estilo Antigravity IDE)."""

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock

from guarida_manager.cache import GestorCache
from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web


class TestServidorWebGuarida(unittest.TestCase):
    """Valida API JSON, estáticos HTML/CSS/JS, RAG AST, memoria declarativa y chat."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.base_path = Path(self.tmp_dir.name)
        self.cache = GestorCache(self.base_path / "db")

        self.mock_srv = MagicMock()
        self.mock_srv.host = "127.0.0.1"
        self.mock_srv.port = 8083
        self.mock_srv.esta_activo.return_value = True
        self.mock_srv.obtener_estado.return_value = {
            "activo": True,
            "pid": 9999,
            "uptime_segundos": 12.5,
            "host": "127.0.0.1",
            "port": 8083,
            "modelo": "qwen2.5-3b-chat-q4",
            "n_gpu_layers": 33,
            "ctx_size": 4096,
        }

        self.mock_cli = MagicMock()
        self.mock_cli.base_url = "http://127.0.0.1:8083"
        self.mock_cli.esta_disponible.return_value = True
        self.mock_cli.tokenizar.return_value = [1, 2, 3, 4, 5]
        self.mock_cli.completar_chat.return_value = {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "La función `calcular_indice` está definida en `modulo.py`.",
                    }
                }
            ],
            "usage": {"prompt_tokens": 48, "completion_tokens": 12, "total_tokens": 60},
            "timings": {"predicted_per_second": 41.2, "prompt_per_second": 180.0},
        }

        self.ctrl = ControladorWebGuarida(
            gestor_cache=self.cache,
            gestor_server=self.mock_srv,
            cliente=self.mock_cli,
        )
        self.ctrl.modelo_activo_id = "qwen2.5-3b-chat-q4"

        self.server = crear_servidor_web(host="127.0.0.1", port=0, controlador=self.ctrl)
        self.port = int(self.server.server_address[1])
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)
        self.tmp_dir.cleanup()

    def _get(self, path: str) -> tuple[int, str, dict[str, str]]:
        with self._opener.open(f"{self.base_url}{path}", timeout=5.0) as resp:
            return resp.getcode(), resp.read().decode("utf-8"), dict(resp.headers)

    def _post(self, path: str, payload: dict) -> tuple[int, dict]:
        datos = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=datos,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self._opener.open(req, timeout=10.0) as resp:
            return resp.getcode(), json.loads(resp.read().decode("utf-8"))

    def test_estaticos_estilo_antigravity(self):
        code_html, html, headers = self._get("/")
        self.assertEqual(code_html, 200)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertIn("ANTIGRAVITY BUNKER", html)
        self.assertIn("GuarIdA", html)
        self.assertIn("phase6-disk-summary", html)
        self.assertIn("tunnel-info-box", html)
        self.assertIn("ast-project-select", html)
        self.assertIn("btn-clear-ast-seed", html)
        self.assertIn('data-theme="light"', html)
        self.assertIn("workspace-clean-mode", html)
        self.assertIn("btn-toggle-theme", html)
        self.assertIn("btn-toggle-assistant", html)
        self.assertIn('id="phase-copilot-box" class="copilot-hero-card hidden"', html)
        self.assertIn("Vamos a empezar con tu cuaderno...", html)

        code_css, css_base, _ = self._get("/styles.css")
        self.assertEqual(code_css, 200)
        _, css_tok, _ = self._get("/css/tokens.css")
        _, css_bar, _ = self._get("/css/barra_superior.css")
        _, css_chat_limpio, _ = self._get("/css/chat_limpio.css")
        css = "\n".join([css_tok, css_bar, css_base, css_chat_limpio])
        self.assertIn("color-scheme: light", css)
        self.assertIn('[data-theme="dark"]', css)
        self.assertIn("--bg-canvas: #090b10", css)
        self.assertIn("color-scheme: dark", css)
        self.assertIn("select option", css)
        self.assertIn("body:not(.is-chat-view)", css)

        code_js, js_app, _ = self._get("/app.js")
        self.assertEqual(code_js, 200)
        _, js_est, _ = self._get("/js/estado_ui.js")
        _, js_chat, _ = self._get("/js/chat_ui.js")
        _, js_met, _ = self._get("/js/metricas_chat_ui.js")
        _, js_lay, _ = self._get("/js/layout_ui.js")
        _, js_fas, _ = self._get("/js/fases_ui.js")
        js = "\n".join([js_app, js_est, js_chat, js_met, js_lay, js_fas])
        self.assertIn("applyTheme", js)
        self.assertIn("is-chat-view", js)
        self.assertIn("toggleAssistantPanel", js)
        self.assertIn("/api/status", js)
        self.assertIn("/api/chat", js)
        self.assertIn("Contexto enviado", js)
        self.assertIn("Contexto real del modelo", js)
        self.assertIn("Escritura:", js)
        self.assertIn("/api/models/calibrate-precision", js)
        self.assertIn("Medir ahora", js)
        self.assertIn("renderTunnelInfo", js)
        self.assertIn("renderAstProjectsSelect", js)
        self.assertNotIn("TG: <strong>", js)

    def test_estado_sistema_y_catalogo_modelos(self):
        code_st, raw_st, _ = self._get("/api/status")
        self.assertEqual(code_st, 200)
        st = json.loads(raw_st)
        self.assertIn("hardware", st)
        self.assertIn("telemetria", st)
        self.assertIn("parejas_recomendadas", st)
        self.assertGreater(len(st["parejas_recomendadas"]), 0)
        self.assertTrue(st["servidor"]["disponible_http"])

        code_mod, raw_mod, _ = self._get("/api/models")
        self.assertEqual(code_mod, 200)
        mods = json.loads(raw_mod)["modelos"]
        self.assertTrue(any(m["id"] == "qwen2.5-3b-chat-q4" for m in mods))

    def test_proyecto_ast_memoria_privacidad_y_chat_rag(self):
        repo_dir = self.base_path / "repo_demo"
        repo_dir.mkdir()
        (repo_dir / "modulo.py").write_text(
            "def calcular_indice(valor: int) -> int:\n"
            "    return valor * 2\n\n"
            "def ejecutar_flujo() -> int:\n"
            "    return calcular_indice(21)\n",
            encoding="utf-8",
        )

        code_p, res_p = self._post(
            "/api/projects",
            {"nombre": "Demo AST", "ruta_directorio": str(repo_dir), "descripcion": "Test"},
        )
        self.assertEqual(code_p, 201)
        pid = res_p["proyecto"]["id"]
        self.assertGreaterEqual(res_p["indexacion"]["nodos_ast"], 2)

        code_files, raw_files, _ = self._get(
            f"/api/projects/files?proyecto_id={pid}&semilla=ejecutar_flujo"
        )
        self.assertEqual(code_files, 200)
        datos_files = json.loads(raw_files)
        self.assertTrue(any(d["ruta_relativa"] == "modulo.py" for d in datos_files["documentos"]))
        self.assertTrue(any(n["nombre"] == "calcular_indice" for n in datos_files["nodos_ast"]))

        # Memoria declarativa superseded y modo RGPD
        code_m1, _ = self._post(
            "/api/memory",
            {"sujeto": "puerto_web", "predicado": "es", "objeto": "8080", "proyecto_id": pid},
        )
        self.assertEqual(code_m1, 201)
        code_m2, _ = self._post(
            "/api/memory",
            {"sujeto": "puerto_web", "predicado": "es", "objeto": "9090", "proyecto_id": pid},
        )
        self.assertEqual(code_m2, 201)

        _, raw_mem_act, _ = self._get(f"/api/memory?proyecto_id={pid}")
        hechos_act = json.loads(raw_mem_act)["hechos"]
        self.assertEqual(len(hechos_act), 1)
        self.assertEqual(hechos_act[0]["objeto"], "9090")

        _, raw_mem_all, _ = self._get(f"/api/memory?proyecto_id={pid}&incluir_superseded=1")
        hechos_all = json.loads(raw_mem_all)["hechos"]
        self.assertEqual(len(hechos_all), 2)
        self.assertEqual(hechos_all[0]["estado"], "superseded")

        code_priv, res_priv = self._post("/api/privacy", {"modo": "rgpd_estricto"})
        self.assertEqual(code_priv, 200)
        self.assertEqual(res_priv["modo"], "rgpd_estricto")

        # Comandos en chat (/ficheros, /remember, /recall)
        code_c1, res_c1 = self._post("/api/chat", {"mensaje": "/ficheros", "proyecto_id": pid})
        self.assertEqual(code_c1, 200)
        self.assertTrue(res_c1["comando"])
        self.assertIn("modulo.py", res_c1["respuesta"])
        sid = res_c1["sesion_id"]

        _, res_c2 = self._post(
            "/api/chat",
            {"mensaje": "/remember framework | es | GuarIdA Web", "proyecto_id": pid, "sesion_id": sid},
        )
        self.assertEqual(len(res_c2["hechos_detectados"]), 1)

        _, res_c3 = self._post(
            "/api/chat", {"mensaje": "/recall all", "proyecto_id": pid, "sesion_id": sid}
        )
        self.assertIn("SUPERSEDED", res_c3["respuesta"])

        # Turno conversacional RAG citando fuentes y midiendo métricas
        code_rag, res_rag = self._post(
            "/api/chat",
            {
                "mensaje": "¿Dónde está calcular_indice? correo usuario@ejemplo.com",
                "proyecto_id": pid,
                "sesion_id": sid,
            },
        )
        self.assertEqual(code_rag, 200)
        self.assertFalse(res_rag["comando"])
        self.assertIn("calcular_indice", res_rag["respuesta"])
        self.assertTrue(any(f["archivo"] == "modulo.py" for f in res_rag["fuentes"]))
        self.assertGreater(res_rag["redacciones_privacidad"], 0)
        self.assertAlmostEqual(res_rag["metricas"]["velocidad_generacion_tok_s"], 41.2, places=1)

        prec = res_rag["metricas"]["precision"]
        self.assertEqual(prec["modelo_id"], "qwen2.5-3b-chat-q4")
        self.assertFalse(prec["calibrada"])
        self.assertGreaterEqual(prec["fuentes_citadas"], 1)

        ctx_m = res_rag["metricas"]["contexto"]
        self.assertGreater(ctx_m["enviado_tokens"], 0)
        self.assertGreater(ctx_m["salida_tokens"], 0)
        self.assertEqual(ctx_m["ventana_real_modelo_tokens"], 4096)
        self.assertGreaterEqual(ctx_m["ahorrado_tokens"], 0)
        self.assertGreaterEqual(ctx_m["ahorro_pct"], 0.0)
        self.assertGreater(ctx_m["uso_pct"], 0.0)
        self.assertGreaterEqual(ctx_m["libre_tokens"], 0)

        # Con precisión calibrada en configuraciones_optimas debe reflejarse en métricas
        from guarida_manager.cache import ConfiguracionOptimaRegistro, ModeloRegistro

        self.cache.guardar_modelo(
            ModeloRegistro(
                id="qwen2.5-3b-chat-q4",
                repo_hf="Qwen/test",
                filename="qwen2.5-3b-chat-q4.gguf",
                ruta_local="/fake/qwen2.5-3b-chat-q4.gguf",
                estado="descargado",
            )
        )
        hw_hash = self.ctrl._obtener_hw().hash_hardware
        self.cache.guardar_configuracion_optima(
            ConfiguracionOptimaRegistro(
                modelo_id="qwen2.5-3b-chat-q4",
                hash_hardware=hw_hash,
                n_gpu_layers=33,
                ctx_size=4096,
                batch_size=512,
                kv_cache_tipo="q8_0",
                tok_s_medido=38.0,
                gtt_pico_mb=3200.0,
                fecha_afinamiento="2026-11-29T00:00:00Z",
                precision_pct=93.5,
            )
        )
        code_cal, res_cal = self._post(
            "/api/chat",
            {"mensaje": "Resume modulo.py", "proyecto_id": pid, "sesion_id": sid},
        )
        self.assertEqual(code_cal, 200)
        self.assertTrue(res_cal["metricas"]["precision"]["calibrada"])
        self.assertAlmostEqual(res_cal["metricas"]["precision"]["modelo_pct"], 93.5, places=1)

        # Verificar T6+T17 en la llamada web al motor
        self.mock_cli.tokenizar.assert_not_called()
        call_kw = self.mock_cli.completar_chat.call_args.kwargs
        self.assertEqual(call_kw["id_slot"], 0)
        self.assertIs(call_kw["cache_prompt"], True)
        self.assertIn("[PROYECTO ACTIVO]: 'Demo AST'.\n", call_kw["mensajes"][0]["content"])
        self.assertNotIn("1 archivos indexados", call_kw["mensajes"][0]["content"])
        self.assertEqual(call_kw["mensajes"][1]["role"], "system")
        self.assertIn("framework | es | GuarIdA Web", call_kw["mensajes"][1]["content"])

    def test_cierre_automatico_al_cerrar_web(self):
        import time

        code_st, _, _ = self._get("/api/status")
        self.assertEqual(code_st, 200)
        self.assertFalse(self.ctrl.debe_finalizar_por_cierre_web(gracia_beacon_s=0.1))

        # Simular recarga (F5): beacon tab_closed seguido de latido inmediato
        code_b1, res_b1 = self._post("/api/web/close", {"motivo": "tab_closed"})
        self.assertEqual(code_b1, 200)
        self.assertTrue(res_b1["ok"])
        self._get("/api/status")
        time.sleep(0.12)
        self.assertFalse(self.ctrl.debe_finalizar_por_cierre_web(gracia_beacon_s=0.1))

        # Sin latido tras gracia_beacon_s debe marcar finalización
        self._post("/api/web/close", {"motivo": "tab_closed"})
        time.sleep(0.15)
        self.assertTrue(self.ctrl.debe_finalizar_por_cierre_web(gracia_beacon_s=0.1))

        # Reinicio y cierre manual inmediato
        self.ctrl.reiniciar_monitor_cierre()
        self.assertFalse(self.ctrl.debe_finalizar_por_cierre_web())
        self._post("/api/web/close", {"motivo": "manual"})
        self.assertTrue(self.ctrl.debe_finalizar_por_cierre_web())

    def test_cierre_inactividad_opcional_endpoint(self):
        import time

        self.ctrl.reiniciar_monitor_cierre()
        code_st, raw_st, _ = self._get("/api/status")
        self.assertEqual(code_st, 200)
        self.assertTrue(json.loads(raw_st)["cierre_inactividad_activo"])

        # Desactivar cierre por inactividad
        code_off, res_off = self._post("/api/system/idle-shutdown", {"activo": False})
        self.assertEqual(code_off, 200)
        self.assertFalse(res_off["cierre_inactividad_activo"])

        time.sleep(0.08)
        self.assertFalse(
            self.ctrl.debe_finalizar_por_cierre_web(timeout_inactividad_s=0.02)
        )

        # Reactivar cierre por inactividad
        code_on, res_on = self._post("/api/system/idle-shutdown", {"activo": True})
        self.assertEqual(code_on, 200)
        self.assertTrue(res_on["cierre_inactividad_activo"])
        self.assertTrue(
            self.ctrl.debe_finalizar_por_cierre_web(timeout_inactividad_s=0.02)
        )
        self.ctrl.reiniciar_monitor_cierre()

    def test_tunel_remoto_y_autenticacion(self):
        import urllib.error

        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        # Estado inicial inactivo
        code_st, raw_st, _ = self._get("/api/tunnel/status")
        self.assertEqual(code_st, 200)
        self.assertFalse(json.loads(raw_st)["activo"])

        # Simular túnel activo en memoria (sin lanzar binario real)
        proc_fake = MagicMock()
        proc_fake.poll.return_value = None
        proc_fake.pid = 99999
        with self.ctrl.gestor_tunel._lock:
            self.ctrl.gestor_tunel._proceso = proc_fake
            self.ctrl.gestor_tunel._url_publica = "https://demo-test.trycloudflare.com"
            self.ctrl.gestor_tunel._token_acceso = "tok123seguro"
            self.ctrl.gestor_tunel._puerto_local = self.ctrl.puerto_web_activo

        # Localhost sigue entrando directo
        code_loc, _, _ = self._get("/api/status")
        self.assertEqual(code_loc, 200)

        # Petición externa (simulada con Cf-Connecting-Ip) sin token -> 401 en API
        req_api = urllib.request.Request(
            f"{self.base_url}/api/status",
            headers={"Cf-Connecting-Ip": "203.0.113.10"},
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            opener.open(req_api, timeout=5)
        self.assertEqual(ctx.exception.code, 401)

        # Petición externa a / sin token -> pantalla de login HTML
        req_root = urllib.request.Request(
            f"{self.base_url}/",
            headers={"Cf-Connecting-Ip": "203.0.113.10"},
        )
        with opener.open(req_root, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("Acceso Remoto", resp.read().decode("utf-8"))

        # Login externo con token correcto -> Set-Cookie + acceso 200 a /api/status
        req_login = urllib.request.Request(
            f"{self.base_url}/api/auth/login",
            data=json.dumps({"token": "tok123seguro"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Cf-Connecting-Ip": "203.0.113.10"},
            method="POST",
        )
        with opener.open(req_login, timeout=5) as resp_login:
            self.assertEqual(resp_login.status, 200)
            cookie_hdr = resp_login.headers.get("Set-Cookie") or ""
            self.assertIn("guarida_auth=", cookie_hdr)
            cookie_pair = cookie_hdr.split(";", 1)[0]

        req_auth = urllib.request.Request(
            f"{self.base_url}/api/status",
            headers={"Cf-Connecting-Ip": "203.0.113.10", "Cookie": cookie_pair},
        )
        with opener.open(req_auth, timeout=5) as resp_auth:
            self.assertEqual(resp_auth.status, 200)

        # Detener túnel
        code_stop, res_stop = self._post("/api/tunnel/stop", {})
        self.assertEqual(code_stop, 200)
        self.assertFalse(res_stop["activo"])

    def test_chat_stream_sse_emite_delta_y_fin(self):
        self.ctrl.cliente = MagicMock()
        self.ctrl.cliente.esta_disponible.return_value = True
        self.ctrl.cliente.completar_chat_stream.return_value = iter([
            {"tipo": "delta", "texto": "Respuesta "},
            {"tipo": "delta", "texto": "en vivo"},
            {
                "tipo": "fin",
                "contenido": "Respuesta en vivo",
                "respuesta": {
                    "choices": [{"message": {"role": "assistant", "content": "Respuesta en vivo"}}],
                    "usage": {"prompt_tokens": 15, "completion_tokens": 4, "total_tokens": 19},
                    "timings": {"cache_n": 10, "prompt_n": 5, "predicted_per_second": 18.0},
                },
            },
        ])

        req = urllib.request.Request(
            f"{self.base_url}/api/chat/stream",
            data=json.dumps({"mensaje": "hola stream"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self._opener.open(req, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/event-stream", resp.headers.get("Content-Type", ""))
            cuerpo = resp.read().decode("utf-8")

        eventos = [
            json.loads(line[5:].strip())
            for line in cuerpo.splitlines()
            if line.startswith("data:")
        ]
        self.assertEqual([e["texto"] for e in eventos if e["tipo"] == "delta"], ["Respuesta ", "en vivo"])
        self.assertEqual(eventos[-1]["tipo"], "fin")
        self.assertEqual(eventos[-1]["payload"]["respuesta"], "Respuesta en vivo")

    def test_analytics_endpoints_y_estaticos(self):
        # 1. Estático analytics.js y pestaña Laboratorio en index.html
        code_ajs, ajs, hdrs = self._get("/analytics.js")
        self.assertEqual(code_ajs, 200)
        self.assertIn("application/javascript", hdrs.get("Content-Type", ""))
        self.assertIn("GuaridaAnalytics", ajs)

        _, idx_html, _ = self._get("/")
        self.assertIn('id="phase-1"', idx_html)
        self.assertIn('id="phase-5"', idx_html)
        self.assertNotIn("view-analytics", idx_html)

        # 2. Insertar sesión y config de prueba en SQLite
        with self.cache.sesion() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, ?, ?);",
                ("qwen2.5-3b-chat-q4", "local", "qwen.gguf", "qwen.gguf", "disponible"),
            )
            conn.execute(
                """
                INSERT INTO bench_sesiones (
                    id, modelo_id, sha256_modelo, hash_hardware, sha256_binario,
                    version_build, hash_perfil_barrido, hash_perfil_bateria,
                    objetivo, estado, inicio
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                ("ses_web_1", "qwen2.5-3b-chat-q4", "sm", "hw", "sb", "b12823", "hb", "hbat", "equilibrado", "completada", "2026-11-29"),
            )
            conn.execute(
                "INSERT INTO bench_configs (id, sesion_id, hash_config, args_json, etapa, estado, ram_pico_mb, vram_pico_mb, score, precision_pct) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                ("cfg_web_1", "ses_web_1", "h1", json.dumps({"n_gpu_layers": 33, "ctx_size": 4096, "kv_cache_tipo": "f16", "spec_type": "ngram-simple"}), "etapa_5_spec", "ok", 3072.0, 0.0, 8.15, 95.0),
            )
            conn.execute(
                "INSERT INTO bench_ejecuciones (config_id, escenario, rep, es_calentamiento, prompt_n, predicted_n, pp_tok_s, tg_tok_s, ttft_ms, latencia_total_ms, exito, calidad_pct) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                ("cfg_web_1", "precision_factual", 1, 0, 64, 32, 85.0, 14.5, 1900.0, 3200.0, 1, 95.0),
            )

        # 3. GET /api/analytics/overview
        code_ov, raw_ov, _ = self._get("/api/analytics/overview")
        self.assertEqual(code_ov, 200)
        ov = json.loads(raw_ov)
        self.assertEqual(len(ov["configs"]), 1)
        self.assertEqual(ov["configs"][0]["precision_pct"], 95.0)
        self.assertIn("filtros_disponibles", ov)
        self.assertIn("comparativa_ast_efectiva", ov)

        # 4. GET /api/analytics/report
        code_rep, rep_html, hdrs_rep = self._get("/api/analytics/report?sesion_id=ses_web_1")
        self.assertEqual(code_rep, 200)
        self.assertIn("text/html", hdrs_rep.get("Content-Type", ""))
        self.assertIn("<svg", rep_html)
        self.assertIn("Precisión", rep_html)

        # 5. POST /api/analytics/demo-ast (forzando modo offline determinista)
        self.ctrl.cliente.esta_disponible.return_value = False
        code_demo, res_demo = self._post("/api/analytics/demo-ast", {})
        self.assertEqual(code_demo, 200)
        self.assertEqual(res_demo["origen"], "simulacion_ast_offline")
        self.assertGreater(res_demo["ahorro_tokens_pct"], 0.0)

    def test_calibracion_rapida_precision_endpoint(self):
        from unittest.mock import patch
        from guarida_manager.cache import ConfiguracionOptimaRegistro, ModeloRegistro

        self.cache.guardar_modelo(
            ModeloRegistro(
                id="qwen2.5-3b-chat-q4",
                repo_hf="Qwen/test",
                filename="qwen2.5-3b-chat-q4.gguf",
                ruta_local="/fake/qwen2.5-3b-chat-q4.gguf",
                estado="descargado",
            )
        )
        hw_hash = self.ctrl._obtener_hw().hash_hardware
        self.cache.guardar_configuracion_optima(
            ConfiguracionOptimaRegistro(
                modelo_id="qwen2.5-3b-chat-q4",
                hash_hardware=hw_hash,
                n_gpu_layers=33,
                ctx_size=8192,
                batch_size=512,
                kv_cache_tipo="f16",
                tok_s_medido=38.0,
                gtt_pico_mb=2000.0,
                fecha_afinamiento="2026-11-29T00:00:00Z",
                precision_pct=None,
            )
        )

        with patch("guarida_manager.tuning.bateria.BateriaEstresLlama") as mock_bat_cls:
            inst = mock_bat_cls.return_value
            inst.ejecutar_escenario_calidad.return_value = [
                {"escenario": "calidad_json", "es_calentamiento": 0, "exito": 1, "calidad_pct": 100.0, "tg_tok_s": 12.0, "pp_tok_s": 100.0, "ttft_ms": 200.0}
            ]
            inst.ejecutar_escenario_edicion_codigo.return_value = [
                {"escenario": "edicion_codigo", "es_calentamiento": 0, "exito": 1, "calidad_pct": 90.0, "tg_tok_s": 12.0, "pp_tok_s": 100.0, "ttft_ms": 200.0}
            ]
            inst.ejecutar_escenario_precision_factual.return_value = [
                {"escenario": "precision_factual", "es_calentamiento": 0, "exito": 1, "calidad_pct": 85.0, "tg_tok_s": 12.0, "pp_tok_s": 100.0, "ttft_ms": 200.0}
            ]

            code_cal, res_cal = self._post("/api/models/calibrate-precision", {"modelo_id": "qwen2.5-3b-chat-q4"})

        self.assertEqual(code_cal, 200)
        self.assertTrue(res_cal["ok"])
        self.assertEqual(res_cal["modelo_id"], "qwen2.5-3b-chat-q4")
        self.assertAlmostEqual(res_cal["precision_pct"], 91.7, places=1)
        self.assertEqual(res_cal["desglose"]["json_pct"], 100.0)
        self.assertEqual(res_cal["desglose"]["codigo_pct"], 90.0)
        self.assertEqual(res_cal["desglose"]["factual_pct"], 85.0)
        opt_act = self.cache.obtener_configuracion_optima(
            "qwen2.5-3b-chat-q4", self.ctrl._obtener_hw().hash_hardware
        )
        self.assertIsNotNone(opt_act)
        self.assertAlmostEqual(opt_act["tok_s_medido"], 12.0, places=1)

        code_chat, res_chat = self._post("/api/chat", {"mensaje": "Hola"})
        self.assertEqual(code_chat, 200)
        self.assertTrue(res_chat["metricas"]["precision"]["calibrada"])
        self.assertAlmostEqual(res_chat["metricas"]["precision"]["modelo_pct"], 91.7, places=1)
        self.assertEqual(res_chat["metricas"]["precision"]["desglose"]["json_pct"], 100.0)

    def test_calibracion_recupera_automaticamente_de_vulkan_device_lost(self):
        from unittest.mock import patch
        from guarida_manager.cache import ConfiguracionOptimaRegistro, ModeloRegistro
        from guarida_manager.engine import LlamaServerConfig

        self.cache.guardar_modelo(
            ModeloRegistro(
                id="minicpm5-15b-a2.5b-q4",
                repo_hf="openbmb/MiniCPM5-15B-A2.5B-GGUF",
                filename="MiniCPM5-15B-A2.5B-Q4_K_M.gguf",
                ruta_local="/fake/MiniCPM5-15B-A2.5B-Q4_K_M.gguf",
                estado="descargado",
            )
        )
        hw_hash = self.ctrl._obtener_hw().hash_hardware
        self.cache.guardar_configuracion_optima(
            ConfiguracionOptimaRegistro(
                modelo_id="minicpm5-15b-a2.5b-q4",
                hash_hardware=hw_hash,
                n_gpu_layers=33,
                ctx_size=4096,
                batch_size=512,
                kv_cache_tipo="f16",
                tok_s_medido=12.6,
                gtt_pico_mb=9500.0,
                fecha_afinamiento="2026-12-13T00:00:00Z",
                precision_pct=None,
            )
        )

        cfg_gpu = LlamaServerConfig(
            modelo_path=Path("/fake/MiniCPM5-15B-A2.5B-Q4_K_M.gguf"),
            n_gpu_layers=33,
            ctx_size=4096,
            batch_size=512,
            ubatch_size=512,
            kv_cache_type="f16",
            flash_attn=False,
        )
        self.ctrl.modelo_activo_id = "minicpm5-15b-a2.5b-q4"
        self.ctrl.gestor_server.config_activa = cfg_gpu

        err_vulkan = (
            'Error HTTP 500 en /v1/chat/completions: {"error":{"code":500,'
            '"message":"decode() failed: vk::Queue::submit: ErrorDeviceLost","type":"server_error"}}'
        )
        traducido = self.ctrl._traducir_error_modelo(RuntimeError(err_vulkan))
        self.assertIn("ErrorDeviceLost", traducido)
        self.assertIn("CPU", traducido)

        with (
            patch("guarida_manager.tuning.bateria.BateriaEstresLlama") as mock_bat_cls,
            patch.object(self.ctrl.gestor_server, "detener_servidor", return_value=True),
            patch.object(self.ctrl.gestor_server, "iniciar_servidor") as mock_iniciar,
            patch("guarida_manager.web.server._esperar_servidor_chat", return_value=True),
        ):
            inst = mock_bat_cls.return_value
            inst.ejecutar_escenario_calidad.side_effect = [
                [
                    {"escenario": "calidad_json", "es_calentamiento": 0, "exito": 0, "calidad_pct": 0.0, "error": err_vulkan}
                ],
                [
                    {"escenario": "calidad_json", "es_calentamiento": 0, "exito": 1, "calidad_pct": 100.0, "tg_tok_s": 8.0, "pp_tok_s": 30.0, "ttft_ms": 500.0}
                ],
            ]
            inst.ejecutar_escenario_edicion_codigo.return_value = [
                {"escenario": "edicion_codigo", "es_calentamiento": 0, "exito": 1, "calidad_pct": 90.0, "tg_tok_s": 8.0, "pp_tok_s": 30.0, "ttft_ms": 500.0}
            ]
            inst.ejecutar_escenario_precision_factual.return_value = [
                {"escenario": "precision_factual", "es_calentamiento": 0, "exito": 1, "calidad_pct": 85.0, "tg_tok_s": 8.0, "pp_tok_s": 30.0, "ttft_ms": 500.0}
            ]

            res = self.ctrl.calibrar_precision_modelo_activo(modelo_id="minicpm5-15b-a2.5b-q4")

        self.assertTrue(res["ok"])
        self.assertAlmostEqual(res["precision_pct"], 91.7, places=1)
        self.assertEqual(mock_iniciar.call_count, 1)
        self.assertTrue(cfg_gpu.esta_en_modo_seguro_cpu())
        opt_guardada = self.cache.obtener_configuracion_optima("minicpm5-15b-a2.5b-q4", hw_hash)
        self.assertIsNotNone(opt_guardada)
        self.assertEqual(opt_guardada["n_gpu_layers"], 0)

    def test_libro_10_fases_bloqueo_secuencial(self):
        import urllib.error
        from unittest.mock import patch

        code_ph, raw_ph, _ = self._get("/api/phases")
        self.assertEqual(code_ph, 200)
        ph = json.loads(raw_ph)
        self.assertEqual(ph["total_fases"], 5)
        self.assertEqual(ph["fase_actual"], 1)
        self.assertTrue(ph["fases"][0]["desbloqueada"])
        self.assertFalse(ph["fases"][1]["desbloqueada"])

        with self.assertRaises(urllib.error.HTTPError) as ctx_err:
            self._post("/api/phases/complete", {"fase_num": 2})
        self.assertEqual(ctx_err.exception.code, 400)

        with patch("guarida_manager.web.server.GestorHerramientasBunker.resolver_ruta_ejecutable", return_value="llama-server.exe"), \
             patch("guarida_manager.web.server.menu_actions.obtener_modelos_locales", return_value=[{"id": "qwen2.5-3b-chat-q4", "ruta_local": "dummy.gguf"}, {"id": "bge-m3-q4", "categoria": "embedding", "ruta_local": "dummy_emb.gguf"}]):
            code_c1, res_c1 = self._post("/api/phases/complete", {"fase_num": 1, "resumen": "Hardware y Descargas OK"})
        self.assertEqual(code_c1, 200)
        self.assertEqual(res_c1["fase_actual"], 2)
        self.assertTrue(res_c1["fases"][0]["completada"])
        self.assertEqual(res_c1["fases"][0]["resumen"], "Hardware y Descargas OK")
        self.assertTrue(res_c1["fases"][1]["desbloqueada"])

    def test_ajuste_fino_y_aviso_precision(self):
        code_g, raw_g, _ = self._get("/api/settings/fine-tuning")
        self.assertEqual(code_g, 200)
        ft = json.loads(raw_g)
        self.assertFalse(ft["modificado_manual"])

        code_s, res_s = self._post("/api/settings/fine-tuning", {"temperatura": 0.8})
        self.assertEqual(code_s, 200)
        self.assertTrue(res_s["modificado_manual"])
        self.assertIn("temperatura", res_s["aviso_precision"].lower())

        code_c, res_c = self._post("/api/chat", {"mensaje": "Prueba ajuste fino"})
        self.assertEqual(code_c, 200)
        self.assertTrue(res_c["metricas"]["precision"]["ajuste_fino_modificado"])

        code_r, res_r = self._post("/api/settings/fine-tuning", {"restaurar_defecto": True})
        self.assertEqual(code_r, 200)
        self.assertFalse(res_r["modificado_manual"])

    def test_recomendaciones_hardware_y_archivo_descarte(self):
        from unittest.mock import patch
        from guarida_manager.cache import ConfiguracionOptimaRegistro, ModeloRegistro

        code_rec, raw_rec, _ = self._get("/api/models/recommendations?objetivo=codigo")
        self.assertEqual(code_rec, 200)
        rec = json.loads(raw_rec)
        self.assertIn("por_debajo", rec)
        self.assertIn("recomendado", rec)
        self.assertIn("por_encima", rec)

        dummy_gguf = self.base_path / "dummy-discard.gguf"
        dummy_gguf.write_bytes(b"GGUF" + b"\x00" * 1024)
        self.cache.guardar_modelo(
            ModeloRegistro(
                id="dummy-discard",
                repo_hf="local/test",
                filename="dummy-discard.gguf",
                ruta_local=str(dummy_gguf),
                estado="descargado",
            )
        )
        hw_hash = self.ctrl._obtener_hw().hash_hardware
        self.cache.guardar_configuracion_optima(
            ConfiguracionOptimaRegistro(
                modelo_id="dummy-discard",
                hash_hardware=hw_hash,
                n_gpu_layers=33,
                ctx_size=4096,
                batch_size=512,
                kv_cache_tipo="f16",
                tok_s_medido=25.0,
                gtt_pico_mb=1500.0,
                fecha_afinamiento="2026-11-29T00:00:00Z",
                precision_pct=88.5,
            )
        )

        with patch("guarida_manager.menu_actions.obtener_modelos_locales", return_value=[{"id": "dummy-discard", "ruta_local": str(dummy_gguf), "tamano_mb": 1.0}]):
            code_arc, res_arc = self._post("/api/models/archive", {"modelo_id": "dummy-discard", "motivo": "No usado"})

        self.assertEqual(code_arc, 200)
        self.assertTrue(res_arc["ok"])
        self.assertEqual(res_arc["estado"], "archivado_sin_archivo")
        self.assertFalse(dummy_gguf.exists())
        mod_db = self.cache.obtener_modelo("dummy-discard")
        self.assertEqual(mod_db["estado"], "archivado_sin_archivo")
        opt_db = self.cache.obtener_configuracion_optima("dummy-discard", hw_hash)
        self.assertIsNotNone(opt_db)
        self.assertAlmostEqual(opt_db["precision_pct"], 88.5, places=1)

    def test_idioma_normativa_y_redeteccion_hardware(self):
        code_l, raw_l, _ = self._get("/api/settings/locale")
        self.assertEqual(code_l, 200)
        loc = json.loads(raw_l)
        self.assertEqual(loc["idioma"], "es")
        self.assertEqual(loc["region_normativa"], "ES_EU")

        code_s, res_s = self._post("/api/settings/locale", {"idioma": "en-us"})
        self.assertEqual(code_s, 200)
        self.assertEqual(res_s["idioma"], "en-us")
        self.assertEqual(res_s["region_normativa"], "GLOBAL")

        code_sv, res_sv = self._post("/api/settings/locale", {"idioma": "sv"})
        self.assertEqual(code_sv, 200)
        self.assertEqual(res_sv["idioma"], "sv")
        self.assertEqual(res_sv["region_normativa"], "ES_EU")

        code_esus, res_esus = self._post("/api/settings/locale", {"idioma": "es-us"})
        self.assertEqual(code_esus, 200)
        self.assertEqual(res_esus["region_normativa"], "GLOBAL")

        code_uk, res_uk = self._post("/api/settings/locale", {"idioma": "en-gb"})
        self.assertEqual(code_uk, 200)
        self.assertEqual(res_uk["region_normativa"], "UK")

        code_hw, res_hw = self._post("/api/hardware/redetect", {})
        self.assertEqual(code_hw, 200)
        self.assertIn("hardware", res_hw)
        self.assertIn("telemetria", res_hw)

    def test_recomendaciones_incluyen_qwen3_sin_censura_y_cumplimiento(self):
        code_rec, raw_rec, _ = self._get("/api/models/recommendations?objetivo=equilibrado")
        self.assertEqual(code_rec, 200)
        rec = json.loads(raw_rec)
        todos = rec["por_debajo"] + rec["recomendado"] + rec["por_encima"]
        self.assertGreater(len(todos), 0)
        self.assertTrue(all("cumplimiento" in m for m in todos))
        self.assertTrue(any("qwen3" in m["id"].lower() for m in todos))
        self.assertTrue(any(m["es_sin_censura"] for m in todos))
        self.assertGreater(len(rec.get("embeddings_conformes") or []), 0)
        self.assertIn("modelo_coordinador_ligero", rec)

    def test_descarga_embeddings_conformes_y_progreso(self):
        from unittest.mock import patch

        dummy_path = self.base_path / "emb.gguf"
        dummy_path.write_bytes(b"GGUF" + b"\x00" * 64)

        with patch("guarida_manager.downloader.models.DescargadorModelos.descargar_modelo", return_value=dummy_path):
            code_emb, res_emb = self._post("/api/models/download-compliant-embeddings", {"async": False})

        self.assertEqual(code_emb, 200)
        self.assertTrue(res_emb["ok"])
        self.assertIn("bge-m3-q4", res_emb["modelos"])
        self.assertIn("jina-embeddings-v2-code-q4", res_emb["modelos"])

        code_pr, raw_pr, _ = self._get("/api/downloads/progress")
        self.assertEqual(code_pr, 200)
        pr = json.loads(raw_pr)
        self.assertFalse(pr["activas"])
        self.assertGreater(len(pr["trabajos"]), 0)

    def test_descarga_solo_modelos_seleccionados(self):
        import threading
        import time
        from unittest.mock import patch

        code_ft, _ = self._post(
            "/api/settings/fine-tuning",
            {"modelos_preseleccionados": ["qwen2.5-3b-chat-q4", "qwen3-4b-q4"]},
        )
        self.assertEqual(code_ft, 200)

        descargados: list[str] = []

        def fake_sync(modelo_id: str) -> dict:
            descargados.append(modelo_id)
            return {"ok": True, "modelo_id": modelo_id}

        with (
            patch(
                "guarida_manager.web.server.menu_actions.obtener_modelos_locales",
                return_value=[{"id": "qwen2.5-3b-chat-q4"}],
            ),
            patch.object(self.ctrl, "_ejecutar_descarga_modelo_sync", side_effect=fake_sync),
        ):
            code_dl, res_dl = self._post("/api/models/download-selected", {"async": False})
            self.assertEqual(code_dl, 200)
            self.assertTrue(res_dl["ok"])
            self.assertEqual(res_dl["modelos"], ["qwen3-4b-q4"])
            self.assertEqual(descargados, ["qwen3-4b-q4"])

            code_skip, res_skip = self._post(
                "/api/models/download-selected",
                {"modelos": ["qwen2.5-3b-chat-q4"], "async": False},
            )
            self.assertEqual(code_skip, 200)
            self.assertEqual(res_skip["modelos"], [])
            self.assertEqual(res_skip["omitidos_en_disco"], ["qwen2.5-3b-chat-q4"])
            self.assertEqual(descargados, ["qwen3-4b-q4"])

        # Verificar cola asíncrona pre-registrada para evitar carrera con /api/downloads/progress
        gate = threading.Event()
        async_done: list[str] = []

        def fake_sync_gated(modelo_id: str) -> dict:
            gate.wait(timeout=5.0)
            async_done.append(modelo_id)
            with self.ctrl._lock_descargas:
                self.ctrl._descargas_activas[modelo_id] = {
                    "modelo_id": modelo_id,
                    "estado": "ok",
                    "pct": 100.0,
                    "mensaje": "Completado en disco",
                }
            return {"ok": True, "modelo_id": modelo_id}

        with (
            patch(
                "guarida_manager.web.server.menu_actions.obtener_modelos_locales",
                return_value=[],
            ),
            patch.object(self.ctrl, "_ejecutar_descarga_modelo_sync", side_effect=fake_sync_gated),
        ):
            code_async, res_async = self._post(
                "/api/models/download-selected",
                {"modelos": ["qwen3-4b-q4", "qwen2.5-coder-7b-q4"], "async": True},
            )
            self.assertEqual(code_async, 200)
            self.assertTrue(res_async["iniciado"])

            code_pr, raw_pr, _ = self._get("/api/downloads/progress")
            self.assertEqual(code_pr, 200)
            pr = json.loads(raw_pr)
            self.assertTrue(pr["activas"])
            ids_cola = {t["modelo_id"] for t in pr["trabajos"]}
            self.assertIn("qwen3-4b-q4", ids_cola)
            self.assertIn("qwen2.5-coder-7b-q4", ids_cola)

            gate.set()
            for _ in range(30):
                _, raw_pr2, _ = self._get("/api/downloads/progress")
                if not json.loads(raw_pr2)["activas"]:
                    break
                time.sleep(0.05)

            self.assertEqual(async_done, ["qwen3-4b-q4", "qwen2.5-coder-7b-q4"])

    def test_consola_transparente_registra_acciones(self):
        import io
        from contextlib import redirect_stdout

        from unittest.mock import patch

        buf = io.StringIO()
        with redirect_stdout(buf):
            self.ctrl._consola("Prueba directa de consola", "SISTEMA")
            with patch("guarida_manager.web.server.GestorHerramientasBunker.resolver_ruta_ejecutable", return_value="llama-server.exe"), \
                 patch("guarida_manager.web.server.menu_actions.obtener_modelos_locales", return_value=[{"id": "qwen2.5-3b-chat-q4", "ruta_local": "dummy.gguf"}, {"id": "bge-m3-q4", "categoria": "embedding", "ruta_local": "dummy_emb.gguf"}]):
                self._post("/api/phases/complete", {"fase_num": 1})
            self._post(
                "/api/settings/fine-tuning",
                {"modelos_preseleccionados": ["qwen3-4b-q4"]},
            )
            self._post("/api/privacy", {"modo": "rgpd_estricto"})

        salida = buf.getvalue()
        self.assertIn("[GuarIdA][SISTEMA] Prueba directa de consola", salida)
        self.assertIn("[GuarIdA][FASE] Fase 1 completada", salida)
        self.assertIn("[GuarIdA][CONFIG] Selección Fase 2 guardada", salida)
        self.assertIn("[GuarIdA][PRIVACIDAD] Modo de privacidad actualizado a 'rgpd_estricto'", salida)

    def test_progreso_descargas_incluye_eta_y_resumen_cola(self):
        import time

        with self.ctrl._lock_descargas:
            self.ctrl._descargas_activas.clear()
            self.ctrl._lote_descarga_inicio_ts = time.monotonic() - 10.0

        self.ctrl._registrar_trabajo_descarga(
            job_id="qwen3-4b-q4",
            nombre="Qwen3 4B",
            tipo="modelo",
            estado="en_cola",
            pct=0.0,
            mensaje="En cola...",
            tamano_total_mb=1024.0,
            reiniciar_si_inactivo=True,
        )
        self.ctrl._registrar_trabajo_descarga(
            job_id="qwen2.5-coder-7b-q4",
            nombre="Qwen2.5 Coder 7B",
            tipo="modelo",
            estado="en_cola",
            pct=0.0,
            mensaje="En cola...",
            tamano_total_mb=2048.0,
        )
        # Simular inicio hace 10s (ya en estado 'descargando') y 512/1024 MB descargados
        self.ctrl._registrar_trabajo_descarga(
            job_id="qwen3-4b-q4",
            nombre="Qwen3 4B",
            tipo="modelo",
            estado="descargando",
            pct=1.0,
            mensaje="Conectando...",
            tamano_total_mb=1024.0,
        )
        with self.ctrl._lock_descargas:
            self.ctrl._descargas_activas["qwen3-4b-q4"]["iniciado_ts"] = time.monotonic() - 10.0
        self.ctrl._registrar_trabajo_descarga(
            job_id="qwen3-4b-q4",
            nombre="Qwen3 4B",
            tipo="modelo",
            estado="descargando",
            pct=50.0,
            mensaje="Descargando qwen3-4b-q4.gguf: 512.0/1024.0 MB",
            tamano_total_mb=1024.0,
            descargado_mb=512.0,
        )

        code_pr, raw_pr, _ = self._get("/api/downloads/progress")
        self.assertEqual(code_pr, 200)
        pr = json.loads(raw_pr)
        self.assertTrue(pr["activas"])
        res = pr["resumen"]
        self.assertEqual(res["total_trabajos"], 2)
        self.assertEqual(res["en_cola"], 1)
        self.assertEqual(res["pendientes"], 2)
        self.assertEqual(res["completadas"], 0)
        self.assertEqual(res["actual"]["modelo_id"], "qwen3-4b-q4")
        self.assertAlmostEqual(res["descargado_mb"], 512.0, places=1)
        self.assertAlmostEqual(res["total_mb"], 3072.0, places=1)
        self.assertGreater(res["velocidad_mb_s"], 10.0)
        self.assertIsNotNone(res["eta_actual_s"])
        self.assertIsNotNone(res["eta_total_s"])
        self.assertGreater(res["eta_total_s"], res["eta_actual_s"])

    def test_calibracion_lote_progreso_eta_y_resiliencia(self):
        from unittest.mock import patch

        def fake_iniciar(modelo_id: str, motor_emb_id=None):
            if modelo_id == "mod_corrupto":
                raise RuntimeError(
                    "error loading model: tensor 'blk.12.attn_output.weight' data is not within the file bounds, model is corrupted or incomplete"
                )
            self.ctrl.modelo_activo_id = modelo_id
            return {"activo": True, "modelo_id": modelo_id}

        with (
            patch.object(self.ctrl, "iniciar_motor", side_effect=fake_iniciar),
            patch.object(self.ctrl.cliente, "esta_disponible", return_value=False),
            patch("guarida_manager.tuning.bateria.BateriaEstresLlama") as mock_bat_cls,
        ):
            inst = mock_bat_cls.return_value
            inst.ejecutar_escenario_calidad.return_value = [
                {"escenario": "calidad_json", "es_calentamiento": 0, "exito": 1, "calidad_pct": 100.0, "tg_tok_s": 14.5, "pp_tok_s": 100.0, "ttft_ms": 200.0}
            ]
            inst.ejecutar_escenario_edicion_codigo.return_value = [
                {"escenario": "edicion_codigo", "es_calentamiento": 0, "exito": 1, "calidad_pct": 90.0, "tg_tok_s": 14.5, "pp_tok_s": 100.0, "ttft_ms": 200.0}
            ]
            inst.ejecutar_escenario_precision_factual.return_value = [
                {"escenario": "precision_factual", "es_calentamiento": 0, "exito": 1, "calidad_pct": 85.0, "tg_tok_s": 14.5, "pp_tok_s": 100.0, "ttft_ms": 200.0}
            ]
            code, res_lote = self._post(
                "/api/models/calibrate-precision",
                {"modelos": ["qwen2.5-3b-chat-q4", "mod_corrupto"], "async": False},
            )
            self.assertEqual(code, 200)
            self.assertTrue(res_lote["ok"])
            self.assertEqual(len(res_lote["resultados"]), 1)
            self.assertGreater(res_lote["resultados"][0]["tg_mediana"], 0.0)

        code_p, raw_p, _ = self._get("/api/calibration/progress")
        self.assertEqual(code_p, 200)
        prog = json.loads(raw_p)
        self.assertFalse(prog["activa"])
        res = prog["resumen"]
        self.assertEqual(res["total_modelos"], 2)
        self.assertEqual(res["completados"], 1)
        self.assertEqual(res["errores"], 1)
        self.assertEqual(res["pct_global"], 100.0)
        err_job = next(t for t in prog["trabajos"] if t["modelo_id"] == "mod_corrupto")
        self.assertIn("incompleto o dañado", err_job["error"])

    def test_mantenimiento_inicio_expone_resumen_en_status(self):
        dir_m = self.base_path / "models_mant"
        dir_m.mkdir()
        (dir_m / "corrupto.gguf").write_bytes(b"NO_ES_GGUF")
        (dir_m / "huerfano.gguf.part").write_bytes(b"1234")

        res = self.ctrl.ejecutar_mantenimiento_inicio(directorio_modelos=dir_m)
        self.assertEqual(len(res["eliminados"]), 1)
        self.assertEqual(len(res["part_eliminados"]), 1)

        code, raw, _ = self._get("/api/status")
        self.assertEqual(code, 200)
        st = json.loads(raw)
        self.assertIsNotNone(st["mantenimiento"])
        self.assertEqual(len(st["mantenimiento"]["eliminados"]), 1)

    def test_calibracion_embeddings_rag_y_ganador_automatico(self):
        from unittest.mock import patch

        locales_fake = [
            {"id": "bge-m3-q4", "ruta_local": str(self.base_path / "bge.gguf"), "tamano_mb": 417.0},
            {"id": "all-minilm-l6-v2-q8", "ruta_local": str(self.base_path / "mini.gguf"), "tamano_mb": 24.0},
        ]

        def fake_iniciar(modelo_id: str, motor_emb_id=None):
            self.ctrl.modelo_activo_id = modelo_id
            return {"activo": True, "modelo_id": modelo_id}

        from guarida_manager.tuning.bateria import BateriaEstresLlama

        corpus_q = BateriaEstresLlama._obtener_corpus_embedding_rag("es", "quick")
        doc_idx = {txt: i for i, (_, txt) in enumerate(corpus_q["docs"])}
        id_to_idx = {did: i for i, (did, _) in enumerate(corpus_q["docs"])}
        q_idx = {qtxt: id_to_idx[gid] for qtxt, gid, _ in corpus_q["queries"]}
        n_dims = len(corpus_q["docs"])

        def fake_embed(texto: str):
            if self.ctrl.modelo_activo_id == "all-minilm-l6-v2-q8":
                # Modelo débil: casi ortogonal uniforme (poca separación)
                return [1.0, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2]
            vec = [0.05] * n_dims
            idx = doc_idx.get(texto)
            if idx is None:
                idx = q_idx.get(texto)
            if idx is not None:
                vec[idx] = 1.0
            return vec

        with (
            patch("guarida_manager.menu_actions.obtener_modelos_locales", return_value=locales_fake),
            patch.object(self.ctrl, "iniciar_motor", side_effect=fake_iniciar),
            patch.object(self.ctrl.cliente, "esta_disponible", return_value=False),
            patch.object(self.ctrl.cliente, "calcular_embedding", side_effect=fake_embed),
        ):
            code, res = self._post(
                "/api/embeddings/calibrate",
                {"modelos": ["bge-m3-q4", "all-minilm-l6-v2-q8"], "async": False},
            )
            self.assertEqual(code, 200)
            self.assertTrue(res["ok"])
            self.assertEqual(len(res["resultados"]), 2)

            bge_res = next(r for r in res["resultados"] if r["modelo_id"] == "bge-m3-q4")
            self.assertEqual(bge_res["desglose"]["top1_pct"], 100.0)
            self.assertEqual(bge_res["desglose"]["recall3_pct"], 100.0)
            self.assertEqual(bge_res["desglose"]["mrr_pct"], 100.0)
            self.assertEqual(res["ganadores"]["global"]["modelo_id"], "bge-m3-q4")
            self.assertEqual(self.ctrl.motor_emb_id, "bge-m3-q4")

            code_m, raw_m, _ = self._get("/api/models")
            self.assertEqual(code_m, 200)
            mods_data = json.loads(raw_m)
            gan = mods_data["emb_ganadores"]
            self.assertEqual(gan["global"]["modelo_id"], "bge-m3-q4")
            self.assertIn("por_metrica", gan)
            self.assertEqual(
                set(gan["por_metrica"].keys()),
                {"top1", "recall3", "mrr", "idioma", "recall5", "ndcg5", "robustez", "margen_coseno", "codigo"},
            )
            self.assertIn("mejor_calidad", gan["por_metrica"]["codigo"])
            self.assertIn("rapido_bueno", gan["por_metrica"]["codigo"])
            self.assertIn("agilidad_pct", gan["global"])
            self.assertIn("bge-m3-q4", gan["conservar_ids"])

    def test_rehidratacion_modelos_remotos_en_catalogo_web(self):
        from unittest.mock import patch
        from guarida_manager.downloader.models import CatalogoModelos

        mid_remoto = "hf-demo-remote-uncensored-q4_k_m"
        CatalogoModelos.MODELOS.pop(mid_remoto, None)
        locales_fake = [
            {
                "id": mid_remoto,
                "repo_hf": "demo/Remote-Uncensored-GGUF",
                "filename": "Remote-Uncensored.Q4_K_M.gguf",
                "ruta_local": "C:/fake/Remote-Uncensored.Q4_K_M.gguf",
                "tamano_mb": 4096.0,
                "estado": "descargado",
            }
        ]
        try:
            with patch("guarida_manager.menu_actions.obtener_modelos_locales", return_value=locales_fake):
                self.ctrl._invalidar_caches_modelos()
                code_m, raw_m, _ = self._get("/api/models")
                self.assertEqual(code_m, 200)
                mods_data = json.loads(raw_m)
                encontrado = next((m for m in mods_data["modelos"] if m["id"] == mid_remoto), None)
                self.assertIsNotNone(encontrado)
                self.assertTrue(encontrado["en_disco"])
                self.assertEqual(encontrado["categoria"], "uncensored")
                self.assertEqual(encontrado["tamano_gb"], 4.0)
        finally:
            CatalogoModelos.MODELOS.pop(mid_remoto, None)
            self.ctrl._invalidar_caches_modelos()

    def test_importar_modelo_gguf_local_endpoint(self):
        from unittest.mock import patch
        from guarida_manager.downloader.models import CatalogoModelos

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            aux = tmp_path / "dflash-demo.gguf"
            aux.write_bytes(b"GGUF" + b"\x00" * 16)
            with self.assertRaises(urllib.error.HTTPError) as ctx_aux:
                self._post("/api/models/import-local", {"ruta": str(aux), "copiar": False})
            self.assertEqual(ctx_aux.exception.code, 400)
            err_aux = json.loads(ctx_aux.exception.read().decode("utf-8"))
            self.assertIn("auxiliar", err_aux["error"].lower())

            valido = tmp_path / "MiModeloManual-Q4_K_M.gguf"
            valido.write_bytes(b"GGUF" + b"\x00" * 64)
            mod_id_creado = None
            try:
                with patch(
                    "guarida_manager.web.servicios.catalogo.validar_integridad_gguf_estricta",
                    return_value=(True, "OK"),
                ):
                    code_ok, res_ok = self._post(
                        "/api/models/import-local",
                        {
                            "ruta": str(valido),
                            "nombre_legible": "Mi Modelo Manual",
                            "categoria": "coder",
                            "copiar": False,
                        },
                    )
                self.assertEqual(code_ok, 200)
                self.assertTrue(res_ok["ok"])
                mod_id_creado = res_ok["modelo"]["id"]
                self.assertEqual(res_ok["modelo"]["nombre_legible"], "Mi Modelo Manual")
                self.assertEqual(res_ok["modelo"]["categoria"], "coder")

                code_m, raw_m, _ = self._get("/api/models")
                self.assertEqual(code_m, 200)
                mods_data = json.loads(raw_m)
                encontrado = next((m for m in mods_data["modelos"] if m["id"] == mod_id_creado), None)
                self.assertIsNotNone(encontrado)
                self.assertTrue(encontrado["en_disco"])
            finally:
                if mod_id_creado:
                    CatalogoModelos.MODELOS.pop(mod_id_creado, None)
                    with self.ctrl.cache.sesion() as conn:
                        conn.execute("DELETE FROM modelos WHERE id = ?;", (mod_id_creado,))
                self.ctrl._invalidar_caches_modelos()

    def test_embeddings_auto_2_en_1_individual_y_lote(self):
        from unittest.mock import patch

        locales_fake = [
            {
                "id": "bge-m3-q4",
                "nombre_legible": "BGE-M3 Q4",
                "categoria": "embedding",
                "ruta_local": "C:/fake/bge-m3-q4.gguf",
                "tamano_gb": 0.44,
                "en_disco": True,
            }
        ]
        sweep_fake = {"ok": True, "modelo_id": "bge-m3-q4", "n_gpu_layers": 99, "ctx_size": 2048, "kv_cache_tipo": "f16", "tok_s_medido": 120.0}
        emb_fake = {"ok": True, "modelo_id": "bge-m3-q4", "precision_pct": 95.0, "score_general": 92.0, "emb_por_s": 42.0}

        with (
            patch("guarida_manager.menu_actions.obtener_modelos_locales", return_value=locales_fake),
            patch.object(self.ctrl, "ejecutar_barrido_real_modelo", return_value=sweep_fake) as mock_sweep,
            patch.object(self.ctrl, "calibrar_embedding", return_value=emb_fake) as mock_emb,
            patch.object(self.ctrl, "calibrar_precision_modelo_activo") as mock_prec,
            patch.object(self.ctrl, "calibrar_adaptativo_cam") as mock_cam,
        ):
            code, res = self._post(
                "/api/models/auto-calibrate",
                {"modelo_id": "bge-m3-q4", "perfil": "rapido", "nivel": "quick", "async": False},
            )
            self.assertEqual(code, 200)
            self.assertTrue(res["ok"])
            self.assertEqual(res["tipo"], "embedding")
            self.assertEqual(res["sweep"]["n_gpu_layers"], 99)
            self.assertEqual(res["embedding"]["precision_pct"], 95.0)
            mock_sweep.assert_called_once()
            mock_emb.assert_called_once_with(modelo_id="bge-m3-q4", nivel="quick")
            mock_prec.assert_not_called()
            mock_cam.assert_not_called()

            mock_sweep.reset_mock()
            mock_emb.reset_mock()
            code_lote, res_lote = self._post(
                "/api/embeddings/calibrate",
                {"todos": True, "async": False, "auto": True, "nivel": "standard"},
            )
            self.assertEqual(code_lote, 200)
            self.assertTrue(res_lote["ok"])
            self.assertTrue(res_lote["auto"])
            self.assertEqual(res_lote["modelos"], ["bge-m3-q4"])
            mock_sweep.assert_called_once()
            mock_emb.assert_called_once_with(modelo_id="bge-m3-q4", nivel="standard")

    def test_opencode_status_y_sync_endpoints(self):
        import os
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp_xdg:
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp_xdg}, clear=False):
                self.ctrl.modelo_activo_id = "qwen2.5-3b-chat-q4"
                code_st, raw_st, _ = self._get("/api/opencode/status")
                self.assertEqual(code_st, 200)
                st = json.loads(raw_st)
                self.assertEqual(st["modelo_guarida_activo"], "qwen2.5-3b-chat-q4")
                self.assertTrue(st["base_url"].endswith("/v1"))

                code_sync, res_sync = self._post(
                    "/api/opencode/sync",
                    {"destino": "global", "version_esquema": "v1"},
                )
                self.assertEqual(code_sync, 200)
                self.assertTrue(res_sync["ok"])
                self.assertEqual(res_sync["modelo_opencode"], "guarida/qwen2.5-3b-chat-q4")
                cfg_written = Path(res_sync["ruta_config"])
                self.assertTrue(cfg_written.is_file())
                cfg_json = json.loads(cfg_written.read_text(encoding="utf-8"))
                self.assertEqual(cfg_json["model"], "guarida/qwen2.5-3b-chat-q4")

    def test_coordinador_cpu_endpoints(self):
        code_st, raw_st, _ = self._get("/api/coordinador/status")
        self.assertEqual(code_st, 200)
        st = json.loads(raw_st)
        self.assertEqual(st["n_gpu_layers"], 0)
        self.assertEqual(st["vram_especialista_libre_pct"], 100)

        code_rt, res_rt = self._post(
            "/api/coordinador/route",
            {"consulta": "Refactoriza esta función Python con un bug"},
        )
        self.assertEqual(code_rt, 200)
        self.assertEqual(res_rt["decision"]["destino"], "especialista_coder")
        self.assertTrue(res_rt["decision"]["requiere_gpu"])

    def test_multi_agent_orchestrator_endpoints(self):
        import sys

        code_st, raw_st, _ = self._get("/api/agents/status")
        self.assertEqual(code_st, 200)
        st = json.loads(raw_st)
        self.assertIn("git_disponible", st)
        self.assertIn("coordinador", st)

        with tempfile.TemporaryDirectory() as tmp_repo:
            repo = Path(tmp_repo)
            (repo / "src").mkdir()
            (repo / "tests").mkdir()
            (repo / "src" / "mod.py").write_text("def ok():\n    return False\n", encoding="utf-8")
            (repo / "tests" / "test_mod.py").write_text(
                "import sys, unittest\nfrom pathlib import Path\n"
                "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
                "from mod import ok\n"
                "class T(unittest.TestCase):\n"
                "    def test_ok(self):\n"
                "        self.assertTrue(ok())\n",
                encoding="utf-8",
            )
            code_p, res_p = self._post(
                "/api/projects",
                {"nombre": "AgenteDemo", "ruta_directorio": str(repo)},
            )
            self.assertIn(code_p, (200, 201))
            pid = res_p["proyecto"]["id"]

            code_run, res_run = self._post(
                "/api/agents/run",
                {
                    "proyecto_id": pid,
                    "tarea": "Haz que ok() devuelva True",
                    "cambios": [{"archivo": "src/mod.py", "contenido": "def ok():\n    return True\n"}],
                    "comando_test": [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                },
            )
            self.assertEqual(code_run, 200)
            self.assertTrue(res_run["exito"])
            self.assertEqual(res_run["estado"], "APROBADO")
            # Repo principal intacto
            self.assertIn("return False", (repo / "src" / "mod.py").read_text(encoding="utf-8"))

    def test_chat_selector_documentos_y_modo_llm_puro(self):
        _, idx_html, _ = self._get("/")
        self.assertIn("btn-toggle-all-files", idx_html)
        self.assertIn("rag-mode-select", idx_html)
        _, app_js_base, _ = self._get("/app.js")
        _, chat_ui_js, _ = self._get("/js/chat_ui.js")
        app_js = app_js_base + "\n" + chat_ui_js
        self.assertIn("archivos_seleccionados", app_js)
        self.assertIn("modo_rag", app_js)

        with tempfile.TemporaryDirectory() as tmp_docs:
            carpeta = Path(tmp_docs)
            (carpeta / "doc_a.txt").write_text(
                "Reglamento alfa sobre protocolos internos de archivo.\n",
                encoding="utf-8",
            )
            (carpeta / "doc_b.txt").write_text(
                "Manual beta sobre procedimientos de calibracion termica.\n",
                encoding="utf-8",
            )
            code_p, res_p = self._post(
                "/api/projects",
                {"nombre": "SelectorDocs", "ruta_directorio": str(carpeta)},
            )
            self.assertIn(code_p, (200, 201))
            pid = res_p["proyecto"]["id"]

            prep_sin_docs = self.ctrl._preparar_turno_chat(
                mensaje="Explica que es la fotosintesis",
                proyecto_id=pid,
                archivos_seleccionados=[],
            )
            sys_sin_docs = prep_sin_docs["mensajes_envio"][0]["content"]
            self.assertNotIn("DIRECTIVAS ESTRICTAS", sys_sin_docs)
            self.assertNotIn("DIRECTIVAS DE USO COMPLEMENTARIO", sys_sin_docs)
            self.assertNotIn("[Contexto del Repositorio/Documentación]", prep_sin_docs["prompt_usuario_final"])
            self.assertEqual(prep_sin_docs["fuentes_turno"], [])

            prep_solo_b = self.ctrl._preparar_turno_chat(
                mensaje="calibracion termica",
                proyecto_id=pid,
                archivos_seleccionados=["doc_b.txt"],
                modo_rag="exclusivo",
            )
            sys_solo_b = prep_solo_b["mensajes_envio"][0]["content"]
            self.assertIn("DIRECTIVAS ESTRICTAS", sys_solo_b)
            self.assertIn("referencia completa", sys_solo_b)
            self.assertTrue(prep_solo_b["fuentes_turno"])
            self.assertTrue(
                all(f.get("archivo") == "doc_b.txt" for f in prep_solo_b["fuentes_turno"])
            )

            prep_comp = self.ctrl._preparar_turno_chat(
                mensaje="calibracion termica",
                proyecto_id=pid,
                archivos_seleccionados=["doc_b.txt"],
                modo_rag="complementario",
            )
            sys_comp = prep_comp["mensajes_envio"][0]["content"]
            self.assertNotIn("DIRECTIVAS ESTRICTAS", sys_comp)
            self.assertIn("MODO COMPLEMENTARIO / ORIENTATIVO", sys_comp)
            self.assertIn("NO te limites exclusivamente", sys_comp)
            self.assertIn("referencia completa", sys_comp)
            self.assertTrue(prep_comp["fuentes_turno"])
            self.assertTrue(
                all(f.get("archivo") == "doc_b.txt" for f in prep_comp["fuentes_turno"])
            )

            prep_gen = self.ctrl._preparar_turno_chat(
                mensaje="calibracion termica",
                proyecto_id=pid,
                archivos_seleccionados=["doc_b.txt"],
                modo_rag="general",
            )
            sys_gen = prep_gen["mensajes_envio"][0]["content"]
            self.assertNotIn("DIRECTIVAS ESTRICTAS", sys_gen)
            self.assertNotIn("MODO COMPLEMENTARIO / ORIENTATIVO", sys_gen)
            self.assertEqual(prep_gen["fuentes_turno"], [])

    def test_cuaderno_rag_guardar_cargar_anadir_eliminar_ficheros_y_chats(self):
        _, html, _ = self._get("/")
        self.assertIn("btn-save-rag", html)
        self.assertIn("btn-toggle-load-rag", html)
        _, js_base, _ = self._get("/app.js")
        _, js_proy, _ = self._get("/js/proyectos_ui.js")
        _, js_cuad, _ = self._get("/js/cuadernos_ui.js")
        js = js_base + "\n" + js_proy + "\n" + js_cuad
        self.assertIn("startEmptyNotebook", js)
        self.assertIn("data-delete-file", js)
        self.assertIn("data-delete-session", js)

        with tempfile.TemporaryDirectory() as tmp_src:
            src_dir = Path(tmp_src)
            f1 = src_dir / "uno.txt"
            f2 = src_dir / "dos.txt"
            f1.write_text("Contenido del documento uno sobre energia solar.", encoding="utf-8")
            f2.write_text("Contenido del documento dos sobre energia eolica.", encoding="utf-8")

            # 1. Crear cuaderno desde archivo f1
            code_c, res_c = self._post(
                "/api/projects/from-files",
                {"nombre": "MiCuaderno", "archivos": [str(f1)]},
            )
            self.assertEqual(code_c, 201)
            pid = res_c["proyecto"]["id"]

            # 2. Añadir f2 al cuaderno existente
            code_add, res_add = self._post(
                "/api/projects/files/add",
                {"proyecto_id": pid, "archivos": [str(f2)]},
            )
            self.assertEqual(code_add, 200)
            self.assertEqual(res_add["archivos_anadidos"], 1)

            _, raw_files, _ = self._get(f"/api/projects/files?proyecto_id={pid}")
            nombres = [d["ruta_relativa"] for d in json.loads(raw_files)["documentos"]]
            self.assertEqual(sorted(nombres), ["dos.txt", "uno.txt"])

            # 3. Guardar RAG con su indexación
            code_save, res_save = self._post("/api/rags/save", {"proyecto_id": pid})
            self.assertEqual(code_save, 200)
            self.assertTrue(res_save["ok"])
            archivo_rag = res_save["archivo"]

            _, raw_saved, _ = self._get("/api/rags/saved")
            rags = json.loads(raw_saved)["rags"]
            self.assertTrue(any(r["archivo"] == archivo_rag for r in rags))

            # 4. Eliminar archivo uno.txt del RAG
            req_del_f = urllib.request.Request(
                f"{self.base_url}/api/projects/files",
                data=json.dumps({"proyecto_id": pid, "ruta_relativa": "uno.txt"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="DELETE",
            )
            with self._opener.open(req_del_f, timeout=5) as resp_df:
                self.assertEqual(resp_df.status, 200)
            _, raw_files2, _ = self._get(f"/api/projects/files?proyecto_id={pid}")
            nombres2 = [d["ruta_relativa"] for d in json.loads(raw_files2)["documentos"]]
            self.assertEqual(nombres2, ["dos.txt"])

            # 5. Cargar RAG guardado y verificar que restaura ambos documentos
            code_load, res_load = self._post("/api/rags/load", {"archivo": archivo_rag})
            self.assertEqual(code_load, 200)
            self.assertEqual(res_load["documentos_count"], 2)
            _, raw_files3, _ = self._get(f"/api/projects/files?proyecto_id={pid}")
            nombres3 = [d["ruta_relativa"] for d in json.loads(raw_files3)["documentos"]]
            self.assertEqual(sorted(nombres3), ["dos.txt", "uno.txt"])

            # 6. Crear y eliminar sesión del historial
            code_s, res_s = self._post("/api/sessions", {"titulo": "Chat temporal"})
            self.assertEqual(code_s, 201)
            sid = res_s["sesion"]["id"]
            req_del_s = urllib.request.Request(
                f"{self.base_url}/api/sessions",
                data=json.dumps({"sesion_id": sid}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="DELETE",
            )
            with self._opener.open(req_del_s, timeout=5) as resp_ds:
                self.assertEqual(resp_ds.status, 200)
                self.assertTrue(json.loads(resp_ds.read().decode("utf-8"))["eliminado"])

    def test_reporte_fallos_y_sugerencias_con_captura(self):
        import base64
        from unittest.mock import patch

        _, html, _ = self._get("/")
        self.assertIn("btn-open-feedback", html)
        self.assertIn("feedback-modal", html)

        # PNG 1x1 minimo valido
        png_1x1 = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00\x00\x04\x00\x01"
            b"\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        data_url = "data:image/png;base64," + base64.b64encode(png_1x1).decode("ascii")

        with tempfile.TemporaryDirectory() as tmp_rep:
            with patch("guarida_manager.reporte_fallos.DIRECTORIO_REPORTES", Path(tmp_rep)):
                code_p, res_p = self._post(
                    "/api/feedback",
                    {
                        "tipo": "fallo",
                        "titulo": "Error visual en tabla",
                        "descripcion": "Se solapa el texto al cambiar tema.",
                        "pasos_reproducir": "1. Abrir chat 2. Cambiar a oscura",
                        "capturas": [{"nombre": "error_tabla.png", "data_url": data_url}],
                        "incluir_contexto_tecnico": True,
                    },
                )
                self.assertEqual(code_p, 201)
                rep = res_p["reporte"]
                self.assertEqual(rep["tipo"], "fallo")
                self.assertEqual(len(rep["capturas"]), 1)
                self.assertTrue(Path(rep["capturas"][0]["ruta"]).is_file())
                self.assertIn("github.com/Ydalgo/GuarIdA/issues/new", rep["url_github_issue"])

                code_g, raw_g, _ = self._get("/api/feedback")
                self.assertEqual(code_g, 200)
                reps = json.loads(raw_g)["reportes"]
                self.assertEqual(len(reps), 1)
                self.assertEqual(reps[0]["capturas_count"], 1)

    def test_modo_bunker_optativo_cerrado_por_defecto_y_toggle(self):
        import os
        import urllib.error
        from unittest.mock import patch

        with patch.dict(os.environ, {}, clear=False):
            # 1. Por defecto el bunker esta cerrado (100% offline)
            code_b, raw_b, _ = self._get("/api/bunker/mode")
            self.assertEqual(code_b, 200)
            b_info = json.loads(raw_b)
            self.assertTrue(b_info["cerrado"])
            self.assertFalse(b_info["abierto"])
            self.assertEqual(b_info["modo"], "cerrado")

            # 2. En /api/status y en la UI HTML aparecen los controles del bunker
            _, raw_st, _ = self._get("/api/status")
            st = json.loads(raw_st)
            self.assertTrue(st["bunker"]["cerrado"])
            _, html, _ = self._get("/")
            self.assertIn("btn-bunker-toggle-top", html)
            self.assertIn("btn-bunker-toggle-phase7", html)

            # 3. Con el bunker cerrado se bloquean salidas de red (tunel remoto y actualizaciones)
            with self.assertRaises(urllib.error.HTTPError) as ctx_tun:
                self._post("/api/tunnel/start", {})
            self.assertEqual(ctx_tun.exception.code, 400)

            with self.assertRaises(urllib.error.HTTPError) as ctx_upd:
                self._post("/api/updates/apply", {})
            self.assertEqual(ctx_upd.exception.code, 400)

            # 4. Abrir el bunker a peticion (modo desarrollo)
            code_open, res_open = self._post("/api/bunker/mode", {"cerrado": False})
            self.assertEqual(code_open, 200)
            self.assertFalse(res_open["cerrado"])
            self.assertTrue(res_open["abierto"])
            self.assertEqual(res_open["modo"], "abierto")
            self.assertEqual(os.environ.get("GUARIDA_MODO_OFFLINE"), "0")
            self.assertEqual(self.cache.obtener_preferencia("modo_bunker"), "abierto")

            # 5. Volver a cerrar el bunker facilmente (y si hubiera un tunel activo, se detiene)
            proc_fake = MagicMock()
            proc_fake.poll.return_value = None
            proc_fake.pid = 88888
            with self.ctrl.gestor_tunel._lock:
                self.ctrl.gestor_tunel._proceso = proc_fake
                self.ctrl.gestor_tunel._url_publica = "https://dev-open.trycloudflare.com"
                self.ctrl.gestor_tunel._token_acceso = "tok_dev"
                self.ctrl.gestor_tunel._puerto_local = self.ctrl.puerto_web_activo

            code_close, res_close = self._post("/api/bunker/mode", {"cerrado": True})
            self.assertEqual(code_close, 200)
            self.assertTrue(res_close["cerrado"])
            self.assertEqual(res_close["modo"], "cerrado")
            self.assertEqual(os.environ.get("GUARIDA_MODO_OFFLINE"), "1")
            self.assertFalse(self.ctrl.gestor_tunel.estado()["activo"])

    def test_consulta_internet_requiere_bunker_abierto_y_autorizacion(self):
        import urllib.error
        from unittest.mock import patch

        _, html, _ = self._get("/")
        self.assertIn("composer-disclaimer", html)
        self.assertIn("No se podrá consultar a internet mientras el búnker esté activo.", html)
        self.assertIn("chk-web-search", html)
        self.assertIn("btn-stop-chat", html)
        self.assertIn("chat-queue-bar", html)

        # 1. Con bunker cerrado (por defecto), se bloquea /api/web/search y /api/chat con autorizar_internet
        with self.assertRaises(urllib.error.HTTPError) as ctx1:
            self._post("/api/web/search", {"consulta": "precio bitcoin hoy", "autorizado": True})
        self.assertEqual(ctx1.exception.code, 400)

        with self.assertRaises(urllib.error.HTTPError) as ctx2:
            self._post("/api/chat", {"mensaje": "noticias hoy", "autorizar_internet": True})
        self.assertEqual(ctx2.exception.code, 400)

        # 2. Con bunker abierto pero sin autorizacion del usuario, tambien se bloquea
        self._post("/api/bunker/mode", {"cerrado": False})
        with self.assertRaises(urllib.error.HTTPError) as ctx3:
            self._post("/api/web/search", {"consulta": "noticias hoy", "autorizado": False})
        self.assertEqual(ctx3.exception.code, 400)

        # 3. Con bunker abierto Y autorizacion:
        # 3a) Fuente NO verificada sin confirmacion -> pide confirmacion con aviso de riesgos
        html_no_verif = (
            '<a href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fblog-dudoso.example%2Fnoticia" class="result-link">Rumor</a>'
            '<td class="result-snippet">Texto sin verificar.</td>'
        )
        with patch("guarida_manager.busqueda_web.urllib.request.urlopen") as mock_open:
            mock_resp = MagicMock()
            mock_resp.headers = {"Content-Type": "text/html; charset=utf-8"}
            mock_resp.read.return_value = html_no_verif.encode("utf-8")
            mock_resp.__enter__.return_value = mock_resp
            mock_resp.__exit__.return_value = False
            mock_open.return_value = mock_resp

            code_warn, res_warn = self._post(
                "/api/chat",
                {"mensaje": "busca en internet rumor de hoy", "autorizar_internet": False},
            )
            self.assertEqual(code_warn, 200)
            self.assertTrue(res_warn["requiere_confirmacion_web_insegura"])
            self.assertIn("blog-dudoso.example", res_warn["dominios_no_verificados"])
            self.assertGreaterEqual(len(res_warn["riesgos_web"]), 1)

            # 3b) Si el usuario autoriza explicitamente fuentes no verificadas -> procede con advertencia
            code_unv, res_unv = self._post(
                "/api/chat",
                {
                    "mensaje": "busca en internet rumor de hoy",
                    "autorizar_internet": True,
                    "permitir_fuentes_no_verificadas": True,
                },
            )
            self.assertEqual(code_unv, 200)
            self.assertFalse(res_unv.get("requiere_confirmacion_web_insegura", False))

        # 3c) Fuente verificada (laliga.com) -> consulta directa sin pedir confirmacion insegura
        html_ddg = (
            '<a href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.laliga.com%2Fclasificacion" class="result-link">Clasificacion LaLiga</a>'
            '<td class="result-snippet">Tabla actualizada oficial de Primera Division.</td>'
        )
        with patch("guarida_manager.busqueda_web.urllib.request.urlopen") as mock_open:
            mock_resp = MagicMock()
            mock_resp.headers = {"Content-Type": "text/html; charset=utf-8"}
            mock_resp.read.return_value = html_ddg.encode("utf-8")
            mock_resp.__enter__.return_value = mock_resp
            mock_resp.__exit__.return_value = False
            mock_open.return_value = mock_resp

            code_ok, res_chat = self._post(
                "/api/chat",
                {"mensaje": "busca en internet la clasificacion de futbol de la liga española", "autorizar_internet": False},
            )
            self.assertEqual(code_ok, 200)
            self.assertTrue(
                any(f.get("tipo") == "web_internet" and f.get("confiable") for f in (res_chat.get("fuentes") or []))
            )
            args_llamada = self.mock_cli.completar_chat.call_args.kwargs["mensajes"]
            self.assertIn("Clasificacion LaLiga", args_llamada[-1]["content"])

        self._post("/api/bunker/mode", {"cerrado": True})

    def test_rutas_personalizadas_get_y_post(self):
        import os
        from unittest.mock import patch

        _, html, _ = self._get("/")
        self.assertIn("path-datos-dir", html)
        self.assertIn("path-modelos-dir", html)
        self.assertIn("path-binarios-dir", html)

        with tempfile.TemporaryDirectory() as tmp_rutas:
            datos_custom = Path(tmp_rutas) / "mis_datos"
            modelos_custom = Path(tmp_rutas) / "mis_modelos"
            bin_custom = Path(tmp_rutas) / "mis_binarios"
            with patch.dict(os.environ, {"GUARIDA_HOME": str(datos_custom)}, clear=False):
                code_g, raw_g, _ = self._get("/api/paths")
                self.assertEqual(code_g, 200)
                info_g = json.loads(raw_g)
                self.assertIn("datos_dir", info_g)

                code_p, res_p = self._post(
                    "/api/paths",
                    {
                        "datos_dir": str(datos_custom),
                        "modelos_dir": str(modelos_custom),
                        "binarios_dir": str(bin_custom),
                    },
                )
                self.assertEqual(code_p, 200)
                self.assertEqual(Path(res_p["modelos_dir"]), modelos_custom.resolve())
                self.assertEqual(Path(res_p["binarios_dir"]), bin_custom.resolve())
                self.assertTrue((datos_custom / "rutas.json").is_file())

                code_r, res_r = self._post("/api/paths", {"restaurar_defecto": True})
                self.assertEqual(code_r, 200)
                self.assertFalse((datos_custom / "rutas.json").exists())

    def test_iniciar_motor_timeout_modelo_grande_y_codigo_timeout(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        from guarida_manager.engine.server import LlamaServerConfig

        with tempfile.TemporaryDirectory() as tmp_dir:
            ruta_mod = Path(tmp_dir) / "Codestral-22B-v0.1-Q4_K_M.gguf"
            ruta_mod.write_bytes(b"GGUF" + b"\x00" * 1024)
            ruta_bin = Path(tmp_dir) / "llama-server.exe"
            ruta_bin.write_bytes(b"MZ")

            cfg_cpu = LlamaServerConfig(
                modelo_path=ruta_mod,
                binario_path=ruta_bin,
                n_gpu_layers=0,
                ctx_size=2048,
                batch_size=256,
                threads=4,
            )
            proc_vivo = SimpleNamespace(poll=lambda: None)
            stat_13gb = SimpleNamespace(st_size=int(13.3 * (1024**3)), st_mode=0o100644)
            orig_stat = Path.stat

            def fake_stat(self_path, *args, **kwargs):
                if self_path == ruta_mod:
                    return stat_13gb
                return orig_stat(self_path, *args, **kwargs)

            with (
                patch("guarida_manager.web.servicios.motor_web.menu_actions.obtener_modelos_locales", return_value=[{"id": "codestral-22b-q4", "ruta_local": str(ruta_mod)}]),
                patch("guarida_manager.web.servicios.motor_web.menu_actions.afinar_modelo_automatico"),
                patch("guarida_manager.web.servicios.motor_web.GestorHerramientasBunker.resolver_ruta_ejecutable", return_value=ruta_bin),
                patch("guarida_manager.web.servicios.motor_web.LlamaServerConfig.desde_afinamiento", return_value=cfg_cpu),
                patch("guarida_manager.web.servicios.motor_web.puerto_esta_disponible", return_value=True),
                patch.object(Path, "stat", autospec=True, side_effect=fake_stat),
                patch.object(self.ctrl.gestor_server, "esta_activo", return_value=False),
                patch.object(self.ctrl.gestor_server, "iniciar_servidor"),
                patch.object(self.ctrl.gestor_server, "detener_servidor", return_value=True) as mock_detener,
                patch.object(self.ctrl.gestor_server, "proceso", proc_vivo),
                patch("guarida_manager.web.servicios.motor_web._esperar_servidor_chat", return_value=False) as mock_esperar,
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    self.ctrl.iniciar_motor("codestral-22b-q4")

            self.assertIn("(código Timeout)", str(ctx.exception))
            self.assertNotIn("(código None)", str(ctx.exception))
            self.assertGreaterEqual(mock_esperar.call_args.kwargs.get("intentos", 0), 260)
            mock_detener.assert_called()


if __name__ == "__main__":
    unittest.main()
