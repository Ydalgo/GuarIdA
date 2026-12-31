# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Resolucion y descarga segura de binarios multimotor desde releases oficiales de GitHub."""

from __future__ import annotations

import json
import os
import platform
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager import DIRECTORIO_BINARIOS_CPU, DIRECTORIO_BINARIOS_GPU
from guarida_manager.downloader.core import (
    DescargadorSeguro,
    extraer_tar_seguro,
    extraer_zip_seguro,
)
from guarida_manager.hardware import detectar_soporte_vulkan
from guarida_manager.motores.registro import CATALOGO_MOTORES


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
        ext_ok = (".zip",)
        os_toks = ("win", "windows")
    elif so == "Linux":
        ext_ok = (".tar.gz", ".tar.bz2", ".zip")
        os_toks = ("linux", "ubuntu")
    elif so == "Darwin":
        ext_ok = (".tar.gz", ".zip")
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
        if motor_id == "asr-dedicado" and "shared" not in low and "static" not in low and "x64" not in low:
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
    release_fn = fetcher or _obtener_release_json
    release_json = release_fn(motor.repo_origen, 12.0)

    usar_vk = False if forzar_cpu else detectar_soporte_vulkan()
    asset = seleccionar_asset_release(motor_id, release_json, usar_vulkan=usar_vk)
    if asset is None:
        raise RuntimeError(
            f"No se encontró un asset compatible en la última release oficial de '{motor.repo_origen}'."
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

    return asset
