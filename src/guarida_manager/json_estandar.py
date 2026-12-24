# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Estandar determinista de importacion, reparacion y exportacion JSON para LLMs locales.

Objetivos:
1. Cubrir debilidades de modelos pequenos/cuantizados y razonadores (<think>) al generar JSON:
   bloques markdown, bloques <think>...</think>, multiples objetos en prosa, comentarios // y /* */,
   saltos de linea crudos dentro de cadenas, claves sin comillas, comas finales, comillas simples,
   literales Python True/False/None (sin corromper cadenas como 'nullable') y truncamiento.
2. Reducir el consumo de tokens mediante exportacion JSON compacta (sin sangrias ni espacios
   superfluos), instruccion de salida compacta para prompts y conversion desde clave:valor.
3. Proveer validacion de campos requeridos, coercion determinista de tipos, extraccion universal
   de <tool_call> para cualquier modelo y reporte auditable de reparaciones.
"""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import ast
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

_RE_THINK = re.compile(r"<think>.*?(?:</think>|$)", re.DOTALL | re.IGNORECASE)
_RE_BLOQUE_CODE = re.compile(r"```(?:json|tool_call)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_RE_TOOL_CALL = re.compile(r"<tool_call>\s*(.*?)\s*(?:</tool_call>|$)", re.DOTALL | re.IGNORECASE)
_RE_COMA_FINAL = re.compile(r",\s*([}\]])")
_RE_CLAVE_SIN_COMILLAS = re.compile(r"([{,]\s*)([A-Za-z_][A-Za-z0-9_\-]*)(\s*:)")


@dataclass
class ResultadoImportacionJSON:
    """Resultado estructurado de importar y reparar una salida JSON o clave-valor."""

    ok: bool
    datos: Any
    json_estandar: str
    reparado: bool
    reparaciones_aplicadas: list[str] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


def _limpiar_bloques_razonamiento(texto: str) -> tuple[str, bool]:
    """Elimina bloques <think>...</think> de modelos razonadores antes de extraer JSON."""
    if "<think>" not in (texto or "").lower():
        return texto, False
    limpio = _RE_THINK.sub("", texto).strip()
    return (limpio if limpio else texto), bool(limpio != texto)


def _escanear_bloques_balanceados(texto: str) -> list[tuple[int, int, bool]]:
    """Localiza bloques {...} o [...] respetando cadenas y escapes; devuelve (ini, fin, completo)."""
    bloques: list[tuple[int, int, bool]] = []
    n = len(texto)
    i = 0
    while i < n:
        ch = texto[i]
        if ch in ('"', "'"):
            comilla = ch
            i += 1
            while i < n:
                if texto[i] == "\\":
                    i += 2
                    continue
                if texto[i] == comilla:
                    break
                i += 1
            i += 1
            continue

        if ch in ("{", "["):
            ini = i
            pila = ["}" if ch == "{" else "]"]
            en_cad = False
            com = ""
            esc = False
            j = i + 1
            while j < n and pila:
                c = texto[j]
                if esc:
                    esc = False
                    j += 1
                    continue
                if c == "\\" and en_cad:
                    esc = True
                    j += 1
                    continue
                if c in ('"', "'"):
                    if not en_cad:
                        en_cad = True
                        com = c
                    elif c == com:
                        en_cad = False
                        com = ""
                    j += 1
                    continue
                if not en_cad:
                    if c == "{":
                        pila.append("}")
                    elif c == "[":
                        pila.append("]")
                    elif c in ("}", "]") and pila[-1] == c:
                        pila.pop()
                        if not pila:
                            bloques.append((ini, j + 1, True))
                            i = j
                            break
                j += 1
            else:
                if pila:
                    bloques.append((ini, n, False))
                    break
        i += 1
    return bloques


def _extraer_fragmento_json(texto: str) -> tuple[str, list[str]]:
    """Extrae el bloque JSON mas relevante desde texto libre, <think> o markdown."""
    reparaciones: list[str] = []
    crudo = (texto or "").strip()
    if not crudo:
        return "", reparaciones

    sin_think, hubo_think = _limpiar_bloques_razonamiento(crudo)
    if hubo_think:
        reparaciones.append("eliminacion_bloque_think")
        crudo = sin_think

    bloques_md = _RE_BLOQUE_CODE.findall(crudo)
    if bloques_md:
        reparaciones.append("extraccion_desde_markdown_o_prosa")
        return bloques_md[-1].strip(), reparaciones

    bloques = _escanear_bloques_balanceados(crudo)
    if not bloques:
        return crudo, reparaciones

    # Preferir el ultimo bloque completo (tipico cuando el modelo explica antes y responde al final)
    completos = [b for b in bloques if b[2]]
    ini, fin, _ = completos[-1] if completos else bloques[-1]
    if ini > 0 or fin < len(crudo):
        reparaciones.append("extraccion_desde_markdown_o_prosa")
    return crudo[ini:fin].strip(), reparaciones


def _sanitizar_cadenas_y_comentarios(texto: str) -> tuple[str, list[str]]:
    """Elimina comentarios // y /* */ fuera de cadenas y escapa saltos/tabs crudos dentro de cadenas."""
    out: list[str] = []
    n = len(texto)
    i = 0
    en_cadena = False
    comilla = ""
    hubo_comentario = False
    hubo_ctrl = False

    while i < n:
        ch = texto[i]
        if en_cadena:
            if ch == "\\" and i + 1 < n:
                out.append(ch)
                out.append(texto[i + 1])
                i += 2
                continue
            if ch == comilla:
                en_cadena = False
                comilla = ""
                out.append(ch)
                i += 1
                continue
            if ch == "\n":
                out.append("\\n")
                hubo_ctrl = True
                i += 1
                continue
            if ch == "\r":
                out.append("\\r")
                hubo_ctrl = True
                i += 1
                continue
            if ch == "\t":
                out.append("\\t")
                hubo_ctrl = True
                i += 1
                continue
            out.append(ch)
            i += 1
            continue

        # Fuera de cadena
        if ch in ('"', "'"):
            en_cadena = True
            comilla = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and texto[i + 1] == "/":
            hubo_comentario = True
            i += 2
            while i < n and texto[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and texto[i + 1] == "*":
            hubo_comentario = True
            i += 2
            while i + 1 < n and not (texto[i] == "*" and texto[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1

    reps: list[str] = []
    if hubo_comentario:
        reps.append("eliminacion_comentarios")
    if hubo_ctrl:
        reps.append("escape_saltos_control_en_cadena")
    return "".join(out), reps


def _transformar_fuera_de_cadenas(texto: str, fn_segmento: Any) -> str:
    """Aplica una funcion de transformacion unicamente a los tramos fuera de comillas."""
    partes: list[str] = []
    buf: list[str] = []
    en_cad = False
    comilla = ""
    esc = False

    for ch in texto:
        if en_cad:
            buf.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == comilla:
                partes.append("".join(buf))
                buf = []
                en_cad = False
                comilla = ""
        else:
            if ch in ('"', "'"):
                if buf:
                    partes.append(fn_segmento("".join(buf)))
                    buf = []
                en_cad = True
                comilla = ch
                buf.append(ch)
            else:
                buf.append(ch)
    if buf:
        s = "".join(buf)
        partes.append(s if en_cad else fn_segmento(s))
    return "".join(partes)


def _cerrar_delimitadores_truncados(texto: str) -> tuple[str, bool]:
    """Cierra llaves/corchetes abiertos si la respuesta del modelo se trunco por max_tokens."""
    pila: list[str] = []
    en_cadena = False
    escape = False
    comilla_activa = ""

    for ch in texto:
        if escape:
            escape = False
            continue
        if ch == "\\" and en_cadena:
            escape = True
            continue
        if ch in ('"', "'"):
            if not en_cadena:
                en_cadena = True
                comilla_activa = ch
            elif ch == comilla_activa:
                en_cadena = False
                comilla_activa = ""
            continue
        if en_cadena:
            continue
        if ch == "{":
            pila.append("}")
        elif ch == "[":
            pila.append("]")
        elif ch in ("}", "]") and pila and pila[-1] == ch:
            pila.pop()

    if not pila and not en_cadena:
        return texto, False

    corregido = texto
    if en_cadena and comilla_activa:
        corregido += comilla_activa
    if pila:
        corregido = re.sub(r",\s*$", "", corregido)
        corregido += "".join(reversed(pila))
    return corregido, True


def _parsear_kv_compacto(texto: str) -> Optional[dict[str, Any]]:
    """Convierte lineas 'clave: valor' o 'clave=valor' a dict cuando no hay JSON."""
    lineas = [l.strip() for l in (texto or "").splitlines() if l.strip()]
    if not lineas:
        return None
    resultado: dict[str, Any] = {}
    for linea in lineas:
        if ":" in linea:
            k, v = linea.split(":", 1)
        elif "=" in linea:
            k, v = linea.split("=", 1)
        else:
            return None
        clave = k.strip().strip("\"'`- ")
        val_raw = v.strip()
        if not clave or " " in clave:
            return None
        low = val_raw.lower()
        if low in ("true", "si", "sí"):
            val: Any = True
        elif low in ("false", "no"):
            val = False
        elif low in ("null", "none"):
            val = None
        else:
            try:
                val = int(val_raw)
            except ValueError:
                try:
                    val = float(val_raw)
                except ValueError:
                    val = val_raw.strip("\"'")
        resultado[clave] = val
    return resultado if resultado else None


def _coercionar_tipos(
    datos: dict[str, Any],
    tipos_esperados: dict[str, type],
) -> tuple[dict[str, Any], bool]:
    """Convierte deterministicamente valores escalares cuando el modelo emite strings por numeros/bools."""
    cambiado = False
    for campo, tipo in tipos_esperados.items():
        if campo not in datos or datos[campo] is None:
            continue
        val = datos[campo]
        if isinstance(val, tipo) and not (tipo is int and isinstance(val, bool)):
            continue
        try:
            if tipo is bool:
                if isinstance(val, str):
                    low = val.strip().lower()
                    if low in ("true", "1", "si", "sí", "yes"):
                        datos[campo] = True
                        cambiado = True
                    elif low in ("false", "0", "no"):
                        datos[campo] = False
                        cambiado = True
            elif tipo is int and not isinstance(val, bool):
                datos[campo] = int(float(str(val).strip()))
                cambiado = True
            elif tipo is float and not isinstance(val, bool):
                datos[campo] = float(str(val).strip())
                cambiado = True
            elif tipo is str:
                datos[campo] = str(val)
                cambiado = True
        except (ValueError, TypeError):
            continue
    return datos, cambiado


def importar_json_tolerante(
    texto_raw: str,
    campos_requeridos: Optional[list[str]] = None,
    compacto_salida: bool = True,
    tipos_esperados: Optional[dict[str, type]] = None,
    valores_defecto: Optional[dict[str, Any]] = None,
) -> ResultadoImportacionJSON:
    """Importa y repara JSON generado por modelos locales con validacion y coercion opcional."""
    fragmento, reparaciones = _extraer_fragmento_json(texto_raw)

    if not fragmento:
        return ResultadoImportacionJSON(
            ok=False,
            datos=None,
            json_estandar="",
            reparado=False,
            errores=["Entrada vacia."],
        )

    datos: Any = None
    parseado = False

    # 1. Intento directo
    try:
        datos = json.loads(fragmento)
        parseado = True
    except json.JSONDecodeError:
        pass

    # 2. Reparaciones deterministicas conscientes de cadenas
    if not parseado:
        cand, reps_cad = _sanitizar_cadenas_y_comentarios(fragmento)
        reparaciones.extend(reps_cad)

        cand_keys = _transformar_fuera_de_cadenas(
            cand,
            lambda seg: _RE_CLAVE_SIN_COMILLAS.sub(r'\1"\2"\3', seg),
        )
        if cand_keys != cand:
            reparaciones.append("entrecomillado_claves_objeto")
            cand = cand_keys

        cand_lit_json = _transformar_fuera_de_cadenas(
            cand,
            lambda seg: re.sub(
                r"\b(True|False|None)\b",
                lambda m: {"True": "true", "False": "false", "None": "null"}[m.group(1)],
                seg,
            ),
        )
        if cand_lit_json != cand:
            reparaciones.append("normalizacion_literales_python_a_json")
            cand = cand_lit_json

        cand2 = _transformar_fuera_de_cadenas(cand, lambda seg: _RE_COMA_FINAL.sub(r"\1", seg))
        if cand2 != cand:
            reparaciones.append("eliminacion_comas_finales")

        cand3, cerrado = _cerrar_delimitadores_truncados(cand2)
        if cerrado:
            reparaciones.append("cierre_delimitadores_truncados")
            cand3 = _transformar_fuera_de_cadenas(cand3, lambda seg: _RE_COMA_FINAL.sub(r"\1", seg))

        try:
            datos = json.loads(cand3)
            parseado = True
        except json.JSONDecodeError:
            # 3. Intentar con ast.literal_eval transformando true/false/null SOLO fuera de cadenas
            cand_py = _transformar_fuera_de_cadenas(
                cand3,
                lambda seg: re.sub(
                    r"\b(true|false|null)\b",
                    lambda m: {"true": "True", "false": "False", "null": "None"}[m.group(1)],
                    seg,
                ),
            )
            try:
                datos_ast = ast.literal_eval(cand_py)
                if isinstance(datos_ast, (dict, list)):
                    datos = datos_ast
                    parseado = True
                    reparaciones.append("normalizacion_comillas_simples_o_literales_python")
            except Exception as _exc_ign:
                _log_exc.debug("Excepcion controlada en json_estandar.py: %s", _exc_ign)

    # 4. Fallback a formato ultracompacto clave:valor (ahorro de tokens)
    if not parseado and not fragmento.lstrip().startswith(("{", "[")):
        kv = _parsear_kv_compacto(fragmento)
        if kv is not None:
            datos = kv
            parseado = True
            reparaciones.append("conversion_clave_valor_a_json")

    if not parseado:
        return ResultadoImportacionJSON(
            ok=False,
            datos=None,
            json_estandar="",
            reparado=bool(reparaciones),
            reparaciones_aplicadas=reparaciones,
            errores=["No se pudo parsear un JSON valido tras aplicar reparaciones."],
        )

    if isinstance(datos, dict):
        if valores_defecto:
            for k_def, v_def in valores_defecto.items():
                if k_def not in datos:
                    datos[k_def] = v_def
                    reparaciones.append(f"valor_defecto:{k_def}")
        if tipos_esperados:
            datos, hubo_coercion = _coercionar_tipos(datos, tipos_esperados)
            if hubo_coercion:
                reparaciones.append("coercion_tipos_escalares")

    errores_esquema: list[str] = []
    if campos_requeridos:
        if not isinstance(datos, dict):
            errores_esquema.append("Se esperaba un objeto JSON para validar campos requeridos.")
        else:
            faltantes = [c for c in campos_requeridos if c not in datos]
            if faltantes:
                errores_esquema.append(f"Faltan campos requeridos: {', '.join(faltantes)}")

    json_str = exportar_json_estandar(datos, compacto=compacto_salida)
    return ResultadoImportacionJSON(
        ok=len(errores_esquema) == 0,
        datos=datos,
        json_estandar=json_str,
        reparado=bool(reparaciones),
        reparaciones_aplicadas=reparaciones,
        errores=errores_esquema,
    )


def exportar_json_estandar(datos: Any, compacto: bool = True) -> str:
    """Serializa datos a JSON estandar (modo compacto por defecto para ahorrar tokens)."""
    if compacto:
        return json.dumps(datos, ensure_ascii=False, separators=(",", ":"), default=str)
    return json.dumps(datos, ensure_ascii=False, indent=2, default=str)


def instruccion_salida_json_compacta(esquema_ejemplo: dict[str, Any]) -> str:
    """Genera una directiva breve y uniforme para pedir JSON compacto sin markdown a cualquier LLM."""
    ejemplo = exportar_json_estandar(esquema_ejemplo, compacto=True)
    return (
        "Responde UNICAMENTE con un objeto JSON compacto en una sola linea "
        f"(sin bloques markdown ni explicaciones) siguiendo exactamente la estructura: {ejemplo}"
    )


def extraer_llamadas_herramienta_universal(texto: str) -> list[tuple[str, dict[str, Any]]]:
    """Extrae una o varias llamadas <tool_call> tolerantes (JSON o clave:valor) para cualquier modelo."""
    if not texto:
        return []
    candidatos = _RE_TOOL_CALL.findall(texto)
    if not candidatos and "```tool_call" in texto.lower():
        candidatos = _RE_BLOQUE_CODE.findall(texto)

    llamadas: list[tuple[str, dict[str, Any]]] = []
    for cand in candidatos:
        res = importar_json_tolerante(cand, valores_defecto={"arguments": {}})
        if not res.ok or not isinstance(res.datos, dict):
            continue
        nombre = str(res.datos.get("tool") or res.datos.get("name") or "").strip()
        args = res.datos.get("arguments")
        if args is None and "args" in res.datos:
            args = res.datos.get("args")
        if not isinstance(args, dict):
            args = {
                k: v for k, v in res.datos.items()
                if k not in ("tool", "name", "arguments", "args")
            }
        if nombre:
            llamadas.append((nombre, args))
    return llamadas
