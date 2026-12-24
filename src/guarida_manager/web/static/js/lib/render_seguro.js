/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Aislamiento defensivo de renderizado por tarjeta/bloque para evitar pantallas vacias. */
(function (global) {
  "use strict";

  const _esc = (s) => (global.GuarIdAFormato ? global.GuarIdAFormato.esc(s) : String(s ?? ""));

  function renderTarjetaAislada(etiqueta, renderFn) {
    try {
      return renderFn();
    } catch (err) {
      console.error("Error renderizando bloque aislado:", etiqueta, err);
      return `<div class="card phase4-card"><strong>${_esc(etiqueta || "elemento")}</strong><div class="muted-text" style="color:var(--accent-rose);">Error visual aislado: ${_esc(err?.message || err)}</div></div>`;
    }
  }

  global.GuarIdARenderSeguro = { renderTarjetaAislada };
})(window);
