# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Motor seguro de plantillas parametrizables para MSDA (anti-SSTI)."""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from typing import Any, Optional

_RE_BLOQUE_PLACEHOLDER = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)
_RE_IDENTIFICADOR_SEGURO = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

_TIPOS_PERMITIDOS: dict[str, type] = {
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
}


class PlantillaError(ValueError):
    """Error de validacion, seguridad o renderizado en plantillas MSDA."""


def calcular_sha256_texto(texto: str) -> str:
    """Devuelve el hash SHA-256 hexadecimal canonico de un texto UTF-8."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class PlantillaMSDA:
    """Definicion versionada e inmutable de una plantilla MSDA."""

    plantilla_id: str
    categoria: str
    version: int
    contenido: str
    variables_requeridas: tuple[str, ...] = ()
    valores_defecto: dict[str, Any] = field(default_factory=dict)
    tipos_variables: dict[str, str] = field(default_factory=dict)
    sha256: str = ""
    protegido: bool = False


class MotorPlantillasMSDA:
    """Renderizador estricto sin eval/exec para prompts, informes, flujos y vistas."""

    @staticmethod
    def validar_y_extraer_placeholders(contenido: str) -> tuple[str, ...]:
        """Valida que todos los bloques {{...}} sean identificadores simples seguros."""
        if not isinstance(contenido, str):
            raise PlantillaError("El contenido de la plantilla debe ser una cadena de texto.")

        encontrados: list[str] = []
        vistos: set[str] = set()
        for match in _RE_BLOQUE_PLACEHOLDER.finditer(contenido):
            interior = match.group(1).strip()
            if not _RE_IDENTIFICADOR_SEGURO.match(interior):
                raise PlantillaError(
                    f"Expresion de plantilla no permitida (anti-SSTI): '{{{{{interior}}}}}'"
                )
            if interior not in vistos:
                vistos.add(interior)
                encontrados.append(interior)
        return tuple(encontrados)

    @classmethod
    def validar_esquema(
        cls,
        contenido: str,
        variables_requeridas: Optional[tuple[str, ...] | list[str]] = None,
        tipos_variables: Optional[dict[str, str]] = None,
    ) -> tuple[str, ...]:
        """Valida sintaxis segura y coherencia del esquema de variables."""
        placeholders = cls.validar_y_extraer_placeholders(contenido)
        for req in variables_requeridas or ():
            if not _RE_IDENTIFICADOR_SEGURO.match(req):
                raise PlantillaError(f"Nombre de variable requerida invalido: '{req}'")
        for var, tipo_nombre in (tipos_variables or {}).items():
            if not _RE_IDENTIFICADOR_SEGURO.match(var):
                raise PlantillaError(f"Nombre de variable tipada invalido: '{var}'")
            if tipo_nombre not in _TIPOS_PERMITIDOS:
                raise PlantillaError(
                    f"Tipo de variable no soportado '{tipo_nombre}'. "
                    f"Permitidos: {sorted(_TIPOS_PERMITIDOS)}"
                )
        return placeholders

    @classmethod
    def renderizar(
        cls,
        contenido: str,
        contexto: Optional[dict[str, Any]] = None,
        *,
        variables_requeridas: Optional[tuple[str, ...] | list[str]] = None,
        valores_defecto: Optional[dict[str, Any]] = None,
        tipos_variables: Optional[dict[str, str]] = None,
        estricto: bool = True,
    ) -> str:
        """Renderiza una plantilla validando variables requeridas y tipos sin ejecutar codigo."""
        placeholders = cls.validar_esquema(contenido, variables_requeridas, tipos_variables)
        datos: dict[str, Any] = dict(valores_defecto or {})
        if contexto:
            datos.update(contexto)

        requeridas = set(variables_requeridas or ())
        if estricto:
            requeridas.update(placeholders)

        faltantes = sorted(v for v in requeridas if v not in datos or datos[v] is None)
        if faltantes:
            raise PlantillaError(f"Faltan variables requeridas para renderizar: {faltantes}")

        for var, tipo_nombre in (tipos_variables or {}).items():
            if var in datos and datos[var] is not None:
                tipo_esperado = _TIPOS_PERMITIDOS[tipo_nombre]
                valor = datos[var]
                # En Python bool es subclase de int; lo rechazamos si se esperaba int estricto
                if tipo_esperado is int and isinstance(valor, bool):
                    raise PlantillaError(
                        f"Tipo invalido para '{var}': se esperaba int, se recibio bool"
                    )
                if not isinstance(valor, tipo_esperado):
                    raise PlantillaError(
                        f"Tipo invalido para '{var}': se esperaba {tipo_nombre}, "
                        f"se recibio {type(valor).__name__}"
                    )

        def _reemplazar(match: re.Match[str]) -> str:
            clave = match.group(1).strip()
            if clave not in datos or datos[clave] is None:
                return match.group(0)
            return str(datos[clave])

        return _RE_BLOQUE_PLACEHOLDER.sub(_reemplazar, contenido)


WIDGETS_DECLARATIVOS_PERMITIDOS = (
    "tabla",
    "tarjeta_metrica",
    "formulario_parametros",
    "timeline",
)


def renderizar_widget_seguro(
    tipo_widget: str,
    contenido_plantilla: str,
    contexto: dict[str, Any],
) -> str:
    """Renderiza un widget declarativo escapando HTML para evitar XSS/SSTI (ADR-063)."""
    if tipo_widget not in WIDGETS_DECLARATIVOS_PERMITIDOS:
        raise PlantillaError(
            f"Tipo de widget no permitido '{tipo_widget}'. Permitidos: {WIDGETS_DECLARATIVOS_PERMITIDOS}"
        )
    contexto_escapado = {
        k: html.escape(str(v), quote=True) if isinstance(v, str) else v
        for k, v in (contexto or {}).items()
    }
    return MotorPlantillasMSDA.renderizar(contenido_plantilla, contexto_escapado)


def construir_perfil_accesibilidad(
    tamano_fuente_px: int = 16,
    alto_contraste: bool = False,
    lectura_simplificada: bool = False,
    tts_offline: bool = False,
) -> dict[str, Any]:
    """Genera un perfil determinista de accesibilidad WCAG 2.1 AA y voz offline (ADR-068)."""
    px = max(12, min(int(tamano_fuente_px), 28))
    return {
        "tamano_fuente_px": px,
        "alto_contraste": bool(alto_contraste),
        "lectura_simplificada": bool(lectura_simplificada),
        "tts_offline": bool(tts_offline),
        "atributos_html": {
            "data-high-contrast": "true" if alto_contraste else "false",
            "data-simplified-reading": "true" if lectura_simplificada else "false",
            "style": f"--guarida-font-size: {px}px;",
        },
        "offline_100": True,
    }
