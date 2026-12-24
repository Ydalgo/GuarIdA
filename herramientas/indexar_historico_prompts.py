# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Indexador completo del historico de prompts, tokens reales y acciones de GuarIdA.

Lee el esquema real de Antigravity `transcript.jsonl` (`USER_INPUT`,
`PLANNER_RESPONSE`, `GENERIC`), extrae:
- Tokens reales facturados/leidos (`input_tokens`, `output_tokens`, `cache_read_tokens`)
- Modelo exacto por paso (`model`)
- Clasificacion fina de comandos y rutas (sin mezclar `python -m unittest` con `py_compile`)
- Tamaño real de salida por paso (`salida_chars`), `exit_code` y `truncated_fields`
- Turnos extra provocados por backgrounding / polling (`manage_task`, `<SYSTEM_MESSAGE>`)

Guarda todo en `datos/historico_prompts_guarida.db` (ignorada en Git).
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
RUTA_DB_DEFECTO = RAIZ_PROYECTO / "datos" / "historico_prompts_guarida.db"
RUTA_BRAIN_DEFECTO = Path.home() / ".gemini" / "antigravity" / "brain"


def _extraer_prompt_usuario(texto: str) -> str:
    m = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", texto, flags=re.DOTALL)
    return m.group(1).strip() if m else texto.strip()


def _es_conversacion_guarida(contenido_crudo: str) -> bool:
    low = contenido_crudo.lower()
    if "escritorio\\\\guarida" in low or "escritorio/guarida" in low or "escritorio\\guarida" in low:
        return True
    return False


def _limpiar_arg(val: Any) -> str:
    s = str(val or "").strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            un = json.loads(s)
            if isinstance(un, str):
                s = un.strip()
        except Exception:
            s = s[1:-1].strip()
    return s


def _clasificar_comando(cmd: str) -> tuple[str, str]:
    """Devuelve (categoria_fina, objetivo_resumido) para un comando shell."""
    c = _limpiar_arg(cmd)
    low = c.lower()
    if not c:
        return "cmd:vacio", ""
    if "unittest" in low:
        m = re.search(r"-p\s+([a-zA-Z0-9_.*]+)", c)
        return "python:unittest", (m.group(1) if m else "discover")
    if "py_compile" in low:
        return "python:py_compile", _extraer_objetivo_corto(c)
    if "node --check" in low:
        return "node:check", _extraer_objetivo_corto(c)
    if re.search(r"\bpython(\.exe)?\s+-c\b", low):
        if "sqlite3" in low:
            return "python_c:sqlite3", "consulta_bd"
        if "json" in low:
            return "python_c:json", "procesamiento_json"
        if "ast" in low:
            return "python_c:ast", "analisis_ast"
        if "re." in low or "select" in low:
            return "python_c:regex_texto", "busqueda_texto"
        return "python_c:otro", c[:60]
    if "select-string" in low or low.startswith("rg ") or low.startswith("grep "):
        for target in ("server.py", "app.js", "styles.css", "index.html", "models.py", "search.py", "docs", "tests"):
            if target in low:
                return f"search:{target}", target
        return "search:otro", c[:60]
    if "get-childitem" in low or low.startswith("dir ") or low.startswith("ls "):
        return "fs:listar", _extraer_objetivo_corto(c)
    if "get-content" in low or "cat " in low:
        if "guarida.log" in low or "llama-server.log" in low:
            return "logs:leer", "logs_guarida"
        return "fs:leer_archivo", _extraer_objetivo_corto(c)
    if low.startswith("git ") or " git " in low:
        m = re.search(r"\bgit\s+(status|diff|add|commit|push|pull|log|checkout|branch|reset|restore|show)\b", low)
        sub = m.group(1) if m else "otro"
        return f"git:{sub}", sub
    if "indexar_historico_prompts.py" in low:
        return "herramienta:indexar_prompts", "indexar_historico_prompts.py"
    if "herramientas" in low:
        return "herramienta:otra", _extraer_objetivo_corto(c)
    return "cmd:otro", c.split()[0][:40]


def _extraer_objetivo_corto(texto: str) -> str:
    m = re.search(r"([a-zA-Z0-9_\-]+\.(?:py|js|css|html|md|json|db|log))", texto)
    return m.group(1) if m else texto[:50]


def _clasificar_ruta_archivo(ruta: str) -> str:
    r = _limpiar_arg(ruta).replace("\\", "/")
    if not r:
        return "sin_ruta"
    partes = r.split("/")
    if len(partes) >= 2:
        return f"{partes[-2]}/{partes[-1]}"
    return partes[-1]


def _inicializar_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DROP TABLE IF EXISTS resumen_patrones;
        DROP TABLE IF EXISTS acciones_herramientas;
        DROP TABLE IF EXISTS turnos_prompt;
        DROP TABLE IF EXISTS conversaciones;

        CREATE TABLE conversaciones (
            conversation_id TEXT PRIMARY KEY,
            primera_fecha TEXT,
            ultima_fecha TEXT,
            total_turnos_usuario INTEGER DEFAULT 0,
            total_wakeups_sistema INTEGER DEFAULT 0,
            total_pasos_planner INTEGER DEFAULT 0,
            total_acciones INTEGER DEFAULT 0,
            total_manage_task INTEGER DEFAULT 0,
            total_errores_cmd INTEGER DEFAULT 0,
            total_truncados INTEGER DEFAULT 0,
            input_tokens_real INTEGER DEFAULT 0,
            output_tokens_real INTEGER DEFAULT 0,
            cache_read_tokens_real INTEGER DEFAULT 0,
            salida_chars_total INTEGER DEFAULT 0,
            modelos_detectados TEXT DEFAULT ''
        );

        CREATE TABLE turnos_prompt (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL,
            timestamp TEXT,
            tipo_origen TEXT NOT NULL,
            modelo TEXT,
            prompt_texto TEXT,
            prompt_chars INTEGER DEFAULT 0,
            num_pasos_planner INTEGER DEFAULT 0,
            num_acciones INTEGER DEFAULT 0,
            input_tokens_real INTEGER DEFAULT 0,
            output_tokens_real INTEGER DEFAULT 0,
            cache_read_tokens_real INTEGER DEFAULT 0,
            salida_chars_total INTEGER DEFAULT 0
        );

        CREATE TABLE acciones_herramientas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL,
            turno_id INTEGER,
            timestamp TEXT,
            modelo TEXT,
            herramienta TEXT NOT NULL,
            categoria_fina TEXT NOT NULL,
            objetivo TEXT,
            resumen TEXT,
            comando_o_ruta TEXT,
            args_chars INTEGER DEFAULT 0,
            salida_chars INTEGER DEFAULT 0,
            exit_code INTEGER,
            truncado INTEGER DEFAULT 0
        );

        CREATE TABLE resumen_patrones (
            categoria_fina TEXT PRIMARY KEY,
            herramienta TEXT NOT NULL,
            veces INTEGER DEFAULT 0,
            salida_chars_total INTEGER DEFAULT 0,
            errores INTEGER DEFAULT 0,
            truncados INTEGER DEFAULT 0
        );

        """
    )


def indexar_historico(
    dir_brain: Path = RUTA_BRAIN_DEFECTO,
    ruta_db: Path = RUTA_DB_DEFECTO,
) -> dict[str, Any]:
    ruta_db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(ruta_db))
    conn.execute("PRAGMA journal_mode=WAL;")
    _inicializar_db(conn)

    total_conv = 0
    total_turnos_usr = 0
    total_wakeups = 0
    total_acciones = 0
    total_in_tok = 0
    total_out_tok = 0
    total_cache_tok = 0
    patrones: Counter[tuple[str, str]] = Counter()
    patrones_chars: Counter[tuple[str, str]] = Counter()
    patrones_err: Counter[tuple[str, str]] = Counter()
    patrones_trunc: Counter[tuple[str, str]] = Counter()

    if dir_brain.is_dir():
        for conv_dir in sorted(dir_brain.iterdir()):
            log_path = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
            try:
                if not log_path.is_file():
                    continue
                contenido_crudo = log_path.read_text(encoding="utf-8", errors="replace")
            except (PermissionError, OSError):
                continue
            if not _es_conversacion_guarida(contenido_crudo):
                continue

            conv_id = conv_dir.name
            total_conv += 1
            modelos: set[str] = set()
            modelo_actual = "desconocido"
            primera_fecha = None
            ultima_fecha = None
            turno_id_actual = None
            conv_turnos_usr = 0
            conv_wakeups = 0
            conv_pasos = 0
            conv_acciones = 0
            conv_manage = 0
            conv_err = 0
            conv_trunc = 0
            conv_in = 0
            conv_out = 0
            conv_cache = 0
            conv_sal_chars = 0
            ultimas_accion_ids: list[tuple[int, str, str]] = []

            for linea in contenido_crudo.splitlines():
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    ev = json.loads(linea)
                except Exception:
                    continue
                if not isinstance(ev, dict):
                    continue

                ts = str(ev.get("created_at") or ev.get("timestamp") or "")
                if ts:
                    primera_fecha = primera_fecha or ts
                    ultima_fecha = ts
                ev_type = str(ev.get("type") or "").upper()

                if ev_type == "USER_INPUT":
                    raw_msg = str(ev.get("content") or "")
                    es_wakeup = "<SYSTEM_MESSAGE>" in raw_msg or "finished with result:" in raw_msg
                    tipo_origen = "wakeup_sistema" if es_wakeup else "usuario"
                    prompt = _extraer_prompt_usuario(raw_msg)
                    cur = conn.execute(
                        """
                        INSERT INTO turnos_prompt (
                            conversation_id, timestamp, tipo_origen, modelo,
                            prompt_texto, prompt_chars
                        ) VALUES (?, ?, ?, ?, ?, ?);
                        """,
                        (conv_id, ts, tipo_origen, modelo_actual, prompt[:4000], len(prompt)),
                    )
                    turno_id_actual = int(cur.lastrowid or 0)
                    if es_wakeup:
                        conv_wakeups += 1
                        total_wakeups += 1
                    else:
                        conv_turnos_usr += 1
                        total_turnos_usr += 1
                    ultimas_accion_ids = []
                    continue

                if ev_type == "PLANNER_RESPONSE":
                    mod = str(ev.get("model") or "").strip()
                    if mod:
                        modelo_actual = mod
                        modelos.add(mod)
                    in_t = int(ev.get("input_tokens") or 0)
                    out_t = int(ev.get("output_tokens") or 0)
                    ca_t = int(ev.get("cache_read_tokens") or 0)
                    conv_pasos += 1
                    conv_in += in_t
                    conv_out += out_t
                    conv_cache += ca_t
                    total_in_tok += in_t
                    total_out_tok += out_t
                    total_cache_tok += ca_t
                    if turno_id_actual:
                        conn.execute(
                            """
                            UPDATE turnos_prompt
                            SET modelo = ?,
                                num_pasos_planner = num_pasos_planner + 1,
                                input_tokens_real = input_tokens_real + ?,
                                output_tokens_real = output_tokens_real + ?,
                                cache_read_tokens_real = cache_read_tokens_real + ?
                            WHERE id = ?;
                            """,
                            (modelo_actual, in_t, out_t, ca_t, turno_id_actual),
                        )

                    ultimas_accion_ids = []
                    for tc in ev.get("tool_calls") or []:
                        if not isinstance(tc, dict):
                            continue
                        t_name = str(tc.get("name") or "desconocida")
                        args = tc.get("arguments") or tc.get("args") or {}
                        if isinstance(args, str):
                            args_txt = args
                            try:
                                args = json.loads(args)
                            except Exception:
                                args = {}
                        else:
                            args_txt = json.dumps(args, ensure_ascii=False)
                        if not isinstance(args, dict):
                            args = {}
                        resumen = _limpiar_arg(args.get("toolSummary"))
                        if t_name == "run_command":
                            cmd_ruta = _limpiar_arg(args.get("CommandLine"))
                            cat_fina, obj = _clasificar_comando(cmd_ruta)
                        elif t_name in ("read_file", "edit_file", "write_file"):
                            cmd_ruta = _limpiar_arg(args.get("Path"))
                            cat_fina = f"{t_name}"
                            obj = _clasificar_ruta_archivo(cmd_ruta)
                        elif t_name == "manage_task":
                            act = _limpiar_arg(args.get("Action")).lower() or "otro"
                            cmd_ruta = act
                            cat_fina = f"manage_task:{act}"
                            obj = act
                            conv_manage += 1
                        else:
                            cmd_ruta = _limpiar_arg(args.get("query") or args.get("focus") or "")
                            cat_fina = t_name
                            obj = cmd_ruta[:50]
                        cur_a = conn.execute(
                            """
                            INSERT INTO acciones_herramientas (
                                conversation_id, turno_id, timestamp, modelo, herramienta,
                                categoria_fina, objetivo, resumen, comando_o_ruta, args_chars
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                            """,
                            (
                                conv_id, turno_id_actual, ts, modelo_actual, t_name,
                                cat_fina, obj, resumen[:300], cmd_ruta[:1000], len(args_txt),
                            ),
                        )
                        acc_id = int(cur_a.lastrowid or 0)
                        ultimas_accion_ids.append((acc_id, t_name, cat_fina))
                        conv_acciones += 1
                        total_acciones += 1
                        patrones[(t_name, cat_fina)] += 1
                        if turno_id_actual:
                            conn.execute(
                                "UPDATE turnos_prompt SET num_acciones = num_acciones + 1 WHERE id = ?;",
                                (turno_id_actual,),
                            )
                    continue

                if ev_type == "GENERIC":
                    out_txt = str(ev.get("content") or "")
                    sal_chars = len(out_txt)
                    exit_code = ev.get("exit_code")
                    truncado = 1 if ev.get("truncated_fields") else 0
                    conv_sal_chars += sal_chars
                    if exit_code not in (None, 0):
                        conv_err += 1
                    if truncado:
                        conv_trunc += 1
                    if turno_id_actual:
                        conn.execute(
                            "UPDATE turnos_prompt SET salida_chars_total = salida_chars_total + ? WHERE id = ?;",
                            (sal_chars, turno_id_actual),
                        )
                    if ultimas_accion_ids:
                        acc_id, t_name, cat_fina = ultimas_accion_ids.pop(0)
                        conn.execute(
                            """
                            UPDATE acciones_herramientas
                            SET salida_chars = ?, exit_code = ?, truncado = ?
                            WHERE id = ?;
                            """,
                            (sal_chars, exit_code, truncado, acc_id),
                        )
                        patrones_chars[(t_name, cat_fina)] += sal_chars
                        if exit_code not in (None, 0):
                            patrones_err[(t_name, cat_fina)] += 1
                        if truncado:
                            patrones_trunc[(t_name, cat_fina)] += 1

            conn.execute(
                """
                INSERT INTO conversaciones (
                    conversation_id, primera_fecha, ultima_fecha, total_turnos_usuario,
                    total_wakeups_sistema, total_pasos_planner, total_acciones,
                    total_manage_task, total_errores_cmd, total_truncados,
                    input_tokens_real, output_tokens_real, cache_read_tokens_real,
                    salida_chars_total, modelos_detectados
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    conv_id, primera_fecha, ultima_fecha, conv_turnos_usr,
                    conv_wakeups, conv_pasos, conv_acciones,
                    conv_manage, conv_err, conv_trunc,
                    conv_in, conv_out, conv_cache,
                    conv_sal_chars, ", ".join(sorted(modelos)),
                ),
            )

    for (t_name, cat_fina), veces in patrones.most_common():
        conn.execute(
            """
            INSERT OR REPLACE INTO resumen_patrones (
                categoria_fina, herramienta, veces, salida_chars_total, errores, truncados
            ) VALUES (?, ?, ?, ?, ?, ?);
            """,
            (
                cat_fina,
                t_name,
                int(veces),
                int(patrones_chars.get((t_name, cat_fina), 0)),
                int(patrones_err.get((t_name, cat_fina), 0)),
                int(patrones_trunc.get((t_name, cat_fina), 0)),
            ),
        )

    conn.commit()
    conn.close()
    return {
        "ruta_db": str(ruta_db),
        "conversaciones_guarida": total_conv,
        "turnos_usuario": total_turnos_usr,
        "wakeups_sistema": total_wakeups,
        "acciones_herramientas": total_acciones,
        "input_tokens_real": total_in_tok,
        "output_tokens_real": total_out_tok,
        "cache_read_tokens_real": total_cache_tok,
        "top_patrones_por_salida": [
            {
                "categoria": cat,
                "herramienta": t,
                "veces": int(patrones[(t, cat)]),
                "salida_chars": int(ch),
                "errores": int(patrones_err.get((t, cat), 0)),
            }
            for (t, cat), ch in patrones_chars.most_common(12)
        ],
    }


if __name__ == "__main__":
    print(json.dumps(indexar_historico(), indent=2, ensure_ascii=False))
