# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Clasificador preventivo de modelos sin cargar pesos (cabecera GGUF + catalogo + heuristicas)."""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

# Tipos de valor GGUF segun especificacion v2/v3
_GGUF_TYPE_UINT8 = 0
_GGUF_TYPE_INT8 = 1
_GGUF_TYPE_UINT16 = 2
_GGUF_TYPE_INT16 = 3
_GGUF_TYPE_UINT32 = 4
_GGUF_TYPE_INT32 = 5
_GGUF_TYPE_FLOAT32 = 6
_GGUF_TYPE_BOOL = 7
_GGUF_TYPE_STRING = 8
_GGUF_TYPE_ARRAY = 9
_GGUF_TYPE_UINT64 = 10
_GGUF_TYPE_INT64 = 11
_GGUF_TYPE_FLOAT64 = 12

_SCALAR_SIZES = {
    _GGUF_TYPE_UINT8: 1,
    _GGUF_TYPE_INT8: 1,
    _GGUF_TYPE_UINT16: 2,
    _GGUF_TYPE_INT16: 2,
    _GGUF_TYPE_UINT32: 4,
    _GGUF_TYPE_INT32: 4,
    _GGUF_TYPE_FLOAT32: 4,
    _GGUF_TYPE_BOOL: 1,
    _GGUF_TYPE_UINT64: 8,
    _GGUF_TYPE_INT64: 8,
    _GGUF_TYPE_FLOAT64: 8,
}

# Arquitecturas que el build actual de llama-server NO puede cargar como LLM de texto
ARQUITECTURAS_NO_LLAMA = {
    "asr": ("asr", "asr-dedicado", "Arquitectura de audio/ASR no soportada por llama-server."),
    "whisper": ("asr", "asr-dedicado", "Arquitectura Whisper/ASR: usar motor ASR dedicado."),
    "deepseekocr": ("ocr", "ocr-dedicado", "Arquitectura 'deepseekocr' no soportada por llama-server."),
    "mllama": ("vision_vl", "llama-mllama", "Arquitectura 'mllama' no soportada por el llama-server actual."),
    "sd": ("difusion", "stable-diffusion-cpp", "Arquitectura de difusion/imagen: usar stable-diffusion.cpp."),
    "flux": ("difusion", "stable-diffusion-cpp", "Arquitectura FLUX/imagen: usar stable-diffusion.cpp."),
}

ARQUITECTURAS_VL_HIBRIDAS = {
    "llava",
    "qwen2vl",
    "qwen25vl",
    "qwen3vl",
    "clip",
    "moondream",
    "mllama",
    "gemma3",
    "gemma3n",
    "granite",
    "granitehybrid",
    "pixtral",
    "minicpmv",
    "lfm2vl",
    "lfm3vl",
}

_PARAMS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[bB]\b")


def _leer_str(f: Any, max_len: int = 4096) -> str:
    raw_len = f.read(8)
    if len(raw_len) < 8:
        raise ValueError("EOF leyendo longitud de string GGUF.")
    (n,) = struct.unpack("<Q", raw_len)
    if n > max_len:
        # Salta strings enormes (p. ej. listas de vocabulario) sin consumir RAM
        f.seek(n, 1)
        return ""
    return f.read(n).decode("utf-8", errors="replace")


def _saltar_valor(f: Any, vtype: int) -> None:
    if vtype in _SCALAR_SIZES:
        f.seek(_SCALAR_SIZES[vtype], 1)
        return
    if vtype == _GGUF_TYPE_STRING:
        raw_len = f.read(8)
        if len(raw_len) < 8:
            raise ValueError("EOF saltando string GGUF.")
        (n,) = struct.unpack("<Q", raw_len)
        f.seek(n, 1)
        return
    if vtype == _GGUF_TYPE_ARRAY:
        head = f.read(12)
        if len(head) < 12:
            raise ValueError("EOF saltando array GGUF.")
        elem_type, count = struct.unpack("<IQ", head)
        if elem_type in _SCALAR_SIZES:
            f.seek(count * _SCALAR_SIZES[elem_type], 1)
            return
        # Evita recorrer arrays gigantes de tokens
        if count > 2048:
            raise StopIteration("Array grande alcanzado; cabecera esencial ya leida.")
        for _ in range(count):
            _saltar_valor(f, elem_type)
        return
    raise ValueError(f"Tipo metadato GGUF desconocido: {vtype}")


def inspeccionar_cabecera_gguf(ruta: Path | str, *, max_kv: int = 80) -> dict[str, Any]:
    """Lee unicamente la cabecera de metadatos GGUF sin cargar tensores en memoria."""
    p = Path(ruta)
    if not p.is_file():
        return {"ok": False, "error": "Fichero no encontrado."}
    info: dict[str, Any] = {"ok": False, "tamano_gb": round(p.stat().st_size / (1024**3), 2)}
    try:
        with p.open("rb") as f:
            magic = f.read(4)
            if magic != b"GGUF":
                return {**info, "error": "No es un archivo GGUF valido (magic incorrecto)."}
            header = f.read(20)
            if len(header) < 20:
                return {**info, "error": "Cabecera GGUF truncada."}
            version, tensor_count, kv_count = struct.unpack("<IQQ", header)
            info.update(
                {
                    "ok": True,
                    "version": int(version),
                    "tensor_count": int(tensor_count),
                    "kv_count": int(kv_count),
                }
            )
            claves_interes = {
                "general.architecture",
                "general.name",
                "general.type",
                "general.file_type",
                "general.quantization_version",
                "general.size_label",
                "tokenizer.ggml.model",
            }
            meta: dict[str, Any] = {}
            context_length_val: int | None = None
            for _ in range(min(int(kv_count), max_kv)):
                key = _leer_str(f, max_len=256)
                raw_t = f.read(4)
                if len(raw_t) < 4:
                    break
                (vtype,) = struct.unpack("<I", raw_t)
                if key in claves_interes and vtype == _GGUF_TYPE_STRING:
                    meta[key] = _leer_str(f, max_len=512)
                elif (key in claves_interes or key.endswith(".context_length")) and vtype in (
                    _GGUF_TYPE_UINT32,
                    _GGUF_TYPE_INT32,
                    _GGUF_TYPE_UINT64,
                ):
                    if vtype == _GGUF_TYPE_UINT64:
                        val_num = struct.unpack("<Q", f.read(8))[0]
                    else:
                        fmt = "<I" if vtype == _GGUF_TYPE_UINT32 else "<i"
                        val_num = struct.unpack(fmt, f.read(4))[0]
                    meta[key] = val_num
                    if key.endswith(".context_length") and int(val_num) > 0:
                        context_length_val = int(val_num)
                else:
                    try:
                        _saltar_valor(f, vtype)
                    except StopIteration:
                        break
            info["metadatos"] = meta
            info["arquitectura"] = str(meta.get("general.architecture") or "").strip().lower()
            info["nombre_gguf"] = str(meta.get("general.name") or "").strip()
            info["tipo_gguf"] = str(meta.get("general.type") or "").strip().lower()
            info["context_length"] = context_length_val
            return info
    except Exception as exc:
        if info.get("ok") and info.get("arquitectura"):
            return info
        return {**info, "ok": False, "error": f"Error leyendo cabecera GGUF: {exc}"}


@dataclass
class ClasificacionModelo:
    modelo_id: str
    secciones: list[str] = field(default_factory=list)
    motor_recomendado: str = "llama-server"
    arquitectura_gguf: str = ""
    tamano_gb: float = 0.0
    parametros_b: Optional[float] = None
    compatible_llama_server: bool = True
    alertas_preventivas: list[str] = field(default_factory=list)
    evidencias: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "modelo_id": self.modelo_id,
            "secciones": list(self.secciones),
            "motor_recomendado": self.motor_recomendado,
            "arquitectura_gguf": self.arquitectura_gguf,
            "tamano_gb": self.tamano_gb,
            "parametros_b": self.parametros_b,
            "compatible_llama_server": self.compatible_llama_server,
            "alertas_preventivas": list(self.alertas_preventivas),
            "evidencias": list(self.evidencias),
        }


def clasificar_modelo_preventivo(
    modelo_id: str,
    *,
    ruta_local: Optional[Path | str] = None,
    categoria_catalogo: Optional[str] = None,
    filename: Optional[str] = None,
    repo_hf: Optional[str] = None,
    tamano_gb: Optional[float] = None,
    ram_total_gb: Optional[float] = None,
) -> ClasificacionModelo:
    """Clasifica un modelo combinando cabecera GGUF (sin carga), catalogo, tamano y nombre."""
    secciones: set[str] = set()
    alertas: list[str] = []
    evidencias: list[str] = []
    arq = ""
    tam = float(tamano_gb or 0.0)
    motor = "llama-server"
    compatible_llama = True

    cat = str(categoria_catalogo or "").strip().lower()
    blob = " ".join(str(x or "").lower() for x in (modelo_id, filename, repo_hf))

    # 1. Evidencia directa de cabecera GGUF (sin cargar pesos)
    if ruta_local and str(ruta_local).lower().endswith(".gguf"):
        cab = inspeccionar_cabecera_gguf(ruta_local)
        if tam <= 0 and cab.get("tamano_gb"):
            tam = float(cab["tamano_gb"])
        if cab.get("ok"):
            arq = str(cab.get("arquitectura") or "")
            if arq:
                evidencias.append(f"gguf_arch={arq}")
            nombre_g = str(cab.get("nombre_gguf") or "").lower()
            if nombre_g:
                blob = f"{blob} {nombre_g}"
        elif cab.get("error"):
            alertas.append(str(cab["error"]))

    # 2. Estimacion de parametros desde nombre/repo
    m_p = _PARAMS_RE.search(blob)
    params_b = float(m_p.group(1)) if m_p else None
    if params_b is not None:
        evidencias.append(f"params={params_b}B")

    # 3. Reglas por arquitectura GGUF (maxima fiabilidad)
    if arq in ARQUITECTURAS_NO_LLAMA:
        sec, motor, msg = ARQUITECTURAS_NO_LLAMA[arq]
        secciones.add(sec)
        compatible_llama = False
        alertas.append(msg)
    elif arq in ARQUITECTURAS_VL_HIBRIDAS:
        secciones.add("generativo")
        secciones.add("vision_vl")
        evidencias.append("vl_hibrido_por_arch")

    # 4. Senales de catalogo y nombre (complementarias y para no-GGUF)
    if cat == "embedding" or any(k in blob for k in ("embed", "bge-", "minilm", "jina-embed", "mxbai-embed")):
        secciones.discard("generativo")
        secciones.add("embedding")
        evidencias.append("embedding_detectado")

    if any(k in blob for k in ("realisticvision", "realistic_vision", "realistic-vision", "stable-diffusion", "stable_diffusion", "sdxl", "hypervae", "flux")):
        secciones.discard("generativo")
        secciones.add("difusion")
        motor = "stable-diffusion-cpp"
        compatible_llama = False
        alertas.append("Modelo de difusion/imagen: incompatible con Auto 4-en-1 de llama-server.")

    if any(k in blob for k in ("deepseek-ocr", "deepseekocr")):
        secciones.discard("generativo")
        secciones.add("ocr")
        motor = "ocr-dedicado"
        compatible_llama = False
        alertas.append("Modelo OCR especializado: no soportado por llama-server.")

    if any(k in blob for k in ("-asr", "_asr", "parakeet", "whisper", "transcribe", "kokoro", "chatterbox", "f5-tts")):
        secciones.discard("generativo")
        secciones.add("asr")
        motor = "asr-dedicado"
        compatible_llama = False
        alertas.append("Modelo ASR/voz: incompatible con Auto 4-en-1 de llama-server.")

    if ("difusion" not in secciones and "ocr" not in secciones and "asr" not in secciones):
        if cat in {"vision", "vl", "vlm"} or any(k in blob for k in ("-vl", "_vl", "vl-", "llava", "moondream", "granite-vision", "llama3.2-vision", "visionpsy")):
            secciones.add("vision_vl")
            if compatible_llama:
                secciones.add("generativo")

    if not secciones:
        secciones.add("generativo")

    if compatible_llama and "generativo" in secciones:
        if any(k in blob for k in ("coder", "codestral", "starcoder", "code")):
            secciones.add("codigo")
        if any(k in blob for k in ("r1", "reason", "qwq", "think")):
            secciones.add("razonamiento")
        if any(k in blob for k in ("medgemma", "biomistral", "clinico", "medical")):
            secciones.add("clinico")

    # 5. Alerta preventiva de RAM antes de arrancar
    if ram_total_gb and ram_total_gb > 0 and tam > 0 and tam > ram_total_gb * 0.90:
        alertas.append(
            f"Riesgo OOM preventivo: el modelo ({tam:.2f} GiB) supera el 90% de la RAM total ({ram_total_gb:.1f} GiB)."
        )

    return ClasificacionModelo(
        modelo_id=modelo_id,
        secciones=sorted(secciones),
        motor_recomendado=motor,
        arquitectura_gguf=arq,
        tamano_gb=round(tam, 2),
        parametros_b=params_b,
        compatible_llama_server=compatible_llama,
        alertas_preventivas=alertas,
        evidencias=evidencias,
    )
