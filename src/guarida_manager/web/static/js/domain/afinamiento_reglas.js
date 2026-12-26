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
      return "Ejecuta «Auto (2 en 1)» para obtener el barrido hardware óptimo y todas las métricas reales de recuperación RAG.";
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
        return "✓ Apto para uso general moderado. Revisa las barras de Código AST, JSON y Seguridad antes de asignarle tareas críticas.";
      }
      return "⚠ Rendimiento global bajo en pruebas. Recomendable solo para pruebas o tareas muy sencillas.";
    }

    return "Ejecuta «Auto (4 en 1)» para obtener todas las métricas reales de calidad, velocidad, CAM y 16 Especialidades.";
  }

  global.GuarIdAAfinamientoReglas = { esModeloEmbedding, calcularVeredictoModelo };
})(window);
