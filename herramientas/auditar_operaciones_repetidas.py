# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Audita fichero a fichero las operaciones repetidas por lenguaje en `src/`.

Guarda el detalle completo en `datos/auditoria_operaciones.db` (SQLite, ignorada en Git)
e imprime un resumen JSON con los mejores candidatos a librerias reciclables.
"""

from __future__ import annotations

import ast
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
DIR_SRC = RAIZ / "src"
RUTA_DB = RAIZ / "datos" / "auditoria_operaciones.db"

PATRONES_PY: dict[str, str] = {
    "json.loads": r"\bjson\.loads\(",
    "json.dumps": r"\bjson\.dumps\(",
    "sqlite3.connect": r"\bsqlite3\.connect\(",
    "conn.execute": r"\.execute\(",
    "subprocess.run": r"\bsubprocess\.run\(",
    "subprocess.Popen": r"\bsubprocess\.Popen\(",
    "urllib.urlopen": r"\burlopen\(",
    "urllib.Request": r"\bRequest\(",
    "read_text": r"\.read_text\(",
    "write_text": r"\.write_text\(",
    "mkdir": r"\.mkdir\(",
    "re.search": r"\bre\.search\(",
    "re.findall": r"\bre\.findall\(",
    "re.sub": r"\bre\.sub\(",
    "re.match": r"\bre\.match\(",
    "threading.Thread": r"\bthreading\.Thread\(",
    "threading.Lock/RLock": r"\bthreading\.R?Lock\(",
    "datetime.now_utc": r"datetime\.now\(timezone\.utc\)",
    "hashlib.sha": r"\bhashlib\.sha(?:256|1)\(",
    "except_Exception": r"\bexcept\s+Exception\b",
    "completar_chat/texto": r"\bcompletar_(?:chat|texto)\(",
}

PATRONES_JS: dict[str, str] = {
    "api()": r"\bapi\(",
    "fetch()": r"\bfetch\(",
    "querySelectorAll()": r"\.querySelectorAll\(",
    "addEventListener()": r"\.addEventListener\(",
    "JSON.parse": r"\bJSON\.parse\(",
    "JSON.stringify": r"\bJSON\.stringify\(",
    "classList.add/remove/toggle": r"\.classList\.(?:add|remove|toggle)\(",
    "setTimeout/setInterval": r"\bset(?:Timeout|Interval)\(",
    "showToast()": r"\bshowToast\(",
    "esc()": r"\besc\(",
    "catch(": r"\bcatch\s*\(",
}


def ejecutar_auditoria(dir_src: Path = DIR_SRC, ruta_db: Path = RUTA_DB) -> dict[str, Any]:
    ruta_db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(ruta_db))
    conn.executescript(
        """
        DROP TABLE IF EXISTS operaciones_archivo;
        DROP TABLE IF EXISTS resumen_operaciones;
        DROP TABLE IF EXISTS archivos_tamano;
        DROP TABLE IF EXISTS funciones_duplicadas;

        CREATE TABLE operaciones_archivo (
            lenguaje TEXT NOT NULL,
            archivo TEXT NOT NULL,
            operacion TEXT NOT NULL,
            veces INTEGER NOT NULL
        );
        CREATE TABLE resumen_operaciones (
            lenguaje TEXT NOT NULL,
            operacion TEXT NOT NULL,
            total_veces INTEGER NOT NULL,
            archivos_afectados INTEGER NOT NULL
        );
        CREATE TABLE archivos_tamano (
            lenguaje TEXT NOT NULL,
            archivo TEXT NOT NULL,
            lineas INTEGER NOT NULL,
            bytes INTEGER NOT NULL
        );
        CREATE TABLE funciones_duplicadas (
            lenguaje TEXT NOT NULL,
            nombre TEXT NOT NULL,
            archivos_count INTEGER NOT NULL,
            archivos TEXT NOT NULL
        );
        """
    )

    totales: Counter[tuple[str, str]] = Counter()
    archivos_por_op: dict[tuple[str, str], set[str]] = defaultdict(set)
    funcs_py: dict[str, set[str]] = defaultdict(set)
    funcs_js: dict[str, set[str]] = defaultdict(set)
    tamanos: list[tuple[str, str, int, int]] = []
    n_archivos = Counter()

    for p in sorted(dir_src.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        suf = p.suffix.lower()
        if suf not in (".py", ".js", ".css", ".html"):
            continue
        leng = suf.lstrip(".")
        rel = str(p.relative_to(RAIZ)).replace("\\", "/")
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        n_archivos[leng] += 1
        lineas = txt.count("\n") + 1
        tamanos.append((leng, rel, lineas, p.stat().st_size))
        conn.execute("INSERT INTO archivos_tamano VALUES (?, ?, ?, ?);", (leng, rel, lineas, p.stat().st_size))

        if leng == "py":
            for op, rx in PATRONES_PY.items():
                cnt = len(re.findall(rx, txt))
                if cnt:
                    conn.execute("INSERT INTO operaciones_archivo VALUES (?, ?, ?, ?);", ("py", rel, op, cnt))
                    totales[("py", op)] += cnt
                    archivos_por_op[("py", op)].add(rel)
            try:
                tree = ast.parse(txt)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if not node.name.startswith("__"):
                            funcs_py[node.name].add(rel)
            except SyntaxError:
                pass
        elif leng == "js":
            for op, rx in PATRONES_JS.items():
                cnt = len(re.findall(rx, txt))
                if cnt:
                    conn.execute("INSERT INTO operaciones_archivo VALUES (?, ?, ?, ?);", ("js", rel, op, cnt))
                    totales[("js", op)] += cnt
                    archivos_por_op[("js", op)].add(rel)
            for m in re.finditer(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([a-zA-Z0-9_$]+)\s*\(", txt, flags=re.MULTILINE):
                funcs_js[m.group(1)].add(rel)

    for (leng, op), total in totales.most_common():
        conn.execute(
            "INSERT INTO resumen_operaciones VALUES (?, ?, ?, ?);",
            (leng, op, int(total), len(archivos_por_op[(leng, op)])),
        )

    dups_py = [(n, sorted(fs)) for n, fs in funcs_py.items() if len(fs) >= 2]
    dups_py.sort(key=lambda x: len(x[1]), reverse=True)
    for n, fs in dups_py:
        conn.execute("INSERT INTO funciones_duplicadas VALUES (?, ?, ?, ?);", ("py", n, len(fs), ", ".join(fs)))

    dups_js = [(n, sorted(fs)) for n, fs in funcs_js.items() if len(fs) >= 2]
    dups_js.sort(key=lambda x: len(x[1]), reverse=True)
    for n, fs in dups_js:
        conn.execute("INSERT INTO funciones_duplicadas VALUES (?, ?, ?, ?);", ("js", n, len(fs), ", ".join(fs)))

    conn.commit()
    conn.close()

    tamanos.sort(key=lambda x: x[2], reverse=True)
    return {
        "ruta_db": str(ruta_db),
        "archivos_por_lenguaje": dict(n_archivos),
        "top_archivos_grandes": [
            {"leng": l, "archivo": a, "lineas": n}
            for l, a, n, _ in tamanos[:12]
        ],
        "top_operaciones_py": [
            {"operacion": op, "total": tot, "archivos": len(archivos_por_op[("py", op)])}
            for (l, op), tot in totales.most_common()
            if l == "py"
        ][:15],
        "top_operaciones_js": [
            {"operacion": op, "total": tot, "archivos": len(archivos_por_op[("js", op)])}
            for (l, op), tot in totales.most_common()
            if l == "js"
        ][:12],
        "top_funciones_duplicadas_py": [
            {"funcion": n, "en_archivos": len(fs)}
            for n, fs in dups_py[:15]
        ],
        "top_funciones_duplicadas_js": [
            {"funcion": n, "en_archivos": len(fs)}
            for n, fs in dups_js[:10]
        ],
    }


if __name__ == "__main__":
    print(json.dumps(ejecutar_auditoria(), indent=2, ensure_ascii=False))
