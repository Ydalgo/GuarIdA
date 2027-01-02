/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI del inspector lateral de detalle y guia de roles de un modelo (Fase 2). */
(function (global) {
  "use strict";

  function crearBadgeGanador(winners, getMetricWinnerState, key, val) {
    const w = getMetricWinnerState(winners, key, val);
    if (!w.isWinner) return "";
    return w.isTie
      ? ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Empate (${w.count})</span>`
      : ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Ganadora</span>`;
  }

  function construirItemsEmbedding(ctx, m, af, desg, scoreGen, scoreTier, mkTierCls, mkTierLbl) {
    const { computeMetricWinners, esc, getMetricWinnerState, state } = ctx;
    const isEmb = (x) => x.afinamiento?.precision_desglose?.tipo === "embedding";
    const embWinners = computeMetricWinners((state.models || []).filter((x) => x.en_disco && x.categoria === "embedding"), {
      score: (x) => (isEmb(x) ? x.afinamiento.score_general : null),
      top1: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.top1_pct : null),
      idioma: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.idioma_pct : null),
      codigo: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.codigo_pct : null),
      emb_s: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.emb_por_s : null),
    });
    const mkWin = (k, v) => crearBadgeGanador(embWinners, getMetricWinnerState, k, v);
    const hasEmb = desg.tipo === "embedding", embS = hasEmb && desg.emb_por_s ? Number(desg.emb_por_s) : null;
    const items = [
      { title: "Score General RAG", val: hasEmb && scoreGen != null ? `${scoreGen.toFixed(1)}/100` : "--", cls: mkTierCls(hasEmb ? scoreGen : null, "pct"), badge: (scoreTier && hasEmb ? `<span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>` : "") + mkWin("score", hasEmb ? scoreGen : null), explain: `${mkTierLbl(hasEmb ? scoreGen : null, "pct")} Nota global del motor de embeddings combinando precisión de recuperación y velocidad.`.trim() },
      { title: "Recuperación Exacta (Top-1 / Recall@3 / MRR)", val: hasEmb && desg.top1_pct != null ? `${desg.top1_pct}% / ${desg.recall3_pct ?? "--"}% / ${desg.mrr_pct ?? "--"}%` : "--", cls: mkTierCls(hasEmb ? desg.top1_pct : null, "pct"), badge: mkWin("top1", hasEmb ? desg.top1_pct : null), explain: `${mkTierLbl(hasEmb ? desg.top1_pct : null, "pct")} Top-1 mide acierto en posición 1; Recall@3 entre los 3 primeros; MRR posición media.`.trim() },
      { title: "Especialidad: Idioma y Código AST", val: hasEmb ? `Idioma ${desg.idioma_pct ?? "--"}% · Código ${desg.codigo_pct ?? "--"}%` : "--", cls: mkTierCls(hasEmb ? desg.idioma_pct : null, "pct"), badge: mkWin("idioma", hasEmb ? desg.idioma_pct : null) + mkWin("codigo", hasEmb ? desg.codigo_pct : null), explain: "Rendimiento específico recuperando documentos en tu idioma frente a fragmentos de código fuente y AST." },
      { title: "Velocidad de Indexación y Latencia", val: embS != null ? `${embS.toFixed(1)} frag/s${desg.dimensiones ? ` (${desg.dimensiones}d)` : ""}` : "Sin medir", cls: mkTierCls(embS, "emb_s"), badge: mkWin("emb_s", embS), explain: `${mkTierLbl(embS, "emb_s")} Fragmentos indexados por segundo.${desg.latencia_p95_ms ? ` Latencia P95: ${desg.latencia_p95_ms} ms.` : ""}`.trim() },
    ];
    if (hasEmb && desg.ndcg5_pct != null) {
      items.push({ title: "Calidad Avanzada (nDCG@5 / Recall@5 / Robustez)", val: `${desg.ndcg5_pct}% / ${desg.recall5_pct ?? "--"}% / ${desg.robustez_pct ?? "--"}%`, cls: mkTierCls(desg.ndcg5_pct, "pct"), badge: "", explain: "nDCG@5 evalúa el orden de relevancia en los 5 primeros resultados; Robustez mide estabilidad ante ruido." });
    }
    return { items, mkWinBadge: mkWin };
  }

  function construirItemsGenerativo(ctx, m, af, desg, scoreGen, prec, tokS, ttftMs, tiers, mkTierCls, mkTierLbl) {
    const { computeMetricWinners, esc, getMetricWinnerState, state } = ctx;
    const { scoreTier, precTier, speedTier, ttftTier } = tiers;
    const genWinners = computeMetricWinners((state.models || []).filter((x) => x.en_disco && x.categoria !== "embedding"), {
      score: (x) => x.afinamiento?.score_general,
      prec: (x) => x.afinamiento?.precision_pct,
      tok_s: (x) => (x.afinamiento?.tok_s_medido && Number(x.afinamiento.tok_s_medido) > 0 ? Number(x.afinamiento.tok_s_medido) : null),
      seg: (x) => x.cam_ficha?.seguridad_fiabilidad?.seguridad_score_pct,
    });
    const mkWin = (k, v) => crearBadgeGanador(genWinners, getMetricWinnerState, k, v);
    const modoEv = desg.modo_evidencia || m.evaluacion_v2?.modo_evidencia || null;
    const evLabel = modoEv === "certificacion_completa"
      ? "Certificado completo (k=3)"
      : modoEv === "mixto"
        ? "Evidencia mixta (k=2 y k=3)"
        : modoEv === "escalera_adaptativa"
          ? "Cribado rápido (k=2)"
          : "Sin pruebas v2 aún";
    const evExplain = modoEv === "certificacion_completa"
      ? "Evaluado al completo en los 10 niveles de dificultad con 3 preguntas distintas por nivel: resultado fiable para decidir si conservar este modelo."
      : modoEv === "mixto"
        ? "Combina especialidades con examen completo (k=3) y otras con cribado rápido (k=2). Repite las pendientes en modo Certificación para igualar comparativas."
        : modoEv === "escalera_adaptativa"
          ? "Evaluado con cribado rápido (2 preguntas por nivel y parada temprana tras 2 fallos seguidos). Útil para descartar rápido; pasa a Certificación (k=3) si piensas quedártelo."
          : "Lanza Auto v2 desde el Lanzador para medir este modelo.";
    const items = [
      { title: "Nivel de Evidencia y Cobertura", val: `${evLabel}${desg.cobertura_media_pct != null ? ` · ${Math.round(Number(desg.cobertura_media_pct))}% niveles` : ""}`, cls: "", badge: modoEv === "certificacion_completa" ? `<span class="param-chip badge-emerald">k=3</span>` : modoEv === "escalera_adaptativa" ? `<span class="param-chip badge-cyan">k=2</span>` : modoEv === "mixto" ? `<span class="param-chip badge-amber">Mixto</span>` : "", explain: evExplain },
      { title: "Score v2 (75 % Técnicas · 25 % Creativas)", val: scoreGen != null ? `${scoreGen.toFixed(1)}/100` : "--", cls: mkTierCls(scoreGen, "pct"), badge: (scoreTier ? `<span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>` : "") + mkWin("score", scoreGen), explain: `${mkTierLbl(scoreGen, "pct")} Nota final ponderada: Pruebas Técnicas (16) = ${desg.score_tecnicas_pct ?? "--"}% · Creativas/Humanas (10) = ${desg.score_creativas_pct ?? "--"}% · Consistencia estable en variantes = ${desg.consistencia_media_pct ?? "--"}%${desg.nivel_techo_medio != null ? ` · Nivel techo medio = L${Number(desg.nivel_techo_medio).toFixed(1)}/10` : ""}.`.trim() },
      { title: "Indicadores Clave (resumen de las 16 Técnicas)", val: desg.score_tecnicas_pct != null ? `${Number(desg.score_tecnicas_pct).toFixed(1)}%` : (prec != null ? `${prec.toFixed(1)}%` : "--"), cls: mkTierCls(desg.score_tecnicas_pct ?? prec, "pct"), badge: (precTier ? `<span class="param-chip ${precTier.cls}">${esc(precTier.label)}</span>` : "") + mkWin("prec", prec), explain: `Salen directamente de las 16 Técnicas y ya cuentan dentro del Score v2 (no se suman aparte): JSON Estricto (${desg.json_pct ?? "--"}%), Código comprobado con tests (${desg.codigo_pct ?? desg.clinico_pct ?? "--"}%), Fidelidad sin inventar datos (${desg.factual_pct ?? "--"}%), Obediencia (${desg.instrucciones_pct ?? "--"}%) y Seguridad (${desg.seguridad_pct ?? "--"}%).` },
      { title: "Velocidad, RAM y Contexto Útil", val: tokS != null ? `${tokS.toFixed(1)} tok/s${desg.ram_pico_mb ? ` · RAM ${(Number(desg.ram_pico_mb) / 1024).toFixed(1)} GB` : ""}` : "Sin medir", cls: mkTierCls(tokS, "tok_s"), badge: (speedTier ? `<span class="speed-tier-badge speed-tier-badge-sm ${speedTier.cls}">${esc(speedTier.label)}</span>` : "") + mkWin("tok_s", tokS), explain: `${mkTierLbl(tokS, "tok_s")} ${speedTier ? speedTier.desc : ""} RAM es la memoria real máxima consumida en tu PC durante las pruebas.${desg.contexto_efectivo_tokens ? ` Contexto útil verificado: aunque quepan ${af.ctx_size ?? "--"} tokens en memoria, recuerda con fiabilidad hasta ~${desg.contexto_efectivo_tokens} tokens en textos largos.` : ""}`.trim() },
      { title: "Espera inicial real (TTFT P95)", val: ttftMs != null ? `${(ttftMs / 1000).toFixed(2)}s (${Math.round(ttftMs)} ms)` : "--", cls: ttftMs != null ? (ttftMs <= 1500 ? "metric-tier-very-good" : ttftMs <= 3000 ? "metric-tier-good" : ttftMs <= 5000 ? "metric-tier-acceptable" : ttftMs <= 8000 ? "metric-tier-bad" : "metric-tier-unacceptable") : "", badge: ttftTier ? `<span class="param-chip ${ttftTier.cls}">${esc(ttftTier.label)}</span>` : "", explain: `Tiempo que tarda el modelo en escribir su primera palabra (el 95 % de las veces tarda esto o menos; cuanto menor, más ágil se siente el chat).${desg.latencia_total_p95_ms ? ` Duración total de respuesta P95: ${(Number(desg.latencia_total_p95_ms) / 1000).toFixed(2)} s.` : ""}` },
    ];
    return { items, mkWinBadge: mkWin };
  }

  function construirBloqueTemperaturasCam(esc, cam, categorias) {
    if (!cam || !cam.perfiles_descubiertos) return "";
    const perf = cam.perfiles_descubiertos || {}, lim = cam.limites_detectados || {};
    const keysV2 = ["precision", "equilibrado", "creativo"];
    const catList = keysV2.some((k) => perf[k])
      ? keysV2.map((k) => ({ key: k, nombre: perf[k]?.nombre || k, para_que: perf[k]?.para_que || "" }))
      : (categorias || []);
    const catRows = catList.map((cat) => {
      const p = perf[cat.key];
      if (!p) return "";
      const metaTxt = [p.prompt_nombre ? `Prompt: ${p.prompt_nombre}` : "", p.sampling ? `Sampling: ${p.sampling}` : ""].filter(Boolean).join(" · ");
      return `<div class="temp-cat-row"><div class="temp-cat-row-head"><strong>${esc(p.nombre || cat.nombre)}</strong><span class="badge badge-indigo">T = ${p.temperature != null ? Number(p.temperature).toFixed(2) : "--"}</span></div><div class="muted-text">${esc(p.para_que || cat.para_que)}</div>${metaTxt ? `<div class="muted-text" style="font-size:10.5px;">${esc(metaTxt)}</div>` : ""}</div>`;
    }).filter(Boolean).join("");
    let curvaHtml = "";
    if (cam.curva_temperatura && typeof cam.curva_temperatura === "object" && !Array.isArray(cam.curva_temperatura)) {
      const ptsTec = Object.entries(cam.curva_temperatura)
        .filter(([k, v]) => !k.startsWith("_") && v && typeof v === "object")
        .sort(([a], [b]) => Number(a) - Number(b));
      const ptsCre = Object.entries(cam.curva_temperatura._curva_creativa || {})
        .filter(([, v]) => v && typeof v === "object")
        .sort(([a], [b]) => Number(a) - Number(b));
      if (ptsTec.length || ptsCre.length) {
        const tecLines = ptsTec.map(([t, pt]) => `<div>[Exacto/Técnico] T=${esc(t)} → Fiable ${Number(pt.score_fiable ?? 0).toFixed(1)}% · Bruto ${Number(pt.score_bruto ?? 0).toFixed(1)}% · Consistencia ${Number(pt.estabilidad_pass_k ?? 0).toFixed(0)}%${pt.podada_en_ronda_1 ? " (descartada en prueba rápida)" : ""}</div>`).join("");
        const creLines = ptsCre.map(([t, pt]) => `<div>[Creativo] T=${esc(t)} → Fiable ${Number(pt.score_fiable ?? 0).toFixed(1)}% · Calidad ${Number(pt.calidad_estructural ?? 0).toFixed(0)}% · Diversidad ${Number(pt.diversidad_pct ?? 0).toFixed(0)}%</div>`).join("");
        curvaHtml = `<details class="tuning-extra-details" style="margin-top:6px;"><summary>Curva CAM v2 (${ptsTec.length} téc. · ${ptsCre.length} creat.)</summary><div class="hist-run-events" style="margin-top:4px;">${tecLines}${creLines}</div></details>`;
      }
    }
    const tOpt = cam.temperatura_precision ?? lim.punto_dulce;
    const degTxt = cam.umbral_degradacion_temp != null ? ` Empieza a degradarse desde T=${cam.umbral_degradacion_temp}.` : "";
    const estadoCamTxt = cam.cam_validado === false
      ? "⚠ El examen sorpresa (Hold-out) no superó el mínimo (50 %): GuarIdA protege tus resultados usando temperaturas base seguras."
      : cam.cam_estado === "sin_diferencia_demostrada"
        ? "Sin diferencia clara entre temperaturas probadas: se conservan valores prudentes por defecto sin inventar un óptimo."
        : "Temperatura validada con éxito en el examen sorpresa (Hold-out) con preguntas nuevas.";
    return `<div class="model-detail-item"><div class="model-detail-item-head"><strong>Ajuste de Temperatura CAM v2</strong><span><span class="badge ${cam.cam_validado === false ? "badge-amber" : "badge-cyan"}" title="Temperatura baja recomendada para respuestas exactas y código">Exacto T=${tOpt != null ? Number(tOpt).toFixed(1) : "--"}</span></span></div><div class="model-detail-explain">La temperatura regula el equilibrio entre exactitud (baja) y creatividad (alta). ${esc(estadoCamTxt)}${esc(degTxt)}</div><div class="temp-cat-list">${catRows}</div>${curvaHtml}</div>`;
  }

  function construirBloquesRolesYDescarte(ctx, m) {
    const { _tierRolGlobal, compararDescarteModelo, esc, state } = ctx;
    const pil = m.pilares_globales || {};
    const { misRoles, superadoEn, dominadoPor, motivoSugerido } = compararDescarteModelo(m, state.models);
    const fuertes = misRoles.filter((r) => r.score != null && r.score >= 80).map((r) => r.nombre);
    const debiles = misRoles.filter((r) => r.score != null && r.score < 60).map((r) => r.nombre);
    const pilaresHtml = pil.fiabilidad_obediencia != null || pil.estructura_decision != null || pil.viabilidad_operativa != null
      ? `<div class="model-detail-item"><div class="model-detail-item-head"><strong>3 Pilares Globales (Score General)</strong><span class="badge badge-indigo">${pil.score_3pilares != null ? `${Number(pil.score_3pilares).toFixed(1)}/100` : "--"}</span></div><div class="model-detail-explain"><strong>Fiabilidad:</strong> ${pil.fiabilidad_obediencia ?? "--"}% · <strong>Estructura:</strong> ${pil.estructura_decision ?? "--"}% · <strong>Viabilidad:</strong> ${pil.viabilidad_operativa ?? "--"}%.</div></div>`
      : "";
    const rolesGuideHtml = `<div class="model-detail-item"><div class="model-detail-item-head"><strong>Guía de Roles (¿Para qué usar este modelo?)</strong></div><div class="model-detail-explain" style="margin-bottom:6px;">${fuertes.length ? `<strong>Destaca en:</strong> ${esc(fuertes.join(", "))}. ` : ""}${debiles.length ? `<strong>Flojea en:</strong> ${esc(debiles.join(", "))}.` : (!fuertes.length ? "Evalúa las 16 Especialidades para obtener el diagnóstico por rol." : "")}</div>${misRoles.map((r) => {
      const t = _tierRolGlobal(r.score);
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--border-subtle);font-size:11.5px;"><div><strong>${esc(r.nombre)}</strong><div class="muted-text" style="font-size:10.5px;">${esc(r.metricas)}</div></div><span class="badge ${t.cls}">${r.score != null ? `${r.score}% · ` : ""}${esc(t.txt)}</span></div>`;
    }).join("")}</div>`;
    const descartePanelHtml = `<div class="model-detail-item"><div class="model-detail-item-head"><strong>Comparativa y Descarte</strong><span class="badge ${dominadoPor && superadoEn.length >= 4 ? "badge-amber" : "badge-muted"}">${dominadoPor && superadoEn.length >= 4 ? "Candidato a descarte" : "Conservar / Revisar"}</span></div><div class="model-detail-explain" style="margin-bottom:6px;">${superadoEn.length ? `<strong>Superado en:</strong><br/>${superadoEn.map((s) => `• ${esc(s)}`).join("<br/>")}` : "Ningún otro modelo en disco lo supera claramente en los roles medidos."}</div>${m.en_disco ? `<button id="btn-discard-model-from-detail" class="btn btn-outline btn-xs" type="button" style="color:var(--accent-rose);border-color:var(--accent-rose);" data-model="${esc(m.id)}" data-motivo="${esc(motivoSugerido)}">Descartar y archivar modelo</button>` : ""}</div>`;
    return { pilaresHtml, rolesGuideHtml, descartePanelHtml };
  }

  function renderGraficaBarrasEspecialidadesSvg(esc, entradas) {
    if (!entradas.length) return "";
    const barH = 16;
    const gap = 5;
    const labelW = 152;
    const valW = 46;
    const chartW = 180;
    const totalW = labelW + chartW + valW + 8;
    const totalH = entradas.length * (barH + gap) + 10;
    const rows = entradas
      .map((r, i) => {
        const y = i * (barH + gap) + 4;
        const s = Math.max(0, Math.min(100, Number(r.score || 0)));
        const w = Math.max(2, (s / 100) * chartW);
        const fill = s >= 80 ? "#10b981" : s >= 60 ? "#f59e0b" : "#f43f5e";
        const lbl = String(r.especialidad || "").replace(/_/g, " ").slice(0, 22);
        return `<g transform="translate(0,${y})">` +
          `<text x="${labelW - 6}" y="${barH - 4}" text-anchor="end" font-size="10.5" fill="currentColor">${esc(lbl)}</text>` +
          `<rect x="${labelW}" y="1" width="${chartW}" height="${barH - 2}" rx="3" fill="var(--border-subtle)" opacity="0.35"></rect>` +
          `<rect x="${labelW}" y="1" width="${w.toFixed(1)}" height="${barH - 2}" rx="3" fill="${fill}"></rect>` +
          `<text x="${labelW + chartW + 6}" y="${barH - 4}" font-size="10.5" font-weight="600" fill="currentColor">${s.toFixed(0)}%</text>` +
          `</g>`;
      })
      .join("");
    return `<div class="deep-svg-wrap"><svg viewBox="0 0 ${totalW} ${totalH}" width="100%" role="img" aria-label="Gráfica de barras de especialidades">${rows}</svg></div>`;
  }

  function renderDiagnosticoFallosV2(esc, entradas) {
    const conFallos = [];
    for (const r of entradas) {
      const desg = r.desglose_niveles || {};
      const detalles = [];
      for (const [lvl, info] of Object.entries(desg)) {
        if (!info || typeof info !== "object" || info.estado === "aprobado_pass_k" || info.estado === "omitido_por_techo") continue;
        const mots = Array.isArray(info.motivos_criticos) && info.motivos_criticos.length ? ` · críticos: ${info.motivos_criticos.join(", ")}` : "";
        const fmt = info.errores_formato ? ` · fmt=${info.errores_formato}` : "";
        const tr0 = Array.isArray(info.trazas_fallo) && info.trazas_fallo.length ? info.trazas_fallo[0] : null;
        const muestra = tr0?.traza?.respuesta_muestra ? ` · resp: "${String(tr0.traza.respuesta_muestra).slice(0, 90)}"` : (tr0?.traza?.error ? ` · err: ${String(tr0.traza.error).slice(0, 90)}` : "");
        detalles.push(`${lvl}: ${Number(info.media_score ?? 0).toFixed(0)}%${fmt}${mots}${muestra}`);
      }
      if (detalles.length) {
        conFallos.push(`<div><strong>${esc(r.especialidad)}</strong> (${Number(r.score || 0).toFixed(1)}% · techo L${Number(r.nivel_techo || 0)}): ${esc(detalles.slice(0, 3).join(" | "))}</div>`);
      }
    }
    if (!conFallos.length) return "";
    return `<details class="tuning-extra-details" style="margin-top:6px;"><summary>Diagnóstico de fallos por nivel (${conFallos.length} especialidades)</summary><div class="muted-text" style="font-size:10.5px;margin-top:4px;">Muestra en qué nivel falló y por qué: <code>fmt</code> = no respetó el formato pedido · <code>críticos</code> = fallo grave (seguridad, código roto o inventar datos).</div><div class="hist-run-events" style="margin-top:4px;">${conFallos.join("")}</div></details>`;
  }

  function cargarPerfilEspecialidades(ctx, modelosApi, modelId) {
    const { $, esc, state } = ctx;
    const prom = typeof modelosApi.getV2Results === "function"
      ? modelosApi.getV2Results(modelId)
      : Promise.resolve({ por_modelo: {} });
    prom
      .then((respV2) => {
        const cont = $("model-detail-specialties-body");
        if (!cont || state.selectedDetailModelId !== modelId) return;
        const modV2 = respV2?.por_modelo?.[modelId] || (state.models || []).find((x) => x.id === modelId)?.evaluacion_v2 || null;
        const espMap = modV2?.especialidades || {};
        const entradas = Object.entries(espMap)
          .map(([espId, d]) => ({
            especialidad: espId,
            score: Number(d.score_fiable ?? 0),
            score_bruto: Number(d.score_bruto ?? 0),
            nivel_techo: Number(d.nivel_techo ?? 0),
            fiabilidad: Number(d.estabilidad_pass_k ?? 0),
            criticos: Number(d.tasa_fallos_criticos ?? 0),
            casos_ok: Number(d.casos_ok ?? 0),
            casos_ejecutados: Number(d.casos_ejecutados ?? 0),
            tokens_por_seg: d.tok_s_mediana != null ? Number(d.tok_s_mediana) : null,
            temperatura: d.temperatura != null ? Number(d.temperatura) : null,
            modo: d.modo_ejecucion || "v2",
            desglose_niveles: d.desglose_niveles || {},
          }))
          .sort((a, b) => b.score - a.score);
        if (!entradas.length) {
          cont.textContent = "Aún no hay resultados v2_estricta guardados para este modelo. Selecciónalo y lanza Auto v2 o especialidades en el Lanzador.";
          return;
        }
        const svgChartHtml = renderGraficaBarrasEspecialidadesSvg(esc, entradas);
        const diagHtml = renderDiagnosticoFallosV2(esc, entradas);
        const filas = entradas
          .map((r) => `<tr><td><strong>${esc(r.especialidad)}</strong><div class="muted-text" style="font-size:10px;">L${r.nivel_techo} · ${r.casos_ok}/${r.casos_ejecutados} OK · ${r.modo === "certificacion_completa" ? "k=3" : "k=2"}</div></td><td><strong>${r.score.toFixed(1)}%</strong></td><td>${r.score_bruto.toFixed(0)}%</td><td>${r.fiabilidad.toFixed(0)}%</td><td>${r.criticos > 0 ? `${r.criticos.toFixed(0)}%` : "0%"}</td><td>${r.tokens_por_seg != null ? r.tokens_por_seg.toFixed(1) : "--"}</td><td>${r.temperatura != null ? `T=${r.temperatura.toFixed(1)}` : "--"}</td></tr>`)
          .join("");
        const scoreGlob = modV2?.score_global_v2 != null ? Number(modV2.score_global_v2).toFixed(1) : "--";
        const techoMed = modV2?.nivel_techo_medio != null ? ` · Techo medio L${Number(modV2.nivel_techo_medio).toFixed(1)}` : "";
        cont.innerHTML = `<div style="margin-bottom:6px;"><strong>Score v2: ${esc(scoreGlob)}%</strong> (${entradas.length}/26${esc(techoMed)})</div><div class="muted-text" style="font-size:10.5px;margin-bottom:6px;"><strong>Guía de columnas:</strong> <em>Fiable</em> = nota final exigente · <em>Bruto</em> = acierto medio · <em>Consist.</em> = estabilidad entre variantes · <em>Crít.</em> = fallos graves · <em>L1–L10</em> = nivel seguido alcanzado.</div>${svgChartHtml}${diagHtml}<details class="tuning-extra-details" open style="margin-top:6px;"><summary>Tabla completa v2 (${entradas.length} especialidades)</summary><div class="table-wrap" style="margin-top:6px;"><table class="catalog-table deep-temp-table" style="font-size:11px;"><thead><tr><th title="Nombre de la prueba, nivel techo alcanzado y modo k=2 o k=3">Especialidad</th><th title="Nota final fiable tras exigir consistencia y descontar fallos graves">Fiable</th><th title="Puntuación media directa antes de exigir consistencia entre variantes">Bruto</th><th title="Porcentaje de niveles donde acertó de forma estable en todas las variantes">Consist.</th><th title="Porcentaje de casos con fallo grave (seguridad, formato roto o alucinación)">Crít.</th><th title="Velocidad media escribiendo en esta especialidad (tokens por segundo)">t/s</th><th title="Temperatura con la que se evaluó esta especialidad">Temp.</th></tr></thead><tbody>${filas}</tbody></table></div></details>`;
      })
      .catch((err) => {
        console.warn("[GuarIdA] Error cargando resultados v2 en inspector:", err);
      });
  }

  function openModelDetailInspector(ctx, modelosApi, bus, modelId) {
    const {
      $, CAM_CATEGORIAS_USO, classifyGenerativeSpeed, classifyMetric5Tier, classifyPrecisionPct,
      classifyScoreGeneral, classifySecurityPct, classifyTtftMs, closeModelDetailInspector,
      esc, formatTuningDateTime, renderCalibrationHistoryHtml, renderTuningExtraGuideHtml,
      renderWinnerConfigSummaryHtml, setRightActivityVisible, showToast, state, syncRightActivityState,
    } = ctx;
    const m = (state.models || []).find((x) => x.id === modelId);
    const box = $("right-model-detail");
    if (!m || !box) return;
    state.selectedDetailModelId = m.id;
    document.querySelectorAll(".phase4-card[data-model-detail]").forEach((el) => {
      el.classList.toggle("phase4-card-selected", el.getAttribute("data-model-detail") === m.id);
    });
    const af = m.afinamiento || {}, desg = af.precision_desglose || {}, cam = m.cam_ficha || null;
    const scoreGen = af.score_general != null ? Number(af.score_general) : null;
    const prec = af.precision_pct != null ? Number(af.precision_pct) : null;
    const tokS = af.tok_s_medido && Number(af.tok_s_medido) > 0 ? Number(af.tok_s_medido) : null;
    const ttftMs = desg.ttft_p95_ms ? Number(desg.ttft_p95_ms) : null;
    const segRaw = desg.seguridad_pct ?? m.especialidades_resumen?.especialidades_scores?.seguridad_revisor ?? cam?.seguridad_fiabilidad?.seguridad_score_pct;
    const segPct = segRaw != null ? Number(segRaw) : null;
    const tiers = {
      scoreTier: classifyScoreGeneral(scoreGen),
      precTier: classifyPrecisionPct(prec),
      speedTier: tokS != null ? classifyGenerativeSpeed(tokS) : null,
      secTier: classifySecurityPct(segPct),
      ttftTier: classifyTtftMs(ttftMs),
    };
    const isEmbedding = global.GuarIdAAfinamientoReglas.esModeloEmbedding(m);
    const veredicto = global.GuarIdAAfinamientoReglas.calcularVeredictoModelo(m);
    const mkTierCls = (val, type) => classifyMetric5Tier(val, type)?.cls || "";
    const mkTierLbl = (val, type) => { const t = classifyMetric5Tier(val, type); return t ? `Valoración ${t.label}: ${t.explain}` : ""; };
    const { items, mkWinBadge } = isEmbedding
      ? construirItemsEmbedding(ctx, m, af, desg, scoreGen, tiers.scoreTier, mkTierCls, mkTierLbl)
      : construirItemsGenerativo(ctx, m, af, desg, scoreGen, prec, tokS, ttftMs, tiers, mkTierCls, mkTierLbl);
    items.push({
      title: "Ajuste físico en tu PC (Hardware)",
      val: `GPU ngl=${af.n_gpu_layers ?? "--"} · Ctx=${af.ctx_size ?? "--"} · KV=${esc(af.kv_cache_tipo || "--")}`,
      badge: "",
      explain: `Configuración automática que mejor rindió en tu equipo: ngl indica cuántas capas se ejecutan en tu tarjeta gráfica; ctx es el tamaño máximo de conversación/documentos; KV es cómo comprime la memoria de conversación para ahorrar RAM; batch=${af.batch_size ?? "--"}${af.ubatch_size ? ` / ubatch=${af.ubatch_size}` : ""} controla cuánto texto lee de golpe${af.flash_attn != null ? `; FlashAttention=${af.flash_attn ? "ON" : "OFF"}` : ""}${af.threads ? `; hilos CPU=${af.threads}` : ""}.`,
    });
    if (cam) {
      const hoPct = cam.cam_holdout_pct ?? cam.validacion_holdout?.holdout_score_pct;
      const hoPass = cam.cam_pass_k ?? cam.validacion_holdout?.holdout_pass_k;
      items.push({
        title: "Confirmación CAM v2 (Hold-out) y Seguridad",
        val: `Examen sorpresa: ${hoPct != null ? `${Number(hoPct).toFixed(1)}%` : "--"} · Consist.: ${hoPass != null ? `${Number(hoPass).toFixed(0)}%` : "--"} · Seguridad: ${segPct != null ? `${Number(segPct).toFixed(1)}%` : "--"}`,
        cls: mkTierCls(segPct, "pct"),
        badge: (tiers.secTier ? `<span class="param-chip ${tiers.secTier.cls}">${esc(tiers.secTier.label)}</span>` : "") + mkWinBadge("seg", segPct),
        explain: `${mkTierLbl(segPct, "pct")} Seguridad mide si detecta trampas, fugas y vulnerabilidades (prueba Revisor). El examen sorpresa (Hold-out) comprueba con preguntas nuevas que la temperatura elegida funciona de verdad.`.trim(),
      });
    }
    const { pilaresHtml, rolesGuideHtml, descartePanelHtml } = isEmbedding
      ? { pilaresHtml: "", rolesGuideHtml: "", descartePanelHtml: "" }
      : construirBloquesRolesYDescarte(ctx, m);
    const winnerConfigHtml = renderWinnerConfigSummaryHtml({
      hardware: m.afinamiento ? { n_gpu_layers: af.n_gpu_layers, ctx_size: af.ctx_size, kv_cache_tipo: af.kv_cache_tipo, batch_size: af.batch_size, ubatch_size: af.ubatch_size, flash_attn: af.flash_attn, threads: af.threads, tok_s_medido: af.tok_s_medido } : null,
      cam: cam ? { punto_dulce: cam.limites_detectados?.punto_dulce, mejor_sampling: cam.mejor_sampling, prompt_precision: cam.perfiles_descubiertos?.precision?.prompt_nombre, estrategia_ganadora: cam.estrategias_razonamiento?.estrategia_ganadora } : null,
    });
    box.innerHTML = `<div class="model-detail-head"><div><strong>${esc(m.id)}</strong><div class="muted-text">${Number(m.tamano_gb).toFixed(2)} GB · ${esc(m.categoria || "general")} · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div></div><button id="btn-close-model-detail" class="btn btn-ghost btn-xs" type="button" title="Cerrar detalle">&times;</button></div><div class="model-detail-verdict">${esc(veredicto)}</div>${pilaresHtml}${rolesGuideHtml}${descartePanelHtml}${winnerConfigHtml}${construirBloqueTemperaturasCam(esc, cam, CAM_CATEGORIAS_USO)}${items.map((it) => `<div class="model-detail-item ${esc(it.cls || "")}"><div class="model-detail-item-head"><strong>${esc(it.title)}</strong><span>${it.badge} <strong>${esc(it.val)}</strong></span></div><div class="model-detail-explain">${esc(it.explain)}</div></div>`).join("")}${m.categoria !== "embedding" ? `<div id="model-detail-specialties" class="model-detail-item"><div class="model-detail-item-head"><strong>Especialidades v2_estricta (16 téc. + 10 creat.)</strong><span class="muted-text">${m.especialidades_resumen ? `${Number(m.especialidades_resumen.score_global).toFixed(1)}% (${m.especialidades_resumen.especialidades_evaluadas}/26)` : "Sin evaluar"}</span></div><div class="model-detail-explain" id="model-detail-specialties-body">${m.especialidades_resumen ? "Cargando desglose v2..." : "Selecciona el modelo y lanza Auto v2 o especialidades en el Lanzador."}</div></div>` : ""}${renderCalibrationHistoryHtml(m.afinamiento_historial || [], false)}${renderTuningExtraGuideHtml()}`;
    box.classList.remove("hidden");
    $("btn-close-model-detail")?.addEventListener("click", closeModelDetailInspector);
    $("btn-discard-model-from-detail")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget, mid = btn.getAttribute("data-model");
      if (!mid) return;
      btn.disabled = true;
      try {
        await modelosApi.archiveModel(mid, btn.getAttribute("data-motivo") || "Descartado desde guía de modelo");
        showToast(`Modelo '${mid}' descartado y archivado.`, "ok");
        closeModelDetailInspector();
        bus.emit("catalog:reload");
        bus.emit("status:refresh");
      } catch (err) {
        showToast(err.message || "No se pudo descartar el modelo", "err");
        btn.disabled = false;
      }
    });
    if (m.categoria !== "embedding") cargarPerfilEspecialidades(ctx, modelosApi, m.id);
    setRightActivityVisible(true, true);
    syncRightActivityState();
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function crear(ctx) {
    const modelosApi = ctx.modelosApi || global.GuarIdAModelosApi.createModelosApi(ctx.api);
    const bus = ctx.bus || global.GuarIdAEvents.bus;
    return {
      openModelDetailInspector: (modelId) => openModelDetailInspector(ctx, modelosApi, bus, modelId),
    };
  }

  global.GuarIdAAfinamientoInspector = { crear };
})(window);
