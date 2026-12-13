# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Integración automatizada de OpenCode con el servidor local de GuarIdA (ADR-020)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


@dataclass(frozen=True)
class EstadoOpenCode:
    instalado: bool
    ruta_binario: Optional[str]
    version: Optional[str]
    ruta_config_global: Path
    config_global_existe: bool
    esquema_detectado: str  # "v1" | "v2"
    modelo_actual_config: Optional[str]


def _limpiar_jsonc(texto: str) -> str:
    """Elimina comentarios de línea/bloque simples para leer archivos JSONC."""
    sin_bloque = re.sub(r"/\*.*?\*/", "", texto, flags=re.DOTALL)
    lineas = []
    for linea in sin_bloque.splitlines():
        stripped = linea.lstrip()
        if stripped.startswith("//"):
            continue
        lineas.append(linea)
    return "\n".join(lineas)


def _leer_json_seguro(ruta: Path) -> dict[str, Any]:
    raw = ruta.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        limpio = _limpiar_jsonc(raw)
        try:
            data = json.loads(limpio)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"El archivo '{ruta}' no contiene JSON válido y no se modificará para evitar pérdida de datos: {exc}"
            ) from exc
    if not isinstance(data, dict):
        raise ValueError(f"La configuración de OpenCode en '{ruta}' debe ser un objeto JSON raíz.")
    return data


def resolver_ruta_config_global_opencode() -> Path:
    """Devuelve la ruta global estándar de configuración de OpenCode."""
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else (Path.home() / ".config")
    return base / "opencode" / "opencode.json"


def detectar_instalacion_opencode(ruta_config: Optional[Path] = None) -> EstadoOpenCode:
    """Detecta binario, versión y configuración existente de OpenCode."""
    ruta_bin = shutil.which("opencode")
    if not ruta_bin:
        candidatos = [
            Path.home() / ".opencode" / "bin" / "opencode.exe",
            Path.home() / ".opencode" / "bin" / "opencode",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "opencode" / "opencode.exe",
            Path(os.environ.get("APPDATA", "")) / "npm" / "opencode.cmd",
        ]
        for cand in candidatos:
            if cand.name and cand.is_file():
                ruta_bin = str(cand)
                break

    version: Optional[str] = None
    if ruta_bin:
        try:
            proc = subprocess.run(
                [ruta_bin, "--version"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            salida = (proc.stdout or proc.stderr or "").strip()
            if salida:
                version = salida.splitlines()[0][:80]
        except Exception:
            version = None

    cfg_path = ruta_config or resolver_ruta_config_global_opencode()
    existe = cfg_path.is_file()
    esquema = "v2" if (version and version.lstrip("vV").startswith("2.")) else "v1"
    modelo_actual: Optional[str] = None

    if existe:
        try:
            data = _leer_json_seguro(cfg_path)
            if "providers" in data and isinstance(data.get("providers"), dict):
                esquema = "v2"
            elif "provider" in data and isinstance(data.get("provider"), dict):
                esquema = "v1"
            mod = data.get("model")
            if isinstance(mod, str) and mod.strip():
                modelo_actual = mod.strip()
        except ValueError:
            pass

    return EstadoOpenCode(
        instalado=bool(ruta_bin or existe),
        ruta_binario=ruta_bin,
        version=version,
        ruta_config_global=cfg_path,
        config_global_existe=existe,
        esquema_detectado=esquema,
        modelo_actual_config=modelo_actual,
    )


def construir_bloque_proveedor_guarida(
    modelo_id: str,
    nombre_modelo: Optional[str] = None,
    base_url: str = "http://127.0.0.1:8083/v1",
    api_key: Optional[str] = None,
    version_esquema: str = "v1",
    ctx_size: Optional[int] = None,
) -> dict[str, Any]:
    """Construye el bloque de proveedor compatible con OpenAI para OpenCode v1 o v2."""
    mid = str(modelo_id or "").strip()
    if not mid:
        raise ValueError("Se requiere 'modelo_id' para generar la configuración de OpenCode.")
    url_norm = str(base_url or "http://127.0.0.1:8083/v1").strip().rstrip("/")
    if not url_norm.endswith("/v1"):
        url_norm = f"{url_norm}/v1"

    modelo_info: dict[str, Any] = {
        "name": (nombre_modelo or mid).strip(),
    }
    if ctx_size and int(ctx_size) > 0:
        modelo_info["limit"] = {"context": int(ctx_size)}

    clave = (api_key or "").strip() or "guarida-local"
    esquema = str(version_esquema or "v1").lower()
    if esquema == "v2":
        return {
            "name": "GuarIdA Local",
            "package": "@opencode/ai/providers/openai-compatible",
            "settings": {
                "baseURL": url_norm,
                "apiKey": clave,
            },
            "models": {mid: modelo_info},
        }

    return {
        "npm": "@ai-sdk/openai-compatible",
        "name": "GuarIdA Local",
        "options": {
            "baseURL": url_norm,
            "apiKey": clave,
        },
        "models": {mid: modelo_info},
    }


def sincronizar_config_opencode(
    ruta_config: Path,
    modelo_id: str,
    nombre_modelo: Optional[str] = None,
    base_url: str = "http://127.0.0.1:8083/v1",
    api_key: Optional[str] = None,
    activar_como_modelo: bool = True,
    version_esquema: Optional[str] = None,
    ctx_size: Optional[int] = None,
    hacer_backup: bool = True,
    incluir_mcp: bool = True,
) -> dict[str, Any]:
    """Fusiona de forma no destructiva el proveedor 'guarida' dentro de opencode.json."""
    destino = Path(ruta_config)
    data: dict[str, Any] = {}
    backup_path: Optional[Path] = None

    if destino.exists():
        data = _leer_json_seguro(destino)
        if hacer_backup:
            backup_path = destino.with_suffix(destino.suffix + ".bak")
            shutil.copy2(destino, backup_path)

    esquema = (version_esquema or "").strip().lower()
    if esquema not in ("v1", "v2"):
        if "providers" in data and isinstance(data.get("providers"), dict):
            esquema = "v2"
        elif "provider" in data and isinstance(data.get("provider"), dict):
            esquema = "v1"
        else:
            esquema = detectar_instalacion_opencode(destino).esquema_detectado

    if "$schema" not in data:
        data["$schema"] = "https://opencode.ai/config.json"

    clave_raiz = "providers" if esquema == "v2" else "provider"
    bloque_actual = data.get(clave_raiz)
    if bloque_actual is None:
        bloque_actual = {}
    elif not isinstance(bloque_actual, dict):
        raise ValueError(f"La clave '{clave_raiz}' en '{destino}' no es un objeto JSON.")

    bloque_actual["guarida"] = construir_bloque_proveedor_guarida(
        modelo_id=modelo_id,
        nombre_modelo=nombre_modelo,
        base_url=base_url,
        api_key=api_key,
        version_esquema=esquema,
        ctx_size=ctx_size,
    )
    data[clave_raiz] = bloque_actual

    modelo_opencode = f"guarida/{modelo_id.strip()}"
    if activar_como_modelo:
        data["model"] = modelo_opencode

    if incluir_mcp:
        mcp_actual = data.get("mcp")
        if not isinstance(mcp_actual, dict):
            mcp_actual = {}
        mcp_actual["guarida-mcp"] = {
            "type": "local",
            "command": [sys.executable, "-m", "guarida_manager.mcp"],
            "enabled": True,
        }
        data["mcp"] = mcp_actual

    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destino.with_suffix(destino.suffix + ".tmp")
    tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_path.replace(destino)

    return {
        "ok": True,
        "ruta_config": str(destino),
        "backup_path": str(backup_path) if backup_path else None,
        "esquema": esquema,
        "modelo_opencode": modelo_opencode,
        "base_url": str(base_url).rstrip("/") if str(base_url).endswith("/v1") else f"{str(base_url).rstrip('/')}/v1",
        "mcp_registrado": bool(incluir_mcp),
    }


def sincronizar_perfiles_opencode(
    ruta_config: Path,
    perfiles: Optional[dict[str, dict[str, Any]]] = None,
    *,
    base_url: str = "http://127.0.0.1:8083/v1",
    api_key: Optional[str] = None,
    modelo_activo: str = "guarida-potente",
    version_esquema: Optional[str] = None,
    hacer_backup: bool = True,
    incluir_mcp: bool = True,
) -> dict[str, Any]:
    """Registra los 3 alias de servicio (guarida-rapido, guarida-chat, guarida-potente) en opencode.json."""
    destino = Path(ruta_config)
    data: dict[str, Any] = {}
    backup_path: Optional[Path] = None

    if destino.exists():
        data = _leer_json_seguro(destino)
        if hacer_backup:
            backup_path = destino.with_suffix(destino.suffix + ".bak")
            shutil.copy2(destino, backup_path)

    esquema = (version_esquema or "").strip().lower()
    if esquema not in ("v1", "v2"):
        if "providers" in data and isinstance(data.get("providers"), dict):
            esquema = "v2"
        elif "provider" in data and isinstance(data.get("provider"), dict):
            esquema = "v1"
        else:
            esquema = detectar_instalacion_opencode(destino).esquema_detectado

    if "$schema" not in data:
        data["$schema"] = "https://opencode.ai/config.json"

    clave_raiz = "providers" if esquema == "v2" else "provider"
    bloque_actual = data.get(clave_raiz)
    if not isinstance(bloque_actual, dict):
        bloque_actual = {}

    alias_por_defecto = ("guarida-rapido", "guarida-chat", "guarida-potente")
    modelos_reg: dict[str, Any] = {}
    for alias in alias_por_defecto:
        cfg_alias = (perfiles or {}).get(alias) or {}
        ctx_val = cfg_alias.get("ctx_size")
        nombre_visible = cfg_alias.get("nombre") or f"GuarIdA ({alias})"
        entrada: dict[str, Any] = {"name": nombre_visible}
        if ctx_val is not None and int(ctx_val) > 0:
            entrada["limit"] = {"context": int(ctx_val), "output": min(4096, max(512, int(ctx_val) // 2))}
        modelos_reg[alias] = entrada

    url_limpia = str(base_url or "http://127.0.0.1:8083/v1").strip().rstrip("/")
    if not url_limpia.endswith("/v1"):
        url_limpia = f"{url_limpia}/v1"

    bloque_guarida: dict[str, Any] = {
        "npm": "@ai-sdk/openai-compatible",
        "name": "GuarIdA Local",
        "options": {"baseURL": url_limpia},
        "models": modelos_reg,
    }
    if api_key and str(api_key).strip():
        bloque_guarida["options"]["apiKey"] = str(api_key).strip()
    if esquema == "v2":
        bloque_guarida["type"] = "openai"

    bloque_actual["guarida"] = bloque_guarida
    data[clave_raiz] = bloque_actual
    data["model"] = f"guarida/{modelo_activo if modelo_activo in alias_por_defecto else 'guarida-potente'}"

    if incluir_mcp:
        mcp_actual = data.get("mcp")
        if not isinstance(mcp_actual, dict):
            mcp_actual = {}
        mcp_actual["guarida-mcp"] = {
            "type": "local",
            "command": [sys.executable, "-m", "guarida_manager.mcp"],
            "enabled": True,
        }
        data["mcp"] = mcp_actual

    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destino.with_suffix(destino.suffix + ".tmp")
    tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_path.replace(destino)

    return {
        "ok": True,
        "ruta_config": str(destino),
        "backup_path": str(backup_path) if backup_path else None,
        "esquema": esquema,
        "aliases": list(alias_por_defecto),
        "modelo_activo": data["model"],
        "base_url": url_limpia,
        "mcp_registrado": bool(incluir_mcp),
    }


def _resolver_rutas_clientes_mcp(home: Optional[Path] = None) -> dict[str, Path]:
    base = home or Path.home()
    return {
        "opencode": resolver_ruta_config_global_opencode(),
        "claude_code": base / ".claude.json",
        "codex": base / ".codex" / "mcp.json",
        "cursor": base / ".cursor" / "mcp.json",
        "gemini_cli": base / ".gemini" / "settings.json",
    }


def instalar_mcp_multi_agente(
    clientes: Optional[list[str]] = None,
    rutas_override: Optional[dict[str, Path]] = None,
    python_exe: Optional[str] = None,
    hacer_backup: bool = True,
) -> dict[str, Any]:
    """Registra de forma no destructiva `guarida-mcp` en clientes CLI/IDE locales con backup .bak."""
    rutas = _resolver_rutas_clientes_mcp()
    if rutas_override:
        for k, v in rutas_override.items():
            rutas[k] = Path(v)

    objetivos = list(clientes) if clientes else list(rutas.keys())
    cmd_py = python_exe or sys.executable
    resultados: dict[str, dict[str, Any]] = {}

    for cliente in objetivos:
        if cliente not in rutas:
            resultados[cliente] = {"ok": False, "error": f"Cliente desconocido: '{cliente}'"}
            continue
        destino = Path(rutas[cliente])
        backup_path: Optional[Path] = None
        data: dict[str, Any] = {}
        if destino.exists():
            data = _leer_json_seguro(destino)
            if hacer_backup:
                backup_path = destino.with_suffix(destino.suffix + ".bak")
                shutil.copy2(destino, backup_path)

        if cliente == "opencode":
            mcp_map = data.get("mcp")
            if not isinstance(mcp_map, dict):
                mcp_map = {}
            mcp_map["guarida-mcp"] = {
                "type": "local",
                "command": [cmd_py, "-m", "guarida_manager.mcp"],
                "enabled": True,
            }
            data["mcp"] = mcp_map
        else:
            mcp_map = data.get("mcpServers")
            if not isinstance(mcp_map, dict):
                mcp_map = {}
            mcp_map["guarida-mcp"] = {
                "command": cmd_py,
                "args": ["-m", "guarida_manager.mcp"],
            }
            data["mcpServers"] = mcp_map

        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = destino.with_suffix(destino.suffix + ".tmp")
        tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp_path.replace(destino)
        resultados[cliente] = {
            "ok": True,
            "ruta_config": str(destino),
            "backup": str(backup_path) if backup_path else None,
        }

    return {"ok": all(r.get("ok") for r in resultados.values()), "clientes": resultados}
