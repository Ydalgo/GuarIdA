# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Constructor, probador dry-run y exportador n8n/Make de workflows automatizados bajo Lineas Rojas."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator, Optional

from guarida_manager.security.lineas_rojas import VerificadorLineasRojas
from guarida_manager.servicios.contratos import CATALOGO_OPERACIONES_SIL


@dataclass
class PasoWorkflow:
    """Nodo individual de un flujo automatizado tipo n8n/Make."""

    id: str
    tipo: str  # sil | webhook | condicion | transform
    operacion: str
    conector_id: str = ""
    parametros: dict[str, Any] = field(default_factory=dict)
    coste_estimado: float = 0.0

    def a_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tipo": self.tipo,
            "operacion": self.operacion,
            "conector_id": self.conector_id,
            "parametros": dict(self.parametros),
            "coste_estimado": self.coste_estimado,
        }


class ConstructorWorkflows:
    """Permite al modelo crear, probar en dry-run, activar, ejecutar y exportar flujos n8n."""

    def __init__(
        self,
        db_path: Optional[str | Path] = None,
        lineas_rojas: Optional[VerificadorLineasRojas] = None,
    ) -> None:
        self._db_path = Path(db_path) if db_path else None
        self.lineas_rojas = lineas_rojas or VerificadorLineasRojas()
        self._workflows: dict[str, dict[str, Any]] = {}
        if self._db_path is not None:
            self._asegurar_tabla()
            self._cargar_todos()

    @contextmanager
    def _conectar(self) -> Iterator[sqlite3.Connection]:
        assert self._db_path is not None
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._db_path))
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _asegurar_tabla(self) -> None:
        with self._conectar() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS worker_workflows (
                    workflow_id TEXT PRIMARY KEY,
                    nombre TEXT NOT NULL,
                    trigger_json TEXT NOT NULL,
                    pasos_json TEXT NOT NULL,
                    verificado_dry_run INTEGER NOT NULL DEFAULT 0,
                    activo INTEGER NOT NULL DEFAULT 0
                )
                """
            )

    def _cargar_todos(self) -> None:
        with self._conectar() as conn:
            for wid, nombre, trig, pasos, verif, act in conn.execute(
                "SELECT workflow_id, nombre, trigger_json, pasos_json, verificado_dry_run, activo FROM worker_workflows"
            ):
                self._workflows[wid] = {
                    "workflow_id": wid,
                    "nombre": nombre,
                    "trigger": json.loads(trig),
                    "pasos": json.loads(pasos),
                    "verificado_dry_run": bool(verif),
                    "activo": bool(act),
                }

    def _guardar(self, wf: dict[str, Any]) -> None:
        if self._db_path is None:
            return
        with self._conectar() as conn:
            conn.execute(
                """
                INSERT INTO worker_workflows (workflow_id, nombre, trigger_json, pasos_json, verificado_dry_run, activo)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(workflow_id) DO UPDATE SET
                    nombre = excluded.nombre,
                    trigger_json = excluded.trigger_json,
                    pasos_json = excluded.pasos_json,
                    verificado_dry_run = excluded.verificado_dry_run,
                    activo = excluded.activo
                """,
                (
                    wf["workflow_id"],
                    wf["nombre"],
                    json.dumps(wf["trigger"]),
                    json.dumps(wf["pasos"]),
                    1 if wf["verificado_dry_run"] else 0,
                    1 if wf["activo"] else 0,
                ),
            )

    def crear_workflow(self, nombre: str, trigger: dict[str, Any], pasos: list[dict[str, Any]]) -> dict[str, Any]:
        if not str(nombre or "").strip():
            raise ValueError("El nombre del workflow es obligatorio.")
        if not pasos:
            raise ValueError("El workflow debe incluir al menos un paso.")
        wid = f"wf_{uuid.uuid4().hex[:8]}"
        pasos_norm = []
        for idx, p in enumerate(pasos):
            pid = str(p.get("id") or f"paso_{idx + 1}")
            tipo = str(p.get("tipo") or "sil").strip().lower()
            if tipo not in ("sil", "webhook", "condicion", "transform"):
                raise ValueError(f"Tipo de nodo no soportado: '{tipo}'.")
            pasos_norm.append(
                PasoWorkflow(
                    id=pid,
                    tipo=tipo,
                    operacion=str(p.get("operacion") or ""),
                    conector_id=str(p.get("conector_id") or ""),
                    parametros=dict(p.get("parametros") or {}),
                    coste_estimado=float(p.get("coste_estimado") or 0.0),
                ).a_dict()
            )
        wf = {
            "workflow_id": wid,
            "nombre": str(nombre).strip(),
            "trigger": dict(trigger or {"tipo": "manual"}),
            "pasos": pasos_norm,
            "verificado_dry_run": False,
            "activo": False,
        }
        self._workflows[wid] = wf
        self._guardar(wf)
        return dict(wf)

    def probar_workflow_dry_run(self, workflow_id: str) -> dict[str, Any]:
        """Prueba cada nodo en sandbox sin efectos reales y verifica Lineas Rojas antes de activar."""
        wf = self._workflows.get(workflow_id)
        if not wf:
            raise ValueError(f"Workflow '{workflow_id}' no encontrado.")

        traza: list[dict[str, Any]] = []
        todo_ok = True
        for paso in wf["pasos"]:
            tipo = paso["tipo"]
            op = paso["operacion"]
            es_ext = tipo == "webhook" or op in ("mail.send", "messaging.send_message", "drive.upload", "onedrive.upload")
            chk = self.lineas_rojas.verificar_accion(
                operacion=op or f"{tipo}.call",
                parametros=paso["parametros"],
                coste_estimado=paso.get("coste_estimado", 0.0),
                es_externo=es_ext,
            )
            if not chk["permitida"]:
                todo_ok = False
                traza.append({"paso": paso["id"], "ok": False, "motivo": chk["motivo"], "linea_roja": chk["linea_roja"]})
                continue

            if tipo == "sil" and op not in CATALOGO_OPERACIONES_SIL:
                todo_ok = False
                traza.append({"paso": paso["id"], "ok": False, "motivo": f"Operacion SIL desconocida: '{op}'."})
                continue

            traza.append({"paso": paso["id"], "ok": True, "modo": "dry_run_simulado", "operacion": op})

        wf["verificado_dry_run"] = todo_ok
        if not todo_ok:
            wf["activo"] = False
        self._guardar(wf)
        return {"ok": todo_ok, "workflow_id": workflow_id, "verificado_dry_run": todo_ok, "traza": traza}

    def activar_workflow(self, workflow_id: str) -> dict[str, Any]:
        wf = self._workflows.get(workflow_id)
        if not wf:
            raise ValueError(f"Workflow '{workflow_id}' no encontrado.")
        if not wf["verificado_dry_run"]:
            raise RuntimeError("No se puede activar un workflow sin pasar antes probar_workflow_dry_run().")
        wf["activo"] = True
        self._guardar(wf)
        return {"ok": True, "workflow_id": workflow_id, "activo": True}

    def ejecutar_workflow(
        self,
        workflow_id: str,
        despachador_sil: Optional[Any] = None,
        bunker_cerrado: bool = True,
        aprobaciones: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        wf = self._workflows.get(workflow_id)
        if not wf:
            raise ValueError(f"Workflow '{workflow_id}' no encontrado.")
        if not wf["activo"]:
            raise RuntimeError(f"Workflow '{workflow_id}' no esta activo.")

        resultados: dict[str, Any] = {}
        aprs = aprobaciones or {}
        for paso in wf["pasos"]:
            chk = self.lineas_rojas.verificar_accion(
                operacion=paso["operacion"] or f"{paso['tipo']}.call",
                parametros=paso["parametros"],
                coste_estimado=paso.get("coste_estimado", 0.0),
                es_externo=paso["tipo"] == "webhook",
                aprobacion_humana=paso["id"] in aprs,
            )
            if not chk["permitida"]:
                return {"ok": False, "paso_fallido": paso["id"], "motivo": chk["motivo"], "resultados": resultados}

            if paso["tipo"] == "sil" and despachador_sil is not None:
                res = despachador_sil.ejecutar_operacion(
                    conector_id=paso["conector_id"],
                    operacion=paso["operacion"],
                    parametros=paso["parametros"],
                    bunker_cerrado=bunker_cerrado,
                    aprobacion_id=aprs.get(paso["id"]),
                    clave_idempotencia=f"{workflow_id}_{paso['id']}",
                )
                resultados[paso["id"]] = res
                if not res.get("ok"):
                    return {"ok": False, "paso_fallido": paso["id"], "detalle": res, "resultados": resultados}
            else:
                resultados[paso["id"]] = {"ok": True, "tipo": paso["tipo"], "operacion": paso["operacion"]}

        return {"ok": True, "workflow_id": workflow_id, "resultados": resultados}

    def exportar_a_n8n_json(self, workflow_id: str) -> dict[str, Any]:
        """Exporta el workflow al formato JSON estandar importable en n8n."""
        wf = self._workflows.get(workflow_id)
        if not wf:
            raise ValueError(f"Workflow '{workflow_id}' no encontrado.")

        nodos = [
            {
                "id": "trigger_1",
                "name": f"Trigger ({wf['trigger'].get('tipo', 'manual')})",
                "type": "n8n-nodes-base.manualTrigger",
                "typeVersion": 1,
                "position": [200, 300],
                "parameters": dict(wf["trigger"]),
            }
        ]
        conexiones: dict[str, Any] = {}
        prev_name = nodos[0]["name"]

        for idx, paso in enumerate(wf["pasos"]):
            nombre_nodo = f"{paso['id']} ({paso['operacion'] or paso['tipo']})"
            n8n_type = "n8n-nodes-base.httpRequest" if paso["tipo"] == "webhook" else "n8n-nodes-base.executeCommand"
            nodos.append(
                {
                    "id": paso["id"],
                    "name": nombre_nodo,
                    "type": n8n_type,
                    "typeVersion": 1,
                    "position": [450 + idx * 240, 300],
                    "parameters": dict(paso["parametros"]),
                }
            )
            conexiones[prev_name] = {"main": [[{"node": nombre_nodo, "type": "main", "index": 0}]]}
            prev_name = nombre_nodo

        return {
            "name": wf["nombre"],
            "active": wf["activo"],
            "nodes": nodos,
            "connections": conexiones,
            "settings": {"executionOrder": "v1"},
        }
