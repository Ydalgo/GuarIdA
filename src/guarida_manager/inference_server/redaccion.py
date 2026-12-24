# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Modo Redaccion: escritura natural, temperatura automatica y continuidad para libros largos."""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import json
import math
import re
from typing import Any, Optional

from guarida_manager.cache import GestorCache

PROMPT_REDACCION_HUMANA = (
    "Eres un escritor y editor experto en español natural. "
    "Escribe con voz humana, fluida y variada, evitando clichés de IA, "
    "frases vacías y listas innecesarias. Respeta estrictamente los hechos, "
    "nombres y referencias del hilo narrativo o documental proporcionado."
)

PROMPT_REFERENCIA_RESUMEN = (
    "Eres un asistente editorial riguroso. Resume y localiza referencias "
    "basándote únicamente en los fragmentos y datos proporcionados. "
    "Si un dato o cita no aparece en el contexto, dilo con claridad sin inventar."
)

_RE_PALABRAS = re.compile(r"[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ0-9]{3,}")
_STOPWORDS = frozenset(
    {
        "para",
        "como",
        "pero",
        "sobre",
        "entre",
        "desde",
        "hasta",
        "donde",
        "cuando",
        "quien",
        "cual",
        "este",
        "esta",
        "estos",
        "estas",
        "todo",
        "toda",
        "todos",
        "todas",
        "unas",
        "unos",
        "algo",
        "tiene",
        "tienen",
        "hacer",
        "puede",
        "pueden",
        "libro",
        "capitulo",
    }
)


def _tokenizar(texto: str) -> list[str]:
    return [
        tok.lower()
        for tok in _RE_PALABRAS.findall(texto or "")
        if tok.lower() not in _STOPWORDS
    ]


def _trocear_texto(texto: str, max_chars: int = 1200, solape: int = 180) -> list[str]:
    limpio = (texto or "").strip()
    if not limpio:
        return []
    if len(limpio) <= max_chars:
        return [limpio]
    fragmentos: list[str] = []
    inicio = 0
    n = len(limpio)
    while inicio < n:
        fin = min(n, inicio + max_chars)
        if fin < n:
            corte = limpio.rfind("\n", inicio + max_chars // 2, fin)
            if corte == -1:
                corte = limpio.rfind(" ", inicio + max_chars // 2, fin)
            if corte > inicio:
                fin = corte
        trozo = limpio[inicio:fin].strip()
        if trozo:
            fragmentos.append(trozo)
        if fin >= n:
            break
        inicio = max(fin - solape, inicio + 1)
    return fragmentos


def resolver_temperaturas_redaccion(
    cache: GestorCache,
    modelo_id: str,
    hw_hash: Optional[str] = None,
) -> dict[str, Any]:
    """Obtiene la temperatura calibrada por CAM para redaccion y para referencia/resumen."""
    temp_redaccion = 0.72
    temp_referencia = 0.20
    top_p = 0.90
    min_p = 0.05
    repeat_penalty = 1.08

    try:
        filas = cache.listar_metricas_globales(hash_hardware=hw_hash)
        fila = next((f for f in filas if f.get("modelo_id") == modelo_id), None)
        if fila is None and hw_hash:
            filas = cache.listar_metricas_globales(hash_hardware=None)
            fila = next((f for f in filas if f.get("modelo_id") == modelo_id), None)
        cam = (fila or {}).get("cam") if isinstance((fila or {}).get("cam"), dict) else {}
        perfiles = cam.get("perfiles_descubiertos") or {}
        if isinstance(perfiles.get("redaccion"), dict):
            t_red = perfiles["redaccion"].get("temperature")
            if isinstance(t_red, (int, float)):
                temp_redaccion = round(max(0.55, min(0.85, float(t_red))), 2)
            if isinstance(perfiles["redaccion"].get("top_p"), (int, float)):
                top_p = float(perfiles["redaccion"]["top_p"])
            if isinstance(perfiles["redaccion"].get("repeat_penalty"), (int, float)):
                repeat_penalty = float(perfiles["redaccion"]["repeat_penalty"])
        if isinstance(perfiles.get("precision"), dict):
            t_prec = perfiles["precision"].get("temperature")
            if isinstance(t_prec, (int, float)):
                temp_referencia = round(max(0.10, min(0.35, float(t_prec))), 2)
    except Exception as _exc_ign:
        _log_exc.debug("Excepcion controlada en inference_server/redaccion.py: %s", _exc_ign)

    return {
        "temperatura_redaccion": temp_redaccion,
        "temperatura_referencia": temp_referencia,
        "top_p": top_p,
        "min_p": min_p,
        "repeat_penalty": repeat_penalty,
    }


class GestorContinuidadLibro:
    """Motor de dos capas (indice de fragmentos + resumen vivo) para no perder el hilo en libros largos."""

    def __init__(self, cache: GestorCache, libro_id: str = "default") -> None:
        self.cache = cache
        self.libro_id = (libro_id or "default").strip() or "default"
        self._asegurar_esquema()

    def _asegurar_esquema(self) -> None:
        with self.cache.sesion_config() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS libro_fragmentos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    libro_id TEXT NOT NULL,
                    capitulo INTEGER NOT NULL,
                    titulo TEXT NOT NULL,
                    fragmento_idx INTEGER NOT NULL,
                    contenido TEXT NOT NULL,
                    tokens_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS libro_continuidad (
                    libro_id TEXT NOT NULL,
                    capitulo INTEGER NOT NULL,
                    titulo TEXT NOT NULL,
                    resumen TEXT NOT NULL,
                    hechos_json TEXT NOT NULL,
                    PRIMARY KEY (libro_id, capitulo)
                )
                """
            )

    def indexar_capitulo(
        self,
        capitulo: int,
        titulo: str,
        texto: str,
        *,
        resumen: Optional[str] = None,
        hechos_clave: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Indexa un capitulo en fragmentos buscables y opcionalmente registra su resumen de hilo."""
        cap = int(capitulo)
        tit = str(titulo or f"Capítulo {cap}").strip()
        trozos = _trocear_texto(texto)

        with self.cache.sesion_config() as conn:
            conn.execute(
                "DELETE FROM libro_fragmentos WHERE libro_id = ? AND capitulo = ?",
                (self.libro_id, cap),
            )
            for idx, trozo in enumerate(trozos):
                toks = _tokenizar(trozo)
                conn.execute(
                    """
                    INSERT INTO libro_fragmentos (libro_id, capitulo, titulo, fragmento_idx, contenido, tokens_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (self.libro_id, cap, tit, idx, trozo, json.dumps(toks, ensure_ascii=False)),
                )

            if resumen is not None or hechos_clave is not None:
                res_txt = str(resumen or "").strip()
                if not res_txt and trozos:
                    res_txt = trozos[0][:360]
                hechos = [str(h).strip() for h in (hechos_clave or []) if str(h).strip()]
                conn.execute(
                    """
                    INSERT OR REPLACE INTO libro_continuidad (libro_id, capitulo, titulo, resumen, hechos_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (self.libro_id, cap, tit, res_txt, json.dumps(hechos, ensure_ascii=False)),
                )

        return {"ok": True, "libro_id": self.libro_id, "capitulo": cap, "fragmentos": len(trozos)}

    def buscar_referencias(self, consulta: str, top_k: int = 5) -> list[dict[str, Any]]:
        """Busca los fragmentos mas relevantes de todo el libro para responder sin inventar."""
        q_toks = set(_tokenizar(consulta))
        if not q_toks:
            return []

        with self.cache.sesion_config() as conn:
            filas = conn.execute(
                """
                SELECT capitulo, titulo, fragmento_idx, contenido, tokens_json
                FROM libro_fragmentos
                WHERE libro_id = ?
                """,
                (self.libro_id,),
            ).fetchall()

        puntuados: list[tuple[float, dict[str, Any]]] = []
        for cap, tit, fidx, cont, toks_raw in filas:
            try:
                toks = json.loads(toks_raw)
            except Exception:
                toks = _tokenizar(cont)
            if not toks:
                continue
            tok_set = set(toks)
            comunes = q_toks & tok_set
            if not comunes:
                continue
            tf = sum(toks.count(t) for t in comunes)
            score = (len(comunes) * 2.0 + math.log1p(tf)) / math.sqrt(max(1, len(tok_set)))
            puntuados.append(
                (
                    score,
                    {
                        "capitulo": cap,
                        "titulo": tit,
                        "fragmento_idx": fidx,
                        "contenido": cont,
                        "relevancia": round(score, 4),
                    },
                )
            )

        puntuados.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in puntuados[: max(1, int(top_k))]]

    def obtener_resumen_continuidad(self, max_chars: int = 4000) -> tuple[str, int]:
        """Devuelve el hilo acumulado por capitulos ajustado al presupuesto de caracteres."""
        with self.cache.sesion_config() as conn:
            filas = conn.execute(
                """
                SELECT capitulo, titulo, resumen, hechos_json
                FROM libro_continuidad
                WHERE libro_id = ?
                ORDER BY capitulo ASC
                """,
                (self.libro_id,),
            ).fetchall()

        if not filas:
            return "", 0

        bloques: list[str] = []
        for cap, tit, res, hechos_raw in filas:
            try:
                hechos = json.loads(hechos_raw)
            except Exception:
                hechos = []
            linea = f"- Cap. {cap} ({tit}): {res}"
            if hechos:
                linea += f" | Hechos: {'; '.join(hechos[:5])}"
            bloques.append(linea)

        texto = "\n".join(bloques)
        if len(texto) > max_chars:
            texto = "...\n" + texto[-max_chars:]
        return texto, len(filas)

    def construir_contexto_redaccion(
        self,
        instruccion: str,
        *,
        modo: str = "redaccion",
        modelo_id: str = "",
        max_chars_contexto: int = 12000,
    ) -> dict[str, Any]:
        """Ensambla prompt, hilo acumulado, referencias exactas y temperatura optima."""
        es_referencia = modo in ("referencia", "resumen")
        temps = resolver_temperaturas_redaccion(self.cache, modelo_id)
        temp_elegida = (
            temps["temperatura_referencia"] if es_referencia else temps["temperatura_redaccion"]
        )
        prompt_base = PROMPT_REFERENCIA_RESUMEN if es_referencia else PROMPT_REDACCION_HUMANA

        hilo, num_caps = self.obtener_resumen_continuidad(max_chars=max_chars_contexto // 3)
        refs = self.buscar_referencias(instruccion, top_k=5)

        partes_ctx: list[str] = []
        if hilo:
            partes_ctx.append(f"HILO DE CONTINUIDAD (resumen de capítulos):\n{hilo}")
        if refs:
            presupuesto_refs = max(1000, max_chars_contexto - len(hilo) - len(instruccion))
            lista_refs: list[str] = []
            usado = 0
            for r in refs:
                bloque = f"[Cap. {r['capitulo']} - {r['titulo']}]\n{r['contenido']}"
                if usado + len(bloque) > presupuesto_refs and lista_refs:
                    break
                lista_refs.append(bloque)
                usado += len(bloque)
            partes_ctx.append("REFERENCIAS EXACTAS DEL TEXTO:\n" + "\n\n".join(lista_refs))

        user_content = (
            ("\n\n".join(partes_ctx) + "\n\nSOLICITUD ACTUAL:\n" + instruccion.strip())
            if partes_ctx
            else instruccion.strip()
        )

        return {
            "messages": [
                {"role": "system", "content": prompt_base},
                {"role": "user", "content": user_content},
            ],
            "temperature": temp_elegida,
            "top_p": temps["top_p"],
            "min_p": temps["min_p"],
            "repeat_penalty": temps["repeat_penalty"],
            "capitulos_en_hilo": num_caps,
            "referencias_usadas": len(refs),
        }
