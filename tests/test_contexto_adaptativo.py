# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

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

    def test_estado_cache_kv_preserving_dedup_y_compactacion(self):
        est = EstadoCacheSesion(session_id="s_kv")
        bloque_a = "[AST auth.py:validar]\ndef validar(): pass"
        bloque_b = "[DOC README.md]\nArquitectura modular local."
        rag_t1 = f"[Contexto del Repositorio]:\n\n{bloque_a}\n\n{bloque_b}"
        delta1, om1 = est.filtrar_rag_ya_en_kv(rag_t1)
        self.assertEqual(om1, 0)
        self.assertIn("validar", delta1)

        # Turno 2 repite bloque_a -> debe deduplicarse
        rag_t2 = f"{bloque_a}\n\n[DOC cache.py]\nclass CacheLocal: pass"
        delta2, om2 = est.filtrar_rag_ya_en_kv(rag_t2)
        self.assertEqual(om2, 1)
        self.assertNotIn("validar", delta2)
        self.assertIn("CacheLocal", delta2)
        self.assertEqual(est.bloques_rag_dedup_kv, 1)

        # Turno 1 registrado conserva prompt completo mientras quepa en umbral
        comp1 = est.registrar_turno_kv(
            prompt_usuario_enviado="Pregunta 1\n\n" + ("R" * 400),
            respuesta_asistente="Respuesta 1",
            msg_usuario_limpio="Pregunta 1",
            ctx_size=4096,
        )
        self.assertFalse(comp1)
        self.assertIn("R" * 20, est.obtener_historial_kv()[0]["content"])

        # Turno 2 muy largo supera 65% de ctx_size=1024 -> compacta solo el turno 1 antiguo
        comp2 = est.registrar_turno_kv(
            prompt_usuario_enviado="Pregunta 2\n\n" + ("X" * 3000),
            respuesta_asistente="Respuesta 2",
            msg_usuario_limpio="Pregunta 2",
            ctx_size=1024,
            ratio_compactacion=0.65,
        )
        self.assertTrue(comp2)
        self.assertEqual(est.compactaciones_kv, 1)
        hist = est.obtener_historial_kv()
        self.assertEqual(hist[0]["content"], "Pregunta 1")
        self.assertIn("X" * 20, hist[2]["content"])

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


class TestDestilacionMemoriaM2(unittest.TestCase):
    def test_versionado_idempotente_y_historial_fichas_l1(self):
        with tempfile.TemporaryDirectory() as td:
            cache = GestorCache(Path(td) / "m2.db")
            gestor = GestorProyectos(gestor_cache=cache)
            proy = gestor.crear_proyecto("M2 Repo", Path(td))

            gestor.registrar_hecho("puerto_api", "es", "8083", proyecto_id=proy.id)
            gestor.registrar_hecho("motor", "usa", "llama-server", proyecto_id=proy.id)

            f1 = gestor.consolidar_ficha_l1(proyecto_id=proy.id, motivo="manual")
            self.assertIsNotNone(f1)
            self.assertEqual(f1["version"], 1)
            self.assertIn("[Ficha L1 | Memoria Consolidada v1]:", f1["contenido_l1"])
            self.assertIn("puerto_api:", f1["contenido_l1"])

            # Mismos hechos -> no incrementa versión (idempotente)
            f1_rep = gestor.consolidar_ficha_l1(proyecto_id=proy.id, motivo="manual")
            self.assertEqual(f1_rep["version"], 1)

            # Nuevo hecho -> versión 2 y preserva v1 en historial
            gestor.registrar_hecho("cache_kv", "es", "f16", proyecto_id=proy.id)
            f2 = gestor.consolidar_ficha_l1(proyecto_id=proy.id, motivo="manual")
            self.assertEqual(f2["version"], 2)
            hist = gestor.listar_historial_fichas_l1(proyecto_id=proy.id)
            self.assertEqual([h["version"] for h in hist], [2, 1])

    def test_consolidacion_asincrona_por_umbral_y_compatibilidad_zona2(self):
        with tempfile.TemporaryDirectory() as td:
            cache = GestorCache(Path(td) / "m2_async.db")
            gestor = GestorProyectos(gestor_cache=cache)
            gestor.destilador_l1.umbral_hechos = 3
            proy = gestor.crear_proyecto("M2 Async", Path(td))

            gestor.registrar_hecho("e1", "es", "v1", proyecto_id=proy.id)
            gestor.registrar_hecho("e2", "es", "v2", proyecto_id=proy.id)
            self.assertIsNone(gestor.obtener_ficha_l1(proyecto_id=proy.id))

            # Tercer hecho dispara consolidación en segundo plano
            gestor.registrar_hecho("e3", "es", "v3", proyecto_id=proy.id)
            gestor.destilador_l1.esperar_pendientes(timeout=3.0)
            ficha = gestor.obtener_ficha_l1(proyecto_id=proy.id)
            self.assertIsNotNone(ficha)
            self.assertEqual(ficha["version"], 1)
            self.assertEqual(ficha["motivo"], "umbral_hechos")

            # formatear_contexto_memoria_canonica usa ficha_l1 si está al día
            ctx_l1 = gestor.formatear_contexto_memoria_canonica(proyecto_id=proy.id)
            self.assertIn("[Ficha L1 | Memoria Consolidada v1]:", ctx_l1)

            # Si entra un 4to hecho aún sin consolidar, vuelve al formato clásico para no perder datos
            gestor.registrar_hecho("e4", "es", "v4", proyecto_id=proy.id)
            ctx_clasico = gestor.formatear_contexto_memoria_canonica(proyecto_id=proy.id)
            self.assertIn("[Memoria Declarativa Activa (Hechos Verificados)]:", ctx_clasico)
            self.assertIn("e4 | es | v4", ctx_clasico)

            # Verificar que cambiar Zona 2 (ficha_l1) no invalida Zona 1 (prefix_version)
            est = EstadoCacheSesion(session_id="s_m2")
            est.registrar_prefijo("Sistema Inmutable", ctx_l1)
            est.registrar_prefijo("Sistema Inmutable", ctx_clasico)
            self.assertEqual(est.prefix_version, 1)
            self.assertEqual(est.l1_version, 2)
            self.assertEqual(est.invalidaciones_prefijo, 0)

    def test_ficha_l1_compacta_supera_ahorro_clasico_y_respeta_presupuesto(self):
        with tempfile.TemporaryDirectory() as td:
            cache = GestorCache(Path(td) / "m2_compact.db")
            gestor = GestorProyectos(gestor_cache=cache)
            proy = gestor.crear_proyecto("M2 Compact", Path(td))

            sujetos = ["motor_inferencia", "memoria_l1", "contexto_rag", "seguridad", "hardware"]
            for i in range(15):
                suj = sujetos[i % len(sujetos)]
                gestor.registrar_hecho(
                    suj,
                    f"regla_{i}",
                    f"Configuración estable número {i} para {suj} en perfil local",
                    proyecto_id=proy.id,
                )
            # Duplicado intencional para validar deduplicación
            gestor.registrar_hecho(
                "motor_inferencia",
                "regla_0",
                "Configuración estable número 0 para motor_inferencia en perfil local",
                proyecto_id=proy.id,
            )

            ficha = gestor.consolidar_ficha_l1(proyecto_id=proy.id, motivo="manual")
            self.assertIsNotNone(ficha)
            ctx_l1 = gestor.formatear_contexto_memoria_canonica(proyecto_id=proy.id, preferir_ficha_l1=True)
            ctx_clasico = gestor.formatear_contexto_memoria_canonica(proyecto_id=proy.id, preferir_ficha_l1=False)
            self.assertLess(len(ctx_l1), len(ctx_clasico))
            self.assertIn("motor_inferencia: regla_0=", ctx_l1)

            # Verificar techo de presupuesto en destilar_hechos_a_ficha
            hechos = gestor.obtener_hechos_activos(proyecto_id=proy.id)
            recortada = gestor.destilador_l1.destilar_hechos_a_ficha(hechos, max_tokens=60)
            self.assertLessEqual(len(recortada), 420)
            self.assertIn("hechos omitidos por presupuesto", recortada)


class TestJustInTimeYPrefetchM3(unittest.TestCase):
    def test_cola_p0_p4_prioridad_dedup_y_pausa_durante_p0(self):
        import threading
        import time
        from guarida_manager.cola_contexto import ColaTrabajosPrioritarios, PrioridadTrabajo

        cola = ColaTrabajosPrioritarios()
        orden: list[str] = []
        evento_p3 = threading.Event()

        try:
            with cola.seccion_p0():
                ok1 = cola.encolar(
                    PrioridadTrabajo.P3_PREFETCH_PREDICTIVO,
                    "p3_a",
                    lambda: (orden.append("P3"), evento_p3.set()),
                    clave_dedup="k_p3",
                )
                ok_dup = cola.encolar(
                    PrioridadTrabajo.P3_PREFETCH_PREDICTIVO,
                    "p3_dup",
                    lambda: orden.append("DUP"),
                    clave_dedup="k_p3",
                )
                self.assertTrue(ok1)
                self.assertFalse(ok_dup)
                # Mientras P0 está activo, P3 no debe ejecutarse
                self.assertFalse(evento_p3.wait(timeout=0.15))

                # Encolar P1 estando P0 activo -> P1 sí puede ejecutarse antes que P3
                cola.encolar(
                    PrioridadTrabajo.P1_RECUPERACION_AGENTE,
                    "p1",
                    lambda: orden.append("P1"),
                )

            self.assertTrue(cola.drenar(timeout=3.0))
            self.assertEqual(orden, ["P1", "P3"])
            stats = cola.estadisticas()
            self.assertEqual(stats["descartados_dedup"], 1)
            self.assertEqual(stats["ejecutados"], 2)
        finally:
            cola.detener()

    def test_cache_prefetch_hit_ttl_e_invalidacion(self):
        import time
        from guarida_manager.cola_contexto import CachePrefetchJustInTime

        cache_pf = CachePrefetchJustInTime(max_entradas=2, ttl_segundos=1.0)
        cache_pf.guardar("p1", "app/mod.py", "def f(): pass", [{"archivo": "app/mod.py"}])
        hit = cache_pf.obtener("p1", "app\\mod.py")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["contexto"], "def f(): pass")

        self.assertEqual(cache_pf.invalidar_proyecto("p1"), 1)
        self.assertIsNone(cache_pf.obtener("p1", "app/mod.py"))

        cache_short = CachePrefetchJustInTime(max_entradas=2, ttl_segundos=0.05)
        cache_short.guardar("p1", "a.py", "x", [])
        time.sleep(0.08)
        self.assertIsNone(cache_short.obtener("p1", "a.py"))

    def test_prefetch_y_recuperacion_jit_y_mcp(self):
        from guarida_manager.mcp.server import ServidorMCPGuarida

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = base / "repo"
            repo.mkdir()
            (repo / "servicio.py").write_text(
                "def conectar_servicio(url: str) -> bool:\n"
                "    return bool(url)\n",
                encoding="utf-8",
            )
            cache = GestorCache(base / "jit.db")
            gestor = GestorProyectos(gestor_cache=cache)
            proy = gestor.crear_proyecto("JIT", repo)
            gestor.escanear_e_indexar_proyecto(proy.id)

            try:
                gestor.prefetch_contexto_archivo(proy.id, "servicio.py", asincrono=True)
                self.assertTrue(gestor.cola_prioridades.drenar(timeout=3.0))

                res_hit = gestor.recuperar_just_in_time(
                    proy.id, "conectar_servicio", clave_archivo="servicio.py", presupuesto_tokens=200
                )
                self.assertEqual(res_hit["origen"], "prefetch_cache")
                self.assertIn("conectar_servicio", res_hit["contexto"])

                mcp = ServidorMCPGuarida(gestor_cache=cache, gestor_proyectos=gestor)
                import json as _json
                res_mcp = mcp.procesar_mensaje(
                    {
                        "jsonrpc": "2.0",
                        "id": 10,
                        "method": "tools/call",
                        "params": {
                            "name": "guarida_recuperar_jit",
                            "arguments": {
                                "proyecto_id": proy.id,
                                "consulta": "conectar_servicio",
                                "clave_archivo": "servicio.py",
                            },
                        },
                    }
                )
                payload = _json.loads(res_mcp["result"]["content"][0]["text"])
                self.assertEqual(payload["origen"], "prefetch_cache")
            finally:
                gestor.cola_prioridades.detener()


class TestRerankingYRoutingM4(unittest.TestCase):
    """Pruebas del Módulo M4: reranking determinista y routing por recursos."""

    def test_reranker_prioriza_coincidencia_lexica_y_deduplica(self):
        from guarida_manager.reranker_routing import RerankerDeterminista

        reranker = RerankerDeterminista()
        candidatos = [
            {
                "ruta_archivo": "app/otro.py",
                "simbolo": "helper",
                "linea_inicio": 10,
                "contenido": "def helper(): return 1",
                "relevancia": 0.90,
            },
            {
                "ruta_archivo": "app/autenticacion.py",
                "simbolo": "validar_token",
                "linea_inicio": 20,
                "contenido": "def validar_token(jwt_token): verifica firma jwt",
                "relevancia": 0.72,
            },
            {
                "ruta_archivo": "app/autenticacion.py",
                "simbolo": "validar_token",
                "linea_inicio": 20,
                "contenido": "duplicado",
                "relevancia": 0.99,
            },
        ]
        res = reranker.reordenar("validar_token jwt autenticacion", candidatos, top_k=2)
        self.assertEqual(len(res), 2)
        self.assertEqual(res[0]["simbolo"], "validar_token")
        self.assertGreater(res[0]["score_rerank"], res[1]["score_rerank"])

    def test_enrutador_adapta_perfil_segun_memoria_y_complejidad(self):
        from guarida_manager.reranker_routing import EnrutadorModelosRecursos

        enrutador = EnrutadorModelosRecursos()
        bajo = enrutador.decidir("donde esta main?", memoria_libre_mb=1024)
        self.assertEqual(bajo.perfil, "rapido")
        self.assertEqual(bajo.ctx_size, 2048)
        self.assertEqual(bajo.top_k_sugerido, 2)

        profundo = enrutador.decidir(
            "analiza la arquitectura y refactor completo del motor de cache",
            modo="arquitectura",
            memoria_libre_mb=8192,
        )
        self.assertEqual(profundo.perfil, "profundo")
        self.assertEqual(profundo.ctx_size, 4096)
        self.assertGreaterEqual(profundo.top_k_sugerido, 5)

    def test_watcher_mtime_invalida_cache_prefetch_al_cambiar_archivo(self):
        import os
        import time

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = base / "repo_watch"
            repo.mkdir()
            archivo = repo / "auth.py"
            archivo.write_text("def verificar():\n    return 1\n", encoding="utf-8")

            cache = GestorCache(base / "w.db")
            gestor = GestorProyectos(gestor_cache=cache)
            try:
                proy = gestor.crear_proyecto("Watcher M3", repo)
                gestor.escanear_e_indexar_proyecto(proy.id)

                gestor.prefetch_contexto_archivo(proy.id, "auth.py", asincrono=False)
                r1 = gestor.verificar_cambios_y_prefetch_proyecto(proy.id, "revisa auth.py")
                self.assertEqual(r1["invalidados"], [])
                self.assertIsNotNone(r1["hit_jit"])
                self.assertEqual(r1["hit_jit"]["origen"], "prefetch_cache")

                # Modificar archivo en disco y forzar cambio de mtime_ns
                archivo.write_text("def verificar():\n    return 2\n", encoding="utf-8")
                nuevo_ns = archivo.stat().st_mtime_ns + 5_000_000_000
                os.utime(archivo, ns=(nuevo_ns, nuevo_ns))

                r2 = gestor.verificar_cambios_y_prefetch_proyecto(proy.id, "revisa auth.py")
                self.assertIn("auth.py", r2["invalidados"])
                self.assertIsNone(r2["hit_jit"])
                self.assertIn("auth.py", r2["prefetch_encolados"])
                time.sleep(0.1)
            finally:
                gestor.cola_prioridades.detener()


if __name__ == "__main__":
    unittest.main()
