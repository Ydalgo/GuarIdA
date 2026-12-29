# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Runner E2E reproducible con playwright-cli para el libro web de GuarIdA (E2)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def _puerto_libre() -> int:
    for puerto in range(18081, 18150):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", puerto))
                return puerto
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _urlopen_local(url: str, timeout: float = 2.0):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(url, timeout=timeout)


def _esperar_servidor(base_url: str, timeout_s: float = 20.0) -> tuple[bool, str]:
    limite = time.monotonic() + timeout_s
    ultimo_err = ""
    while time.monotonic() < limite:
        try:
            with _urlopen_local(f"{base_url}/", timeout=10.0) as resp:
                if resp.status == 200:
                    return True, ""
        except urllib.error.HTTPError as exc:
            if exc.code in (200, 302, 401, 403):
                return True, ""
            ultimo_err = f"HTTP {exc.code}"
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            ultimo_err = str(exc)
            time.sleep(0.3)
    return False, ultimo_err


def _ejecutar_pw(args: list[str], cwd: Path, timeout_s: float = 30.0) -> subprocess.CompletedProcess[str]:
    exe = shutil.which("playwright-cli")
    if not exe:
        raise FileNotFoundError("playwright-cli no esta disponible en PATH.")
    return subprocess.run(
        [exe, *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
    )


def _chequear_endpoints_e2e(base_url: str) -> dict[str, Any]:
    resultados: dict[str, Any] = {}
    for ruta in ("/api/phases", "/api/models", "/api/evaluation/b2-matrix", "/api/downloads/progress"):
        try:
            with _urlopen_local(f"{base_url}{ruta}", timeout=5.0) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                resultados[ruta] = {"status": resp.status, "ok": resp.status == 200, "bytes": len(body)}
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            resultados[ruta] = {"status": 0, "ok": False, "error": str(exc)}
    return resultados


def ejecutar_e2e(out_dir: Path, timeout_s: float = 60.0) -> dict[str, Any]:
    raiz = Path(__file__).resolve().parent.parent
    python_exe = sys.executable
    puerto = _puerto_libre()
    base_url = f"http://127.0.0.1:{puerto}"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "server_e2e.log"

    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")

    log_fp = open(log_path, "w", encoding="utf-8", errors="replace")
    srv = subprocess.Popen(
        [python_exe, str(raiz / "src" / "main.py"), "web", "--host", "127.0.0.1", "--port", str(puerto), "--no-browser"],
        cwd=str(raiz),
        stdout=log_fp,
        stderr=subprocess.STDOUT,
        env=env,
    )
    resumen: dict[str, Any] = {
        "ok": False,
        "base_url": base_url,
        "out_dir": str(out_dir),
        "endpoints": {},
        "pasos": [],
        "errores": [],
    }
    try:
        listo, ultimo_err = _esperar_servidor(base_url, timeout_s=timeout_s)
        if not listo:
            resumen["errores"].append(
                f"El servidor no respondio en {timeout_s}s en {base_url} (ultimo error: {ultimo_err})"
            )
            log_fp.flush()
            if log_path.exists():
                resumen["errores"].append(f"log: {log_path.read_text(encoding='utf-8', errors='replace')[:800]}")
            return resumen

        resumen["endpoints"] = _chequear_endpoints_e2e(base_url)
        pasos_pw: list[tuple[str, list[str]]] = [
            ("open_desktop", ["open", f"{base_url}/"]),
            ("resize_desktop", ["resize", "1440", "900"]),
            ("shot_desktop", ["screenshot", f"--filename={out_dir / 'desktop_home.png'}"]),
            ("console_desktop", ["console"]),
            ("open_facil", ["goto", f"{base_url}/facil"]),
            ("shot_facil", ["screenshot", f"--filename={out_dir / 'desktop_facil.png'}"]),
            ("resize_mobile", ["resize", "390", "844"]),
            ("goto_mobile_home", ["goto", f"{base_url}/"]),
            ("shot_mobile", ["screenshot", f"--filename={out_dir / 'mobile_home.png'}"]),
            ("console_mobile", ["console"]),
            ("close_browser", ["close"]),
        ]
        for nombre, cmd in pasos_pw:
            cp = _ejecutar_pw(cmd, cwd=out_dir, timeout_s=30.0)
            salida = (cp.stdout or "").strip()
            err = (cp.stderr or "").strip()
            resumen["pasos"].append(
                {
                    "paso": nombre,
                    "rc": cp.returncode,
                    "salida_resumen": salida[:300],
                    "stderr_resumen": err[:200],
                }
            )
            if cp.returncode != 0:
                resumen["errores"].append(f"{nombre}: rc={cp.returncode} {err or salida}")
                if nombre == "open_desktop":
                    break

        endpoints_ok = all(v.get("ok") for v in resumen["endpoints"].values())
        resumen["ok"] = endpoints_ok and len(resumen["errores"]) == 0
        return resumen
    finally:
        try:
            srv.terminate()
            srv.wait(timeout=5.0)
        except Exception:
            srv.kill()
        try:
            log_fp.close()
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="E2E reproducible con playwright-cli para GuarIdA.")
    parser.add_argument(
        "--out-dir",
        default="",
        help="Directorio para capturas y reporte (por defecto usa una carpeta temporal).",
    )
    parser.add_argument("--json", action="store_true", help="Imprime salida JSON compacta.")
    args = parser.parse_args()

    if args.out_dir:
        out_dir = Path(args.out_dir)
    else:
        out_dir = Path(tempfile.mkdtemp(prefix="guarida_e2e_"))

    resumen = ejecutar_e2e(out_dir=out_dir)
    if args.json:
        print(json.dumps(resumen, ensure_ascii=False, indent=2))
    else:
        estado = "OK" if resumen["ok"] else "ERRORES"
        print(f"[E2E GuarIdA] {estado} | {resumen['base_url']} | capturas: {out_dir}")
        for k, v in resumen["endpoints"].items():
            print(f"  - GET {k}: status={v.get('status')} ok={v.get('ok')}")
        for p in resumen["pasos"]:
            print(f"  - {p['paso']}: rc={p['rc']}")
        for e in resumen["errores"]:
            print(f"  ! {e}")
    return 0 if resumen["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
