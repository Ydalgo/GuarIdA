# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Orquestador Multi-Agente (Coder / Tester / Reviewer) sobre git worktree aislado (ADR-021 / IDEA-005)."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager.calibracion import GestorPerfilesCAM, clasificar_perfil_tarea
from guarida_manager.coordinador_cpu import CoordinadorCPU
from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.execution import PoliticaSandbox, SandboxEjecucion
from guarida_manager.roles import MensajeInterModelo, RolAgente
from guarida_manager.telemetry import TRAZADOR_AGENTES

_PATRONES_ARCHIVO_PROHIBIDO = (
    ".env",
    ".git",
    "id_rsa",
    "credentials",
    "secrets",
)
_EXT_PROHIBIDAS = {".pem", ".key", ".p12", ".pfx", ".db", ".sqlite", ".sqlite3", ".gguf"}
_RE_SECRETOS_DIFF = re.compile(
    r"(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)


def resolver_git_ejecutable() -> Optional[str]:
    ruta = GestorHerramientasBunker.resolver_ruta_ejecutable("git")
    if ruta:
        return str(ruta)
    return shutil.which("git")


def validar_ruta_relativa_segura(raiz_worktree: Path, ruta_relativa: str) -> Path:
    """Valida que la ruta destino permanezca dentro del worktree y no toque secretos, symlinks ni .git."""
    raw = str(ruta_relativa or "").strip().replace("\\", "/")
    if not raw or raw.startswith("/") or ":" in raw:
        raise ValueError(f"Ruta inválida para edición agéntica: '{ruta_relativa}'")
    objetivo_sin_resolver = raiz_worktree / raw
    if objetivo_sin_resolver.is_symlink():
        raise ValueError(f"Enlace simbólico bloqueado por política de seguridad: '{ruta_relativa}'")
    for padre in objetivo_sin_resolver.parents:
        if padre == raiz_worktree:
            break
        if padre.is_symlink():
            raise ValueError(f"Ruta con enlace simbólico bloqueada: '{ruta_relativa}'")
    objetivo = objetivo_sin_resolver.resolve()
    raiz_res = raiz_worktree.resolve()
    if raiz_res != objetivo and raiz_res not in objetivo.parents:
        raise ValueError(f"Intento de path traversal bloqueado: '{ruta_relativa}'")

    partes = [p.lower() for p in Path(raw).parts]
    for parte in partes:
        if any(parte == p or parte.startswith(p + ".") for p in _PATRONES_ARCHIVO_PROHIBIDO):
            raise ValueError(f"Archivo protegido por política de seguridad: '{ruta_relativa}'")
    if Path(raw).suffix.lower() in _EXT_PROHIBIDAS:
        raise ValueError(f"Extensión protegida no editable por agentes: '{ruta_relativa}'")
    return objetivo


@dataclass
class ResultadoPruebasAgente:
    ejecutado: bool
    exito: bool
    comando: list[str]
    codigo_salida: int
    resumen: str
    salida: str = ""
    sandbox_backend: str = ""
    aislamiento_os_completo: bool = False


@dataclass
class ResultadoRevisionAgente:
    aprobado: bool
    hallazgos: list[str]
    archivos_modificados: list[str]
    diff_texto: str


@dataclass
class ResultadoOrquestacionAgente:
    exito: bool
    estado: str  # "APROBADO" | "RECHAZADO" | "ERROR"
    iteraciones: int
    ruta_worktree: str
    usa_git_worktree: bool
    mensajes_inter_modelo: list[dict[str, Any]] = field(default_factory=list)
    archivos_modificados: list[str] = field(default_factory=list)
    diff: str = ""
    resultado_tester: Optional[dict[str, Any]] = None
    resultado_reviewer: Optional[dict[str, Any]] = None
    motivo_final: str = ""
    perfil_cam: Optional[dict[str, Any]] = None
    trace_id: Optional[str] = None
    plan_dag: Optional[dict[str, Any]] = None


@dataclass
class NodoDAG:
    """Nodo de un plan DAG verificable y reanudable (IDEA-020)."""

    id: str
    titulo: str
    rol: str
    dependencias: list[str] = field(default_factory=list)
    estado: str = "pendiente"  # pendiente | en_progreso | completado | fallido
    verificacion_obligatoria: bool = True
    intentos: int = 0
    resultado: Optional[dict[str, Any]] = None


class GrafoPlanDAG:
    """Planificador DAG con validacion aciclica, checkpoints y verificacion post-condicion."""

    def __init__(self, tarea: str, nodos: Optional[list[NodoDAG]] = None) -> None:
        self.tarea = str(tarea or "")
        self.nodos: dict[str, NodoDAG] = {}
        for n in nodos or []:
            self.agregar_nodo(n)

    def agregar_nodo(self, nodo: NodoDAG) -> None:
        self.nodos[nodo.id] = nodo

    def validar_sin_ciclos(self) -> list[str]:
        """Valida dependencias existentes y devuelve orden topologico o lanza ValueError si hay ciclo."""
        for nid, nodo in self.nodos.items():
            for dep in nodo.dependencias:
                if dep not in self.nodos:
                    raise ValueError(f"Dependencia inexistente '{dep}' en nodo '{nid}'.")
        visita: dict[str, int] = {}  # 0=no, 1=en_curso, 2=hecho
        orden: list[str] = []

        def _dfs(nid: str) -> None:
            st = visita.get(nid, 0)
            if st == 1:
                raise ValueError(f"Ciclo detectado en GrafoPlanDAG involucrando '{nid}'.")
            if st == 2:
                return
            visita[nid] = 1
            for dep in self.nodos[nid].dependencias:
                _dfs(dep)
            visita[nid] = 2
            orden.append(nid)

        for nid in self.nodos:
            if visita.get(nid, 0) == 0:
                _dfs(nid)
        return orden

    def siguientes_ejecutables(self) -> list[NodoDAG]:
        return [
            n
            for n in self.nodos.values()
            if n.estado in ("pendiente", "fallido")
            and all(self.nodos[d].estado == "completado" for d in n.dependencias)
        ]

    def ejecutar_plan(
        self,
        ejecutores: dict[str, Callable[[NodoDAG], Any]],
        verificadores: Optional[dict[str, Callable[[NodoDAG, Any], bool]]] = None,
        max_reintentos: int = 1,
    ) -> dict[str, Any]:
        """Ejecuta nodos pendientes en orden topologico con verificacion obligatoria y soporte de reanudacion."""
        orden = self.validar_sin_ciclos()
        verifs = verificadores or {}
        for nid in orden:
            nodo = self.nodos[nid]
            if nodo.estado == "completado":
                continue
            if any(self.nodos[d].estado != "completado" for d in nodo.dependencias):
                nodo.estado = "fallido"
                continue
            fn = ejecutores.get(nid)
            if fn is None:
                nodo.estado = "fallido"
                nodo.resultado = {"error": f"Sin ejecutor para nodo '{nid}'"}
                continue

            completado = False
            for _ in range(max(1, int(max_reintentos))):
                nodo.intentos += 1
                nodo.estado = "en_progreso"
                try:
                    salida = fn(nodo)
                    verif_fn = verifs.get(nid)
                    verif_ok = bool(verif_fn(nodo, salida)) if verif_fn else (not nodo.verificacion_obligatoria or bool(salida))
                    if verif_ok:
                        nodo.estado = "completado"
                        nodo.resultado = salida if isinstance(salida, dict) else {"valor": salida}
                        completado = True
                        break
                    nodo.estado = "fallido"
                    nodo.resultado = {"error": "Post-condicion de verificacion no superada"}
                except Exception as exc:
                    nodo.estado = "fallido"
                    nodo.resultado = {"error": str(exc)}
            if not completado:
                break
        return self.to_dict()

    def to_dict(self) -> dict[str, Any]:
        return {
            "tarea": self.tarea,
            "nodos": [asdict(n) for n in self.nodos.values()],
            "completado": all(n.estado == "completado" for n in self.nodos.values()) if self.nodos else False,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GrafoPlanDAG":
        nodos = [NodoDAG(**n) for n in data.get("nodos") or []]
        return cls(tarea=str(data.get("tarea") or ""), nodos=nodos)


class GestorWorktreeAislado:
    """Crea y limpia un git worktree aislado (o copia temporal si no es repo Git)."""

    def __init__(self, repo_origen: Path) -> None:
        self.repo_origen = Path(repo_origen).resolve()
        self.git_bin = resolver_git_ejecutable()
        self.dir_temp: Optional[Path] = None
        self.ruta_worktree: Optional[Path] = None
        self.rama_temporal: Optional[str] = None
        self.usa_git_worktree = False

    def __enter__(self) -> "GestorWorktreeAislado":
        self.dir_temp = Path(tempfile.mkdtemp(prefix="guarida_wt_"))
        es_git = bool(self.git_bin and (self.repo_origen / ".git").exists())
        if es_git:
            wt_dir = self.dir_temp / "wt"
            rama = f"guarida-wt-{uuid.uuid4().hex[:8]}"
            proc = subprocess.run(
                [self.git_bin, "worktree", "add", "-b", rama, str(wt_dir), "HEAD"],
                cwd=str(self.repo_origen),
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if proc.returncode == 0 and wt_dir.is_dir():
                self.ruta_worktree = wt_dir
                self.rama_temporal = rama
                self.usa_git_worktree = True
                return self

        # Respaldo aislado si el directorio no tiene commits HEAD o no es repo Git
        copia = self.dir_temp / "sandbox"
        shutil.copytree(
            self.repo_origen,
            copia,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv", "venv", "node_modules", "datos", "runtime"),
        )
        self.ruta_worktree = copia
        self.usa_git_worktree = False
        return self

    def obtener_diff(self) -> tuple[str, list[str]]:
        if not self.ruta_worktree:
            return "", []
        if self.usa_git_worktree and self.git_bin:
            st = subprocess.run(
                [self.git_bin, "status", "--porcelain"],
                cwd=str(self.ruta_worktree),
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            archivos = []
            for linea in st.stdout.splitlines():
                if len(linea) > 3:
                    archivos.append(linea[3:].strip())
            # Añadir untracked al diff con git add -N para visibilidad completa sin commitear
            subprocess.run(
                [self.git_bin, "add", "-N", "."],
                cwd=str(self.ruta_worktree),
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            df = subprocess.run(
                [self.git_bin, "diff"],
                cwd=str(self.ruta_worktree),
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            return df.stdout, archivos

        # Respaldo real sin Git: calcular diff unificado contra el repositorio origen para revisar secretos y cambios
        import difflib as _difflib

        archivos_mod: list[str] = []
        bloques_diff: list[str] = []
        for ruta_wt in sorted(self.ruta_worktree.rglob("*")):
            if not ruta_wt.is_file():
                continue
            rel = ruta_wt.relative_to(self.ruta_worktree)
            if any(p in {".git", "__pycache__", ".venv", "venv", "node_modules"} for p in rel.parts):
                continue
            rel_posix = rel.as_posix()
            orig = self.repo_origen / rel
            try:
                nuevo_txt = ruta_wt.read_text(encoding="utf-8", errors="replace")
                viejo_txt = orig.read_text(encoding="utf-8", errors="replace") if orig.is_file() else ""
            except OSError:
                continue
            if not orig.is_file() or nuevo_txt != viejo_txt:
                archivos_mod.append(rel_posix)
                lineas_diff = list(
                    _difflib.unified_diff(
                        viejo_txt.splitlines(keepends=True),
                        nuevo_txt.splitlines(keepends=True),
                        fromfile=f"a/{rel_posix}",
                        tofile=f"b/{rel_posix}",
                    )
                )
                if lineas_diff:
                    bloques_diff.append("".join(lineas_diff))
        return "".join(bloques_diff), archivos_mod

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self.usa_git_worktree and self.git_bin and self.ruta_worktree:
            subprocess.run(
                [self.git_bin, "worktree", "remove", "--force", str(self.ruta_worktree)],
                cwd=str(self.repo_origen),
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            if self.rama_temporal:
                subprocess.run(
                    [self.git_bin, "branch", "-D", self.rama_temporal],
                    cwd=str(self.repo_origen),
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
        if self.dir_temp and self.dir_temp.exists():
            shutil.rmtree(self.dir_temp, ignore_errors=True)


class OrquestadorMultiAgente:
    """Coordina el bucle Coordinador -> Coder -> Tester -> Reviewer en un worktree aislado."""

    def __init__(self, coordinador: Optional[CoordinadorCPU] = None) -> None:
        self.coordinador = coordinador or CoordinadorCPU()

    @staticmethod
    def validar_comando_test_seguro(comando: Optional[list[str]]) -> list[str]:
        """Lista blanca estricta de comandos de prueba ejecutables por el rol Tester."""
        if not comando:
            return [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
        cmd = [str(x).strip() for x in comando if str(x).strip()]
        if not cmd:
            return [sys.executable, "-m", "unittest", "discover", "-s", "tests"]

        texto = " ".join(cmd)
        if any(tok in texto for tok in ("&&", "||", ";", "|", ">", "<", "`", "$(", "..", "\n", "\r", "\0")):
            raise ValueError(f"Comando de test rechazado por contener operadores de shell inseguros: '{texto}'")

        cabecera = Path(cmd[0]).name.lower()
        es_python = (
            cabecera in ("python", "python.exe", "python3", "python3.exe")
            or bool(re.fullmatch(r"python3(?:\.\d+)?(?:\.exe)?", cabecera))
        )
        if cabecera in ("pytest", "pytest.exe"):
            modulo = "pytest"
            args = cmd[1:]
        elif es_python:
            if len(cmd) < 3 or cmd[1] != "-m" or cmd[2] not in ("unittest", "pytest"):
                raise ValueError(
                    "El rol Tester exige 'python -m unittest ...' o 'python -m pytest ...' "
                    "sin flags previos a '-m' (prohibido '-c', '--eval', etc.)."
                )
            modulo = cmd[2]
            args = cmd[3:]
        else:
            raise ValueError(
                "El rol Tester solo permite ejecutar 'python -m unittest ...', 'python -m pytest ...' o 'pytest ...' dentro del worktree."
            )

        if modulo == "unittest":
            flags_sin_valor = {"discover", "-v", "--verbose", "-q", "--quiet", "-f", "--failfast", "-b", "--buffer", "--catch", "--locals"}
            flags_con_valor = {"-s", "--start-directory", "-t", "--top-level-directory", "-p", "--pattern", "-k"}
        else:
            flags_sin_valor = {"-v", "--verbose", "-q", "--quiet", "-x", "--exitfirst", "-s", "--no-header"}
            flags_con_valor = {"-k", "-m", "--maxfail", "--tb", "--durations", "--color", "--capture"}

        esperando_valor = False
        ultimo_flag = ""
        for arg in args:
            if esperando_valor:
                if ultimo_flag in ("-s", "--start-directory", "-t", "--top-level-directory"):
                    if Path(arg).is_absolute() or arg.startswith(("/", "\\")):
                        raise ValueError(f"Ruta absoluta no permitida en '{ultimo_flag}': '{arg}'")
                esperando_valor = False
                ultimo_flag = ""
                continue

            if arg in flags_sin_valor:
                continue
            if arg in flags_con_valor:
                esperando_valor = True
                ultimo_flag = arg
                continue
            if arg.startswith("--") and "=" in arg:
                prefijo, val = arg.split("=", 1)
                if prefijo in flags_con_valor:
                    if prefijo in ("--start-directory", "--top-level-directory") and (Path(val).is_absolute() or val.startswith(("/", "\\"))):
                        raise ValueError(f"Ruta absoluta no permitida en '{prefijo}': '{val}'")
                    continue
            if arg.startswith("-"):
                raise ValueError(f"Flag '{arg}' no permitido en comando de test '{modulo}'.")
            if Path(arg).is_absolute() or arg.startswith(("/", "\\")):
                raise ValueError(f"Ruta absoluta no permitida en argumento de test: '{arg}'")

        if esperando_valor:
            raise ValueError(f"Falta el valor para el flag '{ultimo_flag}' en el comando de test.")
        return cmd

    @staticmethod
    def aplicar_cambios_en_worktree(
        raiz_worktree: Path,
        cambios: list[dict[str, str]],
    ) -> list[str]:
        """Valida sintaxis AST (si es .py) y escribe archivos de forma segura en el worktree."""
        if not cambios:
            raise ValueError("El rol Coder no generó cambios aplicables.")
        escritos: list[str] = []
        for item in cambios:
            rel = str(item.get("archivo") or "").strip()
            contenido = item.get("contenido")
            if contenido is None:
                raise ValueError(f"Falta 'contenido' para el archivo '{rel}'.")
            destino = validar_ruta_relativa_segura(raiz_worktree, rel)
            if destino.suffix.lower() == ".py":
                try:
                    ast.parse(str(contenido), filename=rel)
                except SyntaxError as exc:
                    raise ValueError(f"Error de sintaxis Python en '{rel}' (línea {exc.lineno}): {exc.msg}") from exc
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(str(contenido), encoding="utf-8")
            escritos.append(rel.replace("\\", "/"))
        return escritos

    @staticmethod
    def _entorno_limpio_tester() -> dict[str, str]:
        """Construye un entorno minimo sin tokens, credenciales ni claves del host."""
        import os

        claves_seguras = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "HOME", "USERPROFILE", "LANG", "LC_ALL")
        env = {k: os.environ[k] for k in claves_seguras if k in os.environ}
        env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return env

    def ejecutar_tester(
        self,
        raiz_worktree: Path,
        comando_test: Optional[list[str]] = None,
        timeout: float = 45.0,
    ) -> ResultadoPruebasAgente:
        cmd = self.validar_comando_test_seguro(comando_test)
        res = SandboxEjecucion.ejecutar(
            cmd=cmd,
            raiz_worktree=raiz_worktree,
            politica=PoliticaSandbox(timeout_s=timeout),
        )
        salida = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
        exito = res.exito
        resumen = "Pruebas superadas" if exito else f"Pruebas fallidas (exit={res.codigo_salida})"
        return ResultadoPruebasAgente(
            ejecutado=True,
            exito=exito,
            comando=cmd,
            codigo_salida=res.codigo_salida,
            resumen=resumen,
            salida=salida[-2500:],
            sandbox_backend=res.backend_aislamiento,
            aislamiento_os_completo=res.aislamiento_os_completo,
        )

    @staticmethod
    def ejecutar_reviewer(
        diff_texto: str,
        archivos_modificados: list[str],
        res_tester: ResultadoPruebasAgente,
    ) -> ResultadoRevisionAgente:
        hallazgos: list[str] = []
        if not archivos_modificados:
            hallazgos.append("No se detectaron archivos modificados en el worktree.")
        if not res_tester.exito:
            hallazgos.append(f"El rol Tester falló: {res_tester.resumen}")
        if _RE_SECRETOS_DIFF.search(diff_texto or ""):
            hallazgos.append("Detectado posible secreto o clave privada en el diff generado.")
        return ResultadoRevisionAgente(
            aprobado=len(hallazgos) == 0,
            hallazgos=hallazgos,
            archivos_modificados=archivos_modificados,
            diff_texto=diff_texto,
        )

    def ejecutar_ciclo(
        self,
        repo_origen: Path,
        tarea: str,
        generar_parche_fn: Callable[[str, int, Optional[str]], list[dict[str, str]]],
        comando_test: Optional[list[str]] = None,
        max_iteraciones: int = 2,
        ficha_cam: Optional[dict[str, Any]] = None,
        aplicar_cambios: bool = False,
        guardar_parche_dir: Optional[Path] = None,
    ) -> ResultadoOrquestacionAgente:
        """Ejecuta el bucle Coordinador -> Coder -> Tester -> Reviewer en worktree aislado."""
        raiz_repo = Path(repo_origen).resolve()
        if not raiz_repo.is_dir():
            raise FileNotFoundError(f"El repositorio '{repo_origen}' no existe.")
        tarea_limpia = str(tarea or "").strip()
        if not tarea_limpia:
            raise ValueError("Se requiere describir la tarea para el Orquestador Multi-Agente.")

        trace_id = TRAZADOR_AGENTES.iniciar_traza("orquestador_multi_agente", tarea_limpia)
        plan_dag = GrafoPlanDAG(
            tarea=tarea_limpia,
            nodos=[
                NodoDAG(id="planificar", titulo="Enrutamiento Coordinador CPU", rol=RolAgente.COORDINADOR.value),
                NodoDAG(id="codificar", titulo="Generacion y aplicacion AST de parche", rol=RolAgente.CODER.value, dependencias=["planificar"]),
                NodoDAG(id="verificar_tests", titulo="Ejecucion aislada en Sandbox", rol="tester", dependencias=["codificar"]),
                NodoDAG(id="revisar_seguridad", titulo="Auditoria de diff y secretos", rol=RolAgente.REVIEWER.value, dependencias=["verificar_tests"]),
            ],
        )
        plan_dag.validar_sin_ciclos()

        mensajes: list[dict[str, Any]] = []
        t0_plan = time.monotonic()
        if ficha_cam:
            perfil_cam = GestorPerfilesCAM.resolver_configuracion_tarea(
                ficha_cam=ficha_cam,
                consulta=tarea_limpia,
                tiene_proyecto=True,
            )
        else:
            perfil_cam = {
                "aplicado": False,
                "perfil_id": clasificar_perfil_tarea(tarea_limpia, tiene_proyecto=True),
                "requiere_recalibracion": True,
            }
        decision, msg_plan = self.coordinador.enrutar_y_construir_mensaje(
            consulta=tarea_limpia,
            tiene_proyecto=True,
        )
        msg_plan.payload["perfil_cam"] = perfil_cam
        mensajes.append(asdict(msg_plan))
        plan_dag.nodos["planificar"].estado = "completado"
        plan_dag.nodos["planificar"].intentos = 1
        TRAZADOR_AGENTES.registrar_span(
            trace_id,
            agente=RolAgente.COORDINADOR.value,
            accion="planificar",
            duracion_ms=(time.monotonic() - t0_plan) * 1000.0,
            detalle={"perfil_cam": perfil_cam.get("perfil_id")},
        )

        feedback: Optional[str] = None
        ultimo_tester: Optional[ResultadoPruebasAgente] = None
        ultimo_reviewer: Optional[ResultadoRevisionAgente] = None
        archivos_finales: list[str] = []
        diff_final = ""
        iteraciones_reales = 0
        aprobado = False

        with GestorWorktreeAislado(raiz_repo) as wt:
            assert wt.ruta_worktree is not None
            for it in range(1, max(1, int(max_iteraciones)) + 1):
                iteraciones_reales = it
                t0_coder = time.monotonic()
                plan_dag.nodos["codificar"].intentos += 1
                try:
                    cambios = generar_parche_fn(tarea_limpia, it, feedback)
                    escritos = self.aplicar_cambios_en_worktree(wt.ruta_worktree, cambios)
                    plan_dag.nodos["codificar"].estado = "completado"
                    TRAZADOR_AGENTES.registrar_span(
                        trace_id,
                        agente=RolAgente.CODER.value,
                        accion="codificar",
                        duracion_ms=(time.monotonic() - t0_coder) * 1000.0,
                        detalle={"iteracion": it, "archivos": escritos},
                    )
                except ValueError as exc:
                    feedback = str(exc)
                    plan_dag.nodos["codificar"].estado = "fallido"
                    TRAZADOR_AGENTES.registrar_span(
                        trace_id,
                        agente=RolAgente.CODER.value,
                        accion="codificar",
                        estado="error",
                        duracion_ms=(time.monotonic() - t0_coder) * 1000.0,
                        detalle={"iteracion": it, "error": feedback},
                    )
                    mensajes.append(
                        asdict(
                            MensajeInterModelo(
                                emisor_rol=RolAgente.CODER.value,
                                receptor_rol=RolAgente.REVIEWER.value,
                                tipo_accion="ERROR_SINTAXIS_O_SEGURIDAD",
                                idioma_comunicacion="es",
                                payload={"iteracion": it, "error": feedback},
                            )
                        )
                    )
                    continue

                mensajes.append(
                    asdict(
                        MensajeInterModelo(
                            emisor_rol=RolAgente.CODER.value,
                            receptor_rol=RolAgente.REVIEWER.value,
                            tipo_accion="RESULTADO_PARCHE",
                            idioma_comunicacion="es",
                            payload={"iteracion": it, "archivos": escritos},
                        )
                    )
                )

                t0_test = time.monotonic()
                plan_dag.nodos["verificar_tests"].intentos += 1
                res_tester = self.ejecutar_tester(wt.ruta_worktree, comando_test=comando_test)
                ultimo_tester = res_tester
                plan_dag.nodos["verificar_tests"].estado = "completado" if res_tester.exito else "fallido"
                TRAZADOR_AGENTES.registrar_span(
                    trace_id,
                    agente="tester",
                    accion="verificar_tests",
                    estado="ok" if res_tester.exito else "error",
                    duracion_ms=(time.monotonic() - t0_test) * 1000.0,
                    detalle={"iteracion": it, "codigo_salida": res_tester.codigo_salida},
                )
                diff_txt, archivos_git = wt.obtener_diff()
                archivos_finales = archivos_git or escritos
                diff_final = diff_txt

                t0_rev = time.monotonic()
                plan_dag.nodos["revisar_seguridad"].intentos += 1
                res_rev = self.ejecutar_reviewer(diff_txt, archivos_finales, res_tester)
                ultimo_reviewer = res_rev
                plan_dag.nodos["revisar_seguridad"].estado = "completado" if res_rev.aprobado else "fallido"
                TRAZADOR_AGENTES.registrar_span(
                    trace_id,
                    agente=RolAgente.REVIEWER.value,
                    accion="revisar_seguridad",
                    estado="ok" if res_rev.aprobado else "error",
                    duracion_ms=(time.monotonic() - t0_rev) * 1000.0,
                    detalle={"iteracion": it, "aprobado": res_rev.aprobado},
                )
                mensajes.append(
                    asdict(
                        MensajeInterModelo(
                            emisor_rol=RolAgente.REVIEWER.value,
                            receptor_rol=RolAgente.COORDINADOR.value,
                            tipo_accion="DICTAMEN_REVISION",
                            idioma_comunicacion="es",
                            payload={
                                "iteracion": it,
                                "aprobado": res_rev.aprobado,
                                "hallazgos": res_rev.hallazgos,
                                "tests_ok": res_tester.exito,
                            },
                        )
                    )
                )

                if res_rev.aprobado:
                    aprobado = True
                    # Conservar el parche aprobado ANTES de que __exit__ destruya el worktree
                    if guardar_parche_dir is not None and diff_final:
                        dir_p = Path(guardar_parche_dir)
                        dir_p.mkdir(parents=True, exist_ok=True)
                        (dir_p / f"parche_{trace_id}.diff").write_text(diff_final, encoding="utf-8")
                    if aplicar_cambios and wt.ruta_worktree is not None:
                        for rel_f in archivos_finales:
                            src_wt = (wt.ruta_worktree / rel_f).resolve()
                            dst_repo = (raiz_repo / rel_f).resolve()
                            if (
                                src_wt.is_file()
                                and src_wt.is_relative_to(wt.ruta_worktree.resolve())
                                and dst_repo.is_relative_to(raiz_repo)
                            ):
                                dst_repo.parent.mkdir(parents=True, exist_ok=True)
                                shutil.copy2(src_wt, dst_repo)
                    break
                feedback = "; ".join(res_rev.hallazgos) + (f"\nSalida tests:\n{res_tester.salida}" if not res_tester.exito else "")

            motivo_final = (
                f"Parche verificado tras {iteraciones_reales} iteración(es) en entorno aislado."
                if aprobado
                else (feedback or "El parche no superó la revisión automática.")
            )
            TRAZADOR_AGENTES.cerrar_traza(
                trace_id,
                estado="APROBADO" if aprobado else "RECHAZADO",
                resumen=motivo_final,
            )
            return ResultadoOrquestacionAgente(
                exito=aprobado,
                estado="APROBADO" if aprobado else "RECHAZADO",
                iteraciones=iteraciones_reales,
                ruta_worktree=str(wt.ruta_worktree),
                usa_git_worktree=wt.usa_git_worktree,
                mensajes_inter_modelo=mensajes,
                archivos_modificados=archivos_finales,
                diff=diff_final[:12000],
                resultado_tester=asdict(ultimo_tester) if ultimo_tester else None,
                resultado_reviewer=asdict(ultimo_reviewer) if ultimo_reviewer else None,
                motivo_final=motivo_final,
                perfil_cam=perfil_cam,
                trace_id=trace_id,
                plan_dag=plan_dag.to_dict(),
            )


def extraer_hunks_diff_compacto(
    diff_texto: str,
    *,
    max_lineas_por_hunk: int = 80,
) -> list[dict[str, Any]]:
    """Segmenta un git diff por archivo y hunk acotado para revision con bajo consumo de tokens (ADR-043)."""
    if not diff_texto or not diff_texto.strip():
        return []

    hunks: list[dict[str, Any]] = []
    archivo_actual = ""
    lineas_actuales: list[str] = []

    def _volcar() -> None:
        if lineas_actuales:
            recorte = lineas_actuales[:max_lineas_por_hunk]
            hunks.append(
                {
                    "archivo": archivo_actual or "desconocido",
                    "lineas": len(recorte),
                    "truncado": len(lineas_actuales) > max_lineas_por_hunk,
                    "contenido": "\n".join(recorte),
                }
            )

    for linea in diff_texto.splitlines():
        if linea.startswith("diff --git "):
            _volcar()
            lineas_actuales = []
            partes = linea.split(" b/", 1)
            archivo_actual = partes[1].strip() if len(partes) == 2 else ""
        elif linea.startswith("@@ "):
            _volcar()
            lineas_actuales = [linea]
        elif lineas_actuales is not None and (
            linea.startswith(("+", "-", " ")) or linea.startswith("@@")
        ):
            if lineas_actuales or archivo_actual:
                lineas_actuales.append(linea)
    _volcar()
    return hunks
