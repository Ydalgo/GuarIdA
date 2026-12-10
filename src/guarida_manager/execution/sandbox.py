# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Sandbox de ejecucion para codigo generado o proyectos no confiables."""

from __future__ import annotations

import os
import platform
import shutil
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape as _xml_escape

from guarida_manager.execution.process_manager import ejecutar_con_limites


@dataclass(frozen=True)
class PoliticaSandbox:
    timeout_s: float = 45.0
    max_memoria_mb: int = 1024
    permitir_red: bool = False
    verificar_symlinks: bool = True


@dataclass(frozen=True)
class ResultadoSandbox:
    exito: bool
    codigo_salida: int
    stdout: str
    stderr: str
    duracion_s: float
    backend_aislamiento: str
    aislamiento_os_completo: bool
    expirado_timeout: bool = False
    arbol_terminado: bool = False
    advertencias: list[str] = field(default_factory=list)


def validar_worktree_sin_symlinks(raiz_worktree: Path) -> None:
    """Comprueba que ni la raiz ni los archivos/subdirectorios del worktree contengan symlinks."""
    raiz = Path(raiz_worktree)
    if raiz.is_symlink():
        raise ValueError(f"Se rechazo enlace simbolico en la raiz del worktree: {raiz}")
    for actual, dirs, files in os.walk(raiz, followlinks=False):
        p_actual = Path(actual)
        if ".git" in p_actual.parts:
            continue
        for d in list(dirs):
            if d == ".git":
                dirs.remove(d)
                continue
            if (p_actual / d).is_symlink():
                raise ValueError(f"Se rechazo directorio symlink en worktree: {p_actual / d}")
        for f in files:
            if (p_actual / f).is_symlink():
                raise ValueError(f"Se rechazo archivo symlink en worktree: {p_actual / f}")


class SandboxEjecucion:
    """Ejecuta comandos de verificacion con entorno aislado, limites y backend OS disponible."""

    _lock_sandboxes = threading.Lock()
    _sandboxes_sin_red_activos = 0

    @classmethod
    def hay_sandbox_sin_red_activo(cls) -> bool:
        """Indica si hay una ejecucion en sandbox sin aislamiento OS de red en curso."""
        with cls._lock_sandboxes:
            return cls._sandboxes_sin_red_activos > 0

    @staticmethod
    def detectar_windows_sandbox() -> Optional[str]:
        """Devuelve la ruta de WindowsSandbox.exe si esta disponible en el host."""
        if platform.system() != "Windows":
            return None
        encontrado = shutil.which("WindowsSandbox.exe")
        if encontrado:
            return encontrado
        sys_root = os.environ.get("SystemRoot") or r"C:\Windows"
        candidato = Path(sys_root) / "System32" / "WindowsSandbox.exe"
        return str(candidato) if candidato.is_file() else None

    @staticmethod
    def generar_configuracion_wsb(
        raiz_worktree: Path,
        comando_inicio: Optional[str] = None,
        solo_lectura: bool = False,
    ) -> str:
        """Genera un perfil XML .wsb de Windows Sandbox con red deshabilitada y acceso acotado al worktree."""
        ruta_segura = _xml_escape(str(Path(raiz_worktree).resolve()))
        ro_str = "true" if solo_lectura else "false"
        logon_xml = (
            f"\n  <LogonCommand>\n    <Command>{_xml_escape(comando_inicio)}</Command>\n  </LogonCommand>"
            if comando_inicio
            else ""
        )
        return (
            "<Configuration>\n"
            "  <VGpu>Disable</VGpu>\n"
            "  <Networking>Disable</Networking>\n"
            "  <AudioInput>Disable</AudioInput>\n"
            "  <VideoInput>Disable</VideoInput>\n"
            "  <ClipboardRedirection>Disable</ClipboardRedirection>\n"
            "  <PrinterRedirection>Disable</PrinterRedirection>\n"
            "  <ProtectedClient>Enable</ProtectedClient>\n"
            "  <MappedFolders>\n"
            "    <MappedFolder>\n"
            f"      <HostFolder>{ruta_segura}</HostFolder>\n"
            "      <SandboxFolder>C:\\Users\\WDAGUtilityAccount\\Desktop\\worktree</SandboxFolder>\n"
            f"      <ReadOnly>{ro_str}</ReadOnly>\n"
            "    </MappedFolder>\n"
            "  </MappedFolders>"
            f"{logon_xml}\n"
            "</Configuration>\n"
        )

    @staticmethod
    def construir_entorno_aislado(
        directorio_temporal: Path,
        permitir_red: bool = False,
    ) -> dict[str, str]:
        """Construye entorno minimo sin credenciales del host y con HOME/TEMP aislados."""
        claves_sistema = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL")
        env = {k: os.environ[k] for k in claves_sistema if k in os.environ}
        home_aislado = directorio_temporal / "home"
        temp_aislado = directorio_temporal / "tmp"
        home_aislado.mkdir(parents=True, exist_ok=True)
        temp_aislado.mkdir(parents=True, exist_ok=True)

        env["HOME"] = str(home_aislado)
        env["USERPROFILE"] = str(home_aislado)
        env["APPDATA"] = str(home_aislado)
        env["LOCALAPPDATA"] = str(home_aislado)
        env["TMP"] = str(temp_aislado)
        env["TEMP"] = str(temp_aislado)
        env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["GUARIDA_SANDBOX"] = "1"
        if not permitir_red:
            env["GUARIDA_MODO_OFFLINE"] = "1"
        return env

    @classmethod
    def detectar_backend_disponible(cls) -> tuple[str, bool]:
        """Informa el mejor backend disponible y si provee aislamiento OS completo de FS/red."""
        sis = platform.system()
        if sis == "Linux":
            if shutil.which("bwrap"):
                return "linux_bubblewrap", True
            return "posix_rlimit_pgroup", False
        if sis == "Windows":
            return "windows_job_isolated_env", False
        return "posix_rlimit_pgroup", False

    @classmethod
    def _envolver_comando_bwrap(
        cls,
        cmd: list[str],
        raiz_worktree: Path,
        permitir_red: bool,
    ) -> list[str]:
        envuelto = [
            "bwrap",
            "--die-with-parent",
            "--new-session",
            "--unshare-pid",
            "--ro-bind", "/", "/",
            "--tmpfs", "/home",
            "--tmpfs", "/root",
            "--dev", "/dev",
            "--proc", "/proc",
            "--tmpfs", "/tmp",
            "--bind", str(raiz_worktree), str(raiz_worktree),
            "--chdir", str(raiz_worktree),
        ]
        if not permitir_red:
            envuelto.append("--unshare-net")
        envuelto.extend(cmd)
        return envuelto

    @classmethod
    def ejecutar(
        cls,
        cmd: list[str],
        raiz_worktree: Path,
        politica: Optional[PoliticaSandbox] = None,
    ) -> ResultadoSandbox:
        pol = politica or PoliticaSandbox()
        raiz = Path(raiz_worktree).resolve()
        if not raiz.is_dir():
            raise FileNotFoundError(f"Directorio de trabajo inexistente para sandbox: {raiz}")
        if pol.verificar_symlinks:
            validar_worktree_sin_symlinks(raiz)

        backend, os_completo = cls.detectar_backend_disponible()
        advertencias: list[str] = []
        if not os_completo:
            advertencias.append(
                f"Backend '{backend}': aisla entorno, variables y arbol de procesos, "
                "pero no sustituye a un contenedor/AppContainer completo para codigo hostil."
            )

        with tempfile.TemporaryDirectory(prefix="guarida_sbx_") as tmp_sbx:
            env = cls.construir_entorno_aislado(Path(tmp_sbx), permitir_red=pol.permitir_red)
            cmd_efectivo = (
                cls._envolver_comando_bwrap(cmd, raiz, permitir_red=pol.permitir_red)
                if backend == "linux_bubblewrap"
                else cmd
            )
            registra_sin_red = not os_completo
            if registra_sin_red:
                with cls._lock_sandboxes:
                    cls._sandboxes_sin_red_activos += 1
            try:
                res = ejecutar_con_limites(
                    cmd=cmd_efectivo,
                    cwd=str(raiz),
                    env=env,
                    timeout_s=pol.timeout_s,
                    max_memoria_mb=pol.max_memoria_mb,
                )
            finally:
                if registra_sin_red:
                    with cls._lock_sandboxes:
                        cls._sandboxes_sin_red_activos = max(0, cls._sandboxes_sin_red_activos - 1)

        if pol.verificar_symlinks:
            validar_worktree_sin_symlinks(raiz)

        return ResultadoSandbox(
            exito=(res.codigo_salida == 0 and not res.expirado_timeout),
            codigo_salida=res.codigo_salida,
            stdout=res.stdout,
            stderr=res.stderr,
            duracion_s=res.duracion_s,
            backend_aislamiento=backend if backend == "linux_bubblewrap" else res.backend_procesos,
            aislamiento_os_completo=os_completo,
            expirado_timeout=res.expirado_timeout,
            arbol_terminado=res.arbol_terminado,
            advertencias=advertencias,
        )
