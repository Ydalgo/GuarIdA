# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from guarida_manager.security.recovery_integrity import (
    ErrorIntegridadDatos,
    GestorSnapshotsSeguros,
    VerificadorIntegridadDatos,
)
from guarida_manager.security.security_core import (
    BrokerZeroTrust,
    ControladorEncadenamientoMCP,
    GestorKillSwitch,
    InspectorDLPSalida,
)
from guarida_manager.security.supply_chain import generar_sbom_cyclonedx
from guarida_manager.worker.queue_store import WorkerQueueStore


class TestSecurityAdvancedADR047a055(unittest.TestCase):
    def test_broker_zero_trust_y_encadenamiento_mcp(self):
        broker = BrokerZeroTrust()
        tok = broker.emitir_token("agente_coder", ["read:repo", "write:worktree"], ttl_s=60.0)

        ok, _ = broker.verificar_llamada(tok.token, "read:repo")
        self.assertTrue(ok)
        ok_no, _ = broker.verificar_llamada(tok.token, "admin:so")
        self.assertFalse(ok_no)
        ok_exp, _ = broker.verificar_llamada(tok.token, "read:repo", ahora=time.time() + 120.0)
        self.assertFalse(ok_exp)

        # Revocacion inmediata
        self.assertEqual(broker.revocar_agente("agente_coder"), 1)
        ok_rev, _ = broker.verificar_llamada(tok.token, "read:repo")
        self.assertFalse(ok_rev)

        with self.assertRaises(ValueError):
            broker.emitir_token("agente_unsafe", ["*"], ttl_s=60.0)

        # Encadenamiento MCP: no puede delegar permisos no poseidos ni superar max_hops
        mcp_ctrl = ControladorEncadenamientoMCP(max_hop_depth=2)
        ok_d, _, _ = mcp_ctrl.validar_delegacion(
            scopes_emisor={"read:repo"},
            scopes_receptor={"read:repo", "admin:so"},
            permiso_solicitado="admin:so",
            hop_depth=1,
        )
        self.assertFalse(ok_d)
        ok_hop, _, _ = mcp_ctrl.validar_delegacion(
            scopes_emisor={"read:repo"},
            scopes_receptor={"read:repo"},
            permiso_solicitado="read:repo",
            hop_depth=3,
        )
        self.assertFalse(ok_hop)

    def test_dlp_salida_y_kill_switch(self):
        dlp_sin_allowlist = InspectorDLPSalida()
        res_vacio = dlp_sin_allowlist.inspeccionar_salida("https://example.com/", bunker_cerrado=False)
        self.assertFalse(res_vacio.permitido)
        self.assertIn("egress_sin_allowlist", res_vacio.hallazgos)

        dlp_abierto = InspectorDLPSalida(permitir_cualquier_dominio=True)
        self.assertTrue(dlp_abierto.inspeccionar_salida("https://example.com/", "ok", bunker_cerrado=False).permitido)

        dlp = InspectorDLPSalida(dominios_permitidos={"api.github.com"})
        self.assertFalse(dlp.inspeccionar_salida("https://api.github.com/repos", bunker_cerrado=True).permitido)
        self.assertFalse(dlp.inspeccionar_salida("https://evil.example/leak", bunker_cerrado=False).permitido)
        tok_dlp_ficticio = "ghp" + "_123456789012345678901234"
        self.assertFalse(
            dlp.inspeccionar_salida(
                f"https://api.github.com/?t={tok_dlp_ficticio}",
                bunker_cerrado=False,
            ).permitido
        )
        self.assertTrue(
            dlp.inspeccionar_salida("https://api.github.com/repos/Ydalgo/GuarIdA", "consulta tecnica", bunker_cerrado=False).permitido
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            store = WorkerQueueStore(db_path=tmp_p / "w.db")
            store.encolar_tarea(task_type="validate_documentation", payload={})
            broker = BrokerZeroTrust()
            broker.emitir_token("ag1", ["read:repo"])

            ks = GestorKillSwitch(broker=broker, worker_store=store, forensic_dir=tmp_p / "forense")
            res = ks.activar("Exfiltracion detectada")
            self.assertEqual(res["tokens_revocados"], 1)
            self.assertEqual(res["tareas_worker_canceladas"], 1)
            self.assertTrue(ks.bunker_forzado_cerrado)
            self.assertTrue(Path(res["ruta_forense"]).is_file())

    def test_integridad_datos_snapshots_cifrados_y_sbom(self):
        reg = {"hecho": "puerto=8083"}
        digest = VerificadorIntegridadDatos.firmar_registro(reg)
        self.assertTrue(VerificadorIntegridadDatos.verificar_registro(reg, digest))
        with self.assertRaises(ErrorIntegridadDatos):
            VerificadorIntegridadDatos.verificar_registro({"hecho": "puerto=9999"}, digest)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db_orig = tmp_p / "config.db"
            conn = sqlite3.connect(str(db_orig))
            conn.execute("CREATE TABLE t (k TEXT, v TEXT)")
            conn.execute("INSERT INTO t VALUES ('a', '1')")
            conn.commit()
            conn.close()

            gestor = GestorSnapshotsSeguros(tmp_p / "backups", max_snapshots=3)
            snap = gestor.crear_snapshot(db_orig, passphrase="clave-maestra-fuerte")
            self.assertTrue(snap["cifrado"])

            manifests = list((tmp_p / "backups").glob("config_*.manifest.json"))
            self.assertEqual(len(manifests), 1)

            db_rest = tmp_p / "restaurada.db"
            gestor.restaurar_snapshot(manifests[0], db_rest, passphrase="clave-maestra-fuerte")
            c2 = sqlite3.connect(str(db_rest))
            fila = c2.execute("SELECT v FROM t WHERE k='a'").fetchone()
            c2.close()
            self.assertEqual(fila[0], "1")

            # Manipulacion del archivo cifrado -> fallo cerrado
            snap_file = Path(snap["ruta_snapshot"])
            data = json.loads(snap_file.read_text(encoding="utf-8"))
            data["sobre"]["mac_autenticacion_hex"] = "0" * 64
            snap_file.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(Exception):
                gestor.restaurar_snapshot(manifests[0], tmp_p / "otra.db", passphrase="clave-maestra-fuerte")

        sbom = generar_sbom_cyclonedx()
        self.assertEqual(sbom["bomFormat"], "CycloneDX")
        self.assertGreater(len(sbom["components"]), 5)


if __name__ == "__main__":
    unittest.main()
