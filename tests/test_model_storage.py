# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from guarida_manager import (
    guardar_rutas_personalizadas,
    obtener_rutas_configuradas,
    resolver_directorio_embeddings_guarida,
    resolver_directorio_modelos_guarida,
)
from guarida_manager.cache import GestorCache, ModeloRegistro
from guarida_manager.downloader.models import DescargadorModelos
from guarida_manager.services.model_storage import (
    es_modelo_embedding,
    mover_almacenamiento_modelos,
)


class TestModelStorage(unittest.TestCase):
    def _crear_gguf_falso(self, ruta: Path, relleno: int = 256) -> Path:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(b"GGUF" + b"\x03\x00\x00\x00" + b"\x00" * relleno)
        return ruta

    def test_clasificacion_embedding(self):
        self.assertTrue(es_modelo_embedding("bge-m3-q4", "bge-m3-Q4_K_M.gguf"))
        self.assertTrue(es_modelo_embedding("local-nomic-embed-v1", "nomic-embed-text-v1.5.gguf"))
        self.assertFalse(es_modelo_embedding("qwen2.5-coder-7b-q4", "qwen2.5-coder-7b-instruct-q4_k_m.gguf"))

    def test_mover_solo_embeddings_y_luego_todos_en_cascada(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            datos_dir = base / "datos"
            modelos_dir = base / "models"
            emb_destino = base / "disco_emb"
            todos_destino = base / "disco_todos"
            datos_dir.mkdir(parents=True, exist_ok=True)
            modelos_dir.mkdir(parents=True, exist_ok=True)

            env_patch = {
                "GUARIDA_HOME": str(datos_dir),
                "GUARIDA_MODELS_DIR": str(modelos_dir),
            }
            with patch.dict(os.environ, env_patch, clear=False):
                os.environ.pop("GUARIDA_EMBEDDINGS_DIR", None)
                cache = GestorCache(ruta_base_datos=datos_dir / "config.db")

                f_emb = self._crear_gguf_falso(modelos_dir / "bge-m3-Q4_K_M.gguf")
                f_gen = self._crear_gguf_falso(modelos_dir / "qwen2.5-coder-7b-instruct-q4_k_m.gguf")

                cache.guardar_modelo(
                    ModeloRegistro(
                        id="bge-m3-q4",
                        repo_hf="gpustack/bge-m3-GGUF",
                        filename=f_emb.name,
                        ruta_local=str(f_emb),
                        estado="descargado",
                    )
                )
                cache.guardar_modelo(
                    ModeloRegistro(
                        id="qwen2.5-coder-7b-q4",
                        repo_hf="Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
                        filename=f_gen.name,
                        ruta_local=str(f_gen),
                        estado="descargado",
                    )
                )

                # 1. Mover solo embeddings
                res_emb = mover_almacenamiento_modelos(
                    gestor_cache=cache,
                    alcance="embeddings",
                    destino_dir=emb_destino,
                    mover_archivos=True,
                )
                self.assertTrue(res_emb["ok"])
                self.assertEqual(len(res_emb["movidos"]), 1)
                self.assertEqual(res_emb["movidos"][0]["id"], "bge-m3-q4")
                self.assertEqual(res_emb["cascada"]["db_modelos_actualizados"], 1)
                self.assertFalse(f_emb.exists())
                self.assertTrue((emb_destino / f_emb.name).exists())
                self.assertTrue(f_gen.exists())

                rutas_1 = obtener_rutas_configuradas()
                self.assertTrue(rutas_1["embeddings_separado"])
                self.assertEqual(Path(rutas_1["embeddings_dir"]), emb_destino.resolve())
                self.assertEqual(Path(rutas_1["modelos_dir"]), modelos_dir.resolve())

                # Verificar BD actualizada en cascada
                with cache.sesion() as conn:
                    row_emb = conn.execute("SELECT ruta_local FROM modelos WHERE id = 'bge-m3-q4';").fetchone()
                    row_gen = conn.execute(
                        "SELECT ruta_local FROM modelos WHERE id = 'qwen2.5-coder-7b-q4';"
                    ).fetchone()
                self.assertEqual(Path(row_emb["ruta_local"]).resolve(), (emb_destino / f_emb.name).resolve())
                self.assertEqual(Path(row_gen["ruta_local"]).resolve(), f_gen.resolve())

                # Verificar que DescargadorModelos resuelve carpetas separadas
                dm = DescargadorModelos(gestor_cache=cache)
                self.assertEqual(dm.directorio_modelos.resolve(), modelos_dir.resolve())
                self.assertEqual(dm.directorio_embeddings.resolve(), emb_destino.resolve())

                # 2. Mover todos los modelos juntos a un tercer disco
                res_todos = mover_almacenamiento_modelos(
                    gestor_cache=cache,
                    alcance="todos",
                    destino_dir=todos_destino,
                    mover_archivos=True,
                )
                self.assertTrue(res_todos["ok"])
                self.assertEqual(len(res_todos["movidos"]), 2)
                self.assertEqual(res_todos["cascada"]["db_modelos_actualizados"], 2)
                self.assertTrue((todos_destino / f_emb.name).exists())
                self.assertTrue((todos_destino / f_gen.name).exists())
                self.assertFalse((emb_destino / f_emb.name).exists())
                self.assertFalse(f_gen.exists())

                rutas_2 = obtener_rutas_configuradas()
                self.assertFalse(rutas_2["embeddings_separado"])
                self.assertEqual(Path(rutas_2["modelos_dir"]), todos_destino.resolve())
                self.assertEqual(Path(rutas_2["embeddings_dir"]), todos_destino.resolve())

                os.environ.pop("GUARIDA_EMBEDDINGS_DIR", None)

    def test_mover_solo_generativos_mantiene_embeddings_en_origen(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            datos_dir = base / "datos"
            modelos_dir = base / "models"
            gen_destino = base / "disco_gen"
            datos_dir.mkdir(parents=True, exist_ok=True)
            modelos_dir.mkdir(parents=True, exist_ok=True)

            with patch.dict(
                os.environ,
                {"GUARIDA_HOME": str(datos_dir), "GUARIDA_MODELS_DIR": str(modelos_dir)},
                clear=False,
            ):
                os.environ.pop("GUARIDA_EMBEDDINGS_DIR", None)
                cache = GestorCache(ruta_base_datos=datos_dir / "config.db")
                f_emb = self._crear_gguf_falso(modelos_dir / "bge-m3-Q4_K_M.gguf")
                f_gen = self._crear_gguf_falso(modelos_dir / "qwen2.5-coder-7b-instruct-q4_k_m.gguf")
                cache.guardar_modelo(
                    ModeloRegistro(
                        id="bge-m3-q4",
                        repo_hf="gpustack/bge-m3-GGUF",
                        filename=f_emb.name,
                        ruta_local=str(f_emb),
                        estado="descargado",
                    )
                )
                cache.guardar_modelo(
                    ModeloRegistro(
                        id="qwen2.5-coder-7b-q4",
                        repo_hf="Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
                        filename=f_gen.name,
                        ruta_local=str(f_gen),
                        estado="descargado",
                    )
                )

                res = mover_almacenamiento_modelos(
                    gestor_cache=cache,
                    alcance="generativos",
                    destino_dir=gen_destino,
                    mover_archivos=True,
                )
                self.assertTrue(res["ok"])
                self.assertEqual(len(res["movidos"]), 1)
                self.assertEqual(res["movidos"][0]["id"], "qwen2.5-coder-7b-q4")
                self.assertTrue(f_emb.exists())
                self.assertTrue((gen_destino / f_gen.name).exists())
                self.assertEqual(resolver_directorio_modelos_guarida().resolve(), gen_destino.resolve())
                self.assertEqual(resolver_directorio_embeddings_guarida().resolve(), modelos_dir.resolve())
                self.assertTrue((datos_dir / "rutas.json").is_file())
                cfg = json.loads((datos_dir / "rutas.json").read_text(encoding="utf-8"))
                self.assertEqual(Path(cfg["modelos_dir"]).resolve(), gen_destino.resolve())
                self.assertEqual(Path(cfg["embeddings_dir"]).resolve(), modelos_dir.resolve())
                os.environ.pop("GUARIDA_EMBEDDINGS_DIR", None)

    def test_guardar_rutas_personalizadas_con_embeddings(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            datos_dir = base / "datos"
            mod_dir = base / "modelos"
            emb_dir = base / "embeddings"
            with patch.dict(os.environ, {"GUARIDA_HOME": str(datos_dir)}, clear=False):
                os.environ.pop("GUARIDA_MODELS_DIR", None)
                os.environ.pop("GUARIDA_EMBEDDINGS_DIR", None)
                res = guardar_rutas_personalizadas(
                    modelos_dir=str(mod_dir),
                    embeddings_dir=str(emb_dir),
                )
                self.assertEqual(Path(res["modelos_dir"]).resolve(), mod_dir.resolve())
                self.assertEqual(Path(res["embeddings_dir"]).resolve(), emb_dir.resolve())
                self.assertTrue(res["embeddings_separado"])
                self.assertFalse(res["requiere_reinicio"])
                os.environ.pop("GUARIDA_MODELS_DIR", None)
                os.environ.pop("GUARIDA_EMBEDDINGS_DIR", None)


if __name__ == "__main__":
    unittest.main()
