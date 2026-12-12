# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servidor MCP (Model Context Protocol) local sobre stdio para exponer memoria, grafo AST y privacidad."""

import json
import sys
from typing import Any, Optional, TextIO

from guarida_manager.acciones_so import GestorAccionesSO
from guarida_manager.apoyo_clinico import GestorApoyoClinico, analizar_lenguaje_y_emocion
from guarida_manager.arnes_modelo import (
    buscar_patron_ast_externo,
    evaluar_calculo_seguro,
    leer_ventana_lineas_segura,
    verificar_anclas_respuesta,
)
from guarida_manager.cache import GestorCache
from guarida_manager.json_estandar import exportar_json_estandar, importar_json_tolerante
from guarida_manager.proyectos import GestorProyectos
from guarida_manager.rag_especialidades import GestorRagsEspecialidad
from guarida_manager.security import SanitizadorPrivacidad
from guarida_manager.worker.service import WorkerService


class ServidorMCPGuarida:
    """Servidor JSON-RPC 2.0 MCP sobre stdio para integrar GuarIdA con agentes e IDEs locales."""

    PROTOCOL_VERSION = "2024-11-05"

    def __init__(
        self,
        gestor_cache: Optional[GestorCache] = None,
        gestor_proyectos: Optional[GestorProyectos] = None,
        gestor_clinico: Optional[GestorApoyoClinico] = None,
        gestor_rag_especialidades: Optional[GestorRagsEspecialidad] = None,
        gestor_acciones_so: Optional[GestorAccionesSO] = None,
    ) -> None:
        if gestor_proyectos is not None:
            self.proyectos = gestor_proyectos
            self.cache = gestor_cache or gestor_proyectos.cache
        else:
            self.cache = gestor_cache or GestorCache()
            self.proyectos = GestorProyectos(gestor_cache=self.cache)
        self.clinica = gestor_clinico or GestorApoyoClinico()
        self.rag_especialidades = gestor_rag_especialidades or GestorRagsEspecialidad(
            gestor_proyectos=self.proyectos
        )
        self.acciones_so = gestor_acciones_so or GestorAccionesSO(
            resolvedor_proyecto=self.proyectos.obtener_proyecto
        )
        self.worker = WorkerService(db_path=self.cache.ruta_db_config.parent / "worker.db")

    @staticmethod
    def _respuesta_ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _respuesta_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": code, "message": message},
        }

    @staticmethod
    def definiciones_herramientas() -> list[dict[str, Any]]:
        """Catálogo de herramientas MCP expuestas por GuarIdA."""
        return [
            {
                "name": "guarida_listar_proyectos",
                "description": "Lista los proyectos registrados en GuarIdA junto con su directorio raíz.",
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            },
            {
                "name": "guarida_buscar_contexto",
                "description": "Ejecuta búsqueda híbrida (BM25 + vectorial + grafo AST multihop) en un proyecto.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "proyecto_id": {"type": "string"},
                        "consulta": {"type": "string"},
                        "top_k": {"type": "integer", "default": 5},
                        "presupuesto_tokens": {"type": "integer"},
                    },
                    "required": ["proyecto_id", "consulta"],
                },
            },
            {
                "name": "guarida_prefetch_contexto",
                "description": "Pre-carga pasivamente en caché (P3) nodos AST y fragmentos de un archivo sin introducirlos al prompt.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "proyecto_id": {"type": "string"},
                        "ruta_archivo": {"type": "string"},
                        "asincrono": {"type": "boolean", "default": True},
                    },
                    "required": ["proyecto_id", "ruta_archivo"],
                },
            },
            {
                "name": "guarida_recuperar_jit",
                "description": "Recuperación Just-in-Time (P1) desde caché de prefetch o búsqueda híbrida bajo presupuesto.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "proyecto_id": {"type": "string"},
                        "consulta": {"type": "string"},
                        "clave_archivo": {"type": "string"},
                        "presupuesto_tokens": {"type": "integer"},
                    },
                    "required": ["proyecto_id", "consulta"],
                },
            },
            {
                "name": "guarida_expandir_grafo_ast",
                "description": "Navega dependencias del grafo AST en SQLite mediante consultas recursivas (WITH RECURSIVE).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "proyecto_id": {"type": "string"},
                        "nodos_semilla": {"type": "array", "items": {"type": "string"}},
                        "max_profundidad": {"type": "integer", "default": 2},
                        "incluir_entrantes": {"type": "boolean", "default": True},
                    },
                    "required": ["proyecto_id", "nodos_semilla"],
                },
            },
            {
                "name": "guarida_registrar_hecho",
                "description": "Registra un hecho declarativo inmutable (sujeto, predicado, objeto) marcando contradicciones previas como superseded.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "sujeto": {"type": "string"},
                        "predicado": {"type": "string"},
                        "objeto": {"type": "string"},
                        "proyecto_id": {"type": "string"},
                        "sesion_id": {"type": "string"},
                    },
                    "required": ["sujeto", "predicado", "objeto"],
                },
            },
            {
                "name": "guarida_consultar_memoria",
                "description": "Recupera hechos declarativos activos o historial completo con trazabilidad superseded.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "proyecto_id": {"type": "string"},
                        "sesion_id": {"type": "string"},
                        "incluir_superseded": {"type": "boolean", "default": False},
                    },
                },
            },
            {
                "name": "guarida_sanitizar_texto",
                "description": "Aplica sanitización de bloques <private>, secretos y anonimización RGPD con auditoría HMAC.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "texto": {"type": "string"},
                        "modo": {"type": "string", "enum": ["estandar", "rgpd_estricto"], "default": "estandar"},
                        "origen": {"type": "string", "default": "mcp"},
                    },
                    "required": ["texto"],
                },
            },
            {
                "name": "guarida_analizar_patron_clinico",
                "description": "Analiza patrones de lenguaje, marcadores cognitivos, estado emocional y alertas de riesgo clinico en el discurso del paciente (apoyo a psicologos y psiquiatras).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "texto": {"type": "string"},
                    },
                    "required": ["texto"],
                },
            },
            {
                "name": "guarida_registrar_sesion_clinica",
                "description": "Registra una sesion clinica pseudonimizada, admite peticiones del profesional y genera informe completo con sugerencias diagnosticas, camino diferencial y plan conductual basado en evidencia.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "paciente_id": {"type": "string"},
                        "texto_sesion": {"type": "string"},
                        "alias_clinico": {"type": "string"},
                        "foco_diagnostico": {"type": "string"},
                        "preguntas_especificas": {"type": "array", "items": {"type": "string"}},
                        "escalas_solicitadas": {"type": "array", "items": {"type": "string"}},
                        "notas_clinicas_profesional": {"type": "string"},
                        "priorizar_enfoque_no_farmacologico": {"type": "boolean", "default": True},
                        "observacion_multimodal": {"type": "object"},
                    },
                    "required": ["paciente_id", "texto_sesion"],
                },
            },
            {
                "name": "guarida_obtener_historial_clinico",
                "description": "Recupera el historial longitudinal de sesiones e informes de un paciente pseudonimizado.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "paciente_id": {"type": "string"},
                    },
                    "required": ["paciente_id"],
                },
            },
            {
                "name": "guarida_consultar_rag_especialidad",
                "description": "Consulta el RAG curado por especialidad (p. ej. 'psicologia_psiquiatria'), utilizando unicamente documentos vigentes conservados y propios.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "especialidad": {"type": "string"},
                        "consulta": {"type": "string"},
                        "top_k": {"type": "integer", "default": 4},
                    },
                    "required": ["especialidad", "consulta"],
                },
            },
            {
                "name": "guarida_normalizar_json",
                "description": "Importa, repara y normaliza salidas JSON malformadas, truncadas o en formato clave:valor a JSON estandar compacto ahorrador de tokens.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "texto": {"type": "string"},
                        "campos_requeridos": {"type": "array", "items": {"type": "string"}},
                        "compacto": {"type": "boolean", "default": True},
                    },
                    "required": ["texto"],
                },
            },
            {
                "name": "guarida_solicitar_accion_so",
                "description": "Solicita permiso al usuario para abrir un fichero del proyecto en VS Code/editor, abrir una carpeta, abrir una URL o ejecutar un comando en el ordenador. Nunca ejecuta nada sin aprobacion humana previa (y autorizacion del SO si requiere privilegios elevados).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "accion": {
                            "type": "string",
                            "enum": ["abrir_en_editor", "abrir_carpeta", "abrir_url", "ejecutar_comando"],
                        },
                        "objetivo": {"type": "string"},
                        "proyecto_id": {"type": "string"},
                        "editor": {"type": "string", "enum": ["vscode", "notepad"], "default": "vscode"},
                        "motivo": {"type": "string"},
                        "elevado": {"type": "boolean", "default": False},
                    },
                    "required": ["accion", "objetivo"],
                },
            },
            {
                "name": "guarida_ejecutar_comando_so",
                "description": "Solicita permiso al usuario (y al sistema operativo si requiere privilegios elevados) para ejecutar un comando en el ordenador donde sirve GuarIdA.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "comando": {"type": "string"},
                        "motivo": {"type": "string"},
                        "elevado": {"type": "boolean", "default": False},
                        "proyecto_id": {"type": "string"},
                    },
                    "required": ["comando"],
                },
            },
            {
                "name": "guarida_listar_permisos_so",
                "description": "Lista las solicitudes de acciones o comandos de SO (pendientes, ejecutadas o denegadas).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "solo_pendientes": {"type": "boolean", "default": False},
                    },
                },
            },
            {
                "name": "guarida_explorar",
                "description": "Exploracion consolidada en 1 turno estilo CodeGraph: combina busqueda hibrida AST/BM25/vectorial, simbolos exactos, cadena de llamadas y blast radius.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "proyecto_id": {"type": "string"},
                        "consulta": {"type": "string"},
                        "simbolo": {"type": "string"},
                        "top_k": {"type": "integer", "default": 5},
                        "max_profundidad": {"type": "integer", "default": 2},
                        "incluir_blast_radius": {"type": "boolean", "default": True},
                        "presupuesto_tokens": {"type": "integer"},
                    },
                    "required": ["proyecto_id", "consulta"],
                },
            },
            {
                "name": "guarida_analizar_impacto",
                "description": "Analisis estructural sobre el grafo AST SQLite: calcula blast radius transitivo, detecta codigo muerto/huerfano o detecta ciclos de dependencias.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "proyecto_id": {"type": "string"},
                        "modo": {"type": "string", "enum": ["blast_radius", "codigo_muerto", "ciclos", "completo"], "default": "completo"},
                        "nodos_semilla": {"type": "array", "items": {"type": "string"}},
                        "max_profundidad": {"type": "integer", "default": 3},
                        "incluir_tests": {"type": "boolean", "default": False},
                    },
                    "required": ["proyecto_id"],
                },
            },
            {
                "name": "guarida_buscar_patron_ast",
                "description": "Busqueda estructural AST multi-lenguaje con metavariables ($VAR, $$$ARGS) usando ast-grep (--json=compact) o fallback determinista Python AST.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "proyecto_id": {"type": "string"},
                        "patron": {"type": "string"},
                        "lenguaje": {"type": "string"},
                        "limite": {"type": "integer", "default": 25},
                    },
                    "required": ["proyecto_id", "patron"],
                },
            },
            {
                "name": "guarida_inspeccionar_lineas",
                "description": "Lee de forma segura y quirurgica una ventana de lineas (max 120) de un archivo del proyecto sin volcar el fichero entero.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "proyecto_id": {"type": "string"},
                        "ruta_relativa": {"type": "string"},
                        "linea_inicio": {"type": "integer", "default": 1},
                        "linea_fin": {"type": "integer", "default": 60},
                    },
                    "required": ["proyecto_id", "ruta_relativa"],
                },
            },
            {
                "name": "guarida_calcular_expresion",
                "description": "Evalua expresiones aritmeticas de forma 100% determinista y segura via AST para evitar errores numericos del LLM.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "expresion": {"type": "string"},
                    },
                    "required": ["expresion"],
                },
            },
            {
                "name": "guarida_verificar_respuesta",
                "description": "Verifica deterministicamente si los archivos y cifras citados por el modelo existen en el contexto recuperado.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "respuesta_modelo": {"type": "string"},
                        "contexto_fuentes": {"type": "string"},
                        "archivos_validos": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["respuesta_modelo", "contexto_fuentes"],
                },
            },
            {
                "name": "guarida_worker_submit_task",
                "description": "Encola o ejecuta una tarea en GuarIdA Local Worker con soporte de idempotencia.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "task_type": {"type": "string"},
                        "payload": {"type": "object"},
                        "queue_type": {"type": "string", "enum": ["reactive", "proactive"], "default": "reactive"},
                        "priority": {"type": "integer", "default": 50},
                        "requester_agent": {"type": "string", "default": "mcp"},
                        "project_id": {"type": "string"},
                        "idempotency_key": {"type": "string"},
                        "execute_now": {"type": "boolean", "default": False},
                    },
                    "required": ["task_type"],
                },
            },
            {
                "name": "guarida_worker_get_task_status",
                "description": "Consulta el estado actual de una tarea del Local Worker por task_id.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"task_id": {"type": "string"}},
                    "required": ["task_id"],
                },
            },
            {
                "name": "guarida_worker_get_task_result",
                "description": "Obtiene el resultado normalizado y evidencias de una tarea del Local Worker.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"task_id": {"type": "string"}},
                    "required": ["task_id"],
                },
            },
            {
                "name": "guarida_worker_list_capabilities",
                "description": "Lista las capacidades registradas en GuarIdA Local Worker con estado y metricas.",
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            },
            {
                "name": "guarida_worker_get_project_context",
                "description": "Obtiene el paquete contextual incremental del proyecto activo para el agente.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"project_id": {"type": "string"}},
                },
            },
            {
                "name": "guarida_worker_get_project_changes",
                "description": "Inspecciona cambios Git y detecta artefactos prohibidos o secretos sin invocar LLM.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"project_id": {"type": "string"}},
                },
            },
            {
                "name": "guarida_worker_get_diagnostics",
                "description": "Devuelve diagnostico de salud, sandbox, hardware y metricas del Local Worker.",
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        ]

    def _ejecutar_herramienta(self, nombre: str, args: dict[str, Any]) -> dict[str, Any]:
        if nombre == "guarida_listar_proyectos":
            return {"proyectos": self.proyectos.listar_proyectos()}

        if nombre == "guarida_buscar_contexto":
            proyecto_id = str(args["proyecto_id"])
            consulta = str(args["consulta"])
            top_k = int(args.get("top_k", 5))
            presupuesto_tokens = args.get("presupuesto_tokens")
            if (
                proyecto_id not in self.proyectos._arboles_codigo
                and proyecto_id not in self.proyectos._chunks_texto
            ):
                if self.proyectos.obtener_proyecto(proyecto_id):
                    self.proyectos.escanear_e_indexar_proyecto(proyecto_id)
            contexto, fuentes = self.proyectos.buscar_contexto_hibrido(
                proyecto_id=proyecto_id,
                consulta=consulta,
                top_k=top_k,
                presupuesto_tokens=int(presupuesto_tokens) if presupuesto_tokens is not None else None,
            )
            return {"contexto": contexto, "fuentes": fuentes}

        if nombre == "guarida_prefetch_contexto":
            proyecto_id = str(args["proyecto_id"])
            ruta_archivo = str(args["ruta_archivo"])
            asincrono = bool(args.get("asincrono", True))
            if (
                proyecto_id not in self.proyectos._arboles_codigo
                and proyecto_id not in self.proyectos._chunks_texto
            ):
                if self.proyectos.obtener_proyecto(proyecto_id):
                    self.proyectos.escanear_e_indexar_proyecto(proyecto_id)
            res = self.proyectos.prefetch_contexto_archivo(
                proyecto_id=proyecto_id,
                ruta_archivo=ruta_archivo,
                asincrono=asincrono,
            )
            return {"ok": True, "encolado": bool(res) if asincrono else True}

        if nombre == "guarida_recuperar_jit":
            proyecto_id = str(args["proyecto_id"])
            consulta = str(args["consulta"])
            clave_archivo = args.get("clave_archivo")
            presupuesto_tokens = args.get("presupuesto_tokens")
            if (
                proyecto_id not in self.proyectos._arboles_codigo
                and proyecto_id not in self.proyectos._chunks_texto
            ):
                if self.proyectos.obtener_proyecto(proyecto_id):
                    self.proyectos.escanear_e_indexar_proyecto(proyecto_id)
            return self.proyectos.recuperar_just_in_time(
                proyecto_id=proyecto_id,
                consulta=consulta,
                clave_archivo=str(clave_archivo) if clave_archivo else None,
                presupuesto_tokens=int(presupuesto_tokens) if presupuesto_tokens is not None else None,
            )

        if nombre == "guarida_expandir_grafo_ast":
            proyecto_id = str(args["proyecto_id"])
            semillas = [str(s) for s in args.get("nodos_semilla", [])]
            max_prof = int(args.get("max_profundidad", 2))
            incluir_entrantes = bool(args.get("incluir_entrantes", True))
            dependencias = self.cache.expandir_dependencias_ast_recursivo(
                proyecto_id=proyecto_id,
                nodos_semilla=semillas,
                max_profundidad=max_prof,
                incluir_entrantes=incluir_entrantes,
            )
            return {"dependencias": dependencias}

        if nombre == "guarida_registrar_hecho":
            hecho_id = self.proyectos.registrar_hecho(
                sujeto=str(args["sujeto"]),
                predicado=str(args["predicado"]),
                objeto=str(args["objeto"]),
                proyecto_id=args.get("proyecto_id"),
                sesion_id=args.get("sesion_id"),
                origen_tipo="mcp",
            )
            return {"id": hecho_id, "estado": "activo"}

        if nombre == "guarida_consultar_memoria":
            proyecto_id = args.get("proyecto_id")
            sesion_id = args.get("sesion_id")
            incluir_superseded = bool(args.get("incluir_superseded", False))
            hechos = (
                self.proyectos.obtener_auditoria_hechos(proyecto_id=proyecto_id, sesion_id=sesion_id)
                if incluir_superseded
                else self.proyectos.obtener_hechos_activos(proyecto_id=proyecto_id, sesion_id=sesion_id)
            )
            return {"hechos": hechos}

        if nombre == "guarida_sanitizar_texto":
            texto = str(args["texto"])
            modo = str(args.get("modo", self.proyectos.sanitizador.modo))
            origen = str(args.get("origen", "mcp"))
            san = SanitizadorPrivacidad(modo=modo)
            res = san.sanitizar_texto(texto, origen=origen)
            return {
                "texto_sanitizado": res.texto_sanitizado,
                "total_redacciones": res.total_redacciones,
                "modo": res.modo,
                "eventos_auditoria": [
                    {
                        "timestamp_utc": ev.timestamp_utc,
                        "regla": ev.regla,
                        "etiqueta": ev.etiqueta,
                        "origen": ev.origen,
                        "hmac_sha256": ev.hmac_sha256,
                    }
                    for ev in res.eventos_auditoria
                ],
            }

        if nombre == "guarida_analizar_patron_clinico":
            texto = str(args["texto"])
            san = SanitizadorPrivacidad(modo="rgpd_estricto").sanitizar_texto(texto, origen="mcp_clinica")
            res_clin = analizar_lenguaje_y_emocion(san.texto_sanitizado)
            return {
                "analisis": res_clin.a_dict(),
                "redacciones_rgpd": san.total_redacciones,
            }

        if nombre == "guarida_registrar_sesion_clinica":
            peticion = {
                "foco_diagnostico": args.get("foco_diagnostico", ""),
                "preguntas_especificas": args.get("preguntas_especificas", []),
                "escalas_solicitadas": args.get("escalas_solicitadas", []),
                "notas_clinicas_profesional": args.get("notas_clinicas_profesional", ""),
                "priorizar_enfoque_no_farmacologico": args.get(
                    "priorizar_enfoque_no_farmacologico", True
                ),
            }
            informe = self.clinica.registrar_y_analizar_sesion(
                paciente_id=str(args["paciente_id"]),
                texto_sesion=str(args["texto_sesion"]),
                peticion_profesional=peticion,
                alias_clinico=args.get("alias_clinico"),
                observacion_multimodal=args.get("observacion_multimodal"),
            )
            return {"informe": informe}

        if nombre == "guarida_obtener_historial_clinico":
            historial = self.clinica.obtener_historial_paciente(str(args["paciente_id"]))
            return {"paciente_id": str(args["paciente_id"]), "sesiones": historial}

        if nombre == "guarida_consultar_rag_especialidad":
            return self.rag_especialidades.consultar_rag_especialidad(
                especialidad=str(args["especialidad"]),
                consulta=str(args["consulta"]),
                top_k=int(args.get("top_k", 4)),
            )

        if nombre == "guarida_normalizar_json":
            res_json = importar_json_tolerante(
                texto_raw=str(args.get("texto") or ""),
                campos_requeridos=args.get("campos_requeridos"),
                compacto_salida=bool(args.get("compacto", True)),
            )
            return res_json.a_dict()

        if nombre == "guarida_solicitar_accion_so":
            return self.acciones_so.solicitar_accion(
                accion=str(args["accion"]),
                objetivo=str(args["objetivo"]),
                motivo=str(args.get("motivo") or ""),
                proyecto_id=args.get("proyecto_id"),
                editor=str(args.get("editor") or "vscode"),
                elevado=bool(args.get("elevado", False)),
            )

        if nombre == "guarida_ejecutar_comando_so":
            return self.acciones_so.solicitar_accion(
                accion="ejecutar_comando",
                objetivo=str(args["comando"]),
                motivo=str(args.get("motivo") or ""),
                proyecto_id=args.get("proyecto_id"),
                elevado=bool(args.get("elevado", False)),
            )

        if nombre == "guarida_listar_permisos_so":
            return {
                "solicitudes": self.acciones_so.listar_solicitudes(
                    solo_pendientes=bool(args.get("solo_pendientes", False))
                )
            }

        if nombre == "guarida_explorar":
            proyecto_id = str(args["proyecto_id"])
            consulta = str(args["consulta"])
            simbolo = str(args.get("simbolo") or "").strip()
            top_k = int(args.get("top_k", 5))
            max_prof = int(args.get("max_profundidad", 2))
            incluir_br = bool(args.get("incluir_blast_radius", True))
            presupuesto_tokens = args.get("presupuesto_tokens")
            if (
                proyecto_id not in self.proyectos._arboles_codigo
                and proyecto_id not in self.proyectos._chunks_texto
            ):
                if self.proyectos.obtener_proyecto(proyecto_id):
                    self.proyectos.escanear_e_indexar_proyecto(proyecto_id)

            contexto, fuentes = self.proyectos.buscar_contexto_hibrido(
                proyecto_id=proyecto_id,
                consulta=consulta,
                top_k=top_k,
                presupuesto_tokens=int(presupuesto_tokens) if presupuesto_tokens is not None else None,
            )
            simbolos_coincidentes = (
                self.cache.buscar_nodos_ast(proyecto_id, simbolo or consulta, limite=top_k)
            )
            semillas = [s["id_nodo"] for s in simbolos_coincidentes[:3]]
            if not semillas and proyecto_id in self.proyectos._arboles_codigo:
                arbol = self.proyectos._arboles_codigo[proyecto_id]
                for f in fuentes:
                    if f.get("tipo") == "ast_nodo":
                        for nid, nodo in arbol.nodos.items():
                            if nodo.ruta_archivo == f.get("archivo") and nodo.nombre == f.get("nombre"):
                                semillas.append(nid)
                                break
            semillas = list(dict.fromkeys(semillas))
            call_paths = (
                self.cache.expandir_dependencias_ast_recursivo(
                    proyecto_id=proyecto_id,
                    nodos_semilla=semillas,
                    max_profundidad=max_prof,
                )
                if semillas
                else []
            )
            blast_radius = (
                self.cache.calcular_blast_radius(
                    proyecto_id=proyecto_id,
                    nodos_semilla=semillas,
                    max_profundidad=max_prof,
                )
                if incluir_br and semillas
                else None
            )
            return {
                "contexto": contexto,
                "fuentes": fuentes,
                "simbolos_coincidentes": simbolos_coincidentes,
                "call_paths": call_paths,
                "blast_radius": blast_radius,
            }

        if nombre == "guarida_analizar_impacto":
            proyecto_id = str(args["proyecto_id"])
            modo = str(args.get("modo") or "completo").lower()
            semillas = [str(s) for s in (args.get("nodos_semilla") or []) if s]
            max_prof = int(args.get("max_profundidad", 3))
            incluir_tests = bool(args.get("incluir_tests", False))
            if (
                proyecto_id not in self.proyectos._arboles_codigo
                and proyecto_id not in self.proyectos._chunks_texto
            ):
                if self.proyectos.obtener_proyecto(proyecto_id):
                    self.proyectos.escanear_e_indexar_proyecto(proyecto_id)

            res: dict[str, Any] = {"proyecto_id": proyecto_id, "modo": modo}
            if modo in ("blast_radius", "completo") and semillas:
                res["blast_radius"] = self.cache.calcular_blast_radius(
                    proyecto_id=proyecto_id,
                    nodos_semilla=semillas,
                    max_profundidad=max_prof,
                )
            if modo in ("codigo_muerto", "completo"):
                res["codigo_muerto"] = self.cache.detectar_codigo_muerto(
                    proyecto_id=proyecto_id,
                    incluir_tests=incluir_tests,
                )
            if modo in ("ciclos", "completo"):
                res["ciclos"] = self.cache.detectar_ciclos_ast(proyecto_id=proyecto_id)
            return res

        if nombre == "guarida_buscar_patron_ast":
            proy = self.proyectos.obtener_proyecto(str(args["proyecto_id"]))
            if not proy:
                raise ValueError(f"Proyecto no encontrado: {args['proyecto_id']}")
            return buscar_patron_ast_externo(
                directorio_raiz=proy["ruta_directorio"],
                patron=str(args["patron"]),
                lenguaje=args.get("lenguaje"),
                limite=int(args.get("limite", 25)),
            )

        if nombre == "guarida_inspeccionar_lineas":
            proy = self.proyectos.obtener_proyecto(str(args["proyecto_id"]))
            if not proy:
                raise ValueError(f"Proyecto no encontrado: {args['proyecto_id']}")
            return leer_ventana_lineas_segura(
                directorio_raiz=proy["ruta_directorio"],
                ruta_relativa=str(args["ruta_relativa"]),
                linea_inicio=int(args.get("linea_inicio", 1)),
                linea_fin=int(args.get("linea_fin", 60)),
            )

        if nombre == "guarida_calcular_expresion":
            return evaluar_calculo_seguro(str(args["expresion"]))

        if nombre == "guarida_verificar_respuesta":
            return verificar_anclas_respuesta(
                respuesta_modelo=str(args["respuesta_modelo"]),
                contexto_fuentes=str(args["contexto_fuentes"]),
                archivos_validos=args.get("archivos_validos"),
            )

        if nombre == "guarida_worker_submit_task":
            return self.worker.submit_task(
                task_type=str(args["task_type"]),
                payload=args.get("payload") if isinstance(args.get("payload"), dict) else {},
                queue_type=str(args.get("queue_type") or "reactive"),
                priority=int(args.get("priority") or 50),
                requester_agent=str(args.get("requester_agent") or "mcp"),
                project_id=args.get("project_id"),
                idempotency_key=args.get("idempotency_key"),
                execute_now=bool(args.get("execute_now", False)),
            )

        if nombre == "guarida_worker_get_task_status":
            res = self.worker.get_task_status(str(args["task_id"]))
            if res is None:
                raise ValueError(f"Tarea no encontrada: {args['task_id']}")
            return res

        if nombre == "guarida_worker_get_task_result":
            res = self.worker.get_task_result(str(args["task_id"]))
            if res is None:
                raise ValueError(f"Tarea no encontrada: {args['task_id']}")
            return res

        if nombre == "guarida_worker_list_capabilities":
            return {"capabilities": self.worker.list_capabilities()}

        if nombre == "guarida_worker_get_project_context":
            return self.worker.get_project_context(project_id=args.get("project_id"))

        if nombre == "guarida_worker_get_project_changes":
            return self.worker.get_project_changes(project_id=args.get("project_id"))

        if nombre == "guarida_worker_get_diagnostics":
            return self.worker.get_diagnostics()

        raise KeyError(f"Herramienta MCP desconocida: '{nombre}'")

    def procesar_mensaje(self, solicitud: dict[str, Any]) -> Optional[dict[str, Any]]:
        """Procesa un mensaje JSON-RPC 2.0 del protocolo MCP y devuelve respuesta (o None si es notificación)."""
        metodo = solicitud.get("method")
        req_id = solicitud.get("id")
        params = solicitud.get("params") or {}

        # Las notificaciones en JSON-RPC 2.0 no llevan campo 'id' ni esperan respuesta
        if req_id is None:
            return None

        if metodo == "initialize":
            return self._respuesta_ok(
                req_id,
                {
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "guarida-mcp", "version": "0.1.0"},
                },
            )

        if metodo == "ping":
            return self._respuesta_ok(req_id, {})

        if metodo == "tools/list":
            return self._respuesta_ok(req_id, {"tools": self.definiciones_herramientas()})

        if metodo == "tools/call":
            nombre = params.get("name")
            args = params.get("arguments") or {}
            if not nombre:
                return self._respuesta_error(req_id, -32602, "Falta el parámetro 'name'.")
            try:
                resultado = self._ejecutar_herramienta(str(nombre), dict(args))
                return self._respuesta_ok(
                    req_id,
                    {
                        "content": [
                            {
                                "type": "text",
                                "text": exportar_json_estandar(resultado, compacto=True),
                            }
                        ],
                        "isError": False,
                    },
                )
            except KeyError as e_key:
                return self._respuesta_error(req_id, -32602, str(e_key))
            except Exception as e_exec:
                return self._respuesta_ok(
                    req_id,
                    {
                        "content": [{"type": "text", "text": f"Error: {e_exec}"}],
                        "isError": True,
                    },
                )

        return self._respuesta_error(req_id, -32601, f"Método no soportado: '{metodo}'")

    def servir_stdio(
        self,
        stream_in: Optional[TextIO] = None,
        stream_out: Optional[TextIO] = None,
    ) -> None:
        """Bucle principal leyendo peticiones JSON-RPC por línea desde stdin y escribiendo en stdout."""
        entrada = stream_in or sys.stdin
        salida = stream_out or sys.stdout

        for linea in entrada:
            linea_limpia = linea.strip()
            if not linea_limpia:
                continue
            try:
                solicitud = json.loads(linea_limpia)
            except json.JSONDecodeError as e_json:
                res_tol = importar_json_tolerante(linea_limpia)
                if res_tol.ok and isinstance(res_tol.datos, dict):
                    solicitud = res_tol.datos
                else:
                    solicitud = None
                    respuesta = self._respuesta_error(None, -32700, f"JSON inválido: {e_json}")
            if solicitud is not None:
                respuesta = self.procesar_mensaje(solicitud)
            if respuesta is not None:
                salida.write(exportar_json_estandar(respuesta, compacto=True) + "\n")
                salida.flush()


if __name__ == "__main__":
    ServidorMCPGuarida().servir_stdio()
