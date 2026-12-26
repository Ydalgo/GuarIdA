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
