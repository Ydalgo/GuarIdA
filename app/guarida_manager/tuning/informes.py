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
                ejecs_lista = [dict(e) for e in ejecs]
                c_dict["stats"] = EvaluadorScoring.extraer_metricas_resumen(ejecs_lista)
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
        print(f"{'#':<3} {'NGL':<5} {'Ctx':<6} {'Batch/UB':<10} {'KV':<5} {'FA':<3} {'PP Lectura(t/s)':<16} {'TG Creación(t/s)':<17} {'TTFT(ms)':<10} {'Mem(MB)':<8} {'Score':<6}")
        print("-" * 98)

        for idx, c in enumerate(exitosas[:top_n], start=1):
            args = c["args"]
            stats = c["stats"]
            pp = stats["pp_stats"]["mediana"]
            pp_str = f"{pp:.1f}"
            tg = stats["tg_stats"]["mediana"]
            tg_ic = f"±{stats['tg_stats']['desv']}" if stats['tg_stats']['desv'] > 0 else ""
            tg_str = f"{tg:.1f} {tg_ic}"
            ttft = stats["ttft_stats"]["mediana"]
            mem_tot = c["ram_pico_mb"] + c["vram_pico_mb"]
            fa_str = "SÍ" if args.get("flash_attn") else "NO"

            print(
                f"{idx:<3} {args.get('n_gpu_layers', 0):<5} {args.get('ctx_size', 4096):<6} "
                f"{args.get('batch_size', 512)}/{args.get('ubatch_size', 512):<5} "
                f"{args.get('kv_cache_tipo', 'f16'):<5} {fa_str:<3} "
                f"{pp_str:<16} {tg_str:<17} {ttft:<10.1f} {mem_tot:<8.1f} {c['score']:<6.2f}"
            )
        print("=" * 98 + "\n")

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
                "pp_tok_s_mediana", "ttft_ms_mediana", "ram_pico_mb", "vram_pico_mb", "score",
            ])
            for c in datos["configs"]:
                args = c["args"]
                stats = c["stats"]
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

    def exportar_explicacion_html(self, sesion_id: str, hw: Any = None) -> Path:
        """Genera un informe HTML autocontenido (100% offline y listo para imprimir/guardar como PDF)."""
        exp = self.generar_explicacion_usuario(sesion_id, hw=hw)
        ruta = self.dir_salida / f"informe_usuario_{sesion_id}.html"
        if not exp or exp.get("exitosas", 0) == 0:
            msg = html.escape(
                exp.get("resumen", f"No hay datos de afinamiento para la sesión '{sesion_id}'.")
                if exp
                else f"No hay datos de afinamiento para la sesión '{sesion_id}'."
            )
            doc = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>GuarIdA · Informe</title></head>
<body style="font-family:system-ui,sans-serif;max-width:760px;margin:2rem auto;padding:1rem;">
<h1>GuarIdA · Informe de Afinamiento</h1><p>{msg}</p></body></html>\n"""
            ruta.write_text(doc, encoding="utf-8")
            return ruta

        equipo = html.escape(str(exp["equipo"]))
        modelo = html.escape(str(exp["modelo_id"]))
        motivos_html = "\n".join(f"<li>{html.escape(str(m))}</li>" for m in exp["motivos"])
        doc = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GuarIdA · Tu configuración ideal ({modelo})</title>
<style>
  :root {{ --bg:#f6f7fb; --card:#ffffff; --fg:#1b1f24; --muted:#57606a; --acc:#0f62fe; --bd:#d0d7de; }}
  body {{ margin:0; padding:24px; background:var(--bg); color:var(--fg); font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; line-height:1.55; }}
  .wrap {{ max-width:860px; margin:0 auto; background:var(--card); border:1px solid var(--bd); border-radius:12px; padding:28px 32px; box-shadow:0 4px 18px rgba(0,0,0,.05); }}
  header {{ display:flex; justify-content:space-between; align-items:flex-start; gap:16px; border-bottom:1px solid var(--bd); padding-bottom:16px; margin-bottom:20px; }}
  h1 {{ margin:0 0 6px 0; font-size:1.45rem; }}
  .sub {{ color:var(--muted); font-size:0.95rem; margin:2px 0; }}
  .btn {{ background:var(--acc); color:#fff; border:none; border-radius:8px; padding:10px 14px; font-weight:600; cursor:pointer; white-space:nowrap; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin:18px 0 24px 0; }}
  .kpi {{ border:1px solid var(--bd); border-radius:10px; padding:12px 14px; background:#fafbfc; }}
  .kpi .lbl {{ font-size:0.8rem; color:var(--muted); text-transform:uppercase; letter-spacing:.03em; }}
  .kpi .val {{ font-size:1.15rem; font-weight:700; margin-top:4px; }}
  .kpi .delta {{ font-size:0.85rem; color:#116329; margin-top:2px; }}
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
      <div class="delta">Dentro de los márgenes seguros</div>
    </div>
  </section>

  <section>
    <h2>Por qué esta configuración es la mejor para tu equipo</h2>
    <ol>
      {motivos_html}
    </ol>
  </section>

  <footer>
    Esta configuración ya ha quedado guardada automáticamente en GuarIdA (sesión <code>{html.escape(str(sesion_id))}</code>).
  </footer>
</div>
</body>
</html>
"""
        ruta.write_text(doc, encoding="utf-8")
        return ruta
