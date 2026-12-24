# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio compartido de gestion de modelos locales y catalogo (Web + TUI/CLI)."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager import menu_actions
from guarida_manager.cache import GestorCache
from guarida_manager.downloader.compliance import RegionNormativa
from guarida_manager.downloader.models import CatalogoModelos, DescargadorModelos


class ModelService:
    """Centraliza catalogo, inventario local, descarga segura y auto-afinamiento."""

    def __init__(
        self,
        gestor_cache: Optional[GestorCache] = None,
        directorio_modelos: Optional[Path] = None,
    ) -> None:
        self.cache = gestor_cache or GestorCache()
        self.directorio_modelos = directorio_modelos

    def listar_catalogo(self, categoria: Optional[str] = None) -> list[dict[str, Any]]:
        cat_norm = str(categoria or "").strip().lower()
        salida: list[dict[str, Any]] = []
        for m in list(CatalogoModelos.MODELOS.values()):
            if cat_norm and m.categoria.lower() != cat_norm:
                continue
            d = asdict(m)
            d["tiene_sha256"] = bool(m.sha256_esperado)
            salida.append(d)
        return salida

    def listar_locales(self) -> list[dict[str, Any]]:
        return menu_actions.obtener_modelos_locales(
            self.cache,
            directorio_modelos=self.directorio_modelos,
        )

    def descargar_modelo(
        self,
        modelo_id: str,
        region: RegionNormativa = RegionNormativa.ES_EU,
        permitir_inseguro: bool = False,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
    ) -> Path:
        dm = DescargadorModelos(
            directorio_modelos=self.directorio_modelos,
            gestor_cache=self.cache,
        )
        return dm.descargar_modelo(
            modelo_id,
            region=region,
            callback_progreso=callback_progreso,
            permitir_inseguro=permitir_inseguro,
        )

    def afinar_modelo(self, modelo_id: str, ruta_local: Optional[Path] = None, forzar: bool = False) -> Any:
        return menu_actions.afinar_modelo_automatico(
            self.cache,
            modelo_id=modelo_id,
            ruta_local=ruta_local,
            forzar=forzar,
        )
