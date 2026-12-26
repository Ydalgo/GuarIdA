# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Catalogo declarativo de definiciones de herramientas MCP expuestas por GuarIdA."""

from __future__ import annotations

from typing import Any

DEFINICIONES_HERRAMIENTAS_MCP: list[dict[str, Any]] = [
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
            "properties": {"texto": {"type": "string"}},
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
            "properties": {"paciente_id": {"type": "string"}},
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
            "properties": {"solo_pendientes": {"type": "boolean", "default": False}},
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
            "properties": {"expresion": {"type": "string"}},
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


def ejecutar_tool_explorar(servidor: Any, args: dict[str, Any]) -> dict[str, Any]:
    """Combina busqueda hibrida, nodos AST, call paths y blast radius en una sola llamada."""
    proyecto_id = str(args["proyecto_id"])
    consulta = str(args["consulta"])
    simbolo = str(args.get("simbolo") or "").strip()
    top_k = int(args.get("top_k", 5))
    max_prof = int(args.get("max_profundidad", 2))
    presupuesto = args.get("presupuesto_tokens")
    servidor._asegurar_proyecto_indexado(proyecto_id)
    contexto, fuentes = servidor.proyectos.buscar_contexto_hibrido(
        proyecto_id=proyecto_id,
        consulta=consulta,
        top_k=top_k,
        presupuesto_tokens=int(presupuesto) if presupuesto is not None else None,
    )
    simbolos = servidor.cache.buscar_nodos_ast(proyecto_id, simbolo or consulta, limite=top_k)
    semillas = [s["id_nodo"] for s in simbolos[:3]]
    if not semillas and proyecto_id in servidor.proyectos._arboles_codigo:
        arbol = servidor.proyectos._arboles_codigo[proyecto_id]
        for f in fuentes:
            if f.get("tipo") == "ast_nodo":
                for nid, nodo in arbol.nodos.items():
                    if nodo.ruta_archivo == f.get("archivo") and nodo.nombre == f.get("nombre"):
                        semillas.append(nid)
                        break
    semillas = list(dict.fromkeys(semillas))
    call_paths = (
        servidor.cache.expandir_dependencias_ast_recursivo(
            proyecto_id=proyecto_id, nodos_semilla=semillas, max_profundidad=max_prof
        )
        if semillas
        else []
    )
    blast_radius = (
        servidor.cache.calcular_blast_radius(
            proyecto_id=proyecto_id, nodos_semilla=semillas, max_profundidad=max_prof
        )
        if bool(args.get("incluir_blast_radius", True)) and semillas
        else None
    )
    return {
        "contexto": contexto,
        "fuentes": fuentes,
        "simbolos_coincidentes": simbolos,
        "call_paths": call_paths,
        "blast_radius": blast_radius,
    }
