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
from guarida_manager.mcp.herramientas import DEFINICIONES_HERRAMIENTAS_MCP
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
        return list(DEFINICIONES_HERRAMIENTAS_MCP)

    def _asegurar_proyecto_indexado(self, proyecto_id: str) -> None:
        if (
            proyecto_id not in self.proyectos._arboles_codigo
            and proyecto_id not in self.proyectos._chunks_texto
            and self.proyectos.obtener_proyecto(proyecto_id)
        ):
            self.proyectos.escanear_e_indexar_proyecto(proyecto_id)

    def _tool_buscar_contexto(self, args: dict[str, Any]) -> dict[str, Any]:
        proyecto_id = str(args["proyecto_id"])
        self._asegurar_proyecto_indexado(proyecto_id)
        presupuesto = args.get("presupuesto_tokens")
        contexto, fuentes = self.proyectos.buscar_contexto_hibrido(
            proyecto_id=proyecto_id,
            consulta=str(args["consulta"]),
            top_k=int(args.get("top_k", 5)),
            presupuesto_tokens=int(presupuesto) if presupuesto is not None else None,
        )
        return {"contexto": contexto, "fuentes": fuentes}

    def _tool_prefetch_contexto(self, args: dict[str, Any]) -> dict[str, Any]:
        proyecto_id = str(args["proyecto_id"])
        asincrono = bool(args.get("asincrono", True))
        self._asegurar_proyecto_indexado(proyecto_id)
        res = self.proyectos.prefetch_contexto_archivo(
            proyecto_id=proyecto_id,
            ruta_archivo=str(args["ruta_archivo"]),
            asincrono=asincrono,
        )
        return {"ok": True, "encolado": bool(res) if asincrono else True}

    def _tool_recuperar_jit(self, args: dict[str, Any]) -> dict[str, Any]:
        proyecto_id = str(args["proyecto_id"])
        self._asegurar_proyecto_indexado(proyecto_id)
        clave_archivo = args.get("clave_archivo")
        presupuesto = args.get("presupuesto_tokens")
        return self.proyectos.recuperar_just_in_time(
            proyecto_id=proyecto_id,
            consulta=str(args["consulta"]),
            clave_archivo=str(clave_archivo) if clave_archivo else None,
            presupuesto_tokens=int(presupuesto) if presupuesto is not None else None,
        )

    def _tool_sanitizar_texto(self, args: dict[str, Any]) -> dict[str, Any]:
        modo = str(args.get("modo", self.proyectos.sanitizador.modo))
        res = SanitizadorPrivacidad(modo=modo).sanitizar_texto(
            str(args["texto"]), origen=str(args.get("origen", "mcp"))
        )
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

    def _tool_analizar_patron_clinico(self, args: dict[str, Any]) -> dict[str, Any]:
        san = SanitizadorPrivacidad(modo="rgpd_estricto").sanitizar_texto(
            str(args["texto"]), origen="mcp_clinica"
        )
        return {
            "analisis": analizar_lenguaje_y_emocion(san.texto_sanitizado).a_dict(),
            "redacciones_rgpd": san.total_redacciones,
        }

    def _tool_registrar_sesion_clinica(self, args: dict[str, Any]) -> dict[str, Any]:
        peticion = {
            "foco_diagnostico": args.get("foco_diagnostico", ""),
            "preguntas_especificas": args.get("preguntas_especificas", []),
            "escalas_solicitadas": args.get("escalas_solicitadas", []),
            "notas_clinicas_profesional": args.get("notas_clinicas_profesional", ""),
            "priorizar_enfoque_no_farmacologico": args.get("priorizar_enfoque_no_farmacologico", True),
        }
        informe = self.clinica.registrar_y_analizar_sesion(
            paciente_id=str(args["paciente_id"]),
            texto_sesion=str(args["texto_sesion"]),
            peticion_profesional=peticion,
            alias_clinico=args.get("alias_clinico"),
            observacion_multimodal=args.get("observacion_multimodal"),
        )
        return {"informe": informe}

    def _tool_explorar(self, args: dict[str, Any]) -> dict[str, Any]:
        proyecto_id = str(args["proyecto_id"])
        consulta = str(args["consulta"])
        simbolo = str(args.get("simbolo") or "").strip()
        top_k = int(args.get("top_k", 5))
        max_prof = int(args.get("max_profundidad", 2))
        presupuesto = args.get("presupuesto_tokens")
        self._asegurar_proyecto_indexado(proyecto_id)
        contexto, fuentes = self.proyectos.buscar_contexto_hibrido(
            proyecto_id=proyecto_id,
            consulta=consulta,
            top_k=top_k,
            presupuesto_tokens=int(presupuesto) if presupuesto is not None else None,
        )
        simbolos = self.cache.buscar_nodos_ast(proyecto_id, simbolo or consulta, limite=top_k)
        semillas = [s["id_nodo"] for s in simbolos[:3]]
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
            self.cache.expandir_dependencias_ast_recursivo(proyecto_id=proyecto_id, nodos_semilla=semillas, max_profundidad=max_prof)
            if semillas
            else []
        )
        blast_radius = (
            self.cache.calcular_blast_radius(proyecto_id=proyecto_id, nodos_semilla=semillas, max_profundidad=max_prof)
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

    def _tool_analizar_impacto(self, args: dict[str, Any]) -> dict[str, Any]:
        proyecto_id = str(args["proyecto_id"])
        modo = str(args.get("modo") or "completo").lower()
        semillas = [str(s) for s in (args.get("nodos_semilla") or []) if s]
        self._asegurar_proyecto_indexado(proyecto_id)
        res: dict[str, Any] = {"proyecto_id": proyecto_id, "modo": modo}
        if modo in ("blast_radius", "completo") and semillas:
            res["blast_radius"] = self.cache.calcular_blast_radius(
                proyecto_id=proyecto_id, nodos_semilla=semillas, max_profundidad=int(args.get("max_profundidad", 3))
            )
        if modo in ("codigo_muerto", "completo"):
            res["codigo_muerto"] = self.cache.detectar_codigo_muerto(
                proyecto_id=proyecto_id, incluir_tests=bool(args.get("incluir_tests", False))
            )
        if modo in ("ciclos", "completo"):
            res["ciclos"] = self.cache.detectar_ciclos_ast(proyecto_id=proyecto_id)
        return res

    def _tool_buscar_patron_ast(self, args: dict[str, Any]) -> dict[str, Any]:
        proy = self.proyectos.obtener_proyecto(str(args["proyecto_id"]))
        if not proy:
            raise ValueError(f"Proyecto no encontrado: {args['proyecto_id']}")
        return buscar_patron_ast_externo(
            directorio_raiz=proy["ruta_directorio"],
            patron=str(args["patron"]),
            lenguaje=args.get("lenguaje"),
            limite=int(args.get("limite", 25)),
        )

    def _tool_inspeccionar_lineas(self, args: dict[str, Any]) -> dict[str, Any]:
        proy = self.proyectos.obtener_proyecto(str(args["proyecto_id"]))
        if not proy:
            raise ValueError(f"Proyecto no encontrado: {args['proyecto_id']}")
        return leer_ventana_lineas_segura(
            directorio_raiz=proy["ruta_directorio"],
            ruta_relativa=str(args["ruta_relativa"]),
            linea_inicio=int(args.get("linea_inicio", 1)),
            linea_fin=int(args.get("linea_fin", 60)),
        )

    def _tool_worker_get_task(self, args: dict[str, Any], *, resultado: bool) -> dict[str, Any]:
        res = (
            self.worker.get_task_result(str(args["task_id"]))
            if resultado
            else self.worker.get_task_status(str(args["task_id"]))
        )
        if res is None:
            raise ValueError(f"Tarea no encontrada: {args['task_id']}")
        return res

    def _ejecutar_herramienta(self, nombre: str, args: dict[str, Any]) -> dict[str, Any]:
        despacho = {
            "guarida_listar_proyectos": lambda a: {"proyectos": self.proyectos.listar_proyectos()},
            "guarida_buscar_contexto": self._tool_buscar_contexto,
            "guarida_prefetch_contexto": self._tool_prefetch_contexto,
            "guarida_recuperar_jit": self._tool_recuperar_jit,
            "guarida_expandir_grafo_ast": lambda a: {
                "dependencias": self.cache.expandir_dependencias_ast_recursivo(
                    proyecto_id=str(a["proyecto_id"]),
                    nodos_semilla=[str(s) for s in a.get("nodos_semilla", [])],
                    max_profundidad=int(a.get("max_profundidad", 2)),
                    incluir_entrantes=bool(a.get("incluir_entrantes", True)),
                )
            },
            "guarida_registrar_hecho": lambda a: {
                "id": self.proyectos.registrar_hecho(
                    sujeto=str(a["sujeto"]),
                    predicado=str(a["predicado"]),
                    objeto=str(a["objeto"]),
                    proyecto_id=a.get("proyecto_id"),
                    sesion_id=a.get("sesion_id"),
                    origen_tipo="mcp",
                ),
                "estado": "activo",
            },
            "guarida_consultar_memoria": lambda a: {
                "hechos": (
                    self.proyectos.obtener_auditoria_hechos(proyecto_id=a.get("proyecto_id"), sesion_id=a.get("sesion_id"))
                    if bool(a.get("incluir_superseded", False))
                    else self.proyectos.obtener_hechos_activos(proyecto_id=a.get("proyecto_id"), sesion_id=a.get("sesion_id"))
                )
            },
            "guarida_sanitizar_texto": self._tool_sanitizar_texto,
            "guarida_analizar_patron_clinico": self._tool_analizar_patron_clinico,
            "guarida_registrar_sesion_clinica": self._tool_registrar_sesion_clinica,
            "guarida_obtener_historial_clinico": lambda a: {
                "paciente_id": str(a["paciente_id"]),
                "sesiones": self.clinica.obtener_historial_paciente(str(a["paciente_id"])),
            },
            "guarida_consultar_rag_especialidad": lambda a: self.rag_especialidades.consultar_rag_especialidad(
                especialidad=str(a["especialidad"]), consulta=str(a["consulta"]), top_k=int(a.get("top_k", 4))
            ),
            "guarida_normalizar_json": lambda a: importar_json_tolerante(
                texto_raw=str(a.get("texto") or ""),
                campos_requeridos=a.get("campos_requeridos"),
                compacto_salida=bool(a.get("compacto", True)),
            ).a_dict(),
            "guarida_solicitar_accion_so": lambda a: self.acciones_so.solicitar_accion(
                accion=str(a["accion"]),
                objetivo=str(a["objetivo"]),
                motivo=str(a.get("motivo") or ""),
                proyecto_id=a.get("proyecto_id"),
                editor=str(a.get("editor") or "vscode"),
                elevado=bool(a.get("elevado", False)),
            ),
            "guarida_ejecutar_comando_so": lambda a: self.acciones_so.solicitar_accion(
                accion="ejecutar_comando",
                objetivo=str(a["comando"]),
                motivo=str(a.get("motivo") or ""),
                proyecto_id=a.get("proyecto_id"),
                elevado=bool(a.get("elevado", False)),
            ),
            "guarida_listar_permisos_so": lambda a: {
                "solicitudes": self.acciones_so.listar_solicitudes(solo_pendientes=bool(a.get("solo_pendientes", False)))
            },
            "guarida_explorar": self._tool_explorar,
            "guarida_analizar_impacto": self._tool_analizar_impacto,
            "guarida_buscar_patron_ast": self._tool_buscar_patron_ast,
            "guarida_inspeccionar_lineas": self._tool_inspeccionar_lineas,
            "guarida_calcular_expresion": lambda a: evaluar_calculo_seguro(str(a["expresion"])),
            "guarida_verificar_respuesta": lambda a: verificar_anclas_respuesta(
                respuesta_modelo=str(a["respuesta_modelo"]),
                contexto_fuentes=str(a["contexto_fuentes"]),
                archivos_validos=a.get("archivos_validos"),
            ),
            "guarida_worker_submit_task": lambda a: self.worker.submit_task(
                task_type=str(a["task_type"]),
                payload=a.get("payload") if isinstance(a.get("payload"), dict) else {},
                queue_type=str(a.get("queue_type") or "reactive"),
                priority=int(a.get("priority") or 50),
                requester_agent=str(a.get("requester_agent") or "mcp"),
                project_id=a.get("project_id"),
                idempotency_key=a.get("idempotency_key"),
                execute_now=bool(a.get("execute_now", False)),
            ),
            "guarida_worker_get_task_status": lambda a: self._tool_worker_get_task(a, resultado=False),
            "guarida_worker_get_task_result": lambda a: self._tool_worker_get_task(a, resultado=True),
            "guarida_worker_list_capabilities": lambda _a: {"capabilities": self.worker.list_capabilities()},
            "guarida_worker_get_project_context": lambda a: self.worker.get_project_context(project_id=a.get("project_id")),
            "guarida_worker_get_project_changes": lambda a: self.worker.get_project_changes(project_id=a.get("project_id")),
            "guarida_worker_get_diagnostics": lambda _a: self.worker.get_diagnostics(),
        }
        fn = despacho.get(nombre)
        if fn is None:
            raise KeyError(f"Herramienta MCP desconocida: '{nombre}'")
        return fn(args)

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
