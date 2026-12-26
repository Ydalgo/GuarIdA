/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de graficos SVG para la vista de analitica (Pareto, Barras, Evolucion y Radar). */

(function (global) {
  "use strict";

  function crear(ctx) {
    const { $, esc, PALETTE, selectConfigForExplain, state, wireTooltipTriggers } = ctx;

    function _bindChartPoints(cont) {
      wireTooltipTriggers(cont);
      cont.querySelectorAll("[data-cfg-id]").forEach((el) => {
        el.addEventListener("click", () => selectConfigForExplain(el.getAttribute("data-cfg-id")));
      });
    }

    function renderScatterChart(rows) {
      const cont = $("chart-pareto-svg");
      if (!cont) return;
      const ok = rows.filter((r) => r.estado === "ok");
      if (!ok.length) {
        cont.innerHTML = `<div class="chart-empty">No hay configuraciones estables para este filtro.</div>`;
        return;
      }

      const modes = {
        prec_tg: { xKey: "precision_pct", yKey: "tg_mediana", xLbl: "Precisión (%)", yLbl: "Escritura TG (tok/s)", paretoKey: "es_pareto_vel_prec" },
        mem_tg: { xKey: "mem_gb", yKey: "tg_mediana", xLbl: "Memoria Pico (GB)", yLbl: "Escritura TG (tok/s)", paretoKey: "es_pareto_vel_mem" },
        ttft_prec: { xKey: "ttft_ms", yKey: "precision_pct", xLbl: "Espera TTFT (ms)", yLbl: "Precisión (%)", paretoKey: "es_pareto_vel_prec" },
        pp_tg: { xKey: "pp_mediana", yKey: "tg_mediana", xLbl: "Lectura PP (tok/s)", yLbl: "Escritura TG (tok/s)", paretoKey: "es_pareto_vel_prec" },
      };
      const m = modes[state.scatterMode] || modes.prec_tg;

      const w = 520, h = 250, pl = 54, pr = 22, pt = 18, pb = 40;
      const cw = w - pl - pr, ch = h - pt - pb;
      const xs = ok.map((r) => Number(r[m.xKey] || 0));
      const ys = ok.map((r) => Number(r[m.yKey] || 0));
      const minX = Math.min(...xs) * 0.94;
      const maxX = Math.max(...xs, minX + 1) * 1.04;
      const minY = Math.min(...ys) * 0.85;
      const maxY = Math.max(...ys, minY + 1) * 1.08;

      const sx = (v) => pl + ((v - minX) / Math.max(0.001, maxX - minX)) * cw;
      const sy = (v) => pt + ch - ((v - minY) / Math.max(0.001, maxY - minY)) * ch;

      const modelosUnicos = [...new Set(ok.map((r) => r.modelo_nombre))];
      let svg = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}">`;
      for (let i = 0; i <= 4; i++) {
        const gy = pt + (ch * i) / 4;
        const valY = maxY - ((maxY - minY) * i) / 4;
        svg += `<line x1="${pl}" y1="${gy.toFixed(1)}" x2="${w - pr}" y2="${gy.toFixed(1)}" stroke="rgba(255,255,255,0.07)"/>`;
        svg += `<text x="${pl - 8}" y="${gy + 4}" text-anchor="end" fill="#68738c" font-size="10">${valY.toFixed(1)}</text>`;
      }
      svg += `<line x1="${pl}" y1="${pt + ch}" x2="${w - pr}" y2="${pt + ch}" stroke="rgba(255,255,255,0.2)"/>`;
      svg += `<line x1="${pl}" y1="${pt}" x2="${pl}" y2="${pt + ch}" stroke="rgba(255,255,255,0.2)"/>`;
      svg += `<text x="${pl + cw / 2}" y="${h - 8}" text-anchor="middle" fill="#9aa5be" font-size="11">${esc(m.xLbl)}</text>`;
      svg += `<text x="14" y="${pt + ch / 2}" text-anchor="middle" fill="#9aa5be" font-size="11" transform="rotate(-90 14 ${pt + ch / 2})">${esc(m.yLbl)}</text>`;

      ok.forEach((r) => {
        const cx = sx(Number(r[m.xKey] || 0));
        const cy = sy(Number(r[m.yKey] || 0));
        const color = PALETTE[modelosUnicos.indexOf(r.modelo_nombre) % PALETTE.length];
        const pareto = Boolean(r[m.paretoKey]);
        const sel = state.activeConfigId === r.config_id;
        const tip = `<strong>${esc(r.modelo_nombre)}</strong><br/>${esc(r.etapa)} · KV ${esc(r.args.kv_etiqueta)}<br/>Precisión: <b>${r.precision_pct.toFixed(1)}%</b> · TG: <b>${r.tg_mediana.toFixed(1)} t/s</b><br/>PP: ${r.pp_mediana.toFixed(1)} t/s · Mem: ${r.mem_gb.toFixed(2)} GB · Score: <b>${r.score.toFixed(2)}</b>`;
        svg += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${sel ? 8 : (pareto ? 7 : 5.5)}" fill="${color}" fill-opacity="0.88" stroke="${pareto ? "#fbbf24" : "#090b10"}" stroke-width="${pareto ? 2.2 : 1.2}" data-cfg-id="${esc(r.config_id)}" data-tip="${esc(tip)}" style="cursor:pointer"/>`;
      });
      svg += `</svg>`;
      cont.innerHTML = svg;
      _bindChartPoints(cont);
    }

    function renderBarsChart(rows) {
      const cont = $("chart-bars-svg");
      if (!cont) return;
      const ok = rows.filter((r) => r.estado === "ok").slice(0, 8);
      if (!ok.length) {
        cont.innerHTML = `<div class="chart-empty">No hay configuraciones estables para comparar.</div>`;
        return;
      }

      const metric = state.barMetric;
      const maxVal = Math.max(...ok.map((r) => Number(r[metric] || 0)), 1);
      const w = 520, rowH = 29, h = 24 + ok.length * rowH;
      const lx = 158, bwMax = 285;
      let svg = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}">`;
      ok.forEach((r, idx) => {
        const y = 12 + idx * rowH;
        const val = Number(r[metric] || 0);
        const bw = Math.max(4, (val / maxVal) * bwMax);
        const color = r.es_ganadora_sesion ? "#10b981" : PALETTE[idx % PALETTE.length];
        const lbl = `${r.modelo_nombre.slice(0, 12)} · ${r.etapa.replace("etapa_", "E")}`;
        const tip = `<strong>${esc(r.modelo_nombre)}</strong> (${esc(r.etapa)})<br/>Score: <b>${r.score.toFixed(2)}</b> · Precisión: <b>${r.precision_pct.toFixed(1)}%</b><br/>TG: ${r.tg_mediana.toFixed(1)} · PP: ${r.pp_mediana.toFixed(1)} · TTFT: ${r.ttft_ms.toFixed(0)} ms`;
        svg += `
          <g data-cfg-id="${esc(r.config_id)}" data-tip="${esc(tip)}" style="cursor:pointer">
            <text x="${lx - 8}" y="${y + 15}" text-anchor="end" fill="#eef2ff" font-size="10.5">${esc(lbl)}</text>
            <rect x="${lx}" y="${y + 3}" width="${bw.toFixed(1)}" height="16" rx="4" fill="${color}" fill-opacity="0.9"/>
            <text x="${(lx + bw + 6).toFixed(1)}" y="${y + 15}" fill="#cbd5e1" font-size="10.5" font-weight="600">${val.toFixed(metric === "ttft_ms" ? 0 : 1)}</text>
          </g>
        `;
      });
      svg += `</svg>`;
      cont.innerHTML = svg;
      _bindChartPoints(cont);
    }

    function renderEvolutionChart(rows) {
      const cont = $("chart-evolution-svg");
      if (!cont) return;
      const ok = rows.filter((r) => r.estado === "ok");
      if (!ok.length) {
        cont.innerHTML = `<div class="chart-empty">Sin datos de evolución disponibles.</div>`;
        return;
      }

      const stagesOrder = ["etapa_0_baseline", "etapa_0_universal", "etapa_1_ngl", "etapa_2_threads", "etapa_3_batch", "etapa_3_poll", "etapa_4_kv_fa", "etapa_5_spec", "etapa_5_cache_ram", "etapa_5_reasoning", "etapa_6_ctx"];
      const ordered = [...ok].sort((a, b) => {
        const ia = stagesOrder.indexOf(a.etapa);
        const ib = stagesOrder.indexOf(b.etapa);
        return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
      }).slice(0, 12);

      const metric = state.lineMetric;
      const vals = ordered.map((r) => Number(r[metric] || 0));
      const maxV = Math.max(...vals, 1) * 1.1;
      const minV = Math.min(...vals, 0) * 0.9;

      const w = 520, h = 230, pl = 48, pr = 22, pt = 20, pb = 42;
      const cw = w - pl - pr, ch = h - pt - pb;
      const pts = ordered.map((r, i) => {
        const x = pl + (ordered.length === 1 ? cw / 2 : (i / (ordered.length - 1)) * cw);
        const y = pt + ch - ((Number(r[metric] || 0) - minV) / Math.max(0.001, maxV - minV)) * ch;
        return { x, y, r };
      });

      let svg = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}">`;
      svg += `<line x1="${pl}" y1="${pt + ch}" x2="${w - pr}" y2="${pt + ch}" stroke="rgba(255,255,255,0.2)"/>`;
      svg += `<line x1="${pl}" y1="${pt}" x2="${pl}" y2="${pt + ch}" stroke="rgba(255,255,255,0.2)"/>`;
      if (pts.length >= 2) {
        const dPath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
        svg += `<path d="${dPath}" fill="none" stroke="#38bdf8" stroke-width="2.4"/>`;
      }
      pts.forEach((p, idx) => {
        const lbl = p.r.etapa.replace("etapa_", "E").slice(0, 8);
        const tip = `<strong>${esc(p.r.etapa)}</strong><br/>${esc(metric)}: <b>${Number(p.r[metric] || 0).toFixed(2)}</b><br/>Precisión: ${p.r.precision_pct.toFixed(1)}% · TG: ${p.r.tg_mediana.toFixed(1)} t/s`;
        svg += `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="5" fill="${p.r.es_ganadora_sesion ? "#10b981" : "#38bdf8"}" stroke="#090b10" stroke-width="1.5" data-cfg-id="${esc(p.r.config_id)}" data-tip="${esc(tip)}" style="cursor:pointer"/>`;
        if (ordered.length <= 8 || idx % 2 === 0) {
          svg += `<text x="${p.x.toFixed(1)}" y="${pt + ch + 16}" text-anchor="middle" fill="#9aa5be" font-size="9.5">${esc(lbl)}</text>`;
        }
      });
      svg += `</svg>`;
      cont.innerHTML = svg;
      _bindChartPoints(cont);
    }

    function renderRadarChart(rows) {
      const cont = $("chart-radar-svg");
      const deltasWrap = $("radar-deltas-wrap");
      const badge = $("radar-count-badge");
      if (!cont || !deltasWrap) return;

      const ok = rows.filter((r) => r.estado === "ok");
      let chosen = ok.filter((r) => state.selectedIds.includes(r.config_id));
      if (chosen.length < 2 && ok.length >= 2) {
        chosen = [ok[0], ok[ok.length - 1]];
        state.selectedIds = chosen.map((c) => c.config_id);
      }
      if (badge) badge.textContent = `${chosen.length} selec.`;

      if (chosen.length < 2) {
        cont.innerHTML = `<div class="chart-empty">Se necesitan al menos 2 configuraciones estables para el radar comparativo.</div>`;
        deltasWrap.innerHTML = "";
        return;
      }

      const maxTg = Math.max(...chosen.map((c) => c.tg_mediana), 1);
      const maxPp = Math.max(...chosen.map((c) => c.pp_mediana), 1);
      const maxCtx = Math.max(...chosen.map((c) => c.args.ctx_size || 2048), 2048);
      const minTtft = Math.min(...chosen.map((c) => c.ttft_ms || 3000).filter((v) => v > 0), 3000);
      const minMem = Math.min(...chosen.map((c) => c.mem_gb || 2).filter((v) => v > 0), 2);

      const axes = [
        { name: "Precisión", norm: (c) => c.precision_pct / 100 },
        { name: "TG (Escritura)", norm: (c) => c.tg_mediana / maxTg },
        { name: "PP (Lectura)", norm: (c) => c.pp_mediana / maxPp },
        { name: "Rapidez TTFT", norm: (c) => (c.ttft_ms > 0 ? Math.min(1, minTtft / c.ttft_ms) : 0.4) },
        { name: "Ahorro Mem", norm: (c) => (c.mem_gb > 0 ? Math.min(1, minMem / c.mem_gb) : 0.5) },
        { name: "Contexto", norm: (c) => (c.args.ctx_size || 2048) / maxCtx },
      ];

      const w = 440, h = 230, cx = 155, cy = 115, rMax = 82;
      let svg = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}">`;
      [0.33, 0.66, 1.0].forEach((lvl) => {
        const ring = axes.map((_, i) => {
          const ang = -Math.PI / 2 + (2 * Math.PI * i) / axes.length;
          return `${(cx + rMax * lvl * Math.cos(ang)).toFixed(1)},${(cy + rMax * lvl * Math.sin(ang)).toFixed(1)}`;
        }).join(" ");
        svg += `<polygon points="${ring}" fill="none" stroke="rgba(255,255,255,0.1)"/>`;
      });

      axes.forEach((ax, i) => {
        const ang = -Math.PI / 2 + (2 * Math.PI * i) / axes.length;
        const x2 = cx + rMax * Math.cos(ang);
        const y2 = cy + rMax * Math.sin(ang);
        const lx = cx + (rMax + 20) * Math.cos(ang);
        const ly = cy + (rMax + 16) * Math.sin(ang);
        svg += `<line x1="${cx}" y1="${cy}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="rgba(255,255,255,0.14)"/>`;
        svg += `<text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="middle" fill="#9aa5be" font-size="10">${esc(ax.name)}</text>`;
      });

      chosen.slice(0, 4).forEach((c, idx) => {
        const color = PALETTE[idx % PALETTE.length];
        const poly = axes.map((ax, i) => {
          const ang = -Math.PI / 2 + (2 * Math.PI * i) / axes.length;
          const val = Math.max(0.08, Math.min(1.0, ax.norm(c)));
          return `${(cx + rMax * val * Math.cos(ang)).toFixed(1)},${(cy + rMax * val * Math.sin(ang)).toFixed(1)}`;
        }).join(" ");
        svg += `<polygon points="${poly}" fill="${color}" fill-opacity="0.18" stroke="${color}" stroke-width="2"/>`;
        svg += `<rect x="288" y="${26 + idx * 24}" width="10" height="10" rx="2" fill="${color}"/>`;
        svg += `<text x="304" y="${35 + idx * 24}" fill="#eef2ff" font-size="10">${esc(c.modelo_nombre.slice(0, 14))} (${esc(c.etapa.replace("etapa_", "E"))})</text>`;
      });
      svg += `</svg>`;
      cont.innerHTML = svg;

      const base = chosen[0];
      const cmp = chosen[1];
      const deltaPct = (a, b) => (a > 0 ? `${(((b - a) / a) * 100 >= 0 ? "+" : "")}${(((b - a) / a) * 100).toFixed(1)}%` : "--");
      deltasWrap.innerHTML = `
        <div class="delta-strip">
          <span><strong>${esc(base.etapa)}</strong> vs <strong>${esc(cmp.etapa)}</strong>:</span>
          <span>Precisión: <b>${(cmp.precision_pct - base.precision_pct >= 0 ? "+" : "")}${(cmp.precision_pct - base.precision_pct).toFixed(1)} pts</b></span>
          <span>TG: <b>${deltaPct(base.tg_mediana, cmp.tg_mediana)}</b></span>
          <span>PP: <b>${deltaPct(base.pp_mediana, cmp.pp_mediana)}</b></span>
          <span>TTFT: <b>${deltaPct(base.ttft_ms, cmp.ttft_ms)}</b></span>
        </div>
      `;
    }

    return {
      renderScatterChart,
      renderBarsChart,
      renderEvolutionChart,
      renderRadarChart,
    };
  }

  global.GuarIdAAnalyticsCharts = { crear };
})(window);
