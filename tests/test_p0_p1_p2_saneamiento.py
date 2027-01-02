# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Tests de regresion integral para el saneamiento P0, P1 y P2 previo a v2_estricta."""

from __future__ import annotations

import hashlib
import os
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from guarida_manager.contexto_adaptativo import EstadoCacheSesion
from guarida_manager.downloader.core import DescargadorSeguro, extraer_zip_seguro
from guarida_manager.downloader.crypto import BovedaCriptograficaPostcuantica
from guarida_manager.downloader.models import DescargadorModelos
from guarida_manager.downloader.search import BuscadorModelosRemotos
from guarida_manager.downloader.self_updater import GestorActualizacionGuarida
from guarida_manager.engine.server import LlamaServerConfig
from guarida_manager.indice_hibrido import MotorBusquedaHibrida
from guarida_manager.orquestador_agentes import OrquestadorMultiAgente
from guarida_manager.security.security_core import GestorKillSwitch
from guarida_manager.web.servicios.log_windows import abrir_ventana_log
from guarida_manager.worker.capabilities.builder import ConstructorCapacidades
from guarida_manager.worker.capabilities.evaluator import EvaluadorCapacidades
from guarida_manager.worker.capabilities.factory import GeneradorWrapperCLI
from guarida_manager.worker.capabilities.registry import RegistroCapacidades
from guarida_manager.worker.orchestrator import OrquestadorWorker
from guarida_manager.worker.queue_store import WorkerQueueStore


class TestBunkerTresEstados(unittest.TestCase):
    """Valida los 3 modos del bunker: cerrado, autorizable (autocierre en finally) y abierto."""

    def test_bunker_cerrado_autorizable_y_autocierre_en_finally(self) -> None:
        from guarida_manager.web.server import ControladorWebGuarida

        with tempfile.TemporaryDirectory() as tmp:
            from guarida_manager.cache import GestorCache

            cache = GestorCache(ruta_base_datos=Path(tmp) / "cache.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache)
            try:
                est_c = ctrl.configurar_modo_bunker(modo="cerrado")
                self.assertEqual(est_c["modo"], "cerrado")
                self.assertTrue(est_c["cerrado"])
                with self.assertRaises(ValueError), ctrl.autorizar_accion_bunker("descarga prueba"):
                    pass

                est_a = ctrl.configurar_modo_bunker(modo="autorizable")
                self.assertEqual(est_a["modo"], "autorizable")
                self.assertTrue(est_a["cerrado"])
                self.assertTrue(est_a["autorizable"])

                # Sin autorizacion explicita exige permiso puntual
                with (
                    self.assertRaises(PermissionError) as ctx_err,
                    ctrl.autorizar_accion_bunker("descarga prueba", autorizado_explicito=False),
                ):
                    pass
                self.assertIn("AUTORIZACION_BUNKER_REQUERIDA", str(ctx_err.exception))

                # Con autorizacion explicita abre durante la accion y cierra en finally incluso ante excepcion
                estado_dentro = []
                with (
                    self.assertRaises(RuntimeError),
                    ctrl.autorizar_accion_bunker("descarga prueba", autorizado_explicito=True),
                ):
                    estado_dentro.append(ctrl.modo_bunker_cerrado)
                    estado_dentro.append(os.environ.get("GUARIDA_MODO_OFFLINE"))
                    raise RuntimeError("fallo simulado")

                self.assertEqual(estado_dentro, [False, "0"])
                self.assertTrue(ctrl.modo_bunker_cerrado)
                self.assertEqual(os.environ.get("GUARIDA_MODO_OFFLINE"), "1")
                self.assertEqual(ctrl.obtener_estado_bunker()["modo"], "autorizable")
            finally:
                ctrl.configurar_modo_bunker(modo="cerrado")


class TestOptimizacionP1YFlags(unittest.TestCase):
    """Valida flags de llama-server, proteccion CPU/KV y bloqueo preventivo de modelos no-llama."""

    def test_llama_server_config_construye_flags_moe_mmproj_y_verbosity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            modelo = Path(tmp) / "modelo.gguf"
            mmproj = Path(tmp) / "mmproj-modelo.gguf"
            binario = Path(tmp) / "llama-server.exe"
            modelo.write_bytes(b"GGUF")
            mmproj.write_bytes(b"GGUF")
            binario.write_bytes(b"MZ")

            cfg = LlamaServerConfig(
                modelo_path=modelo,
                binario_path=binario,
                parallel=1,
                log_verbosity=4,
                moe_cache_fit=True,
                mmproj_path=mmproj,
                n_gpu_layers=20,
                kv_cache_type="q8_0",
                flash_attn=True,
            )
            cmd = cfg.construir_comando()
            self.assertIn("-np", cmd)
            self.assertIn("-lv", cmd)
            self.assertIn("4", cmd)
            self.assertIn("--moe-cache-fit", cmd)
            self.assertIn("--mmproj", cmd)
            self.assertIn(str(mmproj), cmd)
            if os.name == "nt":
                self.assertNotIn("--mlock", cmd)

    def test_reconstruccion_desde_optima_restaura_moe_y_kv_type(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            modelo = Path(tmp) / "qwen-moe.gguf"
            binario = Path(tmp) / "llama-server.exe"
            modelo.write_bytes(b"GGUF")
            binario.write_bytes(b"MZ")
            optima = {
                "n_gpu_layers": 16,
                "ctx_size": 4096,
                "batch_size": 512,
                "ubatch_size": 256,
                "threads": 6,
                "kv_cache_tipo": "q8_0",
                "flash_attn": 1,
                "tok_s_medido": 18.5,
                "extra_args_json": (
                    '{"cpu_moe": true, "moe_cache_mib": 1024, "moe_cache_fit": true, '
                    '"kv_cache_type_v": "q8_0", "ctx_shift": true}'
                ),
            }
            info_hw = SimpleNamespace(
                tiene_aceleracion_gpu=True,
                gtt_disponible_gb=8.0,
                tipo_gpu_principal="NVIDIA",
                nucleos_fisicos=8,
            )
            cfg = LlamaServerConfig._construir_desde_optima(
                optima=optima,
                info_hw=info_hw,
                hilos=6,
                modelo_path=modelo,
                modelo_id="qwen-moe",
                binario_path=binario,
                port=8081,
                host="127.0.0.1",
                api_key=None,
            )
            self.assertTrue(cfg.cpu_moe)
            self.assertEqual(cfg.moe_cache_mib, 1024)
            self.assertTrue(cfg.moe_cache_fit)
            self.assertEqual(cfg.kv_cache_type, "q8_0")
            self.assertEqual(cfg.kv_cache_type_v, "q8_0")
            self.assertTrue(cfg.ctx_shift)


class TestSeguridadP2(unittest.TestCase):
    """Valida autoactualizador, path traversal, descargas, evaluador AST, KillSwitch y crypto."""

    def test_self_updater_protege_carpetas_case_insensitive_y_hace_rollback_en_sha1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            for ruta_mal in ("Datos/cache.db", "RUNTIME/python/python.exe", "../escape.py", "datos\\x.db"):
                with self.assertRaises(ValueError):
                    GestorActualizacionGuarida._validar_ruta_relativa_segura(ruta_mal, raiz)

            # Simular actualizacion con 2 archivos donde el 2o tiene SHA-1 corrupto -> rollback del 1o
            archivo1 = raiz / "src" / "uno.py"
            archivo1.parent.mkdir(parents=True, exist_ok=True)
            archivo1.write_text("ORIGINAL_1", encoding="utf-8")

            nuevo1 = b"NUEVO_1"
            sha1_ok = hashlib.sha1(f"blob {len(nuevo1)}\0".encode() + nuevo1).hexdigest()
            sha1_bad = "0" * 40

            def _fake_json(url: str, _t: float) -> dict:
                if "/compare/" in url:
                    return {
                        "files": [
                            {"filename": "src/uno.py", "status": "modified", "sha": sha1_ok},
                            {"filename": "src/dos.py", "status": "added", "sha": sha1_bad},
                        ]
                    }
                return {"sha": "b" * 40}

            def _fake_bytes(url: str, _t: float) -> bytes:
                return nuevo1 if url.endswith("uno.py") else b"CONTENIDO_ALTERADO"

            comp_falso = {
                "hay_actualizacion": True,
                "modo": "github_delta",
                "repo": "usuario/GuarIdA",
                "rama": "main",
                "sha_local": "a" * 40,
                "sha_remoto": "b" * 40,
                "version_actual": "aaaaaaa",
                "version_remota": "bbbbbbb",
                "archivos_cambiados": ["src/uno.py", "src/dos.py"],
            }
            with (
                mock.patch.object(
                    GestorActualizacionGuarida, "comprobar_actualizacion", return_value=comp_falso
                ),
                self.assertRaises(RuntimeError),
            ):
                GestorActualizacionGuarida.aplicar_actualizacion(
                    raiz_proyecto=raiz,
                    dir_datos=raiz / "datos",
                    fetch_json=_fake_json,
                    fetch_bytes=_fake_bytes,
                )

            # Verificar rollback completo
            self.assertEqual(archivo1.read_text(encoding="utf-8"), "ORIGINAL_1")
            self.assertFalse((raiz / "src" / "dos.py").exists())

    def test_path_traversal_rechazado_en_registro_y_descarga_modelos(self) -> None:
        with self.assertRaises(ValueError):
            BuscadorModelosRemotos.registrar_modelo_en_catalogo(
                {"id": "../malicioso", "repo_origen": "org/repo", "filename": "m.gguf"}
            )
        with self.assertRaises(ValueError):
            BuscadorModelosRemotos.registrar_modelo_en_catalogo(
                {"id": "ok-id", "repo_origen": "org/repo", "filename": "../../evil.gguf"}
            )

        with tempfile.TemporaryDirectory() as tmp:
            dm = DescargadorModelos(directorio_modelos=Path(tmp))
            modelo_malo = SimpleNamespace(
                id="ok-id",
                categoria="chat",
                formato="gguf",
                filename="../../escape.gguf",
                tamano_gb=0.1,
            )
            with self.assertRaises(ValueError):
                dm.descargar_modelo(modelo_malo)

    def test_descargador_seguro_rechaza_esquemas_no_https_y_symlinks_zip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                DescargadorSeguro.descargar_archivo(
                    url="file:///etc/passwd",
                    ruta_destino=Path(tmp) / "out.bin",
                    permitir_inseguro=True,
                )

            zip_path = Path(tmp) / "symlink.zip"
            with zipfile.ZipFile(zip_path, "w") as zf:
                zi = zipfile.ZipInfo("enlace_malo")
                zi.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(zi, "/etc/passwd")
            with self.assertRaises(ValueError):
                extraer_zip_seguro(zip_path, Path(tmp) / "dest")

    def test_evaluador_capacidades_factory_y_worker_orchestrator(self) -> None:
        hallazgos_os = EvaluadorCapacidades.analizar_codigo_ast("import os\ndef f(): return os.getcwd()\n")
        self.assertTrue(any("os" in h for h in hallazgos_os))
        hallazgos_imp = EvaluadorCapacidades.analizar_codigo_ast("import importlib\n")
        self.assertTrue(any("importlib" in h for h in hallazgos_imp))

        with tempfile.TemporaryDirectory() as tmp:
            reg = RegistroCapacidades()
            builder = ConstructorCapacidades(Path(tmp) / "caps", reg)
            cap_sin_tests = builder.construir_en_sandbox("sin_tests", "1.0.0", "def ok(): return 1\n")
            ev = EvaluadorCapacidades.evaluar(cap_sin_tests, registry=reg)
            self.assertFalse(ev.aprobado)
            self.assertTrue(any("test_capability.py" in h for h in ev.hallazgos))

            fab = GeneradorWrapperCLI(builder)
            with self.assertRaises(ValueError):
                fab.generar_wrapper("w1", "1.0.0", "ok'}) + __import__('os').system('calc') #")

            store = WorkerQueueStore(Path(tmp) / "w.db")
            orch = OrquestadorWorker(store=store, repo_root=Path(tmp) / "repo_ok")
            (Path(tmp) / "repo_ok").mkdir()
            (Path(tmp) / "fuera").mkdir()
            with self.assertRaises(PermissionError):
                orch._resolver_raiz_proyecto({"workspace_dir": str(Path(tmp) / "fuera")})

    def test_killswitch_cancela_mas_de_200_tareas_y_crypto_rechaza_clave_vacia(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = WorkerQueueStore(Path(tmp) / "ks.db")
            for i in range(215):
                store.encolar_tarea(
                    queue_type="proactive",
                    task_type="validate_docs",
                    requester_agent="test",
                    payload={"n": i},
                )
            ks = GestorKillSwitch(worker_store=store)
            res = ks.activar("prueba >200")
            self.assertEqual(res["tareas_worker_canceladas"], 215)
            self.assertEqual(len(store.listar_tareas(status="queued", limit=500)), 0)

        with self.assertRaises(ValueError):
            BovedaCriptograficaPostcuantica.cifrar_datos("secreto", "   ")


class TestRAGChatAgentesYLogsV2(unittest.TestCase):
    """Valida RAG vectorial int8/Python, compactacion KV, OrquestadorMultiAgente y recorte de logs v2."""

    def test_busqueda_hibrida_funciona_en_int8_y_valida_dimensiones(self) -> None:
        motor = MotorBusquedaHibrida(cuantizacion="int8")
        elementos = [
            {"id": "d1", "texto": "protocolo clinico neurologia", "vec": [1.0, 0.0, 0.0, 0.0]},
            {"id": "d2", "texto": "receta cocina pasta", "vec": [0.0, 1.0, 0.0, 0.0]},
        ]
        motor.indexar_elementos(
            elementos,
            obtener_texto=lambda e: e["texto"],
            obtener_vector=lambda e: e["vec"],
            obtener_id=lambda e: e["id"],
        )
        # Busqueda solo densa (peso_lexico=0) DEBE devolver d1 en modo int8
        res = motor.buscar_hibrido(
            consulta="irrelevante",
            vector_consulta=[0.99, 0.01, 0.0, 0.0],
            top_k=2,
            peso_denso=1.0,
            peso_lexico=0.0,
        )
        self.assertGreaterEqual(len(res), 1)
        self.assertEqual(res[0][0]["id"], "d1")

        # Dimension incompatible en IndiceVectorial lanza ValueError, y buscar_hibrido degrada a BM25 sin crash
        with self.assertRaises(ValueError):
            motor.indice_vec.consultar([1.0, 0.0], top_k=1)
        res_fallback = motor.buscar_hibrido(
            consulta="neurologia",
            vector_consulta=[1.0, 0.0],
            top_k=1,
            peso_denso=1.0,
            peso_lexico=1.0,
        )
        self.assertEqual(res_fallback[0][0]["id"], "d1")

    def test_compactacion_kv_expulsa_turnos_antiguos_cuando_excede_presupuesto(self) -> None:
        st = EstadoCacheSesion(session_id="s1")
        for i in range(10):
            st.historial_kv.append({"role": "user", "content": f"pregunta {i} " + ("x" * 600)})
            st.historial_kv.append({"role": "assistant", "content": f"respuesta {i} " + ("y" * 600)})
        self.assertEqual(len(st.historial_kv), 20)
        compactado = st.compactar_si_necesario(tokens_extra_est=400, ctx_size=2048, ratio_maximo=0.65)
        self.assertTrue(compactado)
        self.assertLess(len(st.historial_kv), 20)
        self.assertGreaterEqual(len(st.historial_kv), 2)

    def test_orquestador_diff_sin_git_detecta_secretos_y_conserva_parche_aprobado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo_sin_git"
            repo.mkdir()
            (repo / "calc.py").write_text("def suma(a, b):\n    return a - b\n", encoding="utf-8")
            (repo / "test_calc.py").write_text(
                "import unittest\nfrom calc import suma\n"
                "class T(unittest.TestCase):\n"
                "    def test_s(self):\n"
                "        self.assertEqual(suma(2, 3), 5)\n",
                encoding="utf-8",
            )
            parches_dir = Path(tmp) / "parches_guardados"

            # 1) Secreto sintético en sandbox sin Git debe ser rechazado por Reviewer
            orch = OrquestadorMultiAgente()
            prefijo_pat = "ghp_"
            pat_sintetico = prefijo_pat + ("123456" * 6)
            res_sec = orch.ejecutar_ciclo(
                repo_origen=repo,
                tarea="Arreglar suma",
                generar_parche_fn=lambda _t, _i, _fb: [
                    {"archivo": "calc.py", "contenido": f"VALOR = {pat_sintetico!r}\ndef suma(a, b):\n    return a + b\n"}
                ],
                comando_test=[sys.executable, "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
                max_iteraciones=1,
            )
            self.assertFalse(res_sec.exito)
            self.assertIsNotNone(res_sec.resultado_reviewer)
            hallazgos_rev = (
                res_sec.resultado_reviewer.get("hallazgos", [])
                if isinstance(res_sec.resultado_reviewer, dict)
                else res_sec.resultado_reviewer.hallazgos
            )
            self.assertTrue(any("secreto" in h.lower() for h in hallazgos_rev))

            # 2) Parche limpio aprobado debe exportarse y aplicarse si aplicar_cambios=True
            res_ok = orch.ejecutar_ciclo(
                repo_origen=repo,
                tarea="Arreglar suma",
                generar_parche_fn=lambda _t, _i, _fb: [
                    {"archivo": "calc.py", "contenido": "def suma(a, b):\n    return a + b\n"}
                ],
                comando_test=[sys.executable, "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
                max_iteraciones=1,
                aplicar_cambios=True,
                guardar_parche_dir=parches_dir,
            )
            self.assertTrue(res_ok.exito)
            self.assertIn("return a + b", (repo / "calc.py").read_text(encoding="utf-8"))
            self.assertTrue(any(parches_dir.glob("parche_*.diff")))

    def test_ventana_logs_v2_filtra_desde_sesion_v2_y_rechaza_categoria_invalida(self) -> None:
        from guarida_manager.web.servicios import log_windows as lw

        with self.assertRaises(ValueError):
            abrir_ventana_log("categoria_inexistente")
        with self.assertRaises(ValueError):
            lw.leer_cola_log("categoria_inexistente")

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            (tdp / "guarida.log").write_text(
                "2027-01-01 20:00:00 [INFO] [CHAT] Mensaje sesion previa\n"
                "2027-01-01 21:00:00 [INFO] === SESION GUARIDA v2_estricta ===\n"
                "2027-01-01 21:00:01 [INFO] [V2] Ejecutando escalera v2\n"
                "2027-01-01 21:00:02 [CRITICAL] Fallo critico prueba\n",
                encoding="utf-8",
            )
            with mock.patch.object(lw, "LOGS_DIR", tdp):
                cola_af = lw.leer_cola_log("afinamiento")
                self.assertTrue(cola_af["ok"])
                self.assertEqual(cola_af["origen"], "sesion_actual")
                self.assertTrue(any("[V2]" in ln for ln in cola_af["lineas"]))

                cola_err = lw.leer_cola_log("errores")
                self.assertTrue(any("[CRITICAL]" in ln for ln in cola_err["lineas"]))

                cola_chat = lw.leer_cola_log("chat")
                self.assertEqual(cola_chat["origen"], "historico_previo")
                self.assertTrue(any("[CHAT]" in ln for ln in cola_chat["lineas"]))

        if os.name == "nt":
            fake_proc = SimpleNamespace(pid=4242)
            with mock.patch("guarida_manager.web.servicios.log_windows.subprocess.Popen", return_value=fake_proc) as m_popen:
                res = abrir_ventana_log("afinamiento")
            self.assertTrue(res["ok"])
            cmd_args = m_popen.call_args[0][0]
            cmd_str = " ".join(cmd_args)
            self.assertIn("SESION GUARIDA v2_estricta", cmd_str)
            self.assertIn("-Encoding UTF8", cmd_str)
            self.assertTrue(m_popen.call_args[1].get("close_fds"))

        # Guard contra regresion ReferenceError infoMotor en Fase 2
        ruta_js = Path("src/guarida_manager/web/static/js/afinamiento_metricas.js")
        self.assertNotIn("infoMotor", ruta_js.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
