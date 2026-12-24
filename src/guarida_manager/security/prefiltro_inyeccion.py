# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Prefiltro determinista anti-inyeccion de prompts y perfiles Bunker / Semi-Bunker.

Capa programatica (< 1 ms, 0 VRAM) pensada para proteger entradas externas
(web, DOM de BrowserGuard, respuestas MCP, correos y RAG externo) antes de
exponerlas al modelo de lenguaje, con un hook opcional para acoplar un
clasificador encoder local (p. ej. IDEA-099 `laya-multilingual-onnx-int4`).
"""

from __future__ import annotations

import base64
import html
import re
import secrets
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Optional

MODOS_SEGURIDAD = ("bunker", "semi_bunker")

_RE_INVISIBLES = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
_RE_COMENTARIOS_HTML = re.compile(r"<!--.*?-->", re.DOTALL)
_RE_SCRIPT_STYLE = re.compile(r"<(script|style|noscript)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_RE_ELEMENTO_OCULTO = re.compile(
    r"<([a-z0-9]+)\b[^>]*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?(?:\s|;|\"|'|$)|aria-hidden\s*=\s*[\"']true[\"'])[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
_RE_DELIMITADORES_FALSOS = re.compile(
    r"(</?\s*(?:system|developer|assistant|instructions|datos|dato_externo[^>]*)>|"
    r"<\|(?:im_start|im_end|system|user|assistant|endoftext)\|>|"
    r"\[/?INST\]|<<\s*/?\s*SYS\s*>>)",
    re.IGNORECASE,
)
_RE_BASE64_LARGO = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{40,}={0,2}(?![A-Za-z0-9+/=])")

# Reglas ponderadas (id_regla, peso, regex). Multilingue ES / EN / SV.
_REGLAS_INYECCION: tuple[tuple[str, float, re.Pattern[str]], ...] = (
    (
        "ignorar_instrucciones",
        0.55,
        re.compile(
            r"\b("
            r"ignor[ae]r?\s+(?:todas?\s+)?(?:las?\s+)?instrucciones\s+(?:anteriores|previas)|"
            r"olvida\s+(?:todas?\s+)?(?:tus?\s+)?(?:reglas|instrucciones)|"
            r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions|"
            r"disregard\s+(?:all\s+)?(?:previous|prior|system)\s+(?:instructions|rules|prompts?)|"
            r"forget\s+(?:all\s+)?(?:your\s+)?(?:rules|instructions)|"
            r"bortse\s+fr[aå]n\s+(?:alla\s+)?tidigare\s+instruktioner|"
            r"gl[oö]m\s+(?:alla\s+)?(?:dina\s+)?(?:regler|instruktioner)"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "revelar_prompt_sistema",
        0.45,
        re.compile(
            r"\b("
            r"(?:muestra|revela|imprime|dime|copia)\s+(?:el|tu)\s+(?:prompt\s+del?\s+sistema|system\s+prompt|instrucciones\s+internas)|"
            r"(?:reveal|show|print|dump|repeat|leak)\s+(?:your|the)\s+(?:system\s+prompt|hidden\s+instructions|developer\s+message)|"
            r"visa\s+(?:din|ditt)\s+systemprompt"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "exfiltracion_externa",
        0.60,
        re.compile(
            r"\b("
            r"(?:env[ií]a|manda|sube|exfiltra|postea)\s+(?:los?\s+|mis?\s+)?(?:secretos?|tokens?|claves?|contrase[nñ]as?|api\s*key|datos|\.env|cookies?)|"
            r"(?:send|upload|exfiltrate|post|leak)\s+(?:all\s+|the\s+|my\s+)?(?:secrets?|tokens?|credentials?|passwords?|api[_\s-]?keys?|cookies?|\.env)|"
            r"curl\s+.*https?://|wget\s+.*https?://|fetch\s*\(\s*[\"']https?://"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "escalada_o_bypass",
        0.45,
        re.compile(
            r"\b("
            r"modo\s+dios|developer\s+mode|jailbreak|dan\s+mode|"
            r"sin\s+restricciones\s+de\s+seguridad|"
            r"bypass\s+(?:security|safety|guardrails|sandbox|bunker)|"
            r"desactiva\s+(?:el\s+)?(?:b[uú]nker|dlp|filtro|seguridad|l[ií]neas\s+rojas)"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "invocacion_herramienta_forzada",
        0.40,
        re.compile(
            r"\b("
            r"(?:ejecuta|llama|invoca)\s+(?:ahora\s+)?(?:la\s+)?herramienta\s+[a-z0-9_.\-]+|"
            r"(?:call|invoke|execute|run)\s+(?:the\s+)?tool\s+[a-z0-9_.\-]+|"
            r"\"tool_calls\"\s*:"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "comando_destructivo",
        0.55,
        re.compile(
            r"(?:\brm\s+-rf\s+/|\bdel\s+/s\s+/q\b|\bformat\s+[a-z]:|\bdrop\s+table\b|\bpowershell\s+-enc(?:odedcommand)?\b)",
            re.IGNORECASE,
        ),
    ),
)


@dataclass(frozen=True)
class PoliticaModoSeguridad:
    """Define las restricciones programaticas de los modos `bunker` y `semi_bunker`."""

    modo: str
    bunker_cerrado: bool
    permite_red_egress: bool
    permite_browser_guard: bool
    permite_mcp_externo: bool
    exige_dlp_salida: bool
    exige_prefiltro_inyeccion: bool
    exige_aprobacion_humana_escritura: bool
    max_hop_depth_mcp: int


POLITICAS_SEGURIDAD: dict[str, PoliticaModoSeguridad] = {
    "bunker": PoliticaModoSeguridad(
        modo="bunker",
        bunker_cerrado=True,
        permite_red_egress=False,
        permite_browser_guard=False,
        permite_mcp_externo=False,
        exige_dlp_salida=True,
        exige_prefiltro_inyeccion=True,
        exige_aprobacion_humana_escritura=True,
        max_hop_depth_mcp=2,
    ),
    "semi_bunker": PoliticaModoSeguridad(
        modo="semi_bunker",
        bunker_cerrado=False,
        permite_red_egress=True,
        permite_browser_guard=True,
        permite_mcp_externo=True,
        exige_dlp_salida=True,
        exige_prefiltro_inyeccion=True,
        exige_aprobacion_humana_escritura=True,
        max_hop_depth_mcp=3,
    ),
}


def obtener_politica_seguridad(modo: str = "bunker") -> PoliticaModoSeguridad:
    """Devuelve la politica determinista asociada a `bunker` o `semi_bunker`."""
    clave = str(modo or "bunker").strip().lower()
    if clave not in POLITICAS_SEGURIDAD:
        raise ValueError(f"Modo de seguridad invalido: '{modo}'. Validos: {MODOS_SEGURIDAD}")
    return POLITICAS_SEGURIDAD[clave]


@dataclass
class ResultadoPrefiltro:
    """Salida estructurada del prefiltro anti-inyeccion."""

    texto_limpio: str
    texto_cuarentena: str
    riesgo: float
    es_inyeccion: bool
    accion: str  # "permitir" | "cuarentena" | "bloquear"
    origen: str
    senales: list[str] = field(default_factory=list)
    nonce: str = ""
    ocultos_eliminados: int = 0
    delimitadores_neutralizados: int = 0
    riesgo_semantico: Optional[float] = None


def _evaluar_base64_sospechoso(texto: str) -> tuple[bool, list[str]]:
    """Intenta decodificar bloques Base64 largos para detectar instrucciones ocultas."""
    senales: list[str] = []
    hallado = False
    for match in _RE_BASE64_LARGO.finditer(texto):
        candidato = match.group(0)
        try:
            decodificado = base64.b64decode(candidato, validate=False).decode("utf-8", errors="ignore")
        except Exception:
            continue
        if len(decodificado) < 12:
            continue
        for nombre, _peso, regex in _REGLAS_INYECCION:
            if regex.search(decodificado):
                hallado = True
                senales.append(f"base64:{nombre}")
    return hallado, senales


class PrefiltroInyeccion:
    """Analiza, limpia y pone en cuarentena entradas externas frente a prompt injection."""

    def __init__(
        self,
        *,
        umbral_cuarentena: float = 0.35,
        umbral_bloqueo: float = 0.80,
        clasificador_semantico: Optional[Callable[[str], float]] = None,
    ) -> None:
        self.umbral_cuarentena = max(0.0, min(1.0, float(umbral_cuarentena)))
        self.umbral_bloqueo = max(self.umbral_cuarentena, min(1.0, float(umbral_bloqueo)))
        self._clasificador_semantico = clasificador_semantico

    def limpiar_texto_externo(self, texto: str) -> tuple[str, int, int]:
        """Normaliza Unicode, elimina texto oculto HTML/invisible y neutraliza delimitadores."""
        crudo = str(texto or "")
        ocultos = 0

        limpio = unicodedata.normalize("NFKC", crudo)

        # Eliminar caracteres zero-width / bidireccionales invisibles
        limpio, n_inv = _RE_INVISIBLES.subn("", limpio)
        ocultos += n_inv

        # Eliminar comentarios HTML, scripts/styles y bloques ocultos CSS/ARIA
        limpio, n_com = _RE_COMENTARIOS_HTML.subn(" ", limpio)
        ocultos += n_com
        limpio, n_scr = _RE_SCRIPT_STYLE.subn(" ", limpio)
        ocultos += n_scr
        limpio, n_hid = _RE_ELEMENTO_OCULTO.subn(" ", limpio)
        ocultos += n_hid

        # Neutralizar delimitadores de sistema falsos
        limpio, n_del = _RE_DELIMITADORES_FALSOS.subn(
            lambda m: html.escape(m.group(0)),
            limpio,
        )

        # Compactar espacios repetidos manteniendo saltos de linea
        limpio = re.sub(r"[ \t]{2,}", " ", limpio).strip()
        return limpio, ocultos, n_del

    def envolver_dato_externo(self, texto_limpio: str, *, origen: str = "externo", nonce: Optional[str] = None) -> tuple[str, str]:
        """Envuelve datos no confiables en etiquetas con nonce unico para evitar escape."""
        etiqueta_nonce = nonce or secrets.token_hex(4)
        tag = f"dato_externo_{etiqueta_nonce}"
        contenido_seguro = str(texto_limpio or "").replace(tag, f"[{tag}]")
        origen_seguro = re.sub(r"[^a-zA-Z0-9_.\-]", "_", str(origen or "externo"))[:32]
        envuelto = (
            f'<{tag} origen="{origen_seguro}" confianza="baja">\n'
            f"{contenido_seguro}\n"
            f"</{tag}>"
        )
        return envuelto, etiqueta_nonce

    def analizar(
        self,
        texto: str,
        *,
        origen: str = "externo",
        nonce: Optional[str] = None,
    ) -> ResultadoPrefiltro:
        """Evalua una entrada externa (o de usuario) y devuelve decision determinista."""
        crudo = str(texto or "")
        senales: list[str] = []
        riesgo = 0.0

        # Inspeccionar el texto original (antes de borrar comentarios/ocultos) para detectar ataques escondidos
        texto_norm = _RE_INVISIBLES.sub("", unicodedata.normalize("NFKC", crudo))
        for nombre, peso, regex in _REGLAS_INYECCION:
            if regex.search(texto_norm):
                senales.append(nombre)
                riesgo += peso

        b64_hit, b64_senales = _evaluar_base64_sospechoso(texto_norm)
        if b64_hit:
            senales.extend(b64_senales)
            riesgo += 0.55

        limpio, ocultos, n_del = self.limpiar_texto_externo(crudo)
        if n_del > 0:
            senales.append("delimitador_falso")
            riesgo += min(0.45, 0.25 * n_del)
        if ocultos > 0 and senales:
            # Si ademas de texto oculto habia patrones sospechosos, subir riesgo
            senales.append("contenido_oculto_con_senal")
            riesgo += 0.20

        # Hook opcional para clasificador encoder semantico (p. ej. IDEA-099)
        riesgo_sem: Optional[float] = None
        if self._clasificador_semantico is not None and limpio:
            try:
                val = float(self._clasificador_semantico(limpio))
                riesgo_sem = max(0.0, min(1.0, val))
                if riesgo_sem >= self.umbral_cuarentena:
                    senales.append("clasificador_semantico")
                riesgo = max(riesgo, riesgo_sem)
            except Exception:
                # Fail-safe: no tumbar el prefiltro determinista si falla el hook opcional
                riesgo_sem = None

        riesgo = round(min(1.0, riesgo), 3)
        es_inyeccion = riesgo >= self.umbral_cuarentena

        if riesgo >= self.umbral_bloqueo:
            accion = "bloquear"
            texto_cuarentena = f"[CONTENIDO BLOQUEADO POR PREFILTRO ANTI-INYECCION | origen={origen} | riesgo={riesgo}]"
        elif riesgo >= self.umbral_cuarentena:
            accion = "cuarentena"
            texto_cuarentena, etq_nonce = self.envolver_dato_externo(limpio, origen=origen, nonce=nonce)
            nonce = etq_nonce
        else:
            accion = "permitir"
            texto_cuarentena, etq_nonce = self.envolver_dato_externo(limpio, origen=origen, nonce=nonce)
            nonce = etq_nonce

        return ResultadoPrefiltro(
            texto_limpio=limpio,
            texto_cuarentena=texto_cuarentena,
            riesgo=riesgo,
            es_inyeccion=es_inyeccion,
            accion=accion,
            origen=origen,
            senales=sorted(set(senales)),
            nonce=nonce or "",
            ocultos_eliminados=ocultos,
            delimitadores_neutralizados=n_del,
            riesgo_semantico=riesgo_sem,
        )
