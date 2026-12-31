# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Buscador en vivo multi-repositorio de modelos GGUF/IA con filtros por hardware (P5-4)."""

from __future__ import annotations

import json
import math
import re
import urllib.parse
import urllib.request
from typing import Any, Callable, Optional

from guarida_manager.cache import GestorCache
from guarida_manager.comparator import ComparadorModelosHardware
from guarida_manager.downloader.models import CatalogoModelos, DefinicionModeloCatalogo
from guarida_manager.hardware import InformacionHardware, obtener_informacion_hardware

_CUANT_PATRON = re.compile(
    r"(IQ[1-4]_[A-Z0-9]+|Q[2-8]_[A-Z0-9_]+|Q[2-8]_0|F16|BF16)",
    re.IGNORECASE,
)
_PARAMS_PATRON = re.compile(r"(\d+(?:\.\d+)?)\s*[bB]\b")


AUTORES_OFICIALES = {
    "ggml-org",
    "qwen",
    "mistralai",
    "google",
    "meta-llama",
    "microsoft",
    "deepseek-ai",
    "allenai",
    "library",
    "nvidia",
    "ibm-granite",
}

AUTORES_VERIFICADOS = {
    "lmstudio-community",
    "bartowski",
    "unsloth",
    "maziyarpanahi",
    "mradermacher",
    "thebloke",
    "ista-daslab",
    "quantfactory",
    "second-state",
    "tensorblock",
}

_TOKENS_VARIANTE_ALTERADA = (
    "heretic",
    "abliterated",
    "unbound",
    "uncensored",
    "jailbreak",
    "nsfw",
)


def evaluar_confianza_modelo(item: dict[str, Any]) -> dict[str, Any]:
    """Calcula el indice de fiabilidad (0-100) y nivel de confianza de un modelo remoto."""
    repo_origen = str(item.get("repo_origen") or "").strip()
    autor = repo_origen.split("/", 1)[0].strip().lower() if "/" in repo_origen else ""
    nombre = str(item.get("nombre_legible") or "").strip().lower()
    tags_low = [str(t).lower() for t in (item.get("tags") or [])]
    texto_busq = " ".join([repo_origen.lower(), nombre, *tags_low])
    repositorio = str(item.get("repositorio") or "").lower()

    motivos: list[str] = []
    if autor in AUTORES_OFICIALES:
        pts_autor = 45
        motivos.append(f"Publicador oficial ({autor})")
    elif autor in AUTORES_VERIFICADOS:
        pts_autor = 35
        motivos.append(f"Cuantizador/grupo verificado ({autor})")
    else:
        pts_autor = 10
        motivos.append(f"Publicador no verificado ({autor or 'desconocido'})")

    descargas = max(0, int(item.get("descargas") or 0))
    likes = max(0, int(item.get("likes") or 0))
    pts_desc = min(16.0, math.log10(descargas + 1) * 4.0) if descargas > 0 else 0.0
    pts_likes = min(9.0, math.log10(likes + 1) * 4.5) if likes > 0 else 0.0
    pts_pop = round(pts_desc + pts_likes)
    if descargas > 0 or likes > 0:
        motivos.append(f"{descargas} descargas · {likes} likes")

    pts_traza = 0
    if item.get("tiene_sha256"):
        pts_traza += 5
        motivos.append("SHA-256 disponible")
    if item.get("tiene_base_model") or repositorio == "ollama":
        pts_traza += 5
    if item.get("url_descarga") or str(item.get("formato") or "gguf").lower() == "gguf":
        pts_traza += 5

    tam_gb = float(item.get("tamano_gb") or 0.0)
    m_b = re.search(r"(\d+(?:\.\d+)?)b\b", texto_busq)
    pts_coh = 10
    if m_b:
        b_val = float(m_b.group(1))
        if b_val >= 7.0 and 0 < tam_gb < 2.0:
            pts_coh = 4
            motivos.append("Tamaño pequeño respecto a parámetros declarados")
        elif tam_gb > 0:
            pts_coh = 15

    es_alterado = any(tok in texto_busq for tok in _TOKENS_VARIANTE_ALTERADA)
    penalizacion = 20 if es_alterado else 0
    if es_alterado:
        motivos.append("Variante modificada/sin salvaguardas")

    score = max(0, min(100, int(round(pts_autor + pts_pop + pts_traza + pts_coh - penalizacion))))
    if autor in AUTORES_OFICIALES and score >= 75 and not es_alterado:
        nivel = "oficial"
        etiqueta = "Oficial"
    elif score >= 65 and not es_alterado:
        nivel = "verificado"
        etiqueta = "Verificado"
    elif score >= 40 and not es_alterado:
        nivel = "comunidad"
        etiqueta = "Comunidad"
    else:
        nivel = "experimental"
        etiqueta = "Experimental"

    return {
        "score_confianza": score,
        "nivel_confianza": nivel,
        "etiqueta_confianza": etiqueta,
        "motivos_confianza": motivos,
    }


def _inferir_cuantizacion(texto: str) -> str:
    m = _CUANT_PATRON.search(texto or "")
    return m.group(1).upper() if m else "Q4_K_M"


def _estimar_tamano_gb_por_nombre(texto: str, cuant: str = "Q4_K_M") -> float:
    m = _PARAMS_PATRON.search(texto or "")
    if not m:
        # Sin conteo de parametros en el nombre no debemos inventar 2.5 GB (ej. qwen3-coder-next = 49.3 GB).
        return 0.0
    params_b = float(m.group(1))
    q_up = (cuant or "Q4_K_M").upper()
    if "Q8" in q_up:
        factor = 1.08
    elif "Q6" in q_up:
        factor = 0.85
    elif "Q5" in q_up:
        factor = 0.72
    elif "F16" in q_up or "BF16" in q_up:
        factor = 2.05
    else:
        factor = 0.62
    return round(max(0.25, params_b * factor), 2)


def _inferir_categoria(texto: str, tags: Optional[list[str]] = None) -> str:
    todo = f"{texto} {' '.join(tags or [])}".lower()
    if any(k in todo for k in ("embed", "bge", "minilm", "nomic-embed", "jina-embed", "snowflake-arctic-embed")):
        return "embedding"
    if any(k in todo for k in ("tts", "kokoro", "chatterbox", "f5-tts", "voice", "whisper", "asr", "parakeet", "transcribe", "speech")):
        return "tts"
    if any(k in todo for k in ("music", "ace-step", "musicgen", "audiogen", "audio-generation", "text-to-audio")):
        return "audio"
    if any(k in todo for k in ("flux", "sdxl", "stable-diffusion", "realisticvision", "image-generation", "text-to-image")):
        return "image"
    if any(k in todo for k in ("coder", "code", "codellama", "starcoder", "devstral", "deepseek-coder")):
        return "coder"
    if any(k in todo for k in ("vision", "vl", "ocr", "llava", "pixtral", "moondream")):
        return "vision"
    if any(k in todo for k in ("r1", "reason", "qwq", "think")):
        return "reasoning"
    return "chat"


_GGUF_AUX_PATRON = re.compile(
    r"(^|[/_.-])(mmproj|imatrix|mtp|dflash|dspark|eagle|lora|adapter|draft|speculative|projector)([/_.-]|$)",
    re.IGNORECASE,
)


def _es_gguf_modelo_valido(rfilename: str, repo_id: str = "", size_bytes: Any = None) -> bool:
    """Filtra archivos GGUF auxiliares (LoRA, mmproj, imatrix, dflash, mtp, shards) o incoherentes."""
    rf_low = (rfilename or "").strip().lower()
    if not rf_low.endswith(".gguf"):
        return False
    if re.search(r"-\d{5}-of-\d{5}\.gguf$", rf_low):
        return False
    if _GGUF_AUX_PATRON.search(rf_low):
        return False
    if isinstance(size_bytes, (int, float)) and size_bytes > 0:
        m_b = _PARAMS_PATRON.search(repo_id or rfilename)
        if m_b and float(m_b.group(1)) >= 3.0 and float(size_bytes) < 500 * 1024 * 1024:
            return False
    return True


_OLLAMA_GGUF_INCOMPATIBLES: dict[str, str] = {
    "snowflake-arctic-embed2": (
        "GGUF de Ollama incompatible con llama.cpp (tipo inválido en tokenizer.ggml.precompiled_charsmap)"
    ),
    "embeddinggemma": (
        "GGUF de Ollama incompleto para llama.cpp (314 tensores frente a 316 esperados; usa la variante de Hugging Face)"
    ),
}


def motivo_ollama_incompatible_llama_cpp(slug_o_repo: str) -> Optional[str]:
    """Devuelve el motivo si un slug/repo de Ollama genera un GGUF incompatible con llama.cpp."""
    norm = (slug_o_repo or "").strip().lower()
    if norm.startswith("library/"):
        norm = norm[len("library/"):]
    norm = norm.split(":", 1)[0].strip()
    return _OLLAMA_GGUF_INCOMPATIBLES.get(norm)


def _slug_id(repositorio: str, repo_id: str, cuant: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9._-]+", "-", f"{repositorio}-{repo_id}-{cuant}".lower()).strip("-")
    return base[:80]


class BuscadorModelosRemotos:
    """Consulta Hugging Face Hub, Ollama Library y ModelScope con filtros y compatibilidad hardware."""

    REPOSITORIOS_SOPORTADOS = ("huggingface", "ollama", "modelscope")

    @classmethod
    def _http_get_json(cls, url: str, timeout_s: float = 8.0) -> Any:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "GuarIdA-Model-Search/1.0",
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    @classmethod
    def _http_get_text(cls, url: str, timeout_s: float = 8.0) -> str:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "GuarIdA-Model-Search/1.0",
                "Accept": "text/html,application/xhtml+xml,application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return resp.read().decode("utf-8", errors="replace")

    @classmethod
    def buscar_huggingface(
        cls,
        query: str,
        limit: int = 15,
        timeout_s: float = 8.0,
        fetch_json: Optional[Callable[[str, float], Any]] = None,
        sort: str = "downloads",
    ) -> list[dict[str, Any]]:
        fn_json = fetch_json or cls._http_get_json
        q_limpia = (query or "").strip()
        if q_limpia == "*":
            q_limpia = ""
        q_enc = urllib.parse.quote(q_limpia or "gguf")
        lim = int(max(1, min(30, limit)))
        sort_val = sort if sort in ("downloads", "lastModified", "trendingScore", "likes") else "downloads"
        url = (
            f"https://huggingface.co/api/models?search={q_enc}"
            f"&filter=gguf&sort={sort_val}&direction=-1&full=true&limit={lim}"
        )
        datos = fn_json(url, timeout_s)
        if not isinstance(datos, list):
            datos = []
        # Combina resultados recientes (lastModified) cuando la busqueda usa sort=downloads
        # para no ocultar modelos recien publicados con pocas descargas acumuladas.
        if sort_val == "downloads" and fetch_json is None:
            try:
                url_recientes = (
                    f"https://huggingface.co/api/models?search={q_enc}"
                    f"&filter=gguf&sort=lastModified&direction=-1&full=true&limit={min(15, lim)}"
                )
                recientes = fn_json(url_recientes, timeout_s)
                if isinstance(recientes, list):
                    vistos = {str(it.get("id") or it.get("modelId") or "") for it in datos if isinstance(it, dict)}
                    for it in recientes:
                        if not isinstance(it, dict):
                            continue
                        rid = str(it.get("id") or it.get("modelId") or "")
                        if rid and rid not in vistos:
                            datos.append(it)
                            vistos.add(rid)
            except (OSError, ValueError, RuntimeError) as exc_rec:
                logger.debug("Consulta de modelos recientes HF omitida: %s", exc_rec)
        if not datos:
            return []

        resultados: list[dict[str, Any]] = []
        for item in datos:
            if not isinstance(item, dict):
                continue
            repo_id = str(item.get("id") or item.get("modelId") or "").strip()
            if not repo_id or "/" not in repo_id:
                continue
            if _GGUF_AUX_PATRON.search(repo_id):
                continue
            tags = [str(t) for t in (item.get("tags") or []) if t]
            _tags_aux = ("lora", "peft", "adapter", "dflash", "dspark", "eagle", "draft", "speculative", "mmproj", "imatrix", "projector")
            if any(str(t).lower() in _tags_aux for t in tags):
                continue
            cuant = _inferir_cuantizacion(repo_id)
            siblings = item.get("siblings") or []
            gguf_file = ""
            alt_file = ""
            alt_formato = ""
            tamano_gb = 0.0
            tamano_alt_gb = 0.0
            tiene_sha256 = False
            for sib in siblings:
                if not isinstance(sib, dict):
                    continue
                rf = str(sib.get("rfilename") or "")
                rf_low = rf.lower()
                sz = sib.get("size")
                if _es_gguf_modelo_valido(rf, repo_id=repo_id, size_bytes=sz):
                    gguf_file = rf
                    cuant = _inferir_cuantizacion(rf)
                    if isinstance(sz, (int, float)) and sz > 0:
                        tamano_gb = round(float(sz) / (1024**3), 2)
                    lfs_info = sib.get("lfs")
                    if isinstance(lfs_info, dict) and lfs_info.get("sha256"):
                        tiene_sha256 = True
                    if "q4_k_m" in rf_low:
                        break
                elif not alt_file and rf_low.endswith((".onnx", ".safetensors", ".pt")):
                    alt_file = rf
                    alt_formato = rf_low.rsplit(".", 1)[-1]
                    if isinstance(sz, (int, float)) and sz > 0:
                        tamano_alt_gb = round(float(sz) / (1024**3), 2)
                    lfs_info = sib.get("lfs")
                    if isinstance(lfs_info, dict) and lfs_info.get("sha256"):
                        tiene_sha256 = True
            categoria_inf = _inferir_categoria(repo_id, tags)
            if siblings and not gguf_file:
                if not alt_file:
                    continue
                archivo_sel = alt_file
                formato_sel = alt_formato
                tamano_gb = tamano_alt_gb
                if formato_sel == "onnx":
                    runtime_sel = "onnxruntime"
                elif categoria_inf in ("image", "audio", "tts"):
                    runtime_sel = "diffusers/transformers"
                else:
                    runtime_sel = "transformers/pytorch"
            else:
                archivo_sel = gguf_file or f"{repo_id.replace('/', '_')}.{cuant}.gguf"
                formato_sel = "gguf"
                runtime_sel = "llama-server"
            tamano_estimado = tamano_gb <= 0
            if tamano_estimado:
                tamano_gb = _estimar_tamano_gb_por_nombre(repo_id, cuant)
            tiene_base_model = any(str(t).lower().startswith("base_model:") for t in tags)
            resultados.append({
                "id": _slug_id("hf", repo_id, cuant if formato_sel == "gguf" else formato_sel),
                "nombre_legible": repo_id.split("/")[-1],
                "repositorio": "huggingface",
                "repo_origen": repo_id,
                "filename": archivo_sel,
                "formato": formato_sel,
                "runtime_sugerido": runtime_sel,
                "cuantizacion": cuant if formato_sel == "gguf" else formato_sel.upper(),
                "tamano_gb": tamano_gb,
                "tamano_estimado": tamano_estimado,
                "categoria": categoria_inf,
                "descargas": int(item.get("downloads") or 0),
                "likes": int(item.get("likes") or 0),
                "tags": tags[:15],
                "tiene_sha256": tiene_sha256,
                "tiene_base_model": tiene_base_model,
                "url_web": f"https://huggingface.co/{repo_id}",
                "url_descarga": (
                    f"https://huggingface.co/{repo_id}/resolve/main/{archivo_sel}"
                    if (gguf_file or alt_file)
                    else ""
                ),
            })
        return resultados

    @classmethod
    def _inspeccionar_ficha_ollama(
        cls,
        slug: str,
        timeout_s: float,
        fn_text: Callable[[str, float], str],
    ) -> dict[str, Any]:
        """Lee la ficha real de Ollama Library para extraer tamano real y detectar modelos MLX."""
        try:
            ficha_html = fn_text(f"https://ollama.com/library/{slug}", timeout_s) or ""
        except Exception:
            return {}

        tags = re.findall(rf"/library/{re.escape(slug)}:([a-zA-Z0-9._-]+)", ficha_html)
        tag_principal = tags[0] if tags else ""
        es_mlx = bool(
            (tag_principal and "mlx" in tag_principal.lower())
            or (re.search(r"\bMLX\b", ficha_html) and not _CUANT_PATRON.search(ficha_html))
        )
        m_size = re.search(r"(\d+(?:\.\d+)?)\s*(GB|MB)\b", ficha_html, re.IGNORECASE)
        tam_gb: Optional[float] = None
        if m_size:
            val = float(m_size.group(1))
            tam_gb = round(val if m_size.group(2).upper() == "GB" else val / 1024.0, 2)

        cuant = "MLX" if es_mlx else _inferir_cuantizacion(tag_principal or ficha_html)
        return {
            "tag_principal": tag_principal,
            "formato": "mlx" if es_mlx else "gguf",
            "cuantizacion": cuant,
            "tamano_gb": tam_gb,
        }

    @classmethod
    def buscar_ollama(
        cls,
        query: str,
        limit: int = 12,
        timeout_s: float = 8.0,
        fetch_text: Optional[Callable[[str, float], str]] = None,
    ) -> list[dict[str, Any]]:
        fn_text = fetch_text or cls._http_get_text
        q_enc = urllib.parse.quote((query or "").strip())
        url = f"https://ollama.com/search?q={q_enc}"
        html = fn_text(url, timeout_s)
        slugs = re.findall(r'href="/library/([a-zA-Z0-9._-]+)"', html or "")
        vistos: set[str] = set()
        resultados: list[dict[str, Any]] = []
        for slug in slugs:
            if slug in vistos:
                continue
            vistos.add(slug)
            if motivo_ollama_incompatible_llama_cpp(slug):
                continue
            ficha = cls._inspeccionar_ficha_ollama(slug, timeout_s, fn_text)
            formato = str(ficha.get("formato") or "gguf")
            cuant = str(ficha.get("cuantizacion") or "Q4_K_M")
            tamano_real = ficha.get("tamano_gb") is not None
            tamano_gb = (
                float(ficha["tamano_gb"])
                if tamano_real
                else _estimar_tamano_gb_por_nombre(ficha.get("tag_principal") or slug, cuant)
            )
            tag_suf = ficha.get("tag_principal") or cuant
            resultados.append({
                "id": _slug_id("ollama", slug, cuant),
                "nombre_legible": f"Ollama · {slug}" + (f":{ficha['tag_principal']}" if ficha.get("tag_principal") else ""),
                "repositorio": "ollama",
                "repo_origen": f"library/{slug}",
                "filename": f"{slug}-{tag_suf}" if formato == "mlx" else f"{slug}-{cuant}.gguf",
                "cuantizacion": cuant,
                "tamano_gb": tamano_gb,
                "tamano_estimado": not tamano_real,
                "categoria": _inferir_categoria(slug),
                "descargas": 0,
                "likes": 0,
                "url_web": f"https://ollama.com/library/{slug}",
                "url_descarga": "",
                "formato": formato,
            })
            if len(resultados) >= limit:
                break
        return resultados

    @classmethod
    def buscar_modelscope(
        cls,
        query: str,
        limit: int = 12,
        timeout_s: float = 8.0,
        fetch_json: Optional[Callable[[str, float], Any]] = None,
    ) -> list[dict[str, Any]]:
        fn_json = fetch_json or cls._http_get_json
        q_enc = urllib.parse.quote(f"{(query or '').strip()} GGUF".strip())
        url = f"https://modelscope.cn/api/v1/models?Name={q_enc}&PageSize={int(max(1, min(20, limit)))}&PageNumber=1"
        datos = fn_json(url, timeout_s)
        modelos_raw = (
            ((datos.get("Data") or {}).get("Models"))
            if isinstance(datos, dict)
            else []
        ) or []
        resultados: list[dict[str, Any]] = []
        for item in modelos_raw:
            if not isinstance(item, dict):
                continue
            path_ms = str(item.get("Path") or "").strip()
            name_ms = str(item.get("Name") or "").strip()
            repo_id = f"{path_ms}/{name_ms}".strip("/") if path_ms else name_ms
            if not repo_id:
                continue
            cuant = _inferir_cuantizacion(repo_id)
            tamano_gb = _estimar_tamano_gb_por_nombre(repo_id, cuant)
            resultados.append({
                "id": _slug_id("ms", repo_id, cuant),
                "nombre_legible": name_ms or repo_id,
                "repositorio": "modelscope",
                "repo_origen": repo_id,
                "filename": f"{(name_ms or repo_id).replace('/', '-')}.{cuant}.gguf",
                "cuantizacion": cuant,
                "tamano_gb": tamano_gb,
                "tamano_estimado": True,
                "categoria": _inferir_categoria(repo_id),
                "descargas": int(item.get("Downloads") or 0),
                "likes": int(item.get("Stars") or 0),
                "url_web": f"https://modelscope.cn/models/{repo_id}",
                "url_descarga": "",
                "formato": "gguf",
            })
        return resultados

    @classmethod
    def buscar_modelos(
        cls,
        query: str = "",
        repositorio: str = "todos",
        cuantizacion: str = "",
        tamano_max_gb: Optional[float] = None,
        tarea: str = "todos",
        solo_compatibles: bool = True,
        hardware: Optional[InformacionHardware] = None,
        limit_por_repo: int = 12,
        fetch_json: Optional[Callable[[str, float], Any]] = None,
        fetch_text: Optional[Callable[[str, float], str]] = None,
    ) -> dict[str, Any]:
        """Busca modelos nuevos en Hugging Face, Ollama y ModelScope aplicando filtros y viabilidad hardware."""
        hw = hardware or obtener_informacion_hardware()
        repo_norm = (repositorio or "todos").strip().lower()
        cuant_norm = (cuantizacion or "").strip().upper()
        tarea_norm = (tarea or "todos").strip().lower()
        q_clean = (query or "").strip()
        if q_clean == "*":
            q_clean = ""
        q_remota = q_clean
        if not q_remota:
            mapa_query_tarea = {
                "embedding": "embed",
                "coder": "coder",
                "vision": "vision",
                "reasoning": "reasoning",
            }
            q_remota = mapa_query_tarea.get(tarea_norm, "")

        repos_objetivo = (
            list(cls.REPOSITORIOS_SOPORTADOS)
            if repo_norm in ("", "todos", "all")
            else [repo_norm]
        )

        brutos: list[dict[str, Any]] = []
        errores_repo: dict[str, str] = {}
        for rep in repos_objetivo:
            try:
                if rep == "huggingface":
                    brutos.extend(cls.buscar_huggingface(q_remota, limit=limit_por_repo, fetch_json=fetch_json))
                elif rep == "ollama":
                    brutos.extend(cls.buscar_ollama(q_remota, limit=limit_por_repo, fetch_text=fetch_text))
                elif rep == "modelscope":
                    brutos.extend(cls.buscar_modelscope(q_remota, limit=limit_por_repo, fetch_json=fetch_json))
            except Exception as exc:
                errores_repo[rep] = str(exc)

        filtrados: list[dict[str, Any]] = []
        ocultados_hardware = 0
        for item in brutos:
            if cuant_norm and cuant_norm not in str(item.get("cuantizacion") or "").upper():
                continue
            tam_gb = float(item.get("tamano_gb") or 0.0)
            if tamano_max_gb is not None and tamano_max_gb > 0 and tam_gb > float(tamano_max_gb):
                continue
            if tarea_norm not in ("", "todos", "all") and str(item.get("categoria") or "").lower() != tarea_norm:
                continue

            if str(item.get("formato") or "gguf").lower() == "mlx":
                viable_hw = False
                motivo_inv = "Formato MLX solo compatible con Apple Silicon (no ejecutable en llama-server)."
            else:
                viable_hw, motivo_inv = ComparadorModelosHardware.evaluar_viabilidad_hardware(tam_gb, hw)
            item["viable_hardware"] = bool(viable_hw)
            item["motivo_inviable"] = motivo_inv
            if solo_compatibles and not viable_hw:
                ocultados_hardware += 1
                continue
            item.update(evaluar_confianza_modelo(item))
            filtrados.append(item)

        filtrados.sort(
            key=lambda x: (
                0 if x.get("viable_hardware") else 1,
                -int(x.get("score_confianza") or 0),
                -int(x.get("descargas") or 0),
            )
        )
        return {
            "resultados": filtrados,
            "total": len(filtrados),
            "ocultados_hardware": ocultados_hardware,
            "repositorios_consultados": repos_objetivo,
            "errores_repo": errores_repo,
        }

    @classmethod
    def registrar_modelo_en_catalogo(
        cls,
        item: dict[str, Any],
        gestor_cache: Optional[GestorCache] = None,
    ) -> DefinicionModeloCatalogo:
        """Registra un modelo encontrado en el catalogo activo y SQLite para descargarlo con verificacion."""
        mod_id = str(item.get("id") or "").strip()
        repo_origen = str(item.get("repo_origen") or "").strip()
        filename = str(item.get("filename") or "").strip()
        if not mod_id or not repo_origen or not filename:
            raise ValueError("Datos incompletos para registrar el modelo en el catalogo.")
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,160}", mod_id):
            raise ValueError(f"ID de modelo invalido o inseguro: '{mod_id}'")
        fname_norm = filename.replace("\\", "/")
        if (
            fname_norm.startswith("/")
            or ":" in fname_norm
            or ".." in fname_norm.split("/")
            or any(seg in ("", ".", "..") for seg in fname_norm.split("/"))
        ):
            raise ValueError(f"Nombre de archivo invalido o con path traversal: '{filename}'")
        motivo_incomp = motivo_ollama_incompatible_llama_cpp(repo_origen)
        if motivo_incomp and (
            str(item.get("repositorio") or "").lower() == "ollama"
            or repo_origen.lower().startswith("library/")
        ):
            raise ValueError(f"Modelo no compatible con llama.cpp: {motivo_incomp}")

        tam_gb = float(item.get("tamano_gb") or 2.5)
        nuevo = DefinicionModeloCatalogo(
            id=mod_id,
            nombre_legible=str(item.get("nombre_legible") or mod_id),
            categoria=str(item.get("categoria") or "chat"),
            cuantizacion=str(item.get("cuantizacion") or "Q4_K_M"),
            idiomas_destacados="multilingüe",
            repo_hf=repo_origen,
            filename=filename,
            tamano_gb=tam_gb,
            ram_minima_gb=round(tam_gb + 1.5, 2),
            ram_recomendada_gb=round(tam_gb + 3.0, 2),
            licencia=str(item.get("licencia") or "Desconocida"),
            training_summary_url=str(item.get("url_web") or "") or None,
            copyright_compliant=True,
            es_sin_censura=False,
            descripcion=f"Importado desde {item.get('repositorio', 'remoto')} ({repo_origen}).",
            formato=str(item.get("formato") or "gguf"),
        )
        CatalogoModelos.MODELOS[mod_id] = nuevo
        cache = gestor_cache or GestorCache()
        with cache.sesion() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado)
                VALUES (?, ?, ?, '', 'pendiente');
                """,
                (mod_id, repo_origen, filename),
            )
        return nuevo
