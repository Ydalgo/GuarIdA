# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent


class TestEstructuraYRutasSrc(unittest.TestCase):
    """Verifica que GuarIdA opera correctamente tras migrar el código fuente de app/ a src/."""

    def test_raiz_proyecto_usa_src_y_no_app(self):
        self.assertTrue((RAIZ_PROYECTO / "src" / "main.py").is_file())
        self.assertTrue((RAIZ_PROYECTO / "src" / "guarida_manager" / "__init__.py").is_file())
        self.assertFalse((RAIZ_PROYECTO / "app").exists(), "La carpeta heredada app/ no debe existir")

    def test_paquete_guarida_manager_importa_desde_src(self):
        import guarida_manager
        import guarida_manager.web.server as web_server
        import guarida_manager.tuning.bateria as bateria

        ruta_pkg = Path(guarida_manager.__file__).resolve()
        self.assertEqual(ruta_pkg, (RAIZ_PROYECTO / "src" / "guarida_manager" / "__init__.py").resolve())
        self.assertTrue(str(Path(web_server.__file__).resolve()).startswith(str((RAIZ_PROYECTO / "src").resolve())))
        self.assertTrue(str(Path(bateria.__file__).resolve()).startswith(str((RAIZ_PROYECTO / "src").resolve())))

    def test_resolucion_directorio_raiz_portable_desde_src(self):
        import guarida_manager

        with patch.dict(os.environ, {}, clear=False), \
             patch.object(guarida_manager, "_es_modo_portable", return_value=True):
            os.environ.pop("GUARIDA_HOME", None)
            raiz_datos = guarida_manager.resolver_directorio_raiz_guarida()

        self.assertEqual(raiz_datos.resolve(), (RAIZ_PROYECTO / "datos").resolve())
        self.assertNotEqual(raiz_datos.parent.name, "src")

    def test_resolucion_binarios_y_migracion_legada_idea010(self):
        import tempfile
        import guarida_manager

        with patch.dict(os.environ, {}, clear=False), \
             patch.object(guarida_manager, "_es_modo_portable", return_value=True):
            os.environ.pop("GUARIDA_HOME", None)
            dir_bin = guarida_manager.resolver_directorio_binarios_guarida(migrar_legado=False)
        self.assertEqual(dir_bin.resolve(), (RAIZ_PROYECTO / "binarios").resolve())

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            legado = base / "datos" / "bin"
            (legado / "cpu").mkdir(parents=True)
            (legado / "cpu" / "llama-server.exe").write_text("bin-demo", encoding="utf-8")
            destino = base / "binarios"

            migrado = guarida_manager.migrar_binarios_legados(legado, destino)
            self.assertTrue(migrado)
            self.assertTrue((destino / "cpu" / "llama-server.exe").is_file())
            self.assertFalse(legado.exists())

    def test_gitignore_y_empaquetado_alineados_con_estandar(self):
        gitignore = (RAIZ_PROYECTO / ".gitignore").read_text(encoding="utf-8")
        for entrada in ("runtime/", "binarios/", "datos/", "compilaciones/"):
            self.assertIn(entrada, gitignore)

        ps1_zip = (RAIZ_PROYECTO / "herramientas" / "windows" / "crear_portable_win64.ps1").read_text(encoding="utf-8")
        ps1_msi = (RAIZ_PROYECTO / "herramientas" / "windows" / "crear_msi_offline.ps1").read_text(encoding="utf-8")
        rel_yml = (RAIZ_PROYECTO / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn('"compilaciones"', ps1_zip)
        self.assertIn('"binarios"', ps1_zip)
        self.assertIn('"compilaciones"', ps1_msi)
        self.assertIn("compilaciones/*.zip", rel_yml)

    def test_runner_perfiles_cd_gpu_idea003(self):
        import json
        herr_dir = str(RAIZ_PROYECTO / "herramientas")
        if herr_dir not in sys.path:
            sys.path.insert(0, herr_dir)
        import bench_perfiles_cd_gpu as bcd

        self.assertEqual(bcd.clasificar_perfil_gpu(0.0), "Perfil_B")
        self.assertEqual(bcd.clasificar_perfil_gpu(12.0), "Perfil_C")
        self.assertEqual(bcd.clasificar_perfil_gpu(24.0), "Perfil_D")

        matriz_d = bcd.construir_matriz_experimentos_cd("Perfil_D", tiene_borrador=True, es_moe=True)
        ids_d = [e["id"] for e in matriz_d]
        self.assertIn("C1_baseline_f16", ids_d)
        self.assertIn("D1_draft_md", ids_d)
        self.assertIn("D2_moe_cmoe", ids_d)

        md = bcd.generar_informe_markdown_cd(
            {
                "perfil": "Perfil_C",
                "modelo": "qwen2.5-coder-7b-q4.gguf",
                "hardware": {"gpu": "RTX 4070", "vram_dedicada_gb": 12.0},
                "resultados": [
                    {"id": "C1_baseline_f16", "estado": "ok", "flash_attn": False, "kv_cache_k": "f16", "kv_cache_v": "f16", "pp_tok_s": 500.0, "tg_tok_s": 50.0, "ttft_ms": 120.0, "vram_pico_mb": 6200.0},
                    {"id": "C3_fa_kv_q8", "estado": "ok", "flash_attn": True, "kv_cache_k": "q8_0", "kv_cache_v": "q8_0", "pp_tok_s": 620.0, "tg_tok_s": 60.0, "ttft_ms": 95.0, "vram_pico_mb": 5400.0},
                ],
            }
        )
        self.assertIn("+20.0%", md)
        self.assertIn("RTX 4070", md)

        proc = subprocess.run(
            [sys.executable, str(RAIZ_PROYECTO / "herramientas" / "bench_perfiles_cd_gpu.py"), "--plan"],
            cwd=str(RAIZ_PROYECTO),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        plan = json.loads(proc.stdout)
        self.assertIn("experimentos", plan)

    def test_python_embebido_pth_apunta_a_src(self):
        pth = RAIZ_PROYECTO / "runtime" / "python" / "python312._pth"
        if not pth.is_file():
            self.skipTest("No hay runtime/python/python312._pth embebido en este entorno")
        contenido = pth.read_text(encoding="utf-8")
        self.assertIn("..\\..\\src", contenido)
        self.assertNotIn("..\\..\\app", contenido)

    def test_ejecucion_real_src_main_web_help_sin_pythonpath_manual(self):
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        proc = subprocess.run(
            [sys.executable, str(RAIZ_PROYECTO / "src" / "main.py"), "--web", "--help"],
            cwd=str(RAIZ_PROYECTO),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("--port", proc.stdout)

    def test_ejecucion_real_submodulo_tuning_help(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(RAIZ_PROYECTO / "src")
        proc = subprocess.run(
            [sys.executable, "-m", "guarida_manager.tuning", "--help"],
            cwd=str(RAIZ_PROYECTO),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("--modelo", proc.stdout)

    def test_lanzadores_ci_y_docker_apuntan_a_src(self):
        comprobaciones = [
            ("Iniciar_GuarIdA.bat", "src\\main.py", "app\\main.py"),
            ("Iniciar_Web.bat", "src\\main.py", "app\\main.py"),
            ("Iniciar_Servicio.bat", "src\\main.py", "app\\main.py"),
            ("herramientas/linux/iniciar_guarida.sh", "$RAIZ/src/main.py", "$RAIZ/app/main.py"),
            ("herramientas/linux/iniciar_web.sh", "$RAIZ/src/main.py", "$RAIZ/app/main.py"),
            ("herramientas/linux/iniciar_servicio.sh", "$RAIZ/src/main.py", "$RAIZ/app/main.py"),
            ("herramientas/linux/instalar_unix.sh", "$RAIZ/src", "$RAIZ/app"),
            ("herramientas/windows/crear_portable_win64.ps1", '"src"', '"app"'),
            ("herramientas/windows/instalar_windows.ps1", "..\\..\\src", "..\\..\\app"),
            (".github/workflows/release.yml", "PYTHONPATH: src", "PYTHONPATH: app"),
            ("servidor/Dockerfile", "COPY src/ /app/", "COPY app/ /app/"),
        ]
        for rel, esperado, prohibido in comprobaciones:
            ruta = RAIZ_PROYECTO / rel
            self.assertTrue(ruta.is_file(), f"Falta archivo esperado: {rel}")
            texto = ruta.read_text(encoding="utf-8")
            self.assertIn(esperado, texto, f"Falta '{esperado}' en {rel}")
            self.assertNotIn(prohibido, texto, f"Sigue existiendo referencia antigua '{prohibido}' en {rel}")

    def test_documentacion_ascii_y_enlaces_relativos_validos(self):
        docs = RAIZ_PROYECTO / "docs"
        no_ascii = [str(p) for p in docs.rglob("*") if not all(ord(c) < 128 for c in p.name)]
        self.assertEqual(no_ascii, [], f"Nombres no ASCII en docs/: {no_ascii}")

        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        rotos = []
        archivos_md = [RAIZ_PROYECTO / "README.md", RAIZ_PROYECTO / "AGENTS.md"] + [
            p for p in docs.rglob("*.md") if "estudio_inferencia" not in p.parts
        ]
        for mf in archivos_md:
            texto = mf.read_text(encoding="utf-8")
            for match in link_re.finditer(texto):
                destino = match.group(1).strip()
                if destino.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                rel = destino.split("#")[0]
                if not rel:
                    continue
                if not (mf.parent / rel).resolve().exists():
                    rotos.append((str(mf.relative_to(RAIZ_PROYECTO)), destino))

        self.assertEqual(rotos, [], f"Enlaces relativos rotos: {rotos}")


if __name__ == "__main__":
    unittest.main()
