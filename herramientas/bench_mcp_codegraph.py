"""Benchmark A/B: exploracion tradicional (lectura completa) vs guarida_explorar (MCP 1-turno)."""

import json
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SRC_DIR = RAIZ / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from guarida_manager.cache import GestorCache
from guarida_manager.mcp.server import ServidorMCPGuarida
from guarida_manager.proyectos import GestorProyectos


def estimar_tokens(texto: str) -> int:
    return max(1, len(texto) // 4) if texto else 0


def ejecutar_benchmark(directorio: Path, consultas: list[str]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        cache = GestorCache(Path(tmp) / "bench_mcp.db")
        gestor = GestorProyectos(gestor_cache=cache)
        proy = gestor.crear_proyecto("BenchCodeGraph", directorio)
        gestor.escanear_e_indexar_proyecto(proy.id)
        mcp = ServidorMCPGuarida(gestor_cache=cache, gestor_proyectos=gestor)

        archivos_texto = {
            str(p.relative_to(directorio)).replace("\\", "/"): p.read_text(encoding="utf-8", errors="ignore")
            for p in directorio.rglob("*.py")
            if p.is_file()
        }

        resultados = []
        for q in consultas:
            t0 = time.perf_counter()
            coincidentes = [
                txt for txt in archivos_texto.values()
                if any(tok in txt.lower() for tok in q.lower().split() if len(tok) > 3)
            ]
            tokens_trad = sum(estimar_tokens(t) for t in coincidentes[:5])
            llamadas_trad = 1 + min(5, len(coincidentes))
            lat_trad_ms = (time.perf_counter() - t0) * 1000.0

            t1 = time.perf_counter()
            resp_mcp = mcp._ejecutar_herramienta(
                "guarida_explorar",
                {"proyecto_id": proy.id, "consulta": q, "top_k": 5},
            )
            lat_mcp_ms = (time.perf_counter() - t1) * 1000.0
            tokens_mcp = estimar_tokens(json.dumps(resp_mcp, ensure_ascii=False))
            ahorro_pct = (
                round((1.0 - tokens_mcp / max(1, tokens_trad)) * 100.0, 1)
                if tokens_trad > 0
                else 0.0
            )
            resultados.append({
                "consulta": q,
                "tradicional": {"llamadas": llamadas_trad, "tokens_est": tokens_trad, "latencia_ms": round(lat_trad_ms, 2)},
                "guarida_explorar": {"llamadas": 1, "tokens_est": tokens_mcp, "latencia_ms": round(lat_mcp_ms, 2)},
                "ahorro_tokens_pct": ahorro_pct,
            })

    return {"directorio": str(directorio), "resultados": resultados}


if __name__ == "__main__":
    objetivo = RAIZ / "src" / "guarida_manager"
    informe = ejecutar_benchmark(
        objetivo,
        [
            "expandir_dependencias_ast_recursivo",
            "buscar_contexto_hibrido",
            "sanitizar_texto",
        ],
    )
    print(json.dumps(informe, indent=2, ensure_ascii=False))
