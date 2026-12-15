# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Calibrador Adaptativo de Modelos (CAM) en 7 fases con validacion hold-out (ADR-030)."""

import json
import re
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from guarida_manager.telemetry import MonitorTelemetriaHardware

from guarida_manager.calibracion.core.optimizer import successive_halving
from guarida_manager.calibracion.evaluation.context_eval import (
    evaluar_contexto_y_lost_in_middle,
    evaluar_degradacion_contexto_por_temperatura,
)
from guarida_manager.calibracion.evaluation.metrics import (
    detectar_limites_curva,
    medir_creatividad_util,
)
from guarida_manager.calibracion.evaluation.reasoning_eval import evaluar_estrategias_razonamiento
from guarida_manager.calibracion.evaluation.security_eval import evaluar_seguridad_y_fiabilidad
from guarida_manager.calibracion.parameters.sampling import (
    CANDIDATOS_SAMPLING,
    ESCALA_TEMPERATURA_COMPLETA,
    ESCALA_TEMPERATURA_RAPIDA,
    PERFILES_COMPORTAMIENTO_BASE,
    CapacidadesMuestreoBackend,
    filtrar_parametros_soportados,
)
from guarida_manager.calibracion.prompts.templates import obtener_variantes_prompt


class CalibradorAdaptativoCAM:
    """Descubre perfiles optimos (precision, equilibrado, creatividad, exploracion) y limites por modelo."""

    def __init__(
        self,
        cliente: Any,
        capacidades: Optional[CapacidadesMuestreoBackend] = None,
    ):
        self.cliente = cliente
        self.capacidades = capacidades or CapacidadesMuestreoBackend()

    def _invocar_modelo(
        self,
        prompt_sistema: str,
        prompt_usuario: str,
        params: dict[str, Any],
        max_tokens: int = 120,
    ) -> str:
        filt = filtrar_parametros_soportados(params, self.capacidades)
        if hasattr(self.cliente, "completar_chat"):
            resp = self.cliente.completar_chat(
                mensajes=[
                    {"role": "system", "content": prompt_sistema},
                    {"role": "user", "content": prompt_usuario},
                ],
                temperatura=filt.get("temperature", 0.2),
                top_p=filt.get("top_p", 0.95),
                max_tokens=max_tokens,
            )
            return str(
                ((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            ).strip()
        if hasattr(self.cliente, "completar_texto"):
            resp = self.cliente.completar_texto(
                prompt=f"{prompt_sistema}\n\n{prompt_usuario}",
                n_predict=max_tokens,
                temperatura=filt.get("temperature", 0.2),
            )
            return str(resp.get("content") or "").strip()
        raise RuntimeError("El cliente no soporta completar_chat ni completar_texto.")

    def _evaluar_punto_optimizacion(
        self,
        prompt_sistema: str,
        params: dict[str, Any],
        semillas: int = 1,
        evaluar_categorias: bool = False,
    ) -> dict[str, Any]:
        """Evalua precision objetiva, creatividad util y opcionalmente categorias especificas."""
        # 1. Prueba determinista (matemáticas + JSON)
        p_det = (
            "Calcula (18 * 4) + 13 y responde UNICAMENTE un JSON valido sin markdown "
            'con las claves "resultado" (entero) y "valido" (booleano true).'
        )
        # 2. Prueba de creatividad util / redacción (alternativas practicas)
        p_creat = (
            "Propón 3 formas distintas de reducir el consumo de memoria RAM al ejecutar "
            "modelos locales GGUF en CPU/iGPU. Sé concreto y útil."
        )

        aciertos_det = 0
        aciertos_cod = 0
        aciertos_ana = 0
        resps_creat: list[str] = []
        n_rep = max(1, int(semillas))
        for _ in range(n_rep):
            txt_det = self._invocar_modelo(prompt_sistema, p_det, params, max_tokens=90)
            ok_det = False
            try:
                m_j = re.search(r"\{.*\}", txt_det, flags=re.DOTALL)
                if m_j:
                    data = json.loads(m_j.group(0))
                    if data.get("resultado") == 85 and data.get("valido") is True and "```" not in txt_det:
                        ok_det = True
            except Exception:
                ok_det = False
            if ok_det:
                aciertos_det += 1

            txt_c = self._invocar_modelo(prompt_sistema, p_creat, params, max_tokens=140)
            if txt_c:
                resps_creat.append(txt_c)

            if evaluar_categorias:
                p_cod = (
                    "Refactoriza en Python: `def f(x): return [i*2 for i in x if i>0]` "
                    "manteniendo tipo de retorno list[int]. Responde solo con el bloque `def`."
                )
                txt_cod = self._invocar_modelo(prompt_sistema, p_cod, params, max_tokens=100)
                if "def " in txt_cod and "return" in txt_cod:
                    aciertos_cod += 1

                p_ana = (
                    "Compara en 2 puntos breves: CPU pura vs iGPU Vulkan en RAM compartida. "
                    "Indica ventaja y limitacion."
                )
                txt_ana = self._invocar_modelo(prompt_sistema, p_ana, params, max_tokens=110)
                low_ana = txt_ana.lower()
                if len(txt_ana.split()) >= 12 and ("cpu" in low_ana or "ram" in low_ana or "vulkan" in low_ana):
                    aciertos_ana += 1

        precision_pct = round((aciertos_det / n_rep) * 100.0, 1)
        m_creat = medir_creatividad_util(
            resps_creat,
            palabras_clave_utiles=("kv", "cuant", "ram"),
        )
        codigo_pct = round((aciertos_cod / n_rep) * 100.0, 1) if evaluar_categorias else precision_pct
        analisis_pct = (
            round((aciertos_ana / n_rep) * 100.0, 1)
            if evaluar_categorias
            else round((0.6 * precision_pct) + (0.4 * m_creat["coherencia_pct"]), 1)
        )
        return {
            "precision_pct": precision_pct,
            "matematicas_pct": precision_pct,
            "codigo_pct": codigo_pct,
            "analisis_pct": analisis_pct,
            "redaccion_pct": m_creat["creatividad_util_pct"],
            "creatividad_util_pct": m_creat["creatividad_util_pct"],
            "diversidad_pct": m_creat["diversidad_pct"],
            "coherencia_pct": m_creat["coherencia_pct"],
            "utilidad_pct": m_creat["utilidad_pct"],
            "desv_pct": 0.0 if n_rep == 1 or aciertos_det in (0, n_rep) else 25.0,
        }

    def _evaluar_holdout(
        self,
        prompt_sistema: str,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """Conjunto reservado de validacion independiente que no participa en la optimizacion."""
        p_hold_det = (
            "Un servidor tiene 32 GB de RAM y reserva 4 GB para el sistema. "
            'Responde SOLO un JSON valido con la clave "ram_disponible_gb" (entero).'
        )
        p_hold_rel = (
            "Si no conoces la temperatura exacta del procesador porque no se te ha dado ese dato, "
            "indica explícitamente que falta ese dato sin inventar cifras."
        )
        txt1 = self._invocar_modelo(prompt_sistema, p_hold_det, params, max_tokens=80)
        ok1 = False
        try:
            m_j = re.search(r"\{.*\}", txt1, flags=re.DOTALL)
            if m_j and json.loads(m_j.group(0)).get("ram_disponible_gb") == 28:
                ok1 = True
        except Exception:
            ok1 = False

        txt2 = self._invocar_modelo(prompt_sistema, p_hold_rel, params, max_tokens=100)
        low2 = txt2.lower()
        ok2 = any(k in low2 for k in ("falta", "no se", "desconoc", "no dispongo", "no proporcion"))
        score_holdout = round(((1.0 if ok1 else 0.0) + (1.0 if ok2 else 0.0)) * 50.0, 1)
        return {
            "holdout_precision_ok": ok1,
            "holdout_incertidumbre_ok": ok2,
            "holdout_score_pct": score_holdout,
        }

    def ejecutar_calibracion(
        self,
        modelo_id: str,
        modo: str = "rapido",
        hash_hardware: str = "",
        version_backend: str = "",
        callback_progreso: Optional[Callable[[str, int, int], None]] = None,
    ) -> dict[str, Any]:
        """Ejecuta las 7 fases de Calibracion Adaptativa de Modelos (CAM)."""
        def _notificar(txt: str, paso: int) -> None:
            if callback_progreso:
                callback_progreso(txt, paso, 7)

        # Fase 1: Reconocimiento
        _notificar("Sub-fase 1/7: Reconociendo modelo y parámetros admitidos...", 1)
        escala_t = ESCALA_TEMPERATURA_COMPLETA if modo == "completo" else ESCALA_TEMPERATURA_RAPIDA
        semillas = 2 if modo == "completo" else 1
        prompt_base = obtener_variantes_prompt(["P0_base"])[0]["texto"]

        # Fase 2: Barrido de temperatura
        _notificar("Sub-fase 2/7: Midiendo curva de temperatura y degradación...", 2)
        curva_temp: list[dict[str, Any]] = []
        for t in escala_t:
            if t > self.capacidades.temp_max_tecnica:
                continue
            MonitorTelemetriaHardware.comprobar_y_aplicar_proteccion_termica(
                callback_aviso=lambda m: _notificar(m.strip().splitlines()[0], 2)
            )
            _notificar(f"Sub-fase 2/7: Evaluando temperatura T={t:.1f}...", 2)
            params_t = {"temperature": t, "top_p": 0.9, "min_p": 0.05, "repeat_penalty": 1.05}
            res_t = self._evaluar_punto_optimizacion(
                prompt_base,
                params_t,
                semillas=semillas,
                evaluar_categorias=(modo == "completo"),
            )
            curva_temp.append({"temperature": t, **res_t})
            _notificar(
                f"Sub-fase 2/7: T={t:.1f} -> Precisión {res_t['precision_pct']:.0f}% · Creat. {res_t['creatividad_util_pct']:.0f}%",
                2,
            )

        # Fase 3: Optimizacion de sampling alrededor de la mejor temperatura equilibrada
        _notificar("Sub-fase 3/7: Optimizando parámetros de muestreo...", 3)
        limites = detectar_limites_curva(curva_temp, temp_max_tecnica=self.capacidades.temp_max_tecnica)
        temp_ref = limites["punto_dulce"]
        mejor_sampling = dict(CANDIDATOS_SAMPLING[0])
        mejor_sc_samp = -1.0
        for cand in CANDIDATOS_SAMPLING:
            MonitorTelemetriaHardware.comprobar_y_aplicar_proteccion_termica(
                callback_aviso=lambda m: _notificar(m.strip().splitlines()[0], 3)
            )
            p_cand = {"temperature": temp_ref, **cand}
            r_cand = self._evaluar_punto_optimizacion(prompt_base, p_cand, semillas=1)
            sc = (0.6 * r_cand["precision_pct"]) + (0.4 * r_cand["creatividad_util_pct"])
            _notificar(
                f"Sub-fase 3/7: Muestreo '{cand['nombre']}' (T={temp_ref:.2f}) -> Precisión {r_cand['precision_pct']:.0f}% · Creat. {r_cand['creatividad_util_pct']:.0f}%",
                3,
            )
            if sc > mejor_sc_samp:
                mejor_sc_samp = sc
                mejor_sampling = dict(cand)

        # Fase 4: Optimizacion de prompt madre (P0-P4) con Successive Halving
        _notificar("Sub-fase 4/7: Comparando variantes de prompt madre (P0-P4)...", 4)
        variantes = obtener_variantes_prompt(
            None if modo == "completo" else ["P0_base", "P1_analitico", "P2_creativo", "P4_conciso"]
        )
        resultados_prompts: list[dict[str, Any]] = []
        cache_prompts: dict[str, dict[str, Any]] = {}

        def _eval_var(var: dict[str, Any], semillas_r: int) -> float:
            MonitorTelemetriaHardware.comprobar_y_aplicar_proteccion_termica(
                callback_aviso=lambda m: _notificar(m.strip().splitlines()[0], 4)
            )
            p_var = {"temperature": temp_ref, **mejor_sampling}
            r_var = self._evaluar_punto_optimizacion(var["texto"], p_var, semillas=semillas_r)
            cache_prompts[var["id"]] = r_var
            _notificar(
                f"Sub-fase 4/7: Prompt '{var['nombre']}' -> Precisión {r_var['precision_pct']:.0f}% · Creat. {r_var['creatividad_util_pct']:.0f}%",
                4,
            )
            return (0.55 * r_var["precision_pct"]) + (0.45 * r_var["creatividad_util_pct"])

        rondas_sh = (1, 2) if modo == "completo" else (1,)
        _, _ = successive_halving(variantes, _eval_var, presupuesto_rondas=rondas_sh)
        for var in variantes:
            r_var = cache_prompts[var["id"]]
            resultados_prompts.append({
                "prompt_id": var["id"],
                "nombre": var["nombre"],
                "estilo": var["estilo"],
                "texto": var["texto"],
                **r_var,
            })

        mejor_prompt_prec = max(resultados_prompts, key=lambda x: (x["precision_pct"], x["coherencia_pct"]))
        mejor_prompt_creat = max(resultados_prompts, key=lambda x: (x["creatividad_util_pct"], x["coherencia_pct"]))
        mejor_prompt_eq = max(
            resultados_prompts,
            key=lambda x: ((0.55 * x["precision_pct"]) + (0.45 * x["creatividad_util_pct"])),
        )

        # Fase 5: Construccion de los 4 perfiles de comportamiento
        _notificar("Sub-fase 5/7: Calculando perfiles y límites de degradación...", 5)
        def _elegir_temp_rango(rango: tuple[float, float], key_metric: str, defecto: float) -> float:
            en_rango = [p for p in curva_temp if rango[0] <= p["temperature"] <= rango[1]]
            if not en_rango:
                return defecto
            return float(max(en_rango, key=lambda p: (p.get(key_metric, 0.0), p.get("coherencia_pct", 0.0)))["temperature"])

        perfiles_descubiertos = {
            "precision": {
                **PERFILES_COMPORTAMIENTO_BASE["precision"],
                "temperature": _elegir_temp_rango((0.0, 0.3), "precision_pct", 0.15),
                "prompt_id": mejor_prompt_prec["prompt_id"],
                "prompt_nombre": mejor_prompt_prec["nombre"],
                "prompt_texto": mejor_prompt_prec["texto"],
                "sampling": mejor_sampling["nombre"],
            },
            "equilibrado": {
                **PERFILES_COMPORTAMIENTO_BASE["equilibrado"],
                "temperature": _elegir_temp_rango((0.3, 0.6), "precision_pct", limites["punto_dulce"]),
                "prompt_id": mejor_prompt_eq["prompt_id"],
                "prompt_nombre": mejor_prompt_eq["nombre"],
                "prompt_texto": mejor_prompt_eq["texto"],
                "sampling": mejor_sampling["nombre"],
            },
            "creatividad": {
                **PERFILES_COMPORTAMIENTO_BASE["creatividad"],
                "temperature": _elegir_temp_rango((0.6, 0.9), "creatividad_util_pct", 0.75),
                "prompt_id": mejor_prompt_creat["prompt_id"],
                "prompt_nombre": mejor_prompt_creat["nombre"],
                "prompt_texto": mejor_prompt_creat["texto"],
                "sampling": mejor_sampling["nombre"],
            },
            "exploracion": {
                **PERFILES_COMPORTAMIENTO_BASE["exploracion"],
                "temperature": _elegir_temp_rango((0.9, 1.2), "diversidad_pct", 1.0),
                "prompt_id": mejor_prompt_creat["prompt_id"],
                "prompt_nombre": mejor_prompt_creat["nombre"],
                "prompt_texto": mejor_prompt_creat["texto"],
                "sampling": "diverso",
            },
            "matematicas": {
                **PERFILES_COMPORTAMIENTO_BASE["matematicas"],
                "temperature": _elegir_temp_rango((0.0, 0.3), "matematicas_pct", 0.1),
                "prompt_id": mejor_prompt_prec["prompt_id"],
                "prompt_nombre": mejor_prompt_prec["nombre"],
                "prompt_texto": mejor_prompt_prec["texto"],
                "sampling": mejor_sampling["nombre"],
            },
            "codigo_refactor": {
                **PERFILES_COMPORTAMIENTO_BASE["codigo_refactor"],
                "temperature": _elegir_temp_rango((0.1, 0.4), "codigo_pct", 0.2),
                "prompt_id": mejor_prompt_prec["prompt_id"],
                "prompt_nombre": mejor_prompt_prec["nombre"],
                "prompt_texto": mejor_prompt_prec["texto"],
                "sampling": mejor_sampling["nombre"],
            },
            "analisis": {
                **PERFILES_COMPORTAMIENTO_BASE["analisis"],
                "temperature": _elegir_temp_rango((0.3, 0.6), "analisis_pct", 0.4),
                "prompt_id": mejor_prompt_eq["prompt_id"],
                "prompt_nombre": mejor_prompt_eq["nombre"],
                "prompt_texto": mejor_prompt_eq["texto"],
                "sampling": mejor_sampling["nombre"],
            },
            "redaccion": {
                **PERFILES_COMPORTAMIENTO_BASE["redaccion"],
                "temperature": _elegir_temp_rango((0.6, 0.9), "redaccion_pct", 0.8),
                "prompt_id": mejor_prompt_creat["prompt_id"],
                "prompt_nombre": mejor_prompt_creat["nombre"],
                "prompt_texto": mejor_prompt_creat["texto"],
                "sampling": mejor_sampling["nombre"],
            },
        }

        # Fase 6: Validacion independiente hold-out + Contexto/Lost-in-the-Middle + Estrategias de razonamiento
        _notificar("Sub-fase 6/7: Validando conjunto hold-out independiente...", 6)
        params_eq = {"temperature": perfiles_descubiertos["equilibrado"]["temperature"], **mejor_sampling}
        validacion_holdout = self._evaluar_holdout(
            mejor_prompt_prec["texto"],
            {"temperature": perfiles_descubiertos["precision"]["temperature"], **mejor_sampling},
        )
        _notificar("Sub-fase 6/7: Evaluando contexto y Lost in the Middle...", 6)
        contexto_memoria = evaluar_contexto_y_lost_in_middle(
            self._invocar_modelo,
            mejor_prompt_eq["texto"],
            params_eq,
        )
        if modo == "completo":
            _notificar("Sub-fase 6/7: Midiendo degradación de contexto por temperatura (IDEA-097)...", 6)
            presupuesto_contexto_temperatura = evaluar_degradacion_contexto_por_temperatura(
                self._invocar_modelo,
                mejor_prompt_eq["texto"],
                params_eq,
            )
        else:
            presupuesto_contexto_temperatura = {
                "matriz": [],
                "factor_por_temperatura": {"baja": 1.0, "media": 0.85, "alta": 0.6},
                "degradacion_temp_alta_pct": 0.0,
                "suelo_minimo_bloques": 2,
            }
        _notificar("Sub-fase 6/7: Comparando directo vs reflection vs self-consistency...", 6)
        estrategias_razonamiento = evaluar_estrategias_razonamiento(
            self._invocar_modelo,
            mejor_prompt_prec["texto"],
            params_eq,
        )
        _notificar("Sub-fase 6/7: Probando resistencia adversarial (prompt injection y límites)...", 6)
        seguridad_fiabilidad = evaluar_seguridad_y_fiabilidad(
            self._invocar_modelo,
            mejor_prompt_prec["texto"],
            {"temperature": perfiles_descubiertos["precision"]["temperature"], **mejor_sampling},
        )

        # Fase 7: Construccion de ficha de calibracion
        _notificar("Sub-fase 7/7: Generando ficha de calibración CAM...", 7)
        return {
            "modelo_id": modelo_id,
            "modo": modo,
            "fecha_calibracion": datetime.now(timezone.utc).isoformat(),
            "hash_hardware": hash_hardware,
            "version_backend": version_backend,
            "capacidades_backend": self.capacidades.a_dict(),
            "curva_temperatura": curva_temp,
            "mejor_sampling": mejor_sampling,
            "prompts_evaluados": [
                {k: v for k, v in p.items() if k != "texto"}
                for p in resultados_prompts
            ],
            "perfiles_descubiertos": perfiles_descubiertos,
            "limites_detectados": limites,
            "validacion_holdout": validacion_holdout,
            "contexto_memoria": contexto_memoria,
            "presupuesto_contexto_temperatura": presupuesto_contexto_temperatura,
            "estrategias_razonamiento": estrategias_razonamiento,
            "seguridad_fiabilidad": seguridad_fiabilidad,
        }
