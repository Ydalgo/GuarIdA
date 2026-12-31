# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Generador de subgrafos Mermaid 1-2 saltos y paginacion para grafo AST / MCP (F8)."""

from __future__ import annotations

from collections import deque
from typing import Any, Sequence


def _id_mermaid(texto: str) -> str:
    limpio = "".join(ch if ch.isalnum() else "_" for ch in str(texto))
    return f"n_{limpio}" if limpio else "n_empty"


def _label_mermaid(texto: str) -> str:
    return str(texto).replace('"', "'").replace("[", "(").replace("]", ")")


def generar_subgrafo_mermaid(
    aristas: Sequence[tuple[str, str]],
    nodo_raiz: str,
    *,
    max_saltos: int = 2,
    limite_nodos: int = 40,
) -> str:
    """Construye un flowchart Mermaid de 1 a 2 saltos desde `nodo_raiz`."""
    saltos = max(1, min(2, int(max_saltos)))
    max_n = max(1, int(limite_nodos))
    adj: dict[str, list[str]] = {}
    for src, dst in aristas:
        adj.setdefault(str(src), []).append(str(dst))
        adj.setdefault(str(dst), [])

    visitados: dict[str, int] = {str(nodo_raiz): 0}
    cola: deque[str] = deque([str(nodo_raiz)])
    aristas_sub: list[tuple[str, str]] = []

    while cola and len(visitados) <= max_n:
        actual = cola.popleft()
        dist = visitados[actual]
        if dist >= saltos:
            continue
        for vecino in adj.get(actual, []):
            if vecino not in visitados:
                if len(visitados) >= max_n:
                    break
                visitados[vecino] = dist + 1
                cola.append(vecino)
            aristas_sub.append((actual, vecino))

    lineas = ["flowchart LR"]
    for nodo in visitados:
        nid = _id_mermaid(nodo)
        lbl = _label_mermaid(nodo)
        lineas.append(f'  {nid}["{lbl}"]')
    for src, dst in aristas_sub:
        if src in visitados and dst in visitados:
            lineas.append(f"  {_id_mermaid(src)} --> {_id_mermaid(dst)}")
    return "\n".join(lineas)


def paginar_resultados(
    items: Sequence[Any],
    *,
    offset: int = 0,
    limit: int = 50,
) -> dict[str, Any]:
    """Pagina listas de nodos/aristas para respuestas MCP acotadas."""
    off = max(0, int(offset))
    lim = max(1, min(200, int(limit)))
    total = len(items)
    pagina = list(items[off : off + lim])
    return {
        "items": pagina,
        "total": total,
        "offset": off,
        "limit": lim,
        "has_more": (off + lim) < total,
        "next_offset": (off + lim) if (off + lim) < total else None,
    }
