# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Tests unitarios de los nuevos modulos de `web/servicios/` (`sistema_so`, `demo_ast`, `telemetria_estado`)."""

from __future__ import annotations

from types import SimpleNamespace
import unittest

from guarida_manager.web.servicios.demo_ast import ejecutar_demo_ast_ctrl
from guarida_manager.web.servicios.sistema_so import (
    _construir_script_selector_windows,
    seleccionar_ruta_nativa_ctrl,
)
from guarida_manager.web.servicios.orquestacion_agentes import (
    ejecutar_orquestador_agentes_ctrl,
    obtener_trazas_agentes_ctrl,
)
from guarida_manager.web.servicios.telemetria_estado import capturar_telemetria_rapida


class TestWebServiciosModulos(unittest.TestCase):
    """Cobertura directa de contrato para los modulos extraidos de `web/server.py`."""

    def test_sistema_so_scripts_y_validacion_modo(self) -> None:
        self.assertIn("FolderBrowserDialog", _construir_script_selector_windows("folder"))
        self.assertIn("OpenFileDialog", _construir_script_selector_windows("gguf"))
        self.assertIn("Multiselect = $true", _construir_script_selector_windows("files"))

        dummy = SimpleNamespace(_consola=lambda *_args, **_kw: None)
        with self.assertRaises(ValueError):
            seleccionar_ruta_nativa_ctrl(dummy, modo="invalido")

    def test_demo_ast_offline_calcula_ahorro_y_nodo(self) -> None:
        dummy = SimpleNamespace(cliente=None, cache=None)
        res = ejecutar_demo_ast_ctrl(dummy, proyecto_id=None, cliente_disponible_fn=lambda _c: False)
        self.assertEqual(res["origen"], "simulacion_ast_offline")
        self.assertGreater(res["prompt_tokens_baseline"], 0)
        self.assertGreater(res["nodos_totales"], 0)
        self.assertIn("derivar_clave_maestra", res["nodo_recuperado"])

    def test_capturar_telemetria_rapida_devuelve_metricas_validas(self) -> None:
        hw = SimpleNamespace(
            tiene_aceleracion_gpu=True,
            gtt_disponible_gb=8.0,
            nombre_gpu_principal="GPU Demo",
            tipo_gpu_principal="Vulkan",
            nucleos_fisicos=4,
            nucleos_logicos=8,
        )
        tel = capturar_telemetria_rapida(hw)
        self.assertGreater(tel.ram_total_gb, 0.0)
        self.assertEqual(tel.vram_total_gb, 8.0)
        self.assertEqual(tel.nucleos_cpu, "4C / 8T")
        self.assertEqual(tel.gpu_nombre, "GPU Demo")

    def test_orquestacion_agentes_trazas_y_validacion_proyecto(self) -> None:
        res_tr = obtener_trazas_agentes_ctrl(limite=5)
        self.assertIn("trazas", res_tr)
        self.assertIn("total", res_tr)
        dummy = SimpleNamespace(listar_proyectos=lambda: [])
        with self.assertRaises(ValueError):
            ejecutar_orquestador_agentes_ctrl(dummy, tarea="demo")


if __name__ == "__main__":
    unittest.main()
