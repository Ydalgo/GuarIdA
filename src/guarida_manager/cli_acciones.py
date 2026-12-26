# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Acciones auxiliares de CLI para desinstalacion y subcomandos de Local Worker."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional


def ejecutar_acciones_desinstalacion(
    *,
    dry_run: bool,
    purge: bool,
    keep_package: bool,
    datos_ruta: Path,
    rutas_cfg: Path,
    inst: dict[str, Any],
    pip_runner: Optional[Any],
) -> list[dict[str, Any]]:
    """Calcula y opcionalmente ejecuta las acciones de desinstalacion de GuarIdA."""
    acciones: list[dict[str, Any]] = []
    if rutas_cfg.exists():
        accion = {"tipo": "eliminar_rutas_cfg", "ruta": str(rutas_cfg), "ejecutado": False}
        if not dry_run:
            rutas_cfg.unlink()
            accion["ejecutado"] = True
        acciones.append(accion)

    if purge and datos_ruta.exists():
        accion = {"tipo": "purgar_datos", "ruta": str(datos_ruta), "ejecutado": False}
        if not dry_run:
            shutil.rmtree(datos_ruta)
            accion["ejecutado"] = True
        acciones.append(accion)
    elif datos_ruta.exists():
        acciones.append({"tipo": "preservar_datos", "ruta": str(datos_ruta), "ejecutado": False})

    if (not keep_package) and inst.get("modo") == "global_no_editable":
        cmd_pip = [sys.executable, "-m", "pip", "uninstall", "-y", "guarida-manager"]
        accion = {"tipo": "pip_uninstall", "comando": cmd_pip, "ejecutado": False}
        if not dry_run:
            proc = (pip_runner or subprocess.run)(cmd_pip, capture_output=True, text=True, check=False)
            accion["ejecutado"] = proc.returncode == 0
            accion["returncode"] = proc.returncode
        acciones.append(accion)
    return acciones


def worker_start(svc: Any, args: argparse.Namespace) -> int:
    procesadas = svc.start_loop(poll_interval_s=0.5) if getattr(args, "daemon", False) else len(svc.run_until_idle())
    res = {"ok": True, "processed_tasks": procesadas, "health": svc.get_health()}
    print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else f"[OK] Worker proceso {procesadas} tarea(s).")
    return 0


def worker_submit(svc: Any, args: argparse.Namespace) -> int:
    if not args.type:
        raise ValueError("El parametro --type es obligatorio para 'guarida worker submit'.")
    payload = json.loads(args.input) if args.input else {}
    if not isinstance(payload, dict):
        raise ValueError("El parametro --input debe ser un objeto JSON.")
    tarea = svc.submit_task(
        task_type=args.type, payload=payload, project_id=args.project,
        requester_agent="cli", idempotency_key=args.idempotency_key, execute_now=bool(args.wait),
    )
    print(json.dumps(tarea, ensure_ascii=False, indent=2) if args.json else f"[OK] Tarea {tarea['task_id']} ({tarea['task_type']}): {tarea['status']}")
    return 0


def worker_capabilities(svc: Any, args: argparse.Namespace) -> int:
    caps = svc.list_capabilities()
    if args.json:
        print(json.dumps({"capabilities": caps}, ensure_ascii=False, indent=2))
    else:
        print(f"\nCapacidades del Local Worker ({len(caps)}):")
        for c in caps:
            print(f"  * {c['capability_id']:<26} v{c['version']} [{c['state']}] Dom-{c['risk_domain']}")
    return 0
