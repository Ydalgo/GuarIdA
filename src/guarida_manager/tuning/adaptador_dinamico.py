# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Adaptador dinamico de parametros llama-server / llama-bench basado en --help y feedback real."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_FLAG_RE = re.compile(r"(?:^|[\s,])(--?[a-zA-Z][a-zA-Z0-9-]{0,40})(?=$|[\s,=\[<])")


def descubrir_flags_desde_help(texto_help: str) -> dict[str, str]:
    """Extrae TODOS los flags CLI reales desde `--help` de cualquier version de llama-server / llama-bench."""
    encontrados: dict[str, str] = {}
    for linea in (texto_help or "").splitlines():
        s = linea.strip()
        if not s.startswith("-"):
            continue
        # Parte izquierda antes de descripcion larga (2+ espacios)
        partes = re.split(r"\s{2,}", s, maxsplit=1)
        cab = partes[0]
        desc = partes[1].strip() if len(partes) > 1 else ""
        for m in _FLAG_RE.finditer(cab):
            flag = m.group(1)
            encontrados[flag] = desc
    return encontrados


def parsear_memoria_llama_v2(texto_log: str) -> dict[str, float]:
    """Suma memoria real por tipo en logs de llama.cpp (b12xxx..1.2.0-dev, multi-backend Vulkan/CUDA/CPU)."""
    modelo_mb = 0.0
    kv_mb = 0.0
    compute_mb = 0.0
    vram_total_mb = 0.0

    def _a_mb(val_s: str, unit_s: str) -> float:
        v = float(val_s)
        return v * 1024.0 if "g" in unit_s.lower() else v

    for linea in (texto_log or "").splitlines():
        low = linea.lower()
        # Ej: "load_tensors: Vulkan0 model buffer size = 4321.50 MiB"
        m_mod = re.search(r"model buffer size\s*=\s*([\d\.]+)\s*(mib|gib|mb|gb)", low)
        if m_mod:
            mb = _a_mb(m_mod.group(1), m_mod.group(2))
            modelo_mb += mb
            if any(b in low for b in ("vulkan", "cuda", "metal", "rocm", "sycl")):
                vram_total_mb += mb
            continue
        m_kv = re.search(r"kv buffer size\s*=\s*([\d\.]+)\s*(mib|gib|mb|gb)", low)
        if m_kv:
            mb = _a_mb(m_kv.group(1), m_kv.group(2))
            kv_mb += mb
            if any(b in low for b in ("vulkan", "cuda", "metal", "rocm", "sycl")):
                vram_total_mb += mb
            continue
        m_cmp = re.search(r"compute buffer size\s*=\s*([\d\.]+)\s*(mib|gib|mb|gb)", low)
        if m_cmp:
            mb = _a_mb(m_cmp.group(1), m_cmp.group(2))
            compute_mb += mb
            if any(b in low for b in ("vulkan", "cuda", "metal", "rocm", "sycl")):
                vram_total_mb += mb

    total = modelo_mb + kv_mb + compute_mb
    return {
        "mem_modelo_mb": round(modelo_mb, 2),
        "mem_kv_mb": round(kv_mb, 2),
        "mem_compute_mb": round(compute_mb, 2),
        "vram_pico_mb": round(vram_total_mb if vram_total_mb > 0 else total, 2),
        "total_buffers_mb": round(total, 2),
    }


@dataclass
class GestorParametrosDinamico:
    """Construye argumentos seguros desde --help real y descarta en caliente cualquier flag que falle."""

    flags_server: dict[str, str] = field(default_factory=dict)
    flags_bench: dict[str, str] = field(default_factory=dict)
    flags_descartados: set[str] = field(default_factory=set)
    historial_errores: list[dict[str, str]] = field(default_factory=list)

    @classmethod
    def desde_ayudas(cls, help_server: str, help_bench: str = "") -> GestorParametrosDinamico:
        return cls(
            flags_server=descubrir_flags_desde_help(help_server),
            flags_bench=descubrir_flags_desde_help(help_bench),
        )

    def soporta(self, flag: str, *, objetivo: str = "server") -> bool:
        if flag in self.flags_descartados:
            return False
        tabla = self.flags_bench if objetivo == "bench" else self.flags_server
        return flag in tabla

    def descartar_flag_por_error(self, flag: str, motivo: str) -> None:
        """Pone un flag en cuarentena para no volver a intentarlo en el resto del barrido."""
        f = str(flag or "").strip()
        if f:
            self.flags_descartados.add(f)
            self.historial_errores.append({"flag": f, "motivo": str(motivo or "")[:180]})

    def detectar_y_descartar_desde_stderr(self, stderr_log: str) -> list[str]:
        """Detecta flags rechazados por llama-server/llama-bench en logs y los descarta automaticamente."""
        descartados: list[str] = []
        for linea in (stderr_log or "").splitlines():
            low = linea.lower()
            if any(k in low for k in ("unknown argument", "invalid argument", "unrecognized option", "invalid option", "error: invalid")):
                for m in re.finditer(r"(--?[a-zA-Z][a-zA-Z0-9-]{0,40})", linea):
                    fl = m.group(1)
                    if fl not in self.flags_descartados:
                        self.descartar_flag_por_error(fl, linea.strip())
                        descartados.append(fl)
        return descartados

    def filtrar_pares_args(self, pares: list[tuple[str, str | None]], *, objetivo: str = "server") -> list[str]:
        """Filtra una lista de (flag, valor_opcional) conservando solo los soportados y no descartados."""
        cmd: list[str] = []
        for flag, val in pares:
            if not self.soporta(flag, objetivo=objetivo):
                continue
            cmd.append(flag)
            if val is not None:
                cmd.append(str(val))
        return cmd

    def construir_flags_barrido_monousuario(self, *, es_moe: bool = False) -> list[str]:
        """Devuelve flags dinamicos recomendados para barrido limpio: 1 slot (-np 1), telemetria y MoE fit."""
        candidatos: list[tuple[str, str | None]] = []
        # Evita el desperdicio de 4x KV cache (n_slots=4) durante benchmark mono-usuario
        if self.soporta("-np"):
            candidatos.append(("-np", "1"))
        elif self.soporta("--parallel"):
            candidatos.append(("--parallel", "1"))
        # Nivel de detalle suficiente para leer tamanos reales de buffers
        if self.soporta("-lv"):
            candidatos.append(("-lv", "4"))
        elif self.soporta("--verbose"):
            candidatos.append(("--verbose", None))
        if self.soporta("--offline"):
            candidatos.append(("--offline", None))
        if es_moe and self.soporta("--moe-cache-fit"):
            candidatos.append(("--moe-cache-fit", None))
        return self.filtrar_pares_args(candidatos, objetivo="server")


def planificar_ngl_adaptativo(
    *,
    total_capas: int | None,
    vram_o_gtt_gb: float,
    tamano_modelo_gb: float,
    tiene_gpu: bool,
) -> list[int]:
    """Calcula escalones dinamicos de ngl adaptados al numero real de capas del GGUF."""
    if not tiene_gpu:
        return [0]
    capas = int(total_capas) if (total_capas and int(total_capas) > 0) else 40
    if vram_o_gtt_gb <= 0 or tamano_modelo_gb <= 0:
        return sorted({0, max(1, capas // 2), capas})
    ratio = vram_o_gtt_gb / tamano_modelo_gb
    if ratio >= 1.25:
        return sorted({0, capas // 2, capas})
    # Modelo justo o mayor que VRAM/GTT: escalado fino alrededor del estimado
    est = max(1, min(capas, round(capas * min(0.95, ratio * 0.78))))
    candidatos = {0, max(1, est // 2), max(1, int(est * 0.75)), est, min(capas, int(est * 1.15))}
    return sorted(candidatos)


def elegir_mejor_backend_empirico(mediciones: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Elige empiricamente entre CPU, Vulkan y CUDA por tg_tok_s y pp_tok_s sin suposiciones estaticas."""
    validas = [m for m in (mediciones or []) if m.get("ok") and float(m.get("tg_tok_s") or 0.0) > 0.0]
    if not validas:
        return None
    return max(
        validas,
        key=lambda m: (
            0.70 * float(m.get("tg_tok_s") or 0.0) + 0.30 * (float(m.get("pp_tok_s") or 0.0) / 10.0),
            -float(m.get("vram_pico_mb") or 0.0),
        ),
    )


_FLAGS_IMPACTO_RENDIMIENTO = {
    "-fa", "--flash-attn", "-ctk", "--cache-type-k", "-ctv", "--cache-type-v",
    "-fit", "--fit", "--moe-cache-fit", "--moe-cache-mib", "--moe-cache-host-mib",
    "-cmoe", "--cpu-moe", "-ncmoe", "--n-cpu-moe", "-nr", "--no-repack", "-np", "--parallel",
}


def evaluar_necesidad_rebarrido_tras_update(
    perfil_anterior: dict[str, Any] | None,
    *,
    sha256_nuevo: str,
    version_nueva: str,
    help_server_nuevo: str,
) -> dict[str, Any]:
    """Determina tras actualizar llama-server si hace falta repetir barrido global/modelos o si sigue valido."""
    flags_nuevos_map = descubrir_flags_desde_help(help_server_nuevo)
    flags_nuevos_set = set(flags_nuevos_map.keys())

    if not perfil_anterior:
        return {
            "requiere_rebarrido_global": True,
            "requiere_rebarrido_modelos": True,
            "flags_anadidos": sorted(flags_nuevos_set & _FLAGS_IMPACTO_RENDIMIENTO),
            "flags_eliminados": [],
            "motivo": "Sin perfil global previo para este motor/hardware.",
        }

    sha_ant = str(perfil_anterior.get("sha256_binario") or "")
    ver_ant = str(perfil_anterior.get("version_motor") or "")
    if sha_ant == sha256_nuevo:
        return {
            "requiere_rebarrido_global": False,
            "requiere_rebarrido_modelos": False,
            "flags_anadidos": [],
            "flags_eliminados": [],
            "motivo": "Binario idéntico (SHA-256 sin cambios): configuraciones vigentes sin repetir cómputo.",
        }

    import json as _json
    raw_ant = perfil_anterior.get("flags_soportados_json") or "[]"
    flags_ant_set = set(_json.loads(raw_ant)) if isinstance(raw_ant, str) else set(raw_ant)
    anadidos_perf = sorted((flags_nuevos_set - flags_ant_set) & _FLAGS_IMPACTO_RENDIMIENTO)
    eliminados_perf = sorted((flags_ant_set - flags_nuevos_set) & _FLAGS_IMPACTO_RENDIMIENTO)

    cambio_version_mayor = (ver_ant.split(".")[0:2] != str(version_nueva or "").split(".")[0:2])
    req_global = bool(cambio_version_mayor or anadidos_perf or eliminados_perf)
    req_modelos = bool(eliminados_perf or any(f in anadidos_perf for f in ("--moe-cache-fit", "-fit", "--fit", "-fa", "--flash-attn")))

    if not req_global:
        motivo = f"Actualización menor ({ver_ant} -> {version_nueva}) sin cambios en flags de rendimiento: barridos previos reutilizables."
    else:
        motivo = (
            f"Actualización relevante ({ver_ant} -> {version_nueva}): "
            f"+{len(anadidos_perf)} flags nuevos, -{len(eliminados_perf)} eliminados."
        )
    return {
        "requiere_rebarrido_global": req_global,
        "requiere_rebarrido_modelos": req_modelos,
        "flags_anadidos": anadidos_perf,
        "flags_eliminados": eliminados_perf,
        "motivo": motivo,
    }
