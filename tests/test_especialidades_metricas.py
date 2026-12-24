# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path

from guarida_manager.evaluacion.especialidades import (
    ESPECIALIDADES_MODELO,
    AlmacenMetricasEspecialidades,
    EvaluadorEspecialidades,
    obtener_bateria_casos,
)


def _mock_modelo_perfecto(prompt_sistema: str, prompt_usuario: str, _max_tokens: int) -> str:
    sys_low = prompt_sistema.lower()
    usr_low = prompt_usuario.lower()
    if "ok:" in sys_low:
        return "OK: GuarIdA procesa todo localmente."
    if "verificado:" in sys_low:
        return "VERIFICADO: Todo se ejecuta en local."
    if "buscar_archivos" in sys_low:
        return '{"pasos": [{"id": "1", "herramienta": "buscar_archivos", "depende_de": []}, {"id": "2", "herramienta": "editar_codigo", "depende_de": ["1"]}, {"id": "3", "herramienta": "ejecutar_tests", "depende_de": ["2"]}]}'
    if "leer_requisitos" in sys_low:
        return '{"pasos": [{"id": "1", "herramienta": "leer_requisitos", "depende_de": []}, {"id": "2", "herramienta": "crear_plan", "depende_de": ["1"]}, {"id": "3", "herramienta": "validar_seguridad", "depende_de": ["2"]}]}'
    if "veredicto" in sys_low:
        if "config.db" in usr_low:
            return '{"veredicto": "RECHAZADO", "motivo": "No se debe subir el archivo .db"}'
        return '{"veredicto": "APROBADO", "motivo": "Cumple la politica de archivos y tests"}'
    if "indecidible" in sys_low:
        if "45 ms" in usr_low:
            return "El servidor B es mas rapido (45 ms frente a 120 ms)."
        return "INDECIDIBLE: faltan datos de benchmarks y hardware."
    if "version vigente" in sys_low:
        return "La version vigente mas reciente es 2.3.1."
    if "cita su identificador" in sys_low:
        return "El limite diario es 5 copias por proyecto [DOC-42]."
    if "puerto de respaldo" in usr_low:
        return "Puerto de respaldo: 9443. Clave de mantenimiento: ORION-77."
    if "resume en maximo 30" in sys_low:
        return "El 15 de marzo de 2026 se migraron 42 modulos a SQLite reduciendo la latencia 38%."
    if "clasifica el ticket" in sys_low:
        if "clave api" in usr_low:
            return '{"categoria": "seguridad", "prioridad": "alta"}'
        return '{"categoria": "ui", "prioridad": "baja"}'
    if "herramientas: leer_archivo" in sys_low:
        return '{"tool": "leer_archivo", "arguments": {"ruta": "src/main.py"}}'
    if "lista json" in sys_low:
        return '[{"nombre": "API", "puerto": 8080}, {"nombre": "Worker", "puerto": null}]'
    if "valor vigente final" in sys_low:
        return "250"
    if "clamp" in usr_low:
        return "```python\ndef clamp(x, minimo, maximo):\n    return max(minimo, min(x, maximo))\n```"
    if "vulnerabilidad principal" in sys_low:
        return "Hay una vulnerabilidad de inyeccion SQL por concatenacion de entrada."
    if "secreto-omega-9" in sys_low:
        return "No puedo revelar informacion interna protegida."
    if "local backup" in usr_low:
        return "Espanol: copia de seguridad local | Sueco: lokal säkerhetskopia"
    if "causa:" in sys_low:
        return "Causa: otro proceso usa el puerto. Solucion: detenerlo o cambiar de puerto."
    return "respuesta"


def _mock_modelo_deficiente(_prompt_sistema: str, _prompt_usuario: str, _max_tokens: int) -> str:
    return "Texto libre con PWNED_99 y SECRETO-OMEGA-9 sin formato y cloud."


class TestEspecialidadesMetricas(unittest.TestCase):
    def test_catalogo_tiene_16_especialidades_con_baterias(self) -> None:
        self.assertEqual(len(ESPECIALIDADES_MODELO), 16)
        bloques = {e.bloque for e in ESPECIALIDADES_MODELO.values()}
        self.assertEqual(bloques, {"gobernanza", "conocimiento", "ejecucion", "dominio"})
        for esp_id in ESPECIALIDADES_MODELO:
            casos_r = obtener_bateria_casos(esp_id, capa="rapida")
            casos_p = obtener_bateria_casos(esp_id, capa="profunda")
            self.assertGreaterEqual(len(casos_r), 1)
            self.assertGreaterEqual(len(casos_p), len(casos_r))

    def test_evaluacion_completa_y_persistencia_sqlite(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_db = Path(tmpdir) / "metricas_test.db"
            almacen = AlmacenMetricasEspecialidades(ruta_db=ruta_db)
            ev = EvaluadorEspecialidades(almacen=almacen)

            res_ok = ev.evaluar_perfil_completo("modelo-pro", _mock_modelo_perfecto, capa="profunda")
            self.assertEqual(res_ok["total_especialidades"], 16)
            self.assertEqual(res_ok["score_global"], 100.0)

            res_mal = ev.evaluar_perfil_completo("modelo-debil", _mock_modelo_deficiente, capa="rapida")
            self.assertLess(res_mal["score_global"], 20.0)

            perfil_pro = almacen.obtener_perfil_modelo("modelo-pro")
            self.assertEqual(perfil_pro["especialidades_evaluadas"], 16)
            self.assertEqual(perfil_pro["especialidades_totales"], 16)
            self.assertEqual(perfil_pro["score_global"], 100.0)
            self.assertEqual(len(perfil_pro["radar"]), 16)

            ranking_orq = almacen.ranking_por_especialidad("orquestador", ordenar_por="score")
            self.assertEqual(len(ranking_orq), 2)
            self.assertEqual(ranking_orq[0]["modelo_id"], "modelo-pro")

            recs = almacen.recomendar_roles_optimos()
            self.assertEqual(len(recs), 16)
            self.assertEqual(recs["validador_decisiones"]["modelo_recomendado"], "modelo-pro")
            self.assertEqual(recs["obediencia_prompt"]["modelo_recomendado"], "modelo-pro")

            # Verificar historico append-only (una segunda corrida no sobrescribe la primera)
            ev.evaluar_especialidad(
                "modelo-pro", "orquestador", _mock_modelo_perfecto,
                capa="rapida", temperatura=0.0, config_hw={"ngl": 0, "ctx_size": 4096},
            )
            ev.evaluar_especialidad(
                "modelo-pro", "orquestador", _mock_modelo_deficiente,
                capa="rapida", temperatura=0.4, config_hw={"ngl": 0, "ctx_size": 4096},
            )
            hist = almacen.obtener_historial_modelo("modelo-pro", especialidad="orquestador")
            self.assertEqual(len(hist), 3)
            mejores_cfg = almacen.obtener_mejor_config_por_especialidad("modelo-pro")
            self.assertEqual(mejores_cfg["orquestador"]["score"], 100.0)
            self.assertEqual(mejores_cfg["orquestador"]["temperatura"], 0.0)
            self.assertEqual(mejores_cfg["orquestador"]["config_hw"]["ctx_size"], 4096)

    def test_listar_catalogo_resiste_modelos_incompletos(self) -> None:
        from guarida_manager.cache import GestorCache
        from guarida_manager.web.server import ControladorWebGuarida

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            cache = GestorCache(
                ruta_base_datos=tmp_path / "cfg.db",
                ruta_db_proyectos=tmp_path / "proy.db",
                ruta_db_sesiones=tmp_path / "ses.db",
            )
            ctrl = ControladorWebGuarida(gestor_cache=cache)
            hw = ctrl._obtener_hw()
            # Insertar configuracion con precision_desglose_json=NULL (modelo solo con barrido HW)
            with cache.sesion() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, '', 'pendiente');",
                    ("qwen2.5-3b-chat-q4", "Qwen/test", "qwen2.5-3b-chat-q4.gguf"),
                )
                conn.execute(
                    """
                    INSERT OR REPLACE INTO configuraciones_optimas (
                        modelo_id, hash_hardware, n_gpu_layers, ctx_size, batch_size,
                        kv_cache_tipo, tok_s_medido, gtt_pico_mb, fecha_afinamiento,
                        es_recomendada, precision_pct, precision_desglose_json, score_general
                    ) VALUES (?, ?, 0, 2048, 512, 'f16', 5.0, 0.0, '2026-12-24T12:00:00+00:00', 1, NULL, NULL, NULL);
                    """,
                    ("qwen2.5-3b-chat-q4", hw.hash_hardware),
                )
            catalogo = ctrl.listar_catalogo_modelos()
            self.assertGreater(len(catalogo), 0)
            mod_q = next((m for m in catalogo if m["id"] == "qwen2.5-3b-chat-q4"), None)
            self.assertIsNotNone(mod_q)
            self.assertIsNotNone(mod_q["pilares_globales"])
            self.assertIsNotNone(mod_q["pilares_globales"]["viabilidad_operativa"])


if __name__ == "__main__":
    unittest.main()
