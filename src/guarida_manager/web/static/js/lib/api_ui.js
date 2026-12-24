/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Helpers de llamadas HTTP JSON y manejo uniforme de errores con toast. */
(function (global) {
  "use strict";

  async function apiJson(url, options = {}) {
    const resp = await fetch(url, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.error || `Error HTTP ${resp.status}`);
    }
    return data;
  }

  function apiPost(url, payload = {}) {
    return apiJson(url, { method: "POST", body: JSON.stringify(payload) });
  }

  function apiGet(url) {
    return apiJson(url, { method: "GET" });
  }

  global.GuarIdAApiUI = { apiJson, apiPost, apiGet };
})(window);
