/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Helpers minimos de manipulacion DOM reutilizables. */
(function (global) {
  "use strict";

  function byId(id) {
    return document.getElementById(id);
  }

  function setVisible(elOrId, visible) {
    const el = typeof elOrId === "string" ? byId(elOrId) : elOrId;
    if (el) el.classList.toggle("hidden", !visible);
  }

  function bindClick(id, handler) {
    const el = byId(id);
    if (el) el.addEventListener("click", handler);
  }

  function bindAllClick(root, selector, handler) {
    const scope = root || document;
    scope.querySelectorAll(selector).forEach((el) => {
      el.addEventListener("click", (ev) => handler(el, ev));
    });
  }

  global.GuarIdADOM = { byId, setVisible, bindClick, bindAllClick };
})(window);
