# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Genera un informe JSON compacto a partir de datos/historico_prompts_guarida.db."""

import json
import sqlite3
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_DB = RAIZ / "datos" / "historico_prompts_guarida.db"


def main() -> None:
    conn = sqlite3.connect(str(RUTA_DB))
    out = {
        "modelos": [
            {
                "modelo": r[0],
                "turnos": r[1],
                "input_tok": r[2],
                "output_tok": r[3],
                "cache_read_tok": r[4],
            }
            for r in conn.execute(
                """
                SELECT modelo, COUNT(*), SUM(input_tokens_real),
                       SUM(output_tokens_real), SUM(cache_read_tokens_real)
                FROM turnos_prompt
                GROUP BY modelo
                ORDER BY SUM(input_tokens_real) + SUM(cache_read_tokens_real) DESC
                LIMIT 12;
                """
            )
        ],
        "top_read_file": [
            {"archivo": r[0], "veces": r[1], "salida_chars": r[2]}
            for r in conn.execute(
                """
                SELECT objetivo, COUNT(*), SUM(salida_chars)
                FROM acciones_herramientas
                WHERE herramienta = 'read_file'
                GROUP BY objetivo
                ORDER BY SUM(salida_chars) DESC
                LIMIT 15;
                """
            )
        ],
        "top_unittest": [
            {"patron": r[0], "veces": r[1], "salida_chars": r[2], "errores": r[3]}
            for r in conn.execute(
                """
                SELECT objetivo, COUNT(*), SUM(salida_chars),
                       SUM(CASE WHEN exit_code IS NOT NULL AND exit_code != 0 THEN 1 ELSE 0 END)
                FROM acciones_herramientas
                WHERE categoria_fina = 'python:unittest'
                GROUP BY objetivo
                ORDER BY COUNT(*) DESC
                LIMIT 12;
                """
            )
        ],
        "manage_task": [
            {"accion": r[0], "veces": r[1], "salida_chars": r[2]}
            for r in conn.execute(
                """
                SELECT categoria_fina, COUNT(*), SUM(salida_chars)
                FROM acciones_herramientas
                WHERE herramienta = 'manage_task'
                GROUP BY categoria_fina
                ORDER BY COUNT(*) DESC;
                """
            )
        ],
        "cajones_sastre": [
            {"categoria": r[0], "muestra": r[1], "veces": r[2], "salida_chars": r[3]}
            for r in conn.execute(
                """
                SELECT categoria_fina, SUBSTR(comando_o_ruta, 1, 60), COUNT(*), SUM(salida_chars)
                FROM acciones_herramientas
                WHERE categoria_fina IN ('cmd:otro', 'python_c:otro', 'search:otro', 'git:otro')
                GROUP BY categoria_fina, SUBSTR(comando_o_ruta, 1, 60)
                ORDER BY COUNT(*) DESC
                LIMIT 15;
                """
            )
        ],
    }
    conn.close()
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
