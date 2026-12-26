# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from guarida_manager.opencode_integrator import (
    detectar_instalacion_opencode,
    sincronizar_config_opencode,
)


class TestOpenCodeIntegrator(unittest.TestCase):
    """Verifica la integración automatizada y segura con OpenCode (ADR-020)."""

    def test_creacion_desde_cero_esquema_v1_y_v2(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_v1 = Path(tmp) / "v1" / "opencode.json"
            res_v1 = sincronizar_config_opencode(
                ruta_config=cfg_v1,
                modelo_id="qwen2.5-coder-7b-q4",
                nombre_modelo="Qwen2.5 Coder 7B",
                base_url="http://127.0.0.1:8083",
                api_key="-".join(("tok", "secreto", "test")),
                version_esquema="v1",
                ctx_size=16384,
            )
            self.assertTrue(res_v1["ok"])
            self.assertEqual(res_v1["esquema"], "v1")
            self.assertEqual(res_v1["modelo_opencode"], "guarida/qwen2.5-coder-7b-q4")
            data_v1 = json.loads(cfg_v1.read_text(encoding="utf-8"))
            self.assertEqual(data_v1["model"], "guarida/qwen2.5-coder-7b-q4")
            self.assertEqual(data_v1["provider"]["guarida"]["npm"], "@ai-sdk/openai-compatible")
            self.assertEqual(data_v1["provider"]["guarida"]["options"]["baseURL"], "http://127.0.0.1:8083/v1")
            self.assertEqual(
                data_v1["provider"]["guarida"]["models"]["qwen2.5-coder-7b-q4"]["limit"]["context"],
                16384,
            )

            cfg_v2 = Path(tmp) / "v2" / "opencode.json"
            res_v2 = sincronizar_config_opencode(
                ruta_config=cfg_v2,
                modelo_id="qwen3-4b-q4",
                base_url="http://127.0.0.1:8083/v1",
                version_esquema="v2",
            )
            self.assertEqual(res_v2["esquema"], "v2")
            data_v2 = json.loads(cfg_v2.read_text(encoding="utf-8"))
            self.assertEqual(data_v2["providers"]["guarida"]["package"], "@opencode/ai/providers/openai-compatible")
            self.assertEqual(data_v2["providers"]["guarida"]["settings"]["baseURL"], "http://127.0.0.1:8083/v1")

    def test_fusion_no_destructiva_y_backup_previo(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "opencode.json"
            original = {
                "theme": "dark",
                "providers": {
                    "anthropic": {"name": "Claude", "models": {"claude-sonnet": {"name": "Sonnet"}}}
                },
                "model": "anthropic/claude-sonnet",
            }
            cfg.write_text(json.dumps(original, indent=2), encoding="utf-8")

            res = sincronizar_config_opencode(
                ruta_config=cfg,
                modelo_id="qwen2.5-3b-chat-q4",
                base_url="http://127.0.0.1:8083/v1",
            )
            self.assertEqual(res["esquema"], "v2")
            self.assertIsNotNone(res["backup_path"])
            self.assertTrue(Path(res["backup_path"]).is_file())

            nuevo = json.loads(cfg.read_text(encoding="utf-8"))
            self.assertEqual(nuevo["theme"], "dark")
            self.assertIn("anthropic", nuevo["providers"])
            self.assertIn("guarida", nuevo["providers"])
            self.assertEqual(nuevo["model"], "guarida/qwen2.5-3b-chat-q4")

    def test_rechaza_json_corrupto_sin_sobrescribir(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "opencode.json"
            cfg.write_text("{json_roto: [", encoding="utf-8")
            with self.assertRaises(ValueError):
                sincronizar_config_opencode(ruta_config=cfg, modelo_id="modelo-x")
            self.assertEqual(cfg.read_text(encoding="utf-8"), "{json_roto: [")

    def test_detectar_instalacion_opencode_respeta_xdg(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}, clear=False):
                cfg_dir = Path(tmp) / "opencode"
                cfg_dir.mkdir(parents=True, exist_ok=True)
                (cfg_dir / "opencode.json").write_text(
                    json.dumps({"provider": {"guarida": {}}, "model": "guarida/demo"}),
                    encoding="utf-8",
                )
                est = detectar_instalacion_opencode()
                self.assertTrue(est.config_global_existe)
                self.assertEqual(est.esquema_detectado, "v1")
                self.assertEqual(est.modelo_actual_config, "guarida/demo")


if __name__ == "__main__":
    unittest.main()
