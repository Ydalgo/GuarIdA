# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from guarida_manager import os_optimizer
from guarida_manager.telemetry import MonitorTelemetriaHardware


class TestPlanesEnergiaTermico(unittest.TestCase):
    def setUp(self) -> None:
        os_optimizer._PLAN_ENERGIA_PREVIO = None

    def tearDown(self) -> None:
        os_optimizer._PLAN_ENERGIA_PREVIO = None

    def test_cargar_planes_energia_inexistente_y_valido(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            self.assertEqual(os_optimizer.cargar_planes_energia_guarida(raiz), {})

            datos = raiz / "datos"
            datos.mkdir()
            (datos / "planes_energia.json").write_text(
                json.dumps(
                    {
                        "turbo_guid": "11111111-1111-1111-1111-111111111111",
                        "enfriamiento_guid": "22222222-2222-2222-2222-222222222222",
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                os_optimizer.cargar_planes_energia_guarida(raiz),
                {
                    "turbo_guid": "11111111-1111-1111-1111-111111111111",
                    "enfriamiento_guid": "22222222-2222-2222-2222-222222222222",
                },
            )

    @patch("guarida_manager.os_optimizer.platform.system", return_value="Windows")
    @patch("guarida_manager.os_optimizer.atexit.register")
    @patch("guarida_manager.os_optimizer._obtener_plan_energia_activo", return_value="aaaa-orig")
    @patch("guarida_manager.os_optimizer.establecer_plan_energia")
    def test_activar_enfriamiento_y_restaurar(
        self,
        mock_set: MagicMock,
        _mock_get: MagicMock,
        mock_atexit: MagicMock,
        _mock_sys: MagicMock,
    ) -> None:
        mock_set.side_effect = [True, True]
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "datos").mkdir()
            (raiz / "datos" / "planes_energia.json").write_text(
                json.dumps({"enfriamiento_guid": "cool-guid-123"}),
                encoding="utf-8",
            )
            ok = os_optimizer.activar_plan_enfriamiento_temporal(raiz_repo=raiz)
            self.assertTrue(ok)
            mock_set.assert_called_with("cool-guid-123")
            self.assertEqual(os_optimizer._PLAN_ENERGIA_PREVIO, "aaaa-orig")
            mock_atexit.assert_called_once()

        with patch("guarida_manager.os_optimizer.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            self.assertTrue(os_optimizer.restaurar_plan_energia())
            self.assertIsNone(os_optimizer._PLAN_ENERGIA_PREVIO)

    @patch("guarida_manager.os_optimizer.platform.system", return_value="Windows")
    @patch("guarida_manager.os_optimizer._obtener_plan_energia_activo", return_value="orig-guid")
    @patch("guarida_manager.os_optimizer.establecer_plan_energia")
    def test_activar_enfriamiento_fallback_equilibrado(
        self,
        mock_set: MagicMock,
        _mock_get: MagicMock,
        _mock_sys: MagicMock,
    ) -> None:
        # Si no hay archivo planes_energia.json, cae al GUID Equilibrado estandar
        mock_set.return_value = True
        with tempfile.TemporaryDirectory() as tmp:
            ok = os_optimizer.activar_plan_enfriamiento_temporal(raiz_repo=Path(tmp))
            self.assertTrue(ok)
            mock_set.assert_called_once_with(os_optimizer._GUID_BALANCED)

    @patch("guarida_manager.os_optimizer.platform.system", return_value="Windows")
    @patch("guarida_manager.os_optimizer._obtener_plan_energia_activo", return_value="orig-guid")
    @patch("guarida_manager.os_optimizer.establecer_plan_energia")
    def test_activar_turbo_fallback_alto_rendimiento(
        self,
        mock_set: MagicMock,
        _mock_get: MagicMock,
        _mock_sys: MagicMock,
    ) -> None:
        mock_set.return_value = True
        with tempfile.TemporaryDirectory() as tmp:
            ok = os_optimizer.activar_plan_turbo_temporal(raiz_repo=Path(tmp))
            self.assertTrue(ok)
            mock_set.assert_called_once_with(os_optimizer._GUID_HIGH_PERFORMANCE)

    @patch("guarida_manager.telemetry.time.sleep", return_value=None)
    @patch("guarida_manager.telemetry.MonitorTelemetriaHardware.obtener_temperatura_actual")
    @patch("guarida_manager.os_optimizer._obtener_plan_energia_activo", return_value="plan-turbo-previo")
    @patch("guarida_manager.os_optimizer.activar_plan_enfriamiento_temporal", return_value=True)
    @patch("guarida_manager.os_optimizer.establecer_plan_energia", return_value=True)
    @patch("guarida_manager.os_optimizer.establecer_ecoqos_proceso", return_value=True)
    def test_proteccion_termica_enfriamiento_y_restauracion(
        self,
        mock_ecoqos: MagicMock,
        mock_set_plan: MagicMock,
        mock_cool: MagicMock,
        _mock_get_plan: MagicMock,
        mock_temp: MagicMock,
        _mock_sleep: MagicMock,
    ) -> None:
        mock_temp.side_effect = [88.0, 68.0]
        pausado = MonitorTelemetriaHardware.comprobar_y_aplicar_proteccion_termica(
            umbral_critico_c=82.0,
            umbral_recuperacion_c=70.0,
            callback_aviso=lambda _m: None,
            gestionar_energia=True,
            pids_carga=[4321],
        )
        self.assertTrue(pausado)
        mock_cool.assert_called_once()
        mock_set_plan.assert_called_once_with("plan-turbo-previo")
        # EcoQoS activado y luego desactivado para el proceso actual (None) y el hijo (4321)
        self.assertIn(((None,), {"activar": True}), [(c.args, c.kwargs) for c in mock_ecoqos.call_args_list] + [((c.kwargs.get("pid"),), {"activar": c.kwargs.get("activar")}) for c in mock_ecoqos.call_args_list])
        self.assertEqual(mock_ecoqos.call_count, 4)

    @patch("guarida_manager.telemetry.MonitorTelemetriaHardware.obtener_temperatura_actual", return_value=55.0)
    @patch("guarida_manager.os_optimizer.activar_plan_enfriamiento_temporal")
    def test_proteccion_termica_no_toca_energia_en_frio(
        self,
        mock_cool: MagicMock,
        _mock_temp: MagicMock,
    ) -> None:
        pausado = MonitorTelemetriaHardware.comprobar_y_aplicar_proteccion_termica(
            umbral_critico_c=82.0,
            umbral_recuperacion_c=70.0,
        )
        self.assertFalse(pausado)
        mock_cool.assert_not_called()


if __name__ == "__main__":
    unittest.main()
