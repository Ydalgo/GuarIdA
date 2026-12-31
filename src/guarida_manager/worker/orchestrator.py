# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Orquestador determinista inicial del Local Worker (Etapa 1: sin carga de LLM)."""

from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path
from typing import Any, Optional

from guarida_manager.execution.sandbox import PoliticaSandbox, SandboxEjecucion
from guarida_manager.orquestador_agentes import OrquestadorMultiAgente, resolver_git_ejecutable
from guarida_manager.telemetry import TRAZADOR_AGENTES
from guarida_manager.worker.capabilities.selector_pruebas import SelectorPruebas
from guarida_manager.worker.execution_cache import ExecutionCache, calcular_hashes_archivos
from guarida_manager.worker.queue_store import WorkerQueueStore
from guarida_manager.worker.slm_profiles import GestorSLMWorker, MAPA_TAREA_A_PERFIL_SLM

_RE_LINK_MD = re.compile(r"\[[^\]]+\]\(([^)#\s]+)(?:#[^)\s]*)?\)")
_RE_SECRETOS_DIFF = re.compile(
    r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]+PRIVATE KEY-----)"
)


def _sha256_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


class OrquestadorWorker:
    """Enrutador y ejecutor determinista de tareas sobre SandboxEjecucion y SelectorPruebas."""

    CAPACIDADES_BASE = (
        {
            "capability_id": "validate_documentation",
            "version": "1.0.0",
            "state": "ACTIVE",
            "risk_domain": "A",
            "entrypoint": "guarida_manager.worker.orchestrator:validate_documentation",
        },
        {
            "capability_id": "check_git_changes",
            "version": "1.0.0",
            "state": "ACTIVE",
            "risk_domain": "A",
            "entrypoint": "guarida_manager.worker.orchestrator:check_git_changes",
        },
        {
            "capability_id": "select_tests",
            "version": "1.0.0",
            "state": "ACTIVE",
            "risk_domain": "A",
            "entrypoint": "guarida_manager.worker.capabilities.selector_pruebas:SelectorPruebas",
        },
        {
            "capability_id": "run_selective_tests",
            "version": "1.0.0",
            "state": "ACTIVE",
            "risk_domain": "B",
            "entrypoint": "guarida_manager.worker.orchestrator:run_selective_tests",
        },
        {
            "capability_id": "project_context",
            "version": "1.0.0",
            "state": "ACTIVE",
            "risk_domain": "A",
            "entrypoint": "guarida_manager.worker.orchestrator:project_context",
        },
        {
            "capability_id": "slm_clasificar",
            "version": "1.0.0",
            "state": "ACTIVE",
            "risk_domain": "A",
            "entrypoint": "guarida_manager.worker.slm_profiles:clasificador",
        },
        {
            "capability_id": "slm_extraer",
            "version": "1.0.0",
            "state": "ACTIVE",
            "risk_domain": "A",
            "entrypoint": "guarida_manager.worker.slm_profiles:extractor",
        },
        {
            "capability_id": "slm_resumir",
            "version": "1.0.0",
            "state": "ACTIVE",
            "risk_domain": "A",
            "entrypoint": "guarida_manager.worker.slm_profiles:resumidor",
        },
        {
            "capability_id": "slm_tool_call",
            "version": "1.0.0",
            "state": "ACTIVE",
            "risk_domain": "A",
            "entrypoint": "guarida_manager.worker.slm_profiles:tool_caller",
        },
    )

    def __init__(
        self,
        store: WorkerQueueStore,
        repo_root: Optional[Path] = None,
        gestor_slm: Optional[GestorSLMWorker] = None,
        execution_cache: Optional[ExecutionCache] = None,
    ) -> None:
        self.store = store
        self.repo_root = Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[3]
        self.gestor_slm = gestor_slm or GestorSLMWorker()
        self.execution_cache = execution_cache or ExecutionCache(store)
        self._registrar_capacidades_base()

    def _registrar_capacidades_base(self) -> None:
        for cap in self.CAPACIDADES_BASE:
            self.store.registrar_capacidad_base(
                capability_id=cap["capability_id"],
                version=cap["version"],
                state=cap["state"],
                risk_domain=cap["risk_domain"],
                sha256=_sha256_texto(f"{cap['capability_id']}:{cap['version']}:{cap['entrypoint']}"),
                entrypoint=cap["entrypoint"],
            )

    def _resolver_raiz_proyecto(self, payload: dict[str, Any]) -> Path:
        ruta_raw = payload.get("workspace_dir") or payload.get("project_dir")
        if not ruta_raw:
            return self.repo_root
        raw_str = str(ruta_raw).strip()
        if ".." in raw_str.replace("\\", "/").split("/"):
            raise ValueError(f"Path traversal rechazado en workspace_dir: '{raw_str}'")
        candidato = Path(raw_str).resolve()
        if not candidato.is_dir():
            raise FileNotFoundError(f"Directorio de proyecto inexistente: {candidato}")
        if not candidato.is_relative_to(self.repo_root):
            raise PermissionError(
                f"Directorio fuera del workspace autorizado ({self.repo_root}): '{candidato}'"
            )
        return candidato

    def _validar_documentacion(self, raiz: Path) -> dict[str, Any]:
        docs_dir = raiz / "docs"
        if not docs_dir.is_dir():
            return {"ok": True, "checked_files": 0, "ascii_errors": [], "broken_links": []}

        ascii_errors: list[str] = []
        broken_links: list[dict[str, str]] = []
        checked = 0

        for item in docs_dir.rglob("*"):
            rel = item.relative_to(raiz).as_posix()
            try:
                rel.encode("ascii")
            except UnicodeEncodeError:
                ascii_errors.append(rel)

            if item.is_file() and item.suffix.lower() == ".md":
                checked += 1
                contenido = item.read_text(encoding="utf-8", errors="replace")
                for enlace in _RE_LINK_MD.findall(contenido):
                    if enlace.startswith(("http://", "https://", "mailto:", "file://")):
                        continue
                    destino = (item.parent / enlace).resolve()
                    if not destino.exists():
                        broken_links.append({"source": rel, "target": enlace})

        ok = not ascii_errors and not broken_links
        return {
            "ok": ok,
            "checked_files": checked,
            "ascii_errors": ascii_errors,
            "broken_links": broken_links,
        }

    def _inspeccionar_cambios_git(self, raiz: Path) -> dict[str, Any]:
        git_exe = resolver_git_ejecutable()
        if not git_exe or not (raiz / ".git").exists():
            return {
                "ok": True,
                "git_available": bool(git_exe),
                "changed_files": [],
                "forbidden_artifacts": [],
                "secret_hits": [],
            }

        res = SandboxEjecucion.ejecutar(
            [git_exe, "status", "--porcelain"],
            raiz_worktree=raiz,
            politica=PoliticaSandbox(timeout_s=15.0, max_memoria_mb=512, permitir_red=False, verificar_symlinks=False),
        )
        archivos: list[str] = []
        artefactos_prohibidos: list[str] = []
        secretos: list[str] = []
        for linea in (res.stdout or "").splitlines():
            if len(linea) < 4:
                continue
            ruta = linea[3:].strip().strip('"')
            if " -> " in ruta:
                ruta = ruta.split(" -> ", 1)[1].strip()
            archivos.append(ruta)
            low = ruta.lower().replace("\\", "/")
            if low.startswith("datos/") or low.endswith((".db", ".sqlite", ".sqlite3", ".env")):
                artefactos_prohibidos.append(ruta)
            p_abs = raiz / ruta
            if p_abs.is_file() and p_abs.stat().st_size <= 512_000:
                texto = p_abs.read_text(encoding="utf-8", errors="ignore")
                if _RE_SECRETOS_DIFF.search(texto):
                    secretos.append(ruta)

        return {
            "ok": res.exito and not artefactos_prohibidos and not secretos,
            "git_available": True,
            "changed_files": archivos,
            "forbidden_artifacts": artefactos_prohibidos,
            "secret_hits": secretos,
        }

    def _ejecutar_pruebas_selectivas(self, raiz: Path, payload: dict[str, Any]) -> dict[str, Any]:
        archivos = list(payload.get("changed_files") or [])
        if not archivos:
            git_info = self._inspeccionar_cambios_git(raiz)
            archivos = git_info.get("changed_files") or []

        plan = SelectorPruebas.seleccionar(archivos)
        if not bool(payload.get("run", True)) or not plan.comandos_unittest:
            return {
                "ok": True,
                "executed": False,
                "plan": plan.a_dict(),
                "runs": [],
            }

        timeout_s = float(payload.get("timeout_s") or 60.0)
        runs: list[dict[str, Any]] = []
        todo_ok = True
        for cmd in plan.comandos_unittest[:4]:
            cmd_seguro = OrquestadorMultiAgente.validar_comando_test_seguro(cmd)
            res = SandboxEjecucion.ejecutar(
                cmd_seguro,
                raiz_worktree=raiz,
                politica=PoliticaSandbox(timeout_s=timeout_s, max_memoria_mb=1024, permitir_red=False),
            )
            todo_ok = todo_ok and res.exito
            runs.append(
                {
                    "command": cmd_seguro,
                    "ok": res.exito,
                    "exit_code": res.codigo_salida,
                    "duration_s": round(res.duracion_s, 3),
                    "backend": res.backend_aislamiento,
                    "stdout_tail": (res.stdout or "")[-1200:],
                    "stderr_tail": (res.stderr or "")[-1200:],
                }
            )
        return {
            "ok": todo_ok,
            "executed": True,
            "plan": plan.a_dict(),
            "runs": runs,
        }

    def ejecutar_tarea(self, tarea: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta una tarea reclamada de forma determinista o la escala si requiere LLM."""
        task_id = str(tarea["task_id"])
        task_type = str(tarea["task_type"]).strip().lower()
        payload = dict(tarea.get("payload") or {})
        inicio = time.perf_counter()

        trace_id = TRAZADOR_AGENTES.iniciar_traza(
            origen=str(tarea.get("requester_agent") or "local_worker"),
            tarea=task_type,
        )

        try:
            raiz = self._resolver_raiz_proyecto(payload)
            cache_key: Optional[str] = None
            usar_cache = bool(payload.get("use_cache", task_type in ("validate_documentation", "select_tests")))
            if usar_cache and task_type in ("validate_documentation", "select_tests"):
                file_hashes = (
                    calcular_hashes_archivos(raiz)
                    if task_type == "validate_documentation"
                    else {}
                )
                cache_key = ExecutionCache.calcular_clave(
                    task_type,
                    payload,
                    configuracion={"repo": str(raiz)},
                    file_hashes=file_hashes,
                )
                hit = self.execution_cache.consultar(cache_key)
                if hit is not None:
                    res_hit = {**hit["result"], "cache_hit": True, "duration_ms": round((time.perf_counter() - inicio) * 1000.0, 2)}
                    TRAZADOR_AGENTES.registrar_span(
                        trace_id, agente="local_worker", accion=task_type, estado="cached", duracion_ms=res_hit["duration_ms"]
                    )
                    TRAZADOR_AGENTES.cerrar_traza(trace_id, estado="completada")
                    return self.store.completar_tarea(
                        task_id,
                        status="completed",
                        execution_mode="cached",
                        capability_id=task_type,
                        result=res_hit,
                    ) or {}

            if task_type == "validate_documentation":
                salida = self._validar_documentacion(raiz)
                cap_id = "validate_documentation"
            elif task_type == "check_git_changes":
                salida = self._inspeccionar_cambios_git(raiz)
                cap_id = "check_git_changes"
            elif task_type == "select_tests":
                plan = SelectorPruebas.seleccionar(payload.get("changed_files") or [])
                salida = {"ok": True, "plan": plan.a_dict()}
                cap_id = "select_tests"
            elif task_type == "run_selective_tests":
                salida = self._ejecutar_pruebas_selectivas(raiz, payload)
                cap_id = "run_selective_tests"
            elif task_type == "project_context":
                git_info = self._inspeccionar_cambios_git(raiz)
                plan = SelectorPruebas.seleccionar(git_info.get("changed_files") or [])
                salida = {
                    "ok": True,
                    "project": raiz.name,
                    "git_state": "modified" if git_info["changed_files"] else "clean",
                    "relevant_files": git_info["changed_files"][:25],
                    "recommended_checks": plan.categorias,
                    "recommended_patterns": plan.patrones_unittest,
                }
                cap_id = "project_context"
            elif task_type in MAPA_TAREA_A_PERFIL_SLM:
                perfil_slm = MAPA_TAREA_A_PERFIL_SLM[task_type]
                entrada_txt = str(payload.get("text") or payload.get("texto") or payload.get("input") or "")
                res_slm = self.gestor_slm.ejecutar_perfil(
                    perfil_slm,
                    entrada_txt,
                    contexto=payload,
                    ram_disponible_gb=payload.get("ram_disponible_gb"),
                )
                dur_ms = (time.perf_counter() - inicio) * 1000.0
                res_slm["duration_ms"] = round(dur_ms, 2)
                if res_slm.get("escalated"):
                    self.store.actualizar_metrica_capacidad(task_type, exito=False, duracion_ms=dur_ms)
                    TRAZADOR_AGENTES.registrar_span(
                        trace_id,
                        agente="local_worker_slm",
                        accion=task_type,
                        estado="escalated",
                        duracion_ms=dur_ms,
                        detalle={"reason": res_slm.get("reason")},
                    )
                    TRAZADOR_AGENTES.cerrar_traza(trace_id, estado="escalated", resumen=str(res_slm.get("reason")))
                    return self.store.completar_tarea(
                        task_id,
                        status="escalated",
                        execution_mode="escalated",
                        capability_id=task_type,
                        result=res_slm,
                    ) or {}
                self.store.actualizar_metrica_capacidad(task_type, exito=True, duracion_ms=dur_ms)
                TRAZADOR_AGENTES.registrar_span(
                    trace_id,
                    agente="local_worker_slm",
                    accion=task_type,
                    estado="ok",
                    duracion_ms=dur_ms,
                )
                TRAZADOR_AGENTES.cerrar_traza(trace_id, estado="completada")
                return self.store.completar_tarea(
                    task_id,
                    status="completed",
                    execution_mode="slm",
                    capability_id=task_type,
                    result=res_slm,
                ) or {}
            else:
                dur_ms = (time.perf_counter() - inicio) * 1000.0
                res_esc = {
                    "ok": False,
                    "escalated": True,
                    "reason": f"Tipo de tarea '{task_type}' no cubierto por capacidades deterministas de Etapa 1.",
                    "duration_ms": round(dur_ms, 2),
                }
                TRAZADOR_AGENTES.registrar_span(
                    trace_id,
                    agente="local_worker",
                    accion=task_type,
                    estado="escalated",
                    duracion_ms=dur_ms,
                    detalle={"reason": res_esc["reason"]},
                )
                TRAZADOR_AGENTES.cerrar_traza(trace_id, estado="escalated", resumen=res_esc["reason"])
                return self.store.completar_tarea(
                    task_id,
                    status="escalated",
                    execution_mode="escalated",
                    result=res_esc,
                ) or {}

            dur_ms = (time.perf_counter() - inicio) * 1000.0
            salida["duration_ms"] = round(dur_ms, 2)
            exito = bool(salida.get("ok", False))
            if cache_key and exito:
                self.execution_cache.guardar(cache_key, cap_id, salida)
            self.store.actualizar_metrica_capacidad(cap_id, exito=exito, duracion_ms=dur_ms)
            TRAZADOR_AGENTES.registrar_span(
                trace_id,
                agente="local_worker",
                accion=task_type,
                estado="ok" if exito else "error",
                duracion_ms=dur_ms,
            )
            TRAZADOR_AGENTES.cerrar_traza(trace_id, estado="completada" if exito else "fallida")
            return self.store.completar_tarea(
                task_id,
                status="completed" if exito else "failed",
                execution_mode="deterministic",
                capability_id=cap_id,
                result=salida,
            ) or {}
        except Exception as exc:
            dur_ms = (time.perf_counter() - inicio) * 1000.0
            TRAZADOR_AGENTES.registrar_span(
                trace_id,
                agente="local_worker",
                accion=task_type,
                estado="error",
                duracion_ms=dur_ms,
                detalle={"error": str(exc)},
            )
            TRAZADOR_AGENTES.cerrar_traza(trace_id, estado="fallida", resumen=str(exc))
            return self.store.completar_tarea(
                task_id,
                status="failed",
                execution_mode="deterministic",
                result={"ok": False, "error": str(exc), "duration_ms": round(dur_ms, 2)},
            ) or {}
