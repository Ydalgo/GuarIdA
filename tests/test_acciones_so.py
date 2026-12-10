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


if __name__ == "__main__":
    unittest.main()
