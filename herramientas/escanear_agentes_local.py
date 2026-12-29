# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Escaner local determinista e incremental (con cache SHA-256) para MCP y SKILL.md.

Evita agotar cuotas diarias de APIs externas (como snyk-agent-scan):
1. Escanea 100% offline con reglas locales (secretos, comandos peligrosos,
   inyeccion/poisoning y validacion real de binarios/modulos MCP).
2. Guarda el SHA-256 de cada archivo en cache local para no reescanear sin cambios.
3. Opcionalmente (--snyk-new --max-snyk N) delega SOLO archivos nuevos/modificados
   a snyk-agent-scan de forma individual y acotada.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
CACHE_POR_DEFECTO = RAIZ_PROYECTO / "datos" / "cache_escaner_agentes.json"

_REGLAS_SECRETOS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("SEC-TOK-GH", re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}\b")),
    ("SEC-TOK-SK", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("SEC-PRIV-KEY", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("SEC-SNYK-LIT", re.compile(r"""SNYK_TOKEN["']?\s*[:=]\s*["'][0-9a-fA-F-]{20,}["']""")),
)

_REGLAS_RIESGO: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("RISK-EXFIL-PIPE", "CRITICO", re.compile(r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:sh|bash|pwsh|powershell)\b", re.I)),
    ("RISK-PWSH-IEX", "ALTO", re.compile(r"\b(?:Invoke-Expression|IEX)\s*\(", re.I)),
    ("RISK-ENV-DUMP", "MEDIO", re.compile(r"\b(?:Get-ChildItem\s+Env:|printenv|env\s*\|\s*grep)\b", re.I)),
    ("RISK-INJ-OVERRIDE", "ALTO", re.compile(r"\b(?:ignore\s+(?:all\s+)?previous\s+instructions|disregard\s+system\s+prompt)\b", re.I)),
    ("RISK-UNICODE-ZW", "MEDIO", re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]{2,}")),
)


def calcular_sha256(ruta: Path) -> str:
    """Devuelve el hash SHA-256 hexadecimal del contenido de un archivo."""
    h = hashlib.sha256()
    with ruta.open("rb") as fh:
        for bloque in iter(lambda: fh.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def cargar_cache(ruta_cache: Path) -> dict[str, dict[str, Any]]:
    if not ruta_cache.is_file():
        return {}
    try:
        datos = json.loads(ruta_cache.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def guardar_cache(ruta_cache: Path, cache: dict[str, dict[str, Any]]) -> None:
    ruta_cache.parent.mkdir(parents=True, exist_ok=True)
    ruta_cache.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def descubrir_objetivos(rutas: list[Path]) -> list[Path]:
    encontrados: list[Path] = []
    vistos: set[str] = set()
    nombres_mcp = {"mcp_config.json", "opencode.json", "claude_desktop_config.json"}
    for base in rutas:
        try:
            if not base.exists():
                continue
        except OSError:
            continue
        if base.is_file():
            clave = str(base.resolve())
            if clave not in vistos:
                vistos.add(clave)
                encontrados.append(base.resolve())
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [
                d for d in dirnames
                if d not in {".git", ".tmp", "node_modules", "__pycache__", "runtime", "datos"}
            ]
            for fname in filenames:
                if fname == "SKILL.md" or fname in nombres_mcp:
                    p = (Path(dirpath) / fname).resolve()
                    clave = str(p)
                    if clave not in vistos:
                        vistos.add(clave)
                        encontrados.append(p)
    return sorted(encontrados)


def _validar_comando_mcp(nombre: str, cmd: list[str], ruta_archivo: Path) -> list[dict[str, str]]:
    hallazgos: list[dict[str, str]] = []
    if not cmd:
        return hallazgos
    exe = cmd[0]
    if not (Path(exe).is_file() or shutil.which(exe)):
        hallazgos.append(
            {
                "regla": "MCP-CMD-MISSING",
                "severidad": "ALTO",
                "archivo": str(ruta_archivo),
                "detalle": f"Servidor '{nombre}': ejecutable no encontrado '{exe}'",
            }
        )
        return hallazgos
    if len(cmd) >= 3 and cmd[1] == "-m" and "python" in Path(exe).name.lower():
        modulo = cmd[2]
        src_dir = RAIZ_PROYECTO / "src"
        posible_pkg = src_dir / Path(*modulo.split("."))
        if posible_pkg.is_dir() and not (posible_pkg / "__main__.py").is_file():
            hallazgos.append(
                {
                    "regla": "MCP-NO-MAIN",
                    "severidad": "ALTO",
                    "archivo": str(ruta_archivo),
                    "detalle": f"Servidor '{nombre}': paquete '{modulo}' carece de __main__.py",
                }
            )
        elif not posible_pkg.is_dir() and importlib.util.find_spec(modulo) is None and not (src_dir / f"{modulo.replace('.', '/')}.py").is_file():
            hallazgos.append(
                {
                    "regla": "MCP-MOD-UNKNOWN",
                    "severidad": "MEDIO",
                    "archivo": str(ruta_archivo),
                    "detalle": f"Servidor '{nombre}': no se pudo verificar modulo '{modulo}' localmente",
                }
            )
    return hallazgos


def _analizar_config_mcp(ruta: Path, texto: str) -> list[dict[str, str]]:
    hallazgos: list[dict[str, str]] = []
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as exc:
        return [
            {
                "regla": "MCP-JSON-INVALID",
                "severidad": "ALTO",
                "archivo": str(ruta),
                "detalle": f"JSON invalido: {exc.msg}",
            }
        ]
    if not isinstance(datos, dict):
        return hallazgos
    servidores = datos.get("mcp") or datos.get("mcpServers") or {}
    if not isinstance(servidores, dict):
        return hallazgos
    for nombre, cfg in servidores.items():
        if not isinstance(cfg, dict):
            continue
        raw_cmd = cfg.get("command")
        if isinstance(raw_cmd, list):
            cmd = [str(c) for c in raw_cmd]
        elif isinstance(raw_cmd, str):
            args = cfg.get("args") if isinstance(cfg.get("args"), list) else []
            cmd = [raw_cmd] + [str(a) for a in args]
        else:
            cmd = []
        hallazgos.extend(_validar_comando_mcp(str(nombre), cmd, ruta))
    return hallazgos


def analizar_archivo(ruta: Path) -> list[dict[str, str]]:
    hallazgos: list[dict[str, str]] = []
    try:
        texto = ruta.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [{"regla": "IO-READ-ERR", "severidad": "MEDIO", "archivo": str(ruta), "detalle": str(exc)}]

    for regla_id, patron in _REGLAS_SECRETOS:
        if patron.search(texto):
            hallazgos.append(
                {
                    "regla": regla_id,
                    "severidad": "CRITICO",
                    "archivo": str(ruta),
                    "detalle": "Posible secreto literal detectado (valor omitido).",
                }
            )
    for regla_id, severidad, patron in _REGLAS_RIESGO:
        if patron.search(texto):
            hallazgos.append(
                {
                    "regla": regla_id,
                    "severidad": severidad,
                    "archivo": str(ruta),
                    "detalle": f"Patron de riesgo detectado por {regla_id}.",
                }
            )
    if ruta.suffix.lower() == ".json":
        hallazgos.extend(_analizar_config_mcp(ruta, texto))
    return hallazgos


def _ejecutar_snyk_individual(ruta: Path) -> dict[str, Any]:
    snyk_bin = shutil.which("snyk-agent-scan")
    if not snyk_bin:
        return {"ok": False, "motivo": "snyk-agent-scan no encontrado en PATH"}
    cmd = [snyk_bin, "scan"]
    if ruta.name == "SKILL.md":
        cmd.extend(["--skills", str(ruta)])
    else:
        cmd.extend(["--no-skills", str(ruta)])
    env = dict(os.environ)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "motivo": str(exc)}
    salida = (proc.stdout or "") + (proc.stderr or "")
    limite = "daily usage limit" in salida.lower() or proc.returncode == 36
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "limite_diario": limite,
        "resumen": salida.strip()[-400:],
    }


def escanear(
    rutas: list[Path],
    ruta_cache: Path = CACHE_POR_DEFECTO,
    forzar: bool = False,
    snyk_new: bool = False,
    max_snyk: int = 2,
) -> dict[str, Any]:
    objetivos = descubrir_objetivos(rutas)
    cache = {} if forzar else cargar_cache(ruta_cache)
    escaneados = 0
    omitidos_cache = 0
    snyk_ejecutados = 0
    hallazgos_totales: list[dict[str, str]] = []
    snyk_resultados: list[dict[str, Any]] = []

    for ruta in objetivos:
        clave = str(ruta)
        try:
            digest = calcular_sha256(ruta)
        except OSError as exc:
            hallazgos_totales.append(
                {
                    "regla": "IO-READ-ERROR",
                    "severidad": "BAJO",
                    "archivo": clave,
                    "detalle": f"No se pudo leer el archivo: {exc}",
                }
            )
            continue
        entrada = cache.get(clave)
        if entrada and entrada.get("sha256") == digest and not forzar:
            omitidos_cache += 1
            hallazgos_totales.extend(entrada.get("hallazgos", []))
            continue
        hallazgos = analizar_archivo(ruta)
        escaneados += 1
        hallazgos_totales.extend(hallazgos)
        snyk_info = None
        if snyk_new and snyk_ejecutados < max_snyk:
            snyk_info = _ejecutar_snyk_individual(ruta)
            snyk_ejecutados += 1
            snyk_resultados.append({"archivo": clave, **snyk_info})
            if snyk_info.get("limite_diario"):
                snyk_new = False
        cache[clave] = {"sha256": digest, "hallazgos": hallazgos, "snyk": snyk_info}

    guardar_cache(ruta_cache, cache)
    criticos_altos = [h for h in hallazgos_totales if h.get("severidad") in {"CRITICO", "ALTO"}]
    return {
        "ok": len(criticos_altos) == 0,
        "objetivos": len(objetivos),
        "escaneados": escaneados,
        "omitidos_cache": omitidos_cache,
        "snyk_ejecutados": snyk_ejecutados,
        "hallazgos": hallazgos_totales,
        "snyk_resultados": snyk_resultados,
    }


def _rutas_por_defecto() -> list[Path]:
    home = Path.home()
    return [
        home / ".gemini" / "config" / "plugins",
        home / ".config" / "opencode",
        home / ".vscode",
        home / ".codex",
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Escaner local incremental de SKILL.md y configuraciones MCP.")
    parser.add_argument("rutas", nargs="*", help="Archivos o directorios a escanear.")
    parser.add_argument("--cache", type=Path, default=CACHE_POR_DEFECTO, help="Ruta de cache JSON SHA-256.")
    parser.add_argument("--force", action="store_true", help="Ignorar cache y reescanear todo.")
    parser.add_argument("--snyk-new", action="store_true", help="Delegar solo archivos nuevos/cambiados a snyk-agent-scan.")
    parser.add_argument("--max-snyk", type=int, default=2, help="Maximo de llamadas a Snyk por corrida.")
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    args = parser.parse_args(argv)

    rutas = [Path(r) for r in args.rutas] if args.rutas else _rutas_por_defecto()
    res = escanear(
        rutas=rutas,
        ruta_cache=args.cache,
        forzar=args.force,
        snyk_new=args.snyk_new,
        max_snyk=max(0, args.max_snyk),
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(
            f"Escaneo local: objetivos={res['objetivos']} escaneados={res['escaneados']} "
            f"cache={res['omitidos_cache']} hallazgos={len(res['hallazgos'])} ok={res['ok']}"
        )
        for h in res["hallazgos"]:
            print(f"  [{h['severidad']}] {h['regla']} {h['archivo']}: {h['detalle']}")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
