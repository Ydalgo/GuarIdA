# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Punto de entrada CLI para lanzar la interfaz web autoalojada de GuarIdA."""

import argparse
from typing import Optional

from guarida_manager.web.server import ejecutar_web_hasta_cierre, iniciar_servidor_web


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(
        description="Servidor web autoalojado de GuarIdA (interfaz estilo Antigravity IDE)."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Interfaz local de escucha")
    parser.add_argument("--port", type=int, default=8080, help="Puerto TCP preferido")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="No abrir automáticamente el navegador al iniciar",
    )
    parser.add_argument(
        "--remoto",
        "--remote",
        action="store_true",
        help="Abrir túnel HTTPS público (cloudflared) con código de acceso",
    )
    parser.add_argument(
        "--auto-close",
        action="store_true",
        help="Cerrar automáticamente GuarIdA al cerrar la pestaña del navegador",
    )
    parser.add_argument(
        "--facil",
        action="store_true",
        help="Abrir directamente el asistente simplificado para usuarios noveles (/facil)",
    )
    args = parser.parse_args(argv)
    ruta_inicial = "/facil" if getattr(args, "facil", False) else "/"
    if args.auto_close and not args.remoto:
        ejecutar_web_hasta_cierre(
            host=args.host,
            port=args.port,
            abrir_navegador=not args.no_browser,
            minimizar_consola=False,
            ruta_inicial=ruta_inicial,
        )
    else:
        iniciar_servidor_web(
            host=args.host,
            port=args.port,
            abrir_navegador=not args.no_browser,
            remoto=args.remoto,
            ruta_inicial=ruta_inicial,
        )


if __name__ == "__main__":
    main()
