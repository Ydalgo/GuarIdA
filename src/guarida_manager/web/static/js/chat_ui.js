/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Renderizado de mensajes, cola de chat, memoria declarativa y envio al motor */

(function (global) {
  "use strict";

  function scrollChatBottom($) {
    const sc = $("chat-scroll");
    if (sc) sc.scrollTop = sc.scrollHeight;
  }

  function updateRagInspector($, esc, rag) {
    if (!rag) return;
    $("rag-speed-badge").textContent = `${Number(rag.tiempo_busqueda_ms ?? 0).toFixed(1)} ms`;
    $("rag-speed-badge").className = "badge badge-cyan";
    $("rag-eval").textContent = String(rag.fragmentos_evaluados ?? 0);
    $("rag-cited").textContent = String(rag.fragmentos_citados ?? 0);
    $("rag-score").textContent = rag.top_score != null ? Number(rag.top_score).toFixed(2) : "--";
    $("rag-tokens").textContent = String(rag.tokens_contexto ?? 0);
    $("rag-files-chips").innerHTML = (rag.ficheros_consultados || []).map((f) => `<span class="badge">${esc(f)}</span>`).join("");
  }

  function appendChatMessage(ctx, role, content, fuentes = [], metricas = null) {
    const { $, api, esc, loadCatalog, renderMarkdown, renderMetricsBar, showToast } = ctx;
    $("chat-hero").classList.add("hidden");
    const cont = $("chat-messages");
    const card = document.createElement("article");
    card.className = `msg-card ${role === "user" ? "msg-user" : "msg-assistant"}`;
    const fuentesHtml = Array.isArray(fuentes) && fuentes.length
      ? `<details class="sources-details"><summary>Fuentes verificadas (${fuentes.length})</summary>${fuentes.map((f) => `<div class="source-item"><span>${esc(f.archivo || "")}:${esc(f.lineas || "")} ${f.nombre || f.seccion ? `(${esc(f.nombre || f.seccion)})` : ""}</span><span class="badge badge-cyan">Relevancia ${f.relevancia != null ? Number(f.relevancia).toFixed(2) : "--"}</span></div>`).join("")}</details>`
      : "";
    card.innerHTML = `<div class="msg-header"><span>${role === "user" ? "USUARIO" : "ASISTENTE GUARIDA"}</span></div><div class="msg-body">${renderMarkdown(content)}</div>${fuentesHtml}${metricas ? renderMetricsBar(metricas) : ""}`;
    card.querySelectorAll(".btn-copy-code").forEach((btn) => btn.addEventListener("click", () => {
      const pre = btn.closest(".code-block-wrap").querySelector("code");
      navigator.clipboard?.writeText(pre.textContent || "");
      btn.textContent = "Copiado";
      setTimeout(() => { btn.textContent = "Copiar"; }, 1400);
    }));
    card.querySelectorAll(".btn-calibrate-precision").forEach((btn) => btn.addEventListener("click", async () => {
      const mid = btn.getAttribute("data-model") || "", origHtml = btn.innerHTML;
      btn.disabled = true; btn.innerHTML = `Precisión: <strong>Midiendo...</strong>`;
      showToast("Ejecutando 3 pruebas rápidas de precisión (JSON, código y datos)...", "info");
      try {
        const res = await api("/api/models/calibrate-precision", { method: "POST", body: JSON.stringify({ modelo_id: mid || null }) });
        const pVal = Number(res.precision_pct ?? 0), pCls = pVal >= 90 ? "prec-high" : pVal >= 70 ? "prec-mid" : "prec-low";
        const d = res.desglose || {};
        const dTxt = [d.json_pct != null ? `JSON: ${d.json_pct}%` : null, d.codigo_pct != null ? `Código: ${d.codigo_pct}%` : null, d.factual_pct != null ? `Datos: ${d.factual_pct}%` : null].filter(Boolean).join(" · ");
        $("chat-messages").querySelectorAll(".btn-calibrate-precision").forEach((b) => {
          if (!mid || b.getAttribute("data-model") === mid) {
            const span = document.createElement("span");
            span.className = `metric-item metric-pill ${pCls}`;
            span.title = `Precisión verificada en pruebas reales${dTxt ? ` (${dTxt})` : ""}.`;
            span.innerHTML = `Precisión: <strong>${pVal.toFixed(1)}%</strong>`;
            b.replaceWith(span);
          }
        });
        showToast(`Precisión medida para '${res.modelo_id}': ${pVal.toFixed(1)}%`, "ok");
        loadCatalog();
      } catch (err) {
        btn.disabled = false; btn.innerHTML = origHtml;
        showToast(err.message || "Error al calibrar precisión", "err");
      }
    }));
    cont.appendChild(card);
    scrollChatBottom($);
    return card;
  }

  async function loadMemory(ctx) {
    const { $, api, esc, state } = ctx;
    const qs = new URLSearchParams();
    if (state.activeProjectId) qs.set("proyecto_id", state.activeProjectId);
    if (state.activeSessionId) qs.set("sesion_id", state.activeSessionId);
    if ($("chk-show-superseded")?.checked) qs.set("incluir_superseded", "1");
    const data = await api(`/api/memory?${qs.toString()}`);
    state.memory = data.hechos || [];
    const activos = state.memory.filter((h) => h.estado !== "superseded");
    $("mem-count-badge").textContent = String(activos.length);
    if ($("sidebar-memory-list")) {
      $("sidebar-memory-list").innerHTML = state.memory.length
        ? state.memory.map((h) => `<div class="list-card"><div class="list-card-top"><span>#${h.id} ${esc(h.sujeto)}</span><span class="badge ${h.estado === "superseded" ? "badge-amber" : "badge-emerald"}">${h.estado === "superseded" ? "SUPERSEDED" : "ACTIVO"}</span></div><div class="list-card-sub">${esc(h.predicado)} &rarr; ${esc(h.objeto)}</div></div>`).join("")
        : `<div class="muted-text">No hay hechos guardados aún.</div>`;
    }
    $("inspector-memory-list").innerHTML = activos.length
      ? activos.slice(0, 12).map((h) => `<div class="mem-pill">${esc(h.sujeto)} · ${esc(h.predicado)} &rarr; ${esc(h.objeto)}</div>`).join("")
      : `<div class="muted-text">Sin hechos activos.</div>`;
  }

  function renderChatQueue(ctx, sendFn) {
    const { $, esc, state } = ctx;
    const bar = $("chat-queue-bar");
    if (!bar) return;
    const cola = state.chatQueue || [];
    if (!cola.length) { bar.classList.add("hidden"); bar.innerHTML = ""; return; }
    bar.classList.remove("hidden");
    bar.innerHTML = `<span class="meta-label">En cola (${cola.length}):</span>`;
    cola.forEach((item, idx) => {
      const chip = document.createElement("span");
      chip.className = "queue-chip";
      chip.innerHTML = `<span title="${esc(item.mensaje)}">${esc(item.mensaje.length > 36 ? `${item.mensaje.slice(0, 36)}…` : item.mensaje)}</span>`;
      const btnDel = document.createElement("button");
      btnDel.type = "button"; btnDel.title = "Quitar de la cola"; btnDel.textContent = "×";
      btnDel.addEventListener("click", () => { state.chatQueue.splice(idx, 1); renderChatQueue(ctx, sendFn); });
      chip.appendChild(btnDel);
      bar.appendChild(chip);
    });
    if (!state.sending) {
      const btnSendNow = document.createElement("button");
      btnSendNow.type = "button"; btnSendNow.className = "btn btn-primary btn-xs"; btnSendNow.textContent = "▶ Enviar ahora";
      btnSendNow.addEventListener("click", () => {
        if (state.sending || !state.chatQueue.length) return;
        const siguiente = state.chatQueue.shift();
        renderChatQueue(ctx, sendFn);
        if (siguiente) sendFn(siguiente.mensaje, siguiente);
      });
      bar.appendChild(btnSendNow);
    }
    const btnClear = document.createElement("button");
    btnClear.type = "button"; btnClear.className = "btn btn-ghost btn-xs"; btnClear.textContent = "Vaciar cola";
    btnClear.addEventListener("click", () => { state.chatQueue = []; renderChatQueue(ctx, sendFn); });
    bar.appendChild(btnClear);
  }

  async function consumirStreamChat(respStream, cardLive, renderMarkdown, $) {
    const bodyLive = cardLive.querySelector(".msg-body");
    const reader = respStream.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "", acum = "", res = null;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const partes = buffer.split("\n\n");
      buffer = partes.pop() || "";
      for (const bloque of partes) {
        const linea = bloque.split("\n").find((l) => l.startsWith("data:"));
        if (!linea) continue;
        let ev = null;
        try { ev = JSON.parse(linea.slice(5).trim()); } catch (_) { continue; }
        if (ev.tipo === "delta") {
          acum += ev.texto || "";
          bodyLive.innerHTML = renderMarkdown(acum);
          scrollChatBottom($);
        } else if (ev.tipo === "fin") {
          res = ev.payload;
        } else if (ev.tipo === "error") {
          throw new Error(ev.error || "Error en streaming");
        }
      }
    }
    return { res, acum };
  }

  function crear(ctx) {
    const { $, api, esc, getSelectedFilesForProject, loadCatalog, loadSessions, refreshStatus, renderMarkdown, showToast, state } = ctx;

    async function sendChatMessage(text, optsOverride = null) {
      const msg = (text || "").trim();
      if (!msg) return;
      const sel = $("pair-select"), opt = sel?.selectedOptions?.[0];
      const itemPayload = optsOverride || {
        mensaje: msg,
        sesion_id: state.activeSessionId,
        proyecto_id: state.activeProjectId,
        modelo_id: sel?.value || null,
        motor_emb_id: opt ? opt.getAttribute("data-emb") : null,
        archivos_seleccionados: state.activeProjectId ? getSelectedFilesForProject(state.activeProjectId) : null,
        modo_rag: $("rag-mode-select")?.value || state.ragMode || "exclusivo",
        autorizar_internet: Boolean($("chk-web-search")?.checked),
      };
      if (state.sending) {
        state.chatQueue = state.chatQueue || [];
        state.chatQueue.push(itemPayload);
        renderChatQueue(ctx, sendChatMessage);
        showToast(`Consulta añadida a la cola (${state.chatQueue.length}).`, "info");
        return;
      }
      if (!optsOverride && state.chatQueue?.length > 0) {
        state.chatQueue.push(itemPayload);
        const primero = state.chatQueue.shift();
        renderChatQueue(ctx, sendChatMessage);
        if (primero) return sendChatMessage(primero.mensaje, primero);
      }
      state.sending = true;
      const abortCtrl = new AbortController();
      state.chatAbortController = abortCtrl;
      $("btn-stop-chat")?.classList.remove("hidden");
      $("btn-send-chat").title = "Encolar otra consulta mientras genera";
      appendChatMessage(ctx, "user", msg, [], null);
      const payloadChat = { ...itemPayload, sesion_id: state.activeSessionId || itemPayload.sesion_id };
      let cardLive = null, acum = "", detenidoPorUsuario = false;
      try {
        let res = null;
        const respStream = await fetch("/api/chat/stream", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payloadChat), signal: abortCtrl.signal,
        });
        if (respStream.ok && (respStream.headers.get("content-type") || "").includes("text/event-stream") && respStream.body) {
          cardLive = appendChatMessage(ctx, "assistant", "...", [], null);
          const out = await consumirStreamChat(respStream, cardLive, renderMarkdown, $);
          acum = out.acum;
          res = out.res || { respuesta: acum, fuentes: [], metricas: null };
          cardLive.remove(); cardLive = null;
        } else {
          res = await api("/api/chat", { method: "POST", body: JSON.stringify(payloadChat) });
        }
        if (res.sesion_id && res.sesion_id !== state.activeSessionId) {
          state.activeSessionId = res.sesion_id;
          $("active-session-pill").textContent = `Sesión: ${res.sesion_id}`;
        }
        const cardMsg = appendChatMessage(ctx, "assistant", res.respuesta || "", res.fuentes || [], res.metricas || null);
        if (res.requiere_confirmacion_web_insegura && cardMsg) {
          const actionsBox = document.createElement("div");
          actionsBox.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;";
          const btnAllow = document.createElement("button");
          btnAllow.type = "button"; btnAllow.className = "btn btn-outline btn-xs";
          btnAllow.textContent = "Autorizar fuentes no verificadas (bajo mi responsabilidad)";
          btnAllow.addEventListener("click", () => {
            actionsBox.remove();
            sendChatMessage(res.consulta_web_original || msg, { ...payloadChat, mensaje: res.consulta_web_original || msg, autorizar_internet: true, permitir_fuentes_no_verificadas: true });
          });
          const btnCancel = document.createElement("button");
          btnCancel.type = "button"; btnCancel.className = "btn btn-ghost btn-xs"; btnCancel.textContent = "Cancelar";
          btnCancel.addEventListener("click", () => { actionsBox.remove(); showToast("Búsqueda insegura cancelada. Solo fuentes verificadas.", "info"); });
          actionsBox.appendChild(btnAllow); actionsBox.appendChild(btnCancel);
          cardMsg.appendChild(actionsBox);
        }
        if (res.metricas?.rag) updateRagInspector($, esc, res.metricas.rag);
        if (res.hechos_detectados?.length) showToast(`${res.hechos_detectados.length} hecho(s) guardado(s) en memoria`, "ok");
        if (res.redacciones_privacidad > 0) showToast(`Privacidad: ${res.redacciones_privacidad} dato(s) sanitizado(s)`, "info");
        await Promise.all([loadSessions(), loadMemory(ctx), refreshStatus()]);
      } catch (err) {
        if (cardLive) { cardLive.remove(); cardLive = null; }
        if (err?.name === "AbortError") {
          detenidoPorUsuario = true;
          const parcial = (acum || "").trim();
          appendChatMessage(ctx, "assistant", parcial ? `${parcial}\n\n*[Generación detenida por el usuario]*` : "*[Generación detenida por el usuario]*", [], null);
        } else {
          const msgErr = /failed to fetch/i.test(String(err?.message || "")) ? "Sin conexión con el servidor web de GuarIdA. Recarga la página." : err.message;
          appendChatMessage(ctx, "assistant", `**[Error de inferencia]:** ${msgErr}`, [], null);
          showToast(msgErr, "err");
        }
      } finally {
        state.sending = false; state.chatAbortController = null;
        $("btn-stop-chat")?.classList.add("hidden");
        $("btn-send-chat").title = "Enviar mensaje (o encolar si está generando)";
        if (!detenidoPorUsuario && state.chatQueue?.length > 0) {
          const siguiente = state.chatQueue.shift();
          renderChatQueue(ctx, sendChatMessage);
          if (siguiente) setTimeout(() => sendChatMessage(siguiente.mensaje, siguiente), 30);
        } else {
          renderChatQueue(ctx, sendChatMessage);
        }
      }
    }

    return {
      appendChatMessage: (role, content, fuentes = [], metricas = null) => appendChatMessage(ctx, role, content, fuentes, metricas),
      updateRagInspector: (rag) => updateRagInspector($, esc, rag),
      scrollChatBottom: () => scrollChatBottom($),
      loadMemory: () => loadMemory(ctx),
      startEngine: async (modeloId, motorEmbId = null) => {
        if (!modeloId) return;
        showToast(`Activando modelo '${modeloId}'...`, "info");
        try {
          await api("/api/server/start", { method: "POST", body: JSON.stringify({ modelo_id: modeloId, motor_emb_id: motorEmbId }) });
          showToast(`Modelo '${modeloId}' listo`, "ok");
          await Promise.all([refreshStatus(), loadCatalog()]);
        } catch (err) { showToast(err.message, "err"); }
      },
      renderChatQueue: () => renderChatQueue(ctx, sendChatMessage),
      stopCurrentChat: () => {
        if (!state.chatAbortController) return;
        state.chatAbortController.abort();
        state.chatAbortController = null;
        showToast("Generación detenida por el usuario.", "info");
      },
      sendChatMessage,
    };
  }

  global.GuarIdAChatUI = { crear };
})(window);
