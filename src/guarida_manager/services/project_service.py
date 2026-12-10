# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio compartido de proyectos e indexacion RAG/AST (Web + TUI/CLI)."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager.cache import GestorCache
from guarida_manager.proyectos import GestorProyectos


class ProjectService:
    """Unifica registro, indexacion, busqueda hibrida y borrado de proyectos."""

    def __init__(
        self,
        gestor_cache: Optional[GestorCache] = None,
        gestor_proyectos: Optional[GestorProyectos] = None,
    ) -> None:
        self.cache = gestor_cache or GestorCache()
        self.proyectos = gestor_proyectos or GestorProyectos(gestor_cache=self.cache)

    def listar_proyectos(self) -> list[dict[str, Any]]:
        return self.proyectos.listar_proyectos()

    def indexar_directorio(
        self,
        ruta_directorio: str | Path,
        nombre: Optional[str] = None,
        modelo_emb_id: Optional[str] = None,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
    ) -> dict[str, Any]:
        ruta = Path(ruta_directorio).expanduser().resolve()
        if not ruta.is_dir():
            raise FileNotFoundError(f"El directorio del proyecto no existe: {ruta}")
        nom = (nombre or ruta.name).strip() or "Proyecto"
        proy = self.proyectos.crear_proyecto(nombre=nom, ruta_directorio=str(ruta))
        resumen = self.proyectos.escanear_e_indexar_proyecto(
            proyecto_id=proy.id,
            modelo_emb_id=modelo_emb_id or "",
            callback_progreso=callback_progreso,
        )
        return {"proyecto": asdict(proy), "resumen": resumen}

    def buscar_contexto(self, proyecto_id: str, consulta: str, top_k: int = 5) -> list[dict[str, Any]]:
        return self.proyectos.buscar_contexto_hibrido(
            proyecto_id=proyecto_id,
            consulta=consulta,
            top_k=top_k,
        )

    def eliminar_proyecto(self, proyecto_id: str) -> bool:
        return self.proyectos.eliminar_proyecto(proyecto_id)
