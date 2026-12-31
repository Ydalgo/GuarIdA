# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias de telemetria real, opt-in 1ms, update llama-server, migracion v0/v1 y API web v2."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from guarida_manager import os_optimizer, telemetry
from guarida_manager.evaluacion_v2.migracion_v2 import ejecutar_migracion_segura_v1_a_v2
from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2
from guarida_manager.tuning.adaptador_dinamico import (
    evaluar_necesidad_rebarrido_tras_update,
)
from guarida_manager.web.routes import models as routes_models
from guarida_manager.web.servicios import calibracion_v2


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


if __name__ == "__main__":
    unittest.main()
