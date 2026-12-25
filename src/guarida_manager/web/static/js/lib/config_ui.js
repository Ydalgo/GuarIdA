/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Espejo frontend de `src/guarida_manager/comun/constantes.py` (Fase U1 / IDEA-102). */

(function (global) {
  "use strict";

  const DEFAULTS = {
    host_local: "127.0.0.1",
    puerto_web_defecto: 8080,
    puerto_llama_defecto: 8083,
    temp_critica_c: 82.0,
    temp_reanudacion_c: 68.0,
    poll_descargas_ms: 1000,
    poll_calibracion_ms: 1200,
    poll_reconexion_ms: 750,
    umbrales_velocidad_gen_tok_s: {
      muy_lento_max: 2.0,
      lento_max: 5.0,
      aceptable_max: 10.0,
      bueno_max: 20.0,
      muy_bueno_max: 40.0,
    },
    niveles_evaluacion: ["quick", "standard", "deep"],
  };

  let _actual = Object.assign({}, DEFAULTS);

  function obtener() {
    return _actual;
  }

  async function cargarDesdeApi(apiFn) {
    try {
      const data = await (apiFn ? apiFn("/api/config/constantes") : fetch("/api/config/constantes").then((r) => r.json()));
      if (data && typeof data === "object") {
        _actual = Object.assign({}, DEFAULTS, data);
      }
    } catch (_) {
      // Mantiene DEFAULTS en caso de arranque offline previo
    }
    return _actual;
  }

  global.GuarIdAConfigUI = {
    DEFAULTS,
    obtener,
    cargarDesdeApi,
  };
})(window);
