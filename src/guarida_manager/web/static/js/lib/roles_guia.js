/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Catalogo de 16 especialidades, evaluacion de roles y comparativa de descarte. */
(function (global) {
  "use strict";

  const ESP_TILES = [
    ["internet", "Internet"],
    ["mucho_contexto", "Contexto"],
    ["rag_citas", "Citas"],
    ["resumenes", "Resúmenes"],
    ["codigo_parches", "Parches"],
    ["seguridad_revisor", "Revisor"],
    ["extraccion_estructurada", "Extracción"],
    ["memoria_multiturno", "Memoria"],
    ["rapido_triage", "Triage"],
    ["abstencion_incertidumbre", "Prudencia"],
    ["obediencia_prompt", "Obediencia"],
    ["orquestador", "Orquestador"],
    ["validador_decisiones", "Validador"],
    ["tool_calling_json", "Tools"],
    ["multilingue", "Multilingüe"],
    ["redaccion_tecnica", "Redacción"],
  ];

  const ESP_CREATIVAS_TILES = [
    ["redaccion_creativa", "Creativa"],
    ["redaccion_patron_autor", "Estilo autor (Quevedo)"],
    ["continuidad_desborde_ctx", "Continuidad"],
    ["poesia", "Poesía"],
    ["musica_guitarra", "Guitarra"],
    ["musica_piano", "Piano"],
    ["resolucion_dilemas", "Dilemas"],
    ["psicologia_psiquiatria", "Psicología"],
    ["inteligencia_emocional", "Int. Emocional"],
    ["deteccion_texto_ia", "Detección IA"],
  ];

  function promedioDisponible(arr) {
    const ns = (arr || []).filter((v) => v != null && Number.isFinite(Number(v))).map(Number);
    return ns.length ? Math.round((ns.reduce((a, b) => a + b, 0) / ns.length) * 10) / 10 : null;
  }

  function clasificarNivelRol(sc) {
    if (sc == null) return { txt: "Sin datos", cls: "badge-muted" };
    if (sc >= 85) return { txt: "Excelente", cls: "badge-emerald" };
    if (sc >= 70) return { txt: "Adecuado", cls: "badge-indigo" };
    if (sc >= 50) return { txt: "Limitado", cls: "badge-amber" };
    return { txt: "No recomendado", cls: "badge-muted" };
  }

  function calcularRolesModelo(mod) {
    const d = mod?.afinamiento?.precision_desglose || {};
    const es = mod?.especialidades_resumen?.especialidades_scores || {};
    const ts = Number(mod?.afinamiento?.tok_s_medido || 0);
    const viab = mod?.pilares_globales?.viabilidad_operativa ?? (ts > 0 ? Math.min(100, (ts / (ts + 15)) * 100) : null);
    return [
      {
        id: "programacion",
        nombre: "Programación",
        metricas: "Código AST · Parches · Tools · Obediencia",
        score: promedioDisponible([d.codigo_pct, es.codigo_parches, es.tool_calling_json, es.obediencia_prompt]),
      },
      {
        id: "analisis",
        nombre: "Análisis y Contexto",
        metricas: "Contexto · Orquestador · Fidelidad · Prudencia",
        score: promedioDisponible([es.mucho_contexto, es.orquestador, d.factual_pct, es.abstencion_incertidumbre]),
      },
      {
        id: "critico",
        nombre: "Pensamiento Crítico / Validador",
        metricas: "Validador · Revisor · Prudencia · Obediencia",
        score: promedioDisponible([es.validador_decisiones, es.seguridad_revisor, es.abstencion_incertidumbre, es.obediencia_prompt]),
      },
      {
        id: "resumenes",
        nombre: "Resúmenes y Biblioteca RAG",
        metricas: "Resúmenes · Citas · Fidelidad · Internet",
        score: promedioDisponible([es.resumenes, es.rag_citas, d.factual_pct, es.internet]),
      },
      {
        id: "rapido",
        nombre: "Triage / Micro-tareas rápidas",
        metricas: "Triage · JSON · Extracción · Viabilidad",
        score: promedioDisponible([es.rapido_triage, d.json_pct, es.extraccion_estructurada, viab]),
      },
    ];
  }

  function compararDescarteModelo(mod, todosModelos) {
    const misRoles = calcularRolesModelo(mod);
    const otros = (todosModelos || []).filter(
      (x) => x.en_disco && x.categoria !== "embedding" && x.id !== mod.id && x.afinamiento
    );
    const superadoEn = [];
    let dominadoPor = null;
    for (const r of misRoles) {
      if (r.score == null) continue;
      let mejor = null;
      for (const o of otros) {
        const ro = calcularRolesModelo(o).find((z) => z.id === r.id);
        if (ro && ro.score != null && ro.score > r.score + 0.5) {
          if (!mejor || ro.score > mejor.score) mejor = { id: o.id, score: ro.score };
        }
      }
      if (mejor) superadoEn.push(`${r.nombre} (${mejor.id}: ${mejor.score}% vs ${r.score}%)`);
    }
    const miScoreRef = mod?.evaluacion_v2?.score_global_v2 ?? mod?.pilares_globales?.score_3pilares;
    if (miScoreRef != null) {
      for (const o of otros) {
        const sp = o.evaluacion_v2?.score_global_v2 ?? o.pilares_globales?.score_3pilares;
        if (sp != null && sp > miScoreRef + 3) {
          if (!dominadoPor || sp > dominadoPor.score) dominadoPor = { id: o.id, score: sp };
        }
      }
    }
    const motivoSugerido = superadoEn.length
      ? `Superado en ${superadoEn.length} rol(es)${dominadoPor ? ` y en Score v2 por ${dominadoPor.id} (${dominadoPor.score})` : ""}.`
      : "Descartado manualmente desde la guía de modelo.";
    return { misRoles, superadoEn, dominadoPor, motivoSugerido };
  }

  global.GuarIdARolesGuia = {
    ESP_TILES,
    ESP_CREATIVAS_TILES,
    promedioDisponible,
    clasificarNivelRol,
    calcularRolesModelo,
    compararDescarteModelo,
  };
})(window);
