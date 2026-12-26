/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Bus ligero de eventos (pub/sub) para desacoplar modulos sin ciclos ni bolsas ctx gigantes. */
(function (global) {
  "use strict";

  function createEventBus() {
    const listeners = new Map();

    function on(eventName, handler) {
      if (!eventName || typeof handler !== "function") return () => {};
      if (!listeners.has(eventName)) listeners.set(eventName, new Set());
      const bucket = listeners.get(eventName);
      bucket.add(handler);
      return () => {
        bucket.delete(handler);
        if (bucket.size === 0) listeners.delete(eventName);
      };
    }

    function off(eventName, handler) {
      const bucket = listeners.get(eventName);
      if (!bucket) return false;
      const removed = bucket.delete(handler);
      if (bucket.size === 0) listeners.delete(eventName);
      return removed;
    }

    function once(eventName, handler) {
      if (typeof handler !== "function") return () => {};
      const unsubscribe = on(eventName, (payload) => {
        unsubscribe();
        handler(payload);
      });
      return unsubscribe;
    }

    function emit(eventName, payload) {
      const bucket = listeners.get(eventName);
      if (!bucket || bucket.size === 0) return 0;
      let count = 0;
      for (const fn of Array.from(bucket)) {
        fn(payload);
        count += 1;
      }
      return count;
    }

    function listenerCount(eventName) {
      if (eventName) return listeners.get(eventName)?.size || 0;
      let total = 0;
      for (const bucket of listeners.values()) total += bucket.size;
      return total;
    }

    return { on, off, once, emit, listenerCount };
  }

  const bus = createEventBus();
  global.GuarIdAEvents = { createEventBus, bus };
})(window);
