# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Semillas iniciales idempotentes (seed) para poblar MSDA desde definiciones base."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from guarida_manager import apoyo_clinico as _apoyo_clinico
from guarida_manager import orquestador_agentes as _orquestador_agentes
from guarida_manager.calibracion.core.profile_manager import _CATEGORIA_A_PERFIL_BASE
from guarida_manager.calibracion.parameters.sampling import PERFILES_COMPORTAMIENTO_BASE
from guarida_manager.calibracion.prompts.templates import PLANTILLAS_PROMPT_MADRE
from guarida_manager.downloader.binaries import GestorBinariosLlama
from guarida_manager.downloader.manifest import MANIFIESTO_HERRAMIENTAS
from guarida_manager.downloader.models import CatalogoModelos
from guarida_manager.downloader.packages import GestorPaquetesPython
from guarida_manager.evaluacion.datasets.ground_truth import BANCO_GROUND_TRUTH
from guarida_manager.msda.dependencies import NodoDependencia
from guarida_manager.msda.sync import ReglaAutomatizacion
from guarida_manager.rag_especialidades import CRITERIOS_ESPECIALIDADES
from guarida_manager.roles import AsignacionRoles, RolAgente
from guarida_manager.tuning.escenarios import REGISTRO_ESCENARIOS
from guarida_manager.tuning.perfiles import GestorPerfilesTuning

if TYPE_CHECKING:
    from guarida_manager.msda.engine import MotorMSDA


def _sha256_obj(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _sembrar_bloque(
    motor: "MotorMSDA",
    bloque_id: str,
    version: int,
    datos_canonicos: Any,
    fn_poblar: Any,
) -> bool:
    sha = _sha256_obj(datos_canonicos)
    if motor.seed_ya_aplicado(bloque_id, version, sha):
        return False
    with motor.lote():
        fn_poblar()
        motor.marcar_seed_aplicado(bloque_id, version, sha)
    return True


def aplicar_seeds_bloques_1_a_4(motor: "MotorMSDA") -> dict[str, bool]:
    """Siembra de forma idempotente los bloques 1-4 (modelos, manifiestos, CAM, tuning/GT)."""
    resultados: dict[str, bool] = {}

    # Bloque 1: Roles y Catalogo de Modelos
    roles_payload = {
        "roles": {r.name: r.value for r in RolAgente},
        "asignacion_defecto": asdict(AsignacionRoles()),
    }

    def _poblar_roles() -> None:
        for clave, valor in roles_payload["roles"].items():
            motor.registrar_item_catalogo(
                "roles", valor, {"codigo": clave, "rol": valor}, protegido=True, emitir_sync=False
            )
        motor.registrar_item_catalogo(
            "roles_asignacion",
            "defecto",
            roles_payload["asignacion_defecto"],
            protegido=True,
            emitir_sync=False,
        )

    resultados["bloque1_roles"] = _sembrar_bloque(motor, "core_roles", 2, roles_payload, _poblar_roles)

    modelos_dict = {mid: asdict(m) for mid, m in CatalogoModelos.MODELOS.items()}

    def _poblar_modelos() -> None:
        motor.registrar_nodo_dependencia(
            NodoDependencia(
                nodo_id="binario:llama-server",
                tipo="binario",
                nombre="llama-server",
                requiere_ram_gb=0.0,
            )
        )
        for mid, mdata in modelos_dict.items():
            motor.registrar_item_catalogo("modelos", mid, mdata, protegido=True, emitir_sync=False)
            nodo_mod = f"modelo:{mid}"
            motor.registrar_nodo_dependencia(
                NodoDependencia(
                    nodo_id=nodo_mod,
                    tipo="modelo",
                    nombre=str(mdata.get("nombre_legible", mid)),
                    requiere_ram_gb=float(mdata.get("ram_minima_gb", 0.0)),
                    sha256_esperado=mdata.get("sha256_esperado"),
                    metadatos={"categoria": mdata.get("categoria"), "cuantizacion": mdata.get("cuantizacion")},
                )
            )
            motor.agregar_dependencia(nodo_mod, "binario:llama-server")

    resultados["bloque1_modelos"] = _sembrar_bloque(
        motor, "bloque1_modelos", 1, modelos_dict, _poblar_modelos
    )

    # Bloque 2: Manifiestos de herramientas, checksums de llama.cpp y paquetes pip pineados
    manifiesto_dict = {tid: asdict(t) for tid, t in MANIFIESTO_HERRAMIENTAS.items()}

    def _poblar_manifiestos() -> None:
        for tid, tdata in manifiesto_dict.items():
            motor.registrar_item_catalogo(
                "manifiestos_herramientas", tid, tdata, protegido=True, emitir_sync=False
            )

    resultados["bloque2_manifiestos"] = _sembrar_bloque(
        motor, "bloque2_manifiestos", 1, manifiesto_dict, _poblar_manifiestos
    )

    checksums_dict = dict(GestorBinariosLlama.CHECKSUMS_CONOCIDOS)

    def _poblar_checksums() -> None:
        for fname, sha in checksums_dict.items():
            motor.registrar_item_catalogo(
                "checksums_llama", fname, {"archivo": fname, "sha256": sha}, protegido=True, emitir_sync=False
            )

    resultados["bloque2_checksums"] = _sembrar_bloque(
        motor, "bloque2_checksums", 1, checksums_dict, _poblar_checksums
    )

    paquetes_dict = {
        "opcionales": dict(GestorPaquetesPython.PAQUETES_OPCIONALES),
        "pinned": dict(GestorPaquetesPython.PAQUETES_PINNED),
    }

    def _poblar_paquetes() -> None:
        for pkg, specs in paquetes_dict["pinned"].items():
            motor.registrar_item_catalogo(
                "paquetes_python", pkg, {"paquete": pkg, "specs": specs}, protegido=True, emitir_sync=False
            )

    resultados["bloque2_paquetes"] = _sembrar_bloque(
        motor, "bloque2_paquetes", 1, paquetes_dict, _poblar_paquetes
    )

    # Bloque 3: CAM (Prompts Madre, Perfiles de Comportamiento y Mapeo Clasificador)
    def _poblar_prompts() -> None:
        for pid, info in PLANTILLAS_PROMPT_MADRE.items():
            motor.registrar_plantilla(
                plantilla_id=pid,
                categoria="prompt_madre",
                contenido=str(info["texto"]),
                protegido=True,
                emitir_sync=False,
            )

    resultados["bloque3_prompts"] = _sembrar_bloque(
        motor, "core_prompts_madre", 1, PLANTILLAS_PROMPT_MADRE, _poblar_prompts
    )

    perfiles_cam_dict = {
        pid: {**cfg, "id": pid, "rango_temp": list(cfg["rango_temp"])}
        for pid, cfg in PERFILES_COMPORTAMIENTO_BASE.items()
    }

    def _poblar_perfiles_cam() -> None:
        for pid, cfg in perfiles_cam_dict.items():
            motor.registrar_item_catalogo(
                "perfiles_cam", pid, cfg, protegido=True, emitir_sync=False
            )
        motor.registrar_item_catalogo(
            "clasificador_cam",
            "categoria_a_perfil",
            dict(_CATEGORIA_A_PERFIL_BASE),
            protegido=True,
            emitir_sync=False,
        )

    resultados["bloque3_cam"] = _sembrar_bloque(
        motor,
        "bloque3_cam",
        1,
        {"perfiles": perfiles_cam_dict, "mapeo": _CATEGORIA_A_PERFIL_BASE},
        _poblar_perfiles_cam,
    )

    # Bloque 4: Tuning (Perfiles Barrido/Bateria, Escenarios y Banco Ground Truth)
    perfiles_tuning_dict = {
        "barrido:rapido": GestorPerfilesTuning.obtener_perfil_barrido("rapido").a_dict(),
        "barrido:estandar": GestorPerfilesTuning.obtener_perfil_barrido("estandar").a_dict(),
        "barrido:exhaustivo": GestorPerfilesTuning.obtener_perfil_barrido("exhaustivo").a_dict(),
        "bateria:rapida": GestorPerfilesTuning.obtener_perfil_bateria("rapida").a_dict(),
        "bateria:estandar": GestorPerfilesTuning.obtener_perfil_bateria("estandar").a_dict(),
        "bateria:exhaustiva": GestorPerfilesTuning.obtener_perfil_bateria("exhaustiva").a_dict(),
    }

    def _poblar_perfiles_tuning() -> None:
        for tid, tdata in perfiles_tuning_dict.items():
            motor.registrar_item_catalogo(
                "perfiles_tuning", tid, tdata, protegido=True, emitir_sync=False
            )

    resultados["bloque4_perfiles_tuning"] = _sembrar_bloque(
        motor, "bloque4_perfiles_tuning", 1, perfiles_tuning_dict, _poblar_perfiles_tuning
    )

    escenarios_dict = {
        nombre: {
            "nombre": info["nombre"],
            "categoria": info["categoria"],
            "especialidad": info["especialidad"],
        }
        for nombre, info in REGISTRO_ESCENARIOS.items()
    }

    def _poblar_escenarios() -> None:
        for nombre, info in escenarios_dict.items():
            motor.registrar_item_catalogo(
                "escenarios_tuning", nombre, info, protegido=True, emitir_sync=False
            )

    resultados["bloque4_escenarios"] = _sembrar_bloque(
        motor, "bloque4_escenarios", 1, escenarios_dict, _poblar_escenarios
    )

    gt_dict = {c.id: asdict(c) for c in BANCO_GROUND_TRUTH}

    def _poblar_gt() -> None:
        for cid, cdata in gt_dict.items():
            motor.registrar_item_catalogo(
                "ground_truth", cid, cdata, protegido=True, emitir_sync=False
            )

    resultados["bloque4_ground_truth"] = _sembrar_bloque(
        motor, "bloque4_ground_truth", 1, gt_dict, _poblar_gt
    )

    return resultados


_PLANTILLA_INFORME_CLINICO_BASE = (
    "# Informe Clinico Orientativo (Pseudonimizado)\n"
    "- **Pseudonimo:** {{ paciente_pseudonimo }}\n"
    "- **Fecha de sesion:** {{ fecha_sesion }}\n"
    "- **Valencia afectiva:** {{ valencia_afectiva }}\n\n"
    "## Hallazgos Psicolinguisticos\n"
    "{{ resumen_hallazgos }}\n\n"
    "## Camino de Diagnostico Diferencial\n"
    "{{ diagnostico_diferencial }}\n\n"
    "## Plan Terapeutico Basado en Evidencia\n"
    "{{ plan_conductual }}\n"
)


def aplicar_seeds_bloques_5_a_7(motor: "MotorMSDA") -> dict[str, bool]:
    """Siembra de forma idempotente los bloques 5-7 (RAG especialidades, clinica, politicas)."""
    resultados: dict[str, bool] = {}

    # Bloque 5: Criterios RAG por especialidad
    esp_dict = {eid: asdict(c) for eid, c in CRITERIOS_ESPECIALIDADES.items()}

    def _poblar_especialidades() -> None:
        for eid, edata in esp_dict.items():
            motor.registrar_item_catalogo(
                "rag_especialidades", eid, edata, protegido=True, emitir_sync=False
            )

    resultados["bloque5_rag_especialidades"] = _sembrar_bloque(
        motor, "bloque5_rag_especialidades", 1, esp_dict, _poblar_especialidades
    )

    # Bloque 6: Lexicones clinicos deterministas y plantilla de informe clinico
    nombres_lex = [
        "_PALABRAS_TRISTEZA_ANHEDONIA",
        "_PALABRAS_ANSIEDAD_HIPERVIGILANCIA",
        "_PALABRAS_IRA_IRRITABILIDAD",
        "_PALABRAS_DESESPERANZA_CULPA",
        "_PALABRAS_ACTIVACION_EUFORIA",
        "_PALABRAS_CALMA_REGULACION",
        "_PALABRAS_AISLAMIENTO_EVITACION",
        "_PALABRAS_SUENO_SOMATICAS",
        "_ABSOLUTISMOS",
        "_AUTORREFERENCIAS",
        "_FRASES_RUMIACION",
    ]
    lex_dict = {
        nombre.lstrip("_").lower(): {
            "id": nombre.lstrip("_").lower(),
            "simbolo_origen": nombre,
            "terminos": sorted(list(getattr(_apoyo_clinico, nombre))),
        }
        for nombre in nombres_lex
    }

    def _poblar_clinica() -> None:
        for lid, ldata in lex_dict.items():
            motor.registrar_item_catalogo(
                "clinica_lexicones", lid, ldata, protegido=True, emitir_sync=False
            )
        motor.registrar_plantilla(
            plantilla_id="informe_clinico_base",
            categoria="clinica_informe",
            contenido=_PLANTILLA_INFORME_CLINICO_BASE,
            variables_requeridas=[
                "paciente_pseudonimo",
                "fecha_sesion",
                "valencia_afectiva",
                "resumen_hallazgos",
                "diagnostico_diferencial",
                "plan_conductual",
            ],
            protegido=True,
            emitir_sync=False,
        )

    resultados["bloque6_clinica"] = _sembrar_bloque(
        motor,
        "bloque6_clinica",
        1,
        {"lexicones": lex_dict, "plantilla": _PLANTILLA_INFORME_CLINICO_BASE},
        _poblar_clinica,
    )

    # Bloque 7: Politicas de seguridad y flujos multi-agente
    politica_seg = {
        "patrones_archivo_prohibido": list(_orquestador_agentes._PATRONES_ARCHIVO_PROHIBIDO),
        "extensiones_prohibidas": sorted(list(_orquestador_agentes._EXT_PROHIBIDAS)),
        "regex_secretos_diff": _orquestador_agentes._RE_SECRETOS_DIFF.pattern,
    }
    flujo_defecto = {
        "id": "coder_tester_reviewer",
        "aislamiento": "git_worktree",
        "pasos": [
            {"rol": "coder", "accion": "generar_parche_diff", "requiere_ast": True},
            {"rol": "tester", "accion": "ejecutar_pruebas_sandbox", "bloqueante": True},
            {"rol": "reviewer", "accion": "auditar_diff_y_secretos", "bloqueante": True},
        ],
    }

    def _poblar_agentes() -> None:
        motor.registrar_item_catalogo(
            "politicas_agentes", "seguridad_worktree", politica_seg, protegido=True, emitir_sync=False
        )
        motor.registrar_item_catalogo(
            "flujos_agentes", "coder_tester_reviewer", flujo_defecto, protegido=True, emitir_sync=False
        )

    resultados["bloque7_agentes"] = _sembrar_bloque(
        motor,
        "bloque7_agentes",
        1,
        {"politica": politica_seg, "flujo": flujo_defecto},
        _poblar_agentes,
    )

    return resultados


_UI_FASES_BASE: list[dict[str, Any]] = [
    {"orden": 1, "id": "fase_1_hardware", "titulo": "Deteccion de hardware", "requiere_bunker_abierto": False},
    {"orden": 2, "id": "fase_2_modelos", "titulo": "Catalogo y modelos locales", "requiere_bunker_abierto": False},
    {"orden": 3, "id": "fase_3_tuning", "titulo": "Afinamiento empirico", "requiere_bunker_abierto": False},
    {"orden": 4, "id": "fase_4_embeddings", "titulo": "Embeddings y RAG", "requiere_bunker_abierto": False},
    {"orden": 5, "id": "fase_5_cam", "titulo": "Calibracion CAM", "requiere_bunker_abierto": False},
    {"orden": 6, "id": "fase_6_proyectos", "titulo": "Proyectos y grafo AST", "requiere_bunker_abierto": False},
    {"orden": 7, "id": "fase_7_chat", "titulo": "Chat y memoria L1", "requiere_bunker_abierto": False},
    {"orden": 8, "id": "fase_8_clinica_rag", "titulo": "Especialidades y apoyo clinico", "requiere_bunker_abierto": False},
    {"orden": 9, "id": "fase_9_agentes", "titulo": "Orquestador multi-agente", "requiere_bunker_abierto": False},
    {"orden": 10, "id": "fase_10_servidor", "titulo": "Servidor de inferencia y OpenCode", "requiere_bunker_abierto": False},
]

_UI_PLANTILLA_PANEL_FASE = (
    '<section class="msda-phase-card" data-phase="{{ fase_id }}">\n'
    '  <header><span class="phase-num">Fase {{ orden }}</span> <h3>{{ titulo }}</h3></header>\n'
    '  <p class="phase-status">{{ estado }}</p>\n'
    "</section>"
)


def aplicar_seeds_bloque_8_y_reglas(motor: "MotorMSDA") -> dict[str, bool]:
    """Siembra metadatos dinamicos de Web UI (bloque 8) y reglas base de automatizacion."""
    resultados: dict[str, bool] = {}

    def _poblar_ui() -> None:
        for fase in _UI_FASES_BASE:
            motor.registrar_item_catalogo(
                "ui_fases", str(fase["id"]), fase, protegido=True, emitir_sync=False
            )
        motor.registrar_plantilla(
            plantilla_id="ui_panel_fase",
            categoria="ui_plantillas",
            contenido=_UI_PLANTILLA_PANEL_FASE,
            variables_requeridas=["fase_id", "orden", "titulo", "estado"],
            tipos_variables={"orden": "int"},
            protegido=True,
            emitir_sync=False,
        )

    resultados["bloque8_ui"] = _sembrar_bloque(
        motor,
        "bloque8_ui",
        1,
        {"fases": _UI_FASES_BASE, "plantilla": _UI_PLANTILLA_PANEL_FASE},
        _poblar_ui,
    )

    reglas_base = [
        {
            "regla_id": "regla_bunker_abierto_git",
            "evento_patron": "bunker.abierto",
            "accion": "worker:check_git_changes",
            "parametros": {},
            "prioridad": 10,
        },
        {
            "regla_id": "regla_proyecto_doc_contexto",
            "evento_patron": "proyecto.documento_agregado",
            "accion": "worker:project_context",
            "parametros": {},
            "prioridad": 15,
        },
        {
            "regla_id": "regla_modelo_activado_opencode",
            "evento_patron": "modelo.activado",
            "accion": "sincronizar_opencode",
            "parametros": {},
            "prioridad": 5,
        },
    ]

    def _poblar_reglas() -> None:
        for r in reglas_base:
            motor.registrar_regla_automatizacion(
                ReglaAutomatizacion(
                    regla_id=r["regla_id"],
                    evento_patron=r["evento_patron"],
                    accion=r["accion"],
                    parametros=r["parametros"],
                    prioridad=r["prioridad"],
                    habilitada=True,
                )
            )

    resultados["reglas_auto_base"] = _sembrar_bloque(
        motor, "reglas_auto_base", 1, reglas_base, _poblar_reglas
    )
    return resultados


def aplicar_seeds_base(motor: "MotorMSDA") -> dict[str, bool]:
    """Punto de entrada de seeding automatico al inicializar MotorMSDA."""
    res = aplicar_seeds_bloques_1_a_4(motor)
    res.update(aplicar_seeds_bloques_5_a_7(motor))
    res.update(aplicar_seeds_bloque_8_y_reglas(motor))
    return res
