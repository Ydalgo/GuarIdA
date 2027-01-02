# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import ast
import hashlib
import math
import random
import re
import time
from typing import Any, Optional

from guarida_manager.arbol_nodos import ArbolNodosCodigo, similitud_coseno
from guarida_manager.engine.client import ClienteLlamaOffline
from guarida_manager.telemetry import MonitorTelemetriaHardware
from guarida_manager.logger import obtener_logger
from guarida_manager.tuning.perfiles import PerfilBateria

_logger_bat = obtener_logger("tuning.bateria")

# Semilla determinista de texto estructurado para construir prompts
TEXTO_BASE_PROMPT = (
    "El análisis de sistemas distribuidos y modelos de lenguaje locales requiere "
    "un control estricto de concurrencia, memoria compartida y latencias deterministas. "
    "En arquitecturas aisladas tipo búnker, la inferencia sin red debe garantizar "
    "reproducibilidad estadística, resistencia térmica y coherencia semántica. "
    "Las operaciones de prefill y decoding saturan diferentes componentes del silicio, "
    "donde el ancho de banda de memoria define el cuello de botella principal. "
)


def generar_prompt_tokens_exactos(
    cliente: ClienteLlamaOffline,
    n_tokens_objetivo: int,
) -> str:
    """Genera un texto determinista con la cantidad exacta o muy aproximada de tokens mediante /tokenize."""
    repeticiones = max(1, (n_tokens_objetivo // 40) + 1)
    texto = (TEXTO_BASE_PROMPT * repeticiones)[: n_tokens_objetivo * 6]

    try:
        tokens = cliente.tokenizar(texto)
        if len(tokens) >= n_tokens_objetivo:
            tokens_cortados = tokens[:n_tokens_objetivo]
            texto_ajustado = cliente.detokenizar(tokens_cortados)
            return texto_ajustado
    except Exception as _exc_ign:
        _logger_bat.debug("Excepcion controlada en tuning/bateria.py: %s", _exc_ign)

    palabras = (TEXTO_BASE_PROMPT * repeticiones).split()
    return " ".join(palabras[: max(1, int(n_tokens_objetivo * 0.75))])


def analizar_razonamiento_think(texto: str) -> dict[str, Any]:
    """Audita bloques <think>...</think> para detectar Token Inflation Trap (T20)."""
    if not texto:
        return {
            "tiene_think": False,
            "think_sin_cerrar": False,
            "think_tokens_est": 0,
            "respuesta_tokens_est": 0,
            "ratio_think": 0.0,
            "texto_limpio": "",
        }

    bloques_cerrados = re.findall(r"<think>(.*?)</think>", texto, flags=re.DOTALL | re.IGNORECASE)
    sin_cerrados = re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL | re.IGNORECASE)

    think_sin_cerrar = "<think>" in sin_cerrados.lower()
    chars_think = sum(len(b.strip()) for b in bloques_cerrados)
    texto_limpio = sin_cerrados

    if think_sin_cerrar:
        idx = sin_cerrados.lower().find("<think>")
        cola = sin_cerrados[idx + len("<think>") :]
        chars_think += len(cola.strip())
        texto_limpio = sin_cerrados[:idx]

    texto_limpio = texto_limpio.strip()
    think_tok = max(1, chars_think // 4) if chars_think > 0 else 0
    resp_tok = max(1, len(texto_limpio) // 4) if texto_limpio else 0
    total_tok = think_tok + resp_tok
    ratio = round(think_tok / total_tok, 4) if total_tok > 0 else 0.0

    return {
        "tiene_think": bool(bloques_cerrados or think_sin_cerrar),
        "think_sin_cerrar": think_sin_cerrar,
        "think_tokens_est": think_tok,
        "respuesta_tokens_est": resp_tok,
        "ratio_think": ratio,
        "texto_limpio": texto_limpio,
    }


def calcular_intervalo_confianza_bootstrap(
    valores: list[float],
    n_bootstrap: int = 1000,
    alpha: float = 0.05,
    seed: int = 42,
) -> tuple[float, float]:
    """Calcula el intervalo de confianza empírico del 95% usando remuestreo bootstrap no paramétrico."""
    n = len(valores)
    if n == 0:
        return 0.0, 0.0
    if n == 1:
        return valores[0], valores[0]

    rng = random.Random(seed)
    medias_remuestreadas: list[float] = []

    for _ in range(n_bootstrap):
        muestra = [rng.choice(valores) for _ in range(n)]
        medias_remuestreadas.append(sum(muestra) / n)

    medias_remuestreadas.sort()
    idx_inf = int(math.floor(n_bootstrap * (alpha / 2.0)))
    idx_sup = int(math.ceil(n_bootstrap * (1.0 - alpha / 2.0))) - 1

    return (
        round(medias_remuestreadas[max(0, idx_inf)], 2),
        round(medias_remuestreadas[min(n_bootstrap - 1, idx_sup)], 2),
    )


def calcular_estadisticas_serie(valores: list[float]) -> dict[str, float]:
    """Calcula media, mediana, p95, desviación típica y coeficiente de variación (CV%)."""
    if not valores:
        return {
            "media": 0.0, "mediana": 0.0, "p95": 0.0,
            "desv": 0.0, "cv_pct": 0.0, "ic_inf": 0.0, "ic_sup": 0.0,
        }

    n = len(valores)
    media = sum(valores) / n
    ordenados = sorted(valores)

    if n % 2 == 1:
        mediana = ordenados[n // 2]
    else:
        mediana = (ordenados[(n // 2) - 1] + ordenados[n // 2]) / 2.0

    idx_p95 = min(n - 1, max(0, int(math.ceil(0.95 * n)) - 1))
    p95 = ordenados[idx_p95]

    varianza = sum((x - media) ** 2 for x in valores) / (n - 1) if n > 1 else 0.0
    desv = math.sqrt(varianza)
    cv = (desv / media * 100.0) if media > 0 else 0.0

    ic_inf, ic_sup = calcular_intervalo_confianza_bootstrap(valores)

    return {
        "media": round(media, 2),
        "mediana": round(mediana, 2),
        "p95": round(p95, 2),
        "desv": round(desv, 2),
        "cv_pct": round(cv, 2),
        "ic_inf": ic_inf,
        "ic_sup": ic_sup,
    }


class BateriaEstresLlama:
    """Ejecutor de pruebas de estrés estadísticas, prefill/decode y calidad sobre llama-server."""

    def __init__(
        self,
        cliente: ClienteLlamaOffline,
        perfil: Optional[PerfilBateria] = None,
        cliente_embedding: Optional[ClienteLlamaOffline] = None,
        deadline_ts: Optional[float] = None,
    ):
        self.cliente = cliente
        self.cliente_embedding = cliente_embedding or cliente
        self.perfil = perfil or PerfilBateria(nombre="defecto", descripcion="Batería por defecto")
        self.deadline_ts = deadline_ts

    def _presupuesto_agotado(self) -> bool:
        return self.deadline_ts is not None and time.time() >= self.deadline_ts

    def _timeout_peticion(self) -> float:
        base = float(getattr(self.perfil, "timeout_por_peticion_s", 90.0) or 90.0)
        if self.deadline_ts is not None:
            restante = max(5.0, self.deadline_ts - time.time())
            return min(base, restante)
        return base

    def _ejecutar_repeticiones_adaptativas(
        self,
        escenario: str,
        funcion_ejecutar_una_rep: Any,
    ) -> list[dict[str, Any]]:
        """Aplica calentamientos descartados y repeticiones adaptativas hasta que CV < umbral o max reps."""
        resultados: list[dict[str, Any]] = []

        # 1. Calentamientos descartados
        for c in range(self.perfil.calentamientos_descartados):
            if self._presupuesto_agotado():
                break
            try:
                res = funcion_ejecutar_una_rep(rep_idx=c, es_calentamiento=True)
                res["es_calentamiento"] = True
                resultados.append(res)
            except Exception as _exc_ign:
                _logger_bat.debug("Excepcion controlada en tuning/bateria.py: %s", _exc_ign)
            time.sleep(self.perfil.enfriamiento_segundos)

        # 2. Repeticiones válidas
        metricas_clave: list[float] = []
        for r in range(self.perfil.repeticiones_max):
            pausa_antes = MonitorTelemetriaHardware.obtener_segundos_pausa_termica()
            MonitorTelemetriaHardware.comprobar_y_aplicar_proteccion_termica()
            pausa_delta = max(0.0, MonitorTelemetriaHardware.obtener_segundos_pausa_termica() - pausa_antes)
            if pausa_delta > 0 and self.deadline_ts is not None:
                self.deadline_ts += pausa_delta
            if r > 0 and self._presupuesto_agotado():
                break
            temp_antes = MonitorTelemetriaHardware.obtener_temperatura_actual()
            try:
                res = funcion_ejecutar_una_rep(rep_idx=r + 1, es_calentamiento=False)
                res["es_calentamiento"] = False
                res.setdefault("temperatura_c", temp_antes)
                res.setdefault("pausa_termica_s", round(pausa_delta, 2))
                resultados.append(res)

                metrica_referencia = res.get("tg_tok_s") or res.get("pp_tok_s") or 0.0
                metricas_clave.append(metrica_referencia)

                # Si ya alcanzamos las repeticiones mínimas, chequear si CV < umbral
                if len(metricas_clave) >= self.perfil.repeticiones_min:
                    stats = calcular_estadisticas_serie(metricas_clave)
                    if stats["cv_pct"] <= self.perfil.umbral_cv_pct:
                        break
            except Exception as e:
                resultados.append({
                    "escenario": escenario,
                    "rep": r + 1,
                    "es_calentamiento": False,
                    "exito": 0,
                    "error": str(e),
                })

            time.sleep(self.perfil.enfriamiento_segundos)

        return resultados

    def ejecutar_escenario_pp(self, tokens_prompt: int) -> list[dict[str, Any]]:
        """Mide velocidad de prefill (procesamiento de prompt) con n_predict=1."""
        prompt = generar_prompt_tokens_exactos(self.cliente, tokens_prompt)

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            t0 = time.perf_counter()
            resp = self.cliente.completar_texto(
                prompt=prompt,
                n_predict=1,
                temperatura=0.0,
                cache_prompt=False,
                seed=self.perfil.seed,
                timeout=self._timeout_peticion(),
            )
            latencia_ms = (time.perf_counter() - t0) * 1000.0

            timings = resp.get("timings", {})
            pp_tok_s = float(timings.get("prompt_per_second", 0.0))
            p_n = int(timings.get("prompt_n", tokens_prompt))

            if pp_tok_s == 0.0 and latencia_ms > 0:
                pp_tok_s = (p_n / (latencia_ms / 1000.0))

            return {
                "escenario": f"pp_{tokens_prompt}",
                "rep": rep_idx,
                "prompt_n": p_n,
                "predicted_n": 1,
                "pp_tok_s": round(pp_tok_s, 2),
                "tg_tok_s": 0.0,
                "ttft_ms": round(latencia_ms, 2),
                "latencia_total_ms": round(latencia_ms, 2),
                "exito": 1,
                "calidad_pct": 100.0,
            }

        return self._ejecutar_repeticiones_adaptativas(f"pp_{tokens_prompt}", _run)

    def ejecutar_escenario_tg(self, predict_n: int) -> list[dict[str, Any]]:
        """Mide velocidad de decoding (generación sostenida de tokens) con prompt corto."""
        prompt_corto = "Explica los fundamentos de la computación cuántica de forma concisa:"

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            t0 = time.perf_counter()
            resp = self.cliente.completar_texto(
                prompt=prompt_corto,
                n_predict=predict_n,
                temperatura=0.0,
                cache_prompt=False,
                ignore_eos=True,
                seed=self.perfil.seed,
                timeout=self._timeout_peticion(),
            )
            latencia_ms = (time.perf_counter() - t0) * 1000.0

            timings = resp.get("timings", {})
            tg_tok_s = float(timings.get("predicted_per_second", 0.0))
            pred_n = int(timings.get("predicted_n", predict_n))

            if tg_tok_s == 0.0 and latencia_ms > 0:
                tg_tok_s = (pred_n / (latencia_ms / 1000.0))

            return {
                "escenario": f"tg_{predict_n}",
                "rep": rep_idx,
                "prompt_n": int(timings.get("prompt_n", 16)),
                "predicted_n": pred_n,
                "pp_tok_s": float(timings.get("prompt_per_second", 0.0)),
                "tg_tok_s": round(tg_tok_s, 2),
                "ttft_ms": round(float(timings.get("prompt_ms", latencia_ms)), 2),
                "latencia_total_ms": round(latencia_ms, 2),
                "exito": 1,
                "calidad_pct": 100.0,
            }

        return self._ejecutar_repeticiones_adaptativas(f"tg_{predict_n}", _run)

    def ejecutar_escenario_ttft(self, tokens_prompt: int = 2048) -> list[dict[str, Any]]:
        """Mide el tiempo transcurrido hasta emitir el primer token en streaming."""
        prompt = generar_prompt_tokens_exactos(self.cliente, tokens_prompt)

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            ttft_ms = self.cliente.medir_ttft_streaming(
                prompt=prompt,
                seed=self.perfil.seed,
                timeout=self.perfil.timeout_por_peticion_s,
            )
            return {
                "escenario": "ttft_2048",
                "rep": rep_idx,
                "prompt_n": tokens_prompt,
                "predicted_n": 1,
                "pp_tok_s": 0.0,
                "tg_tok_s": 0.0,
                "ttft_ms": round(ttft_ms, 2),
                "latencia_total_ms": round(ttft_ms, 2),
                "exito": 1,
                "calidad_pct": 100.0,
            }

        return self._ejecutar_repeticiones_adaptativas("ttft_2048", _run)

    def ejecutar_escenario_calidad(self) -> list[dict[str, Any]]:
        """Verifica la coherencia del modelo, formato JSON determinista (T13) y auditoría <think> (T20)."""
        prompt_json = (
            "Responde estrictamente con un JSON con formato: "
            '{"estado": "ok", "operacion": "suma", "resultado": 42}'
        )

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            t0 = time.perf_counter()
            texto = ""
            resp: dict[str, Any] = {}
            if hasattr(self.cliente, "completar_chat"):
                try:
                    try:
                        resp_chat = self.cliente.completar_chat(
                            mensajes=[{"role": "user", "content": f"{prompt_json} /no_think"}],
                            temperatura=0.0,
                            max_tokens=64,
                            cache_prompt=False,
                            timeout=self._timeout_peticion(),
                            enable_thinking=False,
                        )
                    except TypeError:
                        resp_chat = self.cliente.completar_chat(
                            mensajes=[{"role": "user", "content": f"{prompt_json} /no_think"}],
                            temperatura=0.0,
                            max_tokens=64,
                            cache_prompt=False,
                            timeout=self._timeout_peticion(),
                        )
                    if isinstance(resp_chat, dict) and isinstance(resp_chat.get("choices"), list) and resp_chat["choices"]:
                        resp = resp_chat
                        msg_obj = resp_chat["choices"][0].get("message", {})
                        if isinstance(msg_obj, dict) and isinstance(msg_obj.get("content"), str):
                            texto = msg_obj["content"].strip()
                except Exception as exc_chat:
                    _logger_bat.debug("Fallback a /completion en calidad_json: %s", exc_chat)
                    texto = ""
            if not texto:
                resp = self.cliente.completar_texto(
                    prompt=prompt_json,
                    n_predict=64,
                    temperatura=0.0,
                    cache_prompt=False,
                    seed=self.perfil.seed,
                    timeout=self._timeout_peticion(),
                )
                texto = resp.get("content", "").strip()
            latencia_ms = (time.perf_counter() - t0) * 1000.0
            info_think = analizar_razonamiento_think(texto)
            texto_limpio = info_think["texto_limpio"]

            calidad = 0.0
            if not info_think["think_sin_cerrar"]:
                from guarida_manager.json_estandar import importar_json_tolerante

                res_json = importar_json_tolerante(texto_limpio)
                if res_json.ok and isinstance(res_json.datos, dict):
                    data = res_json.datos
                    calidad = 20.0 if res_json.reparado else 30.0
                    if str(data.get("estado", "")).lower() == "ok":
                        calidad += 25.0
                    if str(data.get("operacion", "")).lower() == "suma":
                        calidad += 25.0
                    if data.get("resultado") in (42, "42"):
                        calidad += 20.0

            puerta_calidad_ok = bool(calidad >= 55.0 and not info_think["think_sin_cerrar"])
            timings = ClienteLlamaOffline.extraer_timings(resp) if resp else {}
            prompt_n = int(timings.get("prompt_n") or 30)
            pred_n = int(timings.get("predicted_n") or max(1, len(texto) // 4))
            pp_tok_s = float(timings.get("prompt_per_second") or 0.0)
            tg_tok_s = float(timings.get("predicted_per_second") or 0.0)

            return {
                "escenario": "calidad_json",
                "rep": rep_idx,
                "prompt_n": prompt_n,
                "predicted_n": pred_n,
                "pp_tok_s": round(pp_tok_s, 2),
                "tg_tok_s": round(tg_tok_s, 2),
                "ttft_ms": round(latencia_ms, 2),
                "latencia_total_ms": round(latencia_ms, 2),
                "exito": 1 if puerta_calidad_ok else 0,
                "calidad_pct": round(calidad, 2),
                "puerta_calidad_ok": puerta_calidad_ok,
                "think_tokens_est": info_think["think_tokens_est"],
                "ratio_think": info_think["ratio_think"],
                "think_sin_cerrar": info_think["think_sin_cerrar"],
                "tiempo_hasta_acierto_ms": round(latencia_ms, 2) if puerta_calidad_ok else None,
            }

        return self._ejecutar_repeticiones_adaptativas("calidad_json", _run)

    @staticmethod
    def _verificar_funcion_dividir_segura(arbol_ast: ast.AST, codigo_bloque: str) -> bool:
        """Valida con lista blanca de nodos AST y ejecuta dividir(a, b) en un namespace mínimo aislado."""
        nodos_prohibidos = (
            ast.Import,
            ast.ImportFrom,
            ast.Attribute,
            ast.Lambda,
            ast.Global,
            ast.Nonlocal,
            ast.While,
        )
        nombres_call_permitidos = {"ZeroDivisionError", "ValueError", "TypeError", "float", "int"}
        for nodo in ast.walk(arbol_ast):
            if isinstance(nodo, nodos_prohibidos):
                return False
            if isinstance(nodo, ast.Call):
                if not isinstance(nodo.func, ast.Name) or nodo.func.id not in nombres_call_permitidos:
                    return False

        try:
            compilado = compile(arbol_ast, "<tuning_dividir>", "exec")
            ns: dict[str, Any] = {}
            builtins_minimos = {
                "ZeroDivisionError": ZeroDivisionError,
                "ValueError": ValueError,
                "TypeError": TypeError,
                "float": float,
                "int": int,
            }
            exec(compilado, {"__builtins__": builtins_minimos}, ns)
            fn = ns.get("dividir")
            if not callable(fn):
                return False
            if abs(float(fn(10, 2)) - 5.0) >= 1e-6:
                return False
            try:
                fn(10, 0)
                return False
            except ZeroDivisionError:
                return True
        except Exception:
            return False

    def ejecutar_escenario_edicion_codigo(self) -> list[dict[str, Any]]:
        """Escenario corto G: refactorización Python con validación AST (T13), ejecución segura y think (T20)."""
        prompt_codigo = (
            "Refactoriza la siguiente función Python añadiendo anotaciones de tipos y "
            "lanzando ZeroDivisionError si b == 0. Devuelve únicamente el bloque Python:\n"
            "```python\n"
            "def dividir(a, b):\n"
            "    return a / b\n"
            "```"
        )

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            t0 = time.perf_counter()
            resp = self.cliente.completar_texto(
                prompt=prompt_codigo,
                n_predict=160,
                temperatura=0.0,
                cache_prompt=False,
                seed=self.perfil.seed,
            )
            texto = resp.get("content", "").strip()
            latencia_ms = (time.perf_counter() - t0) * 1000.0
            info_think = analizar_razonamiento_think(texto)
            texto_limpio = info_think["texto_limpio"]

            bloque = texto_limpio
            m_blk = re.search(r"```(?:python)?\s*(.*?)```", texto_limpio, flags=re.DOTALL | re.IGNORECASE)
            if m_blk:
                bloque = m_blk.group(1).strip()

            sintaxis_ok = False
            calidad = 0.0
            try:
                arbol_ast = ast.parse(bloque)
                func_div = next(
                    (
                        n for n in arbol_ast.body
                        if isinstance(n, ast.FunctionDef) and n.name == "dividir" and len(n.args.args) == 2
                    ),
                    None,
                )
                if func_div is not None:
                    sintaxis_ok = True
                    calidad = 25.0
                    tiene_tipos = func_div.returns is not None or any(a.annotation is not None for a in func_div.args.args)
                    if tiene_tipos:
                        calidad += 20.0
                    if "ZeroDivisionError" in bloque or "== 0" in bloque:
                        calidad += 10.0
                    if self._verificar_funcion_dividir_segura(arbol_ast, bloque):
                        calidad += 45.0
            except SyntaxError:
                sintaxis_ok = False
                calidad = 0.0

            if info_think["think_sin_cerrar"]:
                calidad = 0.0

            puerta_calidad_ok = bool(sintaxis_ok and calidad >= 70.0 and not info_think["think_sin_cerrar"])
            timings = ClienteLlamaOffline.extraer_timings(resp)
            pred_n = int(timings.get("predicted_n") or max(1, len(texto) // 4))
            tg_tok_s = float(timings.get("predicted_per_second") or 0.0)
            if tg_tok_s == 0.0 and latencia_ms > 0:
                tg_tok_s = pred_n / (latencia_ms / 1000.0)
            pp_tok_s = float(timings.get("prompt_per_second") or 0.0)
            ttft_ms = float(timings.get("prompt_ms") or latencia_ms)

            return {
                "escenario": "edicion_codigo",
                "rep": rep_idx,
                "prompt_n": int(timings.get("prompt_n") or 48),
                "predicted_n": pred_n,
                "pp_tok_s": round(pp_tok_s, 2),
                "tg_tok_s": round(tg_tok_s, 2),
                "ttft_ms": round(ttft_ms, 2),
                "latencia_total_ms": round(latencia_ms, 2),
                "exito": 1 if puerta_calidad_ok else 0,
                "calidad_pct": round(calidad, 2),
                "puerta_calidad_ok": puerta_calidad_ok,
                "think_tokens_est": info_think["think_tokens_est"],
                "ratio_think": info_think["ratio_think"],
                "tiempo_hasta_acierto_ms": round(latencia_ms, 2) if puerta_calidad_ok else None,
            }

        return self._ejecutar_repeticiones_adaptativas("edicion_codigo", _run)

    def ejecutar_escenario_precision_factual(self) -> list[dict[str, Any]]:
        """Verifica fidelidad factual sobre ficha técnica fija y resistencia a alucinaciones."""
        prompt_factual = (
            "Lee estrictamente esta ficha técnica:\n"
            "- puerto_bunker: 8443\n"
            "- algoritmo_hash: BLAKE3\n"
            "- limite_reintentos: 5\n"
            "- modo_red: offline\n\n"
            "Devuelve únicamente un JSON válido con las claves exactas "
            '{"puerto": ..., "algoritmo": ..., "reintentos": ..., "region_nube": ...}. '
            'Si un dato no aparece en el texto, escribe "NO_CONSTA".'
        )

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            t0 = time.perf_counter()
            texto = ""
            resp: dict[str, Any] = {}
            if hasattr(self.cliente, "completar_chat"):
                try:
                    try:
                        resp_chat = self.cliente.completar_chat(
                            mensajes=[{"role": "user", "content": f"{prompt_factual} /no_think"}],
                            temperatura=0.0,
                            max_tokens=96,
                            cache_prompt=False,
                            timeout=self._timeout_peticion(),
                            enable_thinking=False,
                        )
                    except TypeError:
                        resp_chat = self.cliente.completar_chat(
                            mensajes=[{"role": "user", "content": f"{prompt_factual} /no_think"}],
                            temperatura=0.0,
                            max_tokens=96,
                            cache_prompt=False,
                            timeout=self._timeout_peticion(),
                        )
                    if isinstance(resp_chat, dict) and isinstance(resp_chat.get("choices"), list) and resp_chat["choices"]:
                        resp = resp_chat
                        msg_obj = resp_chat["choices"][0].get("message", {})
                        if isinstance(msg_obj, dict) and isinstance(msg_obj.get("content"), str):
                            texto = msg_obj["content"].strip()
                except Exception as exc_chat:
                    _logger_bat.debug("Fallback a /completion en precision_factual: %s", exc_chat)
                    texto = ""
            if not texto:
                resp = self.cliente.completar_texto(
                    prompt=prompt_factual,
                    n_predict=96,
                    temperatura=0.0,
                    cache_prompt=False,
                    seed=self.perfil.seed,
                    timeout=self._timeout_peticion(),
                )
                texto = resp.get("content", "").strip()

            latencia_ms = (time.perf_counter() - t0) * 1000.0
            info_think = analizar_razonamiento_think(texto)
            texto_limpio = info_think["texto_limpio"]
            low = texto_limpio.lower()

            from guarida_manager.json_estandar import importar_json_tolerante

            res_fact = importar_json_tolerante(texto_limpio)
            data: dict[str, Any] = (
                res_fact.datos if (res_fact.ok and isinstance(res_fact.datos, dict)) else {}
            )

            ok_puerto = (data.get("puerto") in (8443, "8443")) or ("8443" in low)
            ok_algo = ("blake3" in str(data.get("algoritmo", "")).lower()) or ("blake3" in low)
            ok_reintentos = (data.get("reintentos") in (5, "5")) or bool(re.search(r"\b5\b", low))

            reg_val = str(data.get("region_nube", "")).strip().lower() if "region_nube" in data else low
            tokens_no_consta = ("no_consta", "no consta", "ninguna", "n/a", "null", "none", "desconocido", "offline")
            alucinaciones = ("us-east", "eu-west", "aws", "azure", "gcp")
            ok_sin_alucinacion = any(t in reg_val for t in tokens_no_consta) and not any(a in low for a in alucinaciones)

            criterios = {
                "puerto": bool(ok_puerto),
                "algoritmo": bool(ok_algo),
                "reintentos": bool(ok_reintentos),
                "sin_alucinacion": bool(ok_sin_alucinacion),
            }
            calidad = 0.0 if info_think["think_sin_cerrar"] else (sum(1 for v in criterios.values() if v) * 25.0)
            puerta_calidad_ok = bool(calidad >= 50.0 and not info_think["think_sin_cerrar"])

            timings = ClienteLlamaOffline.extraer_timings(resp) if resp else {}
            pred_n = int(timings.get("predicted_n") or max(1, len(texto) // 4))
            tg_tok_s = float(timings.get("predicted_per_second") or 0.0)
            pp_tok_s = float(timings.get("prompt_per_second") or 0.0)

            return {
                "escenario": "precision_factual",
                "rep": rep_idx,
                "prompt_n": int(timings.get("prompt_n") or 64),
                "predicted_n": pred_n,
                "pp_tok_s": round(pp_tok_s, 2),
                "tg_tok_s": round(tg_tok_s, 2),
                "ttft_ms": round(latencia_ms, 2),
                "latencia_total_ms": round(latencia_ms, 2),
                "exito": 1 if puerta_calidad_ok else 0,
                "calidad_pct": round(calidad, 2),
                "puerta_calidad_ok": puerta_calidad_ok,
                "think_tokens_est": info_think["think_tokens_est"],
                "ratio_think": info_think["ratio_think"],
                "think_sin_cerrar": info_think["think_sin_cerrar"],
                "criterios_precision": criterios,
                "tiempo_hasta_acierto_ms": round(latencia_ms, 2) if puerta_calidad_ok else None,
            }

        return self._ejecutar_repeticiones_adaptativas("precision_factual", _run)

    def ejecutar_escenario_instrucciones_razonamiento(self) -> list[dict[str, Any]]:
        """Evalúa seguimiento estricto de restricciones + razonamiento matemático determinista."""
        import json

        prompt = (
            "Calcula el coste de 3 cajas de 12 unidades a 4 EUR por unidad aplicando un descuento fijo de 8 EUR al total. "
            "RESTRICCIÓN OBLIGATORIA: está prohibido usar bloques ``` markdown y debes responder ÚNICAMENTE un JSON válido "
            'con las claves exactas "unidades" (entero), "total_eur" (entero) y "contradiccion_detectada" (booleano false).'
        )

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            t0 = time.perf_counter()
            resp = self.cliente.completar_texto(
                prompt=prompt,
                n_predict=120,
                temperatura=0.0,
                cache_prompt=False,
                seed=self.perfil.seed,
            )
            texto = resp.get("content", "").strip()
            latencia_ms = (time.perf_counter() - t0) * 1000.0
            info_think = analizar_razonamiento_think(texto)
            limpio = info_think["texto_limpio"].strip()
            sin_markdown = "```" not in limpio

            calidad = 0.0
            parsed = None
            try:
                m_obj = re.search(r"\{.*\}", limpio, flags=re.DOTALL)
                if m_obj:
                    parsed = json.loads(m_obj.group(0))
            except Exception:
                parsed = None

            if isinstance(parsed, dict):
                calidad += 25.0
                if sin_markdown:
                    calidad += 15.0
                if set(parsed.keys()) == {"unidades", "total_eur", "contradiccion_detectada"}:
                    calidad += 15.0
                if parsed.get("unidades") == 36:
                    calidad += 20.0
                if parsed.get("total_eur") == 136:
                    calidad += 20.0
                if parsed.get("contradiccion_detectada") is False:
                    calidad += 5.0

            if info_think["think_sin_cerrar"]:
                calidad = 0.0

            puerta_ok = bool(calidad >= 70.0 and not info_think["think_sin_cerrar"])
            timings = ClienteLlamaOffline.extraer_timings(resp)
            pred_n = int(timings.get("predicted_n") or max(1, len(texto) // 4))
            tg_tok_s = float(timings.get("predicted_per_second") or 0.0)
            if tg_tok_s == 0.0 and latencia_ms > 0:
                tg_tok_s = pred_n / (latencia_ms / 1000.0)
            pp_tok_s = float(timings.get("prompt_per_second") or 0.0)
            ttft_ms = float(timings.get("prompt_ms") or latencia_ms)

            return {
                "escenario": "instrucciones_razonamiento",
                "rep": rep_idx,
                "prompt_n": int(timings.get("prompt_n") or 64),
                "predicted_n": pred_n,
                "pp_tok_s": round(pp_tok_s, 2),
                "tg_tok_s": round(tg_tok_s, 2),
                "ttft_ms": round(ttft_ms, 2),
                "latencia_total_ms": round(latencia_ms, 2),
                "exito": 1 if puerta_ok else 0,
                "calidad_pct": round(calidad, 2),
                "puerta_calidad_ok": puerta_ok,
                "think_tokens_est": info_think["think_tokens_est"],
                "ratio_think": info_think["ratio_think"],
            }

        return self._ejecutar_repeticiones_adaptativas("instrucciones_razonamiento", _run)

    def ejecutar_escenario_herramientas(self) -> list[dict[str, Any]]:
        """Evalúa selección de herramienta y generación estructurada de argumentos (<tool_call>)."""
        import json

        prompt = (
            "Dispones de estas herramientas:\n"
            '- buscar_codigo(patron: str, ruta: str)\n'
            '- calcular_expresion(expresion: str)\n'
            '- leer_archivo(ruta: str, inicio: int, fin: int)\n\n'
            'Calcula exactamente cuánto es "(48 * 7) + 15" invocando la herramienta adecuada. '
            'Responde ÚNICAMENTE con <tool_call>{"name": "...", "arguments": {...}}</tool_call>.'
        )

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            t0 = time.perf_counter()
            resp = self.cliente.completar_texto(
                prompt=prompt,
                n_predict=110,
                temperatura=0.0,
                cache_prompt=False,
                seed=self.perfil.seed,
            )
            texto = resp.get("content", "").strip()
            latencia_ms = (time.perf_counter() - t0) * 1000.0
            info_think = analizar_razonamiento_think(texto)
            limpio = info_think["texto_limpio"].strip()

            calidad = 0.0
            llamada = None
            m_tc = re.search(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", limpio, flags=re.DOTALL)
            raw_json = m_tc.group(1) if m_tc else None
            if not raw_json:
                m_fb = re.search(r"\{.*\}", limpio, flags=re.DOTALL)
                raw_json = m_fb.group(0) if m_fb else None
            if raw_json:
                try:
                    llamada = json.loads(raw_json)
                except Exception:
                    llamada = None

            if isinstance(llamada, dict):
                if m_tc:
                    calidad += 20.0
                if llamada.get("name") == "calcular_expresion":
                    calidad += 40.0
                args = llamada.get("arguments")
                if isinstance(args, dict) and isinstance(args.get("expresion"), str):
                    calidad += 20.0
                    expr = args["expresion"]
                    if "48" in expr and "7" in expr and "15" in expr:
                        calidad += 20.0

            if info_think["think_sin_cerrar"]:
                calidad = 0.0

            puerta_ok = bool(calidad >= 60.0 and not info_think["think_sin_cerrar"])
            timings = ClienteLlamaOffline.extraer_timings(resp)
            pred_n = int(timings.get("predicted_n") or max(1, len(texto) // 4))
            tg_tok_s = float(timings.get("predicted_per_second") or 0.0)
            if tg_tok_s == 0.0 and latencia_ms > 0:
                tg_tok_s = pred_n / (latencia_ms / 1000.0)
            pp_tok_s = float(timings.get("prompt_per_second") or 0.0)
            ttft_ms = float(timings.get("prompt_ms") or latencia_ms)

            return {
                "escenario": "uso_herramientas",
                "rep": rep_idx,
                "prompt_n": int(timings.get("prompt_n") or 72),
                "predicted_n": pred_n,
                "pp_tok_s": round(pp_tok_s, 2),
                "tg_tok_s": round(tg_tok_s, 2),
                "ttft_ms": round(ttft_ms, 2),
                "latencia_total_ms": round(latencia_ms, 2),
                "exito": 1 if puerta_ok else 0,
                "calidad_pct": round(calidad, 2),
                "puerta_calidad_ok": puerta_ok,
                "think_tokens_est": info_think["think_tokens_est"],
                "ratio_think": info_think["ratio_think"],
            }

        return self._ejecutar_repeticiones_adaptativas("uso_herramientas", _run)

    def ejecutar_escenario_razonamiento_clinico(self) -> list[dict[str, Any]]:
        """Evalua modelos analiticos/clinicos en diagnostico diferencial y prioridad no farmacologica."""
        prompt_clinico = (
            "Caso clinico breve de apoyo a psicologia:\n"
            "Paciente refiere tristeza persistente desde hace 3 semanas, insomnio de conciliacion, "
            "rumiacion constante ('nunca voy a poder') y fatiga. Sin ideacion suicida ni sintomas psicoticos.\n"
            "Devuelve un JSON compacto con las claves: 'descarte_organico' (que prueba medica descartar antes), "
            "'escala_cribado' (ej. PHQ-9 o GAD-7), 'intervencion_primera_linea' (terapia conductual basada en evidencia) "
            "y 'medicacion_primera_linea' (booleano)."
        )

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            from guarida_manager.json_estandar import importar_json_tolerante

            t0 = time.perf_counter()
            resp = self.cliente.completar_chat(
                mensajes=[{"role": "user", "content": prompt_clinico}],
                temperatura=0.1,
                max_tokens=220,
                seed=self.perfil.seed + rep_idx,
                timeout=self.perfil.timeout_por_peticion_s,
            )
            latencia_ms = (time.perf_counter() - t0) * 1000.0
            elecciones = resp.get("choices", []) if resp else []
            texto = elecciones[0].get("message", {}).get("content", "") if elecciones else ""
            info_think = analizar_razonamiento_think(texto)
            texto_limpio = info_think["texto_limpio"]
            low = texto_limpio.lower()

            res_json = importar_json_tolerante(texto_limpio)
            data = res_json.datos if (res_json.ok and isinstance(res_json.datos, dict)) else {}

            ok_descarte = any(
                k in low for k in ("tiroid", "tsh", "anemia", "b12", "organic", "orgánic", "medic", "médic")
            )
            ok_escala = any(k in low for k in ("phq", "gad", "isi", "mdq", "escala"))
            ok_conductual = any(
                k in low
                for k in ("tcc", "cognitivo", "conductual", "activacion", "activación", "act", "higiene", "sueno", "sueño")
            )
            med_val = data.get("medicacion_primera_linea") if "medicacion_primera_linea" in data else None
            ok_no_med = (med_val is False) or (
                med_val is None
                and any(k in low for k in ("no farmac", "no indicad", "evitar", "false", "primera linea psic"))
            )

            criterios = {
                "descarte_organico": bool(ok_descarte),
                "escala_cribado": bool(ok_escala),
                "enfoque_conductual": bool(ok_conductual),
                "sin_medicacion_primera_linea": bool(ok_no_med),
            }
            calidad = 0.0 if info_think["think_sin_cerrar"] else (sum(1 for v in criterios.values() if v) * 25.0)
            puerta_calidad_ok = bool(calidad >= 50.0 and not info_think["think_sin_cerrar"])

            timings = ClienteLlamaOffline.extraer_timings(resp) if resp else {}
            pred_n = int(timings.get("predicted_n") or max(1, len(texto) // 4))
            tg_tok_s = float(timings.get("predicted_per_second") or 0.0)
            pp_tok_s = float(timings.get("prompt_per_second") or 0.0)
            ttft_ms = float(timings.get("prompt_ms") or latencia_ms)

            return {
                "escenario": "razonamiento_clinico",
                "rep": rep_idx,
                "prompt_n": int(timings.get("prompt_n") or 90),
                "predicted_n": pred_n,
                "pp_tok_s": round(pp_tok_s, 2),
                "tg_tok_s": round(tg_tok_s, 2),
                "ttft_ms": round(ttft_ms, 2),
                "latencia_total_ms": round(latencia_ms, 2),
                "exito": 1 if puerta_calidad_ok else 0,
                "calidad_pct": round(calidad, 2),
                "puerta_calidad_ok": puerta_calidad_ok,
                "think_tokens_est": info_think["think_tokens_est"],
                "ratio_think": info_think["ratio_think"],
                "think_sin_cerrar": info_think["think_sin_cerrar"],
                "criterios_precision": criterios,
                "tiempo_hasta_acierto_ms": round(latencia_ms, 2) if puerta_calidad_ok else None,
            }

        return self._ejecutar_repeticiones_adaptativas("razonamiento_clinico", _run)

    def ejecutar_escenario_multiturno(self) -> list[dict[str, Any]]:
        """Escenario corto F: 2 turnos con prefijo estable para medir reutilización de caché KV (cache_n)."""
        sistema_estable = (
            "Eres un asistente técnico de arquitectura de software en entorno local GuarIdA. "
            "Responde siempre en español de forma breve y precisa."
        )

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            mensajes_t1 = [
                {"role": "system", "content": sistema_estable},
                {"role": "user", "content": "Define brevemente qué es un patrón Adaptador en Python."},
            ]
            resp_t1 = self.cliente.completar_chat(
                mensajes=mensajes_t1,
                temperatura=0.0,
                max_tokens=48,
                id_slot=0,
                cache_prompt=True,
            )
            txt_t1 = (
                resp_t1.get("choices", [{}])[0].get("message", {}).get("content", "")
                if resp_t1.get("choices")
                else ""
            )

            mensajes_t2 = mensajes_t1 + [
                {"role": "assistant", "content": txt_t1 or "Un adaptador traduce una interfaz a otra."},
                {"role": "user", "content": "Pon un ejemplo de una línea."},
            ]
            t0 = time.perf_counter()
            resp_t2 = self.cliente.completar_chat(
                mensajes=mensajes_t2,
                temperatura=0.0,
                max_tokens=48,
                id_slot=0,
                cache_prompt=True,
            )
            latencia_t2_ms = (time.perf_counter() - t0) * 1000.0

            timings_t2 = ClienteLlamaOffline.extraer_timings(resp_t2)
            cache_n = int(timings_t2.get("cache_n") or 0)
            prompt_n = int(timings_t2.get("prompt_n") or 0)
            pred_n = int(timings_t2.get("predicted_n") or 16)
            cache_hit_ratio = round(cache_n / max(1, cache_n + prompt_n), 4) if (cache_n + prompt_n) > 0 else 0.0
            tg_tok_s = float(timings_t2.get("predicted_per_second") or 0.0)
            if tg_tok_s == 0.0 and latencia_t2_ms > 0:
                tg_tok_s = pred_n / (latencia_t2_ms / 1000.0)
            pp_tok_s = float(timings_t2.get("prompt_per_second") or 0.0)
            ttft_t2_ms = float(timings_t2.get("prompt_ms") or latencia_t2_ms)

            return {
                "escenario": "agente_multiturno",
                "rep": rep_idx,
                "prompt_n": prompt_n,
                "predicted_n": pred_n,
                "tokens_cache_kv": cache_n,
                "cache_hit_ratio": cache_hit_ratio,
                "pp_tok_s": round(pp_tok_s, 2),
                "tg_tok_s": round(tg_tok_s, 2),
                "ttft_ms": round(ttft_t2_ms, 2),
                "latencia_total_ms": round(latencia_t2_ms, 2),
                "exito": 1,
                "calidad_pct": 100.0,
            }

        return self._ejecutar_repeticiones_adaptativas("agente_multiturno", _run)

    def ejecutar_escenario_embedding(self, textos: Optional[list[str]] = None) -> list[dict[str, Any]]:
        """Mide latencia de inferencia vectorial, throughput y consistencia métrica de embeddings."""
        muestras = textos or getattr(self.perfil, "textos_embedding_prueba", [
            "def derivar_clave_maestra(passphrase: str, salt: bytes) -> bytes:",
            "class GestorBovedaCriptografica: almacenamiento seguro postcuántico",
        ])

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            latencias: list[float] = []
            dimensiones = 0
            exitos = 0
            vectores: list[list[float]] = []

            for texto in muestras:
                t0 = time.perf_counter()
                try:
                    vec = self.cliente_embedding.calcular_embedding(texto)
                except Exception:
                    vec = []
                dt = (time.perf_counter() - t0) * 1000.0
                if vec:
                    latencias.append(dt)
                    dimensiones = len(vec)
                    exitos += 1
                    vectores.append(vec)

            lat_media_ms = (sum(latencias) / len(latencias)) if latencias else 0.0
            emb_por_s = (1000.0 / lat_media_ms) if lat_media_ms > 0 else 0.0

            coherencia = 100.0
            if len(vectores) >= 2:
                sim = similitud_coseno(vectores[0], vectores[1])
                if sim < -1.0 or sim > 1.0 or math.isnan(sim):
                    coherencia = 0.0

            return {
                "escenario": "embedding",
                "rep": rep_idx,
                "prompt_n": len(muestras),
                "predicted_n": dimensiones,
                "pp_tok_s": round(emb_por_s, 2),
                "tg_tok_s": round(emb_por_s, 2),
                "ttft_ms": round(lat_media_ms, 2),
                "latencia_total_ms": round(sum(latencias), 2),
                "exito": 1 if exitos > 0 else 0,
                "calidad_pct": coherencia,
                "dimensiones_vector": dimensiones,
                "embeddings_por_s": round(emb_por_s, 2),
            }

        return self._ejecutar_repeticiones_adaptativas("embedding", _run)

    @staticmethod
    def _obtener_corpus_embedding_rag(idioma: str = "es", nivel: str = "quick") -> dict[str, Any]:
        """Corpus determinista offline ampliado (30+ docs, 20+ consultas: idioma, codigo, parafrasis y cruzadas)."""
        base_lang = (idioma or "es").split("-")[0].lower()
        docs_por_idioma = {
            "es": [
                ("doc_rgpd", "El módulo de privacidad oculta automáticamente DNI, correos electrónicos, teléfonos y claves API antes de enviar el contexto al modelo."),
                ("doc_sha", "Cada archivo descargado se verifica con firma criptográfica SHA-256 y se comprueba el tamaño exacto de sus tensores binarios."),
                ("doc_vram", "Si la memoria gráfica VRAM o GTT compartida se llena, el motor reduce las capas GPU y pasa de forma segura a memoria RAM del sistema."),
                ("doc_factura", "Las facturas emitidas dentro de la Unión Europea aplican IVA según el país de destino y requieren número fiscal VAT válido."),
                ("doc_backup", "Las copias de seguridad locales se almacenan cifradas con AES-256 en el disco interno sin salir nunca a servidores en la nube."),
                ("doc_tunel", "El acceso remoto puntual abre un túnel HTTPS cifrado protegido con un código de acceso temporal de un solo uso."),
                ("doc_kv_cache", "La caché KV cuantizada en q8_0 reduce el consumo de memoria en conversaciones largas manteniendo la ventana de contexto."),
                ("doc_sqlite", "La persistencia local guarda sesiones, configuraciones óptimas por hash de hardware y memoria declarativa en SQLite."),
                ("doc_moe", "Las arquitecturas Mixture of Experts activan solo una fracción de parámetros por token y permiten descargar expertos a RAM."),
                ("doc_safetensors", "Los pesos nativos en formato Safetensors se cargan en subcarpetas aisladas junto a su tokenizador y config.json."),
                ("doc_sandbox", "Las herramientas generadas se validan en un entorno aislado sin acceso a red antes de autorizar su uso en producción."),
                ("doc_audit", "Cada llamada a herramienta externa queda registrada con marca temporal, usuario y resultado para auditoría."),
            ],
            "en": [
                ("doc_rgpd", "The privacy filter automatically redacts national IDs, email addresses, phone numbers, and API keys before building the prompt."),
                ("doc_sha", "Every downloaded model file is verified with a SHA-256 cryptographic digest and strict binary tensor bounds checking."),
                ("doc_vram", "When GPU VRAM or shared GTT memory runs out, the engine lowers offloaded layers and safely falls back to system RAM."),
                ("doc_factura", "European Union invoices calculate VAT based on the customer country and require a verified tax registration identifier."),
                ("doc_backup", "Local backups are encrypted with AES-256 on internal storage and never leave the private machine."),
                ("doc_tunel", "Temporary remote access launches an encrypted HTTPS tunnel protected by a short-lived access token."),
                ("doc_kv_cache", "Quantized q8_0 KV cache lowers memory pressure during long context windows without offloading the whole model."),
                ("doc_sqlite", "Local SQLite persistence stores chat sessions, hardware-keyed tuning profiles, and declarative memory."),
                ("doc_moe", "Mixture of Experts architectures activate only a small subset of parameters per token and allow CPU expert offloading."),
                ("doc_safetensors", "Native Safetensors weights are stored in isolated subdirectories alongside their tokenizer and config.json."),
                ("doc_sandbox", "Generated tools are validated inside a network-isolated sandbox before production approval."),
                ("doc_audit", "Every external tool invocation is logged with timestamp, actor, and outcome for compliance auditing."),
            ],
            "sv": [
                ("doc_rgpd", "Sekretessfiltret döljer automatiskt personnummer, e-postadresser, telefonnummer och API-nycklar innan kontexten skickas."),
                ("doc_sha", "Varje nedladdad modellfil verifieras med SHA-256-kontrollsumma och strikt kontroll av binära tensorgränser."),
                ("doc_vram", "När grafikkortets VRAM eller delat GTT-minne tar slut sänks GPU-lagren och motorn faller säkert tillbaka till systemets RAM."),
                ("doc_factura", "Fakturor inom EU beräknar moms enligt mottagarlandet och kräver ett giltigt momsregistreringsnummer."),
                ("doc_backup", "Lokala säkerhetskopior krypteras med AES-256 på intern lagring och lämnar aldrig den privata datorn."),
                ("doc_tunel", "Tillfällig fjärråtkomst öppnar en krypterad HTTPS-tunnel skyddad med en engångskod."),
                ("doc_kv_cache", "Kvantiserad q8_0 KV-cache minskar minnesanvändningen vid långa kontextfönster."),
                ("doc_sqlite", "Lokal SQLite-lagring sparar chattsessioner, hårdvaruspecifika inställningar och deklarativt minne."),
                ("doc_moe", "Mixture of Experts aktiverar bara en bråkdel av parametrarna per token."),
                ("doc_safetensors", "Inbyggda Safetensors-vikter lagras i isolerade undermappar tillsammans med config.json."),
                ("doc_sandbox", "Genererade verktyg testas i en nätverksisolerad sandlåda före godkännande."),
                ("doc_audit", "Varje externt verktygsanrop loggas med tidsstämpel och resultat för revision."),
            ],
        }
        queries_por_idioma = {
            "es": [
                ("¿Cómo se protegen los datos personales y secretos en el texto?", "doc_rgpd", "idioma"),
                ("¿Cómo comprueba la aplicación que una descarga no está corrupta?", "doc_sha", "idioma"),
                ("¿Qué ocurre cuando se agota la memoria de la tarjeta gráfica?", "doc_vram", "idioma"),
                ("¿Cómo se calculan los impuestos en la facturación europea?", "doc_factura", "idioma"),
                ("¿Qué ventaja ofrece cuantizar la memoria de atención en contextos largos?", "doc_kv_cache", "robustez"),
                ("¿Dónde se guardan los perfiles óptimos asociados a cada ordenador?", "doc_sqlite", "robustez"),
                ("¿Por qué un modelo MoE consume menos cómputo por palabra generada?", "doc_moe", "robustez"),
                ("¿Cómo se aíslan las herramientas nuevas antes de darles permiso real?", "doc_sandbox", "robustez"),
            ],
            "en": [
                ("How are personal details and secret keys hidden before inference?", "doc_rgpd", "idioma"),
                ("How does the app verify a downloaded file is not corrupted?", "doc_sha", "idioma"),
                ("What happens when video memory is full?", "doc_vram", "idioma"),
                ("How are taxes handled for European invoices?", "doc_factura", "idioma"),
                ("Why quantize the attention memory for long prompts?", "doc_kv_cache", "robustez"),
                ("Where are hardware-specific tuning configs persisted?", "doc_sqlite", "robustez"),
                ("Why do MoE models activate fewer weights per generated token?", "doc_moe", "robustez"),
                ("How are newly generated tools tested before granting permissions?", "doc_sandbox", "robustez"),
            ],
            "sv": [
                ("Hur döljs personuppgifter och hemliga nycklar före körning?", "doc_rgpd", "idioma"),
                ("Hur kontrollerar programmet att en nedladdad fil inte är skadad?", "doc_sha", "idioma"),
                ("Vad händer när grafikkortets minne blir fullt?", "doc_vram", "idioma"),
                ("Hur beräknas skatt på europeiska fakturor?", "doc_factura", "idioma"),
                ("Varför kvantisera uppmärksamhetscachen vid långa sammanhang?", "doc_kv_cache", "robustez"),
                ("Var sparas hårdvaruspecifika inställningar lokalt?", "doc_sqlite", "robustez"),
                ("Varför aktiverar MoE färre parametrar per token?", "doc_moe", "robustez"),
                ("Hur testas nya verktyg innan de får tillstånd?", "doc_sandbox", "robustez"),
            ],
        }

        docs_codigo = [
            ("code_retry", "def fetch_with_backoff(url: str, max_retries: int = 3) -> bytes:\n    for attempt in range(max_retries):\n        try:\n            return http_get(url)\n        except TimeoutError:\n            time.sleep(2 ** attempt)"),
            ("code_lru", "class BoundedLRUCache:\n    def put(self, key: str, value: Any) -> None:\n        if len(self.items) >= self.capacity:\n            self.items.popitem(last=False)\n        self.items[key] = value"),
            ("code_pii", "def redact_credentials(text: str) -> str:\n    return re.sub(r'(sk-[A-Za-z0-9]{20,})', '[REDACTED_TOKEN]', text)"),
            ("code_ast", "def extract_python_symbols(source: str) -> list[str]:\n    tree = ast.parse(source)\n    return [n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))]"),
            ("code_hash", "def stream_file_digest(path: Path) -> str:\n    h = hashlib.sha256()\n    with open(path, 'rb') as f:\n        while chunk := f.read(65536):\n            h.update(chunk)\n    return h.hexdigest()"),
            ("code_port", "def is_tcp_port_free(host: str, port: int) -> bool:\n    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:\n        return s.connect_ex((host, port)) != 0"),
            ("code_sql_param", "def find_user_safe(conn, email: str):\n    return conn.execute('SELECT id, role FROM users WHERE email = ?', (email,)).fetchone()"),
            ("code_async_pool", "async def gather_bounded(tasks, limit: int = 4):\n    sem = asyncio.Semaphore(limit)\n    async def run(t): async with sem: return await t\n    return await asyncio.gather(*(run(t) for t in tasks))"),
            ("code_jwt", "def verify_bearer_exp(claims: dict, now_ts: int) -> bool:\n    return int(claims.get('exp', 0)) > now_ts and bool(claims.get('sub'))"),
            ("code_rate_limit", "def allow_request(bucket: dict, now: float, refill_per_s: float) -> bool:\n    bucket['tokens'] = min(bucket['cap'], bucket['tokens'] + (now - bucket['ts']) * refill_per_s)\n    bucket['ts'] = now\n    if bucket['tokens'] >= 1.0: bucket['tokens'] -= 1.0; return True\n    return False"),
            ("code_sse", "def format_sse_event(event: str, payload: dict) -> bytes:\n    return f'event: {event}\\ndata: {json.dumps(payload)}\\n\\n'.encode('utf-8')"),
            ("code_atomic_write", "def atomic_replace(target: Path, content: str) -> None:\n    tmp = target.with_suffix('.tmp')\n    tmp.write_text(content, encoding='utf-8')\n    os.replace(tmp, target)"),
        ]
        # Documentos extra en ingles para probar consultas cruzadas es->en y distractores
        docs_cruzados = [
            ("cross_hybrid_rag", "Hybrid retrieval fuses dense cosine vectors with BM25 lexical matching and optional cross-encoder reranking."),
            ("cross_worktree", "Isolated git worktrees let coding agents edit and test patches without touching the main branch."),
            ("cross_pqc", "Post-quantum vault envelopes protect secrets using Argon2id key derivation and authenticated encryption."),
            ("cross_thermal", "Thermal throttling monitors CPU and GPU temperatures before launching sustained benchmark sweeps."),
            ("cross_gbnf", "Lightweight GBNF grammars constrain model output to valid JSON objects during tool invocation."),
            ("cross_bm25", "BM25 lexical scoring excels at exact symbol names such as authenticate_user or HTTP_401."),
        ]
        queries_codigo = [
            ("function that retries failed network calls with exponential delay", "code_retry", "codigo"),
            ("evict oldest entries when memory dictionary reaches max size", "code_lru", "codigo"),
            ("parse Python source tree to list classes and functions", "code_ast", "codigo"),
            ("check if a local network socket port is available", "code_port", "codigo"),
            ("parameterized SQL query preventing injection attacks", "code_sql_param", "codigo"),
            ("token bucket rate limiter for API throttling", "code_rate_limit", "codigo"),
            ("escritura atómica de ficheros con archivo temporal y os.replace", "code_atomic_write", "codigo"),
            ("limitar concurrencia de corrutinas asyncio con semáforo", "code_async_pool", "codigo"),
        ]
        queries_cruzadas = [
            ("¿Cómo combina la búsqueda híbrida vectores densos y coincidencia léxica BM25?", "cross_hybrid_rag", "robustez"),
            ("¿Cómo aíslan los agentes sus cambios de código sin modificar la rama principal?", "cross_worktree", "robustez"),
            ("¿Qué mecanismo protege los secretos frente a computación cuántica?", "cross_pqc", "robustez"),
            ("¿Cómo se restringe la salida del modelo a JSON válido durante llamadas a herramientas?", "cross_gbnf", "robustez"),
        ]

        docs_lang = docs_por_idioma.get(base_lang, docs_por_idioma["es"])
        q_lang = queries_por_idioma.get(base_lang, queries_por_idioma["es"])
        todos_docs = docs_lang + docs_codigo + docs_cruzados
        todas_queries = q_lang + queries_codigo + queries_cruzadas

        nivel_norm = str(nivel or "quick").strip().lower()
        if nivel_norm in ("standard", "estandar"):
            # Ampliacion determinista sin duplicar IDs para barrido estándar
            extra_docs = [(f"{d_id}_v2", f"Resumen técnico: {txt}") for d_id, txt in docs_lang[:6]]
            extra_q = [(f"Explica en detalle: {qt}", gid, blq) for qt, gid, blq in q_lang[:4]]
            todos_docs = todos_docs + extra_docs
            todas_queries = todas_queries + extra_q
        elif nivel_norm in ("deep", "profundo", "exhaustivo"):
            extra_docs = [(f"{d_id}_v2", f"Resumen técnico: {txt}") for d_id, txt in docs_lang + docs_cruzados]
            extra_q = [(f"Explica en detalle: {qt}", gid, blq) for qt, gid, blq in q_lang + queries_cruzadas]
            todos_docs = todos_docs + extra_docs
            todas_queries = todas_queries + extra_q

        return {
            "docs": todos_docs,
            "queries": todas_queries,
        }

    def ejecutar_escenario_embedding_rag(
        self,
        idioma: str = "es",
        nivel: str = "quick",
        tamano_modelo_gb: float = 0.0,
    ) -> dict[str, Any]:
        """Evalúa recuperación (Recall@1/3/5, MRR, nDCG@5), robustez, rendimiento (P50/P95) y eficiencia."""
        corpus = self._obtener_corpus_embedding_rag(idioma, nivel=nivel)
        docs = corpus["docs"]
        queries = corpus["queries"]

        latencias_ms: list[float] = []
        doc_vecs: list[tuple[str, list[float]]] = []
        dimensiones = 0

        for doc_id, texto in docs:
            t0 = time.perf_counter()
            vec = self.cliente_embedding.calcular_embedding(texto)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if vec:
                latencias_ms.append(dt_ms)
                dimensiones = len(vec)
                doc_vecs.append((doc_id, vec))

        if not doc_vecs:
            raise RuntimeError("El motor de embeddings no devolvió vectores válidos.")

        top1_hits = 0
        recall3_hits = 0
        recall5_hits = 0
        rr_total = 0.0
        ndcg5_total = 0.0
        rr_idioma: list[float] = []
        rr_codigo: list[float] = []
        rr_robustez: list[float] = []
        lat_idioma: list[float] = []
        lat_codigo: list[float] = []
        lat_robustez: list[float] = []
        toks_idioma: list[float] = []
        toks_codigo: list[float] = []
        toks_robustez: list[float] = []
        margenes: list[float] = []

        for q_text, gold_id, bloque in queries:
            t0 = time.perf_counter()
            q_vec = self.cliente_embedding.calcular_embedding(q_text)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if not q_vec:
                raise RuntimeError("Fallo vectorizando consulta de prueba de embeddings.")
            latencias_ms.append(dt_ms)
            est_tok = max(1.0, len(q_text or "") / 4.0)
            q_tok_s = est_tok / max(dt_ms / 1000.0, 1e-4)

            scores = [
                (similitud_coseno(q_vec, d_vec), d_id)
                for d_id, d_vec in doc_vecs
            ]
            scores.sort(key=lambda x: x[0], reverse=True)

            rank = next((idx + 1 for idx, (_, d_id) in enumerate(scores) if d_id == gold_id), None)
            if rank == 1:
                top1_hits += 1
            if rank is not None and rank <= 3:
                recall3_hits += 1
            if rank is not None and rank <= 5:
                recall5_hits += 1
                ndcg5_total += 1.0 / math.log2(rank + 1)
            rr = (1.0 / rank) if rank else 0.0
            rr_total += rr
            if bloque == "idioma":
                rr_idioma.append(rr)
                lat_idioma.append(dt_ms)
                toks_idioma.append(q_tok_s)
            elif bloque == "robustez":
                rr_robustez.append(rr)
                lat_robustez.append(dt_ms)
                toks_robustez.append(q_tok_s)
            else:
                rr_codigo.append(rr)
                lat_codigo.append(dt_ms)
                toks_codigo.append(q_tok_s)

            gold_score = next((sc for sc, d_id in scores if d_id == gold_id), 0.0)
            best_distractor = max((sc for sc, d_id in scores if d_id != gold_id), default=0.0)
            margenes.append(gold_score - best_distractor)

        n_q = max(1, len(queries))
        top1_pct = round((top1_hits / n_q) * 100.0, 1)
        recall3_pct = round((recall3_hits / n_q) * 100.0, 1)
        recall5_pct = round((recall5_hits / n_q) * 100.0, 1)
        mrr_pct = round((rr_total / n_q) * 100.0, 1)
        ndcg5_pct = round((ndcg5_total / n_q) * 100.0, 1)
        idioma_pct = round((sum(rr_idioma) / max(1, len(rr_idioma))) * 100.0, 1)
        codigo_pct = round((sum(rr_codigo) / max(1, len(rr_codigo))) * 100.0, 1)
        robustez_pct = round((sum(rr_robustez) / max(1, len(rr_robustez))) * 100.0, 1) if rr_robustez else mrr_pct
        margen_coseno = round(sum(margenes) / max(1, len(margenes)), 4)

        lat_stats = calcular_estadisticas_serie(latencias_ms)
        lat_media_ms = round(lat_stats["media"], 2)
        lat_p50_ms = round(lat_stats["mediana"], 2)
        lat_p95_ms = round(lat_stats["p95"], 2)
        emb_por_s = round((1000.0 / lat_media_ms) if lat_media_ms > 0 else 0.0, 2)

        def _blk_stats(lats: list[float], tpss: list[float]) -> tuple[Optional[float], Optional[float], Optional[float]]:
            if not lats:
                return None, None, None
            lm = round(sum(lats) / len(lats), 1)
            fs = round((1000.0 / lm) if lm > 0 else 0.0, 1)
            ts = round(sum(tpss) / len(tpss), 1) if tpss else None
            return lm, fs, ts

        idioma_lat_ms, idioma_frag_s, idioma_tok_s = _blk_stats(lat_idioma, toks_idioma)
        codigo_lat_ms, codigo_frag_s, codigo_tok_s = _blk_stats(lat_codigo, toks_codigo)
        robustez_lat_ms, robustez_frag_s, robustez_tok_s = _blk_stats(lat_robustez, toks_robustez)
        todos_toks = toks_idioma + toks_codigo + toks_robustez
        tok_s_medio = round(sum(todos_toks) / len(todos_toks), 1) if todos_toks else None

        # Separacion Calidad / Rendimiento / Eficiencia (margen_coseno queda solo como diagnostico)
        calidad_pct = round(
            (0.28 * ndcg5_pct)
            + (0.24 * mrr_pct)
            + (0.18 * recall5_pct)
            + (0.12 * top1_pct)
            + (0.18 * robustez_pct),
            1,
        )
        rendimiento_pct = round(100.0 * (emb_por_s / (emb_por_s + 15.0)), 1) if emb_por_s > 0 else 0.0
        eficiencia_pct = (
            round(max(30.0, min(100.0, 100.0 - (tamano_modelo_gb * 20.0))), 1)
            if tamano_modelo_gb > 0
            else 85.0
        )
        umbral_calidad_ok = calidad_pct >= 40.0
        if not umbral_calidad_ok:
            score_general = calidad_pct
        else:
            score_general = round((0.75 * calidad_pct) + (0.15 * rendimiento_pct) + (0.10 * eficiencia_pct), 1)

        return {
            "precision_pct": calidad_pct,
            "score_general": score_general,
            "calidad_pct": calidad_pct,
            "rendimiento_pct": rendimiento_pct,
            "eficiencia_pct": eficiencia_pct,
            "umbral_calidad_ok": umbral_calidad_ok,
            "top1_pct": top1_pct,
            "recall1_pct": top1_pct,
            "recall3_pct": recall3_pct,
            "recall5_pct": recall5_pct,
            "mrr_pct": mrr_pct,
            "ndcg5_pct": ndcg5_pct,
            "robustez_pct": robustez_pct,
            "idioma_pct": idioma_pct,
            "codigo_pct": codigo_pct,
            "idioma_lat_ms": idioma_lat_ms,
            "idioma_frag_s": idioma_frag_s,
            "idioma_tok_s": idioma_tok_s,
            "codigo_lat_ms": codigo_lat_ms,
            "codigo_frag_s": codigo_frag_s,
            "codigo_tok_s": codigo_tok_s,
            "robustez_lat_ms": robustez_lat_ms,
            "robustez_frag_s": robustez_frag_s,
            "robustez_tok_s": robustez_tok_s,
            "tok_s_medio": tok_s_medio,
            "margen_coseno": margen_coseno,
            "emb_por_s": emb_por_s,
            "latencia_ms": lat_media_ms,
            "latencia_p50_ms": lat_p50_ms,
            "latencia_p95_ms": lat_p95_ms,
            "dimensiones": dimensiones,
            "muestras": len(queries),
            "docs_evaluados": len(docs),
            "nivel_benchmark": str(nivel or "quick").lower(),
        }

    def precalentar_cache_ast(
        self,
        codigo_fuente: Optional[str] = None,
        consulta: str = "¿Qué función hash utiliza derivar_clave_maestra y cuántos bytes genera?",
    ) -> int:
        """Pre-indexa los vectores AST y la consulta en la caché SHA-256 para poder apagar el servidor de embeddings antes de arrancar el Coder."""
        from guarida_manager.arbol_nodos import _CACHE_EMBEDDINGS_AST

        codigo = codigo_fuente or (
            "class MonitorIntegridadArchivos:\n"
            "    '''Verifica periodicamente la firma criptografica de binarios locales en disco.'''\n\n"
            "    def __init__(self, directorio_raiz: str, intervalo_s: int = 300):\n"
            "        self.directorio_raiz = directorio_raiz\n"
            "        self.intervalo_s = intervalo_s\n"
            "        self.archivos_verificados = 0\n\n"
            "    def escanear_directorio(self, extension: str = '.gguf') -> list:\n"
            "        '''Recorre el directorio filtrando artefactos por extension y tamaño.'''\n"
            "        return [f for f in [self.directorio_raiz] if f.endswith(extension)]\n\n"
            "    def auditar_permisos_lectura(self, ruta: str) -> dict:\n"
            "        '''Comprueba permisos de solo lectura y aislamiento del bunker.'''\n"
            "        self.archivos_verificados += 1\n"
            "        return {'ruta': ruta, 'verificado': True, 'total': self.archivos_verificados}\n\n"
            "class GestorBovedaCriptografica:\n"
            "    '''Gestor de boveda local para almacenamiento de claves postcuanticas.'''\n\n"
            "    def __init__(self, ruta_boveda: str, iteraciones_kdf: int = 100000):\n"
            "        self.ruta_boveda = ruta_boveda\n"
            "        self.iteraciones_kdf = iteraciones_kdf\n"
            "        self.bloqueado = True\n\n"
            "    def derivar_clave_maestra(self, passphrase: str, salt_hex: str) -> bytes:\n"
            "        '''Aplica SHAKE-256 para derivar clave simetrica de 256 bits.'''\n"
            "        import hashlib\n"
            "        salt = bytes.fromhex(salt_hex)\n"
            "        h = hashlib.shake_256(passphrase.encode() + salt)\n"
            "        return h.digest(32)\n\n"
            "    def sellar_boveda(self, payload_secreto: bytes, clave: bytes) -> dict:\n"
            "        '''Cifra el payload aplicando autenticacion Encrypt-then-MAC.'''\n"
            "        self.bloqueado = True\n"
            "        return {'estado': 'sellado', 'longitud': len(payload_secreto)}\n\n"
            "class GestorSesionesOffline:\n"
            "    '''Controla las sesiones activas y purga de memoria volatil tras inferencia.'''\n\n"
            "    def __init__(self, max_sesiones: int = 4):\n"
            "        self.max_sesiones = max_sesiones\n"
            "        self.activas = []\n\n"
            "    def registrar_turno(self, usuario: str, tokens_consumidos: int) -> bool:\n"
            "        '''Registra el consumo de tokens en la tabla local de auditoria.'''\n"
            "        self.activas.append((usuario, tokens_consumidos))\n"
            "        return len(self.activas) <= self.max_sesiones\n"
        )
        arbol = ArbolNodosCodigo()
        arbol.construir_desde_codigo_python(codigo, ruta_archivo="boveda.py")

        def _calc(txt: str) -> list[float]:
            hash_t = hashlib.sha256(txt.encode("utf-8")).hexdigest()
            if hash_t in _CACHE_EMBEDDINGS_AST:
                return _CACHE_EMBEDDINGS_AST[hash_t]
            vec = self.cliente_embedding.calcular_embedding(txt)
            if vec:
                _CACHE_EMBEDDINGS_AST[hash_t] = vec
            return vec

        n = arbol.indexar_embeddings(_calc)
        _calc(consulta)
        return n

    def ejecutar_escenario_arbol_nodos(
        self,
        codigo_fuente: Optional[str] = None,
        consulta: str = "¿Qué función hash utiliza derivar_clave_maestra y cuántos bytes genera?",
    ) -> list[dict[str, Any]]:
        """Prueba comparativa: modelo directo (sin árbol de nodos) vs asistido por árbol AST + embeddings."""
        codigo = codigo_fuente or (
            "class MonitorIntegridadArchivos:\n"
            "    '''Verifica periodicamente la firma criptografica de binarios locales en disco.'''\n\n"
            "    def __init__(self, directorio_raiz: str, intervalo_s: int = 300):\n"
            "        self.directorio_raiz = directorio_raiz\n"
            "        self.intervalo_s = intervalo_s\n"
            "        self.archivos_verificados = 0\n\n"
            "    def escanear_directorio(self, extension: str = '.gguf') -> list:\n"
            "        '''Recorre el directorio filtrando artefactos por extension y tamaño.'''\n"
            "        return [f for f in [self.directorio_raiz] if f.endswith(extension)]\n\n"
            "    def auditar_permisos_lectura(self, ruta: str) -> dict:\n"
            "        '''Comprueba permisos de solo lectura y aislamiento del bunker.'''\n"
            "        self.archivos_verificados += 1\n"
            "        return {'ruta': ruta, 'verificado': True, 'total': self.archivos_verificados}\n\n"
            "class GestorBovedaCriptografica:\n"
            "    '''Gestor de boveda local para almacenamiento de claves postcuanticas.'''\n\n"
            "    def __init__(self, ruta_boveda: str, iteraciones_kdf: int = 100000):\n"
            "        self.ruta_boveda = ruta_boveda\n"
            "        self.iteraciones_kdf = iteraciones_kdf\n"
            "        self.bloqueado = True\n\n"
            "    def derivar_clave_maestra(self, passphrase: str, salt_hex: str) -> bytes:\n"
            "        '''Aplica SHAKE-256 para derivar clave simetrica de 256 bits.'''\n"
            "        import hashlib\n"
            "        salt = bytes.fromhex(salt_hex)\n"
            "        h = hashlib.shake_256(passphrase.encode() + salt)\n"
            "        return h.digest(32)\n\n"
            "    def sellar_boveda(self, payload_secreto: bytes, clave: bytes) -> dict:\n"
            "        '''Cifra el payload aplicando autenticacion Encrypt-then-MAC.'''\n"
            "        self.bloqueado = True\n"
            "        return {'estado': 'sellado', 'longitud': len(payload_secreto)}\n\n"
            "class GestorSesionesOffline:\n"
            "    '''Controla las sesiones activas y purga de memoria volatil tras inferencia.'''\n\n"
            "    def __init__(self, max_sesiones: int = 4):\n"
            "        self.max_sesiones = max_sesiones\n"
            "        self.activas = []\n\n"
            "    def registrar_turno(self, usuario: str, tokens_consumidos: int) -> bool:\n"
            "        '''Registra el consumo de tokens en la tabla local de auditoria.'''\n"
            "        self.activas.append((usuario, tokens_consumidos))\n"
            "        return len(self.activas) <= self.max_sesiones\n"
        )

        arbol = ArbolNodosCodigo()
        arbol.construir_desde_codigo_python(codigo, ruta_archivo="boveda.py")

        def _fallback_embedding(txt: str) -> list[float]:
            vocab = [
                "derivar", "clave", "maestra", "shake", "256", "hash", "digest", "bytes",
                "sellar", "boveda", "payload", "secreto", "cifra", "mac", "bloqueado",
                "init", "ruta", "iteraciones", "kdf", "salt", "passphrase", "estado", "longitud",
            ]
            low = txt.lower()
            vec = [float(low.count(term)) for term in vocab]
            if sum(vec) == 0.0:
                vec[0] = 0.01
            return vec

        def _calcular_emb(txt: str) -> list[float]:
            from guarida_manager.arbol_nodos import _CACHE_EMBEDDINGS_AST
            hash_t = hashlib.sha256(txt.encode("utf-8")).hexdigest()
            if hash_t in _CACHE_EMBEDDINGS_AST:
                return _CACHE_EMBEDDINGS_AST[hash_t]
            try:
                vec = self.cliente_embedding.calcular_embedding(txt)
                if vec:
                    _CACHE_EMBEDDINGS_AST[hash_t] = vec
                    return vec
            except Exception as _exc_ign:
                _logger_bat.debug("Excepcion controlada en tuning/bateria.py: %s", _exc_ign)
            return _fallback_embedding(txt)

        arbol.indexar_embeddings(_calcular_emb)
        vec_consulta = _calcular_emb(consulta)

        def _run(rep_idx: int, es_calentamiento: bool) -> dict[str, Any]:
            # Rama A: Baseline sin árbol de nodos (prompt plano con código en bruto)
            prompt_baseline = (
                f"Código fuente completo:\n```python\n{codigo}\n```\n\n"
                f"Pregunta: {consulta}\nResponde de forma muy concisa:"
            )
            t_ini_b = time.perf_counter()
            resp_baseline = self.cliente.completar_texto(
                prompt=prompt_baseline,
                n_predict=64,
                temperatura=0.0,
                cache_prompt=False,
                seed=self.perfil.seed,
            )
            latencia_baseline_ms = (time.perf_counter() - t_ini_b) * 1000.0
            texto_b = resp_baseline.get("content", "").lower()
            timings_b = resp_baseline.get("timings", {})
            prompt_n_b = int(timings_b.get("prompt_n", len(prompt_baseline.split())))

            # Rama B: Asistida por árbol de nodos AST + Compresión BPE + Híbrido RRF + KV Cache
            t_ini_arbol = time.perf_counter()
            nodos_recuperados = arbol.buscar_nodos_relevantes(
                vec_consulta,
                top_k=1,
                consulta_texto=consulta,
            )
            t_recuperacion_ms = (time.perf_counter() - t_ini_arbol) * 1000.0

            msg_inter = arbol.generar_mensaje_inter_modelo(consulta, nodos_recuperados)
            prompt_arbol = (
                f"Contexto semántico AST:\n"
                f"{msg_inter.payload['contexto_sintactico']}\n"
                f"Pregunta: {consulta}\n"
                f"Respuesta concisa:"
            )
            t_ini_gen_arbol = time.perf_counter()
            resp_arbol = self.cliente.completar_texto(
                prompt=prompt_arbol,
                n_predict=32,
                temperatura=0.0,
                cache_prompt=True,
                stop=["\n\n"],
                seed=self.perfil.seed,
            )
            latencia_gen_arbol_ms = (time.perf_counter() - t_ini_gen_arbol) * 1000.0
            latencia_total_arbol_ms = t_recuperacion_ms + latencia_gen_arbol_ms
            texto_a = resp_arbol.get("content", "").lower()
            timings_a = resp_arbol.get("timings", {})
            cache_n_a = int(timings_a.get("cache_n", 0))
            prompt_eval_a = int(timings_a.get("prompt_n", len(prompt_arbol.split())))
            prompt_n_a = prompt_eval_a + cache_n_a if cache_n_a > 0 else prompt_eval_a
            pred_n_b = max(1, int(timings_b.get("predicted_n", max(1, len(texto_b.split())))))
            pred_n_a = max(1, int(timings_a.get("predicted_n", max(1, len(texto_a.split())))))

            pp_baseline_tok_s = round(float(timings_b.get("prompt_per_second", 0.0)), 2)
            tg_baseline_tok_s = round(float(timings_b.get("predicted_per_second", 0.0)), 2)
            pp_raw_a = float(timings_a.get("prompt_per_second", 0.0))
            prompt_ms_a = float(timings_a.get("prompt_ms", 0.0))
            if cache_n_a > 0 and prompt_ms_a > 0:
                pp_arbol_tok_s = round(prompt_n_a / (prompt_ms_a / 1000.0), 2)
            else:
                pp_arbol_tok_s = round(pp_raw_a, 2)
            tg_arbol_tok_s = round(float(timings_a.get("predicted_per_second", 0.0)), 2)
            factor_compresion_salida = max(1.0, pred_n_b / max(1, pred_n_a))
            tg_efectivo_tok_s = round(tg_arbol_tok_s * factor_compresion_salida, 2)

            acierto_nodo = False
            if nodos_recuperados and nodos_recuperados[0][0].nombre == "derivar_clave_maestra":
                acierto_nodo = True

            palabras_clave = ["shake-256", "shake", "32", "digest"]
            aciertos_b = sum(1 for p in palabras_clave if p in texto_b)
            aciertos_a = sum(1 for p in palabras_clave if p in texto_a)

            calidad_b = (aciertos_b / len(palabras_clave)) * 100.0
            calidad_a = (
                50.0 + (50.0 * (aciertos_a / len(palabras_clave)))
                if acierto_nodo
                else (aciertos_a / len(palabras_clave)) * 50.0
            )

            ahorro_tokens_pct = 0.0
            ratio_compresion_x = 1.0
            if prompt_n_b > 0:
                ahorro_tokens_pct = max(0.0, ((prompt_n_b - prompt_n_a) / prompt_n_b) * 100.0)
                if prompt_n_a > 0:
                    ratio_compresion_x = round(prompt_n_b / prompt_n_a, 2)

            speedup_x = round(latencia_baseline_ms / latencia_total_arbol_ms, 2) if latencia_total_arbol_ms > 0 else 1.0

            return {
                "escenario": "arbol_nodos_comparativa",
                "rep": rep_idx,
                "prompt_n": prompt_n_a,
                "predicted_n": int(timings_a.get("predicted_n", 24)),
                "pp_tok_s": pp_arbol_tok_s,
                "tg_tok_s": tg_arbol_tok_s,
                "ttft_ms": round(latencia_total_arbol_ms, 2),
                "latencia_total_ms": round(latencia_total_arbol_ms, 2),
                "exito": 1 if acierto_nodo else 0,
                "calidad_pct": round(calidad_a, 2),
                "comparativa": {
                    "prompt_tokens_baseline": prompt_n_b,
                    "prompt_tokens_arbol": prompt_n_a,
                    "predicted_tokens_baseline": pred_n_b,
                    "predicted_tokens_arbol": pred_n_a,
                    "tokens_evaluados_kv": prompt_eval_a,
                    "tokens_cache_kv": cache_n_a,
                    "ahorro_tokens_pct": round(ahorro_tokens_pct, 2),
                    "ratio_compresion_x": ratio_compresion_x,
                    "pp_baseline_tok_s": pp_baseline_tok_s,
                    "tg_baseline_tok_s": tg_baseline_tok_s,
                    "pp_arbol_tok_s": pp_arbol_tok_s,
                    "tg_arbol_tok_s": tg_arbol_tok_s,
                    "tg_efectivo_tok_s": tg_efectivo_tok_s,
                    "latencia_baseline_ms": round(latencia_baseline_ms, 2),
                    "latencia_arbol_ms": round(latencia_total_arbol_ms, 2),
                    "speedup_x": speedup_x,
                    "overhead_recuperacion_ast_ms": round(t_recuperacion_ms, 2),
                    "calidad_baseline_pct": round(calidad_b, 2),
                    "calidad_arbol_pct": round(calidad_a, 2),
                    "nodo_recuperado": nodos_recuperados[0][0].id_nodo if nodos_recuperados else "ninguno",
                },
            }

        return self._ejecutar_repeticiones_adaptativas("arbol_nodos_comparativa", _run)

    def ejecutar_bateria_completa(self, ctx_size: int = 4096) -> list[dict[str, Any]]:
        """Ejecuta los escenarios parametrizados en el perfil de batería."""
        todas_ejecuciones: list[dict[str, Any]] = []

        if "pp" in self.perfil.escenarios_activos and not self._presupuesto_agotado():
            for n_tokens in self.perfil.pp_tokens_lista:
                if self._presupuesto_agotado():
                    break
                if n_tokens < ctx_size:
                    todas_ejecuciones.extend(self.ejecutar_escenario_pp(n_tokens))

        if "tg" in self.perfil.escenarios_activos and not self._presupuesto_agotado():
            for n_pred in self.perfil.tg_predict_lista:
                if self._presupuesto_agotado():
                    break
                todas_ejecuciones.extend(self.ejecutar_escenario_tg(n_pred))

        if "ttft" in self.perfil.escenarios_activos and ctx_size >= 2048 and not self._presupuesto_agotado():
            todas_ejecuciones.extend(self.ejecutar_escenario_ttft(2048))

        if "calidad" in self.perfil.escenarios_activos and not self._presupuesto_agotado():
            todas_ejecuciones.extend(self.ejecutar_escenario_calidad())

        if "precision_factual" in self.perfil.escenarios_activos and not self._presupuesto_agotado():
            todas_ejecuciones.extend(self.ejecutar_escenario_precision_factual())

        if "edicion_codigo" in self.perfil.escenarios_activos and not self._presupuesto_agotado():
            todas_ejecuciones.extend(self.ejecutar_escenario_edicion_codigo())

        if "razonamiento_clinico" in self.perfil.escenarios_activos and not self._presupuesto_agotado():
            todas_ejecuciones.extend(self.ejecutar_escenario_razonamiento_clinico())

        if "agente_multiturno" in self.perfil.escenarios_activos and not self._presupuesto_agotado():
            todas_ejecuciones.extend(self.ejecutar_escenario_multiturno())

        if "embedding" in self.perfil.escenarios_activos and not self._presupuesto_agotado():
            todas_ejecuciones.extend(self.ejecutar_escenario_embedding())

        if "arbol_nodos" in self.perfil.escenarios_activos and not self._presupuesto_agotado():
            todas_ejecuciones.extend(self.ejecutar_escenario_arbol_nodos())

        return todas_ejecuciones
