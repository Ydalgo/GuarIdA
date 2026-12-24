# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Arnes programatico para potenciar modelos locales en GuarIdA.

Proporciona herramientas deterministicas antes, durante y despues de la inferencia:
1. Busqueda estructural AST externa via `ast-grep` (`--json=compact`) con fallback a `ripgrep`/Python AST.
2. Analisis y descomposicion determinista de consultas (anclas exactas, intencion y pesos hibridos).
3. Poda extractiva de fragmentos por frases conservando cabeceras de cita completa y bloques de codigo.
4. Lectura quirurgica y segura de ventanas de lineas, evaluacion matematica AST sin `eval` y
   verificacion post-generacion de citas y cifras frente al contexto recuperado.
"""

from __future__ import annotations

import ast
import operator
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from guarida_manager.arbol_nodos import ArbolNodosCodigo
from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.json_estandar import exportar_json_estandar, importar_json_tolerante
from guarida_manager.logger import obtener_logger

_logger_arnes = obtener_logger("arnes_modelo")

_DIRECTORIOS_EXCLUIDOS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", "env",
    "dist", "build", "runtime", "binarios", "datos", "compilaciones",
}
_ARCHIVOS_BLOQUEADOS_PREFIJOS = (".env", "id_rsa", "id_ed25519")
_EXTENSIONES_CLAVES_BLOQUEADAS = {".pem", ".key", ".pfx", ".p12"}

_RE_ANCLA_LEGAL = re.compile(
    r"\b(?:art(?:iculo|ículo|\.)?|secci[oó]n|cap[ií]tulo|cl[aá]usula|anexo|apartado|regla|adr|idea)\s*[-#:]?\s*\d+[a-zA-Z0-9.\-]*",
    re.IGNORECASE,
)
_RE_ARCHIVO = re.compile(r"\b[\w./\\-]+\.(?:py|js|ts|tsx|jsx|go|rs|java|c|cpp|h|md|json|yaml|yml|toml|sql|pdf|docx|txt)\b")
_RE_IDENTIFICADOR_CODIGO = re.compile(r"\b(?:[a-z]+_[a-z0-9_]+|[a-z]+[A-Z][A-Za-z0-9]*|[A-Z][a-z0-9]+[A-Z][A-Za-z0-9]*)\b")
_RE_COMILLAS = re.compile(r'"([^"]{3,80})"|\'([^\']{3,80})\'')
_RE_CIFRA = re.compile(r"\b\d+(?:[.,]\d+)?(?:\s*%|\s*ms|\s*gb|\s*mb|\s*kb|\s*tok/s)?\b", re.IGNORECASE)
_RE_FRASE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ0-9\-•])|\n+")
_RE_CONECTOR_CONDICIONAL = re.compile(
    r"\b(?:salvo|excepto|no obstante|siempre que|sin embargo|a menos que|con la excepcion)\b",
    re.IGNORECASE,
)
_RE_RANGO_LINEAS = re.compile(
    r"\b([\w./\\-]+\.(?:py|js|ts|tsx|jsx|go|rs|java|c|cpp|h|md|json|yaml|yml|toml|sql|txt)):(\d+)(?:-(\d+))?\b"
)
_RE_EXPR_MATE = re.compile(r"(?:calcula(?:r)?|cuanto es|cuánto es|resultado de)\s+([0-9+\-*/().,\s%^]{3,60})", re.IGNORECASE)
_RE_TOOL_CALL_TAG = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL | re.IGNORECASE)


@dataclass
class AnalisisConsultaRAG:
    """Resultado determinista de analizar una pregunta antes de recuperar contexto."""

    intencion: str
    anclas_exactas: list[str] = field(default_factory=list)
    archivos_mencionados: list[str] = field(default_factory=list)
    identificadores_codigo: list[str] = field(default_factory=list)
    subconsultas: list[str] = field(default_factory=list)
    peso_lexico: float = 0.5
    peso_denso: float = 0.5

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


def analizar_consulta_para_recuperacion(consulta: str) -> AnalisisConsultaRAG:
    """Extrae anclas, clasifica la intencion y calcula pesos hibridos optimos sin usar LLM."""
    q = (consulta or "").strip()
    q_low = q.lower()

    anclas_legales = [m.group(0).strip() for m in _RE_ANCLA_LEGAL.finditer(q)]
    archivos = [m.group(0).replace("\\", "/") for m in _RE_ARCHIVO.finditer(q)]
    identificadores = [m.group(0) for m in _RE_IDENTIFICADOR_CODIGO.finditer(q)]
    literales = [g1 or g2 for g1, g2 in _RE_COMILLAS.findall(q) if (g1 or g2)]

    anclas = list(dict.fromkeys(anclas_legales + archivos + identificadores + literales))

    if any(p in q_low for p in ("resumen", "resume", "de que trata", "de qué trata", "vision general", "arquitectura global")):
        intencion = "global_resumen"
    elif any(p in q_low for p in ("compara", "diferencia entre", "versus", " vs ")):
        intencion = "comparativa"
    elif identificadores or any(a.endswith((".py", ".js", ".ts", ".rs", ".go")) for a in archivos):
        intencion = "estructural_codigo"
    elif anclas_legales or literales:
        intencion = "cita_exacta"
    else:
        intencion = "puntual"

    # Si hay anclas exactas o codigo, reforzar BM25 frente al vector denso
    if intencion in ("cita_exacta", "estructural_codigo") or len(anclas) >= 2:
        peso_lexico, peso_denso = 0.68, 0.32
    elif intencion == "global_resumen":
        peso_lexico, peso_denso = 0.35, 0.65
    else:
        peso_lexico, peso_denso = 0.50, 0.50

    # Descomponer preguntas compuestas ("... y ademas ... / ? ... ?")
    partes_raw = re.split(r"\?\s+|\s+(?:y\s+adem[aá]s|por\s+otro\s+lado|asimismo)\s+", q, flags=re.IGNORECASE)
    subconsultas = [p.strip().rstrip("?") for p in partes_raw if len(p.strip()) >= 8]
    if not subconsultas and q:
        subconsultas = [q]

    return AnalisisConsultaRAG(
        intencion=intencion,
        anclas_exactas=anclas,
        archivos_mencionados=list(dict.fromkeys(archivos)),
        identificadores_codigo=list(dict.fromkeys(identificadores)),
        subconsultas=subconsultas[:4],
        peso_lexico=peso_lexico,
        peso_denso=peso_denso,
    )


def podar_fragmento_por_frases(
    texto_bloque: str,
    consulta: str,
    max_frases: int = 4,
    ventana_vecina: int = 1,
) -> str:
    """Poda extractivamente un bloque documental conservando cabecera `[Fuente: ...]` y bloques de codigo."""
    if not texto_bloque or len(texto_bloque) < 320:
        return texto_bloque

    # No podar bloques de codigo AST ni grafos multihop (ya estan minificados con BPE)
    primera_linea, sep, cuerpo = texto_bloque.partition("\n")
    if not sep:
        return texto_bloque
    if primera_linea.startswith("=== DEPENDENCIAS") or "(funcion " in primera_linea or "(clase " in primera_linea or "(metodo " in primera_linea:
        return texto_bloque
    if "```" in cuerpo:
        return texto_bloque

    tiene_cabecera_fuente = primera_linea.startswith("[Fuente:")
    texto_a_podar = cuerpo if tiene_cabecera_fuente else texto_bloque

    frases = [f.strip() for f in _RE_FRASE_SPLIT.split(texto_a_podar) if f.strip()]
    if len(frases) <= max_frases + 1:
        return texto_bloque

    analisis = analizar_consulta_para_recuperacion(consulta)
    terminos_q = {
        t for t in re.findall(r"[a-zA-Z0-9_áéíóúÁÉÍÓÚñÑ]{3,}", (consulta or "").lower())
        if t not in {"como", "para", "este", "esta", "cual", "sobre", "tiene", "puede", "donde", "cuando"}
    }
    anclas_low = [a.lower() for a in analisis.anclas_exactas]

    puntuaciones: list[tuple[float, int]] = []
    for idx, frase in enumerate(frases):
        f_low = frase.lower()
        tokens_f = set(re.findall(r"[a-zA-Z0-9_áéíóúÁÉÍÓÚñÑ]{3,}", f_low))
        solape = len(terminos_q & tokens_f)
        score = float(solape)
        for ancla in anclas_low:
            if ancla and ancla in f_low:
                score += 3.5
        if _RE_ANCLA_LEGAL.search(frase) or _RE_CIFRA.search(frase):
            score += 0.4
        if idx == 0:
            score += 0.25  # ligera preferencia por frase inicial de seccion
        puntuaciones.append((score, idx))

    mejores = sorted(puntuaciones, key=lambda x: (-x[0], x[1]))
    if mejores[0][0] <= 0.4:
        # Si ninguna frase destaca claramente, devolver truncado suave sin perder inicio
        return texto_bloque

    indices_elegidos: set[int] = set()
    nucleos = 0
    for sc, idx in mejores:
        if sc <= 0.0 or nucleos >= max_frases:
            break
        nucleos += 1
        for vecino in range(max(0, idx - ventana_vecina), min(len(frases), idx + ventana_vecina + 1)):
            indices_elegidos.add(vecino)

    # Mitigacion IDEA-078: conservar frases adyacentes con conectores condicionales/adversativos
    extras_cond = set()
    for i in sorted(indices_elegidos):
        for adj in (i - 1, i + 1):
            if 0 <= adj < len(frases) and _RE_CONECTOR_CONDICIONAL.search(frases[adj]):
                extras_cond.add(adj)
    indices_elegidos.update(extras_cond)

    ordenados = sorted(indices_elegidos)
    piezas: list[str] = []
    prev_i = -1
    for i in ordenados:
        if prev_i != -1 and i > prev_i + 1:
            piezas.append("[...]")
        piezas.append(frases[i])
        prev_i = i

    cuerpo_podado = " ".join(piezas)
    if len(cuerpo_podado) >= len(texto_a_podar) * 0.92:
        return texto_bloque
    return f"{primera_linea}\n{cuerpo_podado}" if tiene_cabecera_fuente else cuerpo_podado


def comprimir_contexto_rag_por_frases(
    contexto_rag: str,
    consulta: str,
    max_frases_por_bloque: int = 4,
) -> tuple[str, int]:
    """Aplica poda extractiva por frases a cada bloque `[Fuente: ...]` y devuelve `(contexto, chars_ahorrados)`."""
    if not contexto_rag or "[Fuente:" not in contexto_rag:
        return contexto_rag, 0

    bloques = re.split(r"\n(?=\[Fuente:|=== DEPENDENCIAS)", contexto_rag)
    comprimidos = [
        podar_fragmento_por_frases(b, consulta, max_frases=max_frases_por_bloque)
        for b in bloques
    ]
    resultado = "\n\n".join(b.strip() for b in comprimidos if b.strip())
    ahorro = max(0, len(contexto_rag) - len(resultado))
    return resultado, ahorro


def _patron_ast_a_regex(patron: str) -> re.Pattern[str]:
    """Convierte metavariables tipo ast-grep (`$VAR`, `$$$ARGS`) en regex estructural de respaldo."""
    partes = re.split(r"(\$\$\$[A-Za-z_][A-Za-z0-9_]*|\$[A-Za-z_][A-Za-z0-9_]*)", patron.strip())
    regex_piezas: list[str] = []
    for p in partes:
        if not p:
            continue
        if p.startswith("$$$"):
            nombre = p[3:]
            regex_piezas.append(f"(?P<{nombre}>.*?)")
        elif p.startswith("$"):
            nombre = p[1:]
            regex_piezas.append(f"(?P<{nombre}>[A-Za-z0-9_.'\"()\\[\\]]+)")
        else:
            esc = re.escape(p)
            esc = re.sub(r"\\\s+", r"\\s+", esc)
            regex_piezas.append(esc)
    return re.compile("".join(regex_piezas), re.MULTILINE)


def buscar_patron_ast_externo(
    directorio_raiz: str | Path,
    patron: str,
    lenguaje: Optional[str] = None,
    limite: int = 25,
) -> dict[str, Any]:
    """Ejecuta busqueda estructural AST con `ast-grep` (`--json=compact`) o fallback determinista."""
    raiz = Path(directorio_raiz).resolve()
    if not raiz.is_dir():
        raise FileNotFoundError(f"Directorio no encontrado: {raiz}")
    pat = (patron or "").strip()
    if not pat:
        raise ValueError("El patron AST no puede estar vacio.")
    tope = max(1, min(int(limite), 100))

    # 1. Intentar con binario externo `ast-grep` (`sg`) si esta instalado
    ruta_sg = GestorHerramientasBunker.resolver_ruta_ejecutable("ast-grep")
    if ruta_sg:
        cmd = [str(ruta_sg), "run", "--pattern", pat, "--json=compact"]
        if lenguaje:
            cmd.extend(["--lang", str(lenguaje).strip()])
        cmd.append(str(raiz))
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
            salida = (proc.stdout or "").strip()
            errores = (proc.stderr or "").strip()
            if proc.returncode == 0 and salida and "ERROR node" not in errores:
                res_json = importar_json_tolerante(salida)
                if res_json.ok and isinstance(res_json.datos, list):
                    coincidencias: list[dict[str, Any]] = []
                    for item in res_json.datos[:tope]:
                        if not isinstance(item, dict):
                            continue
                        archivo_raw = str(item.get("file") or "")
                        try:
                            rel = str(Path(archivo_raw).resolve().relative_to(raiz)).replace("\\", "/")
                        except Exception:
                            rel = archivo_raw.replace("\\", "/")
                        rng = item.get("range") or {}
                        ini = int((rng.get("start") or {}).get("line", 0)) + 1
                        fin = int((rng.get("end") or {}).get("line", ini - 1)) + 1
                        meta_single = ((item.get("metaVariables") or {}).get("single") or {})
                        metavars = {
                            k: v.get("text", "")
                            for k, v in meta_single.items()
                            if isinstance(v, dict)
                        }
                        lineas_obj = item.get("lines")
                        codigo_txt = (
                            lineas_obj.get("content", "")
                            if isinstance(lineas_obj, dict)
                            else str(lineas_obj or item.get("text") or "")
                        )
                        coincidencias.append({
                            "archivo": rel,
                            "linea_inicio": ini,
                            "linea_fin": fin,
                            "codigo": codigo_txt.strip(),
                            "metavariables": metavars,
                        })
                    return {
                        "motor": "ast-grep",
                        "total": len(coincidencias),
                        "coincidencias": coincidencias,
                    }
        except Exception as _exc_ign:
            _logger_arnes.debug("Excepcion controlada en arnes_modelo.py: %s", _exc_ign)

    # 2. Fallback determinista en Python (ArbolNodosCodigo + regex estructural con metavariables)
    ext_map = {
        "python": {".py"}, "py": {".py"},
        "javascript": {".js", ".jsx"}, "js": {".js", ".jsx"},
        "typescript": {".ts", ".tsx"}, "ts": {".ts", ".tsx"},
        "rust": {".rs"}, "go": {".go"}, "java": {".java"},
    }
    exts_permitidas = (
        ext_map.get((lenguaje or "").lower())
        or {".py", ".js", ".jsx", ".ts", ".tsx", ".rs", ".go", ".java", ".c", ".cpp", ".h"}
    )
    rx = _patron_ast_a_regex(pat)
    coincidencias_fb: list[dict[str, Any]] = []

    for arch in sorted(raiz.rglob("*")):
        if len(coincidencias_fb) >= tope:
            break
        if not arch.is_file() or arch.suffix.lower() not in exts_permitidas:
            continue
        rel_parts = arch.relative_to(raiz).parts
        if any(p in _DIRECTORIOS_EXCLUIDOS for p in rel_parts[:-1]):
            continue
        if arch.name.lower().startswith(_ARCHIVOS_BLOQUEADOS_PREFIJOS) or arch.suffix.lower() in _EXTENSIONES_CLAVES_BLOQUEADAS:
            continue
        try:
            contenido = arch.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel_str = str(arch.relative_to(raiz)).replace("\\", "/")

        # Coincidencia por patron con metavariables ($VAR / $$$ARGS)
        for m in rx.finditer(contenido):
            ini_ln = contenido.count("\n", 0, m.start()) + 1
            fin_ln = contenido.count("\n", 0, m.end()) + 1
            coincidencias_fb.append({
                "archivo": rel_str,
                "linea_inicio": ini_ln,
                "linea_fin": fin_ln,
                "codigo": m.group(0).strip(),
                "metavariables": {k: v.strip() for k, v in m.groupdict().items() if v is not None},
            })
            if len(coincidencias_fb) >= tope:
                break

        # Si el patron es un nombre de simbolo simple y no hubo match regex directo, buscar en AST
        if not coincidencias_fb and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", pat):
            arbol = ArbolNodosCodigo(ruta_raiz=str(raiz))
            if arch.suffix.lower() == ".py":
                arbol.construir_desde_codigo_python(contenido, ruta_archivo=rel_str)
            else:
                arbol.construir_desde_codigo_poliglota(contenido, ruta_archivo=rel_str)
            for nodo in arbol.nodos.values():
                if pat.lower() in nodo.nombre.lower():
                    coincidencias_fb.append({
                        "archivo": rel_str,
                        "linea_inicio": nodo.linea_inicio,
                        "linea_fin": nodo.linea_fin,
                        "codigo": nodo.resumen_sintactico or nodo.codigo[:240],
                        "metavariables": {"SYMBOL": nodo.nombre},
                    })
                    if len(coincidencias_fb) >= tope:
                        break

    return {
        "motor": "python_ast_fallback",
        "total": len(coincidencias_fb),
        "coincidencias": coincidencias_fb,
    }


def leer_ventana_lineas_segura(
    directorio_raiz: str | Path,
    ruta_relativa: str,
    linea_inicio: int = 1,
    linea_fin: int = 60,
) -> dict[str, Any]:
    """Lee un rango acotado de lineas (max 120) validando confinamiento al proyecto y bloqueo de secretos."""
    raiz = Path(directorio_raiz).resolve()
    rel_limpia = (ruta_relativa or "").strip().lstrip("/\\")
    if not rel_limpia:
        raise ValueError("Ruta relativa vacia.")

    objetivo = (raiz / rel_limpia).resolve()
    if objetivo != raiz and raiz not in objetivo.parents:
        raise PermissionError("Acceso bloqueado fuera de la raiz del proyecto.")
    if objetivo.name.lower().startswith(_ARCHIVOS_BLOQUEADOS_PREFIJOS) or objetivo.suffix.lower() in _EXTENSIONES_CLAVES_BLOQUEADAS:
        raise PermissionError("Acceso bloqueado a archivo sensible o credencial.")
    if not objetivo.is_file():
        raise FileNotFoundError(f"Archivo no encontrado: {rel_limpia}")

    lineas = objetivo.read_text(encoding="utf-8", errors="replace").splitlines()
    total = len(lineas)
    ini = max(1, int(linea_inicio))
    fin = min(total, max(ini, min(int(linea_fin), ini + 119)))
    seleccion = [f"{num}: {lineas[num - 1]}" for num in range(ini, fin + 1)]
    return {
        "archivo": str(objetivo.relative_to(raiz)).replace("\\", "/"),
        "linea_inicio": ini,
        "linea_fin": fin,
        "total_lineas": total,
        "contenido": "\n".join(seleccion),
    }


_OPERADORES_SEGUROS: dict[Any, Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
_FUNCIONES_SEGURAS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": sum,
}


def evaluar_calculo_seguro(expresion: str) -> dict[str, Any]:
    """Evalua expresiones aritmeticas de forma determinista mediante AST (sin `eval`) para evitar errores de calculo en LLMs."""
    expr = (expresion or "").strip()
    if not expr or len(expr) > 300:
        raise ValueError("Expresion aritmetica vacia o demasiado larga.")

    arbol = ast.parse(expr, mode="eval")

    def _eval(nodo: ast.AST) -> float | int:
        if isinstance(nodo, ast.Expression):
            return _eval(nodo.body)
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, (int, float)) and not isinstance(nodo.value, bool):
            return nodo.value
        if isinstance(nodo, ast.UnaryOp) and type(nodo.op) in _OPERADORES_SEGUROS:
            return _OPERADORES_SEGUROS[type(nodo.op)](_eval(nodo.operand))
        if isinstance(nodo, ast.BinOp) and type(nodo.op) in _OPERADORES_SEGUROS:
            izq = _eval(nodo.left)
            der = _eval(nodo.right)
            if isinstance(nodo.op, ast.Pow) and abs(der) > 100:
                raise ValueError("Exponente fuera de rango seguro.")
            return _OPERADORES_SEGUROS[type(nodo.op)](izq, der)
        if isinstance(nodo, (ast.Tuple, ast.List)):
            return [_eval(e) for e in nodo.elts]  # type: ignore[return-value]
        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name) and nodo.func.id in _FUNCIONES_SEGURAS:
            args = [_eval(a) for a in nodo.args]
            return _FUNCIONES_SEGURAS[nodo.func.id](*args)
        raise ValueError(f"Operacion no permitida en calculadora determinista: {type(nodo).__name__}")

    valor = _eval(arbol)
    return {"expresion": expr, "resultado": valor}


def verificar_anclas_respuesta(
    respuesta_modelo: str,
    contexto_fuentes: str,
    archivos_validos: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Verifica deterministicamente si los archivos, articulos y cifras citados por el modelo constan en el contexto."""
    resp = respuesta_modelo or ""
    ctx = (contexto_fuentes or "").lower()
    validos_norm = {a.replace("\\", "/").lower() for a in (archivos_validos or [])}

    archivos_citados = list(dict.fromkeys(m.group(0).replace("\\", "/") for m in _RE_ARCHIVO.finditer(resp)))
    archivos_confirmados: list[str] = []
    archivos_no_encontrados: list[str] = []
    for arch in archivos_citados:
        alow = arch.lower()
        nom = Path(alow).name
        if alow in ctx or nom in ctx or alow in validos_norm or any(v.endswith(nom) for v in validos_norm):
            archivos_confirmados.append(arch)
        else:
            archivos_no_encontrados.append(arch)

    cifras_resp = list(dict.fromkeys(m.group(0).strip() for m in _RE_CIFRA.finditer(resp)))
    # Ignorar numeros triviales de listas numeradas ("1", "2", "3")
    cifras_relevantes = [c for c in cifras_resp if len(re.sub(r"\D", "", c)) >= 2 or "%" in c or "." in c or "," in c]
    cifras_confirmadas = [c for c in cifras_relevantes if c.lower() in ctx or c.replace(",", ".").lower() in ctx]
    cifras_sin_respaldo = [c for c in cifras_relevantes if c not in cifras_confirmadas]

    return {
        "verificado": len(archivos_no_encontrados) == 0 and len(cifras_sin_respaldo) == 0,
        "archivos_confirmados": archivos_confirmados,
        "archivos_no_encontrados": archivos_no_encontrados,
        "cifras_confirmadas": cifras_confirmadas,
        "cifras_sin_respaldo": cifras_sin_respaldo,
    }


def extraer_llamadas_herramienta_universal(texto_modelo: str) -> list[dict[str, Any]]:
    """Extrae bloques `<tool_call>...</tool_call>` con tolerancia a JSON imperfecto o `clave: valor`."""
    if not texto_modelo:
        return []
    llamadas: list[dict[str, Any]] = []
    for raw in _RE_TOOL_CALL_TAG.findall(texto_modelo):
        bloque = raw.strip()
        if not bloque:
            continue
        try:
            res_imp = importar_json_tolerante(bloque)
            obj = res_imp.datos if hasattr(res_imp, "datos") and getattr(res_imp, "ok", False) else res_imp
            if isinstance(obj, dict) and obj.get("name"):
                args = obj.get("arguments") or obj.get("args") or {}
                llamadas.append({
                    "name": str(obj["name"]).strip(),
                    "arguments": args if isinstance(args, dict) else {},
                })
                continue
        except Exception as _exc_ign:
            _logger_arnes.debug("Excepcion controlada en arnes_modelo.py: %s", _exc_ign)
        try:
            obj_lit = ast.literal_eval(bloque)
            if isinstance(obj_lit, dict) and obj_lit.get("name"):
                args = obj_lit.get("arguments") or obj_lit.get("args") or {}
                llamadas.append({
                    "name": str(obj_lit["name"]).strip(),
                    "arguments": args if isinstance(args, dict) else {},
                })
                continue
        except Exception as _exc_ign:
            _logger_arnes.debug("Excepcion controlada en arnes_modelo.py: %s", _exc_ign)
        # Fallback clave: valor
        parsed: dict[str, Any] = {}
        for linea in bloque.splitlines():
            if ":" in linea:
                k, _, v = linea.partition(":")
                k = k.strip().strip("\"'").lower()
                v = v.strip().strip(",").strip("\"'")
                if k:
                    parsed[k] = v
        if parsed.get("name") or parsed.get("tool"):
            nombre = str(parsed.pop("name", None) or parsed.pop("tool", "")).strip()
            llamadas.append({"name": nombre, "arguments": parsed})
    return llamadas


def ejecutar_herramienta_arnes(
    nombre: str,
    argumentos: Optional[dict[str, Any]] = None,
    raiz_proyecto: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Despachador determinista para herramientas ligeras del Arnes Cognitivo (IDEA-079)."""
    args = dict(argumentos or {})
    nom = (nombre or "").strip().lower()
    if nom in ("calcular", "calcular_expresion", "calculadora"):
        expr = str(args.get("expresion") or args.get("expr") or "")
        return evaluar_calculo_seguro(expr)
    if nom in ("inspeccionar_lineas", "leer_lineas"):
        if not raiz_proyecto:
            raise ValueError("Se requiere raiz del proyecto para leer lineas.")
        ruta = str(args.get("ruta") or args.get("archivo") or "")
        ini = int(args.get("linea_inicio") or args.get("inicio") or 1)
        fin = int(args.get("linea_fin") or args.get("fin") or (ini + 40))
        return leer_ventana_lineas_segura(Path(raiz_proyecto), ruta, ini, fin)
    if nom in ("buscar_patron_ast", "ast_grep", "buscar_exacto"):
        if not raiz_proyecto:
            raise ValueError("Se requiere raiz del proyecto para buscar en codigo.")
        patron = str(args.get("patron") or args.get("query") or "")
        lenguaje = str(args.get("lenguaje") or "python")
        return buscar_patron_ast_externo(Path(raiz_proyecto), patron, lenguaje=lenguaje)
    raise ValueError(f"Herramienta de arnes no reconocida: '{nombre}'.")


def pre_inferencia_zero_turn(
    consulta: str,
    raiz_proyecto: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Ejecuta herramientas deterministicas antes de llamar al LLM si la consulta tiene datos exactos."""
    q = (consulta or "").strip()
    resultados: list[dict[str, Any]] = []
    bloques_ctx: list[str] = []

    m_calc = _RE_EXPR_MATE.search(q)
    if m_calc:
        expr = m_calc.group(1).strip().replace("^", "**")
        try:
            res_c = evaluar_calculo_seguro(expr)
            resultados.append({"herramienta": "calcular_expresion", "resultado": res_c})
            bloques_ctx.append(
                f"[Zero-Turn Calculadora]: {res_c['expresion']} = {res_c['resultado']}"
            )
        except Exception as _exc_ign:
            _logger_arnes.debug("Excepcion controlada en arnes_modelo.py: %s", _exc_ign)

    if raiz_proyecto:
        raiz = Path(raiz_proyecto)
        for m_lin in _RE_RANGO_LINEAS.finditer(q):
            ruta, ini_s, fin_s = m_lin.group(1), m_lin.group(2), m_lin.group(3)
            ini = int(ini_s)
            fin = int(fin_s) if fin_s else ini + 30
            try:
                res_l = leer_ventana_lineas_segura(raiz, ruta, ini, fin)
                resultados.append({"herramienta": "inspeccionar_lineas", "resultado": res_l})
                bloques_ctx.append(
                    f"[Zero-Turn Lectura {res_l['archivo']}:{res_l['linea_inicio']}-{res_l['linea_fin']}]:\n"
                    f"{res_l['contenido']}"
                )
            except Exception as _exc_ign:
                _logger_arnes.debug("Excepcion controlada en arnes_modelo.py: %s", _exc_ign)

    return {
        "activo": bool(bloques_ctx),
        "herramientas": [r["herramienta"] for r in resultados],
        "resultados": resultados,
        "contexto_inyectado": "\n\n".join(bloques_ctx),
        "json_compacto": exportar_json_estandar(resultados, compacto=True) if resultados else "[]",
    }


def construir_gramatica_gbnf_json_estandar() -> str:
    """Devuelve una gramatica GBNF ligera para restringir salidas JSON estrictas en llama-server."""
    return (
        'root   ::= object\n'
        'value  ::= object | array | string | number | ("true" | "false" | "null") ws\n'
        'object ::= "{" ws ( string ":" ws value ("," ws string ":" ws value)* )? "}" ws\n'
        'array  ::= "[" ws ( value ("," ws value)* )? "]" ws\n'
        'string ::= "\\"" ( [^"\\\\\\x7F\\x00-\\x1F] | "\\\\" (["\\\\/bfnrt] | "u" [0-9a-fA-F]{4}) )* "\\"" ws\n'
        'number ::= ("-"? ([0-9] | [1-9] [0-9]*)) ("." [0-9]+)? ([eE] [-+]? [0-9]+)? ws\n'
        'ws     ::= ([ \\t\\n] ws)?\n'
    )
