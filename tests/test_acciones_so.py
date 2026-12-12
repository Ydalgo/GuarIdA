# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from guarida_manager.acciones_so import GestorAccionesSO
from guarida_manager.cache import GestorCache
from guarida_manager.mcp.server import ServidorMCPGuarida
from guarida_manager.proyectos import GestorProyectos
from guarida_manager.web.server import ControladorWebGuarida


class TestAccionesSO(unittest.TestCase):
    def test_bloquea_acciones_prohibidas_y_rutas_sensibles(self):
        with tempfile.TemporaryDirectory() as tmp:
            proy_dir = Path(tmp) / "mi_proy"
            proy_dir.mkdir()
            (proy_dir / "main.py").write_text("print('ok')", encoding="utf-8")
            (proy_dir / ".env").write_text("SECRET=123", encoding="utf-8")

            gestor = GestorAccionesSO(
                resolvedor_proyecto=lambda pid: {"id": pid, "ruta_directorio": str(proy_dir)}
            )

            with self.assertRaises(ValueError):
                gestor.solicitar_accion("ejecutar_powershell", "whoami")

            with self.assertRaises(ValueError):
                gestor.solicitar_accion("abrir_en_editor", "../fuera.py", proyecto_id="p1", editor="notepad")

            with self.assertRaises(ValueError):
                gestor.solicitar_accion("abrir_en_editor", ".env", proyecto_id="p1", editor="notepad")

    def test_flujo_permiso_previo_aprobar_y_denegar(self):
        with tempfile.TemporaryDirectory() as tmp:
            proy_dir = Path(tmp) / "mi_proy"
            proy_dir.mkdir()
            archivo = proy_dir / "app.py"
            archivo.write_text("x = 1", encoding="utf-8")

            ejecutados: list[list[str]] = []
            gestor = GestorAccionesSO(
                resolvedor_proyecto=lambda pid: {"id": pid, "ruta_directorio": str(proy_dir)},
                ejecutor_proceso=lambda cmd: ejecutados.append(cmd),
            )

            with patch("guarida_manager.acciones_so.resolver_ejecutable_editor", return_value="C:\\VSCode\\Code.exe"):
                sol1 = gestor.solicitar_accion(
                    accion="abrir_en_editor",
                    objetivo="app.py",
                    motivo="Revisar cambio",
                    proyecto_id="p1",
                    editor="vscode",
                )
                self.assertEqual(sol1["estado"], "pendiente")
                self.assertEqual(len(ejecutados), 0)

                res1 = gestor.resolver_solicitud(sol1["solicitud_id"], aprobado=True)
                self.assertEqual(res1["estado"], "ejecutada")
                self.assertEqual(len(ejecutados), 1)
                self.assertEqual(ejecutados[0][0], "C:\\VSCode\\Code.exe")
                self.assertTrue(ejecutados[0][1].endswith("app.py"))

                sol2 = gestor.solicitar_accion(
                    accion="abrir_carpeta",
                    objetivo=".",
                    proyecto_id="p1",
                )
                res2 = gestor.resolver_solicitud(sol2["solicitud_id"], aprobado=False)
                self.assertEqual(res2["estado"], "denegada")
                self.assertEqual(len(ejecutados), 1)

    def test_mcp_y_controlador_web_solicitan_permiso_previo(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            proy_dir = tmp_dir / "repo"
            proy_dir.mkdir()
            (proy_dir / "notas.md").write_text("# Notas", encoding="utf-8")

            cache = GestorCache(
                ruta_base_datos=tmp_dir / "config.db",
                ruta_db_proyectos=tmp_dir / "proyectos.db",
                ruta_db_sesiones=tmp_dir / "sesiones.db",
            )
            proy = GestorProyectos(gestor_cache=cache)
            reg = proy.crear_proyecto(nombre="RepoSO", ruta_directorio=proy_dir, proyecto_id="repo-so")
            self.assertEqual(reg.id, "repo-so")

            ejecutados: list[list[str]] = []
            gestor_so = GestorAccionesSO(
                resolvedor_proyecto=proy.obtener_proyecto,
                ejecutor_proceso=lambda cmd: ejecutados.append(cmd),
            )
            mcp = ServidorMCPGuarida(
                gestor_cache=cache,
                gestor_proyectos=proy,
                gestor_acciones_so=gestor_so,
            )
            ctrl = ControladorWebGuarida(gestor_cache=cache, gestor_acciones_so=gestor_so)

            with patch("guarida_manager.acciones_so.resolver_ejecutable_editor", return_value="code"):
                resp = mcp.procesar_mensaje(
                    {
                        "jsonrpc": "2.0",
                        "id": 77,
                        "method": "tools/call",
                        "params": {
                            "name": "guarida_solicitar_accion_so",
                            "arguments": {
                                "accion": "abrir_en_editor",
                                "objetivo": "notas.md",
                                "proyecto_id": "repo-so",
                                "editor": "vscode",
                                "motivo": "Verificar notas",
                            },
                        },
                    }
                )
                datos = json.loads(resp["result"]["content"][0]["text"])
                self.assertEqual(datos["estado"], "pendiente")
                self.assertEqual(len(ejecutados), 0)

                pendientes = ctrl.listar_solicitudes_so(solo_pendientes=True)
                self.assertEqual(len(pendientes), 1)
                aprobada = ctrl.resolver_solicitud_so(datos["solicitud_id"], aprobado=True)
                self.assertEqual(aprobada["estado"], "ejecutada")
                self.assertEqual(len(ejecutados), 1)

    def test_ejecucion_comando_estandar_y_bloqueo_encadenamiento(self):
        comandos_vistos: list[list[str]] = []

        def _fake_exec(argv: list[str], cwd):
            comandos_vistos.append(argv)
            return 0, "Python 3.12.0", ""

        gestor = GestorAccionesSO(ejecutor_comando=_fake_exec)

        # Rechaza encadenamiento shell
        with self.assertRaises(ValueError):
            gestor.solicitar_accion("ejecutar_comando", "python --version && whoami")

        sol = gestor.solicitar_accion(
            accion="ejecutar_comando",
            objetivo="python --version",
            motivo="Comprobar version de Python",
        )
        self.assertEqual(sol["estado"], "pendiente")
        self.assertFalse(sol["elevado"])
        self.assertEqual(sol["autorizacion_so"], "no_requerida")
        self.assertEqual(len(comandos_vistos), 0)

        res = gestor.resolver_solicitud(sol["solicitud_id"], aprobado=True)
        self.assertEqual(res["estado"], "ejecutada")
        self.assertEqual(res["codigo_salida"], 0)
        self.assertEqual(res["stdout"], "Python 3.12.0")
        self.assertEqual(comandos_vistos, [["python", "--version"]])

    def test_comando_elevado_requiere_usuario_y_autorizacion_so(self):
        llamadas_so: list[list[str]] = []

        def _fake_os_auth_ok(argv: list[str], cwd):
            llamadas_so.append(argv)
            return True, 0, "Servicio reiniciado", ""

        def _fake_os_auth_deny(argv: list[str], cwd):
            llamadas_so.append(argv)
            return False, 1223, "", "Autorizacion UAC cancelada por el usuario."

        gestor_ok = GestorAccionesSO(autorizador_so=_fake_os_auth_ok)
        # Deteccion automatica de privilegios elevados (sudo / sc / net / etc.)
        sol_auto = gestor_ok.solicitar_accion(
            accion="ejecutar_comando",
            objetivo="sudo systemctl status guarida",
            motivo="Consultar estado del servicio",
        )
        self.assertTrue(sol_auto["elevado"])
        self.assertEqual(sol_auto["autorizacion_so"], "pendiente_so")
        self.assertEqual(len(llamadas_so), 0)

        res_ok = gestor_ok.resolver_solicitud(sol_auto["solicitud_id"], aprobado=True)
        self.assertEqual(res_ok["estado"], "ejecutada")
        self.assertEqual(res_ok["autorizacion_so"], "autorizada_por_so")
        self.assertEqual(len(llamadas_so), 1)

        # Si el usuario aprueba pero el SO deniega (UAC/Polkit cancelado), queda denegada
        gestor_deny = GestorAccionesSO(autorizador_so=_fake_os_auth_deny)
        sol_deny = gestor_deny.solicitar_accion(
            accion="ejecutar_comando",
            objetivo="sc query wuauserv",
            elevado=True,
        )
        res_deny = gestor_deny.resolver_solicitud(sol_deny["solicitud_id"], aprobado=True)
        self.assertEqual(res_deny["estado"], "denegada")
        self.assertEqual(res_deny["autorizacion_so"], "denegada_por_so")

    def test_chat_tool_call_y_mcp_comando_so_y_rbac(self):
        from guarida_manager.security.authorization import ROL_ADMIN, ROL_OPERADOR, autorizar_ruta

        self.assertTrue(autorizar_ruta("POST", "/api/os/permissions/request", ROL_OPERADOR))
        self.assertFalse(autorizar_ruta("POST", "/api/os/permissions/approve", ROL_OPERADOR))
        self.assertTrue(autorizar_ruta("POST", "/api/os/permissions/approve", ROL_ADMIN))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cache = GestorCache(ruta_base_datos=tmp_dir)
            gestor_so = GestorAccionesSO(ejecutor_comando=lambda argv, cwd: (0, "ok", ""))
            ctrl = ControladorWebGuarida(gestor_cache=cache, gestor_acciones_so=gestor_so)
            mcp = ServidorMCPGuarida(gestor_cache=cache, gestor_acciones_so=gestor_so)

            # Modelo emite tool_call en chat: nunca ejecuta, crea solicitud pendiente
            res_chat = ctrl._despachar_herramienta_chat(
                "guarida_ejecutar_comando_so",
                {"comando": "python --version", "motivo": "Ver python", "elevado": False},
            )
            self.assertEqual(res_chat["estado"], "pendiente")
            self.assertEqual(len(ctrl.listar_solicitudes_so(solo_pendientes=True)), 1)

            # MCP tool guarida_ejecutar_comando_so + guarida_listar_permisos_so
            resp_mcp = mcp.procesar_mensaje(
                {
                    "jsonrpc": "2.0",
                    "id": 91,
                    "method": "tools/call",
                    "params": {
                        "name": "guarida_ejecutar_comando_so",
                        "arguments": {"comando": "net user", "motivo": "Auditar cuentas"},
                    },
                }
            )
            self.assertFalse(resp_mcp["result"]["isError"])
            sol_mcp = json.loads(resp_mcp["result"]["content"][0]["text"])
            self.assertEqual(sol_mcp["estado"], "pendiente")
            self.assertTrue(sol_mcp["elevado"])


if __name__ == "__main__":
    unittest.main()
