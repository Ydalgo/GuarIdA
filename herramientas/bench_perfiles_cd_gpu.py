r"""Runner reproducible para Perfiles C (>=8 GB VRAM) y D (>=24 GB VRAM) — IDEA-003.

Uso rapido:
  1. Inspeccionar plan y matriz de experimentos en cualquier equipo:
     .\runtime\python\python.exe herramientas\bench_perfiles_cd_gpu.py --plan
  2. Ejecutar benchmark real en maquina con GPU dedicada NVIDIA/AMD:
     .\runtime\python\python.exe herramientas\bench_perfiles_cd_gpu.py --ejecutar --modelo ruta\modelo.gguf
  3. Convertir un JSON exportado en otro equipo a informe Markdown:
     .\runtime\python\python.exe herramientas\bench_perfiles_cd_gpu.py --ingestar resultados.json --salida-md docs\estudio_inferencia\resultados\perfil_cd.md
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import socket
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
SRC_DIR = RAIZ_PROYECTO / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def clasificar_perfil_gpu(vram_dedicada_gb: float) -> str:
    """Clasifica el equipo segun su VRAM dedicada (Perfil B < 8 GB, C >= 8 GB, D >= 24 GB)."""
    if vram_dedicada_gb >= 24.0:
        return "Perfil_D"
    if vram_dedicada_gb >= 8.0:
        return "Perfil_C"
    return "Perfil_B"


def construir_matriz_experimentos_cd(
    perfil: str,
    tiene_borrador: bool = False,
    es_moe: bool = False,
    ctx_size: int = 8192,
) -> list[dict[str, Any]]:
    """Genera la matriz estandar de experimentos para Perfiles C y D (IDEA-003)."""
    experimentos: list[dict[str, Any]] = [
        {
            "id": "C1_baseline_f16",
            "descripcion": "Linea base GPU dedicada sin Flash Attention y KV f16",
            "n_gpu_layers": 99,
            "ctx_size": ctx_size,
            "flash_attn": False,
            "kv_cache_k": "f16",
            "kv_cache_v": "f16",
            "usa_draft": False,
            "usa_cmoe": False,
        },
        {
            "id": "C2_fa_on_f16",
            "descripcion": "Flash Attention activado (-fa on) con KV f16",
            "n_gpu_layers": 99,
            "ctx_size": ctx_size,
            "flash_attn": True,
            "kv_cache_k": "f16",
            "kv_cache_v": "f16",
            "usa_draft": False,
            "usa_cmoe": False,
        },
        {
            "id": "C3_fa_kv_q8",
            "descripcion": "Flash Attention + KV simetrica q8_0/q8_0",
            "n_gpu_layers": 99,
            "ctx_size": ctx_size,
            "flash_attn": True,
            "kv_cache_k": "q8_0",
            "kv_cache_v": "q8_0",
            "usa_draft": False,
            "usa_cmoe": False,
        },
        {
            "id": "C4_fa_kv_q8_q4",
            "descripcion": "Flash Attention + KV asimetrica q8_0/q4_0 (ahorro VRAM en contexto largo)",
            "n_gpu_layers": 99,
            "ctx_size": ctx_size,
            "flash_attn": True,
            "kv_cache_k": "q8_0",
            "kv_cache_v": "q4_0",
            "usa_draft": False,
            "usa_cmoe": False,
        },
        {
            "id": "C5_fa_kv_q4",
            "descripcion": "Flash Attention + KV q4_0/q4_0 (maxima densidad de contexto)",
            "n_gpu_layers": 99,
            "ctx_size": ctx_size,
            "flash_attn": True,
            "kv_cache_k": "q4_0",
            "kv_cache_v": "q4_0",
            "usa_draft": False,
            "usa_cmoe": False,
        },
    ]

    if tiene_borrador:
        experimentos.append(
            {
                "id": "D1_draft_md",
                "descripcion": "Decodificacion especulativa con borrador (-md 0.5B) + KV q8_0",
                "n_gpu_layers": 99,
                "ctx_size": ctx_size,
                "flash_attn": True,
                "kv_cache_k": "q8_0",
                "kv_cache_v": "q8_0",
                "usa_draft": True,
                "usa_cmoe": False,
            }
        )

    if es_moe or perfil == "Perfil_D":
        experimentos.append(
            {
                "id": "D2_moe_cmoe",
                "descripcion": "Modelo MoE con descarga selectiva de expertos (-cmoe) + KV q8_0",
                "n_gpu_layers": 99,
                "ctx_size": ctx_size,
                "flash_attn": True,
                "kv_cache_k": "q8_0",
                "kv_cache_v": "q8_0",
                "usa_draft": False,
                "usa_cmoe": True,
            }
        )

    return experimentos


def medir_vram_dedicada_actual_mb() -> Optional[float]:
    """Consulta uso actual de VRAM via nvidia-smi o rocm-smi si estan disponibles."""
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            valores = [float(line.strip()) for line in proc.stdout.splitlines() if line.strip()]
            if valores:
                return round(max(valores), 1)
    except Exception:
        pass

    try:
        proc = subprocess.run(
            ["rocm-smi", "--showmeminfo", "vram", "--json"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout)
            usados: list[float] = []
            for card in data.values():
                if isinstance(card, dict):
                    used = card.get("VRAM Total Used Memory (B)")
                    if used is not None:
                        usados.append(float(used) / (1024 * 1024))
            if usados:
                return round(max(usados), 1)
    except Exception:
        pass
    return None


def generar_informe_markdown_cd(datos: dict[str, Any]) -> str:
    """Convierte los resultados JSON del estudio C/D en una tabla Markdown reproducible."""
    hw = datos.get("hardware", {})
    resultados = datos.get("resultados", [])
    base_tg = next((r.get("tg_tok_s") for r in resultados if r.get("id") == "C1_baseline_f16" and r.get("estado") == "ok"), None)

    lineas = [
        "# Resultados Empiricos Perfiles C y D (GPU Dedicada) — IDEA-003",
        "",
        f"- **Fecha:** {datos.get('fecha', dt.datetime.now(dt.timezone.utc).isoformat())}",
        f"- **Perfil clasificado:** `{datos.get('perfil', 'Desconocido')}`",
        f"- **GPU principal:** {hw.get('gpu', 'Desconocida')} (`{hw.get('vram_dedicada_gb', 0.0)} GB VRAM dedicada`)",
        f"- **Modelo evaluado:** `{datos.get('modelo', 'N/A')}`",
        "",
        "| Experimento | Estado | Flash Attn | KV (K/V) | PP (tok/s) | TG (tok/s) | Mejora TG vs C1 | TTFT (ms) | VRAM Pico (MB) |",
        "| :--- | :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in resultados:
        tg = r.get("tg_tok_s")
        pp = r.get("pp_tok_s")
        ttft = r.get("ttft_ms")
        vram = r.get("vram_pico_mb")
        mejora = f"{((tg / base_tg) - 1.0) * 100:+.1f}%" if (tg and base_tg and base_tg > 0) else "-"
        lineas.append(
            f"| `{r.get('id')}` | {r.get('estado', 'pendiente')} | "
            f"{'on' if r.get('flash_attn') else 'off'} | "
            f"`{r.get('kv_cache_k', '-')}/{r.get('kv_cache_v', '-')}` | "
            f"{f'{pp:.1f}' if pp is not None else '-'} | "
            f"{f'{tg:.1f}' if tg is not None else '-'} | "
            f"{mejora} | "
            f"{f'{ttft:.0f}' if ttft is not None else '-'} | "
            f"{f'{vram:.1f}' if vram is not None else '-'} |"
        )
    lineas.append("")
    return "\n".join(lineas)


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _ejecutar_experimento_real(
    exp: dict[str, Any],
    modelo_path: Path,
    binario_path: Path,
    borrador_path: Optional[Path],
    repeticiones: int,
) -> dict[str, Any]:
    from guarida_manager.engine.server import LlamaServerConfig

    puerto = _puerto_libre()
    cfg = LlamaServerConfig(
        modelo_path=modelo_path,
        binario_path=binario_path,
        host="127.0.0.1",
        port=puerto,
        n_gpu_layers=int(exp["n_gpu_layers"]),
        ctx_size=int(exp["ctx_size"]),
        kv_cache_type=str(exp["kv_cache_k"]),
        kv_cache_type_v=str(exp["kv_cache_v"]),
        flash_attn=bool(exp["flash_attn"]),
        model_draft_path=borrador_path if exp.get("usa_draft") and borrador_path else None,
        draft_max=8 if exp.get("usa_draft") and borrador_path else None,
        cpu_moe=bool(exp.get("usa_cmoe", False)),
    )
    cmd = cfg.construir_comando()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    base_url = f"http://127.0.0.1:{puerto}"

    try:
        # Esperar healthcheck
        listo = False
        inicio_wait = time.time()
        while time.time() - inicio_wait < 60.0:
            if proc.poll() is not None:
                return {**exp, "estado": "crash", "error": f"codigo {proc.returncode}"}
            try:
                with urllib.request.urlopen(f"{base_url}/health", timeout=2.0) as resp:
                    if resp.status == 200:
                        listo = True
                        break
            except Exception:
                time.sleep(0.5)
        if not listo:
            return {**exp, "estado": "timeout"}

        pp_vals: list[float] = []
        tg_vals: list[float] = []
        ttft_vals: list[float] = []
        vram_picos: list[float] = []

        prompt_largo = "Explica paso a paso como optimizar una consulta SQL y anade un ejemplo en Python.\n" * 16
        for _ in range(max(1, repeticiones)):
            payload = json.dumps(
                {
                    "messages": [{"role": "user", "content": prompt_largo}],
                    "max_tokens": 128,
                    "temperature": 0.0,
                    "seed": 42,
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                f"{base_url}/v1/chat/completions",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            t0 = time.perf_counter()
            with urllib.request.urlopen(req, timeout=120.0) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            dt_ms = (time.perf_counter() - t0) * 1000.0
            timings = body.get("timings", {})
            if timings.get("prompt_per_second"):
                pp_vals.append(float(timings["prompt_per_second"]))
            if timings.get("predicted_per_second"):
                tg_vals.append(float(timings["predicted_per_second"]))
            ttft_vals.append(float(timings.get("prompt_ms") or dt_ms))
            v_now = medir_vram_dedicada_actual_mb()
            if v_now is not None:
                vram_picos.append(v_now)

        return {
            **exp,
            "estado": "ok",
            "pp_tok_s": round(statistics.median(pp_vals), 2) if pp_vals else None,
            "tg_tok_s": round(statistics.median(tg_vals), 2) if tg_vals else None,
            "ttft_ms": round(statistics.median(ttft_vals), 1) if ttft_vals else None,
            "vram_pico_mb": round(max(vram_picos), 1) if vram_picos else None,
        }
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Runner Perfiles C/D en GPU dedicada (IDEA-003)")
    parser.add_argument("--plan", action="store_true", help="Muestra hardware detectado y matriz C/D sin ejecutar")
    parser.add_argument("--ejecutar", action="store_true", help="Ejecuta la matriz real contra llama-server")
    parser.add_argument("--ingestar", type=str, default="", help="Convierte un JSON exportado a informe Markdown")
    parser.add_argument("--modelo", type=str, default="", help="Ruta al modelo GGUF objetivo")
    parser.add_argument("--binario", type=str, default="", help="Ruta a llama-server (CUDA/ROCm/Vulkan)")
    parser.add_argument("--borrador", type=str, default="", help="Ruta opcional a modelo borrador 0.5B para -md")
    parser.add_argument("--es-moe", action="store_true", help="Incluir prueba -cmoe")
    parser.add_argument("--ctx", type=int, default=8192, help="Contexto objetivo (defecto 8192)")
    parser.add_argument("--repeticiones", type=int, default=3, help="Repeticiones por experimento")
    parser.add_argument("--forzar-perfil", type=str, default="", choices=["", "Perfil_C", "Perfil_D"])
    parser.add_argument("--salida-json", type=str, default="")
    parser.add_argument("--salida-md", type=str, default="")
    args = parser.parse_args(argv)

    if args.ingestar:
        datos = json.loads(Path(args.ingestar).read_text(encoding="utf-8"))
        md = generar_informe_markdown_cd(datos)
        if args.salida_md:
            Path(args.salida_md).parent.mkdir(parents=True, exist_ok=True)
            Path(args.salida_md).write_text(md, encoding="utf-8")
            print(f"[OK] Informe Markdown generado en {args.salida_md}")
        else:
            print(md)
        return 0

    from guarida_manager.hardware import obtener_informacion_hardware, resolver_ruta_binario_llama

    hw = obtener_informacion_hardware()
    vram_dedicada = max((float(getattr(g, "vram_dedicada_gb", 0.0) or 0.0) for g in (hw.gpus or ())), default=0.0)
    perfil = args.forzar_perfil or clasificar_perfil_gpu(vram_dedicada)
    tiene_borrador = bool(args.borrador and Path(args.borrador).is_file())
    matriz = construir_matriz_experimentos_cd(
        perfil=perfil,
        tiene_borrador=tiene_borrador,
        es_moe=args.es_moe,
        ctx_size=args.ctx,
    )

    if args.plan or not args.ejecutar:
        plan = {
            "fecha": dt.datetime.now(dt.timezone.utc).isoformat(),
            "perfil": perfil,
            "hardware": {
                "gpu": hw.nombre_gpu_principal,
                "vram_dedicada_gb": round(vram_dedicada, 2),
                "ram_total_gb": round(hw.ram_total_gb, 2),
            },
            "apto_para_estudio_cd": perfil in ("Perfil_C", "Perfil_D"),
            "experimentos": matriz,
        }
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return 0

    if perfil == "Perfil_B" and not args.forzar_perfil:
        print(
            "[AVISO] No se detecta GPU dedicada >= 8 GB VRAM (Perfil B). "
            "Usa --forzar-perfil Perfil_C o ejecuta en maquina con GPU dedicada.",
            file=sys.stderr,
        )
        return 2

    if not args.modelo or not Path(args.modelo).is_file():
        print("[ERROR] Debes indicar --modelo apuntando a un archivo .gguf valido.", file=sys.stderr)
        return 2

    binario_path = Path(args.binario) if args.binario else resolver_ruta_binario_llama()
    if not binario_path or not binario_path.is_file():
        print("[ERROR] No se encontro binario llama-server. Indicalo con --binario.", file=sys.stderr)
        return 2

    borrador_path = Path(args.borrador) if tiene_borrador else None
    resultados = [
        _ejecutar_experimento_real(exp, Path(args.modelo), binario_path, borrador_path, args.repeticiones)
        for exp in matriz
    ]
    informe = {
        "fecha": dt.datetime.now(dt.timezone.utc).isoformat(),
        "perfil": perfil,
        "modelo": Path(args.modelo).name,
        "hardware": {
            "gpu": hw.nombre_gpu_principal,
            "vram_dedicada_gb": round(vram_dedicada, 2),
            "ram_total_gb": round(hw.ram_total_gb, 2),
        },
        "resultados": resultados,
    }
    if args.salida_json:
        Path(args.salida_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.salida_json).write_text(json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8")
    md = generar_informe_markdown_cd(informe)
    if args.salida_md:
        Path(args.salida_md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.salida_md).write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
