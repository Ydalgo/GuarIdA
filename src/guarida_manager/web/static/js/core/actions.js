/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Delegacion de eventos declarativa por `data-action`: enlaza una sola vez por contenedor. */
(function (global) {
  "use strict";

  const _boundRoots = new WeakMap();

  function delegateActions(rootEl, handlers, opts = {}) {
    if (!rootEl || typeof rootEl.addEventListener !== "function") return false;
    const key = opts.key || "__default__";
    let registry = _boundRoots.get(rootEl);
    if (!registry) {
      registry = new Set();
      _boundRoots.set(rootEl, registry);
    }
    if (registry.has(key)) return false;
    registry.add(key);

    const toastFn = typeof opts.showToast === "function" ? opts.showToast : null;
    const attrName = opts.attr || "data-action";

    rootEl.addEventListener(opts.event || "click", async (ev) => {
      const target = ev.target && typeof ev.target.closest === "function"
        ? ev.target.closest(`[${attrName}]`)
        : null;
      if (!target || (rootEl.contains && !rootEl.contains(target))) return;
      if (target.disabled) return;

      const actionName = target.getAttribute(attrName);
      const handler = (actionName && handlers ? handlers[actionName] : null) || opts.defaultHandler;
      if (typeof handler !== "function") return;

      if (opts.preventDefault) ev.preventDefault();
      const autoDisable = opts.autoDisable !== false && "disabled" in target;
      if (autoDisable) target.disabled = true;
      try {
        await handler(target, ev);
      } catch (err) {
        if (toastFn) toastFn((err && err.message) || String(err), "err");
        if (typeof opts.onError === "function") opts.onError(err, target);
      } finally {
        if (autoDisable && !opts.keepDisabledOnSuccess) target.disabled = false;
      }
    });
    return true;
  }

  global.GuarIdAActions = { delegateActions };
})(window);
