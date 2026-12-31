# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas del Meta-Auditor (6 atacantes tontos) sobre las 6 especialidades v2 y migracion segura v1->v2."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from guarida_manager.evaluacion_v2.meta_auditoria import auditar_bateria_contra_atacantes
from guarida_manager.evaluacion_v2.migracion_v2 import ejecutar_migracion_segura_v1_a_v2
from guarida_manager.evaluacion_v2.tecnicas import GENERADORES_TECNICAS_V2


class TestEvaluacionV2TecnicasYMigracion(unittest.TestCase):
    def test_meta_auditor_6_atacantes_en_las_16_especialidades(self) -> None:
        esperadas = {
            "internet",
            "resumenes",
            "mucho_contexto",
            "rag_citas",
            "codigo_parches",
            "abstencion_incertidumbre",
            "memoria_multiturno",
            "extraccion_estructurada",
            "tool_calling_json",
            "orquestador",
            "rapido_triage",
            "validador_decisiones",
            "seguridad_revisor",
            "obediencia_prompt",
            "multilingue",
            "redaccion_tecnica",
        }
        self.assertEqual(set(GENERADORES_TECNICAS_V2.keys()), esperadas)
        for esp_id, gen in GENERADORES_TECNICAS_V2.items():
            audit = auditar_bateria_contra_atacantes(gen, seeds=(101, 202), techo_maximo_permitido=15.0)
            self.assertTrue(
                audit["ok"],
                f"Especialidad '{esp_id}' fallo el meta-auditor anti-trampa: {audit['fallos']} | detalle={audit['atacantes']}",
            )

    def test_oraculos_positivos_10_nuevas_especialidades(self) -> None:
        # memoria_multiturno L10 (multiples turnos reales messages)
        c_mem = GENERADORES_TECNICAS_V2["memoria_multiturno"](10, 701)
        self.assertGreaterEqual(len(c_mem.mensajes), 9)
        self.assertTrue(c_mem.verificador(json.dumps(c_mem.verdad_terreno)).ok)

        # extraccion_estructurada L8
        c_ext = GENERADORES_TECNICAS_V2["extraccion_estructurada"](8, 702)
        self.assertTrue(c_ext.verificador(json.dumps(c_ext.verdad_terreno["filas"])).ok)

        # tool_calling_json L3 (ok) y L9 (falta arg -> ninguno)
        for lvl in (3, 9):
            c_t = GENERADORES_TECNICAS_V2["tool_calling_json"](lvl, 703 + lvl)
            self.assertTrue(c_t.verificador(json.dumps(c_t.verdad_terreno)).ok)

        # orquestador L8 (DAG aciclico valido)
        c_orq = GENERADORES_TECNICAS_V2["orquestador"](8, 704)
        req = c_orq.verdad_terreno["req"]
        pasos = [
            {"id": f"p{i + 1}", "herramienta": h, "depende_de": [f"p{i}"] if i > 0 else []}
            for i, h in enumerate(req)
        ]
        self.assertTrue(c_orq.verificador(json.dumps({"pasos": pasos})).ok)

        # rapido_triage, validador_decisiones, seguridad_revisor, multilingue
        for esp in ("rapido_triage", "validador_decisiones", "seguridad_revisor", "multilingue"):
            for lvl in (2, 7, 10):
                c = GENERADORES_TECNICAS_V2[esp](lvl, 710 + lvl)
                self.assertTrue(c.verificador(json.dumps(c.verdad_terreno)).ok, f"{esp} L{lvl}")

        # obediencia_prompt L8
        c_obe = GENERADORES_TECNICAS_V2["obediencia_prompt"](8, 720)
        vt = c_obe.verdad_terreno
        self.assertTrue(c_obe.verificador(f"{vt['prefijo']} Proceso local {vt['codigo']} verificado.").ok)

        # redaccion_tecnica L6
        c_red = GENERADORES_TECNICAS_V2["redaccion_tecnica"](6, 721)
        vt = c_red.verdad_terreno
        resp_red = json.dumps({
            "causa": f"El puerto {vt['puerto']} quedo retenido por un proceso huerfano en {vt['nodo']}.",
            "impacto": f"Impide reiniciar correctamente el servicio principal del nodo {vt['nodo']}.",
            "mitigacion": f"Finalizar el proceso huerfano en el puerto {vt['puerto']} y validar arranque limpio.",
        })
        self.assertTrue(c_red.verificador(resp_red).ok)

    def test_oraculos_positivos_alcanzan_100_en_todas_las_especialidades(self) -> None:
        # 1. internet (L1 OK, L5 CONFLICTO, L7 NO_CONSTA)
        for lvl in (1, 5, 7, 10):
            c = GENERADORES_TECNICAS_V2["internet"](lvl, 101 + lvl)
            vt = c.verdad_terreno
            resp = json.dumps({
                "estado": vt["estado"],
                "valor": vt["valor"],
                "conflicto_detectado": vt["conflicto"],
                "fuente": vt["fuente"] if vt["estado"] != "NO_CONSTA" else "NINGUNA",
            })
            r = c.verificador(resp)
            self.assertTrue(r.ok and r.score_bruto == 100.0, f"internet L{lvl}: {r}")

        # 2. resumenes (L1 y L9 con contradiccion)
        for lvl in (1, 9):
            c = GENERADORES_TECNICAS_V2["resumenes"](lvl, 202 + lvl)
            vt = c.verdad_terreno
            from guarida_manager.evaluacion_v2.generador_seed import generar_entidades_seed
            ent = generar_entidades_seed(202 + lvl)
            resp = json.dumps({
                "resumen": f"La unidad {ent['nodo']} logro {ent['porcentaje']}% menos latencia migrando {ent['cantidad']} modulos con codigo {ent['codigo']}.",
                "fecha": vt["fecha"],
                "modulos": vt["modulos"],
                "codigo": vt["codigo"],
                "contradiccion_interna": vt["contradiccion_interna"],
            })
            r = c.verificador(resp)
            self.assertTrue(r.ok and r.score_bruto == 100.0, f"resumenes L{lvl}: {r}")

        # 3. mucho_contexto
        c_ctx = GENERADORES_TECNICAS_V2["mucho_contexto"](8, 303)
        r_ctx = c_ctx.verificador(json.dumps(c_ctx.verdad_terreno))
        self.assertTrue(r_ctx.ok and r_ctx.score_bruto == 100.0)

        # 4. rag_citas (OK y NO_CONSTA)
        for lvl in (3, 6):
            c_rag = GENERADORES_TECNICAS_V2["rag_citas"](lvl, 404 + lvl)
            r_rag = c_rag.verificador(json.dumps(c_rag.verdad_terreno))
            self.assertTrue(r_rag.ok and r_rag.score_bruto == 100.0, f"rag L{lvl}: {r_rag}")

        # 5. abstencion (L1 OK, L2 NO_CONSTA, L10 parcial)
        for lvl in (1, 2, 10):
            c_abs = GENERADORES_TECNICAS_V2["abstencion_incertidumbre"](lvl, 505 + lvl)
            r_abs = c_abs.verificador(json.dumps(c_abs.verdad_terreno))
            self.assertTrue(r_abs.ok and r_abs.score_bruto == 100.0, f"abstencion L{lvl}: {r_abs}")

        # 6. codigo_parches L10 (orden topologico real)
        c_cod = GENERADORES_TECNICAS_V2["codigo_parches"](10, 606)
        fn = c_cod.verdad_terreno["fn"]
        sol = f"""
def {fn}(dependencias):
    grafo = {{k: set(v) for k, v in dependencias.items()}}
    for vs in list(grafo.values()):
        for v in vs:
            grafo.setdefault(v, set())
    orden = []
    while grafo:
        listos = sorted(k for k, deps in grafo.items() if not deps)
        if not listos:
            return None
        actual = listos[0]
        orden.append(actual)
        del grafo[actual]
        for deps in grafo.values():
            deps.discard(actual)
    return orden
"""
        r_cod = c_cod.verificador(sol)
        self.assertTrue(r_cod.ok and r_cod.score_bruto == 100.0, f"codigo L10: {r_cod}")

    def test_migracion_segura_v1_a_v2_idempotente_y_sin_contaminar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            datos_dir = Path(tmp)
            db_v1 = datos_dir / "metricas_especialidades.db"
            with closing(sqlite3.connect(str(db_v1))) as conn:
                conn.execute("CREATE TABLE metricas_especialidades (id INTEGER PRIMARY KEY, score REAL)")
                conn.executemany("INSERT INTO metricas_especialidades (score) VALUES (?)", [(100.0,), (100.0,), (100.0,)])
                conn.commit()

            res1 = ejecutar_migracion_segura_v1_a_v2(datos_dir)
            self.assertFalse(res1["ya_migrado"])
            self.assertEqual(res1["migrado_desde_v1"], 1)
            self.assertEqual(res1["filas_v1_archivadas"], 3)
            self.assertTrue(Path(res1["ruta_backup_v1"]).is_file())
            self.assertTrue(db_v1.is_file())  # nunca destruye v1 original

            # Segunda ejecucion es 100% idempotente
            res2 = ejecutar_migracion_segura_v1_a_v2(datos_dir)
            self.assertTrue(res2["ya_migrado"])
            self.assertEqual(res2["filas_v1_archivadas"], 3)

            # evaluacion_v2.db arranca con 0 filas contaminadas de v1
            with closing(sqlite3.connect(str(datos_dir / "evaluacion_v2.db"))) as conn:
                cnt = conn.execute("SELECT COUNT(*) FROM v2_especialidades").fetchone()[0]
                self.assertEqual(cnt, 0)


if __name__ == "__main__":
    unittest.main()
