"""Tests unitarios para ADR 0015 · Módulo M1 (Adaptive Context Budget y Context Cache Awareness)."""

import tempfile
import unittest
from pathlib import Path

from guarida_manager.cache import GestorCache
from guarida_manager.contexto_adaptativo import (
    ControladorPresupuestoContexto,
    ElementoContexto,
    EstadoCacheSesion,
)
from guarida_manager.proyectos import GestorProyectos


class TestContextoAdaptativoM1(unittest.TestCase):
    def setUp(self) -> None:
        self.ctrl = ControladorPresupuestoContexto()

    def test_evaluar_presupuesto_por_complejidad_y_ventana(self):
        d_baja = self.ctrl.evaluar_presupuesto("¿Qué puerto usamos?", ctx_disponible_tokens=8192)
        self.assertEqual(d_baja.complejidad, "baja")
        self.assertEqual(d_baja.presupuesto_tokens_rag, 512)
        self.assertFalse(d_baja.incluir_grafo_multihop)

        d_alta = self.ctrl.evaluar_presupuesto(
            "Necesito auditar y refactorizar el flujo de dependencias entre engine/server.py y chat.py "
            "para evitar un traceback al reindexar módulos.",
            ctx_disponible_tokens=16384,
            n_archivos_mencionados=2,
        )
        self.assertIn(d_alta.complejidad, ("alta", "muy_alta"))
        self.assertGreaterEqual(d_alta.presupuesto_tokens_rag, 3000)
        self.assertTrue(d_alta.incluir_grafo_multihop)

        # Ampliación por baja confianza previa
        d_amp = self.ctrl.evaluar_presupuesto(
            "¿Qué puerto usamos?",
            ctx_disponible_tokens=8192,
            baja_confianza_previa=True,
        )
        self.assertEqual(d_amp.complejidad, "media")
        self.assertEqual(d_amp.presupuesto_tokens_rag, 1500)

        # Tope por ventana disponible
        d_tope = self.ctrl.evaluar_presupuesto(
            "Refactorizar arquitectura completa de todo el proyecto y dependencias entre varios archivos.",
            ctx_disponible_tokens=4096,
            tokens_historial_est=3200,
        )
        self.assertLessEqual(d_tope.presupuesto_tokens_rag, 512)

    def test_recortar_bloques_rag_deduplica_y_respeta_presupuesto(self):
        bloques = [
            {"clave": "b1", "texto": "A" * 400, "relevancia": 0.9},   # 100 tok
            {"clave": "b1", "texto": "A" * 400, "relevancia": 0.9},   # duplicado
            {"clave": "b2", "texto": "B" * 400, "relevancia": 0.8},   # 100 tok
            {"clave": "b3", "texto": "C" * 800, "relevancia": 0.7},   # 200 tok (excede 220)
        ]
        sel, stats = self.ctrl.recortar_bloques_rag(bloques, presupuesto_tokens=220)
        self.assertEqual(len(sel), 2)
        self.assertEqual(stats["deduplicados"], 1)
        self.assertEqual(stats["descartados"], 1)
        self.assertLessEqual(stats["tokens_usados"], 220)

        # Primer bloque demasiado grande se trunca limpiamente en lugar de devolver vacío
        sel_trunc, _ = self.ctrl.recortar_bloques_rag(
            [{"clave": "big", "texto": "X" * 2000, "relevancia": 0.95}],
            presupuesto_tokens=80,
        )
        self.assertEqual(len(sel_trunc), 1)
        self.assertIn("recortado por presupuesto", sel_trunc[0]["texto"])

    def test_podar_salidas_herramientas_protege_tarea_activa(self):
        elementos = [
            ElementoContexto("Regla fija del repo", categoria="persistente", relevancia=1.0, tokens_est=100),
            ElementoContexto("Salida pytest fallo crítico", categoria="tarea_activa", relevancia=0.9, tokens_est=120),
            ElementoContexto("Listado largo viejo", categoria="descartable", relevancia=0.4, tokens_est=150),
            ElementoContexto("Doc auxiliar antigua", categoria="recuperable", relevancia=0.2, tokens_est=100),
            ElementoContexto("Doc auxiliar útil", categoria="recuperable", relevancia=0.8, tokens_est=80),
        ]
        podados = self.ctrl.podar_salidas_herramientas(elementos, presupuesto_tokens=320)
        contenidos = [e.contenido for e in podados]
        self.assertIn("Regla fija del repo", contenidos)
        self.assertIn("Salida pytest fallo crítico", contenidos)
        self.assertNotIn("Listado largo viejo", contenidos)
        self.assertNotIn("Doc auxiliar antigua", contenidos)
        self.assertIn("Doc auxiliar útil", contenidos)

    def test_estado_cache_sesion_versiona_zonas_independientes(self):
        est = EstadoCacheSesion(session_id="s1")
        c1 = est.registrar_prefijo("sistema v1", "memoria v1")
        self.assertTrue(c1["cambio_prefijo"])
        self.assertTrue(c1["cambio_l1"])
        self.assertEqual(est.prefix_version, 1)
        self.assertEqual(est.l1_version, 1)
        self.assertEqual(est.invalidaciones_prefijo, 0)

        # Cambiar solo Zona 2 no invalida Zona 1
        c2 = est.registrar_prefijo("sistema v1", "memoria v2")
        self.assertFalse(c2["cambio_prefijo"])
        self.assertTrue(c2["cambio_l1"])
        self.assertEqual(est.prefix_version, 1)
        self.assertEqual(est.l1_version, 2)
        self.assertEqual(est.invalidaciones_prefijo, 0)

        est.registrar_telemetria_turno(prompt_tokens=200, cache_n=150, prompt_eval_n=50)
        datos = est.a_dict()
        self.assertEqual(datos["prefix_version"], "v1")
        self.assertEqual(datos["l1_version"], "v2")
        self.assertAlmostEqual(datos["kv_cache"]["ultimo_cache_hit_ratio"], 0.75)

    def test_integracion_buscar_contexto_hibrido_con_presupuesto(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = base / "repo"
            repo.mkdir()
            (repo / "modulo_a.py").write_text(
                "def calcular_hash(dato: str) -> str:\n"
                "    return dato.strip()\n\n"
                "def procesar_lote(items: list[str]) -> list[str]:\n"
                "    return [calcular_hash(x) for x in items]\n",
                encoding="utf-8",
            )
            (repo / "guia.md").write_text(
                "# Guía extensa\n" + ("Texto técnico de arquitectura y rendimiento local. " * 60),
                encoding="utf-8",
            )
            cache = GestorCache(base / "p.db")
            gestor = GestorProyectos(gestor_cache=cache)
            proy = gestor.crear_proyecto("Demo M1", repo)
            gestor.escanear_e_indexar_proyecto(proy.id)

            ctx, fuentes = gestor.buscar_contexto_hibrido(
                proy.id,
                "calcular_hash arquitectura rendimiento",
                top_k=5,
                presupuesto_tokens=120,
                max_dependencias_grafo=0,
            )
            self.assertTrue(len(ctx) > 0)
            self.assertLessEqual(self.ctrl.estimar_tokens(ctx), 220)
            self.assertGreaterEqual(len(fuentes), 1)


if __name__ == "__main__":
    unittest.main()
