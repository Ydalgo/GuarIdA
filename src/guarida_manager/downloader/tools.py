# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from guarida_manager import (
    DIRECTORIO_BINARIOS_CPU,
    DIRECTORIO_BINARIOS_GPU,
    DIRECTORIO_HERRAMIENTAS,
)
from guarida_manager.cache import GestorCache
from guarida_manager.downloader.core import DescargadorSeguro
from guarida_manager.downloader.binaries import GestorBinariosLlama
from guarida_manager.downloader.manifest import MANIFIESTO_HERRAMIENTAS


@dataclass(frozen=True)
class DefinicionHerramienta:
    id: str
    nombre: str
    descripcion: str
    es_critica: bool
    comando_comprobacion: list[str]
    nombre_binario_final: str
    url_win_x64: Optional[str] = None
    url_linux_x64: Optional[str] = None
    sha256_win_x64: Optional[str] = None
    sha256_linux_x64: Optional[str] = None


@dataclass(frozen=True)
class EstadoHerramienta:
    id: str
    nombre: str
    instalada: bool
    es_critica: bool
    ruta: Optional[Path]
    version: Optional[str]
    descripcion: str


class GestorHerramientasBunker:
    """Gestiona, verifica y descarga las herramientas de sistema y binarios del búnker offline."""

    HERRAMIENTAS: dict[str, DefinicionHerramienta] = {
        "llama-server": DefinicionHerramienta(
            id="llama-server",
            nombre="llama-server (Motor de Inferencia)",
            descripcion="Servidor oficial de inferencia local de llama.cpp con aceleración Vulkan o CPU.",
            es_critica=True,
            comando_comprobacion=["--version"],
            nombre_binario_final="llama-server.exe" if platform.system() == "Windows" else "llama-server",
        ),
        "git": DefinicionHerramienta(
            id="git",
            nombre="Git (Control de Versiones y Worktrees)",
            descripcion="Control de versiones necesario para crear worktrees aislados donde el Coder aplica parches.",
            es_critica=True,
            comando_comprobacion=["--version"],
            nombre_binario_final="git.exe" if platform.system() == "Windows" else "git",
            url_win_x64=MANIFIESTO_HERRAMIENTAS["git"].url_win_x64,
            url_linux_x64=MANIFIESTO_HERRAMIENTAS["git"].url_linux_x64,
            sha256_win_x64=MANIFIESTO_HERRAMIENTAS["git"].sha256_win_x64,
        ),
        "ripgrep": DefinicionHerramienta(
            id="ripgrep",
            nombre="ripgrep (Búsqueda Ultrarrápida de Código)",
            descripcion="Motor de búsqueda en código a hipervelocidad offline para navegación y AST del agente.",
            es_critica=False,
            comando_comprobacion=["--version"],
            nombre_binario_final="rg.exe" if platform.system() == "Windows" else "rg",
            url_win_x64=MANIFIESTO_HERRAMIENTAS["ripgrep"].url_win_x64,
            url_linux_x64=MANIFIESTO_HERRAMIENTAS["ripgrep"].url_linux_x64,
            sha256_win_x64=MANIFIESTO_HERRAMIENTAS["ripgrep"].sha256_win_x64,
            sha256_linux_x64=MANIFIESTO_HERRAMIENTAS["ripgrep"].sha256_linux_x64,
        ),
        "ast-grep": DefinicionHerramienta(
            id="ast-grep",
            nombre="ast-grep (Búsqueda y Edición Estructural AST Multi-Lenguaje)",
            descripcion="Motor AST externo basado en Tree-sitter con salida JSON compacta para consultas estructurales de modelos.",
            es_critica=False,
            comando_comprobacion=["--version"],
            nombre_binario_final="ast-grep.exe" if platform.system() == "Windows" else "ast-grep",
            url_win_x64=MANIFIESTO_HERRAMIENTAS["ast-grep"].url_win_x64,
            url_linux_x64=MANIFIESTO_HERRAMIENTAS["ast-grep"].url_linux_x64,
            sha256_win_x64=MANIFIESTO_HERRAMIENTAS["ast-grep"].sha256_win_x64,
            sha256_linux_x64=MANIFIESTO_HERRAMIENTAS["ast-grep"].sha256_linux_x64,
        ),
        "github-token-manager": DefinicionHerramienta(
            id="github-token-manager",
            nombre="GitHub Token Manager (Autenticación Git/GH)",
            descripcion="Gestor seguro de sesiones OAuth y GitHub Apps para autenticar git y gh sin exponer tokens PAT.",
            es_critica=False,
            comando_comprobacion=["--help"],
            nombre_binario_final="lanzador.cmd" if platform.system() == "Windows" else "lanzador.sh",
            url_win_x64=MANIFIESTO_HERRAMIENTAS["github-token-manager"].url_win_x64,
            url_linux_x64=MANIFIESTO_HERRAMIENTAS["github-token-manager"].url_linux_x64,
            sha256_win_x64=MANIFIESTO_HERRAMIENTAS["github-token-manager"].sha256_win_x64,
            sha256_linux_x64=MANIFIESTO_HERRAMIENTAS["github-token-manager"].sha256_linux_x64,
        ),
        "cloudflared": DefinicionHerramienta(
            id="cloudflared",
            nombre="cloudflared (Túnel HTTPS Open Source)",
            descripcion="Cliente Apache-2.0 para exponer la interfaz web por HTTPS sin abrir puertos ni comprar dominio.",
            es_critica=False,
            comando_comprobacion=["--version"],
            nombre_binario_final="cloudflared.exe" if platform.system() == "Windows" else "cloudflared",
            url_win_x64=MANIFIESTO_HERRAMIENTAS["cloudflared"].url_win_x64,
            url_linux_x64=MANIFIESTO_HERRAMIENTAS["cloudflared"].url_linux_x64,
            sha256_win_x64=MANIFIESTO_HERRAMIENTAS["cloudflared"].sha256_win_x64,
            sha256_linux_x64=MANIFIESTO_HERRAMIENTAS["cloudflared"].sha256_linux_x64,
        ),
    }

    @classmethod
    def resolver_ruta_ejecutable(cls, herramienta_id: str) -> Optional[Path]:
        """Localiza el ejecutable de una herramienta en su carpeta aislada, en el búnker o en PATH."""
        herramienta = cls.HERRAMIENTAS.get(herramienta_id)
        if not herramienta:
            return None

        binario_nombre = herramienta.nombre_binario_final
        dir_herramienta = DIRECTORIO_HERRAMIENTAS / herramienta_id

        # 1. Comprobar rutas específicas por herramienta
        rutas_preferidas: list[Path] = []
        if herramienta_id == "git":
            rutas_preferidas.extend([
                dir_herramienta / "cmd" / binario_nombre,
                dir_herramienta / "bin" / binario_nombre,
                DIRECTORIO_HERRAMIENTAS / "cmd" / binario_nombre,
            ])
        elif herramienta_id == "ripgrep":
            rutas_preferidas.extend([
                dir_herramienta / binario_nombre,
                DIRECTORIO_HERRAMIENTAS / binario_nombre,
            ])
        elif herramienta_id == "ast-grep":
            alt_sg = "sg.exe" if platform.system() == "Windows" else "sg"
            rutas_preferidas.extend([
                dir_herramienta / binario_nombre,
                dir_herramienta / alt_sg,
                DIRECTORIO_HERRAMIENTAS / binario_nombre,
            ])
        elif herramienta_id == "github-token-manager":
            rutas_preferidas.extend([
                dir_herramienta / binario_nombre,
                dir_herramienta / "GitHub-Token-Manager-main" / binario_nombre,
                DIRECTORIO_HERRAMIENTAS / "github-token-manager" / binario_nombre,
            ])
        elif herramienta_id == "llama-server":
            rutas_preferidas.extend([
                DIRECTORIO_BINARIOS_GPU / binario_nombre,
                DIRECTORIO_BINARIOS_CPU / binario_nombre,
            ])

        for c in rutas_preferidas:
            try:
                if c.exists() and os.access(c, os.X_OK if platform.system() != "Windows" else os.F_OK):
                    return c
            except (OSError, PermissionError):
                continue

        try:
            if dir_herramienta.exists():
                candidatos_dir = sorted(
                    dir_herramienta.rglob(binario_nombre),
                    key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
                    reverse=True,
                )
                for c in candidatos_dir:
                    try:
                        if c.exists() and os.access(c, os.X_OK if platform.system() != "Windows" else os.F_OK):
                            return c
                    except (OSError, PermissionError):
                        continue
        except (OSError, PermissionError):
            pass

        # 2. Comprobar en el PATH global del sistema
        en_path = shutil.which(binario_nombre.replace(".exe", ""))
        if en_path:
            return Path(en_path)
        if herramienta_id == "ast-grep":
            en_path_sg = shutil.which("sg")
            if en_path_sg:
                return Path(en_path_sg)
        if herramienta_id == "github-token-manager":
            en_path_gtm = shutil.which("gtm")
            if en_path_gtm:
                return Path(en_path_gtm)

        return None

    @classmethod
    def verificar_estado_herramienta(cls, herramienta_id: str) -> EstadoHerramienta:
        herramienta = cls.HERRAMIENTAS[herramienta_id]
        ruta = cls.resolver_ruta_ejecutable(herramienta_id)

        if not ruta:
            return EstadoHerramienta(
                id=herramienta.id,
                nombre=herramienta.nombre,
                instalada=False,
                es_critica=herramienta.es_critica,
                ruta=None,
                version=None,
                descripcion=herramienta.descripcion,
            )

        # Intentar ejecutar comando de versión
        version_str = None
        try:
            from guarida_manager.engine.server import construir_entorno_binario_llama, ejecutar_binario_sin_popups
            from guarida_manager.logger import obtener_logger

            cmd = [str(ruta)] + herramienta.comando_comprobacion
            proceso = ejecutar_binario_sin_popups(
                cmd,
                timeout=5.0,
                env=construir_entorno_binario_llama(ruta) if herramienta.id == "llama-server" else None,
            )
            salida = (proceso.stdout or proceso.stderr).strip().splitlines()
            if salida:
                version_str = salida[0].strip()
        except Exception as exc:
            obtener_logger("binarios").warning("Fallo al verificar version de '%s': %s", herramienta.id, exc)
            version_str = "Instalada (sin respuesta de versión)"

        return EstadoHerramienta(
            id=herramienta.id,
            nombre=herramienta.nombre,
            instalada=True,
            es_critica=herramienta.es_critica,
            ruta=ruta,
            version=version_str,
            descripcion=herramienta.descripcion,
        )

    @classmethod
    def verificar_todas_herramientas(cls) -> list[EstadoHerramienta]:
        return [cls.verificar_estado_herramienta(hid) for hid in cls.HERRAMIENTAS]

    @classmethod
    def _resolver_sha256_remoto_github(
        cls,
        herramienta_id: str,
        nombre_archivo: str,
        timeout_s: float = 4.0,
        fetch_json: Optional[Callable[[str, float], dict]] = None,
        url_descarga: Optional[str] = None,
    ) -> Optional[str]:
        """Intenta resolver el SHA-256 oficial (campo `digest`) desde GitHub Releases API."""
        import json
        import re
        import urllib.request

        repo = cls.REPOS_GITHUB_HERRAMIENTAS.get(herramienta_id)
        if not repo:
            return None
        tag_release: Optional[str] = None
        if url_descarga:
            m_tag = re.search(r"/releases/download/([^/]+)/", url_descarga)
            if m_tag:
                tag_release = m_tag.group(1)
        if tag_release:
            url_api = f"https://api.github.com/repos/{repo}/releases/tags/{tag_release}"
        else:
            url_api = f"https://api.github.com/repos/{repo}/releases/latest"
        try:
            if fetch_json is not None:
                datos = fetch_json(url_api, timeout_s)
            else:
                req = urllib.request.Request(
                    url_api,
                    headers={
                        "User-Agent": "GuarIdA-Tools-Installer/1.0",
                        "Accept": "application/vnd.github+json",
                    },
                )
                with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                    datos = json.loads(resp.read().decode("utf-8"))
            for asset in datos.get("assets") or []:
                if str(asset.get("name") or "").strip() == nombre_archivo:
                    digest = str(asset.get("digest") or "").strip()
                    if digest.startswith("sha256:"):
                        return digest.split("sha256:", 1)[1].strip()
        except Exception:
            return None
        return None

    @classmethod
    def _resolver_ultima_url_github(
        cls,
        herramienta_id: str,
        sistema: str,
        url_fallback: str,
        timeout_s: float = 8.0,
    ) -> tuple[str, Optional[str]]:
        """Resuelve la URL y SHA-256 (si viene en digest) de la ultima release en GitHub."""
        repo = cls.REPOS_GITHUB_HERRAMIENTAS.get(herramienta_id)
        if not repo:
            return url_fallback, None
        import json
        import urllib.request

        try:
            req = urllib.request.Request(
                f"https://api.github.com/repos/{repo}/releases/latest",
                headers={"User-Agent": "GuarIdA-Tools-Installer/1.0", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                datos = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return url_fallback, None

        assets = datos.get("assets") or []
        es_win = sistema == "Windows"
        patrones = {
            "git": ("mingit-", "64-bit.zip") if es_win else (),
            "ripgrep": ("x86_64-pc-windows-msvc.zip",) if es_win else ("x86_64-unknown-linux-musl.tar.gz",),
            "ast-grep": ("x86_64-pc-windows-msvc.zip",) if es_win else ("x86_64-unknown-linux-gnu.zip",),
            "cloudflared": ("cloudflared-windows-amd64.exe",) if es_win else ("cloudflared-linux-amd64",),
            "github-token-manager": (".zip",) if es_win else (".tar.gz",),
        }.get(herramienta_id, ())

        for asset in assets:
            nombre = str(asset.get("name") or "").lower()
            if not nombre or nombre.endswith((".sha256", ".sha256sum", ".sig", ".asc")):
                continue
            if patrones and all(p in nombre for p in patrones):
                dl_url = str(asset.get("browser_download_url") or "")
                digest = str(asset.get("digest") or "")
                sha = digest.split("sha256:")[-1].strip().lower() if digest.startswith("sha256:") else None
                if dl_url:
                    return dl_url, sha
        return url_fallback, None

    @classmethod
    def descargar_y_desplegar(
        cls,
        herramienta_id: str,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
        gestor_cache: Optional[GestorCache] = None,
        sha256_esperado: Optional[str] = None,
        permitir_inseguro: bool = False,
        forzar: bool = False,
    ) -> Path:
        """Descarga e integra una herramienta portable en el búnker con inyección de caché."""
        def log(msg: str, pct: float = 0.0) -> None:
            if callback_progreso:
                callback_progreso(msg, pct)
            else:
                print(f"[{pct:.1f}%] {msg}")

        herramienta = cls.HERRAMIENTAS.get(herramienta_id)
        if not herramienta:
            raise ValueError(f"Herramienta desconocida: {herramienta_id}")

        ruta_existente = cls.resolver_ruta_ejecutable(herramienta_id)
        if ruta_existente and not forzar:
            log(f"Herramienta {herramienta.nombre} ya disponible en: {ruta_existente}", 100.0)
            return ruta_existente

        # Caso especial para llama-server
        if herramienta_id == "llama-server":
            perfil = GestorBinariosLlama.resolver_perfil_sistema()
            return GestorBinariosLlama.descargar_y_desplegar(
                perfil=perfil,
                callback_progreso=callback_progreso,
                gestor_cache=gestor_cache,
            )

        sistema = platform.system()
        url = herramienta.url_win_x64 if sistema == "Windows" else herramienta.url_linux_x64
        sha_github_digest: Optional[str] = None
        if (forzar or not url) and herramienta_id in cls.REPOS_GITHUB_HERRAMIENTAS:
            url_resuelta, sha_github_digest = cls._resolver_ultima_url_github(herramienta_id, sistema, url or "")
            if url_resuelta:
                url = url_resuelta

        if not url:
            raise NotImplementedError(
                f"No hay paquete de descarga automática directa para {herramienta.nombre} en {sistema}. "
                "Por favor, instala la herramienta mediante el gestor de paquetes de tu distribución."
            )

        if "/refs/heads/" in url:
            raise ValueError(
                f"Descarga insegura rechazada para '{herramienta_id}': no se permiten ramas mutables (/refs/heads/). "
                "Usa una release etiquetada con hash SHA-256 verificado."
            )

        if "/refs/heads/" in url:
            raise ValueError(
                f"Descarga insegura rechazada para '{herramienta_id}': no se permiten ramas mutables (/refs/heads/). "
                "Usa una release etiquetada con hash SHA-256 verificado."
            )

        dir_herramienta = DIRECTORIO_HERRAMIENTAS / herramienta_id
        dir_herramienta.mkdir(parents=True, exist_ok=True)
        log(f"Iniciando descarga de {herramienta.nombre}...", 0.0)

        nombre_archivo_temp = Path(url).name or f"{herramienta_id}.zip"
        ruta_temporal = dir_herramienta / nombre_archivo_temp
        sha_efectivo = sha256_esperado or sha_github_digest or (
            herramienta.sha256_win_x64 if sistema == "Windows" else herramienta.sha256_linux_x64
        )
        if not sha_efectivo and "/releases/" in url:
            sha_efectivo = cls._resolver_sha256_remoto_github(
                herramienta_id,
                nombre_archivo_temp,
                url_descarga=url,
            )
        if not sha_efectivo and gestor_cache is not None and not forzar:
            try:
                verif_bd = gestor_cache.obtener_verificacion_catalogo("herramienta", herramienta_id)
                if verif_bd and verif_bd.get("sha256_verificado"):
                    sha_efectivo = str(verif_bd["sha256_verificado"])
            except Exception as _exc_ign:
                _log_exc.debug("Excepcion controlada en downloader/tools.py: %s", _exc_ign)

        try:
            DescargadorSeguro.descargar_archivo(
                url=url,
                ruta_destino=ruta_temporal,
                sha256_esperado=sha_efectivo,
                permitir_inseguro=permitir_inseguro,
                callback_progreso=callback_progreso,
                user_agent="GuarIdA-Tools-Installer/1.0",
            )

            es_archivo_comprimido = any(
                str(ruta_temporal).lower().endswith(ext)
                for ext in (".zip", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")
            )
            if es_archivo_comprimido:
                log(f"Descomprimiendo {herramienta.nombre} de forma segura en {dir_herramienta}...", 90.0)
                DescargadorSeguro.extraer_archivo_seguro(ruta_temporal, dir_herramienta)
            else:
                ruta_destino_bin = dir_herramienta / herramienta.nombre_binario_final
                log(f"Instalando binario {herramienta.nombre_binario_final} en {dir_herramienta}...", 90.0)
                shutil.move(str(ruta_temporal), str(ruta_destino_bin))

            ruta_resuelta = cls.resolver_ruta_ejecutable(herramienta_id)

            if not ruta_resuelta:
                raise FileNotFoundError(f"No se encontró el binario {herramienta.nombre_binario_final} tras la extracción en {dir_herramienta}.")

            if sistema != "Windows":
                os.chmod(ruta_resuelta, 0o755)

            # Registrar en la caché con inyección de dependencias
            cache = gestor_cache or GestorCache()
            cache.registrar_modulo_instalado(f"tool-{herramienta_id}")
            log(f"Herramienta {herramienta.nombre} instalada con éxito en: {ruta_resuelta}", 100.0)
            return ruta_resuelta

        finally:
            if ruta_temporal.exists():
                try:
                    ruta_temporal.unlink()
                except OSError:
                    pass

    REPOS_GITHUB_HERRAMIENTAS: dict[str, str] = {
        "git": "git-for-windows/git",
        "ripgrep": "BurntSushi/ripgrep",
        "ast-grep": "ast-grep/ast-grep",
        "github-token-manager": "Ydalgo/GitHub-Token-Manager",
        "cloudflared": "cloudflare/cloudflared",
    }

    RADAR_TECNOLOGIAS_EMERGENTES: list[dict[str, str]] = [
        {
            "id": "ternary-bonsai",
            "nombre": "Ternary Bonsai (Prism ML)",
            "repo": "PrismML-Eng/Bonsai-demo",
            "estrategia": "Cuantización ternaria (-1/0/+1) para ejecutar 27B en ~6 GB CPU",
            "idea_ref": "IDEA-080",
        },
        {
            "id": "qwen3-embedding-reranker",
            "nombre": "Qwen3-Embedding & Reranker",
            "repo": "QwenLM/Qwen3-Embedding",
            "estrategia": "Embeddings 32K + Reranker 0.6B híbrido para RAG y código",
            "idea_ref": "IDEA-089",
        },
        {
            "id": "cli-anything",
            "nombre": "CLI-Anything (HKUDS)",
            "repo": "HKUDS/CLI-Anything",
            "estrategia": "Conversión de apps locales a CLI/MCP auditados",
            "idea_ref": "IDEA-082",
        },
        {
            "id": "auto-ontology",
            "nombre": "Auto Ontology (NVIDIA)",
            "repo": "NVIDIA/auto-ontology",
            "estrategia": "Capa semántica certificable para herramientas y datos",
            "idea_ref": "IDEA-083",
        },
    ]

    @staticmethod
    def _normalizar_version(ver: Optional[str]) -> str:
        import re

        txt = str(ver or "").strip().lower()
        m = re.search(r"(\d+\.\d+(?:\.\d+)*)", txt)
        return m.group(1) if m else txt.lstrip("v")

    @classmethod
    def comprobar_actualizaciones_herramientas(
        cls,
        timeout_s: float = 4.0,
        fetch_json: Optional[Callable[[str, float], dict]] = None,
        incluir_radar: bool = True,
    ) -> dict:
        """Comprueba actualizaciones online para todas las tecnologías/herramientas instaladas y radar de estrategias."""
        import json
        import urllib.request

        def _leer_json(url: str) -> dict:
            if fetch_json is not None:
                return fetch_json(url, timeout_s)
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "GuarIdA-Tech-Radar/1.0", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8"))

        estados = {e.id: e for e in cls.verificar_todas_herramientas()}
        resultados: list[dict] = []

        est_llama = estados.get("llama-server")
        if est_llama and est_llama.instalada:
            res_llama = GestorBinariosLlama.comprobar_actualizacion_online(
                version_instalada=est_llama.version or GestorBinariosLlama.BUILD_PREDETERMINADO,
                timeout_s=timeout_s,
                fetch_json=fetch_json,
            )
            resultados.append(res_llama)

        for hid, repo in cls.REPOS_GITHUB_HERRAMIENTAS.items():
            est = estados.get(hid)
            if not est or not est.instalada:
                continue
            url_api = f"https://api.github.com/repos/{repo}/releases/latest"
            try:
                datos = _leer_json(url_api)
                tag = str(datos.get("tag_name") or "").strip()
                ver_act_norm = cls._normalizar_version(est.version)
                ver_rem_norm = cls._normalizar_version(tag)
                hay_act = bool(ver_rem_norm and ver_act_norm and ver_rem_norm != ver_act_norm)
                resultados.append(
                    {
                        "herramienta": hid,
                        "comprobado": True,
                        "version_actual": est.version or "",
                        "version_remota": tag or None,
                        "hay_actualizacion": hay_act,
                        "url_release": datos.get("html_url") or f"https://github.com/{repo}/releases",
                    }
                )
            except Exception as exc:
                resultados.append(
                    {
                        "herramienta": hid,
                        "comprobado": False,
                        "version_actual": est.version or "",
                        "version_remota": None,
                        "hay_actualizacion": False,
                        "error": str(exc),
                    }
                )

        novedades_radar: list[dict] = []
        if incluir_radar:
            for item in cls.RADAR_TECNOLOGIAS_EMERGENTES:
                repo = item["repo"]
                try:
                    info = _leer_json(f"https://api.github.com/repos/{repo}")
                    novedades_radar.append(
                        {
                            "id": item["id"],
                            "nombre": item["nombre"],
                            "estrategia": item["estrategia"],
                            "idea_ref": item["idea_ref"],
                            "repo": repo,
                            "url": info.get("html_url") or f"https://github.com/{repo}",
                            "actualizado_en": info.get("pushed_at") or info.get("updated_at") or "",
                            "estrellas": int(info.get("stargazers_count") or 0),
                        }
                    )
                except Exception:
                    continue

        hay_actualizaciones = any(bool(r.get("hay_actualizacion")) for r in resultados)
        return {
            "comprobado": any(bool(r.get("comprobado")) for r in resultados),
            "hay_actualizaciones": hay_actualizaciones,
            "herramientas": resultados,
            "novedades_tecnologicas": novedades_radar,
        }


if __name__ == "__main__":
    print("=== GUARIDA: ESTADO DE HERRAMIENTAS Y BINARIOS DEL BÚNKER ===")
    estados = GestorHerramientasBunker.verificar_todas_herramientas()
    for h in estados:
        estado_str = f"INSTALADA ({h.version})" if h.instalada else "NO DETECTADA"
        critica_str = "[CRÍTICA]" if h.es_critica else "[OPCIONAL]"
        print(f"* {h.nombre} {critica_str}: {estado_str}")
        print(f"  - Ruta: {h.ruta or 'Pendiente de descarga'}")
        print(f"  - Uso:  {h.descripcion}\n")

