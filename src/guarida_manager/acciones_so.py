# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Interaccion controlada con el Sistema Operativo bajo lista blanca y permiso previo.

Reglas de seguridad (fuera del modelo):
1. Ninguna accion ni comando sobre el SO se ejecuta automaticamente al ser solicitado por el modelo;
   siempre queda en estado 'pendiente' hasta que el usuario la aprueba explicitamente.
2. Lista blanca cerrada de acciones: 'abrir_en_editor', 'abrir_carpeta', 'abrir_url', 'ejecutar_comando'.
   Prohibido ejecutar shells arbitrarios con operadores de encadenamiento (&&, ||, ;, |, >, <, $(, `).
3. Validacion estricta de rutas: solo archivos/carpetas dentro de un proyecto registrado
   (o directorios permitidos explicitos), bloqueando .env, .git, claves y bases de datos.
4. Doble puerta para privilegios elevados: si un comando requiere privilegios elevados, ademas de
   la aprobacion explicita del usuario, GuarIdA solicita autorizacion al Sistema Operativo
   (UAC en Windows via ShellExecuteExW 'runas', Polkit/pkexec o sudo en Linux, osascript en macOS).
"""

from __future__ import annotations

import ctypes
import os
import platform
import shlex
import shutil
import subprocess
import uuid
import webbrowser
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager.orquestador_agentes import validar_ruta_relativa_segura

ACCIONES_SO_PERMITIDAS = ("abrir_en_editor", "abrir_carpeta", "abrir_url", "ejecutar_comando")
EDITORES_PERMITIDOS = ("vscode", "notepad")

_OPERADORES_SHELL_PROHIBIDOS = ("&&", "||", ";", "|", ">", "<", "`", "$(", "\n", "\r", "\0")
_BINARIOS_ELEVADOS = frozenset({
    "sudo",
    "su",
    "pkexec",
    "doas",
    "runas",
    "net",
    "net.exe",
    "sc",
    "sc.exe",
    "reg",
    "reg.exe",
    "bcdedit",
    "bcdedit.exe",
    "diskpart",
    "diskpart.exe",
    "icacls",
    "icacls.exe",
    "takeown",
    "takeown.exe",
    "dism",
    "dism.exe",
    "sfc",
    "sfc.exe",
    "systemctl",
    "apt",
    "apt-get",
    "dnf",
    "yum",
    "pacman",
    "mount",
    "umount",
    "chown",
    "chmod",
    "iptables",
    "ufw",
    "modprobe",
    "service",
    "useradd",
    "usermod",
})


@dataclass
class SolicitudAccionSO:
    """Solicitud auditable de interaccion con el SO pendiente de aprobacion humana."""

    solicitud_id: str
    accion: str
    objetivo: str
    motivo: str
    proyecto_id: Optional[str] = None
    editor: str = "vscode"
    elevado: bool = False
    autorizacion_so: str = "no_requerida"  # "no_requerida" | "pendiente_so" | "autorizada_por_so" | "denegada_por_so"
    estado: str = "pendiente"              # "pendiente" | "ejecutada" | "denegada" | "error"
    fecha_solicitud_utc: str = ""
    fecha_resolucion_utc: Optional[str] = None
    detalle_resultado: str = ""
    codigo_salida: Optional[int] = None
    stdout: str = ""
    stderr: str = ""

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


def parsear_y_validar_comando_so(comando: str) -> list[str]:
    """Parsea un comando en argv seguro rechazando operadores de encadenamiento de shell."""
    raw = str(comando or "").strip()
    if not raw:
        raise ValueError("El comando a ejecutar no puede estar vacio.")
    for op in _OPERADORES_SHELL_PROHIBIDOS:
        if op in raw:
            raise ValueError(
                f"Comando rechazado por seguridad: contiene operador o caracter no permitido ({op!r})."
            )
    try:
        argv = shlex.split(raw, posix=(platform.system() != "Windows"))
    except ValueError as exc:
        raise ValueError(f"Sintaxis de comando invalida: {exc}") from exc
    if not argv:
        raise ValueError("El comando no contiene ningun ejecutable valido.")
    return argv


def es_comando_elevado(argv: list[str], elevado_solicitado: bool = False) -> bool:
    """Determina si el comando requiere privilegios elevados explicitos o por heuristica."""
    if elevado_solicitado:
        return True
    if not argv:
        return False
    cabecera = Path(argv[0]).name.lower()
    if cabecera in _BINARIOS_ELEVADOS:
        return True
    args_low = " ".join(argv[1:]).lower()
    if "runas" in args_low and cabecera in ("powershell", "powershell.exe", "pwsh", "pwsh.exe"):
        return True
    return False


def resolver_ejecutable_editor(editor: str) -> Optional[str]:
    """Resuelve un editor de la lista blanca sin usar shell."""
    ed = (editor or "vscode").strip().lower()
    if ed not in EDITORES_PERMITIDOS:
        raise ValueError(f"Editor no permitido: '{editor}'. Permitidos: {EDITORES_PERMITIDOS}")
    if ed == "vscode":
        for cand in ("code", "code.cmd", "code.exe"):
            ruta = shutil.which(cand)
            if ruta:
                return ruta
        if platform.system() == "Windows":
            posible = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe"
            if posible.is_file():
                return str(posible)
        return None
    if ed == "notepad":
        if platform.system() == "Windows":
            return shutil.which("notepad.exe") or "notepad.exe"
        return shutil.which("nano") or shutil.which("gedit")
    return None


def _ejecutar_elevado_windows_uac(argv: list[str], cwd: Optional[str]) -> tuple[bool, int, str, str]:
    """Solicita elevacion nativa UAC al SO Windows mediante ShellExecuteExW('runas')."""
    if platform.system() != "Windows":
        raise RuntimeError("ShellExecuteExW solo esta disponible en Windows.")

    class _SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_ulong),
            ("fMask", ctypes.c_ulong),
            ("hwnd", ctypes.c_void_p),
            ("lpVerb", ctypes.c_wchar_p),
            ("lpFile", ctypes.c_wchar_p),
            ("lpParameters", ctypes.c_wchar_p),
            ("lpDirectory", ctypes.c_wchar_p),
            ("nShow", ctypes.c_int),
            ("hInstApp", ctypes.c_void_p),
            ("lpIDList", ctypes.c_void_p),
            ("lpClass", ctypes.c_wchar_p),
            ("hkeyClass", ctypes.c_void_p),
            ("dwHotKey", ctypes.c_ulong),
            ("hIconOrMonitor", ctypes.c_void_p),
            ("hProcess", ctypes.c_void_p),
        ]

    SEE_MASK_NOCLOSEPROCESS = 0x00000040
    SW_SHOWNORMAL = 1
    ERROR_CANCELLED = 1223
    INFINITE = 0xFFFFFFFF

    ejecutable = argv[0]
    parametros = subprocess.list2cmdline(argv[1:]) if len(argv) > 1 else ""
    sei = _SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(_SHELLEXECUTEINFOW)
    sei.fMask = SEE_MASK_NOCLOSEPROCESS
    sei.hwnd = None
    sei.lpVerb = "runas"
    sei.lpFile = ejecutable
    sei.lpParameters = parametros or None
    sei.lpDirectory = cwd or None
    sei.nShow = SW_SHOWNORMAL

    shell32 = ctypes.windll.shell32
    kernel32 = ctypes.windll.kernel32
    ok = shell32.ShellExecuteExW(ctypes.byref(sei))
    if not ok:
        err = ctypes.GetLastError()
        if err == ERROR_CANCELLED:
            return False, err, "", "Autorizacion UAC cancelada o denegada por el sistema operativo."
        return False, err, "", f"Fallo al solicitar elevacion UAC al SO (codigo {err})."

    exit_code = 0
    if sei.hProcess:
        try:
            kernel32.WaitForSingleObject(sei.hProcess, INFINITE)
            code_buf = ctypes.c_ulong(0)
            if kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code_buf)):
                exit_code = int(code_buf.value)
        finally:
            kernel32.CloseHandle(sei.hProcess)
    return True, exit_code, "Ejecutado con autorizacion UAC del sistema operativo.", ""


def _autorizar_y_ejecutar_elevado_so(argv: list[str], cwd: Optional[str]) -> tuple[bool, int, str, str]:
    """Solicita autorizacion al Sistema Operativo segun plataforma y ejecuta el comando elevado."""
    sistema = platform.system()
    if sistema == "Windows":
        return _ejecutar_elevado_windows_uac(argv, cwd)

    if sistema == "Darwin":
        cmd_str = " ".join(shlex.quote(a) for a in argv)
        script = f'do shell script "{cmd_str.replace(chr(34), chr(92) + chr(34))}" with administrator privileges'
        proc = subprocess.run(
            ["osascript", "-e", script],
            shell=False,
            capture_output=True,
            text=True,
            timeout=120,
            cwd=cwd,
        )
        if proc.returncode != 0 and "User canceled" in (proc.stderr or ""):
            return False, proc.returncode, proc.stdout or "", "Autorizacion de administrador cancelada en macOS."
        return True, proc.returncode, proc.stdout or "", proc.stderr or ""

    # Linux / POSIX: priorizar Polkit (pkexec) o sudo
    elev_bin = shutil.which("pkexec") or shutil.which("sudo")
    if not elev_bin:
        return False, 127, "", "No se encontro 'pkexec' ni 'sudo' para solicitar autorizacion elevada al SO."
    cmd_elev = argv if Path(argv[0]).name in ("pkexec", "sudo", "doas") else [elev_bin, *argv]
    proc = subprocess.run(
        cmd_elev,
        shell=False,
        capture_output=True,
        text=True,
        timeout=120,
        cwd=cwd,
    )
    if proc.returncode in (126, 127) and "dismissed" in (proc.stderr or "").lower():
        return False, proc.returncode, proc.stdout or "", "Autorizacion Polkit/sudo denegada por el SO."
    return True, proc.returncode, proc.stdout or "", proc.stderr or ""


class GestorAccionesSO:
    """Cola de solicitudes con permiso previo obligatorio para interactuar con el SO."""

    def __init__(
        self,
        resolvedor_proyecto: Optional[Callable[[str], Optional[dict[str, Any]]]] = None,
        ejecutor_proceso: Optional[Callable[[list[str]], Any]] = None,
        abridor_url: Optional[Callable[[str], Any]] = None,
        ejecutor_comando: Optional[Callable[[list[str], Optional[str]], tuple[int, str, str]]] = None,
        autorizador_so: Optional[Callable[[list[str], Optional[str]], tuple[bool, int, str, str]]] = None,
    ) -> None:
        self._resolvedor_proyecto = resolvedor_proyecto
        self._ejecutor_proceso = ejecutor_proceso or (lambda cmd: subprocess.Popen(cmd, shell=False))
        self._abridor_url = abridor_url or webbrowser.open
        self._ejecutor_comando = ejecutor_comando or self._ejecutar_comando_subproceso
        self._autorizador_so = autorizador_so or _autorizar_y_ejecutar_elevado_so
        self._solicitudes: dict[str, SolicitudAccionSO] = {}

    @staticmethod
    def _ejecutar_comando_subproceso(argv: list[str], cwd: Optional[str]) -> tuple[int, str, str]:
        proc = subprocess.run(
            argv,
            shell=False,
            capture_output=True,
            text=True,
            timeout=60,
            cwd=cwd,
        )
        return int(proc.returncode), (proc.stdout or "")[-4000:], (proc.stderr or "")[-4000:]

    def _resolver_cwd_proyecto(self, proyecto_id: Optional[str]) -> Optional[str]:
        if not proyecto_id or self._resolvedor_proyecto is None:
            return None
        proy = self._resolvedor_proyecto(proyecto_id)
        if not proy:
            return None
        ruta = Path(proy["ruta_directorio"] if isinstance(proy, dict) else proy.ruta_directorio).resolve()
        return str(ruta) if ruta.is_dir() else None

    def _validar_objetivo(
        self,
        accion: str,
        objetivo: str,
        proyecto_id: Optional[str],
        editor: str,
    ) -> str:
        acc = (accion or "").strip().lower()
        if acc not in ACCIONES_SO_PERMITIDAS:
            raise ValueError(
                f"Accion de SO no permitida: '{accion}'. Permitidas: {ACCIONES_SO_PERMITIDAS}"
            )
        obj = str(objetivo or "").strip()
        if not obj:
            raise ValueError("Se requiere 'objetivo' para la accion de SO.")

        if acc == "ejecutar_comando":
            parsear_y_validar_comando_so(obj)
            return obj

        if acc == "abrir_url":
            low = obj.lower()
            if not (low.startswith("http://127.0.0.1") or low.startswith("http://localhost") or low.startswith("https://")):
                raise ValueError("Solo se permiten URLs locales (127.0.0.1/localhost) o HTTPS.")
            return obj

        if acc == "abrir_en_editor":
            resolver_ejecutable_editor(editor)

        if not proyecto_id:
            raise ValueError("Las acciones sobre archivos o carpetas requieren 'proyecto_id' registrado.")
        if self._resolvedor_proyecto is None:
            raise ValueError("No hay resolvedor de proyectos configurado.")
        proy = self._resolvedor_proyecto(proyecto_id)
        if not proy:
            raise FileNotFoundError(f"Proyecto no encontrado: '{proyecto_id}'")

        raiz = Path(proy["ruta_directorio"] if isinstance(proy, dict) else proy.ruta_directorio).resolve()
        if acc == "abrir_carpeta" and obj in (".", "./", ""):
            return str(raiz)

        ruta_validada = validar_ruta_relativa_segura(raiz, obj)
        if not ruta_validada.exists():
            raise FileNotFoundError(f"La ruta solicitada no existe en el proyecto: '{obj}'")
        return str(ruta_validada)

    def solicitar_accion(
        self,
        accion: str,
        objetivo: str,
        motivo: str = "",
        proyecto_id: Optional[str] = None,
        editor: str = "vscode",
        elevado: bool = False,
    ) -> dict[str, Any]:
        """Valida seguridad y registra una solicitud pendiente de aprobacion humana (no ejecuta)."""
        objetivo_seguro = self._validar_objetivo(
            accion=accion,
            objetivo=objetivo,
            proyecto_id=proyecto_id,
            editor=editor,
        )
        acc = accion.strip().lower()
        requiere_elevacion = False
        if acc == "ejecutar_comando":
            argv = parsear_y_validar_comando_so(objetivo_seguro)
            requiere_elevacion = es_comando_elevado(argv, elevado_solicitado=bool(elevado))

        sid = f"so_{uuid.uuid4().hex[:10]}"
        sol = SolicitudAccionSO(
            solicitud_id=sid,
            accion=acc,
            objetivo=objetivo_seguro,
            motivo=str(motivo or "Solicitado por el modelo para verificacion del usuario.").strip(),
            proyecto_id=proyecto_id,
            editor=(editor or "vscode").strip().lower(),
            elevado=requiere_elevacion,
            autorizacion_so="pendiente_so" if requiere_elevacion else "no_requerida",
            estado="pendiente",
            fecha_solicitud_utc=datetime.now(timezone.utc).isoformat(),
        )
        self._solicitudes[sid] = sol
        return sol.a_dict()

    def listar_solicitudes(self, solo_pendientes: bool = False) -> list[dict[str, Any]]:
        items = list(self._solicitudes.values())
        if solo_pendientes:
            items = [s for s in items if s.estado == "pendiente"]
        return [s.a_dict() for s in reversed(items)]

    def resolver_solicitud(self, solicitud_id: str, aprobado: bool) -> dict[str, Any]:
        """Aprueba y ejecuta la accion validada (con autorizacion SO si es elevada), o la deniega."""
        sol = self._solicitudes.get(solicitud_id)
        if not sol:
            raise FileNotFoundError(f"Solicitud de SO no encontrada: '{solicitud_id}'")
        if sol.estado != "pendiente":
            raise ValueError(f"La solicitud '{solicitud_id}' ya fue resuelta ({sol.estado}).")

        ahora = datetime.now(timezone.utc).isoformat()
        if not aprobado:
            sol.estado = "denegada"
            sol.fecha_resolucion_utc = ahora
            sol.detalle_resultado = "Denegada explicitamente por el usuario."
            return sol.a_dict()

        try:
            if sol.accion == "abrir_url":
                self._abridor_url(sol.objetivo)
                sol.detalle_resultado = f"URL abierta en navegador: {sol.objetivo}"
            elif sol.accion == "abrir_carpeta":
                sistema = platform.system()
                if sistema == "Windows":
                    self._ejecutor_proceso(["explorer", sol.objetivo])
                elif sistema == "Darwin":
                    self._ejecutor_proceso(["open", sol.objetivo])
                else:
                    self._ejecutor_proceso(["xdg-open", sol.objetivo])
                sol.detalle_resultado = f"Carpeta abierta: {sol.objetivo}"
            elif sol.accion == "abrir_en_editor":
                bin_ed = resolver_ejecutable_editor(sol.editor)
                if not bin_ed:
                    raise FileNotFoundError(
                        f"No se encontro el ejecutable del editor '{sol.editor}' en el sistema."
                    )
                self._ejecutor_proceso([bin_ed, sol.objetivo])
                sol.detalle_resultado = f"Abierto en {sol.editor}: {sol.objetivo}"
            elif sol.accion == "ejecutar_comando":
                argv = parsear_y_validar_comando_so(sol.objetivo)
                cwd = self._resolver_cwd_proyecto(sol.proyecto_id)
                if sol.elevado:
                    autorizado_so, rc, out, err = self._autorizador_so(argv, cwd)
                    sol.codigo_salida = rc
                    sol.stdout = out[-4000:]
                    sol.stderr = err[-4000:]
                    if not autorizado_so:
                        sol.autorizacion_so = "denegada_por_so"
                        sol.estado = "denegada"
                        sol.fecha_resolucion_utc = ahora
                        sol.detalle_resultado = err or "El sistema operativo no autorizo la elevacion."
                        return sol.a_dict()
                    sol.autorizacion_so = "autorizada_por_so"
                    sol.detalle_resultado = f"Comando elevado autorizado por usuario y SO (exit={rc})."
                else:
                    rc, out, err = self._ejecutor_comando(argv, cwd)
                    sol.codigo_salida = rc
                    sol.stdout = out[-4000:]
                    sol.stderr = err[-4000:]
                    sol.detalle_resultado = f"Comando ejecutado (exit={rc})."

            sol.estado = "ejecutada"
            sol.fecha_resolucion_utc = ahora
        except Exception as exc:
            sol.estado = "error"
            sol.fecha_resolucion_utc = ahora
            sol.detalle_resultado = str(exc)
            raise
        return sol.a_dict()


# ---------------------------------------------------------------------------
# Politica SysAdmin y Automatizacion de Escritorio bajo Doble Puerta (ADR-066)
# ---------------------------------------------------------------------------

SUBCOMANDOS_SYSADMIN_SOLO_LECTURA: frozenset[str] = frozenset({
    "systeminfo",
    "hostname",
    "uptime",
    "df",
    "free",
    "ipconfig",
    "ifconfig",
    "lsblk",
})


def seleccionar_estrategia_automatizacion_escritorio(
    objetivo: str,
    soporta_archivo_directo: bool = True,
    cli_disponible: bool = False,
) -> dict[str, Any]:
    """Aplica la jerarquia API/archivo directo > CLI auditada > UI Automation (ADR-066)."""
    if soporta_archivo_directo:
        return {
            "estrategia": "archivo_directo",
            "requiere_doble_puerta_so": False,
            "objetivo": (objetivo or "").strip(),
        }
    if cli_disponible:
        return {
            "estrategia": "cli_auditada",
            "requiere_doble_puerta_so": True,
            "objetivo": (objetivo or "").strip(),
        }
    return {
        "estrategia": "ui_automation",
        "requiere_doble_puerta_so": True,
        "confirmacion_explicita": True,
        "objetivo": (objetivo or "").strip(),
    }


class ControladorEscritorioSeguro:
    """Ejecutor de acciones GUI (foco, teclado, raton) bajo Lineas Rojas y aprobacion humana."""

    def __init__(self, backend: Optional[Any] = None, lineas_rojas: Optional[Any] = None) -> None:
        self._backend = backend
        self.lineas_rojas = lineas_rojas

    def _obtener_backend(self) -> Any:
        if self._backend is not None:
            return self._backend
        try:
            import pyautogui  # type: ignore

            return pyautogui
        except ImportError as exc:
            raise RuntimeError(
                "Automatizacion GUI requiere backend inyectado o 'pyautogui' (pip install pyautogui)."
            ) from exc

    def ejecutar_accion_gui(
        self,
        accion: str,
        parametros: Optional[dict[str, Any]] = None,
        aprobacion_humana: bool = False,
    ) -> dict[str, Any]:
        op = f"desktop.{str(accion or '').strip().lower()}"
        params = dict(parametros or {})
        if self.lineas_rojas is not None:
            chk = self.lineas_rojas.verificar_accion(
                operacion=op,
                parametros=params,
                aprobacion_humana=aprobacion_humana,
            )
            if not chk.get("permitida", True):
                return {"ok": False, "estado": "bloqueada_linea_roja", "motivo": chk.get("motivo")}
        if not aprobacion_humana:
            return {
                "ok": False,
                "estado": "pendiente_aprobacion",
                "motivo": f"La accion GUI '{op}' requiere aprobacion humana explicita.",
            }

        be = self._obtener_backend()
        if accion == "type_text":
            texto = str(params.get("texto") or "")
            be.write(texto)
            return {"ok": True, "accion": accion, "longitud": len(texto)}
        if accion == "press_key":
            tecla = str(params.get("tecla") or "enter")
            be.press(tecla)
            return {"ok": True, "accion": accion, "tecla": tecla}
        if accion == "click":
            x = int(params.get("x", 0))
            y = int(params.get("y", 0))
            be.click(x, y)
            return {"ok": True, "accion": accion, "x": x, "y": y}
        if accion == "focus_window":
            titulo = str(params.get("titulo") or "")
            if hasattr(be, "getWindowsWithTitle"):
                wins = be.getWindowsWithTitle(titulo)
                if wins:
                    wins[0].activate()
                    return {"ok": True, "accion": accion, "titulo": titulo}
            return {"ok": False, "estado": "ventana_no_encontrada", "titulo": titulo}

        raise ValueError(f"Accion de escritorio no soportada: '{accion}'.")
