# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Resolucion y descarga segura de binarios multimotor desde releases oficiales de GitHub."""

from __future__ import annotations

import json
import logging
import os
import platform
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

logger = logging.getLogger("guarida.motores.descargador")

from guarida_manager import DIRECTORIO_BINARIOS_CPU, DIRECTORIO_BINARIOS_GPU
from guarida_manager.downloader.core import (
    DescargadorSeguro,
    extraer_tar_seguro,
    extraer_zip_seguro,
)
from guarida_manager.hardware import detectar_soporte_vulkan
from guarida_manager.motores.registro import CATALOGO_MOTORES, _buscar_binario_local


@dataclass(frozen=True)
class AssetReleaseMultimotor:
    motor_id: str
    tag_name: str
    nombre_archivo: str
    url_descarga: str
    directorio_destino: Path
    sha256_esperado: Optional[str] = None
    es_vulkan: bool = False


def _obtener_release_json(repo_github: str, timeout_s: float = 10.0) -> dict[str, Any]:
    if os.environ.get("GUARIDA_MODO_OFFLINE", "1") == "1":
        raise PermissionError(
            "Modo Búnker activo: no se puede consultar GitHub para descargar motores sin autorización."
        )
    url = f"https://api.github.com/repos/{repo_github}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "GuarIdA-MultiMotor-Updater/1.0",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _obtener_releases_recientes_json(repo_github: str, timeout_s: float = 10.0, limite: int = 20) -> list[dict[str, Any]]:
    if os.environ.get("GUARIDA_MODO_OFFLINE", "1") == "1":
        raise PermissionError(
            "Modo Búnker activo: no se puede consultar GitHub para descargar motores sin autorización."
        )
    url = f"https://api.github.com/repos/{repo_github}/releases?per_page={max(1, min(30, int(limite)))}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "GuarIdA-MultiMotor-Updater/1.0",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def _extraer_sha256_digest(asset: dict[str, Any]) -> Optional[str]:
    digest = str(asset.get("digest") or "").strip()
    if digest.lower().startswith("sha256:"):
        val = digest.split(":", 1)[1].strip()
        if len(val) == 64:
            return val.lower()
    return None


def seleccionar_asset_release(
    motor_id: str,
    release_json: dict[str, Any],
    *,
    sistema: Optional[str] = None,
    usar_vulkan: Optional[bool] = None,
) -> Optional[AssetReleaseMultimotor]:
    """Selecciona el asset oficial compatible para el SO/backend actual sin inventar URLs."""
    if motor_id not in CATALOGO_MOTORES:
        raise ValueError(f"Motor no registrado: {motor_id}")

    so = sistema or platform.system()
    vulkan = detectar_soporte_vulkan() if usar_vulkan is None else bool(usar_vulkan)
    assets = release_json.get("assets") or []
    tag = str(release_json.get("tag_name") or "latest")

    if so == "Windows":
        ext_ok = (".zip", ".tar.bz2", ".tar.gz", ".tgz")
        os_toks = ("win", "windows")
    elif so == "Linux":
        ext_ok = (".tar.gz", ".tar.bz2", ".tgz", ".zip")
        os_toks = ("linux", "ubuntu")
    elif so == "Darwin":
        ext_ok = (".tar.gz", ".tar.bz2", ".tgz", ".zip")
        os_toks = ("macos", "darwin", "osx")
    else:
        return None

    candidatos: list[tuple[int, dict[str, Any]]] = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        low = name.lower()
        if not low.endswith(ext_ok):
            continue
        if not any(tok in low for tok in os_toks):
            continue
        if "arm64" in low and so == "Windows":
            continue
        if "cudart" in low or "-jni" in low or "-lib." in low or "symbols" in low:
            continue
        if motor_id == "asr-dedicado" and "shared" not in low and "static" not in low and "x64" not in low:
            continue
        if motor_id == "ocr-dedicado":
            if any(
                excl in low
                for excl in ("mlx", "cuda", "rocm", "jetpack", "arm64", "aarch64", "setup", "debug", "symbols")
            ):
                continue

        score = 10
        es_vk_asset = "vulkan" in low
        if vulkan and es_vk_asset:
            score += 50
        elif not vulkan and ("cpu" in low or "avx2" in low or (not es_vk_asset and "cuda" not in low and "rocm" not in low)):
            score += 40
        elif "cuda" in low or "rocm" in low:
            score -= 20
        if "x64" in low or "x86_64" in low or "amd64" in low:
            score += 10
        if "shared" in low and "no-tts" not in low:
            score += 8
        if motor_id == "ocr-dedicado":
            if low in (
                "ollama-windows-amd64.zip",
                "ollama-linux-amd64.tgz",
                "ollama-linux-amd64.tar.gz",
                "ollama-darwin.tgz",
            ):
                score += 60
            elif so == "Darwin" and low.endswith(".tgz"):
                score += 12
        elif low.endswith(".zip"):
            score += 4
        candidatos.append((score, asset))

    if not candidatos:
        return None

    candidatos.sort(key=lambda x: x[0], reverse=True)
    _, elegido = candidatos[0]
    nombre = str(elegido["name"])
    url = str(elegido["browser_download_url"])
    es_vk = "vulkan" in nombre.lower()
    base_dir = Path(DIRECTORIO_BINARIOS_GPU if es_vk else DIRECTORIO_BINARIOS_CPU) / motor_id
    return AssetReleaseMultimotor(
        motor_id=motor_id,
        tag_name=tag,
        nombre_archivo=nombre,
        url_descarga=url,
        directorio_destino=base_dir,
        sha256_esperado=_extraer_sha256_digest(elegido),
        es_vulkan=es_vk,
    )


def descargar_y_desplegar_motor(
    motor_id: str,
    *,
    forzar_cpu: bool = False,
    callback_progreso: Optional[Callable[[str, float], None]] = None,
    fetcher: Optional[Callable[[str, float], dict[str, Any]]] = None,
) -> AssetReleaseMultimotor:
    """Consulta la release oficial de GitHub, descarga, verifica SHA-256 si existe y extrae."""
    if motor_id not in CATALOGO_MOTORES:
        raise ValueError(f"Motor no registrado: {motor_id}")
    motor = CATALOGO_MOTORES[motor_id]
    if not motor.descargable_auto:
        raise ValueError(
            motor.motivo_no_descargable
            or f"El motor '{motor_id}' no dispone de descarga automática de binarios desde GitHub Releases."
        )
    usar_vk = False if forzar_cpu else detectar_soporte_vulkan()
    asset: Optional[AssetReleaseMultimotor] = None
    if fetcher is not None:
        release_json = fetcher(motor.repo_origen, 12.0)
        asset = seleccionar_asset_release(motor_id, release_json, usar_vulkan=usar_vk)
    else:
        try:
            release_json = _obtener_release_json(motor.repo_origen, 12.0)
            asset = seleccionar_asset_release(motor_id, release_json, usar_vulkan=usar_vk)
        except (OSError, urllib.error.URLError, ValueError) as exc_lat:
            logger.debug("Fallback a /releases recientes para '%s' tras error en /latest: %s", motor_id, exc_lat)
            asset = None
        # Fallback: si /releases/latest es una release de pesos o tag sin binarios (ej. sherpa-onnx / llama.cpp), buscar en las ultimas 20
        if asset is None:
            for rel_item in _obtener_releases_recientes_json(motor.repo_origen, 12.0, limite=20):
                cand = seleccionar_asset_release(motor_id, rel_item, usar_vulkan=usar_vk)
                if cand is not None:
                    asset = cand
                    break
    if asset is None:
        raise RuntimeError(
            f"No se encontró un asset compatible en las releases oficiales de '{motor.repo_origen}'."
        )

    asset.directorio_destino.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"guarida_{motor_id}_") as tmp_dir:
        destino_archivo = Path(tmp_dir) / asset.nombre_archivo
        DescargadorSeguro.descargar_archivo(
            url=asset.url_descarga,
            ruta_destino=destino_archivo,
            sha256_esperado=asset.sha256_esperado,
            permitir_inseguro=asset.sha256_esperado is None,
            callback_progreso=callback_progreso,
        )
        if asset.nombre_archivo.lower().endswith(".zip"):
            extraer_zip_seguro(destino_archivo, asset.directorio_destino)
        else:
            extraer_tar_seguro(destino_archivo, asset.directorio_destino)

    binario_verificado = _buscar_binario_local(
        motor,
        (asset.directorio_destino, asset.directorio_destino.parent),
    )
    if binario_verificado is None:
        esperados = ", ".join(motor.binarios_win if platform.system() == "Windows" else motor.binarios_unix)
        raise RuntimeError(
            f"El paquete descargado '{asset.nombre_archivo}' no contiene el ejecutable esperado "
            f"({esperados}) para '{motor_id}'."
        )

    return asset
