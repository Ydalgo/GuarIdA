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
        return "(Directorio aislado sin Git; cambios listos en sandbox)", []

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
    ) -> ResultadoOrquestacionAgente:
        """Ejecuta el bucle Coordinador -> Coder -> Tester -> Reviewer en worktree aislado."""
        raiz_repo = Path(repo_origen).resolve()
        if not raiz_repo.is_dir():
            raise FileNotFoundError(f"El repositorio '{repo_origen}' no existe.")
        tarea_limpia = str(tarea or "").strip()
        if not tarea_limpia:
            raise ValueError("Se requiere describir la tarea para el Orquestador Multi-Agente.")

        mensajes: list[dict[str, Any]] = []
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
                try:
                    cambios = generar_parche_fn(tarea_limpia, it, feedback)
                    escritos = self.aplicar_cambios_en_worktree(wt.ruta_worktree, cambios)
                except ValueError as exc:
                    feedback = str(exc)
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

                res_tester = self.ejecutar_tester(wt.ruta_worktree, comando_test=comando_test)
                ultimo_tester = res_tester
                diff_txt, archivos_git = wt.obtener_diff()
                archivos_finales = archivos_git or escritos
                diff_final = diff_txt

                res_rev = self.ejecutar_reviewer(diff_txt, archivos_finales, res_tester)
                ultimo_reviewer = res_rev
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
                    break
                feedback = "; ".join(res_rev.hallazgos) + (f"\nSalida tests:\n{res_tester.salida}" if not res_tester.exito else "")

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
                motivo_final=(
                    f"Parche verificado tras {iteraciones_reales} iteración(es) en entorno aislado."
                    if aprobado
                    else (feedback or "El parche no superó la revisión automática.")
                ),
                perfil_cam=perfil_cam,
            )
