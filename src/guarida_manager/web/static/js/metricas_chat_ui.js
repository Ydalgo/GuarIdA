/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Renderizado de la barra de metricas por mensaje en el chat */

(function (global) {
  "use strict";

  function crear(ctx) {
    const { classifyGenerativeSpeed, esc, fmtInt } = ctx;

  function renderMetricsBar(metricas) {
    if (!metricas) return "";

    const prec = metricas.precision || {};
    let precPill = "";
    if (prec.modelo_pct != null) {
      const pVal = Number(prec.modelo_pct);
      const pCls = pVal >= 90 ? "prec-high" : pVal >= 70 ? "prec-mid" : "prec-low";
      const desg = prec.desglose || {};
      const desgParts = [];
      if (desg.json_pct != null) desgParts.push(`JSON: ${desg.json_pct}%`);
      if (desg.codigo_pct != null) desgParts.push(`Código: ${desg.codigo_pct}%`);
      if (desg.factual_pct != null) desgParts.push(`Datos: ${desg.factual_pct}%`);
      const desgTxt = desgParts.length ? ` (${desgParts.join(" · ")})` : "";
      const scoreTxt = prec.score_general != null ? ` · Score General: ${Number(prec.score_general).toFixed(1)}/100` : "";
      const warnIcon = prec.ajuste_fino_modificado ? ` <span class="badge badge-amber" title="${esc(prec.aviso_precision || "Ajuste fino modificado")}">!</span>` : "";
      precPill = `<span class="metric-item metric-pill ${pCls}" title="Precisión verificada en Fase 4${esc(desgTxt)}${esc(scoreTxt)}.">Precisión: <strong>${pVal.toFixed(1)}%</strong>${warnIcon}</span>`;
    } else {
      const mIdPrec = prec.modelo_id || metricas.modelo_id || "";
      precPill = `<button type="button" class="metric-item metric-pill metric-pill-action btn-calibrate-precision" data-model="${esc(mIdPrec)}" title="Ejecuta 3 pruebas rápidas (JSON, código Python y datos) para medir la precisión real de este modelo.">Precisión: <strong>Sin calibrar</strong> <span class="metric-cta">Medir ahora</span></button>`;
    }

    const row1 = [precPill];
    if ((prec.fuentes_citadas || 0) > 0) {
      const relTxt = prec.top_relevancia_rag != null ? ` (máx. relevancia ${Number(prec.top_relevancia_rag).toFixed(2)})` : "";
      row1.push(
        `<span class="metric-item metric-pill metric-pill-info" title="Fragmentos de tus documentos verificados y citados en esta respuesta${esc(relTxt)}.">Fuentes citadas: <strong>${fmtInt(prec.fuentes_citadas)}</strong></span>`
      );
    }

    const velEsc = Number(metricas.velocidad_generacion_tok_s ?? 0);
    const palPorSeg = Math.max(0, velEsc * 0.75);
    const velTier = classifyGenerativeSpeed(velEsc);
    const velTierBadge = velTier
      ? ` <span class="speed-tier-badge speed-tier-badge-sm ${velTier.cls}" title="${esc(velTier.desc)} (Umbrales iniciales propuestos para generación de texto, no estándares universales de la industria.)">${esc(velTier.label)}</span>`
      : "";
    row1.push(
      `<span class="metric-item" title="Velocidad a la que la IA escribe la respuesta (~0,75 palabras por token).">Escritura: <strong>${velEsc.toFixed(1)} tok/s</strong> <span class="metric-sub">(~${palPorSeg.toFixed(1)} pal/s)</span>${velTierBadge}</span>`
    );

    if (metricas.velocidad_prompt_tok_s != null && Number(metricas.velocidad_prompt_tok_s) > 0) {
      row1.push(
        `<span class="metric-item" title="Velocidad a la que la IA leyó tu pregunta y el contexto antes de responder.">Lectura: <strong>${Number(metricas.velocidad_prompt_tok_s).toFixed(0)} tok/s</strong></span>`
      );
    }

    const ttftHtml =
      metricas.ttft_s != null
        ? ` <span class="metric-sub">(1ª palabra: ${Number(metricas.ttft_s).toFixed(2)}s)</span>`
        : "";
    row1.push(
      `<span class="metric-item" title="Tiempo total hasta completar la respuesta.">Tiempo: <strong>${Number(metricas.tiempo_total_s ?? 0).toFixed(2)}s</strong>${ttftHtml}</span>`
    );

    if (metricas.rag) {
      row1.push(
        `<span class="metric-item" title="Tiempo que tardó GuarIdA en localizar fragmentos relevantes en tus archivos.">Búsqueda docs: <strong>${Number(metricas.rag.tiempo_busqueda_ms ?? 0).toFixed(1)} ms</strong></span>`
      );
    }

    const ctx = metricas.contexto || {};
    const enviado = Number(ctx.enviado_tokens ?? metricas.tokens_enviados_realmente ?? 0);
    const salida = Number(ctx.salida_tokens ?? metricas.tokens_generados ?? 0);
    const ahorrado = Number(ctx.ahorrado_tokens ?? 0);
    const ahorroPct = Number(ctx.ahorro_pct ?? 0);
    const ventanaReal = Number(ctx.ventana_real_modelo_tokens ?? 4096);
    const ocupado = Number(ctx.ocupado_tokens ?? (enviado + salida));
    const libre = Number(ctx.libre_tokens ?? Math.max(0, ventanaReal - ocupado));
    const usoPct = Number(ctx.uso_pct ?? Math.min(100, (ocupado / Math.max(1, ventanaReal)) * 100));

    const enviadoTip = `Tokens enviados al modelo en este turno (pregunta: ${fmtInt(ctx.mensaje_tokens ?? metricas.tokens_mensaje ?? 0)} + docs: ${fmtInt(ctx.rag_tokens ?? 0)} + historial/sistema) y tokens escritos.`;
    const ahorroTip = `Sin optimización habrías procesado ${fmtInt(ctx.sin_ahorro_tokens ?? enviado)} tokens. AST/docs: ${fmtInt(ctx.ahorrado_ast_tokens ?? 0)} tok · Dedup: ${fmtInt(ctx.ahorrado_dedup_kv_tokens ?? 0)} tok · Caché KV: ${fmtInt(ctx.reutilizado_kv_tokens ?? 0)} tok.`;
    const nativoTxt = ctx.ctx_nativo_modelo_tokens
      ? `. Límite máximo nativo del modelo: ${fmtInt(ctx.ctx_nativo_modelo_tokens)} tokens`
      : "";
    const realTip = `Memoria real activa del modelo: ${fmtInt(ventanaReal)} tokens (ocupados: ${fmtInt(ocupado)}, libres: ${fmtInt(libre)})${nativoTxt}.`;

    let ahorroPill = "";
    if (ahorrado > 0) {
      const origenAhorro =
        (ctx.ahorrado_ast_tokens || 0) > 0 && (ctx.reutilizado_kv_tokens || 0) > 0
          ? "AST + caché KV"
          : (ctx.ahorrado_ast_tokens || 0) > 0 || (ctx.ahorrado_dedup_kv_tokens || 0) > 0
            ? "recorte AST"
            : "caché KV";
      ahorroPill = `<span class="metric-item metric-pill metric-pill-save" title="${esc(ahorroTip)}">Ahorrado: <strong>${fmtInt(ahorrado)} tok (-${ahorroPct.toFixed(1)}%)</strong> <span class="metric-sub">(${origenAhorro})</span></span>`;
    } else if (!metricas.rag) {
      ahorroPill = `<span class="metric-item metric-pill metric-pill-muted" title="En el 1er turno sin proyecto no hay caché previa ni archivos que recortar.">Ahorrado: <strong>0 tok</strong> <span class="metric-sub">(1er turno sin proyecto)</span></span>`;
    } else {
      ahorroPill = `<span class="metric-item metric-pill metric-pill-muted" title="${esc(ahorroTip)}">Ahorrado: <strong>0 tok (0%)</strong></span>`;
    }

    const barCls = usoPct >= 90 ? "ctx-high" : usoPct >= 70 ? "ctx-warn" : "ctx-ok";
    const ctxRealItem = `
      <span class="metric-item metric-ctx-real" title="${esc(realTip)}">
        Contexto real del modelo: <strong>${fmtInt(ocupado)} / ${fmtInt(ventanaReal)} tok</strong>
        <span class="metric-sub">(${usoPct.toFixed(1)}% usado)</span>
        <span class="ctx-usage-track" aria-hidden="true">
          <span class="ctx-usage-fill ${barCls}" style="width:${Math.min(100, Math.max(0, usoPct)).toFixed(1)}%"></span>
        </span>
      </span>
    `;

    return `
      <div class="msg-metrics-bar">
        <div class="msg-metrics-row">${row1.join("")}</div>
        <div class="msg-metrics-row msg-metrics-row-ctx">
          <span class="metric-item" title="${esc(enviadoTip)}">Contexto enviado: <strong>${fmtInt(enviado)} tok</strong> <span class="metric-sub">(+ ${fmtInt(salida)} respuesta)</span></span>
          ${ahorroPill}
          ${ctxRealItem}
        </div>
      </div>
    `;
  }

    return { renderMetricsBar };
  }

  global.GuarIdAMetricasChatUI = { crear };
})(window);
