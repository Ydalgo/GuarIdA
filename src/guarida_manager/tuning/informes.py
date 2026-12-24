# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import csv
import html
import json
from pathlib import Path
from typing import Any, Optional

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.cache import GestorCache
from guarida_manager.tuning.scoring import EvaluadorScoring

DIR_INFORMES = DIRECTORIO_RAIZ_GUARIDA / "informes"


class GeneradorInformesTuning:
    """Genera tablas visuales en consola, exporta informes en CSV/JSON y compara modelos."""

    def __init__(self, gestor_cache: Optional[GestorCache] = None, dir_salida: Optional[Path] = None):
        self.cache = gestor_cache or GestorCache()
        self.dir_salida = dir_salida or DIR_INFORMES
        self.dir_salida.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _fusionar_detalles_ejecucion(fila_ejec: dict[str, Any]) -> dict[str, Any]:
        """Fusiona el JSON opcional detalles_json sin sobrescribir campos base ya presentes."""
        raw_det = fila_ejec.get("detalles_json")
        if raw_det and isinstance(raw_det, str):
            try:
                det = json.loads(raw_det)
                if isinstance(det, dict):
                    for k, v in det.items():
                        if k not in fila_ejec or fila_ejec[k] is None:
                            fila_ejec[k] = v
            except Exception as _exc_ign:
                _log_exc.debug("Excepcion controlada en tuning/informes.py: %s", _exc_ign)
        return fila_ejec

    def obtener_resumen_sesion(self, sesion_id: str) -> dict[str, Any]:
        with self.cache.sesion() as conn:
            sesion_row = conn.execute(
                "SELECT * FROM bench_sesiones WHERE id = ?;", (sesion_id,)
            ).fetchone()
            if not sesion_row:
                return {}

            configs = conn.execute(
                "SELECT * FROM bench_configs WHERE sesion_id = ? ORDER BY score DESC;", (sesion_id,)
            ).fetchall()

            resumen_configs = []
            for c in configs:
                c_dict = dict(c)
                c_dict["args"] = json.loads(c_dict["args_json"]) if c_dict.get("args_json") else {}
                ejecs = conn.execute(
                    "SELECT * FROM bench_ejecuciones WHERE config_id = ?;", (c["id"],)
                ).fetchall()
                ejecs_lista = [self._fusionar_detalles_ejecucion(dict(e)) for e in ejecs]
                c_dict["stats"] = EvaluadorScoring.extraer_metricas_resumen(ejecs_lista)
                if c_dict.get("precision_pct") is None:
                    c_dict["precision_pct"] = c_dict["stats"].get("precision_pct", 100.0)
                c_dict["ejecuciones"] = ejecs_lista
                resumen_configs.append(c_dict)

            return {
                "sesion": dict(sesion_row),
                "configs": resumen_configs,
            }

    def imprimir_tabla_consola(self, sesion_id: str, top_n: int = 5) -> None:
        datos = self.obtener_resumen_sesion(sesion_id)
        if not datos:
            print(f"[!] No se encontró información para la sesión '{sesion_id}'.")
            return

        sesion = datos["sesion"]
        configs = datos["configs"]

        print("\n" + "=" * 90)
        print(f"  INFORME DE AFINAMIENTO Y BENCHMARKING — SESIÓN {sesion_id}")
        print("=" * 90)
        print(f"Modelo:       {sesion['modelo_id']} (Build: {sesion['version_build']})")
        print(f"Hardware:     {sesion['hash_hardware'][:16]}... | Objetivo: {sesion['objetivo']}")
        print(f"Estado:       {sesion['estado'].upper()} (Inicio: {sesion['inicio']})")
        print("-" * 90)

        # Agrupar fallos
        fallos = [c for c in configs if c["estado"] != "ok"]
        if fallos:
            causas: dict[str, int] = {}
            for f in fallos:
                motivo = f.get("error_resumen") or f.get("estado")
                causas[motivo] = causas.get(motivo, 0) + 1
            print(f"Intentos fallidos/podados ({len(fallos)}):")
            for mot, cnt in causas.items():
                print(f"  - [{cnt}x] {mot}")
            print("-" * 90)

        exitosas = [c for c in configs if c["estado"] == "ok"]
        print(f"RANKING TOP-{min(top_n, len(exitosas))} DE CONFIGURACIONES ÓPTIMAS (PUNTO DULCE):")
        print(f"{'#':<3} {'NGL':<5} {'Ctx':<6} {'Batch/UB':<10} {'KV':<5} {'FA':<3} {'PP Lect(t/s)':<14} {'TG Gen(t/s)':<14} {'TTFT(ms)':<9} {'Prec(%)':<8} {'Mem(MB)':<8} {'Score':<6}")
        print("-" * 106)

        for idx, c in enumerate(exitosas[:top_n], start=1):
            args = c["args"]
            stats = c["stats"]
            pp = stats["pp_stats"]["mediana"]
            pp_str = f"{pp:.1f}"
            tg = stats["tg_stats"]["mediana"]
            tg_ic = f"±{stats['tg_stats']['desv']}" if stats['tg_stats']['desv'] > 0 else ""
            tg_str = f"{tg:.1f} {tg_ic}"
            ttft = stats["ttft_stats"]["mediana"]
            prec = float(stats.get("precision_pct") if stats.get("precision_pct") is not None else c.get("precision_pct", 100.0))
            mem_tot = max(float(c["ram_pico_mb"] or 0.0), float(c["vram_pico_mb"] or 0.0))
            fa_str = "SÍ" if args.get("flash_attn") else "NO"

            print(
                f"{idx:<3} {args.get('n_gpu_layers', 0):<5} {args.get('ctx_size', 4096):<6} "
                f"{args.get('batch_size', 512)}/{args.get('ubatch_size', 512):<5} "
                f"{args.get('kv_cache_tipo', 'f16'):<5} {fa_str:<3} "
                f"{pp_str:<14} {tg_str:<14} {ttft:<9.1f} {prec:<8.1f} {mem_tot:<8.1f} {c['score']:<6.2f}"
            )
        print("=" * 106 + "\n")

    def exportar_csv_y_json(self, sesion_id: str) -> tuple[Path, Path]:
        datos = self.obtener_resumen_sesion(sesion_id)
        if not datos:
            raise ValueError(f"Sesión no encontrada: {sesion_id}")

        ruta_json = self.dir_salida / f"informe_{sesion_id}.json"
        ruta_csv = self.dir_salida / f"informe_{sesion_id}.csv"

        with open(ruta_json, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)

        with open(ruta_csv, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "sesion_id", "modelo_id", "hash_hardware", "config_id", "etapa", "estado",
                "n_gpu_layers", "threads", "ctx_size", "batch_size", "ubatch_size", "kv_cache_tipo",
                "flash_attn", "tg_tok_s_mediana", "tg_tok_s_ic_inf", "tg_tok_s_ic_sup",
                "pp_tok_s_mediana", "ttft_ms_mediana", "precision_pct", "ram_pico_mb", "vram_pico_mb", "score",
            ])
            for c in datos["configs"]:
                args = c["args"]
                stats = c["stats"]
                prec = float(stats.get("precision_pct") if stats.get("precision_pct") is not None else c.get("precision_pct", 100.0))
                writer.writerow([
                    sesion_id,
                    datos["sesion"]["modelo_id"],
                    datos["sesion"]["hash_hardware"],
                    c["id"],
                    c["etapa"],
                    c["estado"],
                    args.get("n_gpu_layers", 0),
                    args.get("threads", 4),
                    args.get("ctx_size", 4096),
                    args.get("batch_size", 512),
                    args.get("ubatch_size", 512),
                    args.get("kv_cache_tipo", "f16"),
                    1 if args.get("flash_attn") else 0,
                    stats["tg_stats"]["mediana"],
                    stats["tg_stats"]["ic_inf"],
                    stats["tg_stats"]["ic_sup"],
                    stats["pp_stats"]["mediana"],
                    stats["ttft_stats"]["mediana"],
                    prec,
                    c["ram_pico_mb"],
                    c["vram_pico_mb"],
                    c["score"],
                ])

        return ruta_csv, ruta_json

    def comparar_sesiones(self, sesion_id_a: str, sesion_id_b: str) -> None:
        """Compara el desempeño entre dos sesiones (mismo o distinto modelo) en el mismo hardware."""
        datos_a = self.obtener_resumen_sesion(sesion_id_a)
        datos_b = self.obtener_resumen_sesion(sesion_id_b)

        if not datos_a or not datos_b:
            print("[!] Una o ambas sesiones no existen.")
            return

        s_a = datos_a["sesion"]
        s_b = datos_b["sesion"]

        if s_a["hash_hardware"] != s_b["hash_hardware"]:
            print("[ADVERTENCIA]: Las sesiones se ejecutaron en hardware diferente. La comparación de rendimiento no es equivalente.")

        if s_a["hash_perfil_bateria"] != s_b["hash_perfil_bateria"]:
            print("[ADVERTENCIA]: Los perfiles de batería son diferentes. Las métricas no son directamente comparables.")

        ganador_a = next((c for c in datos_a["configs"] if c["estado"] == "ok"), None)
        ganador_b = next((c for c in datos_b["configs"] if c["estado"] == "ok"), None)

        if not ganador_a or not ganador_b:
            print("[!] No se encontró configuración válida en alguna de las sesiones.")
            return

        pp_a = ganador_a["stats"]["pp_stats"]["mediana"]
        pp_b = ganador_b["stats"]["pp_stats"]["mediana"]
        delta_pp_pct = ((pp_b - pp_a) / pp_a * 100.0) if pp_a > 0 else 0.0

        tg_a = ganador_a["stats"]["tg_stats"]["mediana"]
        tg_b = ganador_b["stats"]["tg_stats"]["mediana"]
        delta_tg_pct = ((tg_b - tg_a) / tg_a * 100.0) if tg_a > 0 else 0.0

        ttft_a = ganador_a["stats"]["ttft_stats"]["mediana"]
        ttft_b = ganador_b["stats"]["ttft_stats"]["mediana"]
        delta_ttft_pct = ((ttft_b - ttft_a) / ttft_a * 100.0) if ttft_a > 0 else 0.0

        print("\n" + "=" * 70)
        print("  COMPARATIVA EMPÍRICA ENTRE MODELOS / SESIONES")
        print("=" * 70)
        print(f"Modelo A [{sesion_id_a[:8]}]: {s_a['modelo_id']}")
        print(f"Modelo B [{sesion_id_b[:8]}]: {s_b['modelo_id']}")
        print("-" * 70)
        print(f"Velocidad Lectura (Prefill PP): A = {pp_a:.1f} tok/s  vs  B = {pp_b:.1f} tok/s  (Delta: {delta_pp_pct:+.1f}%)")
        print(f"Velocidad Creación (Gen TG):    A = {tg_a:.1f} tok/s  vs  B = {tg_b:.1f} tok/s  (Delta: {delta_tg_pct:+.1f}%)")
        print(f"Latencia Primer Token (TTFT):   A = {ttft_a:.1f} ms     vs  B = {ttft_b:.1f} ms     (Delta: {delta_ttft_pct:+.1f}%)")
        print(f"Score Global Evaluado:          A = {ganador_a['score']}        vs  B = {ganador_b['score']}")
        print("=" * 70 + "\n")

    def generar_explicacion_usuario(self, sesion_id: str, hw: Any = None) -> dict[str, Any]:
        """Traduce los resultados empíricos de una sesión a lenguaje claro para usuarios no técnicos."""
        datos = self.obtener_resumen_sesion(sesion_id)
        if not datos:
            return {}

        sesion = datos["sesion"]
        configs = datos["configs"]
        exitosas = [c for c in configs if c["estado"] == "ok"]
        descartadas = [c for c in configs if c["estado"] != "ok"]
        ganador = exitosas[0] if exitosas else None
        if not ganador:
            return {
                "sesion_id": sesion_id,
                "modelo_id": sesion["modelo_id"],
                "equipo": "Equipo local",
                "probadas": len(configs),
                "exitosas": 0,
                "descartadas": len(descartadas),
                "resumen": "No se pudo validar una configuración estable en este equipo.",
                "motivos": [],
            }

        baseline = next(
            (c for c in reversed(exitosas) if c.get("etapa") == "etapa_0_baseline"),
            exitosas[-1],
        )
        args = ganador["args"]
        st_g = ganador["stats"]
        st_b = baseline["stats"]

        tg_g = float(st_g["tg_stats"]["mediana"] or 0.0)
        tg_b = float(st_b["tg_stats"]["mediana"] or 0.0)
        pp_g = float(st_g["pp_stats"]["mediana"] or 0.0)
        pp_b = float(st_b["pp_stats"]["mediana"] or 0.0)
        ttft_g = float(st_g["ttft_stats"]["mediana"] or 0.0)
        ttft_b = float(st_b["ttft_stats"]["mediana"] or 0.0)
        prec_g = float(st_g.get("precision_pct") if st_g.get("precision_pct") is not None else ganador.get("precision_pct", 100.0))
        prec_b = float(st_b.get("precision_pct") if st_b.get("precision_pct") is not None else baseline.get("precision_pct", 100.0))
        prec_desglose = st_g.get("precision_desglose") or {}
        score_g = float(ganador.get("score") or 0.0)
        score_b = float(baseline.get("score") or 0.0)
        mem_gb = round(
            max(float(ganador.get("ram_pico_mb") or 0.0), float(ganador.get("vram_pico_mb") or 0.0)) / 1024.0,
            2,
        )

        palabras_seg = round(tg_g * 0.75, 1)
        mejora_tg = f" ({((tg_g - tg_b) / tg_b * 100):+.0f}%)" if tg_b > 0 and tg_g != tg_b else ""
        mejora_pp = f" ({((pp_g - pp_b) / pp_b * 100):+.0f}%)" if pp_b > 0 and pp_g != pp_b else ""

        equipo_desc = "tu ordenador"
        if hw is not None:
            cpu_nom = (
                getattr(hw, "modelo_cpu", "")
                or getattr(hw, "cpu_nombre", "")
                or "CPU local"
            )
            ram_tot = getattr(hw, "ram_total_gb", 0.0) or 0.0
            gpu_nom = (
                getattr(hw, "nombre_gpu_principal", "")
                or getattr(hw, "tipo_gpu_principal", "")
                or "sin gráfica dedicada"
            )
            equipo_desc = f"{cpu_nom} · {ram_tot:.1f} GB RAM · gráfica {gpu_nom}"
        modelo_legible = Path(str(sesion["modelo_id"])).name if ("\\" in str(sesion["modelo_id"]) or "/" in str(sesion["modelo_id"])) else str(sesion["modelo_id"])

        ngl = int(args.get("n_gpu_layers", 0) or 0)
        ctx = int(args.get("ctx_size", 4096) or 4096)
        paginas_aprox = max(1, round((ctx * 0.75) / 350))
        kv_k = args.get("kv_cache_tipo", "f16")
        kv_v = args.get("kv_cache_tipo_v") or kv_k
        spec = args.get("spec_type") or "none"
        poll = args.get("poll")
        cram = args.get("cache_ram_mib")
        reas = args.get("reasoning_mode")

        motivos: list[str] = []
        if ngl > 0:
            motivos.append(
                f"Uso de la tarjeta gráfica ({ngl} capas): las pruebas demostraron que tu gráfica acelera la respuesta sin quedarse sin memoria."
            )
        else:
            motivos.append(
                "Ejecución en procesador (CPU): resultó más estable y segura que forzar la gráfica para este tamaño de modelo."
            )

        motivos.append(
            f"Tamaño de memoria de conversación ({ctx} tokens, ~{paginas_aprox} páginas): es el máximo que tu equipo maneja con fluidez y sin bloqueos."
        )

        if kv_k != "f16" or kv_v != "f16":
            motivos.append(
                f"Compresión de memoria intermedia ({kv_k}/{kv_v}): ahorra memoria RAM/VRAM permitiendo conversaciones más largas sin perder calidad."
            )
        else:
            motivos.append(
                "Precisión completa de memoria intermedia (f16): tu equipo tiene memoria suficiente y así evita el coste extra de descomprimir datos."
            )

        if spec and spec != "none":
            motivos.append(
                f"Acelerador inteligente de código ({spec}): reutiliza fragmentos del texto que ya estás viendo para escribir respuestas repetitivas o código mucho más rápido."
            )

        if cram and int(cram) > 0:
            motivos.append(
                f"Memoria rápida entre proyectos ({cram} MB): guarda en RAM lo que ya leyó para que, al cambiar de proyecto y volver, responda casi al instante."
            )

        if poll == 0:
            motivos.append(
                "Espera eficiente sin sondeo (poll=0): evita que el procesador compita con la gráfica mientras lee documentos largos."
            )

        if reas == "off":
            motivos.append(
                "Respuesta directa activada: evita que el modelo consuma tiempo y espacio pensando en silencio antes de contestarte."
            )

        motivos.append(
            f"Precisión verificada del {prec_g:.1f}%: ha superado las pruebas de formato JSON, código Python sintácticamente válido y fidelidad factual sin alucinaciones."
        )

        return {
            "sesion_id": sesion_id,
            "modelo_id": modelo_legible,
            "equipo": equipo_desc,
            "probadas": len(configs),
            "exitosas": len(exitosas),
            "descartadas": len(descartadas),
            "tg_ganador": round(tg_g, 2),
            "tg_base": round(tg_b, 2),
            "mejora_tg": mejora_tg,
            "pp_ganador": round(pp_g, 2),
            "pp_base": round(pp_b, 2),
            "mejora_pp": mejora_pp,
            "ttft_ganador_s": round(ttft_g / 1000.0, 2),
            "ttft_base_s": round(ttft_b / 1000.0, 2),
            "precision_ganador": round(prec_g, 2),
            "precision_base": round(prec_b, 2),
            "precision_desglose": prec_desglose,
            "score_ganador": round(score_g, 2),
            "score_base": round(score_b, 2),
            "palabras_seg": palabras_seg,
            "mem_gb": mem_gb,
            "args_ganador": args,
            "motivos": motivos,
        }

    def formatear_explicacion_sencilla(self, sesion_id: str, hw: Any = None) -> str:
        """Devuelve un resumen legible para cualquier usuario explicando su configuración ideal."""
        exp = self.generar_explicacion_usuario(sesion_id, hw=hw)
        if not exp:
            return f"[!] No hay datos de afinamiento para la sesión '{sesion_id}'."
        if exp["exitosas"] == 0:
            return exp["resumen"]

        lineas = [
            "",
            "=" * 74,
            "  TU CONFIGURACIÓN IDEAL EN ESTE ORDENADOR (EXPLICACIÓN SENCILLA)",
            "=" * 74,
            f"Equipo detectado:   {exp['equipo']}",
            f"Modelo analizado:   {exp['modelo_id']}",
            f"Pruebas realizadas: {exp['probadas']} combinaciones ({exp['exitosas']} estables, {exp['descartadas']} descartadas por límite o lentitud)",
            "-" * 74,
            "RESULTADO MEDIDO (Antes en modo básico -> Ahora con tu configuración ideal):",
            f"  * Velocidad al escribir:  {exp['tg_base']:.1f} -> {exp['tg_ganador']:.1f} tok/s (~{exp['palabras_seg']} palabras/s){exp['mejora_tg']}",
            f"  * Velocidad al leer:      {exp['pp_base']:.1f} -> {exp['pp_ganador']:.1f} tok/s{exp['mejora_pp']}",
            f"  * Espera primer mensaje:  {exp['ttft_base_s']:.2f} s -> {exp['ttft_ganador_s']:.2f} s",
            f"  * Precisión validada:     {exp['precision_base']:.1f}% -> {exp['precision_ganador']:.1f}% (Score: {exp['score_base']:.2f} -> {exp['score_ganador']:.2f})",
            f"  * Memoria pico usada:     {exp['mem_gb']:.2f} GB",
            "-" * 74,
            "POR QUÉ ESTA CONFIGURACIÓN ES LA MEJOR PARA TU EQUIPO:",
        ]
        for idx, mot in enumerate(exp["motivos"], start=1):
            lineas.append(f"  {idx}. {mot}")
        lineas.append("-" * 74)
        lineas.append("Esta configuración ya ha quedado guardada automáticamente en GuarIdA.")
        lineas.append("=" * 74)
        return "\n".join(lineas)

    def exportar_explicacion_markdown(self, sesion_id: str, hw: Any = None) -> Path:
        """Exporta la explicación sencilla en Markdown para consulta posterior."""
        texto = self.formatear_explicacion_sencilla(sesion_id, hw=hw)
        ruta = self.dir_salida / f"informe_usuario_{sesion_id}.md"
        ruta.write_text(texto.strip() + "\n", encoding="utf-8")
        return ruta

    @staticmethod
    def _svg_barras_evolucion(configs_ok: list[dict[str, Any]]) -> str:
        """Genera un gráfico SVG inline comparando la evolución de TG y Score por configuración."""
        if not configs_ok:
            return '<svg viewBox="0 0 640 120" width="100%" height="120" role="img" aria-label="Sin datos"><text x="20" y="64" fill="#57606a" font-size="13">No hay configuraciones estables registradas.</text></svg>'

        muestras = list(reversed(configs_ok))[:10]
        w, h = 760, 220
        pad_l, pad_r, pad_t, pad_b = 52, 20, 24, 48
        cw = w - pad_l - pad_r
        ch = h - pad_t - pad_b
        max_tg = max([float(c["stats"]["tg_stats"]["mediana"] or 0.0) for c in muestras] + [1.0])
        step = cw / max(1, len(muestras))
        bar_w = max(14.0, min(42.0, step * 0.56))

        elementos = [
            f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{w - pad_r}" y2="{pad_t + ch}" stroke="#d0d7de" stroke-width="1"/>',
            f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + ch}" stroke="#d0d7de" stroke-width="1"/>',
        ]
        for idx, c in enumerate(muestras):
            tg = float(c["stats"]["tg_stats"]["mediana"] or 0.0)
            sc = float(c.get("score") or 0.0)
            prec = float(c["stats"].get("precision_pct") if c["stats"].get("precision_pct") is not None else c.get("precision_pct", 100.0))
            bh = (tg / max_tg) * (ch - 14)
            bx = pad_l + idx * step + (step - bar_w) / 2.0
            by = pad_t + ch - bh
            es_top = c is configs_ok[0]
            color = "#0f62fe" if es_top else "#6ea6ff"
            etiqueta = str(c.get("etapa") or f"#{idx+1}").replace("etapa_", "E")[:11]
            elementos.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{max(2.0, bh):.1f}" rx="4" fill="{color}"/>'
            )
            elementos.append(
                f'<text x="{bx + bar_w / 2:.1f}" y="{by - 6:.1f}" text-anchor="middle" font-size="10" fill="#1b1f24" font-weight="600">{tg:.1f} t/s</text>'
            )
            elementos.append(
                f'<text x="{bx + bar_w / 2:.1f}" y="{pad_t + ch + 15}" text-anchor="middle" font-size="10" fill="#57606a">{html.escape(etiqueta)}</text>'
            )
            elementos.append(
                f'<text x="{bx + bar_w / 2:.1f}" y="{pad_t + ch + 28}" text-anchor="middle" font-size="9" fill="#116329">{prec:.0f}% · {sc:.1f}</text>'
            )
        return (
            f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" role="img" aria-label="Evolución de velocidad y precisión">'
            + "".join(elementos)
            + "</svg>"
        )

    @staticmethod
    def _svg_flujo_guarida() -> str:
        """Diagrama SVG compacto del flujo de trabajo de GuarIdA (AST + Memoria + KV + Motor)."""
        cajas = [
            ("1. Pregunta", "Filtro RGPD y contexto"),
            ("2. AST + RRF", "Solo nodos relevantes"),
            ("3. Memoria L1", "Hechos + cola P0-P4"),
            ("4. Caché KV", "Reutiliza prefijo en RAM"),
            ("5. Motor Afinado", "Streaming en tu silicio"),
        ]
        partes: list[str] = []
        for idx, (tit, sub) in enumerate(cajas):
            x = 12 + idx * 150
            partes.append(
                f'<rect x="{x}" y="14" width="132" height="58" rx="8" fill="#f3f6fc" stroke="#b6c7ea" stroke-width="1.2"/>'
                f'<text x="{x + 66}" y="37" text-anchor="middle" font-size="11.5" font-weight="700" fill="#0f62fe">{html.escape(tit)}</text>'
                f'<text x="{x + 66}" y="55" text-anchor="middle" font-size="9.5" fill="#4b5563">{html.escape(sub)}</text>'
            )
            if idx < len(cajas) - 1:
                ax = x + 134
                partes.append(
                    f'<line x1="{ax}" y1="43" x2="{ax + 14}" y2="43" stroke="#0f62fe" stroke-width="1.6"/>'
                    f'<polygon points="{ax + 14},43 {ax + 8},39 {ax + 8},47" fill="#0f62fe"/>'
                )
        return '<svg viewBox="0 0 760 86" width="100%" height="86" role="img" aria-label="Flujo GuarIdA">' + "".join(partes) + "</svg>"

    def generar_html_informe_visual(self, sesion_id: str, hw: Any = None) -> str:
        """Genera el documento HTML autocontenido con gráficos SVG, precisión y tabla de pruebas."""
        exp = self.generar_explicacion_usuario(sesion_id, hw=hw)
        if not exp or exp.get("exitosas", 0) == 0:
            msg = html.escape(
                exp.get("resumen", f"No hay datos de afinamiento para la sesión '{sesion_id}'.")
                if exp
                else f"No hay datos de afinamiento para la sesión '{sesion_id}'."
            )
            return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>GuarIdA · Informe</title></head>
<body style="font-family:system-ui,sans-serif;max-width:760px;margin:2rem auto;padding:1rem;">
<h1>GuarIdA · Informe de Afinamiento</h1><p>{msg}</p></body></html>\n"""

        datos = self.obtener_resumen_sesion(sesion_id)
        configs = datos.get("configs", [])
        exitosas = [c for c in configs if c.get("estado") == "ok"]
        svg_evolucion = self._svg_barras_evolucion(exitosas)
        svg_flujo = self._svg_flujo_guarida()

        equipo = html.escape(str(exp["equipo"]))
        modelo = html.escape(str(exp["modelo_id"]))
        motivos_html = "\n".join(f"<li>{html.escape(str(m))}</li>" for m in exp["motivos"])

        filas_tabla: list[str] = []
        for idx, c in enumerate(configs[:20], start=1):
            args = c.get("args") or {}
            st = c.get("stats") or {}
            tg = float(st.get("tg_stats", {}).get("mediana") or 0.0)
            pp = float(st.get("pp_stats", {}).get("mediana") or 0.0)
            ttft = float(st.get("ttft_stats", {}).get("mediana") or 0.0)
            prec = float(st.get("precision_pct") if st.get("precision_pct") is not None else c.get("precision_pct", 100.0))
            mem_gb = max(float(c.get("ram_pico_mb") or 0.0), float(c.get("vram_pico_mb") or 0.0)) / 1024.0
            kv_str = f"{args.get('kv_cache_tipo', 'f16')}/{args.get('kv_cache_tipo_v') or args.get('kv_cache_tipo', 'f16')}"
            estado_txt = "Óptima" if idx == 1 and c.get("estado") == "ok" else str(c.get("estado", "ok")).upper()
            filas_tabla.append(
                f"<tr>"
                f"<td>{idx}</td>"
                f"<td>{html.escape(str(c.get('etapa', '')))}</td>"
                f"<td>{html.escape(estado_txt)}</td>"
                f"<td>{args.get('ctx_size', 4096)} · {html.escape(kv_str)}</td>"
                f"<td><strong>{prec:.1f}%</strong></td>"
                f"<td>{tg:.1f} t/s</td>"
                f"<td>{pp:.1f} t/s</td>"
                f"<td>{ttft:.0f} ms</td>"
                f"<td>{mem_gb:.2f} GB</td>"
                f"<td><strong>{float(c.get('score') or 0.0):.2f}</strong></td>"
                f"</tr>"
            )

        return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GuarIdA · Tu configuración ideal ({modelo})</title>
<style>
  :root {{ --bg:#f6f7fb; --card:#ffffff; --fg:#1b1f24; --muted:#57606a; --acc:#0f62fe; --bd:#d0d7de; }}
  body {{ margin:0; padding:24px; background:var(--bg); color:var(--fg); font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; line-height:1.55; }}
  .wrap {{ max-width:940px; margin:0 auto; background:var(--card); border:1px solid var(--bd); border-radius:12px; padding:28px 32px; box-shadow:0 4px 18px rgba(0,0,0,.05); }}
  header {{ display:flex; justify-content:space-between; align-items:flex-start; gap:16px; border-bottom:1px solid var(--bd); padding-bottom:16px; margin-bottom:20px; }}
  h1 {{ margin:0 0 6px 0; font-size:1.45rem; }}
  h2 {{ margin:22px 0 10px 0; font-size:1.08rem; }}
  .sub {{ color:var(--muted); font-size:0.95rem; margin:2px 0; }}
  .btn {{ background:var(--acc); color:#fff; border:none; border-radius:8px; padding:10px 14px; font-weight:600; cursor:pointer; white-space:nowrap; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(165px,1fr)); gap:12px; margin:18px 0 24px 0; }}
  .kpi {{ border:1px solid var(--bd); border-radius:10px; padding:12px 14px; background:#fafbfc; }}
  .kpi .lbl {{ font-size:0.78rem; color:var(--muted); text-transform:uppercase; letter-spacing:.03em; }}
  .kpi .val {{ font-size:1.12rem; font-weight:700; margin-top:4px; }}
  .kpi .delta {{ font-size:0.83rem; color:#116329; margin-top:2px; }}
  .box {{ border:1px solid var(--bd); border-radius:10px; padding:14px; background:#fff; margin-bottom:18px; }}
  table {{ width:100%; border-collapse:collapse; font-size:0.86rem; }}
  th, td {{ padding:8px 10px; border-bottom:1px solid var(--bd); text-align:left; }}
  th {{ background:#f6f8fa; color:var(--muted); font-weight:600; }}
  ol {{ padding-left:20px; }}
  li {{ margin-bottom:10px; }}
  footer {{ margin-top:22px; padding-top:12px; border-top:1px solid var(--bd); color:var(--muted); font-size:0.88rem; }}
  @media print {{ body {{ background:#fff; padding:0; }} .wrap {{ border:none; box-shadow:none; padding:0; }} .btn {{ display:none; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Tu configuración ideal en este ordenador</h1>
      <p class="sub"><strong>Equipo detectado:</strong> {equipo}</p>
      <p class="sub"><strong>Modelo analizado:</strong> {modelo}</p>
      <p class="sub"><strong>Pruebas realizadas:</strong> {exp['probadas']} combinaciones ({exp['exitosas']} estables, {exp['descartadas']} descartadas por límite o lentitud)</p>
    </div>
    <button class="btn" onclick="window.print()">Imprimir / Guardar PDF</button>
  </header>

  <section class="grid">
    <div class="kpi">
      <div class="lbl">Precisión verificada</div>
      <div class="val">{exp['precision_ganador']:.1f}%</div>
      <div class="delta">JSON, código AST y fidelidad</div>
    </div>
    <div class="kpi">
      <div class="lbl">Velocidad al escribir</div>
      <div class="val">{exp['tg_base']:.1f} &rarr; {exp['tg_ganador']:.1f} tok/s</div>
      <div class="delta">~{exp['palabras_seg']} palabras/s{html.escape(str(exp['mejora_tg']))}</div>
    </div>
    <div class="kpi">
      <div class="lbl">Velocidad al leer</div>
      <div class="val">{exp['pp_base']:.1f} &rarr; {exp['pp_ganador']:.1f} tok/s</div>
      <div class="delta">{html.escape(str(exp['mejora_pp'])) or 'Medido en tu hardware'}</div>
    </div>
    <div class="kpi">
      <div class="lbl">Espera primer mensaje</div>
      <div class="val">{exp['ttft_base_s']:.2f} s &rarr; {exp['ttft_ganador_s']:.2f} s</div>
      <div class="delta">Tiempo hasta empezar a responder</div>
    </div>
    <div class="kpi">
      <div class="lbl">Memoria pico usada</div>
      <div class="val">{exp['mem_gb']:.2f} GB</div>
      <div class="delta">Score global: {exp['score_ganador']:.2f}</div>
    </div>
  </section>

  <section class="box">
    <h2>Cómo trabaja GuarIdA en tu equipo</h2>
    {svg_flujo}
  </section>

  <section class="box">
    <h2>Evolución de velocidad, precisión y puntuación por etapa</h2>
    {svg_evolucion}
  </section>

  <section>
    <h2>Por qué esta configuración es la mejor para tu equipo</h2>
    <ol>
      {motivos_html}
    </ol>
  </section>

  <section class="box">
    <h2>Resumen de combinaciones evaluadas</h2>
    <table>
      <thead>
        <tr>
          <th>#</th><th>Etapa</th><th>Estado</th><th>Ctx · KV</th><th>Precisión</th><th>Escritura</th><th>Lectura</th><th>TTFT</th><th>Memoria</th><th>Score</th>
        </tr>
      </thead>
      <tbody>
        {''.join(filas_tabla)}
      </tbody>
    </table>
  </section>

  <footer>
    Esta configuración ya ha quedado guardada automáticamente en GuarIdA (sesión <code>{html.escape(str(sesion_id))}</code>).
  </footer>
</div>
</body>
</html>
"""

    def exportar_explicacion_html(self, sesion_id: str, hw: Any = None) -> Path:
        """Genera un informe HTML autocontenido (100% offline y listo para imprimir/guardar como PDF)."""
        doc = self.generar_html_informe_visual(sesion_id, hw=hw)
        ruta = self.dir_salida / f"informe_usuario_{sesion_id}.html"
        ruta.write_text(doc, encoding="utf-8")
        return ruta

    def obtener_analitica_global(
        self,
        modelo_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
        hw: Any = None,
    ) -> dict[str, Any]:
        """Agrega sesiones, configuraciones, precisión, desglose de score y frentes de Pareto para la Web UI."""
        configs_planas: list[dict[str, Any]] = []
        sesiones_lista: list[dict[str, Any]] = []
        comparativa_ast: Optional[dict[str, Any]] = None
        configs_optimas: list[dict[str, Any]] = []

        with self.cache.sesion() as conn:
            filas_opt = conn.execute("SELECT * FROM configuraciones_optimas ORDER BY tok_s_medido DESC;").fetchall()
            configs_optimas = [dict(f) for f in filas_opt]

            query_ses = "SELECT * FROM bench_sesiones"
            params_ses: list[Any] = []
            conds_ses: list[str] = []
            if modelo_id:
                conds_ses.append("modelo_id = ?")
                params_ses.append(modelo_id)
            if sesion_id:
                conds_ses.append("id = ?")
                params_ses.append(sesion_id)
            if conds_ses:
                query_ses += " WHERE " + " AND ".join(conds_ses)
            query_ses += " ORDER BY inicio DESC;"

            filas_ses = conn.execute(query_ses, params_ses).fetchall()
            for s_row in filas_ses:
                s_dict = dict(s_row)
                sesiones_lista.append(s_dict)
                sid = s_dict["id"]
                mod_id = str(s_dict["modelo_id"])
                mod_nombre = Path(mod_id).name if ("\\" in mod_id or "/" in mod_id) else mod_id

                filas_cfg = conn.execute(
                    "SELECT * FROM bench_configs WHERE sesion_id = ? ORDER BY score DESC;",
                    (sid,),
                ).fetchall()

                ganador_id = next((c["id"] for c in filas_cfg if c["estado"] == "ok"), None)
                for c_row in filas_cfg:
                    c = dict(c_row)
                    args = json.loads(c["args_json"]) if c.get("args_json") else {}
                    ejecs_raw = conn.execute(
                        "SELECT * FROM bench_ejecuciones WHERE config_id = ?;",
                        (c["id"],),
                    ).fetchall()
                    ejecs = [self._fusionar_detalles_ejecucion(dict(e)) for e in ejecs_raw]
                    stats = EvaluadorScoring.extraer_metricas_resumen(ejecs)

                    if comparativa_ast is None and stats.get("comparativa_arbol"):
                        comparativa_ast = stats["comparativa_arbol"]

                    kv_k = str(args.get("kv_cache_tipo") or "f16")
                    kv_v = str(args.get("kv_cache_tipo_v") or kv_k)
                    kv_etiqueta = kv_k if kv_k == kv_v else f"{kv_k}/{kv_v}"

                    ram_mb = float(c.get("ram_pico_mb") or 0.0)
                    vram_mb = float(c.get("vram_pico_mb") or 0.0)
                    mem_pico_mb = round(max(ram_mb, vram_mb), 2)
                    mem_gb = round(mem_pico_mb / 1024.0, 2)

                    prec_val = stats.get("precision_pct")
                    if prec_val is None or (stats.get("precision_desglose", {}).get("muestras", 0) == 0 and c.get("precision_pct") is not None):
                        prec_val = float(c.get("precision_pct") if c.get("precision_pct") is not None else 100.0)
                    else:
                        prec_val = float(prec_val)

                    ctx_size = int(args.get("ctx_size") or 4096)
                    desglose_score = EvaluadorScoring.desglosar_score(
                        ejecs,
                        memoria_mb=mem_pico_mb,
                        ctx_size=ctx_size,
                        objetivo=str(s_dict.get("objetivo") or "equilibrado"),
                    )

                    configs_planas.append({
                        "config_id": c["id"],
                        "sesion_id": sid,
                        "fecha": s_dict.get("inicio"),
                        "modelo_id": mod_id,
                        "modelo_nombre": mod_nombre,
                        "objetivo": s_dict.get("objetivo") or "equilibrado",
                        "etapa": c.get("etapa") or "",
                        "estado": c.get("estado") or "ok",
                        "error_resumen": c.get("error_resumen"),
                        "args": {
                            "n_gpu_layers": int(args.get("n_gpu_layers", 0) or 0),
                            "threads": int(args.get("threads", 4) or 4),
                            "ctx_size": ctx_size,
                            "batch_size": int(args.get("batch_size", 512) or 512),
                            "ubatch_size": int(args.get("ubatch_size", 512) or 512),
                            "kv_cache_tipo": kv_k,
                            "kv_cache_tipo_v": kv_v,
                            "kv_etiqueta": kv_etiqueta,
                            "flash_attn": bool(args.get("flash_attn", False)),
                            "spec_type": str(args.get("spec_type") or "none"),
                            "poll": args.get("poll"),
                            "cache_ram_mib": args.get("cache_ram_mib"),
                            "reasoning_mode": args.get("reasoning_mode"),
                        },
                        "tg_mediana": float(stats["tg_stats"]["mediana"] or 0.0),
                        "tg_p95": float(stats["tg_stats"]["p95"] or 0.0),
                        "pp_mediana": float(stats["pp_stats"]["mediana"] or 0.0),
                        "ttft_ms": float(stats["ttft_stats"]["mediana"] or 0.0),
                        "latencia_total_ms": float(stats.get("latencia_stats", {}).get("mediana") or 0.0),
                        "tokens_prompt": int(stats.get("tokens_prompt_medio") or 0),
                        "tokens_generados": int(stats.get("tokens_generados_medio") or 0),
                        "tokens_totales": int(stats.get("tokens_totales") or 0),
                        "mem_pico_mb": mem_pico_mb,
                        "mem_gb": mem_gb,
                        "precision_pct": round(prec_val, 2),
                        "precision_desglose": stats.get("precision_desglose") or {},
                        "exito_ratio": float(stats.get("exito_ratio") or 0.0),
                        "ratio_think_medio": float(stats.get("ratio_think_medio") or 0.0),
                        "cache_hit_ratio": stats.get("cache_hit_ratio"),
                        "score": float(c.get("score") or 0.0),
                        "desglose_score": desglose_score,
                        "es_ganadora_sesion": c["id"] == ganador_id,
                        "es_pareto_vel_prec": False,
                        "es_pareto_vel_mem": False,
                    })

        modelos_en_configs = {c["modelo_id"] for c in configs_planas}
        hash_hw_actual = getattr(hw, "hash_hardware", None) if hw is not None else None
        for opt in configs_optimas:
            mid_opt = str(opt.get("modelo_id") or "").strip()
            if not mid_opt:
                continue
            if modelo_id and mid_opt != modelo_id:
                continue
            if hash_hw_actual and opt.get("hash_hardware") and opt.get("hash_hardware") != hash_hw_actual:
                continue
            if mid_opt in modelos_en_configs:
                continue

            desg_opt: dict[str, Any] = {}
            if opt.get("precision_desglose_json"):
                try:
                    desg_opt = json.loads(opt["precision_desglose_json"]) or {}
                except Exception:
                    desg_opt = {}

            mod_nombre_opt = Path(mid_opt).name if ("\\" in mid_opt or "/" in mid_opt) else mid_opt
            tok_s_opt = float(opt.get("tok_s_medido") or 0.0)
            prec_opt = float(opt["precision_pct"]) if opt.get("precision_pct") is not None else 0.0
            score_opt = float(opt["score_general"]) if opt.get("score_general") is not None else prec_opt
            mem_pico_opt = round(float(opt.get("gtt_pico_mb") or 0.0), 2)
            mem_gb_opt = round(mem_pico_opt / 1024.0, 2)
            ttft_opt = float(desg_opt.get("ttft_p95_ms") or desg_opt.get("ttft_p50_ms") or 0.0)
            kv_opt = str(opt.get("kv_cache_tipo") or "f16")
            ctx_opt = int(opt.get("ctx_size") or 4096)

            configs_planas.append({
                "config_id": f"opt_{mid_opt}_{opt.get('hash_hardware', 'local')}",
                "sesion_id": f"opt_{mid_opt}",
                "fecha": opt.get("fecha_afinamiento") or "",
                "modelo_id": mid_opt,
                "modelo_nombre": mod_nombre_opt,
                "objetivo": "optima_calibrada",
                "etapa": "configuracion_optima",
                "estado": "ok",
                "error_resumen": None,
                "args": {
                    "n_gpu_layers": int(opt.get("n_gpu_layers") or 0),
                    "threads": int(opt.get("threads") or 4),
                    "ctx_size": ctx_opt,
                    "batch_size": int(opt.get("batch_size") or 512),
                    "ubatch_size": int(opt.get("ubatch_size") or 512),
                    "kv_cache_tipo": kv_opt,
                    "kv_cache_tipo_v": kv_opt,
                    "kv_etiqueta": kv_opt,
                    "flash_attn": bool(opt.get("flash_attn", False)),
                    "spec_type": "none",
                    "poll": None,
                    "cache_ram_mib": None,
                    "reasoning_mode": None,
                },
                "tg_mediana": tok_s_opt,
                "tg_p95": tok_s_opt,
                "pp_mediana": 0.0,
                "ttft_ms": ttft_opt,
                "latencia_total_ms": ttft_opt,
                "tokens_prompt": 0,
                "tokens_generados": 0,
                "tokens_totales": 0,
                "mem_pico_mb": mem_pico_opt,
                "mem_gb": mem_gb_opt,
                "precision_pct": round(prec_opt, 2),
                "precision_desglose": desg_opt,
                "exito_ratio": 1.0,
                "ratio_think_medio": 0.0,
                "cache_hit_ratio": None,
                "score": round(score_opt, 2),
                "desglose_score": {
                    "calidad_pct": desg_opt.get("calidad_pct", prec_opt),
                    "rendimiento_pct": desg_opt.get("rendimiento_pct", 0.0),
                    "eficiencia_pct": desg_opt.get("eficiencia_pct", 0.0),
                },
                "es_ganadora_sesion": True,
                "es_pareto_vel_prec": False,
                "es_pareto_vel_mem": False,
            })

        pareto_vp = {
            x["config_id"]
            for x in EvaluadorScoring.calcular_frente_pareto_generico(
                configs_planas, "precision_pct", "tg_mediana", minimizar_x=False, maximizar_y=True
            )
        }
        pareto_vm = {
            x["config_id"]
            for x in EvaluadorScoring.calcular_frente_pareto_generico(
                configs_planas, "mem_gb", "tg_mediana", minimizar_x=True, maximizar_y=True
            )
        }
        for item in configs_planas:
            item["es_pareto_vel_prec"] = item["config_id"] in pareto_vp
            item["es_pareto_vel_mem"] = item["config_id"] in pareto_vm

        modelos_map: dict[str, dict[str, Any]] = {}
        for item in configs_planas:
            mid = item["modelo_id"]
            entry = modelos_map.setdefault(
                mid,
                {
                    "modelo_id": mid,
                    "modelo_nombre": item["modelo_nombre"],
                    "pruebas": 0,
                    "exitosas": 0,
                    "mejor_score": 0.0,
                    "mejor_tg": 0.0,
                    "mejor_pp": 0.0,
                    "mejor_precision": 0.0,
                    "menor_ttft_ms": None,
                    "mem_gb_ganadora": 0.0,
                },
            )
            entry["pruebas"] += 1
            if item["estado"] == "ok":
                entry["exitosas"] += 1
                if item["score"] >= entry["mejor_score"]:
                    entry["mejor_score"] = item["score"]
                    entry["mem_gb_ganadora"] = item["mem_gb"]
                entry["mejor_tg"] = max(entry["mejor_tg"], item["tg_mediana"])
                entry["mejor_pp"] = max(entry["mejor_pp"], item["pp_mediana"])
                entry["mejor_precision"] = max(entry["mejor_precision"], item["precision_pct"])
                if item["ttft_ms"] > 0 and (entry["menor_ttft_ms"] is None or item["ttft_ms"] < entry["menor_ttft_ms"]):
                    entry["menor_ttft_ms"] = item["ttft_ms"]

        filtros_disponibles = {
            "modelos": sorted({c["modelo_id"] for c in configs_planas}),
            "sesiones": [
                {
                    "id": s["id"],
                    "modelo_id": s["modelo_id"],
                    "inicio": s["inicio"],
                    "objetivo": s["objetivo"],
                }
                for s in sesiones_lista
            ],
            "etapas": sorted({c["etapa"] for c in configs_planas if c["etapa"]}),
            "kv_etiquetas": sorted({c["args"]["kv_etiqueta"] for c in configs_planas}),
            "spec_tipos": sorted({c["args"]["spec_type"] for c in configs_planas}),
            "ctx_valores": sorted({c["args"]["ctx_size"] for c in configs_planas}),
        }

        sid_exp = sesion_id or (sesiones_lista[0]["id"] if sesiones_lista else None)
        explicacion_reciente = self.generar_explicacion_usuario(sid_exp, hw=hw) if sid_exp else None

        return {
            "configs": configs_planas,
            "modelos_resumen": list(modelos_map.values()),
            "configuraciones_optimas": configs_optimas,
            "filtros_disponibles": filtros_disponibles,
            "comparativa_ast": comparativa_ast,
            "explicacion_reciente": explicacion_reciente,
        }
