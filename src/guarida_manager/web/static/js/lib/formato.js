/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Utilidades puras de formato y escape HTML compartidas por la interfaz web. */
(function (global) {
  "use strict";

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatTuningDateTime(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return String(isoStr).slice(0, 16).replace("T", " ");
    return d.toLocaleString("es-ES", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      hourCycle: "h23",
    });
  }

  function fmtTtft(ms) {
    if (ms == null || !Number.isFinite(Number(ms)) || Number(ms) <= 0) return "";
    const v = Number(ms);
    return v >= 1000 ? `${(v / 1000).toFixed(1)} s` : `${Math.round(v)} ms`;
  }

  function fmtMetricaVelTemp(score, tokS, temp, dec = 0) {
    if (score == null || !Number.isFinite(Number(score))) return "--";
    const partes = [`${dec === 0 ? Math.round(Number(score)) : Number(score).toFixed(dec)}%`];
    if (tokS != null && Number.isFinite(Number(tokS))) partes.push(`${Number(tokS).toFixed(1)} t/s`);
    if (temp != null && Number.isFinite(Number(temp))) partes.push(`T=${Number(temp).toFixed(1)}`);
    return partes.join(" · ");
  }

  global.GuarIdAFormato = { esc, formatTuningDateTime, fmtTtft, fmtMetricaVelTemp };
})(window);
