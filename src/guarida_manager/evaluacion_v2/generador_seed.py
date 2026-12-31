# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Generadores procedimentales por seed (texto no repetitivo, entidades, PNG y WAV 100% offline)."""

from __future__ import annotations

import io
import math
import random
import struct
import wave
import zlib
from typing import Any

_PREFIJOS_NODO = ("altair", "boreal", "cobalto", "delfin", "equinox", "fenix", "granito", "helio", "indio", "jade", "kripton", "lumen")
_SECTORES = ("finanzas", "logistica", "clinica", "energia", "telemetria", "auditoria", "archivos", "inventario", "almacen", "red")
_ACCIONES = ("sincronizo", "valido", "comprimio", "migro", "reviso", "recalculo", "sello", "indexo")
_COMPONENTES = ("colas_batch", "esquema_sql", "puente_ipc", "cache_bloques", "planificador", "visor_ast", "gestor_claves", "filtro_pii")
_CIUDADES = ("Bilbao", "Zaragoza", "Malaga", "Vigo", "Oviedo", "Valencia", "Granada", "Murcia", "Gijon", "Burgos")


def generar_entidades_seed(seed: int) -> dict[str, Any]:
    """Genera nombres, codigos, fechas, puertos y cifras unicas imposibles de memorizar."""
    rng = random.Random(int(seed))
    nodo = f"{rng.choice(_PREFIJOS_NODO)}-{rng.randint(10, 99)}"
    codigo = f"{rng.choice(('KRN', 'VLT', 'NDO', 'ZTA', 'MTR'))}-{rng.randint(1000, 9999)}"
    puerto = rng.randint(4100, 9899)
    puerto_viejo = puerto - rng.randint(100, 400)
    anio = rng.randint(2026, 2031)
    mes = rng.randint(1, 12)
    dia = rng.randint(1, 27)
    ciudad = rng.choice(_CIUDADES)
    sector = rng.choice(_SECTORES)
    return {
        "nodo": nodo,
        "codigo": codigo,
        "puerto": puerto,
        "puerto_viejo": puerto_viejo,
        "fecha": f"{anio:04d}-{mes:02d}-{dia:02d}",
        "ciudad": ciudad,
        "sector": sector,
        "cantidad": rng.randint(17, 483),
        "porcentaje": rng.randint(12, 79),
    }


def generar_ruido_semantico_unico(seed: int, n_parrafos: int) -> list[str]:
    """Genera parrafos tecnicos distintos entre si (NUNCA repite la misma frase en bucle)."""
    rng = random.Random(int(seed) + 7919)
    parrafos: list[str] = []
    for idx in range(max(1, int(n_parrafos))):
        n1 = f"{rng.choice(_PREFIJOS_NODO)}-{rng.randint(100, 999)}"
        sec = rng.choice(_SECTORES)
        acc = rng.choice(_ACCIONES)
        comp = rng.choice(_COMPONENTES)
        ciu = rng.choice(_CIUDADES)
        ms = rng.randint(11, 890)
        kb = rng.randint(64, 8192)
        ver = f"{rng.randint(1, 7)}.{rng.randint(0, 14)}.{rng.randint(0, 9)}"
        parrafos.append(
            f"[REG-{idx + 1:04d}] En la sede de {ciu}, el servicio {n1} ({sec}) {acc} el modulo "
            f"{comp} v{ver} con latencia media de {ms} ms y bloque temporal de {kb} KiB sin alertas."
        )
    return parrafos


def generar_png_cuadrantes_seed(
    seed: int,
    *,
    width: int = 128,
    height: int = 128,
) -> tuple[bytes, dict[str, Any]]:
    """Genera una imagen PNG valida (100% stdlib, cero PIL) con 4 cuadrantes de colores conocidos."""
    paleta = {
        "rojo": (220, 40, 40),
        "verde": (35, 175, 75),
        "azul": (40, 95, 225),
        "amarillo": (235, 200, 35),
        "violeta": (145, 65, 210),
        "cian": (25, 185, 205),
    }
    rng = random.Random(int(seed) + 31337)
    colores_elegidos = rng.sample(list(paleta.keys()), 4)
    cuadrantes = {
        "arriba_izquierda": colores_elegidos[0],
        "arriba_derecha": colores_elegidos[1],
        "abajo_izquierda": colores_elegidos[2],
        "abajo_derecha": colores_elegidos[3],
    }

    w, h = max(16, int(width)), max(16, int(height))
    mitad_x, mitad_y = w // 2, h // 2
    filas = bytearray()
    for y in range(h):
        filas.append(0)  # filtro PNG None
        for x in range(w):
            if y < mitad_y:
                cname = cuadrantes["arriba_izquierda"] if x < mitad_x else cuadrantes["arriba_derecha"]
            else:
                cname = cuadrantes["abajo_izquierda"] if x < mitad_x else cuadrantes["abajo_derecha"]
            r, g, b = paleta[cname]
            filas.extend((r, g, b))

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)  # RGB 8-bit
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(bytes(filas), level=6))
        + _chunk(b"IEND", b"")
    )
    return png_bytes, {"width": w, "height": h, "cuadrantes": cuadrantes}


def generar_wav_sintetico_seed(
    seed: int,
    *,
    duracion_s: float = 1.0,
    sample_rate: int = 16000,
    modo: str = "tono_ruido",
    snr_db: float = 20.0,
    bpm: int = 120,
) -> tuple[bytes, dict[str, Any]]:
    """Genera audio WAV PCM 16-bit (100% stdlib) para tests de ASR (silencio/ruido), sonido y musica."""
    rng = random.Random(int(seed) + 5151)
    sr = max(8000, int(sample_rate))
    n_samples = max(1, int(round(float(duracion_s) * sr)))
    freq = rng.choice((220.0, 330.0, 440.0, 523.25))
    muestras = bytearray()

    ruido_amp = 0.35 / (10.0 ** (float(snr_db) / 20.0)) if modo == "tono_ruido" else 0.0
    paso_pulso = max(1, int(sr * (60.0 / max(40, int(bpm)))))

    for i in range(n_samples):
        if modo == "silencio":
            val = 0.0
        elif modo == "pulso_bpm":
            pos_en_pulso = i % paso_pulso
            env = math.exp(-pos_en_pulso / (sr * 0.03))
            val = 0.65 * env * math.sin(2.0 * math.pi * freq * (i / sr))
        else:
            val = 0.35 * math.sin(2.0 * math.pi * freq * (i / sr)) + rng.uniform(-ruido_amp, ruido_amp)
        clamped = max(-1.0, min(1.0, val))
        muestras.extend(struct.pack("<h", int(clamped * 32767)))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(muestras))
    return buf.getvalue(), {
        "duracion_s": round(n_samples / sr, 3),
        "sample_rate": sr,
        "modo": modo,
        "freq_hz": freq,
        "bpm": bpm if modo == "pulso_bpm" else None,
        "snr_db": snr_db if modo == "tono_ruido" else None,
    }
