# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Fachada dinamica sobre MotorMSDA para consultar y gestionar los bloques 1 a 4."""

from __future__ import annotations

from typing import Any, Optional

from guarida_manager.msda.engine import MotorMSDA
from guarida_manager.msda.templates import PlantillaMSDA


class CatalogoDinamicoMSDA:
    """Capa de acceso dinamico a catalogos, manifiestos, perfiles CAM, tuning y ground-truth."""

    def __init__(self, motor: MotorMSDA) -> None:
        self.motor = motor

    # -- Bloque 1: Modelos y Roles ----------------------------------------
    def listar_modelos(
        self,
        *,
        categoria: Optional[str] = None,
        ram_max_gb: Optional[float] = None,
    ) -> list[dict[str, Any]]:
        items = [x["datos"] for x in self.motor.listar_catalogo("modelos")]
        if categoria:
            cat = categoria.strip().lower()
            items = [m for m in items if str(m.get("categoria", "")).lower() == cat]
        if ram_max_gb is not None:
            items = [m for m in items if float(m.get("ram_minima_gb", 0.0)) <= ram_max_gb]
        return items

    def obtener_modelo(self, modelo_id: str) -> Optional[dict[str, Any]]:
        reg = self.motor.obtener_item_catalogo("modelos", modelo_id)
        return reg["datos"] if reg else None

    def registrar_modelo(self, datos: dict[str, Any], *, protegido: bool = False) -> dict[str, Any]:
        modelo_id = str(datos["id"]).strip()
        return self.motor.registrar_item_catalogo("modelos", modelo_id, datos, protegido=protegido)

    def listar_roles(self) -> list[dict[str, Any]]:
        return [x["datos"] for x in self.motor.listar_catalogo("roles")]

    # -- Bloque 2: Manifiestos, Checksums y Paquetes -----------------------
    def obtener_manifiesto_herramienta(self, tool_id: str) -> Optional[dict[str, Any]]:
        reg = self.motor.obtener_item_catalogo("manifiestos_herramientas", tool_id)
        return reg["datos"] if reg else None

    def obtener_checksum_llama(self, nombre_archivo: str) -> Optional[str]:
        reg = self.motor.obtener_item_catalogo("checksums_llama", nombre_archivo)
        return str(reg["datos"]["sha256"]) if reg else None

    def obtener_paquetes_pip(self, paquete: str) -> Optional[list[str]]:
        reg = self.motor.obtener_item_catalogo("paquetes_python", paquete)
        if not reg:
            return None
        return list(reg["datos"].get("specs") or [])

    # -- Bloque 3: CAM (Prompts, Perfiles de Muestreo y Clasificador) ------
    def listar_perfiles_cam(self) -> list[dict[str, Any]]:
        return [x["datos"] for x in self.motor.listar_catalogo("perfiles_cam")]

    def obtener_perfil_cam(self, perfil_id: str) -> Optional[dict[str, Any]]:
        reg = self.motor.obtener_item_catalogo("perfiles_cam", perfil_id)
        return reg["datos"] if reg else None

    def obtener_mapeo_clasificador_cam(self) -> dict[str, str]:
        reg = self.motor.obtener_item_catalogo("clasificador_cam", "categoria_a_perfil")
        return dict(reg["datos"]) if reg else {}

    def obtener_prompt_madre(self, plantilla_id: str) -> Optional[PlantillaMSDA]:
        return self.motor.obtener_plantilla(plantilla_id)

    # -- Bloque 4: Tuning, Escenarios y Ground Truth -----------------------
    def obtener_perfil_tuning(self, tipo: str, nombre: str) -> Optional[dict[str, Any]]:
        reg = self.motor.obtener_item_catalogo("perfiles_tuning", f"{tipo}:{nombre.lower()}")
        return reg["datos"] if reg else None

    def listar_escenarios_tuning(self, especialidad: Optional[str] = None) -> list[dict[str, Any]]:
        items = [x["datos"] for x in self.motor.listar_catalogo("escenarios_tuning")]
        if especialidad:
            esp = especialidad.strip().lower()
            items = [i for i in items if i.get("especialidad") in ("general", esp)]
        return items

    def listar_casos_ground_truth(
        self,
        *,
        categoria: Optional[str] = None,
        split: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        items = [x["datos"] for x in self.motor.listar_catalogo("ground_truth")]
        if categoria:
            items = [c for c in items if c.get("categoria") == categoria]
        if split:
            sp = split.strip().upper()
            items = [c for c in items if str(c.get("split", "")).upper() == sp]
        return items

    # -- Bloque 5: RAG Especialidades -------------------------------------
    def listar_especialidades_rag(self) -> list[dict[str, Any]]:
        return [x["datos"] for x in self.motor.listar_catalogo("rag_especialidades")]

    def obtener_especialidad_rag(self, especialidad: str) -> Optional[dict[str, Any]]:
        reg = self.motor.obtener_item_catalogo("rag_especialidades", especialidad)
        return reg["datos"] if reg else None

    def registrar_especialidad_rag(
        self, datos: dict[str, Any], *, protegido: bool = False
    ) -> dict[str, Any]:
        esp_id = str(datos["especialidad"]).strip()
        return self.motor.registrar_item_catalogo(
            "rag_especialidades", esp_id, datos, protegido=protegido
        )

    # -- Bloque 6: Apoyo Clinico (Lexicones y Plantilla Informe) -----------
    def listar_lexicones_clinicos(self) -> list[dict[str, Any]]:
        return [x["datos"] for x in self.motor.listar_catalogo("clinica_lexicones")]

    def obtener_lexicon_clinico(self, nombre: str) -> Optional[list[str]]:
        reg = self.motor.obtener_item_catalogo("clinica_lexicones", nombre)
        return list(reg["datos"].get("terminos") or []) if reg else None

    # -- Bloque 7: Politicas y Flujos Multi-Agente -------------------------
    def obtener_politica_agentes(
        self, politica_id: str = "seguridad_worktree"
    ) -> Optional[dict[str, Any]]:
        reg = self.motor.obtener_item_catalogo("politicas_agentes", politica_id)
        return reg["datos"] if reg else None

    def obtener_flujo_agentes(
        self, flujo_id: str = "coder_tester_reviewer"
    ) -> Optional[dict[str, Any]]:
        reg = self.motor.obtener_item_catalogo("flujos_agentes", flujo_id)
        return reg["datos"] if reg else None

    # -- Bloque 8: Web UI Dinamica -----------------------------------------
    def listar_fases_ui(self) -> list[dict[str, Any]]:
        items = [x["datos"] for x in self.motor.listar_catalogo("ui_fases")]
        items.sort(key=lambda f: int(f.get("orden", 0)))
        return items
