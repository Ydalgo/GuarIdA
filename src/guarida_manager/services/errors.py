# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Formateo estructurado de mensajes de error humanos (Que paso / Por que / Que hacer / Detalles)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class MensajeErrorHumano:
    que_paso: str
    por_que: str
    que_hacer: str
    detalles_tecnicos: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def formatear_error_humano(error: Any, contexto: str = "") -> MensajeErrorHumano:
    """Convierte una excepcion o texto tecnico en una guia clara y accionable."""
    detalle = str(error or "Error desconocido").strip()
    low = detalle.lower()
    pref = f"{contexto}: " if contexto else ""

    if "fail-closed" in low or "sha-256" in low or "integridad" in low:
        return MensajeErrorHumano(
            que_paso=f"{pref}Se detuvo la descarga o carga por seguridad.",
            por_que="Falta el hash criptografico SHA-256 esperado o el archivo no coincide con su firma.",
            que_hacer="Usa un modelo/herramienta del catalogo con SHA-256 verificado o repite la descarga.",
            detalles_tecnicos=detalle,
        )
    if "bunker" in low or "búnker" in low or "offline" in low:
        return MensajeErrorHumano(
            que_paso=f"{pref}La operacion requiere red y el modo Bunker esta cerrado.",
            por_que="GuarIdA bloquea cualquier trafico saliente mientras el aislamiento offline esta activo.",
            que_hacer="Abre temporalmente el modo Bunker en Ajustes o trabaja con modelos y documentos locales.",
            detalles_tecnicos=detalle,
        )
    if "llama-server" in low or "binario" in low:
        return MensajeErrorHumano(
            que_paso=f"{pref}No se encontro el motor de inferencia local.",
            por_que="El ejecutable llama-server aun no esta instalado o su ruta configurada no existe.",
            que_hacer="Ejecuta 'guarida setup' o abre Ajustes / Asistente inicial para aprovisionar el motor.",
            detalles_tecnicos=detalle,
        )
    if "no encontrado" in low or "no existe" in low or "filenotfounderror" in low:
        return MensajeErrorHumano(
            que_paso=f"{pref}No se encontro el recurso solicitado.",
            por_que="El archivo, modelo o directorio indicado no existe o fue movido.",
            que_hacer="Comprueba la ruta o descarga/indexa el elemento antes de volver a intentarlo.",
            detalles_tecnicos=detalle,
        )
    if "401" in low or "403" in low or "permiso" in low or "autentic" in low or "token" in low:
        return MensajeErrorHumano(
            que_paso=f"{pref}Acceso denegado por politica de seguridad.",
            por_que="La sesion no tiene credenciales validas o el rol actual no permite esta accion.",
            que_hacer="Inicia sesion con el codigo de acceso correspondiente o usa un token con permisos suficientes.",
            detalles_tecnicos=detalle,
        )
    if "timeout" in low or "tiempo" in low:
        return MensajeErrorHumano(
            que_paso=f"{pref}La operacion supero el tiempo maximo de espera.",
            por_que="El proceso tardo mas del limite configurado o quedo bloqueado.",
            que_hacer="Reintenta con una tarea mas acotada o revisa el estado del motor local en Diagnostico.",
            detalles_tecnicos=detalle,
        )
    return MensajeErrorHumano(
        que_paso=f"{pref}No se pudo completar la operacion.",
        por_que="Se produjo un error inesperado al procesar la solicitud.",
        que_hacer="Revisa los detalles tecnicos o ejecuta 'guarida doctor' para verificar el estado del entorno.",
        detalles_tecnicos=detalle,
    )
