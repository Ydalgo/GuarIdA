# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Registro extensible de escenarios de benchmark para GuarIdA (IDEA-090 Oleada 3)."""

from typing import Any, Callable, Optional

# Mapa nombre_escenario -> {"categoria": str, "especialidad": str, "runner": Callable}
REGISTRO_ESCENARIOS: dict[str, dict[str, Any]] = {}


def registrar_escenario(
    nombre: str,
    categoria: str,
    especialidad: str = "general",
    runner: Optional[Callable[[Any], list[dict[str, Any]]]] = None,
) -> None:
    """Registra un escenario de evaluación independiente sin modificar el núcleo de batería."""
    REGISTRO_ESCENARIOS[nombre] = {
        "nombre": nombre,
        "categoria": categoria,
        "especialidad": especialidad,
        "runner": runner,
    }


def listar_escenarios_registrados(especialidad: Optional[str] = None) -> list[dict[str, Any]]:
    """Lista escenarios registrados, opcionalmente filtrados por especialidad."""
    items = list(REGISTRO_ESCENARIOS.values())
    if especialidad:
        esp = especialidad.strip().lower()
        items = [i for i in items if i["especialidad"] in ("general", esp)]
    return items


# Registro declarativo de escenarios base
registrar_escenario("calidad_json", "estructurado", "general")
registrar_escenario("edicion_codigo", "programacion", "coder")
registrar_escenario("razonamiento_clinico", "clinico", "clinico")
registrar_escenario("precision_factual", "fiabilidad", "general")
registrar_escenario("instrucciones_razonamiento", "comprension_razonamiento", "general")
registrar_escenario("uso_herramientas", "agentes", "general")
