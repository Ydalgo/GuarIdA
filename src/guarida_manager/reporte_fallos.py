# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Gestion local de reportes de fallos y sugerencias con adjuntos de capturas de pantalla."""

from __future__ import annotations

import base64
import json
import re
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA

DIRECTORIO_REPORTES = DIRECTORIO_RAIZ_GUARIDA / "reportes"
REPO_GITHUB_DEFECTO = "Ydalgo/GuarIdA"
MAX_CAPTURAS = 4
MAX_BYTES_CAPTURA = 5 * 1024 * 1024  # 5 MB por captura
_MIME_A_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


def _decodificar_captura_data_url(nombre: str, data_url: str) -> tuple[str, bytes]:
    """Valida y decodifica una captura en formato data URL (base64) o base64 puro."""
    crudo = (data_url or "").strip()
    if not crudo:
        raise ValueError("Captura vacia.")

    ext = ".png"
    b64_data = crudo
    if crudo.startswith("data:"):
        cabecera, sep, cuerpo = crudo.partition(",")
        if not sep or ";base64" not in cabecera.lower():
            raise ValueError("La captura debe enviarse codificada en base64.")
        mime = cabecera[5:].split(";")[0].strip().lower()
        if mime not in _MIME_A_EXT:
            raise ValueError(f"Formato de imagen no soportado: '{mime}'.")
        ext = _MIME_A_EXT[mime]
        b64_data = cuerpo
    else:
        ext_orig = Path(nombre or "").suffix.lower()
        if ext_orig in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            ext = ".jpg" if ext_orig == ".jpeg" else ext_orig

    try:
        contenido = base64.b64decode(b64_data, validate=True)
    except Exception as exc:
        raise ValueError("Datos base64 invalidos en captura adjunta.") from exc

    if not contenido:
        raise ValueError("Captura vacia tras decodificar.")
    if len(contenido) > MAX_BYTES_CAPTURA:
        raise ValueError("La captura supera el limite de 5 MB.")

    stem = re.sub(r"[^\w\-]+", "_", Path(nombre or "captura").stem).strip("_")[:40] or "captura"
    return f"{stem}{ext}", contenido


def generar_url_issue_reporte(
    tipo: str,
    titulo: str,
    descripcion: str,
    pasos_reproducir: str = "",
    contexto_sistema: Optional[dict[str, Any]] = None,
    capturas_nombres: Optional[list[str]] = None,
    repo: str = REPO_GITHUB_DEFECTO,
) -> str:
    """Genera una URL pre-rellenada para abrir el fallo o sugerencia en GitHub Issues."""
    es_fallo = tipo == "fallo"
    prefijo = "[Fallo]" if es_fallo else "[Sugerencia]"
    etiqueta = "bug" if es_fallo else "enhancement"
    partes = [
        f"### {'Descripcion del fallo' if es_fallo else 'Descripcion de la sugerencia'}\n\n{descripcion.strip()}",
    ]
    if pasos_reproducir.strip():
        partes.append(f"### Pasos para reproducir\n\n{pasos_reproducir.strip()}")
    if capturas_nombres:
        lista_cap = "\n".join(f"- `{n}` (adjuntar manualmente desde la carpeta del reporte)" for n in capturas_nombres)
        partes.append(f"### Capturas adjuntas localmente\n\n{lista_cap}")
    if contexto_sistema:
        partes.append(
            "### Contexto tecnico\n\n```json\n"
            f"{json.dumps(contexto_sistema, ensure_ascii=False, indent=2)}\n```"
        )
    cuerpo = "\n\n".join(partes)
    qs = urllib.parse.urlencode({
        "title": f"{prefijo} {titulo.strip()}"[:120],
        "body": cuerpo[:5500],
        "labels": etiqueta,
    })
    return f"https://github.com/{repo}/issues/new?{qs}"


def guardar_reporte_usuario(
    tipo: str,
    titulo: str,
    descripcion: str,
    pasos_reproducir: str = "",
    capturas: Optional[list[dict[str, str]]] = None,
    contexto_sistema: Optional[dict[str, Any]] = None,
    directorio_reportes: Optional[Path] = None,
) -> dict[str, Any]:
    """Guarda un reporte de fallo o sugerencia en disco junto con sus capturas de pantalla."""
    tipo_norm = (tipo or "fallo").strip().lower()
    if tipo_norm not in ("fallo", "sugerencia"):
        raise ValueError("El tipo debe ser 'fallo' o 'sugerencia'.")

    titulo_limpio = (titulo or "").strip()
    desc_limpia = (descripcion or "").strip()
    if not titulo_limpio or not desc_limpia:
        raise ValueError("El titulo y la descripcion son obligatorios.")

    capturas_lista = list(capturas or [])
    if len(capturas_lista) > MAX_CAPTURAS:
        raise ValueError(f"Se permiten como maximo {MAX_CAPTURAS} capturas por reporte.")

    rep_id = f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    raiz = Path(directorio_reportes) if directorio_reportes else DIRECTORIO_REPORTES
    carpeta_rep = raiz / rep_id
    carpeta_rep.mkdir(parents=True, exist_ok=True)

    capturas_guardadas: list[dict[str, Any]] = []
    if capturas_lista:
        dir_cap = carpeta_rep / "capturas"
        dir_cap.mkdir(parents=True, exist_ok=True)
        for idx, cap in enumerate(capturas_lista, start=1):
            nom_orig = str(cap.get("nombre") or f"captura_{idx}.png")
            data_url = str(cap.get("data_url") or "")
            nom_seguro, bytes_img = _decodificar_captura_data_url(nom_orig, data_url)
            nom_final = f"{idx:02d}_{nom_seguro}"
            ruta_img = dir_cap / nom_final
            ruta_img.write_bytes(bytes_img)
            capturas_guardadas.append({
                "nombre": nom_final,
                "ruta": str(ruta_img),
                "tamano_bytes": len(bytes_img),
            })

    url_github = generar_url_issue_reporte(
        tipo=tipo_norm,
        titulo=titulo_limpio,
        descripcion=desc_limpia,
        pasos_reproducir=pasos_reproducir,
        contexto_sistema=contexto_sistema,
        capturas_nombres=[c["nombre"] for c in capturas_guardadas],
    )

    registro = {
        "id": rep_id,
        "tipo": tipo_norm,
        "titulo": titulo_limpio,
        "descripcion": desc_limpia,
        "pasos_reproducir": (pasos_reproducir or "").strip(),
        "fecha": datetime.now(timezone.utc).isoformat(),
        "capturas": capturas_guardadas,
        "contexto_sistema": contexto_sistema or {},
        "ruta_carpeta": str(carpeta_rep),
        "url_github_issue": url_github,
    }
    (carpeta_rep / "reporte.json").write_text(
        json.dumps(registro, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    md_lineas = [
        f"# [{tipo_norm.upper()}] {titulo_limpio}",
        f"- **ID:** `{rep_id}`",
        f"- **Fecha:** {registro['fecha']}",
        "",
        "## Descripcion",
        desc_limpia,
    ]
    if registro["pasos_reproducir"]:
        md_lineas.extend(["", "## Pasos para reproducir", registro["pasos_reproducir"]])
    if capturas_guardadas:
        md_lineas.extend(["", "## Capturas adjuntas"])
        for c in capturas_guardadas:
            md_lineas.append(f"- `capturas/{c['nombre']}` ({c['tamano_bytes']} bytes)")
    (carpeta_rep / "reporte.md").write_text("\n".join(md_lineas) + "\n", encoding="utf-8")

    return registro


def listar_reportes_usuario(directorio_reportes: Optional[Path] = None) -> list[dict[str, Any]]:
    """Lista los reportes guardados localmente ordenados del mas reciente al mas antiguo."""
    raiz = Path(directorio_reportes) if directorio_reportes else DIRECTORIO_REPORTES
    if not raiz.is_dir():
        return []
    salida: list[dict[str, Any]] = []
    for sub in sorted(raiz.iterdir(), key=lambda p: p.name, reverse=True):
        f_json = sub / "reporte.json"
        if not sub.is_dir() or not f_json.is_file():
            continue
        try:
            data = json.loads(f_json.read_text(encoding="utf-8"))
            salida.append({
                "id": data.get("id", sub.name),
                "tipo": data.get("tipo", "fallo"),
                "titulo": data.get("titulo", ""),
                "fecha": data.get("fecha", ""),
                "capturas_count": len(data.get("capturas") or []),
                "ruta_carpeta": str(sub),
                "url_github_issue": data.get("url_github_issue", ""),
            })
        except Exception:
            continue
    return salida


# ---------------------------------------------------------------------------
# Canal opcional de envio anonimo via Relay HTTPS externo (ADR-046)
# ---------------------------------------------------------------------------

_RE_SECRETO_O_RUTA = re.compile(
    r"(ghp_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{10,}|sk-[A-Za-z0-9]{10,}|Bearer\s+\S+|[A-Za-z]:\\Users\\[^\\\s]+|/home/[^/\s]+)",
    re.IGNORECASE,
)


def sanitizar_payload_anonimo(registro: dict[str, Any]) -> dict[str, Any]:
    """Elimina tokens, rutas personales y adjuntos binarios antes de enviar al relay (ADR-046)."""
    def _limpiar(texto: Any) -> str:
        return _RE_SECRETO_O_RUTA.sub("[REDACTADO]", str(texto or "").strip())

    ctx_raw = registro.get("contexto_sistema") or {}
    ctx_limpio = {
        str(k): _limpiar(v)
        for k, v in ctx_raw.items()
        if str(k).lower() not in {"token", "api_key", "pat", "usuario", "user"}
    }
    return {
        "id": str(registro.get("id") or ""),
        "tipo": str(registro.get("tipo") or "fallo"),
        "titulo": _limpiar(registro.get("titulo"))[:200],
        "descripcion": _limpiar(registro.get("descripcion"))[:4000],
        "pasos_reproducir": _limpiar(registro.get("pasos_reproducir"))[:2000],
        "fecha": str(registro.get("fecha") or ""),
        "contexto_sistema": ctx_limpio,
        "etiqueta": "anonimo",
    }


def enviar_reporte_anonimo_relay(
    registro: dict[str, Any],
    bunker_abierto: bool,
    url_relay: Optional[str] = None,
    transport: Optional[Callable[[str, dict[str, Any]], dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Envia reporte sanitizado a un relay HTTPS externo solo si el bunker esta abierto (ADR-046)."""
    if not bunker_abierto:
        return {
            "enviado": False,
            "modo": "offline_local",
            "motivo": "Modo Bunker cerrado: envio externo bloqueado.",
            "ruta_local": str(registro.get("ruta_carpeta") or ""),
        }
    relay = (url_relay or "").strip()
    if not relay:
        return {
            "enviado": False,
            "modo": "offline_local",
            "motivo": "No hay URL relay configurada.",
            "ruta_local": str(registro.get("ruta_carpeta") or ""),
        }
    if not relay.startswith("https://"):
        raise ValueError("La URL del relay anonimo debe usar HTTPS.")

    payload = sanitizar_payload_anonimo(registro)
    if transport is not None:
        resp = transport(relay, payload)
        return {"enviado": True, "modo": "relay_externo", "respuesta": resp, "payload": payload}

    req = urllib.request.Request(
        relay,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "GuarIdA-Feedback/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        cuerpo = res.read().decode("utf-8", errors="replace")
        return {
            "enviado": True,
            "modo": "relay_externo",
            "status": getattr(res, "status", 200),
            "respuesta": json.loads(cuerpo) if cuerpo.strip().startswith("{") else cuerpo,
        }
