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

    def test_host_spoofing_puerto_y_ipv6_loopback(self):
        self.assertTrue(es_peticion_externa(("127.0.0.1", 1), {"Host": "127.0.0.1:8080.evil.example"}))
        self.assertTrue(es_peticion_externa(("127.0.0.1", 1), {"Host": "127.0.0.1@evil.example"}))
        self.assertFalse(es_peticion_externa(("::1", 1), {"Host": "[::1]:8080"}))

    def test_rate_limit_bearer_sin_dos_colateral_en_cookie_y_timeout_http(self):
        import http.client
        from guarida_manager.web.server import ManejadorHTTPGuarida

        self.assertEqual(ManejadorHTTPGuarida.timeout, 15)
        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "dom_bearer.db")
            cli = MagicMock()
            cli.esta_disponible.return_value = False
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli)
            ctrl.expuesto_en_red = True

            srv = crear_servidor_web("127.0.0.1", 0, controlador=ctrl)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                # 1. Host spoof -> 401
                conn_h = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn_h.request("GET", "/api/bunker/mode", headers={"Host": f"127.0.0.1:{port}.evil.example"})
                rh = conn_h.getresponse()
                rh.read()
                conn_h.close()
                self.assertEqual(rh.status, 401)

                # 2. Sesion valida con cookie HMAC previa
                firma_cookie = ctrl.firma_cookie_remota(ctrl._token_acceso_lan, rol=ROL_ADMIN)

                # 3. 15 Bearer invalidos desde origen externo -> 429
                estados_bearer = []
                for _ in range(15):
                    cb = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    cb.request(
                        "GET",
                        "/api/bunker/mode",
                        headers={
                            "Host": "192.168.1.99:8080",
                            "Authorization": "Bearer TOKEN_MALO",
                        },
                    )
                    rb = cb.getresponse()
                    rb.read()
                    cb.close()
                    estados_bearer.append(rb.status)
                self.assertIn(429, estados_bearer)
                self.assertEqual(estados_bearer[-1], 429)

                # 4. La cookie HMAC legitima sigue operando con 200 sin DoS colateral
                cc = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                cc.request(
                    "GET",
                    "/api/bunker/mode",
                    headers={
                        "Host": "192.168.1.99:8080",
                        "Cookie": f"guarida_auth={firma_cookie}",
                    },
                )
                rc = cc.getresponse()
                rc.read()
                cc.close()
                self.assertEqual(rc.status, 200)
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
