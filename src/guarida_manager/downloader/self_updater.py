# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Actualizador incremental de GuarIdA para Windows y Linux (solo cambios nuevos desde GitHub)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager import DIRECTORIO_BINARIOS, DIRECTORIO_RAIZ_GUARIDA, _resolver_raiz_proyecto
from guarida_manager.comun.archivos import escribir_json_atomico, leer_json_archivo
from guarida_manager.comun.red_http import obtener_json_http, validar_url_https_permitida
from guarida_manager.comun.serializacion import ahora_utc_iso


class GestorActualizacionGuarida:
    """Comprueba y aplica actualizaciones incrementales de GuarIdA desde GitHub."""

    REPO_GITHUB_POR_DEFECTO = "Ydalgo/GuarIdA"
    RAMA_POR_DEFECTO = "main"
    ARCHIVO_ESTADO = "guarida_version.json"
    AUTO_UPDATE_TTL_S_DEFECTO = 86400
    CARPETAS_PROTEGIDAS = frozenset({
        ".git",
        "datos",
        "runtime",
        "binarios",
        "compilaciones",
        "dist",
        "build",
        ".venv",
        "__pycache__",
    })
    HOSTS_PERMITIDOS = frozenset({
        "api.github.com",
        "github.com",
        "raw.githubusercontent.com",
    })
    PREFIJOS_SOLO_DOCS = (
        "docs/",
        ".github/",
        "tests/",
    )
    ARCHIVOS_SOLO_DOCS = frozenset({
        "README.md",
        "LICENSE",
        ".gitignore",
        "CHANGELOG.md",
        "AGENTS.md",
    })
    PREFIJO_SOLO_INTERFAZ = "src/guarida_manager/web/static/"

    @classmethod
    def clasificar_tipo_reinicio(cls, archivos: list[str]) -> str:
        """Determina si una actualizacion requiere reinicio 'ninguno', 'interfaz' o 'completo'."""
        if not archivos:
            return "ninguno"
        hay_interfaz = False
        for rel in archivos:
            norm = str(rel or "").replace("\\", "/").strip().lstrip("./")
            if not norm:
                continue
            nombre = norm.rsplit("/", 1)[-1]
            if (
                norm in cls.ARCHIVOS_SOLO_DOCS
                or nombre.lower().endswith(".md")
                or any(norm.startswith(p) for p in cls.PREFIJOS_SOLO_DOCS)
            ):
                continue
            if norm.startswith(cls.PREFIJO_SOLO_INTERFAZ):
                hay_interfaz = True
                continue
            return "completo"
        return "interfaz" if hay_interfaz else "ninguno"

    @classmethod
    def ruta_estado_version(cls, dir_datos: Optional[Path] = None) -> Path:
        base = Path(dir_datos) if dir_datos is not None else DIRECTORIO_RAIZ_GUARIDA
        return base / cls.ARCHIVO_ESTADO

    @classmethod
    def _leer_estado_version(cls, dir_datos: Optional[Path] = None) -> dict[str, Any]:
        datos = leer_json_archivo(cls.ruta_estado_version(dir_datos), defecto={})
        return datos if isinstance(datos, dict) else {}

    @classmethod
    def _guardar_estado_version(cls, estado: dict[str, Any], dir_datos: Optional[Path] = None) -> None:
        escribir_json_atomico(cls.ruta_estado_version(dir_datos), estado, indent=2)

    @classmethod
    def comprobar_actualizacion_con_ttl(
        cls,
        raiz_proyecto: Optional[Path] = None,
        dir_datos: Optional[Path] = None,
        repo: Optional[str] = None,
        rama: Optional[str] = None,
        timeout_s: float = 8.0,
        fetch_json: Optional[Callable[[str, float], dict[str, Any]]] = None,
        git_runner: Optional[Callable[[str, list[str], Path, float], subprocess.CompletedProcess[str]]] = None,
        ahora_utc: Optional[datetime] = None,
    ) -> dict[str, Any]:
        """Comprueba actualizaciones respetando opt-out y TTL de 24 h (sella antes de salir a red)."""
        if os.environ.get("GUARIDA_NO_AUTO_UPDATE", "").strip() == "1":
            return {
                "componente": "guarida",
                "estado": "desactivado",
                "comprobado": False,
                "hay_actualizacion": False,
            }

        ttl_raw = os.environ.get("GUARIDA_AUTO_UPDATE_TTL_S", "").strip()
        try:
            ttl_s = max(0, int(ttl_raw)) if ttl_raw else cls.AUTO_UPDATE_TTL_S_DEFECTO
        except ValueError:
            ttl_s = cls.AUTO_UPDATE_TTL_S_DEFECTO

        ahora = ahora_utc if ahora_utc is not None else datetime.now(timezone.utc)
        if ahora.tzinfo is None:
            ahora = ahora.replace(tzinfo=timezone.utc)

        estado = cls._leer_estado_version(dir_datos)
        ultimo_str = str(estado.get("ultimo_auto_update") or "").strip()
        if ultimo_str and ttl_s > 0:
            try:
                ultimo_dt = datetime.fromisoformat(ultimo_str.replace("Z", "+00:00"))
                if ultimo_dt.tzinfo is None:
                    ultimo_dt = ultimo_dt.replace(tzinfo=timezone.utc)
                transcurrido_s = (ahora - ultimo_dt).total_seconds()
                if 0 <= transcurrido_s < ttl_s:
                    return {
                        "componente": "guarida",
                        "estado": "omitido_ttl",
                        "comprobado": False,
                        "hay_actualizacion": False,
                        "ultimo_auto_update": ultimo_str,
                        "ttl_restante_s": int(ttl_s - transcurrido_s),
                    }
            except ValueError:
                pass

        # Sellar timestamp ANTES de ir a la red para evitar bucles en offline/sandbox
        estado["ultimo_auto_update"] = ahora.isoformat()
        try:
            cls._guardar_estado_version(estado, dir_datos)
        except OSError:
            pass

        try:
            res = cls.comprobar_actualizacion(
                raiz_proyecto=raiz_proyecto,
                dir_datos=dir_datos,
                repo=repo,
                rama=rama,
                timeout_s=timeout_s,
                fetch_json=fetch_json,
                git_runner=git_runner,
            )
            res.setdefault("estado", "ok")
            res["ultimo_auto_update"] = estado["ultimo_auto_update"]
            return res
        except Exception as exc:
            return {
                "componente": "guarida",
                "estado": "error_silencioso",
                "comprobado": False,
                "hay_actualizacion": False,
                "ultimo_auto_update": estado["ultimo_auto_update"],
                "detalle": str(exc),
            }

    @classmethod
    def _buscar_git(cls) -> Optional[str]:
        """Localiza el ejecutable git en binarios portables o PATH (Windows/Linux)."""
        nombres = ["git.exe", "git"] if os.name == "nt" else ["git"]
        for carpeta in (DIRECTORIO_BINARIOS / "tools", DIRECTORIO_BINARIOS / "git" / "cmd", DIRECTORIO_BINARIOS / "git" / "bin"):
            for nombre in nombres:
                cand = carpeta / nombre
                if cand.is_file():
                    return str(cand)
        return shutil.which("git")

    @classmethod
    def _ejecutar_git(cls, git_bin: str, args: list[str], cwd: Path, timeout_s: float = 25.0) -> subprocess.CompletedProcess[str]:
        from guarida_manager.comun.procesos import ejecutar_comando_seguro

        return ejecutar_comando_seguro([git_bin, *args], cwd=cwd, timeout_s=timeout_s)

    @classmethod
    def _extraer_repo_desde_remote(cls, url_remote: str) -> Optional[str]:
        txt = (url_remote or "").strip()
        m = re.search(r"github\.com[:/]([a-zA-Z0-9_.\-]+/[a-zA-Z0-9_.\-]+?)(?:\.git)?$", txt)
        return m.group(1) if m else None

    @classmethod
    def _validar_ruta_relativa_segura(cls, rel_path: str, raiz: Path) -> Path:
        """Valida que la ruta relativa sea segura, sin path traversal ni carpetas protegidas."""
        rel_norm = str(rel_path or "").replace("\\", "/").strip()
        if not rel_norm or rel_norm.startswith("/") or ".." in rel_norm.split("/"):
            raise ValueError(f"Ruta de actualizacion invalida o insegura: '{rel_path}'")
        partes = [p for p in rel_norm.split("/") if p]
        protegidas_low = {p.lower() for p in cls.CARPETAS_PROTEGIDAS}
        if not partes or partes[0].lower() in protegidas_low:
            raise ValueError(f"Ruta protegida no modificable por el actualizador: '{rel_path}'")
        destino = (raiz / Path(*partes)).resolve()
        raiz_res = raiz.resolve()
        if destino != raiz_res and raiz_res not in destino.parents:
            raise ValueError(f"Ruta fuera de la raiz del proyecto: '{rel_path}'")
        return destino

    @staticmethod
    def _calcular_git_blob_sha1(ruta: Path) -> str:
        """Calcula el SHA-1 de objeto blob Git compatible con GitHub Trees API."""
        contenido = ruta.read_bytes()
        cabecera = f"blob {len(contenido)}\0".encode("utf-8")
        return hashlib.sha1(cabecera + contenido).hexdigest()

    @classmethod
    def _validar_url_github(cls, url: str) -> str:
        return validar_url_https_permitida(url, cls.HOSTS_PERMITIDOS)

    @classmethod
    def _leer_json_default(cls, url: str, timeout_s: float) -> dict[str, Any]:
        return obtener_json_http(
            url,
            timeout_s=timeout_s,
            headers={
                "User-Agent": "GuarIdA-SelfUpdater/1.0",
                "Accept": "application/vnd.github+json",
            },
            hosts_permitidos=cls.HOSTS_PERMITIDOS,
        )

    @classmethod
    def _descargar_bytes_default(cls, url: str, timeout_s: float) -> bytes:
        cls._validar_url_github(url)
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "GuarIdA-SelfUpdater/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return resp.read()

    @classmethod
    def comprobar_actualizacion(
        cls,
        raiz_proyecto: Optional[Path] = None,
        dir_datos: Optional[Path] = None,
        repo: Optional[str] = None,
        rama: Optional[str] = None,
        timeout_s: float = 8.0,
        fetch_json: Optional[Callable[[str, float], dict[str, Any]]] = None,
        git_runner: Optional[Callable[[str, list[str], Path, float], subprocess.CompletedProcess[str]]] = None,
    ) -> dict[str, Any]:
        """Comprueba si existen cambios nuevos en GitHub sin descargar archivos completos innecesarios."""
        raiz = Path(raiz_proyecto) if raiz_proyecto is not None else _resolver_raiz_proyecto()
        repo_objetivo = str(repo or cls.REPO_GITHUB_POR_DEFECTO).strip()
        rama_objetivo = str(rama or cls.RAMA_POR_DEFECTO).strip()
        git_bin = cls._buscar_git() if git_runner is None else "git"
        ejecutar_git = git_runner or cls._ejecutar_git

        if (raiz / ".git").exists() and git_bin:
            try:
                res_rem = ejecutar_git(git_bin, ["remote", "get-url", "origin"], raiz, timeout_s)
                if res_rem.returncode == 0:
                    repo_detectado = cls._extraer_repo_desde_remote(res_rem.stdout)
                    if repo_detectado:
                        repo_objetivo = repo_detectado
                if rama is None:
                    res_br = ejecutar_git(git_bin, ["rev-parse", "--abbrev-ref", "HEAD"], raiz, timeout_s)
                    br = res_br.stdout.strip()
                    if res_br.returncode == 0 and br and br != "HEAD":
                        rama_objetivo = br

                res_head = ejecutar_git(git_bin, ["rev-parse", "HEAD"], raiz, timeout_s)
                if res_head.returncode != 0:
                    raise RuntimeError(res_head.stderr.strip() or "No se pudo leer HEAD local")
                sha_local = res_head.stdout.strip()

                res_fetch = ejecutar_git(git_bin, ["fetch", "--no-tags", "origin", rama_objetivo], raiz, max(timeout_s, 15.0))
                if res_fetch.returncode != 0:
                    raise RuntimeError(res_fetch.stderr.strip() or "Error en git fetch origin")

                ref_remota = f"origin/{rama_objetivo}"
                res_rem_sha = ejecutar_git(git_bin, ["rev-parse", ref_remota], raiz, timeout_s)
                if res_rem_sha.returncode != 0:
                    raise RuntimeError(res_rem_sha.stderr.strip() or f"No existe {ref_remota}")
                sha_remoto = res_rem_sha.stdout.strip()

                res_count = ejecutar_git(git_bin, ["rev-list", "--count", f"HEAD..{ref_remota}"], raiz, timeout_s)
                commits_nuevos = int(res_count.stdout.strip() or "0") if res_count.returncode == 0 else (1 if sha_local != sha_remoto else 0)

                archivos_cambiados: list[str] = []
                if commits_nuevos > 0:
                    res_diff = ejecutar_git(git_bin, ["diff", "--name-only", f"HEAD..{ref_remota}"], raiz, timeout_s)
                    if res_diff.returncode == 0:
                        archivos_cambiados = [l.strip() for l in res_diff.stdout.splitlines() if l.strip()]

                tipo_reinicio = cls.clasificar_tipo_reinicio(archivos_cambiados)
                return {
                    "componente": "guarida",
                    "comprobado": True,
                    "modo": "git",
                    "repo": repo_objetivo,
                    "rama": rama_objetivo,
                    "version_actual": sha_local[:7],
                    "version_remota": sha_remoto[:7],
                    "sha_local": sha_local,
                    "sha_remoto": sha_remoto,
                    "commits_nuevos": commits_nuevos,
                    "archivos_cambiados": archivos_cambiados,
                    "hay_actualizacion": commits_nuevos > 0,
                    "tipo_reinicio": tipo_reinicio,
                    "requiere_reinicio": commits_nuevos > 0 and tipo_reinicio != "ninguno",
                    "url_release": f"https://github.com/{repo_objetivo}/commits/{rama_objetivo}",
                }
            except Exception as exc:
                return {
                    "componente": "guarida",
                    "comprobado": False,
                    "modo": "git",
                    "repo": repo_objetivo,
                    "rama": rama_objetivo,
                    "hay_actualizacion": False,
                    "error": str(exc),
                }

        # Modo incremental sin .git (instalación portable en Windows o Linux)
        lector = fetch_json or cls._leer_json_default
        estado = cls._leer_estado_version(dir_datos)
        sha_local = str(estado.get("commit_sha") or "").strip()
        try:
            commit_info = lector(
                f"https://api.github.com/repos/{repo_objetivo}/commits/{rama_objetivo}",
                timeout_s,
            )
            sha_remoto = str(commit_info.get("sha") or "").strip()
            if not sha_remoto:
                raise RuntimeError("GitHub no devolvio el SHA del ultimo commit")

            archivos_cambiados = []
            commits_nuevos = 0
            if sha_local and sha_local != sha_remoto:
                comp = lector(
                    f"https://api.github.com/repos/{repo_objetivo}/compare/{sha_local}...{sha_remoto}",
                    timeout_s,
                )
                commits_nuevos = int(comp.get("ahead_by") or len(comp.get("commits") or []) or 1)
                for f in comp.get("files") or []:
                    fname = str(f.get("filename") or "").strip()
                    if fname and not any(fname.startswith(f"{p}/") or fname == p for p in cls.CARPETAS_PROTEGIDAS):
                        archivos_cambiados.append(fname)
            elif not sha_local:
                arbol = lector(
                    f"https://api.github.com/repos/{repo_objetivo}/git/trees/{sha_remoto}?recursive=1",
                    timeout_s,
                )
                for nodo in arbol.get("tree") or []:
                    if nodo.get("type") != "blob":
                        continue
                    fname = str(nodo.get("path") or "").strip()
                    sha_blob_remoto = str(nodo.get("sha") or "").strip()
                    if not fname or any(fname.startswith(f"{p}/") or fname == p for p in cls.CARPETAS_PROTEGIDAS):
                        continue
                    try:
                        dest = cls._validar_ruta_relativa_segura(fname, raiz)
                    except ValueError:
                        continue
                    if not dest.is_file() or cls._calcular_git_blob_sha1(dest) != sha_blob_remoto:
                        archivos_cambiados.append(fname)
                commits_nuevos = 1 if archivos_cambiados else 0

            hay_act = bool((sha_local and sha_local != sha_remoto) or (not sha_local and archivos_cambiados))
            tipo_reinicio = cls.clasificar_tipo_reinicio(archivos_cambiados)
            return {
                "componente": "guarida",
                "comprobado": True,
                "modo": "github_delta",
                "repo": repo_objetivo,
                "rama": rama_objetivo,
                "version_actual": sha_local[:7] if sha_local else "portable",
                "version_remota": sha_remoto[:7],
                "sha_local": sha_local,
                "sha_remoto": sha_remoto,
                "commits_nuevos": commits_nuevos,
                "archivos_cambiados": archivos_cambiados,
                "hay_actualizacion": hay_act,
                "tipo_reinicio": tipo_reinicio,
                "requiere_reinicio": hay_act and tipo_reinicio != "ninguno",
                "url_release": f"https://github.com/{repo_objetivo}/commits/{rama_objetivo}",
            }
        except Exception as exc:
            return {
                "componente": "guarida",
                "comprobado": False,
                "modo": "github_delta",
                "repo": repo_objetivo,
                "rama": rama_objetivo,
                "hay_actualizacion": False,
                "error": str(exc),
            }

    @classmethod
    def aplicar_actualizacion(
        cls,
        raiz_proyecto: Optional[Path] = None,
        dir_datos: Optional[Path] = None,
        repo: Optional[str] = None,
        rama: Optional[str] = None,
        timeout_s: float = 20.0,
        fetch_json: Optional[Callable[[str, float], dict[str, Any]]] = None,
        fetch_bytes: Optional[Callable[[str, float], bytes]] = None,
        git_runner: Optional[Callable[[str, list[str], Path, float], subprocess.CompletedProcess[str]]] = None,
    ) -> dict[str, Any]:
        """Aplica la actualizacion incremental de GuarIdA descargando solo lo nuevo."""
        raiz = Path(raiz_proyecto) if raiz_proyecto is not None else _resolver_raiz_proyecto()
        comp = cls.comprobar_actualizacion(
            raiz_proyecto=raiz,
            dir_datos=dir_datos,
            repo=repo,
            rama=rama,
            timeout_s=timeout_s,
            fetch_json=fetch_json,
            git_runner=git_runner,
        )
        if not comp.get("comprobado"):
            raise RuntimeError(f"No se pudo comprobar actualizaciones de GuarIdA: {comp.get('error') or 'error de red'}")

        if not comp.get("hay_actualizacion"):
            if comp.get("modo") == "github_delta" and comp.get("sha_remoto") and not comp.get("sha_local"):
                cls._guardar_estado_version(
                    {
                        "commit_sha": comp["sha_remoto"],
                        "rama": comp["rama"],
                        "repo": comp["repo"],
                        "actualizado_en": ahora_utc_iso(),
                    },
                    dir_datos=dir_datos,
                )
            return {
                "actualizado": False,
                "modo": comp.get("modo"),
                "version_anterior": comp.get("version_actual"),
                "version_nueva": comp.get("version_remota"),
                "archivos_actualizados": [],
                "archivos_eliminados": [],
                "tipo_reinicio": "ninguno",
                "requiere_reinicio": False,
                "mensaje": "GuarIdA ya esta en la ultima version de GitHub.",
            }

        if comp.get("modo") == "git":
            git_bin = cls._buscar_git() if git_runner is None else "git"
            if not git_bin:
                raise RuntimeError("No se encontro el ejecutable git para aplicar la actualizacion.")
            ejecutar_git = git_runner or cls._ejecutar_git
            res_dirty = ejecutar_git(git_bin, ["status", "--porcelain", "--untracked-files=no"], raiz, timeout_s)
            if res_dirty.returncode == 0 and res_dirty.stdout.strip():
                raise RuntimeError(
                    "Hay cambios locales sin confirmar en archivos rastreados. "
                    "Guarda o descarta esos cambios antes de actualizar GuarIdA automaticamente."
                )
            rama_obj = str(comp.get("rama") or cls.RAMA_POR_DEFECTO)
            res_merge = ejecutar_git(git_bin, ["merge", "--ff-only", f"origin/{rama_obj}"], raiz, max(timeout_s, 30.0))
            if res_merge.returncode != 0:
                raise RuntimeError(res_merge.stderr.strip() or "No se pudo aplicar git merge --ff-only")
            archivos_git = comp.get("archivos_cambiados") or []
            tipo_reinicio = cls.clasificar_tipo_reinicio(archivos_git)
            return {
                "actualizado": True,
                "modo": "git",
                "version_anterior": comp.get("version_actual"),
                "version_nueva": comp.get("version_remota"),
                "archivos_actualizados": archivos_git,
                "archivos_eliminados": [],
                "tipo_reinicio": tipo_reinicio,
                "requiere_reinicio": tipo_reinicio != "ninguno",
                "mensaje": f"GuarIdA actualizado a {comp.get('version_remota')} ({len(archivos_git)} archivo(s) nuevos/modificados).",
            }

        # Modo github_delta: descarga atómica únicamente de los archivos modificados/añadidos
        lector_json = fetch_json or cls._leer_json_default
        lector_bytes = fetch_bytes or cls._descargar_bytes_default
        repo_obj = str(comp["repo"])
        sha_remoto = str(comp["sha_remoto"])
        sha_local = str(comp.get("sha_local") or "")

        a_descargar: list[tuple[str, Optional[str]]] = []
        a_eliminar: list[str] = []
        protegidas_low = {p.lower() for p in cls.CARPETAS_PROTEGIDAS}

        if sha_local:
            datos_comp = lector_json(
                f"https://api.github.com/repos/{repo_obj}/compare/{sha_local}...{sha_remoto}",
                timeout_s,
            )
            for f in datos_comp.get("files") or []:
                estado_f = str(f.get("status") or "").lower()
                fname = str(f.get("filename") or "").strip()
                prev_name = str(f.get("previous_filename") or "").strip()
                sha_blob = str(f.get("sha") or "").strip().lower() or None
                primer_seg = fname.replace("\\", "/").split("/", 1)[0].lower() if fname else ""
                if not fname or primer_seg in protegidas_low:
                    continue
                if estado_f == "removed":
                    a_eliminar.append(fname)
                else:
                    if estado_f == "renamed" and prev_name:
                        a_eliminar.append(prev_name)
                    a_descargar.append((fname, sha_blob))
        else:
            a_descargar = [(rel, None) for rel in (comp.get("archivos_cambiados") or [])]

        actualizados: list[str] = []
        eliminados: list[str] = []
        respaldos: list[tuple[Path, Optional[bytes]]] = []

        try:
            for rel, sha_esperado in a_descargar:
                dest = cls._validar_ruta_relativa_segura(rel, raiz)
                url_raw = f"https://raw.githubusercontent.com/{repo_obj}/{sha_remoto}/{urllib.parse.quote(rel, safe='/')}"
                contenido = lector_bytes(url_raw, timeout_s)
                if sha_esperado and re.fullmatch(r"[0-9a-f]{40}", sha_esperado):
                    cab = f"blob {len(contenido)}\0".encode("utf-8")
                    sha_calc = hashlib.sha1(cab + contenido).hexdigest()
                    if sha_calc != sha_esperado:
                        raise RuntimeError(
                            f"Fallo de integridad Git blob SHA-1 en '{rel}': esperado {sha_esperado}, obtenido {sha_calc}"
                        )
                prev_bytes = dest.read_bytes() if dest.is_file() else None
                respaldos.append((dest, prev_bytes))
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(f".{dest.name}.guarida.tmp")
                tmp.write_bytes(contenido)
                os.replace(tmp, dest)
                if os.name != "nt" and dest.suffix in {".sh", ".py"}:
                    try:
                        os.chmod(dest, 0o755 if dest.suffix == ".sh" else 0o644)
                    except OSError:
                        pass
                actualizados.append(rel)

            for rel in a_eliminar:
                try:
                    dest_del = cls._validar_ruta_relativa_segura(rel, raiz)
                    if dest_del.is_file():
                        respaldos.append((dest_del, dest_del.read_bytes()))
                        dest_del.unlink()
                        eliminados.append(rel)
                except ValueError:
                    continue
        except Exception:
            for dest_bak, prev_bytes in reversed(respaldos):
                try:
                    if prev_bytes is None:
                        if dest_bak.is_file():
                            dest_bak.unlink()
                    else:
                        dest_bak.parent.mkdir(parents=True, exist_ok=True)
                        dest_bak.write_bytes(prev_bytes)
                except OSError:
                    pass
            raise

        cls._guardar_estado_version(
            {
                "commit_sha": sha_remoto,
                "rama": comp.get("rama"),
                "repo": repo_obj,
                "actualizado_en": ahora_utc_iso(),
            },
            dir_datos=dir_datos,
        )

        tipo_reinicio = cls.clasificar_tipo_reinicio(actualizados + eliminados)
        return {
            "actualizado": True,
            "modo": "github_delta",
            "version_anterior": comp.get("version_actual"),
            "version_nueva": comp.get("version_remota"),
            "archivos_actualizados": actualizados,
            "archivos_eliminados": eliminados,
            "tipo_reinicio": tipo_reinicio,
            "requiere_reinicio": tipo_reinicio != "ninguno",
            "mensaje": f"GuarIdA actualizado a {comp.get('version_remota')} ({len(actualizados)} archivo(s) descargados, {len(eliminados)} eliminado(s)).",
        }
