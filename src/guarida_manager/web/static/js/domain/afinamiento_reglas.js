/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Capa de dominio pura para afinamiento: cero DOM, cero HTTP, 100% testeable en Node. */
(function (global) {
  "use strict";

  function esModeloEmbedding(modelo) {
    if (!modelo || typeof modelo !== "object") return false;
    const desg = modelo.afinamiento?.precision_desglose || {};
    return modelo.categoria === "embedding" || desg.tipo === "embedding";
  }

  function calcularVeredictoModelo(modelo) {
    const af = modelo?.afinamiento || {};
    const desg = af.precision_desglose || {};
    const scoreGen = af.score_general != null ? Number(af.score_general) : null;
    const tokS = af.tok_s_medido && Number(af.tok_s_medido) > 0 ? Number(af.tok_s_medido) : null;
    const isEmbedding = esModeloEmbedding(modelo);

    if (isEmbedding) {
      if (desg.tipo === "embedding" && scoreGen != null) {
        if (scoreGen >= 80) {
          return "★ Motor RAG sobresaliente: excelente equilibrio entre precisión semántica (Top-1/Recall@3), código AST y velocidad de indexación.";
        }
        if (scoreGen >= 60) {
          return "✓ Motor RAG sólido: válido para búsquedas en documentos y código. Compara su Idioma y Código AST frente al ganador.";
        }
        return "⚠ Rendimiento RAG moderado/bajo en las pruebas. Úsalo solo si priorizas mínimo consumo de RAM/disco.";
      }
      return "Ejecuta «Auto v2» para obtener las métricas reales v2_estricta de recuperación RAG (Hard Negatives, negación, idioma y código).";
    }

    if (scoreGen != null && tokS != null) {
      if (scoreGen < 50 && tokS >= 30) {
        return "⚡ Muy rápido pero con capacidad limitada: ideal para micro-tareas, clasificación o borradores rápidos; evita usarlo para código complejo o decisiones críticas.";
      }
      if (scoreGen >= 75 && tokS >= 10) {
        return "★ Muy equilibrado: combina buena fiabilidad y escritura fluida. Recomendable para chat diario, documentos y programación.";
      }
      if (scoreGen >= 65 && tokS < 10) {
        return "🧠 Alta calidad pero lento al escribir: úsalo cuando priorices respuestas precisas sobre la inmediatez.";
      }
      if (scoreGen >= 55) {
        return "✓ Apto para uso general moderado. Revisa las barras de Código, JSON Estricto y Seguridad antes de asignarle tareas críticas.";
      }
      return "⚠ Rendimiento global bajo en pruebas v2. Recomendable solo para pruebas o tareas muy sencillas.";
    }

    return "Ejecuta «Auto v2» para obtener HW, CAM v2 (3 regímenes) y las 26 especialidades v2_estricta.";
  }

  function detectarTipoNoLlama(modelo) {
    if (!modelo || typeof modelo !== "object") return null;
    const cat = String(modelo.categoria || "").trim().toLowerCase();
    if (cat === "audio" || cat === "tts" || cat === "asr") return "asr";
    if (cat === "image" || cat === "imagen" || cat === "difusion" || cat === "diffusion") return "difusion";
    if (cat === "ocr") return "ocr";
    const blob = [modelo.id, modelo.filename, modelo.nombre_legible, modelo.repo_hf]
      .map((x) => String(x || "").toLowerCase())
      .join(" ");
    if (/(\basr\b|parakeet|whisper|transcribe|\btts\b|kokoro)/.test(blob)) return "asr";
    if (/(realistic[-_]?vision|stable[-_]diffusion|\bsdxl\b|\bflux\b|hypervae)/.test(blob)) return "difusion";
    if (/(deepseek[-_]?ocr)/.test(blob)) return "ocr";
    return null;
  }

  function esModeloNoLlama(modelo) {
    return detectarTipoNoLlama(modelo) !== null;
  }

  function esModeloVL(modelo) {
    if (!modelo || typeof modelo !== "object") return false;
    const cat = String(modelo.categoria || "").trim().toLowerCase();
    if (cat === "vision" || cat === "vl" || cat === "vlm") return true;
    const blob = [modelo.id, modelo.filename, modelo.nombre_legible, modelo.repo_hf]
      .map((x) => String(x || "").toLowerCase())
      .join(" ");
    if (/(deepseek[-_]?ocr|realistic[-_]?vision)/.test(blob)) return false;
    return /([-_]vl\b|\bvl[-_]|vision|llava|moondream|mllama|pixtral|visionpsy)/.test(blob);
  }

  function motivoBloqueoNoLlama(tipo) {
    if (tipo === "asr") return "Modelo ASR / transcripción de audio: no compatible con Auto 4-en-1 de llama-server.";
    if (tipo === "difusion") return "Modelo de difusión / imagen (Stable Diffusion): requiere motor sd-server/sd-cli.";
    if (tipo === "ocr") return "Modelo OCR especializado: arquitectura no soportada por llama-server.";
    return "Modelo especializado no compatible con Auto 4-en-1 de llama-server.";
  }

  /**
   * Calcula el Top 3 por metrica incluyendo TODOS los modelos empatados en cada puesto.
   * Ej.: si 4 modelos tienen 100%, los 4 entran con puesto = 1.
   */
  function calcularTop3ConEmpates(items, { getValor, getVelocidad, menorEsMejor = false } = {}) {
    const validos = (Array.isArray(items) ? items : [])
      .map((item) => {
        const val = typeof getValor === "function" ? getValor(item) : null;
        const vel = typeof getVelocidad === "function" ? getVelocidad(item) : null;
        return {
          item,
          valor: val != null && Number.isFinite(Number(val)) ? Number(val) : null,
          velocidad: vel != null && Number.isFinite(Number(vel)) ? Number(vel) : null,
        };
      })
      .filter((x) => x.valor !== null);

    validos.sort((a, b) => {
      const cmp = menorEsMejor ? a.valor - b.valor : b.valor - a.valor;
      if (Math.abs(cmp) > 1e-9) return cmp;
      const va = a.velocidad ?? -1;
      const vb = b.velocidad ?? -1;
      if (Math.abs(vb - va) > 1e-9) return vb - va;
      return String(a.item?.id || "").localeCompare(String(b.item?.id || ""));
    });

    const salida = [];
    let puestoActual = 0;
    let valorAnterior = null;
    for (const entry of validos) {
      const esEmpate = valorAnterior !== null && Math.abs(entry.valor - valorAnterior) <= 1e-6;
      if (!esEmpate) {
        puestoActual += 1;
        if (puestoActual > 3) break;
        valorAnterior = entry.valor;
      }
      salida.push({ ...entry, puesto: puestoActual, empate: esEmpate });
    }
    return salida;
  }

  /**
   * Calcula el Top 10 por metrica desempatando por velocidad (t/s) descendente.
   */
  function calcularTop10DesempateVelocidad(items, { getValor, getVelocidad, menorEsMejor = false, limite = 10 } = {}) {
    const validos = (Array.isArray(items) ? items : [])
      .map((item) => {
        const val = typeof getValor === "function" ? getValor(item) : null;
        const vel = typeof getVelocidad === "function" ? getVelocidad(item) : null;
        return {
          item,
          valor: val != null && Number.isFinite(Number(val)) ? Number(val) : null,
          velocidad: vel != null && Number.isFinite(Number(vel)) ? Number(vel) : null,
        };
      })
      .filter((x) => x.valor !== null);

    validos.sort((a, b) => {
      const cmp = menorEsMejor ? a.valor - b.valor : b.valor - a.valor;
      if (Math.abs(cmp) > 1e-9) return cmp;
      const va = a.velocidad ?? -1;
      const vb = b.velocidad ?? -1;
      if (Math.abs(vb - va) > 1e-9) return vb - va;
      return String(a.item?.id || "").localeCompare(String(b.item?.id || ""));
    });

    return validos.slice(0, limite).map((entry, idx) => ({ ...entry, puesto: idx + 1 }));
  }

  /**
   * Calcula el Top 3 de los modelos mas rapidos (t/s) cuya nota este en [minNota, maxNota] (por defecto 80..100).
   */
  function calcularTop3RapidosCalificados(items, { getValor, getVelocidad, minNota = 80, maxNota = 100, limite = 3 } = {}) {
    const validos = (Array.isArray(items) ? items : [])
      .map((item) => {
        const val = typeof getValor === "function" ? getValor(item) : null;
        const vel = typeof getVelocidad === "function" ? getVelocidad(item) : null;
        return {
          item,
          valor: val != null && Number.isFinite(Number(val)) ? Number(val) : null,
          velocidad: vel != null && Number.isFinite(Number(vel)) ? Number(vel) : null,
        };
      })
      .filter((x) => x.valor !== null && x.valor >= minNota && x.valor <= maxNota && x.velocidad !== null && x.velocidad > 0);

    validos.sort((a, b) => {
      if (Math.abs(b.velocidad - a.velocidad) > 1e-9) return b.velocidad - a.velocidad;
      if (Math.abs(b.valor - a.valor) > 1e-9) return b.valor - a.valor;
      return String(a.item?.id || "").localeCompare(String(b.item?.id || ""));
    });

    return validos.slice(0, limite).map((entry, idx) => ({ ...entry, puesto: idx + 1 }));
  }

  global.GuarIdAAfinamientoReglas = {
    esModeloEmbedding,
    esModeloVL,
    calcularVeredictoModelo,
    detectarTipoNoLlama,
    esModeloNoLlama,
    motivoBloqueoNoLlama,
    calcularTop3ConEmpates,
    calcularTop10DesempateVelocidad,
    calcularTop3RapidosCalificados,
  };
})(window);
