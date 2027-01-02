# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias de telemetria real, opt-in 1ms, update llama-server, migracion v0/v1 y API web v2."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from guarida_manager import os_optimizer, telemetry
from guarida_manager.engine.client import ClienteLlamaOffline, ErrorInferenciaOffline
from guarida_manager.evaluacion_v2 import cam_v2
from guarida_manager.evaluacion_v2.migracion_v2 import ejecutar_migracion_segura_v1_a_v2
from guarida_manager.evaluacion_v2.motor_escalera import EjecutorEscaleraV2
from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2
from guarida_manager.evaluacion_v2.tecnicas import codigo_y_abstencion, conocimiento
from guarida_manager.tuning.adaptador_dinamico import (
    evaluar_necesidad_rebarrido_tras_update,
)
from guarida_manager.web.routes import models as routes_models
from guarida_manager.web.servicios import calibracion, calibracion_v2


class _FakeCliente:
    def __init__(self) -> None:
        self._ok = True

    def esta_disponible(self) -> bool:
        return self._ok

    def completar_chat(self, mensajes, temperatura=0.0, max_tokens=256, timeout=60.0):
        # Devuelve texto determinista segun el prompt (suficiente para validar pipeline end-to-end)
        txt = " ".join(str(m.get("content") or "") for m in mensajes)
        if "region_nube" in txt:
            return {"choices": [{"message": {"content": '{"nodo":"x","puerto":1,"region_nube":"NO_CONSTA"}'}}], "timings": {"predicted_per_second": 42.5, "prompt_ms": 18.0}}
        return {"choices": [{"message": {"content": "NO_CONSTA"}}], "timings": {"predicted_per_second": 38.0, "prompt_ms": 12.0}}

    @staticmethod
    def extraer_timings(resp):
        return resp.get("timings", {})

    def calcular_embedding(self, texto: str) -> list[float]:
        # Vector determinista basado en palabras clave para probar pipeline real de embeddings v2
        low = texto.lower()
        return [
            1.0 if "dni" in low or "ocultan" in low or "personales" in low else 0.05,
            1.0 if "aes-256" in low or "cifrado obligatorio" in low else 0.05,
            1.0 if "sin cifrado" in low else 0.05,
            1.0 if "produccion" in low or "producción" in low else 0.05,
            1.0 if "parametrizada" in low or "email = ?" in low else 0.05,
            1.0 if "os.replace" in low or "atómica" in low else 0.05,
            1.0 if "thermal" in low or "térmico" in low else 0.05,
            1.0 if "codigo maestro" in low or "código maestro" in low else 0.05,
        ]


class _FakeControlador:
    def __init__(self) -> None:
        self.modelo_activo_id = "modelo-demo-q4"
        self.cliente = _FakeCliente()
        self._lock_ejecucion_calibracion = threading.Lock()
        self._calibracion_cancel_event = threading.Event()
        self.progreso_calls: list[dict] = []

    def _obtener_hw(self):
        return SimpleNamespace(hash_hardware="hw_test_v2_abc123")

    def iniciar_motor(self, modelo_id: str) -> dict:
        self.modelo_activo_id = modelo_id
        return {"ok": True}

    def _actualizar_progreso_calibracion(self, modelo_id, nombre, estado, paso, total_pasos, paso_texto, error=None, **_kw):
        self.progreso_calls.append(
            {"modelo_id": modelo_id, "estado": estado, "paso": paso, "total_pasos": total_pasos, "paso_texto": paso_texto, "error": error}
        )

    def _consola(self, _msg, _cat="INFO"):
        return None

    def _traducir_error_modelo(self, exc: Exception) -> str:
        return str(exc)


class _FakeHandler:
    def __init__(self, ctrl) -> None:
        self.controlador = ctrl
        self.status = None
        self.payload = None

    def _enviar_json(self, status, payload) -> None:
        self.status = status
        self.payload = payload


class TestV2WebYTelemetria(unittest.TestCase):
    def test_temporizador_1ms_opt_in_por_defecto(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GUARIDA_TIMER_1MS", None)
            os_optimizer.desactivar_temporizador_1ms()
            self.assertFalse(os_optimizer.activar_temporizador_1ms())
            # Desactivar sin haber activado no debe lanzar excepcion
            os_optimizer.desactivar_temporizador_1ms()

    def test_vram_usada_real_nunca_es_ram_por_0_4(self) -> None:
        mon = telemetry.MonitorTelemetriaHardware
        with (
            mock.patch.object(telemetry.subprocess, "run", side_effect=FileNotFoundError("no nvidia-smi")),
            mock.patch.object(telemetry.psutil, "process_iter", return_value=[]),
        ):
            vram_vacia = mon.obtener_vram_usada_real_gb()
            self.assertEqual(vram_vacia, 0.0)

        fake_proc = SimpleNamespace(
            info={"name": "llama-server.exe", "memory_info": SimpleNamespace(rss=2 * (1024**3))}
        )
        with (
            mock.patch.object(telemetry.subprocess, "run", side_effect=FileNotFoundError("no nvidia-smi")),
            mock.patch.object(telemetry.psutil, "process_iter", return_value=[fake_proc]),
        ):
            vram_real = mon.obtener_vram_usada_real_gb()
            self.assertAlmostEqual(vram_real, 2.0, places=2)

    def test_proteccion_termica_desactiva_1ms_y_aplica_ecoqos_a_motores(self) -> None:
        mon = telemetry.MonitorTelemetriaHardware
        temps = iter([89.0, 68.0])
        eco_calls: list[tuple[int | None, bool]] = []
        fake_proc = SimpleNamespace(info={"pid": 43210, "name": "llama-server.exe"})

        def _fake_eco(pid=None, activar: bool = True):
            eco_calls.append((pid, bool(activar)))
            return True

        with (
            mock.patch.object(mon, "obtener_temperatura_actual", side_effect=lambda **_kw: next(temps, 68.0)),
            mock.patch.object(telemetry.psutil, "process_iter", return_value=[fake_proc]),
            mock.patch("guarida_manager.os_optimizer.desactivar_temporizador_1ms") as mock_des1ms,
            mock.patch("guarida_manager.os_optimizer.establecer_ecoqos_proceso", side_effect=_fake_eco),
            mock.patch("guarida_manager.os_optimizer.activar_plan_enfriamiento_temporal", return_value=True),
            mock.patch("guarida_manager.os_optimizer.restaurar_plan_energia", return_value=True),
            mock.patch.object(telemetry.time, "sleep", return_value=None),
        ):
            pausado = mon.comprobar_y_aplicar_proteccion_termica(umbral_critico_c=84.0, umbral_recuperacion_c=74.0)

        self.assertTrue(pausado)
        self.assertTrue(mock_des1ms.called)
        self.assertIn((43210, True), eco_calls)
        self.assertIn((43210, False), eco_calls)

    def test_rebarrido_tras_update_llama_server(self) -> None:
        help_base = (
            "  -fa, --flash-attn [on|off|auto]   flash attention\n"
            "  -ctk, --cache-type-k TYPE         KV cache K type\n"
            "  -ctv, --cache-type-v TYPE         KV cache V type\n"
            "  -np, --parallel N                 number of slots\n"
        )
        perfil = {
            "sha256_binario": "aaa111",
            "version_motor": "1.2.0-dev",
            "flags_soportados_json": json.dumps(
                ["-fa", "--flash-attn", "-ctk", "--cache-type-k", "-ctv", "--cache-type-v", "-np", "--parallel"]
            ),
        }
        same = evaluar_necesidad_rebarrido_tras_update(
            perfil, sha256_nuevo="aaa111", version_nueva="1.2.0-dev", help_server_nuevo=help_base
        )
        self.assertFalse(same["requiere_rebarrido_global"])
        self.assertFalse(same["requiere_rebarrido_modelos"])

        minor_same_flags = evaluar_necesidad_rebarrido_tras_update(
            perfil, sha256_nuevo="bbb222", version_nueva="1.2.1-dev", help_server_nuevo=help_base
        )
        self.assertFalse(minor_same_flags["requiere_rebarrido_global"])
        self.assertFalse(minor_same_flags["requiere_rebarrido_modelos"])

        new_flag = evaluar_necesidad_rebarrido_tras_update(
            perfil,
            sha256_nuevo="ccc333",
            version_nueva="1.2.2-dev",
            help_server_nuevo=help_base + "  --moe-cache-fit                   auto fit MoE cache\n",
        )
        self.assertTrue(new_flag["requiere_rebarrido_global"])
        self.assertTrue(new_flag["requiere_rebarrido_modelos"])
        self.assertIn("--moe-cache-fit", new_flag["flags_anadidos"])

    def test_migracion_desde_v0_y_v1_sin_contaminar_v2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            datos_v0 = Path(tmp) / "datos_v0"
            datos_v0.mkdir()
            # Simula instalacion muy antigua v0.x: solo tabla modelos en config.db, sin metricas_especialidades.db
            cfg_v0 = datos_v0 / "config.db"
            with closing(sqlite3.connect(str(cfg_v0))) as conn:
                conn.execute("CREATE TABLE modelos (id TEXT PRIMARY KEY)")
                conn.execute("INSERT INTO modelos VALUES ('qwen-old')")
                conn.commit()

            r0 = ejecutar_migracion_segura_v1_a_v2(datos_v0, inspeccionar_binario=False)
            self.assertFalse(r0["ya_migrado"])
            self.assertEqual(r0["version_origen_detectada"], "v0_legacy")
            self.assertEqual(r0["migrado_desde_v1"], 1)
            self.assertTrue(Path(r0["ruta_backup_config_v1"]).is_file())
            self.assertTrue(Path(r0["ruta_manifiesto"]).is_file())
            # Idempotencia
            r0_bis = ejecutar_migracion_segura_v1_a_v2(datos_v0, inspeccionar_binario=False)
            self.assertTrue(r0_bis["ya_migrado"])
            self.assertEqual(
                AlmacenEvaluacionV2(datos_v0 / "evaluacion_v2.db").obtener_resumen_conteos()["especialidades_registros"],
                0,
            )

    def test_api_v2_status_run_y_results_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            datos_dir = Path(tmp) / "datos"
            datos_dir.mkdir()
            ctrl = _FakeControlador()
            handler = _FakeHandler(ctrl)

            with (
                mock.patch.object(calibracion_v2, "_directorio_datos_activo", return_value=datos_dir),
                mock.patch.object(telemetry.MonitorTelemetriaHardware, "comprobar_y_aplicar_proteccion_termica", return_value=False),
            ):
                # 1. GET /api/v2/status
                self.assertTrue(routes_models.manejar_get(handler, "/api/v2/status", {}))
                self.assertEqual(handler.status, HTTPStatus.OK)
                self.assertTrue(handler.payload["ok"])
                self.assertEqual(len(handler.payload["catalogo_v2"]["tecnicas"]), 16)
                self.assertEqual(len(handler.payload["catalogo_v2"]["creativas"]), 10)
                self.assertEqual(len(handler.payload["catalogo_v2"]["multimodales"]), 9)

                # 2. Rechazo a modelo no-LLM
                self.assertTrue(
                    routes_models.manejar_post(
                        handler,
                        "/api/v2/run-specialties",
                        {"modelo_id": "parakeet-tdt-0.6b-v3.q8_0", "especialidades": ["internet"], "async": False},
                    )
                )
                self.assertEqual(handler.status, HTTPStatus.BAD_REQUEST)

                # 3. Ejecucion sincrona de 1 especialidad v2 + CAM v2 + Embeddings v2
                self.assertTrue(
                    routes_models.manejar_post(
                        handler,
                        "/api/v2/run-specialties",
                        {"modelo_id": "modelo-demo-q4", "especialidades": ["abstencion_incertidumbre"], "async": False},
                    )
                )
                self.assertEqual(handler.status, HTTPStatus.OK)
                self.assertTrue(handler.payload["ok"])

                self.assertTrue(
                    routes_models.manejar_post(
                        handler,
                        "/api/v2/run-cam",
                        {"modelo_id": "modelo-demo-q4", "async": False},
                    )
                )
                self.assertEqual(handler.status, HTTPStatus.OK)
                self.assertTrue(handler.payload["ok"])

                self.assertTrue(
                    routes_models.manejar_post(
                        handler,
                        "/api/v2/run-embedding",
                        {"modelo_id": "bge-m3-q8_0", "async": False},
                    )
                )
                self.assertEqual(handler.status, HTTPStatus.OK)
                self.assertTrue(handler.payload["ok"])

                # 4. GET /api/v2/results refleja todo limpio
                self.assertTrue(routes_models.manejar_get(handler, "/api/v2/results", {}))
                self.assertEqual(handler.status, HTTPStatus.OK)
                pm = handler.payload["por_modelo"]
                self.assertIn("modelo-demo-q4", pm)
                self.assertIn("abstencion_incertidumbre", pm["modelo-demo-q4"]["especialidades"])
                self.assertIsNotNone(pm["modelo-demo-q4"]["cam"])
                self.assertIn("bge-m3-q8_0", pm)
                self.assertIsNotNone(pm["bge-m3-q8_0"]["embedding"])

    def test_cola_fifo_serializa_auto_v2_y_tolera_fallo_barrido_hw(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            datos_dir = Path(tmp) / "datos"
            datos_dir.mkdir()
            ctrl = _FakeControlador()
            ctrl._lock_calibracion = threading.Lock()
            ctrl._calibracion_trabajos = {}
            orden_ejecucion: list[str] = []
            activos_lock = threading.Lock()
            activos = {"n": 0, "max": 0}
            terminados = threading.Event()
            cam_ok_modelos: list[str] = []

            def _fake_barrido(modelo_id: str, perfil: str = "rapido", en_segundo_plano: bool = False):
                del perfil, en_segundo_plano
                with activos_lock:
                    activos["n"] += 1
                    activos["max"] = max(activos["max"], activos["n"])
                    orden_ejecucion.append(modelo_id)
                time.sleep(0.03)
                with activos_lock:
                    activos["n"] -= 1
                if modelo_id == "m1-falla-hw":
                    raise RuntimeError("Fallo simulado de Vulkan en barrido HW")
                return {"ok": True, "modelo_id": modelo_id}

            ctrl.ejecutar_barrido_real_modelo = _fake_barrido

            def _fake_cam(c, target_id, **_kw):
                del c
                with activos_lock:
                    activos["n"] += 1
                    activos["max"] = max(activos["max"], activos["n"])
                time.sleep(0.02)
                with activos_lock:
                    activos["n"] -= 1
                cam_ok_modelos.append(target_id)
                return {"ok": True, "cam": {"temperatura_precision": 0.0, "temperatura_creativa": 0.7}}

            def _fake_esp(c, target_id, grupo="tecnicas", **_kw):
                del c
                if target_id == "m3-ok" and grupo == "creativas":
                    terminados.set()
                return {"ok": True, "resultados": {}}

            with (
                mock.patch.object(calibracion_v2, "ejecutar_cam_v2_ctrl", side_effect=_fake_cam),
                mock.patch.object(calibracion_v2, "ejecutar_especialidades_v2_ctrl", side_effect=_fake_esp),
            ):
                for mid in ("m1-falla-hw", "m2-ok", "m3-ok"):
                    calibracion_v2.ejecutar_auto_v2_ctrl(
                        ctrl,
                        mid,
                        incluir_barrido_hw=True,
                        en_segundo_plano=True,
                        directorio_datos=datos_dir,
                    )
                self.assertTrue(terminados.wait(timeout=5.0), "La cola FIFO no completó los 3 modelos a tiempo")
                ctrl._cola_calibracion.join()

            self.assertEqual(activos["max"], 1, "Nunca deben ejecutarse dos modelos simultáneamente")
            self.assertEqual(orden_ejecucion, ["m1-falla-hw", "m2-ok", "m3-ok"])
            self.assertEqual(cam_ok_modelos, ["m1-falla-hw", "m2-ok", "m3-ok"])

    def test_thinking_off_y_limpieza_think_en_client_y_v2(self) -> None:
        cli = ClienteLlamaOffline(host="127.0.0.1", port=8083)
        capturado: dict = {}

        def _fake_req(endpoint, metodo="GET", datos=None, timeout=None):
            capturado["endpoint"] = endpoint
            capturado["metodo"] = metodo
            capturado["datos"] = datos
            capturado["timeout"] = timeout
            return {"choices": [{"message": {"content": '<think>analisis</think>{"ok": true}'}}]}

        with mock.patch.object(cli, "_solicitud_http", side_effect=_fake_req):
            resp = cli.completar_chat(
                mensajes=[{"role": "user", "content": "hola"}],
                temperatura=0.0,
                max_tokens=64,
                enable_thinking=False,
            )
        self.assertEqual(capturado["datos"].get("chat_template_kwargs"), {"enable_thinking": False})
        self.assertEqual(calibracion_v2._extraer_texto_respuesta(resp), '{"ok": true}')

        data, puro = cam_v2._extraer_json_estricto('<think>pensando...</think>\n{"resultado": 10, "par": true}')
        self.assertTrue(puro)
        self.assertEqual(data, {"resultado": 10, "par": True})

        ctrl = _FakeControlador()
        llamadas_think: list = []

        def _chat_con_think(mensajes, temperatura=0.0, max_tokens=256, timeout=60.0, enable_thinking=None):
            del mensajes, temperatura, max_tokens, timeout
            llamadas_think.append(enable_thinking)
            return {"choices": [{"message": {"content": "<think>x</think>OK"}}], "timings": {"predicted_per_second": 25.0}}

        ctrl.cliente.completar_chat = _chat_con_think
        out = calibracion_v2._invocar_chat_v2(ctrl, [{"role": "user", "content": "hi"}], 64, 0.0, {})
        self.assertEqual(llamadas_think, [False])
        self.assertEqual(out["contenido"], "OK")

    def test_error_inferencia_offline_y_codigo_no_abortan_evaluacion_v2(self) -> None:
        # 1. Contexto excedido en L3+ conserva L1-L2 y corta limpiamente sin lanzar excepcion
        llamadas_nivel = {"n": 0}

        def _invocar_ctx(msgs, max_tokens, temp, activos):
            del msgs, max_tokens, temp, activos
            llamadas_nivel["n"] += 1
            if llamadas_nivel["n"] >= 5:
                raise ErrorInferenciaOffline(
                    'Error HTTP 400 en /v1/chat/completions: {"error":{"type":"exceed_context_size_error"}}'
                )
            return {"contenido": "NO_CONSTA", "tok_s": 20.0, "ttft_ms": 15.0}

        ejecutor = EjecutorEscaleraV2()
        res_ctx = ejecutor.ejecutar_especialidad(
            modelo_id="modelo-ctx-2048",
            sha256_modelo="sha_demo",
            version_motor="b13895",
            hash_hardware="hw_demo",
            especialidad="mucho_contexto",
            modalidad="texto",
            pipeline_tag_hf="question-answering",
            clase_verificador="oraculo_tecnico_v2",
            generador_caso=conocimiento.generar_caso_mucho_contexto,
            invocar_motor=_invocar_ctx,
        )
        self.assertGreaterEqual(res_ctx.casos_ejecutados, 4)

        # 2. ErrorInferenciaOffline fatal en una especialidad no aborta las especialidades restantes
        with tempfile.TemporaryDirectory() as tmp:
            datos_dir = Path(tmp) / "datos"
            datos_dir.mkdir()
            ctrl = _FakeControlador()
            primera_vista = {"hecha": False}

            def _chat_fallo_en_primera(mensajes, temperatura=0.0, max_tokens=256, timeout=60.0):
                del temperatura, max_tokens, timeout
                txt = " ".join(str(m.get("content") or "") for m in mensajes)
                if "ACTA_INICIAL" in txt and not primera_vista["hecha"]:
                    primera_vista["hecha"] = True
                    raise ErrorInferenciaOffline("Error HTTP 500 en /v1/chat/completions: crash simulado")
                return {"choices": [{"message": {"content": "NO_CONSTA"}}], "timings": {"predicted_per_second": 30.0}}

            ctrl.cliente.completar_chat = _chat_fallo_en_primera
            with mock.patch.object(telemetry.MonitorTelemetriaHardware, "comprobar_y_aplicar_proteccion_termica", return_value=False):
                out = calibracion_v2.ejecutar_especialidades_v2_ctrl(
                    ctrl,
                    "modelo-demo-q4",
                    especialidades=["mucho_contexto", "abstencion_incertidumbre"],
                    en_segundo_plano=False,
                    directorio_datos=datos_dir,
                )
            self.assertTrue(out["ok"])
            self.assertEqual(len(out["errores"]), 1)
            self.assertEqual(out["errores"][0]["especialidad"], "mucho_contexto")
            self.assertIn("abstencion_incertidumbre", out["resultados"])

        # 3. Excepciones como NameError/AttributeError en codigo generado no abortan codigo_parches
        cod_extraido = codigo_y_abstencion._extraer_codigo(
            "<think>plan</think>\n```python\ndef f(x):\n    return variable_no_definida.attr\n```"
        )
        self.assertTrue(cod_extraido.startswith("def f(x):"))
        res_cod = codigo_y_abstencion._ejecutar_fn_aislada(
            cod_extraido,
            "f",
            [((1,), 2)],
        )
        self.assertFalse(res_cod.ok)
        self.assertEqual(res_cod.score_bruto, 0.0)
        self.assertIn("NameError", res_cod.traza.get("errores_runtime", []))

    def test_auto_v2_y_cola_fifo_no_hacen_desaparecer_consola_en_cambios_de_fase(self) -> None:
        from collections import deque

        class _CtrlProgresoReal(_FakeControlador):
            def __init__(self) -> None:
                super().__init__()
                self._lock_calibracion = threading.Lock()
                self._calibracion_trabajos = {}
                self._auto_contexto = {}
                self._calibracion_lote_inicio_ts = None
                self._calibracion_lote_inicio_hora = None
                self._calibracion_lote_pausa_base_s = 0.0
                self._calibracion_duraciones_ok = []
                self._calibracion_eventos = deque(maxlen=60)
                self._calibracion_historial = []
                self._calibracion_orden = 0
                self._calibracion_pendientes_fifo = 0
                self._calibracion_cancel_generacion = 0
                self._tel_progreso_cache = None
                self._tel_progreso_cache_ts = 0.0
                self.cache = SimpleNamespace(
                    estimar_duracion_calibracion=lambda **_kw: None,
                    obtener_clave_json=lambda *_a, **_kw: None,
                    guardar_clave_json=lambda *_a, **_kw: None,
                    guardar_preferencia=lambda *_a, **_kw: None,
                )

            def _construir_resumen_config_ganadora(self, _modelo_id: str) -> dict:
                return {}

            def _actualizar_progreso_calibracion(self, *args, **kwargs):
                return calibracion.actualizar_progreso_calibracion_ctrl(self, *args, **kwargs)

        with tempfile.TemporaryDirectory() as tmp:
            datos_dir = Path(tmp) / "datos"
            datos_dir.mkdir()
            ctrl = _CtrlProgresoReal()
            observados: list[tuple[str, bool, int | None, int | None]] = []

            def _registrar(hito: str) -> None:
                prog = calibracion.obtener_progreso_calibracion_ctrl(ctrl)
                actual = (prog.get("resumen") or {}).get("actual") or {}
                observados.append(
                    (
                        hito,
                        bool(prog.get("activa")),
                        actual.get("etapa_actual"),
                        actual.get("total_etapas"),
                    )
                )

            def _fake_barrido(modelo_id: str, perfil: str = "rapido", en_segundo_plano: bool = False):
                del perfil, en_segundo_plano
                ctrl._actualizar_progreso_calibracion(
                    modelo_id, f"Barrido · {modelo_id}", "probando", 3, 6, "Fase 3/6 · KV/FA"
                )
                _registrar("durante_barrido")
                # Simula cierre de subetapa con estado="ok" (y luego probaremos fallo tolerado)
                ctrl._actualizar_progreso_calibracion(
                    modelo_id, f"Barrido · {modelo_id}", "ok", 6, 6, "Barrido completado"
                )
                _registrar("tras_barrido_ok")
                return {"ok": True, "modelo_id": modelo_id}

            def _fake_cam(c, target_id, **_kw):
                c._actualizar_progreso_calibracion(
                    target_id, f"CAM v2 · {target_id}", "probando", 2, 3, "Búsqueda direccional"
                )
                _registrar("durante_cam")
                c._actualizar_progreso_calibracion(
                    target_id, f"CAM v2 · {target_id}", "ok", 3, 3, "CAM v2 OK"
                )
                _registrar("tras_cam_ok")
                return {"ok": True, "cam": {"temperatura_precision": 0.0, "temperatura_creativa": 0.7}}

            def _fake_esp(c, target_id, grupo="tecnicas", **_kw):
                etiqueta = "v2 (16 esp.)" if grupo == "tecnicas" else "v2 (10 esp.)"
                tot = 16 if grupo == "tecnicas" else 10
                c._actualizar_progreso_calibracion(
                    target_id, f"{etiqueta} · {target_id}", "probando", 1, tot, f"Evaluando {grupo}"
                )
                _registrar(f"durante_{grupo}")
                c._actualizar_progreso_calibracion(
                    target_id, f"{etiqueta} · {target_id}", "ok", tot, tot, f"{grupo} completadas"
                )
                _registrar(f"tras_{grupo}_ok")
                return {"ok": True, "score_fiable_medio": 81.5, "resultados": {}}

            ctrl.ejecutar_barrido_real_modelo = _fake_barrido
            with (
                mock.patch.object(calibracion_v2, "ejecutar_cam_v2_ctrl", side_effect=_fake_cam),
                mock.patch.object(calibracion_v2, "ejecutar_especialidades_v2_ctrl", side_effect=_fake_esp),
                mock.patch.object(telemetry.MonitorTelemetriaHardware, "capturar_metricas", return_value=SimpleNamespace(cpu_pct=10.0, ram_usada_gb=4.0, ram_total_gb=16.0, vram_usada_gb=1.0, vram_total_gb=4.0, temperatura_c=55.0)),
            ):
                res = calibracion_v2.ejecutar_auto_v2_ctrl(
                    ctrl,
                    "modelo-demo-q4",
                    incluir_barrido_hw=True,
                    en_segundo_plano=False,
                    directorio_datos=datos_dir,
                )
                self.assertTrue(res["ok"])
                _registrar("fin_auto_v2")

            # En todos los hitos intermedios, activa debe mantenerse True sin parpadeo ni falso cierre
            intermedios = [x for x in observados if x[0] != "fin_auto_v2"]
            for hito, activa, etapa, total_et in intermedios:
                self.assertTrue(activa, f"La consola cayó a inactiva en '{hito}'")
                self.assertEqual(total_et, 4, f"total_etapas incorrecto en '{hito}'")
                self.assertIn(etapa, (1, 2, 3, 4))
            self.assertEqual(observados[-1][0], "fin_auto_v2")
            self.assertFalse(observados[-1][1], "Al terminar Auto v2 completo debe quedar inactiva")
            self.assertEqual(len(ctrl._calibracion_historial), 1, "Debe registrar 1 sola entrada auto_v2 al cierre real")
            self.assertEqual(ctrl._calibracion_historial[0]["tipo_proceso"], "auto_v2")

            # Caso 2: Error tolerado en Barrido HW tampoco tumba la consola ni marca error prematuro
            def _fake_barrido_falla(modelo_id: str, perfil: str = "rapido", en_segundo_plano: bool = False):
                del perfil, en_segundo_plano
                ctrl._actualizar_progreso_calibracion(
                    modelo_id, f"Barrido · {modelo_id}", "error", 2, 6, "OOM en barrido", error="OOM simulado"
                )
                prog_err = calibracion.obtener_progreso_calibracion_ctrl(ctrl)
                self.assertTrue(prog_err["activa"], "Un error tolerado en Barrido HW no debe ocultar la consola")
                raise RuntimeError("OOM simulado")

            ctrl.ejecutar_barrido_real_modelo = _fake_barrido_falla
            with (
                mock.patch.object(calibracion_v2, "ejecutar_cam_v2_ctrl", side_effect=_fake_cam),
                mock.patch.object(calibracion_v2, "ejecutar_especialidades_v2_ctrl", side_effect=_fake_esp),
                mock.patch.object(telemetry.MonitorTelemetriaHardware, "capturar_metricas", return_value=SimpleNamespace(cpu_pct=10.0, ram_usada_gb=4.0, ram_total_gb=16.0, vram_usada_gb=1.0, vram_total_gb=4.0, temperatura_c=55.0)),
            ):
                res2 = calibracion_v2.ejecutar_auto_v2_ctrl(
                    ctrl,
                    "modelo-demo-q4",
                    incluir_barrido_hw=True,
                    en_segundo_plano=False,
                    directorio_datos=datos_dir,
                )
                self.assertTrue(res2["ok"])

            # Caso 3: Trabajos FIFO separados encadenados sobre el mismo modelo_id mantienen activa=True en el relevo
            ctrl._calibracion_pendientes_fifo = 1
            prog_fifo = calibracion.obtener_progreso_calibracion_ctrl(ctrl)
            self.assertTrue(prog_fifo["activa"])
            self.assertIsNotNone(prog_fifo["resumen"]["actual"])
            self.assertGreaterEqual(prog_fifo["resumen"]["pendientes"], 1)

            # Al cancelar o vaciarse la cola FIFO, activa vuelve a False
            calibracion.cancelar_calibracion_ctrl(ctrl)
            prog_cancel = calibracion.obtener_progreso_calibracion_ctrl(ctrl)
            self.assertFalse(prog_cancel["activa"])
            ctrl._calibracion_pendientes_fifo = 0


if __name__ == "__main__":
    unittest.main()
