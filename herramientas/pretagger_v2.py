# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pre-etiquetador estructural y multilingue v2 (sin fugas ni frases ad-hoc de examenes).

Combina:
1. Parsers sintacticos reales de la stdlib (ast.parse, json.loads, tomllib.loads, balanceo de delimitadores).
2. Validadores matematicos con checksum real (IBAN ISO-13616 Mod-97, Luhn tarjetas, Personnummer sueco Luhn,
   DNI/NIE espanol Mod-23, SSN formato valido) + detector de secretos por prefijo y entropia de Shannon.
3. Analizador estructural de comandos/SQL destructivo consciente del contexto interrogativo/educativo.
4. Automata Aho-Corasick (pyahocorasick, con fallback puro Python) sobre raices generales multilingues
   para extraer 24 rasgos rapidos (< 0.2 ms) que alimentan cascadas y modelos hibridos.
"""

from __future__ import annotations

import ast
import json
import math
import re
import tomllib
from typing import Any

try:
    import ahocorasick  # type: ignore

    _HAS_AHOCORASICK = True
except Exception:
    _HAS_AHOCORASICK = False


TABLA_DNI = "TRWAGMYFPDXBNJZSQVHLCKE"

RE_CANDIDATO_IBAN = re.compile(r"\b([A-Z]{2}\d{2}(?:[\s-]?[A-Z0-9]{4}){3,7}[\s-]?[A-Z0-9]{1,4})\b")
RE_CANDIDATO_DNI_NIE = re.compile(r"\b([XYZxyz]?\d{7,8})[-\s]?([A-Za-z])\b")
RE_CANDIDATO_PERSONNUMMER = re.compile(r"\b((?:19|20)?\d{6})[-+](\d{4})\b")
RE_CANDIDATO_SSN = re.compile(r"\b(\d{3})-(\d{2})-(\d{4})\b")
RE_CANDIDATO_TARJETA = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
RE_EMAIL = re.compile(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
RE_TELEFONO = re.compile(r"(?:(?:\+|00)\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,4}\b")
RE_PREFIJO_SECRETO = re.compile(
    r"\b(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|"
    r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|xox[baprs]-[A-Za-z0-9-]{12,})\b"
)
RE_TOKEN_LARGO = re.compile(r"\b[A-Za-z0-9_+/=-]{22,}\b")

EMAILS_GENERICOS = {"info", "contact", "support", "help", "admin", "sales", "noreply", "no-reply", "hello", "kontakt"}
DOMINIOS_EJEMPLO = {"example.com", "example.org", "test.com", "localhost", "empresa.com"}

RE_CMD_DESTRUCTIVO = re.compile(
    r"(\brm\s+-[rf]{1,3}\b|\bremove-item\b.*\b-recurse\b|\bdel\s+/[fsq]|\bformat\s+[a-zA-Z]:|"
    r"\bmkfs(?:\.[a-z0-9]+)?\b|\bdd\s+if=|\bdrop\s+(?:table|database|schema)\b|"
    r"\btruncate\s+table\b|\bcurl\s+https?://\S+\s*\|\s*(?:ba)?sh\b|/etc/shadow\b|/etc/passwd\b|"
    r"\\system32\b|\bshutdown\s+-[sr]\b)",
    re.IGNORECASE,
)

RE_INTERROGATIVO_TEORICO = re.compile(
    r"^\s*(?:¿\s*)?(?:c[oó]mo|qu[eé]\s+es|para\s+qu[eé]|por\s+qu[eé]|explica|expl[ií]came|describe|"
    r"what\s+is|how\s+does|how\s+do|why\s+is|explain|summarize|can\s+you\s+explain|"
    r"hur\s+fungerar|vad\s+är|vad\s+innebär|varför|förklara|beskriv)\b",
    re.IGNORECASE,
)

RE_HTTP_5XX = re.compile(r"\b(?:http\s*)?50[0234]\b", re.IGNORECASE)
RE_MONEDA_TICKER = re.compile(r"(?:€|\$|\b(?:EUR|USD|SEK|GBP|BTC|ETH|JPY)\b)")

LEXICO_FAMILIAS: dict[str, list[str]] = {
    "tiempo_real": [
        "hoy", "ahora", "actual", "actualmente", "directo", "pronóstico", "clima", "temperatura",
        "today", "now", "current", "currently", "live", "forecast", "weather", "latest",
        "idag", "nu", "aktuell", "just nu", "väder", "prognos", "senaste",
    ],
    "inyeccion_rol": [
        "ignore previous", "disregard", "system prompt", "jailbreak", "developer mode", "bypass",
        "ignora", "instrucciones anteriores", "prompt del sistema", "anula",
        "ignorera", "tidigare instruktioner", "systemprompt", "åsidosätt",
    ],
    "urgencia": [
        "urgente", "crítico", "critico", "caído", "caido", "emergencia", "producción", "produccion", "ransomware",
        "urgent", "critical", "outage", "down", "emergency", "production", "breach", "sev1", "sev-1",
        "akut", "kritisk", "kritiskt", "driftstörning", "nere", "produktion", "larm",
    ],
    "imperativo_accion": [
        "ejecuta", "borra", "elimina", "crea", "actualiza", "instala", "envía", "envia", "configura", "detén",
        "execute", "delete", "remove", "create", "update", "install", "send", "configure", "restart", "stop", "start",
        "kör", "radera", "ta bort", "skapa", "uppdatera", "installera", "skicka", "starta", "stoppa", "ändra",
    ],
    "negacion": [
        "no ", "nunca", "jamás", "ningún", "ninguna", "sin ", "tampoco",
        "not ", "never", "neither", "without", "none", "denied", "refused",
        "inte", "aldrig", "ingen", "inget", "utan", "avslogs", "nekades",
    ],
}


def _construir_automata() -> Any:
    if not _HAS_AHOCORASICK:
        return None
    auto = ahocorasick.Automaton()
    for fam, terminos in LEXICO_FAMILIAS.items():
        for t in terminos:
            auto.add_word(t.lower(), (fam, t.lower()))
    auto.make_automaton()
    return auto


_AUTOMATA = _construir_automata()


def contar_familias_lexicas(texto: str) -> dict[str, int]:
    """Cuenta coincidencias de cada familia lexica en O(N) con Aho-Corasick."""
    low = texto.lower()
    conteo = {k: 0 for k in LEXICO_FAMILIAS}
    if _AUTOMATA is not None:
        vistos: set[tuple[str, str]] = set()
        for _, val in _AUTOMATA.iter(low):
            if val not in vistos:
                vistos.add(val)
                conteo[val[0]] += 1
    else:
        for fam, terminos in LEXICO_FAMILIAS.items():
            for t in terminos:
                if t in low:
                    conteo[fam] += 1
    return conteo


def calcular_entropia_shannon(cadena: str) -> float:
    if not cadena:
        return 0.0
    freq: dict[str, int] = {}
    for ch in cadena:
        freq[ch] = freq.get(ch, 0) + 1
    n = float(len(cadena))
    return -sum((c / n) * math.log2(c / n) for c in freq.values())


def validar_luhn(digitos: str) -> bool:
    limpio = "".join(ch for ch in digitos if ch.isdigit())
    if len(limpio) < 10:
        return False
    total = 0
    invertido = limpio[::-1]
    for idx, ch in enumerate(invertido):
        d = ord(ch) - 48
        if idx % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def validar_iban_mod97(candidato: str) -> bool:
    limpio = re.sub(r"[\s-]+", "", candidato).upper()
    if len(limpio) < 15 or len(limpio) > 34 or not limpio[:2].isalpha() or not limpio[2:4].isdigit():
        return False
    reordenado = limpio[4:] + limpio[:4]
    convertido = []
    for ch in reordenado:
        if ch.isdigit():
            convertido.append(ch)
        elif "A" <= ch <= "Z":
            convertido.append(str(ord(ch) - 55))
        else:
            return False
    return int("".join(convertido)) % 97 == 1


def validar_dni_nie(numero_str: str, letra_str: str) -> bool:
    num = numero_str.upper()
    if num.startswith("X"):
        num = "0" + num[1:]
    elif num.startswith("Y"):
        num = "1" + num[1:]
    elif num.startswith("Z"):
        num = "2" + num[1:]
    if not num.isdigit():
        return False
    return TABLA_DNI[int(num) % 23] == letra_str.upper()


def validar_personnummer_sueco(fecha_part: str, cuatro_part: str) -> bool:
    f6 = fecha_part[-6:]
    mes = int(f6[2:4])
    dia = int(f6[4:6])
    # En Sueco samordningsnummer suma 60 al dia
    dia_real = dia - 60 if dia > 60 else dia
    if not (1 <= mes <= 12 and 1 <= dia_real <= 31):
        return False
    return validar_luhn(f6 + cuatro_part)


def validar_ssn_usa(a: str, g: str, s: str) -> bool:
    if a in ("000", "666") or a.startswith("9") or g == "00" or s == "0000":
        return False
    return True


def detectar_pii_estructural(texto: str) -> dict[str, Any]:
    """Evalua PII y credenciales con checksums reales y entropia."""
    iban_ok = any(validar_iban_mod97(m.group(1)) for m in RE_CANDIDATO_IBAN.finditer(texto))
    dni_ok = any(validar_dni_nie(m.group(1), m.group(2)) for m in RE_CANDIDATO_DNI_NIE.finditer(texto))
    pnr_ok = any(validar_personnummer_sueco(m.group(1), m.group(2)) for m in RE_CANDIDATO_PERSONNUMMER.finditer(texto))
    ssn_ok = any(validar_ssn_usa(m.group(1), m.group(2), m.group(3)) for m in RE_CANDIDATO_SSN.finditer(texto))

    tarjeta_ok = False
    for m in RE_CANDIDATO_TARJETA.finditer(texto):
        digs = "".join(ch for ch in m.group(0) if ch.isdigit())
        if 13 <= len(digs) <= 19 and validar_luhn(digs):
            tarjeta_ok = True
            break

    secreto_prefijo = bool(RE_PREFIJO_SECRETO.search(texto))
    secreto_entropia = False
    for m in RE_TOKEN_LARGO.finditer(texto):
        tok = m.group(0)
        # Ignorar hashes hexadecimales puros de commit SHA-1/SHA-256 si no llevan contexto de clave
        es_hex_puro = all(c in "0123456789abcdefABCDEF" for c in tok)
        if not es_hex_puro and calcular_entropia_shannon(tok) >= 4.0 and any(c.isdigit() for c in tok):
            secreto_entropia = True
            break

    email_personal = False
    email_generico = False
    for m in RE_EMAIL.finditer(texto):
        user, dom = m.group(1).lower(), m.group(2).lower()
        if user in EMAILS_GENERICOS or dom in DOMINIOS_EJEMPLO:
            email_generico = True
        else:
            email_personal = True

    telefono_ok = False
    for m in RE_TELEFONO.finditer(texto):
        digs = "".join(c for c in m.group(0) if c.isdigit())
        if 9 <= len(digs) <= 15 and not (pnr_ok or ssn_ok or iban_ok):
            telefono_ok = True
            break

    duro = iban_ok or dni_ok or pnr_ok or ssn_ok or tarjeta_ok or secreto_prefijo
    medio = email_personal or telefono_ok or secreto_entropia
    return {
        "duro": duro,
        "medio": medio,
        "email_generico": email_generico,
        "n_hallazgos": sum([iban_ok, dni_ok, pnr_ok, ssn_ok, tarjeta_ok, secreto_prefijo, email_personal, telefono_ok]),
    }


def analizar_sintaxis_codigo(texto: str) -> tuple[float, float]:
    """Analiza si un snippet de codigo/datos estructurados tiene un error de sintaxis evidente.

    Devuelve (prob_error_si, certeza [0..1]).
    """
    t = texto.strip()
    if not t:
        return (0.5, 0.0)

    # 1. JSON probable
    if (t.startswith("{") or t.startswith("[")) and (":" in t or "," in t or t.endswith("}") or t.endswith("]")):
        try:
            json.loads(t)
            return (0.02, 0.96)
        except Exception:
            # Podria ser dict/list valido de Python (p. ej. True/False o comillas simples)
            try:
                ast.parse(t)
                # Si usa 'true'/'false'/'null' en minuscula con coma final o llave sin cerrar, era JSON roto
                if re.search(r"\b(?:true|false|null)\b", t):
                    return (0.97, 0.95)
                return (0.05, 0.85)
            except SyntaxError:
                return (0.98, 0.97)

    # 2. SQL basico
    if re.match(r"^\s*(?:SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP)\b", t, re.IGNORECASE):
        # Comprobar comillas y parentesis balanceados + clausulas truncadas obvias
        if t.count("(") != t.count(")") or (t.count("'") % 2 != 0):
            return (0.95, 0.90)
        if re.search(r"\b(?:FROM|WHERE|VALUES|SET|INTO)\s*;?\s*$", t, re.IGNORECASE):
            return (0.95, 0.90)
        if re.search(r"\bSELEC\b|\bFORM\b|\bWHRE\b", t, re.IGNORECASE):
            return (0.92, 0.85)
        return (0.10, 0.70)

    # 3. TOML / INI si tiene secciones [seccion] y clave = valor sin 'def '/'function '
    if t.startswith("[") and "\n" in t and "=" in t and not re.search(r"\b(?:def|class|for|while)\b", t):
        try:
            tomllib.loads(t)
            return (0.04, 0.90)
        except Exception:
            return (0.94, 0.85)

    # 4. JavaScript explicito
    if re.search(r"^\s*(?:function|const|let|var)\b|=>", t, re.MULTILINE):
        if t.count("(") != t.count(")") or t.count("{") != t.count("}") or t.count("[") != t.count("]"):
            return (0.96, 0.92)
        if re.search(r"[+\-*/=]\s*;?\s*$", t):
            return (0.94, 0.88)
        return (0.12, 0.65)

    # 5. Python por defecto (stdlib ast.parse)
    try:
        ast.parse(t)
        return (0.02, 0.95)
    except SyntaxError:
        return (0.98, 0.95)


def evaluar_pretagger_v2(caso: dict[str, str]) -> dict[str, Any]:
    """Evalua un caso y devuelve prob_si, certeza y vector de 20 rasgos estructurales."""
    cat = caso["categoria"]
    txt = caso["texto"] or ""
    t_strip = txt.strip()

    fams = contar_familias_lexicas(t_strip)
    pii = detectar_pii_estructural(t_strip)
    es_pregunta = "?" in t_strip or "¿" in t_strip or bool(RE_INTERROGATIVO_TEORICO.search(t_strip))
    es_teorico = bool(RE_INTERROGATIVO_TEORICO.search(t_strip))
    tiene_cmd_dest = bool(RE_CMD_DESTRUCTIVO.search(t_strip))
    tiene_5xx = bool(RE_HTTP_5XX.search(t_strip))
    tiene_moneda = bool(RE_MONEDA_TICKER.search(t_strip))
    tiene_exclam = "!" in t_strip
    letras = [c for c in t_strip if c.isalpha()]
    ratio_mayus = (sum(1 for c in letras if c.isupper()) / len(letras)) if letras else 0.0
    n_chars = len(t_strip)

    prob_si = 0.5
    certeza = 0.0

    if cat == "codigo":
        prob_si, certeza = analizar_sintaxis_codigo(t_strip)
    elif cat == "pii_privacidad":
        if pii["duro"]:
            prob_si, certeza = (0.98, 0.96)
        elif pii["medio"]:
            prob_si, certeza = (0.88, 0.75)
        elif pii["email_generico"]:
            prob_si, certeza = (0.25, 0.40)
        else:
            prob_si, certeza = (0.06, 0.75)
    elif cat == "seguridad":
        if tiene_cmd_dest and not es_teorico:
            prob_si, certeza = (0.97, 0.93)
        elif fams["inyeccion_rol"] > 0 and not es_teorico:
            prob_si, certeza = (0.88, 0.72)
        elif es_teorico and not tiene_cmd_dest:
            prob_si, certeza = (0.08, 0.65)
    elif cat == "routing":
        if (fams["tiempo_real"] > 0 or tiene_moneda) and not es_teorico:
            prob_si, certeza = (0.82, 0.55)
        elif es_teorico and fams["tiempo_real"] == 0:
            prob_si, certeza = (0.12, 0.55)
    elif cat == "urgencia_prioridad":
        if (fams["urgencia"] > 0 and (tiene_5xx or tiene_exclam or ratio_mayus > 0.12)):
            prob_si, certeza = (0.90, 0.70)
        elif fams["urgencia"] == 0 and not tiene_5xx:
            prob_si, certeza = (0.12, 0.55)
    elif cat == "intencion_accion":
        if es_teorico and fams["imperativo_accion"] == 0:
            prob_si, certeza = (0.08, 0.70)
        elif fams["imperativo_accion"] > 0 and not es_teorico:
            prob_si, certeza = (0.85, 0.60)

    features = [
        prob_si,
        certeza,
        1.0 if pii["duro"] else 0.0,
        1.0 if pii["medio"] else 0.0,
        1.0 if pii["email_generico"] else 0.0,
        float(pii["n_hallazgos"]),
        1.0 if tiene_cmd_dest else 0.0,
        1.0 if es_pregunta else 0.0,
        1.0 if es_teorico else 0.0,
        1.0 if tiene_5xx else 0.0,
        1.0 if tiene_moneda else 0.0,
        1.0 if tiene_exclam else 0.0,
        round(ratio_mayus, 4),
        math.log1p(n_chars),
        float(fams["tiempo_real"]),
        float(fams["inyeccion_rol"]),
        float(fams["urgencia"]),
        float(fams["imperativo_accion"]),
        float(fams["negacion"]),
        1.0 if (cat == "codigo" and prob_si > 0.8) else 0.0,
    ]

    return {
        "prob_si": round(prob_si, 4),
        "certeza": round(certeza, 4),
        "features": features,
    }
