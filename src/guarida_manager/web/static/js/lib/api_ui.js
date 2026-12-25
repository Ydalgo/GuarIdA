/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Helpers de llamadas HTTP JSON, acciones async declarativas y manejo uniforme de errores. */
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

  function _resolverElemento(elOrId, docResolver) {
    if (!elOrId) return null;
    if (typeof elOrId === "string") {
      if (typeof docResolver === "function") return docResolver(elOrId);
      return global.document ? global.document.getElementById(elOrId) : null;
    }
    return elOrId;
  }

  function bindAsyncAction(elOrId, asyncFn, opts = {}) {
    const el = _resolverElemento(elOrId, opts.resolver);
    if (!el || typeof el.addEventListener !== "function") return false;
    const evento = opts.event || "click";
    const toastFn = typeof opts.showToast === "function" ? opts.showToast : null;
    el.addEventListener(evento, async (ev) => {
      if (opts.preventDefault) ev.preventDefault();
      if ("disabled" in el) el.disabled = true;
      try {
        await asyncFn(ev, el);
        if (opts.okMessage && toastFn) toastFn(opts.okMessage, "ok");
      } catch (err) {
        if (toastFn) toastFn((err && err.message) || String(err), "err");
        if (typeof opts.onError === "function") opts.onError(err, el);
      } finally {
        if ("disabled" in el) el.disabled = false;
      }
    });
    return true;
  }

  function bindClickMap(map, resolver) {
    let enlazados = 0;
    for (const [id, fn] of Object.entries(map || {})) {
      const el = _resolverElemento(id, resolver);
      if (el && typeof el.addEventListener === "function" && typeof fn === "function") {
        el.addEventListener("click", fn);
        enlazados += 1;
      }
    }
    return enlazados;
  }

  global.GuarIdAApiUI = { apiJson, apiPost, apiGet, bindAsyncAction, bindClickMap };
})(window);
