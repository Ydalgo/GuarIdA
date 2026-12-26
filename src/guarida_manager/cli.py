# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""CLI automatizable de GuarIdA: setup, chat, models, doctor, projects y web (P2-5)."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA, _ruta_archivo_rutas_usuario
from guarida_manager.cache import GestorCache
from guarida_manager.comun.dependencias import APP_VERSION
from guarida_manager.services import (
    DiagnosticService,
    ModelService,
    ProjectService,
    formatear_error_humano,
)

VERSION_GUARIDA = APP_VERSION


def _debe_emitir_json(args: argparse.Namespace) -> bool:
    return bool(
        getattr(args, "json", False)
        or getattr(args, "compact", False)
        or getattr(args, "envelope", False)
    )


def _emitir_json(payload: Any, args: argparse.Namespace) -> None:
    datos = payload
    if getattr(args, "envelope", False) and isinstance(payload, dict) and "schema" not in payload:
        datos = {"schema": "guarida/v1", "ok": bool(payload.get("ok", True)), **payload}
    compact = bool(getattr(args, "compact", False))
    indent = None if compact else 2
    separators = (",", ":") if compact else None
    print(json.dumps(datos, ensure_ascii=False, indent=indent, separators=separators))


def _anadir_flags_salida(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="Salida en formato JSON.")
    parser.add_argument("--compact", action="store_true", help="Salida JSON compacta en una sola linea.")
    parser.add_argument("--envelope", action="store_true", help="Emite el sobre estructurado guarida/v1.")


def _imprimir_error_humano(exc: Exception, contexto: str = "") -> int:
    err = formatear_error_humano(exc, contexto=contexto)
    print(f"\n[!] {err.que_paso}")
    print(f"    Por que:   {err.por_que}")
    print(f"    Que hacer: {err.que_hacer}")
    print(f"    Detalles:  {err.detalles_tecnicos}")
    return 1


def _cmd_doctor(args: argparse.Namespace, cache: GestorCache) -> int:
    svc = DiagnosticService(gestor_cache=cache)
    res = svc.ejecutar_diagnostico()
    if _debe_emitir_json(args):
        _emitir_json(res, args)
        return 0 if res.get("ok") else 1

    hw = res["hardware"]
    print("\n=== GuarIdA Doctor ===")
    print(f"Hardware:   {hw.get('modelo_cpu')} | RAM {hw.get('ram_total_gb', 0):.1f} GB | GPU {hw.get('nombre_gpu_principal')}")
    print(f"Sandbox:    {res['sandbox']['backend']} (OS completo: {res['sandbox']['aislamiento_os_completo']})")
    print("Binarios:")
    for nombre, ruta in res["binarios"].items():
        estado = ruta if ruta else "NO INSTALADO"
        print(f"  - {nombre:<12} {estado}")
    print(f"Modelos locales: {res['modelos_locales_count']}")
    print(f"Proyectos:       {res['proyectos_count']}")
    if res["recomendaciones"]:
        print("\nRecomendaciones:")
        for rec in res["recomendaciones"]:
            print(f"  * {rec}")
    else:
        print("\nEstado: Todo listo para operar.")
    return 0


def _cmd_models(args: argparse.Namespace, cache: GestorCache) -> int:
    svc = ModelService(gestor_cache=cache)
    if args.download:
        try:
            ruta = svc.descargar_modelo(
                args.download,
                permitir_inseguro=bool(args.permitir_inseguro),
            )
            print(f"[OK] Modelo descargado en: {ruta}")
            return 0
        except Exception as exc:
            return _imprimir_error_humano(exc, contexto=f"Descarga '{args.download}'")

    if args.local:
        locales = svc.listar_locales()
        if args.json:
            print(json.dumps(locales, ensure_ascii=False, indent=2))
            return 0
        print(f"\nModelos locales ({len(locales)}):")
        for m in locales:
            print(f"  * {m['id']:<28} {m.get('tamano_mb', 0)} MB -> {m.get('ruta_local')}")
        return 0

    catalogo = svc.listar_catalogo(categoria=args.categoria)
    if args.json:
        print(json.dumps(catalogo, ensure_ascii=False, indent=2))
        return 0
    print(f"\nCatalogo de modelos ({len(catalogo)}):")
    for m in catalogo:
        sha_tag = "SHA256" if m.get("tiene_sha256") else "SIN-SHA"
        print(f"  * {m['id']:<28} [{m['categoria']:<10}] {m['tamano_gb']:.2f} GB [{sha_tag}] - {m['nombre_legible']}")
    return 0


def _cmd_projects(args: argparse.Namespace, cache: GestorCache) -> int:
    svc = ProjectService(gestor_cache=cache)
    if args.index:
        try:
            res = svc.indexar_directorio(args.index, nombre=args.nombre)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                proy = res["proyecto"]
                r = res["resumen"]
                print(f"[OK] Proyecto '{proy['nombre']}' ({proy['id']}) indexado: {r.get('total_archivos', 0)} archivo(s).")
            return 0
        except Exception as exc:
            return _imprimir_error_humano(exc, contexto="Indexacion de proyecto")

    lista = svc.listar_proyectos()
    if args.json:
        print(json.dumps(lista, ensure_ascii=False, indent=2))
        return 0
    print(f"\nProyectos registrados ({len(lista)}):")
    for p in lista:
        print(f"  * {p['id']:<16} {p['nombre']:<25} {p['ruta_directorio']}")
    return 0


def _cmd_setup(args: argparse.Namespace, cache: GestorCache) -> int:
    if args.auto:
        from guarida_manager.menu import opcion_modo_automatico

        opcion_modo_automatico(cache)
        return 0
    return _cmd_doctor(args, cache)


def _cmd_chat(_args: argparse.Namespace, cache: GestorCache) -> int:
    from guarida_manager.menu import opcion_asistente_configuracion_llm

    opcion_asistente_configuracion_llm(cache)
    return 0


def _cmd_update(args: argparse.Namespace, _cache: GestorCache) -> int:
    from guarida_manager.downloader.self_updater import GestorActualizacionGuarida

    try:
        if getattr(args, "auto", False):
            res = GestorActualizacionGuarida.comprobar_actualizacion_con_ttl(rama=args.rama)
        elif args.check:
            res = GestorActualizacionGuarida.comprobar_actualizacion(rama=args.rama)
        else:
            res = GestorActualizacionGuarida.aplicar_actualizacion(rama=args.rama)
        if _debe_emitir_json(args):
            _emitir_json(res, args)
            return 0
        if getattr(args, "auto", False):
            print(f"[AUTO-UPDATE] estado={res.get('estado')} hay_actualizacion={res.get('hay_actualizacion')}")
        elif args.check:
            if res.get("hay_actualizacion"):
                n = len(res.get("archivos_cambiados") or [])
                print(
                    f"[ACTUALIZACION] GuarIdA {res.get('version_actual')} -> {res.get('version_remota')} "
                    f"({res.get('modo')}, {n} archivo(s) nuevos/modificados)"
                )
            else:
                print(f"[OK] GuarIdA al dia ({res.get('version_actual') or 'sin cambios'}).")
        else:
            print(f"[OK] {res.get('mensaje')}")
        return 0
    except Exception as exc:
        return _imprimir_error_humano(exc, contexto="Actualizacion de GuarIdA")


def _ejecutar_acciones_desinstalacion(
    *,
    dry_run: bool,
    purge: bool,
    keep_package: bool,
    datos_ruta: Path,
    rutas_cfg: Path,
    inst: dict[str, Any],
    pip_runner: Optional[Any],
) -> list[dict[str, Any]]:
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


def _cmd_uninstall(
    args: argparse.Namespace,
    _cache: GestorCache,
    *,
    dir_datos: Optional[Path] = None,
    archivo_rutas: Optional[Path] = None,
    pip_runner: Optional[Any] = None,
) -> int:
    from guarida_manager.services.diagnostic_service import _detectar_modo_instalacion

    dry_run = bool(getattr(args, "dry_run", False))
    purge = bool(getattr(args, "purge", False))
    keep_package = bool(getattr(args, "keep_package", False))
    datos_ruta = Path(dir_datos) if dir_datos is not None else DIRECTORIO_RAIZ_GUARIDA
    rutas_cfg = Path(archivo_rutas) if archivo_rutas is not None else _ruta_archivo_rutas_usuario()
    inst = _detectar_modo_instalacion()
    acciones = _ejecutar_acciones_desinstalacion(
        dry_run=dry_run,
        purge=purge,
        keep_package=keep_package,
        datos_ruta=datos_ruta,
        rutas_cfg=rutas_cfg,
        inst=inst,
        pip_runner=pip_runner,
    )
    res = {
        "schema": "guarida/v1",
        "ok": True,
        "dry_run": dry_run,
        "purge": purge,
        "keep_package": keep_package,
        "instalacion": inst,
        "acciones": acciones,
    }
    if _debe_emitir_json(args):
        _emitir_json(res, args)
        return 0
    etiqueta = "[DRY-RUN]" if dry_run else "[OK]"
    print(f"{etiqueta} Desinstalacion de GuarIdA ({len(acciones)} accion(es)):")
    for a in acciones:
        print(f"  - {a['tipo']}: {a.get('ruta') or 'guarida-manager'} (ejecutado={a['ejecutado']})")
    return 0


def _cmd_web(args: argparse.Namespace, _cache: GestorCache) -> int:
    from guarida_manager.web.__main__ import main as iniciar_web_cli

    web_args: list[str] = []
    if args.host:
        web_args.extend(["--host", args.host])
    if args.port is not None:
        web_args.extend(["--port", str(args.port)])
    if args.no_browser:
        web_args.append("--no-browser")
    if args.lan:
        web_args.append("--lan")
    if args.tunel:
        web_args.append("--tunel")
    if getattr(args, "facil", False):
        web_args.append("--facil")
    iniciar_web_cli(web_args)
    return 0


def _worker_start(svc: Any, args: argparse.Namespace) -> int:
    procesadas = svc.start_loop(poll_interval_s=0.5) if getattr(args, "daemon", False) else len(svc.run_until_idle())
    res = {"ok": True, "processed_tasks": procesadas, "health": svc.get_health()}
    print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else f"[OK] Worker proceso {procesadas} tarea(s).")
    return 0


def _worker_submit(svc: Any, args: argparse.Namespace) -> int:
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


def _worker_capabilities(svc: Any, args: argparse.Namespace) -> int:
    caps = svc.list_capabilities()
    if args.json:
        print(json.dumps({"capabilities": caps}, ensure_ascii=False, indent=2))
    else:
        print(f"\nCapacidades del Local Worker ({len(caps)}):")
        for c in caps:
            print(f"  * {c['capability_id']:<26} v{c['version']} [{c['state']}] Dom-{c['risk_domain']}")
    return 0


def _cmd_worker(args: argparse.Namespace, cache: GestorCache) -> int:
    from guarida_manager.worker.service import WorkerService

    svc = WorkerService(db_path=cache.ruta_db_config.parent / "worker.db")
    accion = getattr(args, "worker_cmd", None) or "status"
    handlers = {"start": _worker_start, "submit": _worker_submit, "capabilities": _worker_capabilities}
    if accion in handlers:
        return handlers[accion](svc, args)
    if accion == "metrics":
        met = svc.get_metrics()
        print(json.dumps(met, ensure_ascii=False, indent=2) if args.json else f"\nMetricas Local Worker: total={met['total_tasks']} ahorro_llm={met['deterministic_or_cached_pct']}%")
        return 0
    health = svc.get_health()
    print(json.dumps(health, ensure_ascii=False, indent=2) if args.json else f"\nLocal Worker: {health['status']} | en_cola={health['queued_tasks']} | activas={health['active_capabilities']}")
    return 0


def _cmd_serve(args: argparse.Namespace, cache: GestorCache) -> int:
    from guarida_manager.inference_server import obtener_perfil_servidor
    from guarida_manager.inference_server.easy_setup import ejecutar_worker_cli_desde_perfil

    if getattr(args, "json", False):
        perfil = obtener_perfil_servidor(cache)
        resumen = {
            "modo": "serve",
            "host": args.host,
            "port": int(args.port),
            "cierre_inactividad": False,
            "sin_spa": True,
            "cargar_embeddings": bool(args.with_rag),
            "with_mcp": bool(args.with_mcp),
            "solo_modo": args.solo_modo,
            "modos_configurados": sorted(list((perfil.get("modos") or {}).keys())),
        }
        print(json.dumps(resumen, indent=2, ensure_ascii=False))
        return 0

    return ejecutar_worker_cli_desde_perfil(
        cache,
        host=args.host,
        port=int(args.port),
        solo_modo=args.solo_modo,
    )


def _registrar_subcomandos_entorno(sub: argparse._SubParsersAction[Any]) -> None:
    p_setup = sub.add_parser("setup", help="Verifica o aprovisiona el entorno local.")
    p_setup.add_argument("--auto", action="store_true", help="Ejecuta el modo automatico de hardware y modelos.")
    _anadir_flags_salida(p_setup)

    sub.add_parser("chat", help="Inicia el chat interactivo en terminal.")

    p_models = sub.add_parser("models", help="Lista o descarga modelos del catalogo.")
    p_models.add_argument("--local", action="store_true", help="Muestra solo modelos instalados localmente.")
    p_models.add_argument("--categoria", type=str, default=None, help="Filtra por categoria.")
    p_models.add_argument("--download", type=str, default=None, help="Descarga un modelo por ID.")
    p_models.add_argument("--permitir-inseguro", action="store_true", help="Autoriza descarga sin SHA-256 esperado.")
    _anadir_flags_salida(p_models)

    p_doc = sub.add_parser("doctor", help="Diagnostico de hardware, binarios, sandbox y modelos.")
    _anadir_flags_salida(p_doc)

    p_proj = sub.add_parser("projects", help="Lista o indexa proyectos locales.")
    p_proj.add_argument("--index", type=str, default=None, help="Ruta del directorio a indexar.")
    p_proj.add_argument("--nombre", type=str, default=None, help="Nombre opcional del proyecto.")
    _anadir_flags_salida(p_proj)


def _registrar_subcomandos_ciclo_vida(sub: argparse._SubParsersAction[Any]) -> None:
    p_web = sub.add_parser("web", help="Inicia la interfaz web autoalojada de GuarIdA.")
    p_web.add_argument("--host", type=str, default=None)
    p_web.add_argument("--port", type=int, default=None)
    p_web.add_argument("--no-browser", action="store_true")
    p_web.add_argument("--lan", action="store_true")
    p_web.add_argument("--tunel", action="store_true")
    p_web.add_argument("--facil", action="store_true")

    p_upd = sub.add_parser("update", help="Comprueba o aplica actualizaciones incrementales de GuarIdA desde GitHub.")
    p_upd.add_argument("--check", action="store_true", help="Solo comprueba si hay cambios nuevos sin aplicarlos.")
    p_upd.add_argument("--auto", action="store_true", help="Comprobacion silenciosa con TTL de 24 h y opt-out.")
    p_upd.add_argument("--rama", type=str, default=None, help="Rama de GitHub a consultar (por defecto la actual o main).")
    _anadir_flags_salida(p_upd)

    p_uninst = sub.add_parser("uninstall", help="Desinstala GuarIdA preservando datos salvo --purge.")
    p_uninst.add_argument("--dry-run", action="store_true", help="Muestra las acciones sin borrar ni desinstalar.")
    p_uninst.add_argument("--purge", action="store_true", help="Elimina tambien la carpeta de datos y modelos.")
    p_uninst.add_argument("--keep-package", action="store_true", help="No desinstala el paquete pip global.")
    _anadir_flags_salida(p_uninst)

    p_serve = sub.add_parser("serve", help="Arranca el modo servidor de inferencia ligero (ADR-033).")
    p_serve.add_argument("--host", type=str, default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8083)
    p_serve.add_argument("--solo-modo", type=str, default=None, help="Limita a un unico modo (guarida-rapido|guarida-chat|guarida-potente).")
    p_serve.add_argument("--with-mcp", action="store_true", help="Habilita servidor MCP stdio.")
    p_serve.add_argument("--with-rag", action="store_true", help="Carga embeddings para RAG externo.")
    p_serve.add_argument("--json", action="store_true", help="Salida en formato JSON.")
    sub.add_parser("tui", help="Abre el menu interactivo simplificado.")


def _registrar_subcomandos_worker(sub: argparse._SubParsersAction[Any]) -> None:
    p_worker = sub.add_parser("worker", help="Gestiona el subsistema GuarIdA Local Worker.")
    w_sub = p_worker.add_subparsers(dest="worker_cmd")
    for nombre, ayuda in (
        ("start", "Procesa la cola del Local Worker."),
        ("status", "Estado de colas y salud del Local Worker."),
        ("capabilities", "Lista capacidades registradas del Local Worker."),
        ("metrics", "Muestra metricas de economia de inteligencia."),
    ):
        wp = w_sub.add_parser(nombre, help=ayuda)
        if nombre == "start":
            wp.add_argument("--daemon", action="store_true", help="Mantiene el bucle continuo.")
        wp.add_argument("--json", action="store_true", help="Salida en formato JSON.")

    w_submit = w_sub.add_parser("submit", help="Encola o ejecuta una tarea en el Local Worker.")
    w_submit.add_argument("--type", required=True, type=str, help="Tipo de tarea determinista.")
    w_submit.add_argument("--project", type=str, default=None, help="ID de proyecto.")
    w_submit.add_argument("--input", type=str, default=None, help="Payload JSON.")
    w_submit.add_argument("--idempotency-key", type=str, default=None, help="Clave de idempotencia.")
    w_submit.add_argument("--wait", action="store_true", help="Ejecuta inmediatamente y espera resultado.")
    w_submit.add_argument("--json", action="store_true", help="Salida en formato JSON.")


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="guarida",
        description="GuarIdA CLI/TUI — IA local segura, offline-first y verificable.",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {VERSION_GUARIDA}")
    sub = parser.add_subparsers(dest="subcomando")
    _registrar_subcomandos_entorno(sub)
    _registrar_subcomandos_ciclo_vida(sub)
    _registrar_subcomandos_worker(sub)
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if "--web" in raw:
        from guarida_manager.web.__main__ import main as iniciar_web_cli

        iniciar_web_cli([a for a in raw if a != "--web"])
        return 0

    parser = construir_parser()
    args = parser.parse_args(raw)
    if not args.subcomando or args.subcomando == "tui":
        from guarida_manager.menu import iniciar_menu

        iniciar_menu()
        return 0

    cache = GestorCache()
    despacho = {
        "doctor": _cmd_doctor,
        "models": _cmd_models,
        "projects": _cmd_projects,
        "setup": _cmd_setup,
        "chat": _cmd_chat,
        "update": _cmd_update,
        "uninstall": _cmd_uninstall,
        "web": _cmd_web,
        "worker": _cmd_worker,
        "serve": _cmd_serve,
    }
    return despacho[args.subcomando](args, cache)


if __name__ == "__main__":
    raise SystemExit(main())
