"""Pruebas de seguridad de dominio: AUTH, ORIGIN, CSRF y RBAC."""

import json
import threading
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock

from guarida_manager.cache import GestorCache
from guarida_manager.security import (
    ROL_ADMIN,
    ROL_LECTURA,
    ROL_OPERADOR,
    autorizar_ruta,
    es_ip_loopback,
    es_peticion_externa,
    validar_origen_csrf,
)
from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web


class TestSecurityAuthAndOrigin(unittest.TestCase):
    def test_origin_policy_loopback_y_proxy_no_confiable(self):
        self.assertTrue(es_ip_loopback(("127.0.0.1", 12345)))
        self.assertTrue(es_ip_loopback(("::1", 12345)))
        self.assertTrue(es_ip_loopback(("::ffff:127.0.0.1", 12345)))
        self.assertFalse(es_ip_loopback(("192.168.1.25", 12345)))
        self.assertFalse(es_ip_loopback(("", 0)))

        # Host spoofing o cabeceras proxy desde loopback clasifican como externa
        self.assertTrue(es_peticion_externa(("192.168.1.25", 1), {"Host": "localhost:8080"}))
        self.assertTrue(es_peticion_externa(("127.0.0.1", 1), {"Host": "localhost:8080", "X-Forwarded-For": "1.2.3.4"}))
        self.assertFalse(es_peticion_externa(("127.0.0.1", 1), {"Host": "127.0.0.1:8080"}))

        # CSRF: cross-site y null rechazados; mismo host permitido; cookie sin Origin/Referer rechazada
        self.assertFalse(validar_origen_csrf({"Sec-Fetch-Site": "cross-site", "Host": "127.0.0.1:8080"}))
        self.assertFalse(validar_origen_csrf({"Origin": "null", "Host": "127.0.0.1:8080"}))
        self.assertFalse(validar_origen_csrf({"Origin": "https://evil.example", "Host": "127.0.0.1:8080"}))
        self.assertFalse(validar_origen_csrf({"Host": "127.0.0.1:8080"}, requerir_origen_en_cookie=True))
        self.assertTrue(validar_origen_csrf({"Origin": "http://localhost:8080", "Host": "127.0.0.1:8080"}))

    def test_autorizacion_jerarquia_roles(self):
        self.assertTrue(autorizar_ruta("GET", "/api/status", ROL_LECTURA))
        self.assertFalse(autorizar_ruta("POST", "/api/sessions", ROL_LECTURA))
        self.assertFalse(autorizar_ruta("DELETE", "/api/projects", ROL_LECTURA))

        self.assertTrue(autorizar_ruta("POST", "/api/sessions", ROL_OPERADOR))
        self.assertFalse(autorizar_ruta("POST", "/api/ruta-desconocida-futura", ROL_OPERADOR))
        self.assertFalse(autorizar_ruta("POST", "/api/bunker/mode", ROL_OPERADOR))
        self.assertFalse(autorizar_ruta("DELETE", "/api/projects", ROL_OPERADOR))

        self.assertTrue(autorizar_ruta("POST", "/api/bunker/mode", ROL_ADMIN))
        self.assertTrue(autorizar_ruta("DELETE", "/api/projects", ROL_ADMIN))

    def test_lan_sin_tunel_requiere_auth_incluso_con_host_localhost(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "dom_auth.db")
            cli = MagicMock()
            cli.esta_disponible.return_value = False
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli)
            ctrl.expuesto_en_red = True

            srv = crear_servidor_web("127.0.0.1", 0, controlador=ctrl)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/bunker/mode",
                    headers={"Host": "192.168.1.99:8080"},
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    opener.open(req, timeout=5)
                self.assertEqual(ctx.exception.code, 401)
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
