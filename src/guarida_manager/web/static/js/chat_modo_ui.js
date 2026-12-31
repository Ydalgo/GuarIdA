/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Adaptacion dinamica de la fase de Chat segun el pipeline_tag / modalidad del modelo elegido. */
(function (global) {
  "use strict";

  const CONFIG_MODOS = {
    chat_texto: {
      etiqueta: "Chat de texto",
      badge: "badge-emerald",
      placeholder: "Haz una pregunta o crea algo",
      habilitaRag: true,
      habilitaWeb: true,
      extraHtml: "",
    },
    chat_multimodal_imagen: {
      etiqueta: "Multimodal (Imagen + Texto)",
      badge: "badge-indigo",
      placeholder: "Adjunta una imagen y pregunta sobre ella...",
      habilitaRag: true,
      habilitaWeb: true,
      extraHtml: `<label class="btn btn-outline btn-xs" style="cursor:pointer;">Adjuntar imagen<input type="file" accept="image/*" style="display:none;" data-chat-media="imagen" /></label>`,
    },
    extractor_ocr_documento: {
      etiqueta: "OCR / Extracción de documento",
      badge: "badge-cyan",
      placeholder: "Sube una imagen o documento para extraer texto/tablas...",
      habilitaRag: false,
      habilitaWeb: false,
      extraHtml: `<label class="btn btn-outline btn-xs" style="cursor:pointer;">Subir imagen/documento<input type="file" accept="image/*,.pdf" style="display:none;" data-chat-media="ocr" /></label>`,
    },
    generador_imagen: {
      etiqueta: "Generador de imagen (Difusión)",
      badge: "badge-amber",
      placeholder: "Describe la imagen que quieres generar...",
      habilitaRag: false,
      habilitaWeb: false,
      extraHtml: `<span class="badge badge-muted">Resolución: 512×512</span><span class="badge badge-muted">Steps: 4</span>`,
    },
    transcriptor_audio: {
      etiqueta: "Transcripción ASR (Audio → Texto)",
      badge: "badge-amber",
      placeholder: "Adjunta un archivo de audio (WAV/MP3/OGG) para transcribir...",
      habilitaRag: false,
      habilitaWeb: false,
      extraHtml: `<label class="btn btn-outline btn-xs" style="cursor:pointer;">Adjuntar audio<input type="file" accept="audio/*" style="display:none;" data-chat-media="audio" /></label>`,
    },
    sintetizador_voz: {
      etiqueta: "Síntesis de voz / audio (TTS)",
      badge: "badge-amber",
      placeholder: "Escribe el texto que quieres convertir a audio...",
      habilitaRag: false,
      habilitaWeb: false,
      extraHtml: `<span class="badge badge-muted">Salida: audio</span>`,
    },
    inspector_embeddings: {
      etiqueta: "Inspector de Embeddings (RAG)",
      badge: "badge-indigo",
      placeholder: "Escribe una consulta para medir similitud semántica...",
      habilitaRag: true,
      habilitaWeb: false,
      extraHtml: `<span class="badge badge-muted">Modo coseno / ranking</span>`,
    },
    generico_no_chat: {
      etiqueta: "Modelo especializado (no chat)",
      badge: "badge-muted",
      placeholder: "Este tipo de modelo no utiliza un chat de texto estándar.",
      habilitaRag: false,
      habilitaWeb: false,
      extraHtml: "",
    },
  };

  function inferirModo(modelo) {
    const modoApi = modelo?.taxonomia_hf?.modo_interaccion_principal;
    if (modoApi && CONFIG_MODOS[modoApi]) return modoApi;
    const rules = global.GuarIdAAfinamientoReglas || {};
    const tipoNoLlama = typeof rules.detectarTipoNoLlama === "function" ? rules.detectarTipoNoLlama(modelo) : null;
    if (tipoNoLlama === "difusion") return "generador_imagen";
    if (tipoNoLlama === "asr") return "transcriptor_audio";
    if (tipoNoLlama === "ocr") return "extractor_ocr_documento";
    if (typeof rules.esModeloVL === "function" && rules.esModeloVL(modelo)) return "chat_multimodal_imagen";
    if (modelo?.categoria === "embedding") return "inspector_embeddings";
    return "chat_texto";
  }

  function actualizarBarraModalidadChat(modeloId, modelos) {
    const bar = document.getElementById("chat-modality-bar");
    const input = document.getElementById("chat-input");
    const ragSel = document.getElementById("rag-mode-select");
    const webChk = document.getElementById("chk-web-search");
    if (!bar) return;

    const lista = Array.isArray(modelos) ? modelos : [];
    const mod = lista.find((m) => String(m.id) === String(modeloId)) || null;
    if (!mod) {
      bar.classList.add("hidden");
      bar.innerHTML = "";
      return;
    }
    const modo = inferirModo(mod);
    const cfg = CONFIG_MODOS[modo] || CONFIG_MODOS.chat_texto;
    if (input) input.placeholder = cfg.placeholder;
    if (ragSel) ragSel.disabled = !cfg.habilitaRag;
    if (webChk && !cfg.habilitaWeb) webChk.checked = false;

    const _esc = (s) =>
      String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");

    const tax = mod.taxonomia_hf || null;
    const aviso = tax?.tiene_tests_faltantes && tax.avisos_sin_tests?.[0]
      ? `<span class="badge badge-amber" title="${_esc(tax.avisos_sin_tests[0].mensaje)}">Sin tests completos</span>`
      : "";
    bar.innerHTML = `<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px;">
      <span class="badge ${cfg.badge}">${cfg.etiqueta}</span>
      ${cfg.extraHtml}
      ${aviso}
      <span class="muted-text" style="margin-left:auto;">RAG: ${cfg.habilitaRag ? "activo" : "deshabilitado"} · Web: ${cfg.habilitaWeb ? "permitida (según búnker)" : "deshabilitada"}</span>
    </div>`;
    bar.classList.remove("hidden");
  }

  function inicializar() {
    const sel = document.getElementById("pair-select");
    if (!sel || sel._modalityWired) return;
    sel._modalityWired = true;
    sel.addEventListener("change", () => {
      const modelos = global.GuarIdAState?.models || global.state?.models || [];
      actualizarBarraModalidadChat(sel.value, modelos);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", inicializar);
  } else {
    inicializar();
  }

  global.GuarIdAChatModoUI = {
    CONFIG_MODOS,
    inferirModo,
    actualizarBarraModalidadChat,
  };
})(window);
