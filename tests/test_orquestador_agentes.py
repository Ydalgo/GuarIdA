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

        rev = orq.ejecutar_reviewer(
            diff_texto="+TOKEN='ghp_1234567890abcdefghijklmno'",
            archivos_modificados=["src/a.py"],
            res_tester=ResultadoPruebasAgente(True, True, ["python"], 0, "OK"),
        )
        self.assertFalse(rev.aprobado)
        self.assertTrue(any("secreto" in h.lower() for h in rev.hallazgos))


if __name__ == "__main__":
    unittest.main()
