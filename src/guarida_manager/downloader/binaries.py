# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import json
import os
import platform
import re
import shutil
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager import (
    DIRECTORIO_BINARIOS_CPU,
    DIRECTORIO_BINARIOS_GPU,
)
from guarida_manager.cache import GestorCache
from guarida_manager.downloader.core import (
    DescargadorSeguro,
    calcular_sha256_archivo,
    extraer_tar_seguro,
    extraer_zip_seguro,
)
from guarida_manager.hardware import detectar_soporte_cuda, detectar_soporte_vulkan
from guarida_manager.logger import obtener_logger

_logger = obtener_logger("binarios")


@dataclass(frozen=True)
class PerfilBinarioLlama:
    build_tag: str
    nombre_archivo: str
    url_descarga: str
    directorio_destino: Path
    es_vulkan: bool
    sistema_operativo: str
    sha256_esperado: Optional[str] = None
    es_cuda: bool = False
    nombre_archivo_extra: Optional[str] = None
    url_descarga_extra: Optional[str] = None
    sha256_extra: Optional[str] = None


class GestorBinariosLlama:
    """Descarga, verifica y despliega los binarios oficiales precompilados de llama.cpp."""

    BUILD_PREDETERMINADO = "b13132"
    REPO_GITHUB = "ggml-org/llama.cpp"

    # SHA-256 oficiales extraídos del campo `digest` de los assets de las releases oficiales
    # (API de GitHub: ggml-org/llama.cpp). Verificados: b13132 (2026-12-09), b12823 (2026-11-28) y b12017 (2026-11-15).
    CHECKSUMS_CONOCIDOS = {
        # llama.cpp b13132 Windows
        "llama-b13132-bin-win-vulkan-x64.zip": "19059082b3e4d7bc300a0283c15238fb0e3050d366195a4d1248df429b3c33fa",
        "llama-b13132-bin-win-cpu-x64.zip": "a6e7c6fc3473e09dd2af53cb6a1ee5db97278afa27e8e423d88098e698819938",
        # llama.cpp b13132 Linux Ubuntu x64
        "llama-b13132-bin-ubuntu-vulkan-x64.tar.gz": "96e875d4870a1d0607132b4447a19ef01ea1551f51c25515e97ff4fbf6ad5b2f",
        "llama-b13132-bin-ubuntu-x64.tar.gz": "881768c96a88784bfd9e90e68855612ab3929a03c2e58c80b5492fa396588529",
        # llama.cpp b13132 macOS ARM64 Metal
        "llama-b13132-bin-macos-arm64.tar.gz": "32af61fb235f2cced4a291977c425926884e6f2dc59bdd72017fa8285cabe7db",
        # llama.cpp b12823 (v1.1.0-dev) Windows (retrocompatibilidad)
        "llama-b12823-bin-win-vulkan-x64.zip": "57f0d96e28222142112cd47e49b6c3519b0df692caa837e2f7239456f1781110",
        "llama-b12823-bin-win-cpu-x64.zip": "1988ce5b0945f404b19c7dd7778ce64a489983f7ee0f9b0957c016496d380a91",
        # llama.cpp b12823 (v1.1.0-dev) Linux Ubuntu x64
        "llama-b12823-bin-ubuntu-vulkan-x64.tar.gz": "760732581b5034f459810c582f7271cb931c392f34f46b237697d11369a117a7",
        "llama-b12823-bin-ubuntu-x64.tar.gz": "7f5a7c2ea9fe5b4ec3ef2af1ece4841f7dd9d82d07f8f96e6f0b4ac4ec46e16e",
        # llama.cpp b12823 (v1.1.0-dev) macOS ARM64 Metal
        "llama-b12823-bin-macos-arm64.tar.gz": "709005367a1fa0e3bc025355a956b8cdb0e9eeea70f70ed9e9c5b1a04fff483a",
        # llama.cpp b12017 Windows (retrocompatibilidad)
        "llama-b12017-bin-win-vulkan-x64.zip": "e3d43788fed7b2e5983320975cb21d91fbc2579698a497f0f8cecbe9c029312b",
        "llama-b12017-bin-win-cpu-x64.zip": "e89d351a603e91a9e3e944c4c4c4ccf5b4af6acbd44c5434b61bacfa3999b1f6",
        # llama.cpp b12017 Linux Ubuntu x64 (retrocompatibilidad)
        "llama-b12017-bin-ubuntu-vulkan-x64.tar.gz": "e940a901831c2e157b6329b8738f6edd6b036889c07e4e39d4fc818831220f61",
        "llama-b12017-bin-ubuntu-x64.tar.gz": "16fe348b1bc2e943bc4c220938ce46af789e88291138bca5bd68c0cc017769a5",
        # llama.cpp b12017 macOS ARM64 Metal (retrocompatibilidad)
        "llama-b12017-bin-macos-arm64.tar.gz": "4cfa51501cc3c602b404f43682e713405b4b946847876c5081d0a3f93ff26914",
    }

    CUDA_VERSION_PREDETERMINADA = "12.4"

    @classmethod
    def _preferencia_cuda_habilitada(cls, forzar_cpu: bool = False, forzar_vulkan: bool = False) -> bool:
        if forzar_cpu or forzar_vulkan:
            return False
        pref = os.environ.get("GUARIDA_BACKEND_PREFERIDO", "").strip().lower()
        if pref in ("vulkan", "cpu"):
            return False
        return platform.system() == "Windows" and bool(detectar_soporte_cuda())

    @classmethod
    def resolver_perfil_sistema(
        cls,
        forzar_cpu: bool = False,
        build_tag: Optional[str] = None,
        forzar_vulkan: bool = False,
        cuda_version: Optional[str] = None,
    ) -> PerfilBinarioLlama:
        sistema = platform.system()
        tag = build_tag or cls.BUILD_PREDETERMINADO

        usar_cuda = cls._preferencia_cuda_habilitada(forzar_cpu=forzar_cpu, forzar_vulkan=forzar_vulkan)
        soporta_vulkan = (detectar_soporte_vulkan() and not forzar_cpu and not usar_cuda)
        directorio = DIRECTORIO_BINARIOS_GPU if (usar_cuda or soporta_vulkan) else DIRECTORIO_BINARIOS_CPU

        nombre_extra: Optional[str] = None
        url_extra: Optional[str] = None
        sha_extra: Optional[str] = None

        if sistema == "Windows":
            if usar_cuda:
                cu_ver = (cuda_version or cls.CUDA_VERSION_PREDETERMINADA).strip()
                nombre_archivo = f"llama-{tag}-bin-win-cuda-{cu_ver}-x64.zip"
                nombre_extra = f"cudart-llama-bin-win-cuda-{cu_ver}-x64.zip"
                url_extra = f"https://github.com/{cls.REPO_GITHUB}/releases/download/{tag}/{nombre_extra}"
                sha_extra = cls.CHECKSUMS_CONOCIDOS.get(nombre_extra)
            elif soporta_vulkan:
                nombre_archivo = f"llama-{tag}-bin-win-vulkan-x64.zip"
            else:
                nombre_archivo = f"llama-{tag}-bin-win-cpu-x64.zip"
        elif sistema == "Linux":
            if soporta_vulkan:
                nombre_archivo = f"llama-{tag}-bin-ubuntu-vulkan-x64.tar.gz"
            else:
                nombre_archivo = f"llama-{tag}-bin-ubuntu-x64.tar.gz"
        elif sistema == "Darwin":
            nombre_archivo = f"llama-{tag}-bin-macos-arm64.tar.gz"
        else:
            raise NotImplementedError(f"Sistema operativo no soportado para descarga automática: {sistema}")

        url = f"https://github.com/{cls.REPO_GITHUB}/releases/download/{tag}/{nombre_archivo}"
        sha256_esperado = cls.CHECKSUMS_CONOCIDOS.get(nombre_archivo)

        return PerfilBinarioLlama(
            build_tag=tag,
            nombre_archivo=nombre_archivo,
            url_descarga=url,
            directorio_destino=directorio,
            es_vulkan=soporta_vulkan,
            sistema_operativo=sistema,
            sha256_esperado=sha256_esperado,
            es_cuda=usar_cuda,
            nombre_archivo_extra=nombre_extra,
            url_descarga_extra=url_extra,
            sha256_extra=sha_extra,
        )

    @classmethod
    def descargar_y_desplegar(
        cls,
        perfil: Optional[PerfilBinarioLlama] = None,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
        gestor_cache: Optional[GestorCache] = None,
    ) -> Path:
        """Descarga el paquete oficial de llama.cpp, lo descomprime y registra el módulo."""
        if perfil is None:
            perfil = cls.resolver_perfil_sistema()

        perfil.directorio_destino.mkdir(parents=True, exist_ok=True)
        nombre_ejecutable = "llama-server.exe" if perfil.sistema_operativo == "Windows" else "llama-server"
        ruta_ejecutable_final = perfil.directorio_destino / nombre_ejecutable

        def log(msg: str, pct: float = 0.0) -> None:
            if callback_progreso:
                callback_progreso(msg, pct)
            else:
                print(f"[{pct:.1f}%] {msg}")

        if ruta_ejecutable_final.exists():
            log(f"Binario {nombre_ejecutable} ya se encuentra instalado en: {ruta_ejecutable_final}", 100.0)
            return ruta_ejecutable_final

        log(f"Iniciando descarga de {perfil.nombre_archivo}...", 0.0)

        # Descarga a un archivo temporal dentro del directorio destino
        ruta_temporal = perfil.directorio_destino / perfil.nombre_archivo
        ruta_temporal_extra = (
            perfil.directorio_destino / perfil.nombre_archivo_extra
            if perfil.nombre_archivo_extra and perfil.url_descarga_extra
            else None
        )

        try:
            DescargadorSeguro.descargar_archivo(
                url=perfil.url_descarga,
                ruta_destino=ruta_temporal,
                sha256_esperado=perfil.sha256_esperado,
                callback_progreso=callback_progreso,
                user_agent="GuarIdA-Bunker-Installer/1.0",
            )

            if ruta_temporal_extra and perfil.url_descarga_extra:
                log(f"Descargando runtime CUDA portable ({perfil.nombre_archivo_extra})...", 60.0)
                DescargadorSeguro.descargar_archivo(
                    url=perfil.url_descarga_extra,
                    ruta_destino=ruta_temporal_extra,
                    sha256_esperado=perfil.sha256_extra,
                    callback_progreso=callback_progreso,
                    user_agent="GuarIdA-Bunker-Installer/1.0",
                )

            log("Descomprimiendo binarios de forma segura...", 99.0)
            ruta_ejecutable_final = cls._desplegar_paquete_comprimido(
                archivo_comprimido=ruta_temporal,
                directorio_destino=perfil.directorio_destino,
                nombre_ejecutable=nombre_ejecutable,
                sistema_operativo=perfil.sistema_operativo,
                limpiar_previos=False,
            )

            if ruta_temporal_extra and ruta_temporal_extra.exists():
                log("Descomprimiendo DLLs de cudart en el mismo directorio...", 99.5)
                cls._desplegar_paquete_extra(
                    archivo_comprimido=ruta_temporal_extra,
                    directorio_destino=perfil.directorio_destino,
                )

            # Registrar en la caché de SQLite con inyección de dependencias
            if perfil.es_cuda:
                nombre_modulo = "llama-server-cuda"
            elif perfil.es_vulkan:
                nombre_modulo = "llama-server-vulkan"
            else:
                nombre_modulo = "llama-server-cpu"
            cache = gestor_cache or GestorCache()
            cache.registrar_modulo_instalado(nombre_modulo)

            log(f"Binario {nombre_ejecutable} instalado con éxito en: {ruta_ejecutable_final}", 100.0)
            return ruta_ejecutable_final

        except Exception as exc:
            if perfil.es_cuda and detectar_soporte_vulkan():
                _logger.warning(
                    "Fallo al descargar/desplegar llama-server CUDA (%s). Reintentando automaticamente con Vulkan...",
                    exc,
                )
                log("CUDA no disponible en este release; usando Vulkan como respaldo automático...", 10.0)
                perfil_vulkan = cls.resolver_perfil_sistema(
                    forzar_cpu=False,
                    build_tag=perfil.build_tag,
                    forzar_vulkan=True,
                )
                return cls.descargar_y_desplegar(
                    perfil=perfil_vulkan,
                    callback_progreso=callback_progreso,
                    gestor_cache=gestor_cache,
                )
            raise

        finally:
            for tmp_f in (ruta_temporal, ruta_temporal_extra):
                if tmp_f and tmp_f.exists():
                    try:
                        tmp_f.unlink()
                    except OSError:
                        pass

    @classmethod
    def _extraer_numero_build(cls, texto_version: Optional[str]) -> Optional[int]:
        if not texto_version:
            return None
        m = re.search(r"\bb?(\d{4,6})\b", str(texto_version))
        return int(m.group(1)) if m else None

    @classmethod
    def comprobar_actualizacion_online(
        cls,
        version_instalada: Optional[str] = None,
        forzar_cpu: bool = False,
        timeout_s: float = 4.0,
        fetch_json: Optional[Callable[[str, float], dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        """Consulta la ultima release oficial de llama.cpp en GitHub (modo no bunkerizado)."""
        if os.environ.get("GUARIDA_MODO_OFFLINE", "").strip() == "1":
            return {
                "herramienta": "llama-server",
                "comprobado": False,
                "motivo": "modo_offline",
                "hay_actualizacion": False,
                "version_actual": version_instalada or cls.BUILD_PREDETERMINADO,
            }

        url_api = f"https://api.github.com/repos/{cls.REPO_GITHUB}/releases/latest"

        def _get_json(u: str, to: float) -> dict[str, Any]:
            req = urllib.request.Request(
                u,
                headers={"User-Agent": "GuarIdA-Updater/1.0", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=to) as resp:
                return json.loads(resp.read().decode("utf-8"))

        lector = fetch_json or _get_json
        try:
            datos = lector(url_api, timeout_s)
        except Exception as exc:
            return {
                "herramienta": "llama-server",
                "comprobado": False,
                "motivo": f"sin_conexion_o_error: {exc}",
                "hay_actualizacion": False,
                "version_actual": version_instalada or cls.BUILD_PREDETERMINADO,
            }

        def _buscar_asset_release(rel: dict[str, Any]) -> tuple[str, Any, Optional[str], Optional[str], Optional[str], Optional[str]]:
            tag_r = str(rel.get("tag_name") or "").strip()
            perfil_r = cls.resolver_perfil_sistema(forzar_cpu=forzar_cpu, build_tag=tag_r or None)
            assets = [a for a in (rel.get("assets") or []) if isinstance(a, dict)]

            def _buscar_exacto(nombre_obj: str) -> tuple[Optional[str], Optional[str]]:
                for asset in assets:
                    if str(asset.get("name") or "") == nombre_obj:
                        u = str(asset.get("browser_download_url") or "") or None
                        dig = str(asset.get("digest") or "")
                        sh = dig.split("sha256:", 1)[1].strip() if dig.startswith("sha256:") else None
                        return u, sh
                return None, None

            url_r, sha_r = _buscar_exacto(perfil_r.nombre_archivo)
            url_extra_r: Optional[str] = None
            sha_extra_r: Optional[str] = None
            if perfil_r.es_cuda:
                if url_r is None and tag_r:
                    # Buscar otra rama CUDA compatible publicada en esa release (p. ej. 12.x o 13.x)
                    patron_cu = re.compile(rf"^llama-{re.escape(tag_r)}-bin-win-cuda-(\d+\.\d+)-x64\.zip$")
                    for asset in assets:
                        m_cu = patron_cu.match(str(asset.get("name") or ""))
                        if m_cu:
                            cu_found = m_cu.group(1)
                            perfil_r = cls.resolver_perfil_sistema(
                                forzar_cpu=forzar_cpu,
                                build_tag=tag_r or None,
                                cuda_version=cu_found,
                            )
                            url_r = str(asset.get("browser_download_url") or "") or None
                            dig = str(asset.get("digest") or "")
                            sha_r = dig.split("sha256:", 1)[1].strip() if dig.startswith("sha256:") else None
                            break
                if url_r and perfil_r.nombre_archivo_extra:
                    url_extra_r, sha_extra_r = _buscar_exacto(perfil_r.nombre_archivo_extra)
                elif url_r is None:
                    # Fallback a Vulkan si la release no trae paquete CUDA
                    perfil_vk = cls.resolver_perfil_sistema(
                        forzar_cpu=forzar_cpu,
                        build_tag=tag_r or None,
                        forzar_vulkan=True,
                    )
                    url_vk, sha_vk = _buscar_exacto(perfil_vk.nombre_archivo)
                    if url_vk:
                        perfil_r, url_r, sha_r = perfil_vk, url_vk, sha_vk
            return tag_r, perfil_r, url_r, sha_r, url_extra_r, sha_extra_r

        tag_remoto, perfil_base, url_asset, sha_remoto, url_extra, sha_extra = _buscar_asset_release(datos)
        if url_asset is None:
            url_lista = f"https://api.github.com/repos/{cls.REPO_GITHUB}/releases?per_page=10"
            try:
                lista_rel = lector(url_lista, timeout_s)
                if isinstance(lista_rel, list):
                    for rel in lista_rel:
                        if not isinstance(rel, dict) or rel.get("draft"):
                            continue
                        t_cand, p_cand, u_cand, s_cand, ue_cand, se_cand = _buscar_asset_release(rel)
                        if u_cand:
                            datos = rel
                            tag_remoto, perfil_base, url_asset, sha_remoto, url_extra, sha_extra = (
                                t_cand, p_cand, u_cand, s_cand, ue_cand, se_cand
                            )
                            break
            except Exception as _exc_ign:
                _log_exc.debug("Excepcion controlada en downloader/binaries.py: %s", _exc_ign)

        ver_actual_str = version_instalada or cls.BUILD_PREDETERMINADO
        n_actual = cls._extraer_numero_build(ver_actual_str)
        n_remoto = cls._extraer_numero_build(tag_remoto)
        hay_act = bool(
            tag_remoto
            and (
                (n_actual is not None and n_remoto is not None and n_remoto > n_actual)
                or (n_actual is None and tag_remoto != ver_actual_str)
            )
        )

        return {
            "herramienta": "llama-server",
            "comprobado": True,
            "hay_actualizacion": hay_act,
            "version_actual": ver_actual_str,
            "version_remota": tag_remoto or None,
            "backend": "cuda" if perfil_base.es_cuda else ("vulkan" if perfil_base.es_vulkan else "cpu"),
            "nombre_archivo": perfil_base.nombre_archivo,
            "url_descarga": url_asset or perfil_base.url_descarga,
            "sha256_remoto": sha_remoto,
            "nombre_cudart": perfil_base.nombre_archivo_extra if perfil_base.es_cuda else None,
            "url_cudart": url_extra,
            "sha256_cudart": sha_extra,
            "url_release": str(datos.get("html_url") or ""),
        }

    @classmethod
    def actualizar_a_release(
        cls,
        build_tag: str,
        sha256_esperado: Optional[str] = None,
        forzar_cpu: bool = False,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
        gestor_cache: Optional[GestorCache] = None,
        directorio_destino: Optional[Path] = None,
    ) -> Path:
        """Descarga y despliega una version concreta de llama-server verificando SHA-256 si esta disponible."""
        perfil = cls.resolver_perfil_sistema(forzar_cpu=forzar_cpu, build_tag=build_tag)
        sha = sha256_esperado or perfil.sha256_esperado
        nombre_ejecutable = "llama-server.exe" if perfil.sistema_operativo == "Windows" else "llama-server"
        dir_dest = Path(directorio_destino) if directorio_destino else perfil.directorio_destino
        dir_dest.mkdir(parents=True, exist_ok=True)
        ruta_temporal = dir_dest / perfil.nombre_archivo
        ruta_temporal_extra = (
            dir_dest / perfil.nombre_archivo_extra
            if perfil.nombre_archivo_extra and perfil.url_descarga_extra
            else None
        )

        if callback_progreso:
            callback_progreso(f"Actualizando llama-server a {build_tag}...", 0.0)
        try:
            DescargadorSeguro.descargar_archivo(
                url=perfil.url_descarga,
                ruta_destino=ruta_temporal,
                sha256_esperado=sha,
                callback_progreso=callback_progreso,
                user_agent="GuarIdA-Bunker-Updater/1.0",
            )
            if ruta_temporal_extra and perfil.url_descarga_extra:
                DescargadorSeguro.descargar_archivo(
                    url=perfil.url_descarga_extra,
                    ruta_destino=ruta_temporal_extra,
                    sha256_esperado=perfil.sha256_extra,
                    callback_progreso=callback_progreso,
                    user_agent="GuarIdA-Bunker-Updater/1.0",
                )
            ruta_ejecutable_final = cls._desplegar_paquete_comprimido(
                archivo_comprimido=ruta_temporal,
                directorio_destino=dir_dest,
                nombre_ejecutable=nombre_ejecutable,
                sistema_operativo=perfil.sistema_operativo,
                limpiar_previos=True,
            )
            if ruta_temporal_extra and ruta_temporal_extra.exists():
                cls._desplegar_paquete_extra(
                    archivo_comprimido=ruta_temporal_extra,
                    directorio_destino=dir_dest,
                )
            cache = gestor_cache or GestorCache()
            if perfil.es_cuda:
                modulo = "llama-server-cuda"
            elif perfil.es_vulkan:
                modulo = "llama-server-vulkan"
            else:
                modulo = "llama-server-cpu"
            cache.registrar_modulo_instalado(modulo)
            if callback_progreso:
                callback_progreso(f"llama-server actualizado a {build_tag}", 100.0)
            return ruta_ejecutable_final
        except Exception as exc:
            if perfil.es_cuda and detectar_soporte_vulkan():
                _logger.warning(
                    "Fallo al actualizar llama-server CUDA (%s). Reintentando con Vulkan...",
                    exc,
                )
                perfil_vk = cls.resolver_perfil_sistema(
                    forzar_cpu=forzar_cpu,
                    build_tag=build_tag,
                    forzar_vulkan=True,
                )
                ruta_vk = dir_dest / perfil_vk.nombre_archivo
                try:
                    DescargadorSeguro.descargar_archivo(
                        url=perfil_vk.url_descarga,
                        ruta_destino=ruta_vk,
                        sha256_esperado=perfil_vk.sha256_esperado,
                        callback_progreso=callback_progreso,
                        user_agent="GuarIdA-Bunker-Updater/1.0",
                    )
                    ruta_final = cls._desplegar_paquete_comprimido(
                        archivo_comprimido=ruta_vk,
                        directorio_destino=dir_dest,
                        nombre_ejecutable=nombre_ejecutable,
                        sistema_operativo=perfil_vk.sistema_operativo,
                        limpiar_previos=True,
                    )
                    cache = gestor_cache or GestorCache()
                    cache.registrar_modulo_instalado("llama-server-vulkan")
                    if callback_progreso:
                        callback_progreso(f"llama-server (Vulkan respaldo) actualizado a {build_tag}", 100.0)
                    return ruta_final
                finally:
                    if ruta_vk.exists():
                        try:
                            ruta_vk.unlink()
                        except OSError:
                            pass
            raise
        finally:
            for tmp_f in (ruta_temporal, ruta_temporal_extra):
                if tmp_f and tmp_f.exists():
                    try:
                        tmp_f.unlink()
                    except OSError:
                        pass

    @staticmethod
    def _verificar_archivos_desbloqueados(directorio: Path, reintentos: int = 5, espera_s: float = 0.3) -> None:
        """Verifica en Windows que los binarios/DLLs existentes no estén bloqueados antes de reemplazarlos."""
        if not directorio.exists():
            return
        extensiones_criticas = {".exe", ".dll", ".so", ".dylib"}
        archivos_criticos = [
            p for p in directorio.iterdir()
            if p.is_file() and (p.suffix.lower() in extensiones_criticas or os.access(p, os.X_OK))
        ]
        if not archivos_criticos:
            return

        for intento in range(reintentos):
            bloqueado: Optional[Path] = None
            for archivo in archivos_criticos:
                try:
                    with open(archivo, "r+b"):
                        pass
                except PermissionError:
                    bloqueado = archivo
                    break
                except OSError:
                    continue
            if bloqueado is None:
                return
            if intento < reintentos - 1:
                time.sleep(espera_s)
            else:
                _logger.error(
                    "Archivo '%s' bloqueado por otro proceso; se aborta reemplazo para evitar corrupcion.",
                    bloqueado,
                )
                raise PermissionError(
                    f"El archivo '{bloqueado}' está siendo utilizado por otro proceso. "
                    "Cierra cualquier instancia activa de llama-server antes de actualizar."
                )

    @classmethod
    def _desplegar_paquete_extra(
        cls,
        archivo_comprimido: Path,
        directorio_destino: Path,
    ) -> None:
        """Extrae un paquete complementario (p. ej. cudart DLLs) sobre el directorio destino."""
        directorio_destino.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directorio_destino.parent, prefix=".staging_llama_extra_") as tmp_dir:
            dir_staging = Path(tmp_dir)
            DescargadorSeguro.extraer_archivo_seguro(archivo_comprimido, dir_staging)
            for item in dir_staging.rglob("*"):
                if item.is_file():
                    shutil.copy2(item, directorio_destino / item.name)

    @classmethod
    def _desplegar_paquete_comprimido(
        cls,
        archivo_comprimido: Path,
        directorio_destino: Path,
        nombre_ejecutable: str,
        sistema_operativo: str,
        limpiar_previos: bool = False,
    ) -> Path:
        """Extrae en staging seguro, localiza el ejecutable y copia todas sus DLLs/dependencias al destino."""
        directorio_destino.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directorio_destino.parent, prefix=".staging_llama_") as tmp_dir:
            dir_staging = Path(tmp_dir)
            DescargadorSeguro.extraer_archivo_seguro(archivo_comprimido, dir_staging)

            ruta_en_raiz = dir_staging / nombre_ejecutable
            if ruta_en_raiz.exists():
                dir_origen = dir_staging
            else:
                candidatos = list(dir_staging.rglob(nombre_ejecutable))
                if not candidatos:
                    raise FileNotFoundError(f"No se encontró {nombre_ejecutable} en {archivo_comprimido.name}.")
                dir_origen = candidatos[0].parent

            cls._verificar_archivos_desbloqueados(directorio_destino)

            if limpiar_previos:
                for item in list(directorio_destino.iterdir()):
                    if item.is_dir():
                        shutil.rmtree(item, ignore_errors=True)
                    elif item.is_file():
                        item.unlink(missing_ok=True)

            for item in dir_origen.iterdir():
                destino_item = directorio_destino / item.name
                if item.is_dir():
                    shutil.copytree(item, destino_item, dirs_exist_ok=True)
                elif item.is_file():
                    shutil.copy2(item, destino_item)

        ruta_ejecutable_final = directorio_destino / nombre_ejecutable
        if not ruta_ejecutable_final.exists():
            raise FileNotFoundError(f"No se encontró {nombre_ejecutable} tras desplegar {archivo_comprimido.name}.")
        if sistema_operativo != "Windows":
            os.chmod(ruta_ejecutable_final, 0o755)
        return ruta_ejecutable_final

    @staticmethod
    def _respaldar_directorio(origen: Path, respaldo: Path) -> bool:
        if not origen.exists():
            return False
        if respaldo.exists():
            shutil.rmtree(respaldo, ignore_errors=True)
        respaldo.mkdir(parents=True, exist_ok=True)
        for item in origen.iterdir():
            destino = respaldo / item.name
            if item.is_dir():
                shutil.copytree(item, destino, dirs_exist_ok=True)
            elif item.is_file():
                shutil.copy2(item, destino)
        return True

    @staticmethod
    def _restaurar_respaldo(respaldo: Path, destino: Path) -> bool:
        """Restaura el respaldo de forma tolerante a bloqueos transitorios en Windows."""
        if not respaldo.exists():
            return False
        destino.mkdir(parents=True, exist_ok=True)
        restauracion_completa = True
        for item in list(destino.iterdir()):
            try:
                if item.is_dir():
                    shutil.rmtree(item)
                elif item.is_file():
                    item.unlink(missing_ok=True)
            except OSError:
                restauracion_completa = False
        for item in respaldo.iterdir():
            obj_dest = destino / item.name
            try:
                if item.is_dir():
                    shutil.copytree(item, obj_dest, dirs_exist_ok=True)
                elif item.is_file():
                    shutil.copy2(item, obj_dest)
            except OSError:
                restauracion_completa = False
        return restauracion_completa

    @classmethod
    def actualizar_con_validacion_y_rollback(
        cls,
        build_tag: str,
        sha256_esperado: Optional[str] = None,
        forzar_cpu: bool = False,
        tolerancia_regresion_pct: float = 5.0,
        gestor_cache: Optional[GestorCache] = None,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
        callback_instalar: Optional[Callable[[Path, str], Path]] = None,
        callback_smoke_test: Optional[Callable[[Path], bool]] = None,
        callback_benchmark: Optional[Callable[[Path, dict[str, Any]], dict[str, Any]]] = None,
        directorio_objetivo: Optional[Path] = None,
    ) -> dict[str, Any]:
        """Actualiza llama-server de forma transaccional: valida flags, rendimiento y revierte si empeora."""
        from guarida_manager.tuning.capacidades import (
            FLAGS_CANDIDATOS_EXPLORABLES,
            DescubridorCapacidades,
        )

        perfil = cls.resolver_perfil_sistema(forzar_cpu=forzar_cpu, build_tag=build_tag)
        dir_dest = Path(directorio_objetivo) if directorio_objetivo else perfil.directorio_destino
        dir_dest.mkdir(parents=True, exist_ok=True)
        nombre_ejecutable = "llama-server.exe" if perfil.sistema_operativo == "Windows" else "llama-server"
        ruta_ejecutable = dir_dest / nombre_ejecutable
        dir_rollback = dir_dest.parent / f".rollback_{dir_dest.name}"

        cache = gestor_cache or GestorCache()
        tiene_previo = ruta_ejecutable.exists()
        caps_antes_dict: dict[str, Any] = {}
        flags_antes: set[str] = set()
        version_antes = "ninguna"
        bench_antes: dict[str, Any] = {}

        if tiene_previo:
            try:
                caps_antes = DescubridorCapacidades.descubrir(ruta_ejecutable, gestor_cache=cache)
                version_antes = caps_antes.version_build
                flags_antes = set(caps_antes.flags_soportados.keys())
                caps_antes_dict = caps_antes.flags_soportados
            except Exception:
                version_antes = "desconocida"
            if callback_benchmark is not None:
                try:
                    bench_antes = dict(callback_benchmark(ruta_ejecutable, caps_antes_dict) or {})
                except Exception:
                    bench_antes = {}
            cls._respaldar_directorio(dir_dest, dir_rollback)

        rollback_ejecutado = False
        motivo_rollback = ""
        flags_nuevos: list[str] = []
        flags_eliminados: list[str] = []
        flags_explorables_nuevos: list[str] = []
        bench_despues: dict[str, Any] = {}
        mejora_pct: Optional[float] = None
        version_despues = build_tag

        conservar_rollback = False
        try:
            if callback_instalar is not None:
                ruta_ejecutable = callback_instalar(dir_dest, build_tag)
            else:
                ruta_ejecutable = cls.actualizar_a_release(
                    build_tag=build_tag,
                    sha256_esperado=sha256_esperado,
                    forzar_cpu=forzar_cpu,
                    callback_progreso=callback_progreso,
                    gestor_cache=cache,
                    directorio_destino=dir_dest,
                )

            if not ruta_ejecutable.exists():
                raise RuntimeError(f"Binario no encontrado tras actualizar: {ruta_ejecutable}")

            # 1. Smoke test funcional + deteccion de capacidades/parametros nuevos y antiguos
            if callback_smoke_test is not None and not callback_smoke_test(ruta_ejecutable):
                raise RuntimeError("Fallo el smoke test funcional de la nueva version.")

            caps_despues = DescubridorCapacidades.descubrir(ruta_ejecutable, gestor_cache=cache)
            if callback_smoke_test is None and caps_despues.version_build == "desconocida":
                raise RuntimeError("El nuevo binario no respondio correctamente a '--version'.")

            version_despues = caps_despues.version_build
            flags_despues = set(caps_despues.flags_soportados.keys())
            flags_nuevos = sorted(flags_despues - flags_antes) if tiene_previo else sorted(flags_despues)
            flags_eliminados = sorted(flags_antes - flags_despues) if tiene_previo else []
            flags_explorables_nuevos = [f for f in flags_nuevos if f in FLAGS_CANDIDATOS_EXPLORABLES]

            # 2. Benchmark comparativo (antiguos vs nuevos parametros)
            if callback_benchmark is not None:
                bench_despues = dict(
                    callback_benchmark(ruta_ejecutable, caps_despues.flags_soportados) or {}
                )
                if not bench_despues.get("exito", True):
                    raise RuntimeError(
                        f"Benchmark fallido tras actualizacion: {bench_despues.get('error', 'error desconocido')}"
                    )
                tok_antes = float(bench_antes.get("tok_s") or 0.0)
                tok_despues = float(bench_despues.get("tok_s") or 0.0)
                if tok_antes > 0.0 and tok_despues > 0.0:
                    mejora_pct = round(((tok_despues - tok_antes) / tok_antes) * 100.0, 2)
                    if mejora_pct < -abs(tolerancia_regresion_pct):
                        raise RuntimeError(
                            f"Regresion de rendimiento detectada ({mejora_pct:+.2f}% < -{tolerancia_regresion_pct:.1f}%): "
                            f"{tok_antes:.2f} -> {tok_despues:.2f} tok/s."
                        )

            return {
                "promovida": True,
                "rollback_ejecutado": False,
                "build_tag": build_tag,
                "version_anterior": version_antes,
                "version_nueva": version_despues,
                "flags_nuevos": flags_nuevos,
                "flags_eliminados": flags_eliminados,
                "flags_explorables_nuevos": flags_explorables_nuevos,
                "requiere_reafinamiento": bool(flags_explorables_nuevos),
                "benchmark_anterior": bench_antes,
                "benchmark_nuevo": bench_despues,
                "mejora_rendimiento_pct": mejora_pct,
                "ruta": str(ruta_ejecutable),
            }

        except Exception as exc:
            motivo_rollback = str(exc)
            _logger.error("Error durante actualizacion de llama-server (%s): %s", build_tag, motivo_rollback)
            if tiene_previo and dir_rollback.exists():
                restaurado = cls._restaurar_respaldo(dir_rollback, dir_dest)
                rollback_ejecutado = restaurado
                conservar_rollback = not restaurado
                if not restaurado:
                    _logger.error(
                        "Rollback parcial en '%s': se conserva respaldo en '%s'.",
                        dir_dest,
                        dir_rollback,
                    )
                else:
                    _logger.warning("Rollback completado tras fallo en actualizacion a %s.", build_tag)
            return {
                "promovida": False,
                "rollback_ejecutado": rollback_ejecutado,
                "motivo_rollback": motivo_rollback,
                "build_tag": build_tag,
                "version_anterior": version_antes,
                "version_intentada": version_despues,
                "flags_nuevos": flags_nuevos,
                "flags_eliminados": flags_eliminados,
                "benchmark_anterior": bench_antes,
                "benchmark_nuevo": bench_despues,
                "mejora_rendimiento_pct": mejora_pct,
                "ruta": str(ruta_ejecutable),
            }
        finally:
            if not conservar_rollback and dir_rollback.exists():
                shutil.rmtree(dir_rollback, ignore_errors=True)
