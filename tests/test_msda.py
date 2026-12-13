# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from guarida_manager.downloader.models import CatalogoModelos
from guarida_manager.msda import (
    CatalogoDinamicoMSDA,
    CicloDependenciasError,
    MotorMSDA,
    MotorPlantillasMSDA,
    NodoDependencia,
    PlantillaError,
    PuenteIntegracionMSDA,
    ReglaAutomatizacion,
)
from guarida_manager.msda.seed import aplicar_seeds_base
from guarida_manager.web.routes import msda as routes_msda
from guarida_manager.worker.queue_store import WorkerQueueStore


class TestMotorPlantillasMSDA(unittest.TestCase):
    def test_renderizado_seguro_y_tipos(self):
        tpl = "Rol: {{ rol }} | Temp: {{ temp }} | Max: {{ max_tokens }}"
        res = MotorPlantillasMSDA.renderizar(
            tpl,
            {"rol": "coder", "max_tokens": 512},
            valores_defecto={"temp": 0.2},
            tipos_variables={"rol": "str", "temp": "float", "max_tokens": "int"},
        )
        self.assertEqual(res, "Rol: coder | Temp: 0.2 | Max: 512")

    def test_rechaza_ssti_y_expresiones(self):
        for mala in ("{{ 1 + 1 }}", "{{ user.__class__ }}", "{{ cfg.clave }}", "{{ lista[0] }}"):
            with self.assertRaises(PlantillaError):
                MotorPlantillasMSDA.validar_y_extraer_placeholders(mala)

    def test_rechaza_faltantes_y_bool_como_int(self):
        with self.assertRaises(PlantillaError):
            MotorPlantillasMSDA.renderizar("Hola {{ nombre }}", {})
        with self.assertRaises(PlantillaError):
            MotorPlantillasMSDA.renderizar(
                "Tokens: {{ n }}",
                {"n": True},
                tipos_variables={"n": "int"},
            )


class TestMotorMSDAyDAG(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "msda_test.db"
        self.motor = MotorMSDA(ruta_db=self.db_path)
        self.motor.inicializar(aplicar_seeds=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_seed_idempotente_y_consulta_catalogo(self):
        roles = self.motor.listar_catalogo("roles")
        self.assertGreaterEqual(len(roles), 5)
        p0 = self.motor.obtener_plantilla("P0_base")
        self.assertIsNotNone(p0)
        self.assertEqual(p0.categoria, "prompt_madre")

        # Segunda ejecucion no debe re-sembrar
        segundo = aplicar_seeds_base(self.motor)
        self.assertFalse(any(segundo.values()))

    def test_catalogo_dinamico_bloques_1_a_4(self):
        cat = CatalogoDinamicoMSDA(self.motor)
        modelos = cat.listar_modelos()
        self.assertGreaterEqual(len(modelos), 56)
        self.assertEqual(len(modelos), len(CatalogoModelos.MODELOS))
        coders = cat.listar_modelos(categoria="coder", ram_max_gb=16.0)
        self.assertGreater(len(coders), 0)

        # Manifiestos, checksums y paquetes (Bloque 2)
        git_manifest = cat.obtener_manifiesto_herramienta("git")
        self.assertIsNotNone(git_manifest)
        self.assertIn("sha256_win_x64", git_manifest)
        self.assertIsNotNone(cat.obtener_checksum_llama("llama-b13132-bin-win-vulkan-x64.zip"))
        self.assertIn("fastapi==0.115.4", cat.obtener_paquetes_pip("fastapi"))

        # CAM (Bloque 3)
        perfiles_cam = cat.listar_perfiles_cam()
        self.assertEqual(len(perfiles_cam), 8)
        self.assertEqual(cat.obtener_mapeo_clasificador_cam().get("matematicas"), "precision")

        # Tuning y Ground Truth (Bloque 4)
        self.assertIsNotNone(cat.obtener_perfil_tuning("barrido", "estandar"))
        self.assertEqual(len(cat.listar_escenarios_tuning(especialidad="coder")), 5)
        self.assertEqual(len(cat.listar_casos_ground_truth()), 8)

        # DAG automatico sobre modelo sembrado
        eval_ok = self.motor.evaluar_dependencias(
            "modelo:qwen2.5-coder-7b-q5",
            ram_disponible_gb=16.0,
            disponibles={"modelo:qwen2.5-coder-7b-q5", "binario:llama-server"},
        )
        self.assertEqual(eval_ok.estado, "LISTO")
        eval_bajo = self.motor.evaluar_dependencias(
            "modelo:qwen2.5-coder-7b-q5",
            ram_disponible_gb=2.0,
            disponibles={"modelo:qwen2.5-coder-7b-q5", "binario:llama-server"},
        )
        self.assertEqual(eval_bajo.estado, "BLOQUEADO_HARDWARE")

    def test_catalogo_dinamico_bloques_5_a_7(self):
        cat = CatalogoDinamicoMSDA(self.motor)

        # Bloque 5: RAG Especialidades
        esps = cat.listar_especialidades_rag()
        self.assertEqual(len(esps), 3)
        psico = cat.obtener_especialidad_rag("psicologia_psiquiatria")
        self.assertIsNotNone(psico)
        self.assertFalse(psico["requiere_pais"])

        # Alta dinamica de una nueva especialidad sin editar codigo
        cat.registrar_especialidad_rag(
            {
                "especialidad": "arquitectura",
                "nombre_legible": "Arquitectura y Normativa Tecnica",
                "requiere_pais": True,
                "principio_curacion": "Solo codigo tecnico vigente.",
                "fuentes_admitidas": ["CTE"],
                "patrones_desestimados": ["norma derogada"],
                "motivo_desestimacion": "Norma sin vigencia.",
            }
        )
        self.assertEqual(len(cat.listar_especialidades_rag()), 4)

        # Bloque 6: Lexicones y plantilla de informe clinico
        self.assertEqual(len(cat.listar_lexicones_clinicos()), 11)
        tristeza = cat.obtener_lexicon_clinico("palabras_tristeza_anhedonia")
        self.assertIn("tristeza", tristeza)
        informe = self.motor.renderizar_plantilla(
            "informe_clinico_base",
            {
                "paciente_pseudonimo": "PAC-001",
                "fecha_sesion": "2026-12-13",
                "valencia_afectiva": "-0.25",
                "resumen_hallazgos": "Marcadores leves de rumiacion.",
                "diagnostico_diferencial": "Descartar hipotiroidismo.",
                "plan_conductual": "Activacion conductual gradual.",
            },
        )
        self.assertIn("PAC-001", informe)
        self.assertIn("Activacion conductual gradual.", informe)

        # Bloque 7: Politicas y flujos multi-agente
        politica = cat.obtener_politica_agentes()
        self.assertIn(".env", politica["patrones_archivo_prohibido"])
        self.assertIn(".gguf", politica["extensiones_prohibidas"])
        flujo = cat.obtener_flujo_agentes()
        self.assertEqual([p["rol"] for p in flujo["pasos"]], ["coder", "tester", "reviewer"])

    def test_bloque8_ui_puente_opencode_y_rutas_http(self):
        cat = CatalogoDinamicoMSDA(self.motor)
        fases = cat.listar_fases_ui()
        self.assertEqual(len(fases), 10)
        self.assertEqual(fases[0]["id"], "fase_1_hardware")

        panel = self.motor.renderizar_plantilla(
            "ui_panel_fase",
            {"fase_id": "fase_1_hardware", "orden": 1, "titulo": "Hardware", "estado": "LISTO"},
        )
        self.assertIn('data-phase="fase_1_hardware"', panel)

        # Puente MSDA -> Worker + OpenCode
        worker_db = Path(self.tmp.name) / "worker_msda4.db"
        queue = WorkerQueueStore(db_path=worker_db)
        opencode_cfg = Path(self.tmp.name) / "opencode.json"
        puente = PuenteIntegracionMSDA(self.motor, queue_store=queue, ruta_opencode=opencode_cfg)

        puente.notificar_bunker_abierto()
        tareas = queue.listar_tareas()
        self.assertTrue(any(t["task_type"] == "check_git_changes" for t in tareas))

        puente.notificar_modelo_activado("qwen2.5-coder-7b-q5", ctx_size=8192)
        self.assertTrue(opencode_cfg.is_file())
        cfg_data = json.loads(opencode_cfg.read_text(encoding="utf-8"))
        self.assertIn("guarida", cfg_data.get("provider", cfg_data.get("providers", {})))

        # Rutas HTTP /api/msda/*
        respuestas = []

        class _FakeControlador:
            motor_msda = self.motor

        class _FakeHandler:
            controlador = _FakeControlador()

            @staticmethod
            def _enviar_json(status, payload):
                respuestas.append((int(status), payload))

        self.assertTrue(routes_msda.manejar_get(_FakeHandler, "/api/msda/health", {}))
        self.assertEqual(respuestas[-1][0], 200)
        self.assertTrue(routes_msda.manejar_get(_FakeHandler, "/api/msda/ui/fases", {}))
        self.assertEqual(len(respuestas[-1][1]["fases"]), 10)
        self.assertTrue(
            routes_msda.manejar_post(
                _FakeHandler,
                "/api/msda/plantillas/render",
                {"plantilla_id": "ui_panel_fase", "contexto": {"fase_id": "f1", "orden": 1, "titulo": "T", "estado": "OK"}},
            )
        )
        self.assertEqual(respuestas[-1][0], 200)
        self.assertTrue(
            routes_msda.manejar_post(
                _FakeHandler,
                "/api/msda/plantillas/render",
                {"plantilla_id": "ui_panel_fase", "contexto": {}},
            )
        )
        self.assertEqual(respuestas[-1][0], 400)

    def test_deteccion_manipulacion_sha256_en_catalogo(self):
        self.motor.registrar_item_catalogo("modelos", "m1", {"ram_minima_gb": 4.0})
        item = self.motor.obtener_item_catalogo("modelos", "m1")
        self.assertEqual(item["datos"]["ram_minima_gb"], 4.0)

        conn = sqlite3.connect(str(self.db_path))
        conn.execute(
            "UPDATE msda_catalogos SET datos_json = ? WHERE categoria = 'modelos' AND item_id = 'm1'",
            ('{"ram_minima_gb": 99.0}',),
        )
        conn.commit()
        conn.close()

        with self.assertRaises(ValueError):
            self.motor.obtener_item_catalogo("modelos", "m1", verificar_integridad=True)

    def test_dag_dependencias_ciclos_hardware_y_opcionales(self):
        self.motor.registrar_nodo_dependencia(
            NodoDependencia("bin_llama", "binario", "llama-server", sha256_esperado="abc123")
        )
        self.motor.registrar_nodo_dependencia(
            NodoDependencia("mod_7b", "modelo", "Qwen 7B", requiere_ram_gb=8.0)
        )
        self.motor.registrar_nodo_dependencia(
            NodoDependencia("pack_opc", "pack_rag", "Pack Opcional")
        )
        self.motor.registrar_nodo_dependencia(
            NodoDependencia("perfil_coder", "perfil", "Perfil Coder")
        )

        self.motor.agregar_dependencia("perfil_coder", "mod_7b")
        self.motor.agregar_dependencia("mod_7b", "bin_llama")
        self.motor.agregar_dependencia("perfil_coder", "pack_opc", es_opcional=True)

        # Ciclo directo o transitivo debe fallar
        with self.assertRaises(CicloDependenciasError):
            self.motor.agregar_dependencia("bin_llama", "perfil_coder")

        # Caso LISTO degradando opcional faltante
        ok = self.motor.evaluar_dependencias(
            "perfil_coder",
            ram_disponible_gb=16.0,
            disponibles={"perfil_coder", "mod_7b", "bin_llama"},
            hashes_actuales={"bin_llama": "abc123"},
        )
        self.assertEqual(ok.estado, "LISTO")
        self.assertEqual(ok.orden_resolucion[:2], ["bin_llama", "mod_7b"])
        self.assertEqual(ok.opcionales_faltantes, ["pack_opc"])

        # RAM insuficiente
        bajo_ram = self.motor.evaluar_dependencias(
            "perfil_coder",
            ram_disponible_gb=4.0,
            disponibles={"perfil_coder", "mod_7b", "bin_llama", "pack_opc"},
        )
        self.assertEqual(bajo_ram.estado, "BLOQUEADO_HARDWARE")

        # Hash invalido
        mal_hash = self.motor.evaluar_dependencias(
            "perfil_coder",
            ram_disponible_gb=16.0,
            disponibles={"perfil_coder", "mod_7b", "bin_llama"},
            hashes_actuales={"bin_llama": "corrupto"},
        )
        self.assertEqual(mal_hash.estado, "HASH_INVALIDO")

    def test_sincronizacion_y_automatizacion_con_worker(self):
        worker_db = Path(self.tmp.name) / "worker_test.db"
        queue = WorkerQueueStore(db_path=worker_db)
        self.motor.automatizador.vincular_queue_store(queue)

        recibidos = []
        self.motor.sincronizador.suscribir("catalogo.*", lambda ev: recibidos.append(ev.entidad_id))

        manejador_calls = []
        self.motor.automatizador.registrar_manejador(
            "invalidar_cache_cam", lambda ev, r: manejador_calls.append(ev.tipo_evento)
        )
        self.motor.registrar_regla_automatizacion(
            ReglaAutomatizacion(
                regla_id="regla_cam",
                evento_patron="catalogo.*",
                accion="invalidar_cache_cam",
                prioridad=1,
            )
        )
        self.motor.registrar_regla_automatizacion(
            ReglaAutomatizacion(
                regla_id="regla_worker_docs",
                evento_patron="catalogo.*",
                accion="worker:validate_documentation",
                prioridad=2,
            )
        )

        self.motor.registrar_item_catalogo("modelos", "qwen-test", {"ctx": 4096})
        self.assertEqual(recibidos, ["modelos:qwen-test"])
        self.assertEqual(manejador_calls, ["catalogo.actualizado"])
        self.assertEqual(self.motor.sincronizador.etag_dominio("catalogo"), 1)

        tareas = queue.listar_tareas()
        self.assertEqual(len(tareas), 1)
        self.assertEqual(tareas[0]["task_type"], "validate_documentation")
        self.assertEqual(tareas[0]["requester_agent"], "msda")


if __name__ == "__main__":
    unittest.main()
