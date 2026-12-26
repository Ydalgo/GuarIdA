# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias minimas para guarida_manager.cli_acciones."""

from __future__ import annotations

import argparse
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from guarida_manager.cli_acciones import (
    ejecutar_acciones_desinstalacion,
    worker_capabilities,
    worker_start,
    worker_submit,
)


class _WorkerFalso:
    def run_until_idle(self) -> list[str]:
        return ["t1", "t2"]

    def get_health(self) -> dict[str, object]:
        return {"status": "ok", "queued_tasks": 0}

    def submit_task(self, **kwargs: object) -> dict[str, object]:
        return {"task_id": "t-1", "task_type": kwargs["task_type"], "status": "queued"}

    def list_capabilities(self) -> list[dict[str, object]]:
        return [{"capability_id": "demo.cap", "version": "1.0.0", "state": "active", "risk_domain": "A"}]


class TestCliAcciones(unittest.TestCase):
    def test_ejecutar_acciones_desinstalacion_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            datos = Path(tmp) / "datos"
            datos.mkdir()
            rutas_cfg = Path(tmp) / "rutas.json"
            rutas_cfg.write_text("{}", encoding="utf-8")
            acciones = ejecutar_acciones_desinstalacion(
                dry_run=True,
                purge=False,
                keep_package=True,
                datos_ruta=datos,
                rutas_cfg=rutas_cfg,
                inst={"modo": "editable"},
                pip_runner=None,
            )
            tipos = [a["tipo"] for a in acciones]
            self.assertIn("eliminar_rutas_cfg", tipos)
            self.assertIn("preservar_datos", tipos)
            self.assertTrue(rutas_cfg.exists())

    def test_worker_helpers_json(self) -> None:
        svc = _WorkerFalso()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc_start = worker_start(svc, argparse.Namespace(daemon=False, json=True))
        self.assertEqual(rc_start, 0)
        self.assertEqual(json.loads(buf.getvalue())["processed_tasks"], 2)

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc_sub = worker_submit(
                svc,
                argparse.Namespace(type="demo.cap", input='{"x":1}', project=None, idempotency_key=None, wait=False, json=True),
            )
        self.assertEqual(rc_sub, 0)
        self.assertEqual(json.loads(buf.getvalue())["task_id"], "t-1")

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc_caps = worker_capabilities(svc, argparse.Namespace(json=True))
        self.assertEqual(rc_caps, 0)
        self.assertEqual(len(json.loads(buf.getvalue())["capabilities"]), 1)


if __name__ == "__main__":
    unittest.main()
