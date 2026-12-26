# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio de ejecucion y trazas del Orquestador Multi-Agente para `web/server.py`."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional

from guarida_manager.json_estandar import (
    importar_json_tolerante,
    instruccion_salida_json_compacta,
)


def obtener_trazas_agentes_ctrl(
    trace_id: Optional[str] = None, limite: int = 20
) -> dict[str, Any]:
    """Devuelve una traza concreta o el listado reciente de trazas multi-agente."""
    from guarida_manager.telemetry import TRAZADOR_AGENTES

    if trace_id:
        traza = TRAZADOR_AGENTES.obtener_traza(trace_id)
        return {"traza": traza, "encontrada": traza is not None}
    trazas = TRAZADOR_AGENTES.listar_trazas(limite=limite)
    return {"trazas": trazas, "total": len(trazas)}


def ejecutar_orquestador_agentes_ctrl(
    ctrl: Any,
    tarea: str,
    proyecto_id: Optional[str] = None,
    cambios_propuestos: Optional[list[dict[str, str]]] = None,
    comando_test: Optional[list[str]] = None,
    max_iteraciones: int = 2,
) -> dict[str, Any]:
    """Ejecuta un ciclo multi-agente en worktree aislado sobre el proyecto seleccionado."""
    proys = ctrl.listar_proyectos()
    proy = None
    if proyecto_id:
        proy = next((p for p in proys if str(p.get("id")) == str(proyecto_id)), None)
    elif proys:
        proy = proys[0]
    if not proy:
        raise ValueError(
            "Indexa o selecciona primero un proyecto en Fase 8 para ejecutar el Orquestador Multi-Agente."
        )

    raiz_repo = Path(str(proy["ruta_directorio"]))
    ctrl._consola(
        f"Iniciando ciclo Multi-Agente en worktree aislado sobre '{proy['nombre']}'...",
        "MOTOR",
    )

    def _generar_parche(
        desc_tarea: str, iteracion: int, feedback: Optional[str]
    ) -> list[dict[str, str]]:
        if isinstance(cambios_propuestos, list) and cambios_propuestos:
            return cambios_propuestos
        if not ctrl.modelo_activo_id:
            raise ValueError("Activa un modelo Coder/Chat en Fase 8 o envía un parche propuesto.")
        prompt_sys = (
            "Eres el rol CODER de GuarIdA. "
            + instruccion_salida_json_compacta(
                {"cambios": [{"archivo": "ruta/relativa.py", "contenido": "..."}]}
            )
        )
        prompt_usr = (
            f"Tarea: {desc_tarea}\nIteración: {iteracion}\nFeedback previo: {feedback or 'Ninguno'}"
        )
        resp = ctrl.cliente.completar_chat(
            [{"role": "system", "content": prompt_sys}, {"role": "user", "content": prompt_usr}],
            temperatura=0.1,
            max_tokens=2048,
        )
        texto = (resp.get("choices") or [{}])[0].get("message", {}).get("content", "")
        res_parche = importar_json_tolerante(texto, campos_requeridos=["cambios"])
        if not res_parche.ok or not isinstance(res_parche.datos, dict):
            raise ValueError(
                f"Salida JSON del rol CODER inválida: {'; '.join(res_parche.errores)}"
            )
        return list(res_parche.datos.get("cambios") or [])

    res = ctrl.orquestador_agentes.ejecutar_ciclo(
        repo_origen=raiz_repo,
        tarea=tarea,
        generar_parche_fn=_generar_parche,
        comando_test=comando_test,
        max_iteraciones=max_iteraciones,
    )
    ctrl._consola(
        f"Ciclo Multi-Agente finalizado: {res.estado} ({res.iteraciones} iter., {len(res.archivos_modificados)} archivo(s))",
        "MOTOR",
    )
    return asdict(res)
