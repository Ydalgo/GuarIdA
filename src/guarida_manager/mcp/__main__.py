# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Punto de entrada CLI para ejecutar el servidor MCP de GuarIdA con python -m guarida_manager.mcp."""

from guarida_manager.mcp.server import ServidorMCPGuarida


def main() -> None:
    """Inicia el bucle JSON-RPC 2.0 del servidor MCP sobre stdio."""
    ServidorMCPGuarida().servir_stdio()


if __name__ == "__main__":
    main()
