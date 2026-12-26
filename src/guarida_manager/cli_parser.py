# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Construccion declarativa del parser CLI de GuarIdA."""

from __future__ import annotations

import argparse
from typing import Any, Callable


def _registrar_subcomandos_entorno(
    sub: argparse._SubParsersAction[Any],
    anadir_flags_salida: Callable[[argparse.ArgumentParser], None],
) -> None:
    p_setup = sub.add_parser("setup", help="Verifica o aprovisiona el entorno local.")
    p_setup.add_argument("--auto", action="store_true", help="Ejecuta el modo automatico de hardware y modelos.")
    anadir_flags_salida(p_setup)

    sub.add_parser("chat", help="Inicia el chat interactivo en terminal.")

    p_models = sub.add_parser("models", help="Lista o descarga modelos del catalogo.")
    p_models.add_argument("--local", action="store_true", help="Muestra solo modelos instalados localmente.")
    p_models.add_argument("--categoria", type=str, default=None, help="Filtra por categoria.")
    p_models.add_argument("--download", type=str, default=None, help="Descarga un modelo por ID.")
    p_models.add_argument("--permitir-inseguro", action="store_true", help="Autoriza descarga sin SHA-256 esperado.")
    anadir_flags_salida(p_models)

    p_doc = sub.add_parser("doctor", help="Diagnostico de hardware, binarios, sandbox y modelos.")
    anadir_flags_salida(p_doc)

    p_proj = sub.add_parser("projects", help="Lista o indexa proyectos locales.")
    p_proj.add_argument("--index", type=str, default=None, help="Ruta del directorio a indexar.")
    p_proj.add_argument("--nombre", type=str, default=None, help="Nombre opcional del proyecto.")
    anadir_flags_salida(p_proj)


def _registrar_subcomandos_ciclo_vida(
    sub: argparse._SubParsersAction[Any],
    anadir_flags_salida: Callable[[argparse.ArgumentParser], None],
) -> None:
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
    anadir_flags_salida(p_upd)

    p_uninst = sub.add_parser("uninstall", help="Desinstala GuarIdA preservando datos salvo --purge.")
    p_uninst.add_argument("--dry-run", action="store_true", help="Muestra las acciones sin borrar ni desinstalar.")
    p_uninst.add_argument("--purge", action="store_true", help="Elimina tambien la carpeta de datos y modelos.")
    p_uninst.add_argument("--keep-package", action="store_true", help="No desinstala el paquete pip global.")
    anadir_flags_salida(p_uninst)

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


def construir_parser_cli(
    version: str,
    anadir_flags_salida: Callable[[argparse.ArgumentParser], None],
) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="guarida",
        description="GuarIdA CLI/TUI — IA local segura, offline-first y verificable.",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {version}")
    sub = parser.add_subparsers(dest="subcomando")
    _registrar_subcomandos_entorno(sub, anadir_flags_salida)
    _registrar_subcomandos_ciclo_vida(sub, anadir_flags_salida)
    _registrar_subcomandos_worker(sub)
    return parser
