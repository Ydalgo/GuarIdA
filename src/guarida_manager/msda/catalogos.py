# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Fachada dinamica sobre MotorMSDA para consultar y gestionar los bloques 1 a 4."""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import urlparse

from guarida_manager.downloader.compliance import (
    EstadoCumplimiento,
    GestorCumplimientoNormativo,
    RegionNormativa,
)
from guarida_manager.msda.engine import MotorMSDA
from guarida_manager.msda.templates import PlantillaMSDA

DOMINIOS_MODELO_VALIDOS = (
    "chat",
    "redaccion",
    "coder",
    "embedding",
    "reasoning",
    "uncensored",
    "vision",
    "medical",
    "legal",
    "math",
    "finance",
    "secops",
)

ESTADOS_CICLO_VIDA_MODELO = (
    "activo",
    "recomendado",
    "oculto",
    "descatalogado",
    "no_viable",
)


def enriquecer_metadatos_modelo(
    datos: dict[str, Any],
    *,
    hardware_ram_gb: Optional[float] = None,
) -> dict[str, Any]:
    """Enriquece deterministamente capacidades, ENS/EU AI Act y ciclo de vida (ADR-035/036)."""
    res = dict(datos)
    mid = str(res.get("id") or "").lower()
    dominio = str(res.get("dominio") or res.get("categoria") or "chat").strip().lower()
    res["dominio"] = dominio

    if not res.get("cuantizacion_minima_recomendada"):
        res["cuantizacion_minima_recomendada"] = (
            "Q5_K_M" if dominio in ("medical", "math", "legal") else "Q4_K_M"
        )

    tpl = str(res.get("chat_template") or "").lower()
    if "soporta_tools" not in res:
        res["soporta_tools"] = any(
            k in tpl for k in ("tool_call", "tools", "function_call")
        ) or dominio in ("coder", "secops")
    if "soporta_vision" not in res:
        res["soporta_vision"] = bool(res.get("mmproj_filename")) or dominio == "vision"
    if "soporta_reasoning" not in res:
        res["soporta_reasoning"] = dominio == "reasoning" or any(
            k in mid for k in ("r1", "reason", "think")
        )

    ev_ai = GestorCumplimientoNormativo.evaluar_modelo(
        modelo_id=str(res.get("id") or mid),
        licencia=str(res.get("licencia") or ""),
        training_summary_url=res.get("training_summary_url"),
        copyright_compliant=bool(res.get("copyright_compliant", True)),
        es_sin_censura=bool(res.get("es_sin_censura", False)),
        region=RegionNormativa.ES_EU,
    )
    res["cumple_eu_ai_act"] = ev_ai.estado == EstadoCumplimiento.CONFORME
    res["cumple_ens"] = bool(
        res.get("sha256_esperado") or (res.get("repo_hf") and res.get("licencia"))
    )
    res.setdefault("estado_ciclo_vida", "activo")
    if hardware_ram_gb is not None:
        ram_min = float(res.get("ram_minima_gb") or 0.0)
        res["viable_hardware"] = ram_min <= float(hardware_ram_gb)
    return res


def construir_cabeceras_byot(
    proveedor: str,
    token: str,
    url_destino: str,
    *,
    host_api_oficial: Optional[str] = None,
) -> dict[str, str]:
    """Construye cabeceras BYOT sin reenviar Authorization en redirecciones a CDNs externos."""
    hosts_oficiales = {
        "huggingface": "huggingface.co",
        "modelscope": "modelscope.cn",
        "kaggle": "www.kaggle.com",
        "civitai": "civitai.com",
    }
    host_esperado = (host_api_oficial or hosts_oficiales.get(proveedor.strip().lower(), "")).lower()
    host_actual = (urlparse(url_destino).hostname or "").lower()
    if not token or not host_esperado or host_actual != host_esperado:
        return {}
    return {"Authorization": f"Bearer {token.strip()}"}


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
        enriquecido = enriquecer_metadatos_modelo(datos)
        return self.motor.registrar_item_catalogo("modelos", modelo_id, enriquecido, protegido=protegido)

    def filtrar_modelos(
        self,
        *,
        dominio: Optional[str] = None,
        ram_max_gb: Optional[float] = None,
        solo_tools: bool = False,
        solo_vision: bool = False,
        solo_ens: bool = False,
        solo_eu_ai_act: bool = False,
        incluir_descatalogados: bool = False,
    ) -> list[dict[str, Any]]:
        """Filtra dinamicamente el catalogo por dominio, capacidades, RAM y ENS/AI Act (ADR-036)."""
        salida: list[dict[str, Any]] = []
        dom_norm = dominio.strip().lower() if dominio else None
        for reg in self.motor.listar_catalogo("modelos"):
            m = enriquecer_metadatos_modelo(reg["datos"], hardware_ram_gb=ram_max_gb)
            estado = str(m.get("estado_ciclo_vida") or "activo").lower()
            if not incluir_descatalogados and estado in ("descatalogado", "oculto"):
                continue
            if dom_norm and m.get("dominio") != dom_norm and str(m.get("categoria", "")).lower() != dom_norm:
                continue
            if ram_max_gb is not None and not m.get("viable_hardware", True):
                continue
            if solo_tools and not m.get("soporta_tools"):
                continue
            if solo_vision and not m.get("soporta_vision"):
                continue
            if solo_ens and not m.get("cumple_ens"):
                continue
            if solo_eu_ai_act and not m.get("cumple_eu_ai_act"):
                continue
            salida.append(m)
        return salida

    def descatalogar_modelo(self, modelo_id: str, motivo: str = "") -> Optional[dict[str, Any]]:
        """Marca un modelo como descatalogado en msda_catalogos sin borrar su historial."""
        actual = self.obtener_modelo(modelo_id)
        if actual is None:
            return None
        actualizado = {
            **actual,
            "estado_ciclo_vida": "descatalogado",
            "motivo_descatalogacion": str(motivo or "Sustituido u obsoleto").strip(),
        }
        self.motor.registrar_item_catalogo("modelos", modelo_id, actualizado, protegido=False)
        return actualizado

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

    # -- ADR-042: Capa Semantica de Ontologia ------------------------------
    def registrar_termino_ontologia(
        self,
        termino_id: str,
        definicion: str,
        fuente: str,
        *,
        estado_certificacion: str = "borrador",  # "borrador" | "probado" | "certificado"
    ) -> dict[str, Any]:
        if estado_certificacion not in ("borrador", "probado", "certificado"):
            raise ValueError(f"Estado de certificacion invalido: '{estado_certificacion}'")
        datos = {
            "id": termino_id,
            "definicion": str(definicion).strip(),
            "fuente": str(fuente).strip(),
            "estado_certificacion": estado_certificacion,
        }
        return self.motor.registrar_item_catalogo("ontologia", termino_id, datos)

    def consultar_ontologia_solo_lectura(self, termino_id: str) -> Optional[dict[str, Any]]:
        reg = self.motor.obtener_item_catalogo("ontologia", termino_id)
        if not reg:
            return None
        return {**reg["datos"], "solo_lectura": True, "sha256": reg["sha256"]}

    # -- ADR-067: Packs Sectoriales Opt-In sobre MSDA ----------------------
    VERTICALES_DESCARTADOS_PACK = frozenset({"erp", "voip", "wms", "bms", "lidar", "vfx"})

    def importar_pack_sectorial_optin(
        self,
        pack_id: str,
        especialidad: str,
        contenido: dict[str, Any],
        firma_sha256: str,
    ) -> dict[str, Any]:
        """Valida firma SHA-256 y registra un pack sectorial opt-in en MSDA (ADR-067)."""
        import hashlib
        import json

        pid = str(pack_id or "").strip().lower()
        esp = str(especialidad or "").strip().lower()
        if not pid or not esp:
            raise ValueError("pack_id y especialidad son obligatorios.")
        if esp in self.VERTICALES_DESCARTADOS_PACK or any(v in pid for v in self.VERTICALES_DESCARTADOS_PACK):
            raise ValueError(f"Vertical descartado por arquitectura ({esp}/{pid}).")

        canonico = json.dumps(contenido or {}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        digest = hashlib.sha256(canonico.encode("utf-8")).hexdigest()
        if digest != str(firma_sha256 or "").strip().lower():
            raise ValueError("Firma SHA-256 del pack sectorial invalida.")

        datos = {
            "id": pid,
            "especialidad": esp,
            "opt_in": True,
            "criterios_rag": list((contenido or {}).get("criterios_rag") or []),
            "plantillas": list((contenido or {}).get("plantillas") or []),
            "conectores_mcp": list((contenido or {}).get("conectores_mcp") or []),
            "firma_sha256": digest,
        }
        return self.motor.registrar_item_catalogo("pack_sectorial", pid, datos)

    # -- ADR-039: Modelos Ternarios Bonsai (validacion empirica) -----------
    def validar_y_promocionar_modelo_ternario_bonsai(
        self,
        modelo_id: str,
        sha256: str,
        licencia: str,
        *,
        tok_s: float,
        precision_pct: float,
        errores_tensor: int = 0,
    ) -> dict[str, Any]:
        """Registra un modelo ternario Bonsai y solo lo promociona si supera el gate (ADR-039)."""
        mid = str(modelo_id or "").strip()
        if not mid or not str(sha256 or "").strip():
            raise ValueError("modelo_id y sha256 son obligatorios.")
        lic = str(licencia or "").strip().lower()
        if lic not in {"apache-2.0", "mit", "bsd-3-clause"}:
            raise ValueError(f"Licencia no compatible para Bonsai: '{licencia}'")

        pasa_gate = float(tok_s) >= 5.0 and float(precision_pct) >= 80.0 and int(errores_tensor) == 0
        datos = {
            "id": mid,
            "tipo": "ternary_bonsai",
            "sha256": str(sha256).strip().lower(),
            "licencia": lic,
            "tok_s": round(float(tok_s), 2),
            "precision_pct": round(float(precision_pct), 2),
            "errores_tensor": int(errores_tensor),
            "habilitado": pasa_gate,
            "estado": "recomendado" if pasa_gate else "experimental_bloqueado",
        }
        tipo_cat = "modelos" if pasa_gate else "modelos_experimentales"
        reg = self.motor.registrar_item_catalogo(tipo_cat, mid, datos)
        return {**reg, "promocionado": pasa_gate}

    # -- ADR-040: Modelos Abliterated Auditados y Exclusion de Heretic -----
    HERRAMIENTAS_ABLITERATION_EXCLUIDAS = frozenset({"heretic", "obliteratus"})

    def registrar_modelo_abliterated_auditado(
        self,
        modelo_id: str,
        sha256: str,
        licencia: str,
        precision_espanol_pct: float,
        *,
        formato: str = "gguf",
        herramienta_local: Optional[str] = None,
    ) -> dict[str, Any]:
        """Da de alta GGUF abliterated auditados en MSDA excluyendo Heretic del nucleo (ADR-040)."""
        if herramienta_local and str(herramienta_local).strip().lower() in self.HERRAMIENTAS_ABLITERATION_EXCLUIDAS:
            raise ValueError(f"Herramienta '{herramienta_local}' excluida del nucleo portable por ADR-040.")
        if str(formato or "").strip().lower() != "gguf":
            raise ValueError("Solo se admiten variantes GGUF ya procesadas en MSDA.")
        lic = str(licencia or "").strip().lower()
        if lic not in {"apache-2.0", "mit", "bsd-3-clause", "qwen-license"}:
            raise ValueError(f"Licencia no verificada: '{licencia}'")
        if float(precision_espanol_pct) < 75.0:
            raise ValueError("Degradacion severa en espanol (< 75 %): variante abliterated rechazada.")
        if not str(sha256 or "").strip():
            raise ValueError("SHA-256 obligatorio para modelo abliterated.")

        datos = enriquecer_metadatos_modelo({
            "id": str(modelo_id).strip(),
            "dominio": "uncensored",
            "formato": "gguf",
            "sha256": str(sha256).strip().lower(),
            "licencia": lic,
            "precision_espanol_pct": round(float(precision_espanol_pct), 2),
            "estado": "activo",
        })
        return self.motor.registrar_item_catalogo("modelos", datos["id"], datos)
