# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias de ciclo de vida y concurrencia para web/tunnel.py."""

import threading
import unittest
from unittest.mock import MagicMock, patch

from guarida_manager.web.tunnel import GestorTunelRemoto


class TestGestorTunelRemoto(unittest.TestCase):
    def test_iniciar_concurrente_bloquea_segundo_proceso(self):
        gestor = GestorTunelRemoto()
        entro_popen = threading.Event()
        liberar_popen = threading.Event()

        proc_fake = MagicMock()
        proc_fake.poll.return_value = None
        proc_fake.pid = 4242
        proc_fake.stdout = iter(["https://demo-race.trycloudflare.com\n"])

        def _fake_popen(*_args, **_kwargs):
            entro_popen.set()
            liberar_popen.wait(timeout=5)
            return proc_fake

        errores: list[Exception] = []
        resultados: list[dict] = []

        def _worker():
            try:
                resultados.append(gestor.iniciar(8080, timeout_segundos=5.0))
            except Exception as exc:
                errores.append(exc)

        with (
            patch(
                "guarida_manager.web.tunnel.GestorHerramientasBunker.resolver_ruta_ejecutable",
                return_value="cloudflared",
            ),
            patch("guarida_manager.web.tunnel.subprocess.Popen", side_effect=_fake_popen) as mock_popen,
        ):
            t1 = threading.Thread(target=_worker)
            t1.start()
            self.assertTrue(entro_popen.wait(timeout=3))

            with self.assertRaises(RuntimeError) as ctx:
                gestor.iniciar(8080, timeout_segundos=2.0)
            self.assertIn("iniciándose", str(ctx.exception))

            liberar_popen.set()
            t1.join(timeout=5)

            self.assertEqual(mock_popen.call_count, 1)

        self.assertEqual(errores, [])
        self.assertEqual(len(resultados), 1)
        self.assertTrue(resultados[0]["activo"])
        code = resultados[0]["codigo_un_uso"]
        self.assertIsNotNone(gestor.canjear_codigo_unico(code))
        self.assertIsNone(gestor.canjear_codigo_unico(code))
        gestor.detener()

    def test_iniciar_fallido_libera_bandera_iniciando(self):
        gestor = GestorTunelRemoto()
        proc_fail = MagicMock()
        proc_fail.poll.return_value = 1
        proc_fail.stdout = iter(["error fatal\n"])

        with (
            patch(
                "guarida_manager.web.tunnel.GestorHerramientasBunker.resolver_ruta_ejecutable",
                return_value="cloudflared",
            ),
            patch("guarida_manager.web.tunnel.subprocess.Popen", return_value=proc_fail),
        ):
            with self.assertRaises(RuntimeError):
                gestor.iniciar(8080, timeout_segundos=1.0)

        self.assertFalse(gestor._iniciando)
        self.assertFalse(gestor.esta_activo())


if __name__ == "__main__":
    unittest.main()
