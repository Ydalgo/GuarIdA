# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Recalcula scores de modelos generativos cruzando config.db (bench_ejecuciones) y guarida.log."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

RAIZ_REPO = Path(__file__).resolve().parent.parent
SRC_DIR = RAIZ_REPO / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from guarida_manager.downloader.models import CatalogoModelos
from guarida_manager.tuning.scoring import EvaluadorScoring

RE_LOG_TS = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\b")
RE_TEMP_ALERTA = re.compile(r"Temperatura alcanzada:\s*([0-9]+(?:\.[0-9]+)?)")


def parsear_ventanas_termicas(ruta_log: Path) -> list[tuple[float, float, float]]:
    """Extrae ventanas (inicio_epoch, fin_epoch, temp_c) de alertas termicas en guarida.log."""
    if not ruta_log.exists():
        return []
    ventanas: list[tuple[float, float, float]] = []
    alerta_pendiente: Optional[tuple[float, float]] = None
    ultimo_ts: Optional[float] = None

    for linea in ruta_log.read_text(encoding="utf-8", errors="ignore").splitlines():
        m_ts = RE_LOG_TS.match(linea)
        if m_ts:
            try:
                ultimo_ts = datetime.strptime(m_ts.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
            except ValueError:
                pass
        if "ALERTA DE SEGURIDAD TÉRMICA" in linea or "ALERTA DE SEGURIDAD TERMICA" in linea:
            m_t = RE_TEMP_ALERTA.search(linea)
            temp_c = float(m_t.group(1)) if m_t else 82.0
            ts_ini = ultimo_ts or 0.0
            alerta_pendiente = (ts_ini, temp_c)
        elif "Silicio estabilizado" in linea and alerta_pendiente is not None:
            ts_fin = ultimo_ts or (alerta_pendiente[0] + 60.0)
            ventanas.append((alerta_pendiente[0], max(alerta_pendiente[0] + 3.0, ts_fin), alerta_pendiente[1]))
            alerta_pendiente = None

    if alerta_pendiente is not None:
        ventanas.append((alerta_pendiente[0], alerta_pendiente[0] + 120.0, alerta_pendiente[1]))
    return ventanas


def _iso_a_epoch(fecha_iso: Optional[str]) -> Optional[float]:
    if not fecha_iso:
        return None
    try:
        dt = datetime.fromisoformat(str(fecha_iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return None


def _contar_alertas_cercanas(
    inicio_iso: Optional[str],
    fin_iso: Optional[str],
    ventanas: list[tuple[float, float, float]],
    margen_s: float = 180.0,
) -> int:
    t_ini = _iso_a_epoch(inicio_iso)
    t_fin = _iso_a_epoch(fin_iso) or (t_ini + 600.0 if t_ini is not None else None)
    if t_ini is None or t_fin is None:
        return 0
    return sum(1 for v_ini, v_fin, _ in ventanas if v_fin >= (t_ini - margen_s) and v_ini <= (t_fin + margen_s))


def recalcular_desde_registros(
    ruta_db: Path,
    ruta_log: Path,
    aplicar: bool = False,
) -> list[dict[str, Any]]:
    """Recalcula scores generativos desde bench_ejecuciones y reporta impacto termico."""
    if not ruta_db.exists():
        raise FileNotFoundError(f"No existe la base de datos: {ruta_db}")

    ventanas_term = parsear_ventanas_termicas(ruta_log)
    conn = sqlite3.connect(str(ruta_db))
    conn.row_factory = sqlite3.Row
    try:
        filas_opt = conn.execute(
            """
            SELECT modelo_id, hash_hardware, tok_s_medido, precision_pct, score_general, precision_desglose_json
            FROM configuraciones_optimas
            ORDER BY modelo_id;
            """
        ).fetchall()

        informe: list[dict[str, Any]] = []
        for opt in filas_opt:
            mid = str(opt["modelo_id"])
            mod_def = CatalogoModelos.obtener_modelo(mid)
            if opt["precision_pct"] is None and (mod_def and mod_def.categoria == "embeddings"):
                continue

            sesiones_prec = conn.execute(
                """
                SELECT bs.id, bs.inicio, bs.fin, bc.id AS cfg_id
                FROM bench_sesiones bs
                JOIN bench_configs bc ON bc.sesion_id = bs.id
                WHERE bs.modelo_id = ? AND bs.objetivo = 'precision'
                ORDER BY bs.inicio DESC;
                """,
                (mid,),
            ).fetchall()

            if not sesiones_prec:
                continue

            # Evaluar todas las sesiones de precision disponibles y elegir la mas sana/completa
            mejor_cand: Optional[dict[str, Any]] = None
            alertas_totales = 0

            # Velocidad limpia del barrido hardware (equilibrado) si existe
            row_hw_tok = conn.execute(
                """
                SELECT be.tg_tok_s
                FROM bench_sesiones bs
                JOIN bench_configs bc ON bc.sesion_id = bs.id
                JOIN bench_ejecuciones be ON be.config_id = bc.id
                WHERE bs.modelo_id = ? AND bs.objetivo = 'equilibrado'
                  AND be.es_calentamiento = 0 AND be.tg_tok_s > 0
                ORDER BY bs.inicio DESC, be.tg_tok_s DESC
                LIMIT 1;
                """,
                (mid,),
            ).fetchone()
            hw_tok_s = float(row_hw_tok["tg_tok_s"]) if row_hw_tok else 0.0

            for ses in sesiones_prec:
                ej_rows = conn.execute(
                    """
                    SELECT escenario, rep, es_calentamiento, prompt_n, predicted_n,
                           pp_tok_s, tg_tok_s, ttft_ms, latencia_total_ms, exito, calidad_pct
                    FROM bench_ejecuciones
                    WHERE config_id = ?;
                    """,
                    (ses["cfg_id"],),
                ).fetchall()
                if not ej_rows:
                    continue

                alertas_ses = _contar_alertas_cercanas(ses["inicio"], ses["fin"], ventanas_term)
                alertas_totales = max(alertas_totales, alertas_ses)

                ejecuciones = [dict(r) for r in ej_rows]
                # Filtrar timeouts/errores de red si existen repeticiones validas del mismo escenario
                por_escenario: dict[str, list[dict[str, Any]]] = {}
                for ej in ejecuciones:
                    por_escenario.setdefault(str(ej["escenario"]), []).append(ej)

                filtradas: list[dict[str, Any]] = []
                timeouts_descartados = 0
                for esc, lista in por_escenario.items():
                    sanas = [x for x in lista if int(x.get("es_calentamiento") or 0) == 0 and float(x.get("tg_tok_s") or 0.0) > 0.0]
                    if sanas:
                        timeouts_descartados += sum(
                            1 for x in lista
                            if int(x.get("es_calentamiento") or 0) == 0 and float(x.get("tg_tok_s") or 0.0) <= 0.0
                        )
                        filtradas.extend(sanas)
                    else:
                        filtradas.extend(lista)

                resumen = EvaluadorScoring.extraer_metricas_resumen(filtradas)
                prec_nueva = round(float(resumen.get("precision_pct", 0.0)), 1)
                tg_stats = resumen.get("tg_stats") or {}
                ttft_stats = resumen.get("ttft_stats") or {}
                tg_nueva = float(tg_stats.get("mediana") or resumen.get("tg_mediana") or 0.0)
                if hw_tok_s > tg_nueva and alertas_ses > 0:
                    tg_nueva = hw_tok_s
                elif float(opt["tok_s_medido"] or 0.0) > tg_nueva and tg_nueva == 0.0:
                    tg_nueva = float(opt["tok_s_medido"] or 0.0)

                ttft_p50 = float(ttft_stats.get("mediana") or resumen.get("ttft_ms") or 1000.0)
                ttft_p95 = float(ttft_stats.get("p95") or ttft_p50)
                tam_gb = float(mod_def.tamano_gb) if mod_def else 0.0

                dims = EvaluadorScoring.calcular_dimensiones_generativas(
                    precision_pct=prec_nueva,
                    tg_mediana=tg_nueva,
                    ttft_ms=ttft_p50,
                    tamano_gb=tam_gb,
                    ttft_p95_ms=ttft_p95,
                )
                cand = {
                    "score_nuevo": float(dims["score_general"]),
                    "prec_nueva": prec_nueva,
                    "tg_nueva": round(tg_nueva, 2),
                    "dims": dims,
                    "desglose": {
                        **dict(resumen.get("precision_desglose") or {}),
                        "calidad_pct": dims["calidad_pct"],
                        "rendimiento_pct": dims["rendimiento_pct"],
                        "eficiencia_pct": dims["eficiencia_pct"],
                        "umbral_calidad_ok": dims["umbral_calidad_ok"],
                        "tg_p50": round(tg_nueva, 2),
                        "ttft_p50_ms": round(ttft_p50, 1),
                        "ttft_p95_ms": round(ttft_p95, 1),
                        "recalculado_desde_logs": True,
                    },
                    "n_escenarios": len(por_escenario),
                    "n_ejecuciones": len(filtradas),
                    "timeouts_descartados": timeouts_descartados,
                    "alertas_ses": alertas_ses,
                }
                if mejor_cand is None or (cand["score_nuevo"], cand["n_escenarios"]) > (
                    mejor_cand["score_nuevo"],
                    mejor_cand["n_escenarios"],
                ):
                    mejor_cand = cand

            if mejor_cand is None:
                continue

            score_act = float(opt["score_general"] or 0.0)
            prec_act = float(opt["precision_pct"] or 0.0)
            tok_act = float(opt["tok_s_medido"] or 0.0)
            delta = round(mejor_cand["score_nuevo"] - score_act, 1)

            if aplicar:
                conn.execute(
                    """
                    UPDATE configuraciones_optimas
                    SET precision_pct = ?, score_general = ?, tok_s_medido = CASE WHEN ? > 0 THEN ? ELSE tok_s_medido END,
                        precision_desglose_json = ?
                    WHERE modelo_id = ? AND hash_hardware = ?;
                    """,
                    (
                        mejor_cand["prec_nueva"],
                        mejor_cand["score_nuevo"],
                        mejor_cand["tg_nueva"],
                        mejor_cand["tg_nueva"],
                        json.dumps(mejor_cand["desglose"], ensure_ascii=False),
                        mid,
                        opt["hash_hardware"],
                    ),
                )

            informe.append(
                {
                    "modelo_id": mid,
                    "prec_actual": prec_act,
                    "score_actual": score_act,
                    "tok_actual": round(tok_act, 2),
                    "prec_nueva": mejor_cand["prec_nueva"],
                    "score_nuevo": mejor_cand["score_nuevo"],
                    "tok_nuevo": mejor_cand["tg_nueva"],
                    "delta": delta,
                    "alertas_termicas": mejor_cand["alertas_ses"],
                    "timeouts_descartados": mejor_cand["timeouts_descartados"],
                    "escenarios": mejor_cand["n_escenarios"],
                }
            )

        if aplicar:
            conn.commit()
        return informe
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Recalcula scores de GuarIdA desde config.db y guarida.log.")
    parser.add_argument("--db", default=str(RAIZ_REPO / "datos" / "config.db"), help="Ruta a config.db")
    parser.add_argument("--log", default=str(RAIZ_REPO / "datos" / "logs" / "guarida.log"), help="Ruta a guarida.log")
    parser.add_argument("--aplicar", action="store_true", help="Aplica los cambios en configuraciones_optimas")
    args = parser.parse_args()

    informe = recalcular_desde_registros(Path(args.db), Path(args.log), aplicar=bool(args.aplicar))
    print(f"Modelos generativos analizados: {len(informe)} | Modo: {'APLICADO' if args.aplicar else 'SIMULACION (sin escribir)'}")
    print("-" * 108)
    print(f"{'Modelo':<32} {'Actual (P / Sc / t/s)':<24} {'Recalc (P / Sc / t/s)':<24} {'Delta':>7} {'Term/TO':>9}")
    print("-" * 108)
    for row in informe:
        act_str = f"{row['prec_actual']:4.1f}% / {row['score_actual']:4.1f} / {row['tok_actual']:4.1f}"
        new_str = f"{row['prec_nueva']:4.1f}% / {row['score_nuevo']:4.1f} / {row['tok_nuevo']:4.1f}"
        flags = f"T:{row['alertas_termicas']} TO:{row['timeouts_descartados']}"
        print(f"{row['modelo_id']:<32} {act_str:<24} {new_str:<24} {row['delta']:>+7.1f} {flags:>9}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
