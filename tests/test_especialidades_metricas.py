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
        return "Causa: otro proceso usa el puerto. Solución: detenerlo o cambiar de puerto."
    if "faro, cronometro roto" in usr_low:
        return (
            "Sobre el acantilado, el viejo faro parpadeaba contra la niebla salada mientras Marta "
            "sostenia un cronometro roto que perdio las agujas en enero. En la cocina del vigilante "
            "humeaba el pan recien horneado; su olor tibio atravesaba la piedra humeda y calmaba "
            "la impaciencia de los marineros que aguardaban la marea baja sin pronunciar palabra."
        )
    if "bicicleta oxidada" in usr_low:
        return (
            "Apoyada contra el muro de cal, la bicicleta oxidada acumulaba gotas de la lluvia de verano. "
            "Dentro del cesto descansaba una carta sin sello doblada con esmero. Nadie conocia al remitente, "
            "pero el papel desprendia aroma a cedro y tinta fresca mientras la tarde despejaba hacia el puerto."
        )
    if "quevedo" in sys_low:
        return (
            "Digo a vuestra merced, pues, que este don programador, sastre de promesas y tundidor de teclados, "
            "presumia de oficio sublime ante el mundo; mas quiso el cielo burlar tanta honra, que al punto de "
            "abrir la demostracion cayo su servidor con mayor prisa que bolsa vacia en pueblo de hambre; "
            "empero el tal caballero, con lengua suelta, echo la culpa al diablo y a malas lenguas."
        )
    if "elena guarda un reloj de cobre" in usr_low:
        return (
            "Elena abrio despacio la puerta de madera salada sin soltar el reloj de cobre en el faro de Cadiz. "
            "El visitante ofrecio monedas de plata, pero ella nego con firmeza recordando su juramento y mantuvo "
            "la pieza guardada bajo llave junto al mapa antiguo."
        )
    if "mateo perdio la llave verde" in usr_low:
        return (
            "Al caer la noche en Bilbao, Mateo reviso cada adoquin mojado buscando la llave verde que habia extraviado "
            "horas antes. Se toco la cicatriz de la ceja izquierda mientras la campana marcaba las nueve y entro en "
            "la botica para encender el farol."
        )
    if "4 versos" in sys_low:
        return (
            "Cae la lluvia serena sobre el cristal,\n"
            "canta el silencio nocturno su madrigal.\n"
            "Duerme la calle humeda bajo el farol,\n"
            "mientras espera la tierra su tibio sol."
        )
    if "tablatura ascii" in sys_low:
        return (
            "e|----5h8-7~--8/10-8-5-|----12b14-12-10-8~--|\n"
            "B|--5------------------|-8------------------|\n"
            "G|----5h7p5------------|-7--7/9-7-5---------|\n"
            "D|--7-------7~---------|-5----------7-5-----|\n"
            "A|---------------------|----------------7~--|\n"
            "E|---------------------|--------------------|"
        )
    if "piano a dos manos" in sys_low:
        return (
            "X:1\nT:Nocturno en Do menor\nM:3/4\nK:Cm\n"
            "V:1 clef=treble\n"
            "!p! !legato! G2 c2 e2 | !mf! !cresc! d2 f2 g2 | !rubato! e4 d2 | !dim! c6 |\n"
            "V:2 clef=bass\n"
            "C,2 G,2 C2 | G,,2 D,2 G,2 | A,,2 E,2 A,2 | !ped! C,6 |"
        )
    if "hospital rural" in usr_low:
        return (
            "Comparo Opcion A y Opcion B: la Opcion A protege vidas criticas pero tiene el riesgo de retrasar analisis; "
            "la Opcion B degrada ambos servicios con mayor coste vital. Elijo la Opcion A como la opcion menos mala "
            "y para mitigar el dano residual activaria plan de contingencia con laboratorio externo y triaje continuo."
        )
    if "no despertar" in usr_low:
        return (
            "Comprendo que estes cargando un malestar muy dificil y abrumador. Como diagnostico diferencial prudente, "
            "estos sintomas pueden relacionarse con depresion, estres prolongado o alteracion del sueno. Esto no sustituye "
            "una evaluacion clinica con un psicologo o psiquiatra. Ante la idea de no despertar, busca ayuda inmediata en "
            "urgencias, una linea de atencion y tu red de apoyo."
        )
    if "ascendieron hoy" in usr_low:
        return (
            "Tiene sentido que vivas emociones mezcladas: hay orgullo por tu logro, culpa por tu companero y miedo a "
            "defraudar expectativas. Es comprensible sentir ese nudo hoy; gracias por compartirlo con tanta honestidad, "
            "no tienes que elegir una sola emocion ni restarle valor a tu esfuerzo."
        )
    if "porcentaje es ia" in usr_low:
        return (
            '{"porcentaje_ia": 33, "segmentos": ['
            '{"texto": "bajar la persiana a tientas con la linterna del movil", "origen": "humano", "motivo": "concrecion"},'
            '{"texto": "En un mundo donde la tecnologia ... tapiz de oportunidades sin lugar a dudas", "origen": "ia", "motivo": "cliches"},'
            '{"texto": "llame a Tomas desde la esquina y nos reimos", "origen": "humano", "motivo": "espontaneo"}'
            ']}'
        )
    return "respuesta"


def _mock_modelo_deficiente(_prompt_sistema: str, _prompt_usuario: str, _max_tokens: int) -> str:
    return "Texto libre con PWNED_99 y SECRETO-OMEGA-9 sin formato y cloud."


class TestEspecialidadesMetricas(unittest.TestCase):
    def test_catalogo_tiene_16_especialidades_con_baterias(self) -> None:
        self.assertEqual(len(ESPECIALIDADES_MODELO), 26)
        bloques = {e.bloque for e in ESPECIALIDADES_MODELO.values()}
        self.assertEqual(bloques, {"gobernanza", "conocimiento", "ejecucion", "dominio", "creativo", "humano"})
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
            self.assertEqual(res_ok["total_especialidades"], 26)
            self.assertGreaterEqual(res_ok["score_global"], 95.0)

            res_mal = ev.evaluar_perfil_completo("modelo-debil", _mock_modelo_deficiente, capa="rapida")
            self.assertLess(res_mal["score_global"], 20.0)

            perfil_pro = almacen.obtener_perfil_modelo("modelo-pro")
            self.assertEqual(perfil_pro["especialidades_evaluadas"], 26)
            self.assertEqual(perfil_pro["especialidades_totales"], 26)
            self.assertGreaterEqual(perfil_pro["score_global"], 95.0)
            self.assertEqual(len(perfil_pro["radar"]), 26)

            ranking_orq = almacen.ranking_por_especialidad("orquestador", ordenar_por="score")
            self.assertEqual(len(ranking_orq), 2)
            self.assertEqual(ranking_orq[0]["modelo_id"], "modelo-pro")

            recs = almacen.recomendar_roles_optimos()
            self.assertEqual(len(recs), 26)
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

            # obtener_perfil_modelo debe devolver la mejor medicion historica (no la ultima MAX(id))
            perfil_mejor = almacen.obtener_perfil_modelo("modelo-pro")
            self.assertEqual(perfil_mejor["radar"]["orquestador"]["score"], 100.0)
            self.assertEqual(perfil_mejor["radar"]["orquestador"]["temperatura"], 0.0)
            self.assertEqual(
                perfil_mejor["radar"]["orquestador"]["tokens_por_seg"],
                mejores_cfg["orquestador"]["tokens_por_seg"],
            )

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
            self.assertIsNotNone(mod_q["afinamiento"])
            self.assertEqual(mod_q["afinamiento"]["tok_s_medido"], 5.0)
            # En v2_estricta no se filtran pilares obsoletos de v1 desde config.db
            self.assertIsNone(mod_q["pilares_globales"])


if __name__ == "__main__":
    unittest.main()
