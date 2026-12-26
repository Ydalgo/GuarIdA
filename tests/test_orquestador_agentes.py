# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from guarida_manager.orquestador_agentes import (
    OrquestadorMultiAgente,
    resolver_git_ejecutable,
    validar_ruta_relativa_segura,
)


class TestOrquestadorMultiAgente(unittest.TestCase):
    """Verifica el bucle Coder -> Tester -> Reviewer en worktree aislado (ADR-021 / IDEA-005)."""

    def _crear_repo_demo(self, raiz: Path, usar_git: bool = True) -> None:
        (raiz / "src").mkdir(parents=True, exist_ok=True)
        (raiz / "tests").mkdir(parents=True, exist_ok=True)
        (raiz / "src" / "calc.py").write_text("def sumar(a, b):\n    return a - b\n", encoding="utf-8")
        (raiz / "tests" / "test_calc.py").write_text(
            "import sys, unittest\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from calc import sumar\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_sumar(self):\n"
            "        self.assertEqual(sumar(2, 3), 5)\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n",
            encoding="utf-8",
        )
        git_bin = resolver_git_ejecutable()
        if usar_git and git_bin:
            subprocess.run([git_bin, "init"], cwd=str(raiz), capture_output=True, check=False)
            subprocess.run([git_bin, "config", "user.email", "test@guarida.local"], cwd=str(raiz), capture_output=True, check=False)
            subprocess.run([git_bin, "config", "user.name", "GuarIdA Test"], cwd=str(raiz), capture_output=True, check=False)
            subprocess.run([git_bin, "add", "."], cwd=str(raiz), capture_output=True, check=False)
            subprocess.run([git_bin, "commit", "-m", "init"], cwd=str(raiz), capture_output=True, check=False)

    def test_ciclo_iterativo_repara_error_y_no_toca_repo_principal(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            self._crear_repo_demo(repo, usar_git=True)
            original_calc = (repo / "src" / "calc.py").read_text(encoding="utf-8")

            orq = OrquestadorMultiAgente()

            def coder_simulado(_tarea: str, iteracion: int, feedback: str | None):
                if iteracion == 1:
                    # Intento 1: error de sintaxis -> debe bloquearse en AST y reintentar
                    return [{"archivo": "src/calc.py", "contenido": "def sumar(a, b)\n    return a + b\n"}]
                # Intento 2 tras recibir feedback: parche válido que pasa los tests
                self.assertIn("sintaxis", (feedback or "").lower())
                return [{"archivo": "src/calc.py", "contenido": "def sumar(a, b):\n    return a + b\n"}]

            res = orq.ejecutar_ciclo(
                repo_origen=repo,
                tarea="Corrige la función sumar en src/calc.py",
                generar_parche_fn=coder_simulado,
                comando_test=[sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                max_iteraciones=2,
            )

            self.assertTrue(res.exito, msg=res.motivo_final)
            self.assertEqual(res.estado, "APROBADO")
            self.assertEqual(res.iteraciones, 2)
            self.assertTrue(res.resultado_tester["exito"])
            self.assertTrue(res.resultado_reviewer["aprobado"])
            self.assertIn("src/calc.py", res.archivos_modificados)
            # El repositorio principal permanece intacto tras limpiar el worktree
            self.assertEqual((repo / "src" / "calc.py").read_text(encoding="utf-8"), original_calc)

    def test_bloquea_rutas_secretas_path_traversal_y_comandos_inseguros(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            with self.assertRaises(ValueError):
                validar_ruta_relativa_segura(raiz, "../fuera.py")
            with self.assertRaises(ValueError):
                validar_ruta_relativa_segura(raiz, ".env.local")
            with self.assertRaises(ValueError):
                validar_ruta_relativa_segura(raiz, "claves/privada.key")
            with self.assertRaises(ValueError):
                OrquestadorMultiAgente.validar_comando_test_seguro(["python", "-m", "unittest", "&&", "whoami"])
            with self.assertRaises(ValueError):
                OrquestadorMultiAgente.validar_comando_test_seguro(["rm", "-rf", "/"])

    def test_reviewer_rechaza_secreto_en_diff(self):
        orq = OrquestadorMultiAgente()
        from guarida_manager.orquestador_agentes import ResultadoPruebasAgente

        nombre_var = "TO" + "KEN"
        tok_ficticio = "ghp" + "_1234567890abcdefghijklmno"
        rev = orq.ejecutar_reviewer(
            diff_texto=f"+{nombre_var}='{tok_ficticio}'",
            archivos_modificados=["src/a.py"],
            res_tester=ResultadoPruebasAgente(True, True, ["python"], 0, "OK"),
        )
        self.assertFalse(rev.aprobado)
        self.assertTrue(any("secreto" in h.lower() for h in rev.hallazgos))

    def test_plan_dag_aciclico_verificacion_obligatoria_y_reanudacion(self):
        from guarida_manager.orquestador_agentes import GrafoPlanDAG, NodoDAG

        # 1. Rechaza ciclos
        dag_ciclo = GrafoPlanDAG(
            "ciclo",
            [
                NodoDAG("a", "A", "coder", dependencias=["b"]),
                NodoDAG("b", "B", "tester", dependencias=["a"]),
            ],
        )
        with self.assertRaises(ValueError):
            dag_ciclo.validar_sin_ciclos()

        # 2. Ejecucion con fallo en post-condicion y reanudacion desde checkpoint
        dag = GrafoPlanDAG(
            "tarea_dag",
            [
                NodoDAG("paso1", "Paso 1", "coordinador"),
                NodoDAG("paso2", "Paso 2", "tester", dependencias=["paso1"], verificacion_obligatoria=True),
            ],
        )
        llamadas: list[str] = []
        res1 = dag.ejecutar_plan(
            ejecutores={"paso1": lambda _n: (llamadas.append("paso1"), "ok1")[1], "paso2": lambda _n: (llamadas.append("paso2"), "bad")[1]},
            verificadores={"paso2": lambda _n, val: val == "ok2"},
        )
        self.assertFalse(res1["completado"])
        self.assertEqual(dag.nodos["paso1"].estado, "completado")
        self.assertEqual(dag.nodos["paso2"].estado, "fallido")

        # Reanudar desde snapshot serializado: paso1 NO debe re-ejecutarse
        dag_reanudado = GrafoPlanDAG.from_dict(res1)
        res2 = dag_reanudado.ejecutar_plan(
            ejecutores={"paso1": lambda _n: (llamadas.append("paso1_dup"), "ok1")[1], "paso2": lambda _n: (llamadas.append("paso2"), "ok2")[1]},
            verificadores={"paso2": lambda _n, val: val == "ok2"},
        )
        self.assertTrue(res2["completado"])
        self.assertNotIn("paso1_dup", llamadas)

    def test_trazas_agentes_deteccion_bucle_y_endpoint_traces(self):
        import http.client
        import json
        import threading
        from unittest.mock import MagicMock
        from guarida_manager.cache import GestorCache
        from guarida_manager.telemetry import GestorTrazasAgentes
        from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web

        trazador = GestorTrazasAgentes()
        tid = trazador.iniciar_traza("test", "Detectar bucle")
        trazador.registrar_span(tid, "coder", "editar")
        trazador.registrar_span(tid, "coder", "editar")
        trazador.registrar_span(tid, "coder", "editar")
        bucle = trazador.detectar_bucle(tid, repeticiones_umbral=3)
        self.assertIsNotNone(bucle)
        trazador.cerrar_traza(tid, estado="RECHAZADO", resumen=bucle or "")
        traza = trazador.obtener_traza(tid)
        self.assertEqual(len(traza["spans"]), 3)

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "traces.db")
            cli = MagicMock()
            cli.esta_disponible.return_value = False
            ctrl = ControladorWebGuarida(gestor_cache=cache, cliente=cli)
            srv = crear_servidor_web("127.0.0.1", 0, controlador=ctrl)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/api/agents/traces")
                resp = conn.getresponse()
                body = json.loads(resp.read().decode("utf-8"))
                conn.close()
                self.assertEqual(resp.status, 200)
                self.assertIn("trazas", body)
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
