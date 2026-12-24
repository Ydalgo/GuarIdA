/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Renderizado de mensajes, cola de chat, memoria declarativa y envio al motor */

(function (global) {
  "use strict";

  function crear(ctx) {
    const {
      $,
      api,
      esc,
      getSelectedFilesForProject,
      loadCatalog,
      loadSessions,
      refreshStatus,
      renderMarkdown,
      renderMetricsBar,
      showToast,
      state,
    } = ctx;

  function appendChatMessage(role, content, fuentes = [], metricas = null) {
    $("chat-hero").classList.add("hidden");
    const cont = $("chat-messages");
    const card = document.createElement("article");
    card.className = `msg-card ${role === "user" ? "msg-user" : "msg-assistant"}`;

    const label = role === "user" ? "USUARIO" : "ASISTENTE GUARIDA";
    let fuentesHtml = "";
    if (Array.isArray(fuentes) && fuentes.length) {
      const items = fuentes
        .map((f) => {
          const nom = f.nombre || f.seccion || "";
          const score = f.relevancia != null ? Number(f.relevancia).toFixed(2) : "--";
          return `
            <div class="source-item">
              <span>${esc(f.archivo || "")}:${esc(f.lineas || "")} ${nom ? "(" + esc(nom) + ")" : ""}</span>
              <span class="badge badge-cyan">Relevancia ${score}</span>
            </div>
          `;
        })
        .join("");
      fuentesHtml = `
        <details class="sources-details">
          <summary>Fuentes verificadas (${fuentes.length})</summary>
          ${items}
        </details>
      `;
    }

    const metricsHtml = metricas ? renderMetricsBar(metricas) : "";

    card.innerHTML = `
      <div class="msg-header"><span>${label}</span></div>
      <div class="msg-body">${renderMarkdown(content)}</div>
      ${fuentesHtml}
      ${metricsHtml}
    `;

    card.querySelectorAll(".btn-copy-code").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pre = btn.closest(".code-block-wrap").querySelector("code");
        navigator.clipboard?.writeText(pre.textContent || "");
        btn.textContent = "Copiado";
        setTimeout(() => { btn.textContent = "Copiar"; }, 1400);
      });
    });

    card.querySelectorAll(".btn-calibrate-precision").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model") || "";
        const origHtml = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = `Precisión: <strong>Midiendo...</strong>`;
        showToast("Ejecutando 3 pruebas rápidas de precisión (JSON, código y datos)...", "info");
        try {
          const res = await api("/api/models/calibrate-precision", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid || null }),
          });
          const pVal = Number(res.precision_pct ?? 0);
          const pCls = pVal >= 90 ? "prec-high" : pVal >= 70 ? "prec-mid" : "prec-low";
          const desg = res.desglose || {};
          const desgParts = [];
          if (desg.json_pct != null) desgParts.push(`JSON: ${desg.json_pct}%`);
          if (desg.codigo_pct != null) desgParts.push(`Código: ${desg.codigo_pct}%`);
          if (desg.factual_pct != null) desgParts.push(`Datos: ${desg.factual_pct}%`);
          const desgTxt = desgParts.length ? ` (${desgParts.join(" · ")})` : "";
          const tipCal = `Precisión verificada en pruebas reales${desgTxt}.`;

          $("chat-messages").querySelectorAll(".btn-calibrate-precision").forEach((b) => {
            if (!mid || b.getAttribute("data-model") === mid) {
              const span = document.createElement("span");
              span.className = `metric-item metric-pill ${pCls}`;
              span.title = tipCal;
              span.innerHTML = `Precisión: <strong>${pVal.toFixed(1)}%</strong>`;
              b.replaceWith(span);
            }
          });
          showToast(`Precisión medida para '${res.modelo_id}': ${pVal.toFixed(1)}%`, "ok");
          loadCatalog();
        } catch (err) {
          btn.disabled = false;
          btn.innerHTML = origHtml;
          showToast(err.message || "Error al calibrar precisión", "err");
        }
      });
    });

    cont.appendChild(card);
    scrollChatBottom();
    return card;
  }

  function updateRagInspector(rag) {
    if (!rag) return;
    $("rag-speed-badge").textContent = `${Number(rag.tiempo_busqueda_ms ?? 0).toFixed(1)} ms`;
    $("rag-speed-badge").className = "badge badge-cyan";
    $("rag-eval").textContent = String(rag.fragmentos_evaluados ?? 0);
    $("rag-cited").textContent = String(rag.fragmentos_citados ?? 0);
    $("rag-score").textContent = rag.top_score != null ? Number(rag.top_score).toFixed(2) : "--";
    $("rag-tokens").textContent = String(rag.tokens_contexto ?? 0);
    const files = rag.ficheros_consultados || [];
    $("rag-files-chips").innerHTML = files.map((f) => `<span class="badge">${esc(f)}</span>`).join("");
  }

  function scrollChatBottom() {
    const sc = $("chat-scroll");
    if (sc) sc.scrollTop = sc.scrollHeight;
  }

  async function loadMemory() {
    const inc = $("chk-show-superseded")?.checked;
    const qs = new URLSearchParams();
    if (state.activeProjectId) qs.set("proyecto_id", state.activeProjectId);
    if (state.activeSessionId) qs.set("sesion_id", state.activeSessionId);
    if (inc) qs.set("incluir_superseded", "1");

    const data = await api(`/api/memory?${qs.toString()}`);
    state.memory = data.hechos || [];
    const activos = state.memory.filter((h) => h.estado !== "superseded");
    $("mem-count-badge").textContent = String(activos.length);

    if ($("sidebar-memory-list")) {
      $("sidebar-memory-list").innerHTML = state.memory.length
        ? state.memory
            .map((h) => {
              const sup = h.estado === "superseded";
              return `
                <div class="list-card">
                  <div class="list-card-top">
                    <span>#${h.id} ${esc(h.sujeto)}</span>
                    <span class="badge ${sup ? "badge-amber" : "badge-emerald"}">${sup ? "SUPERSEDED" : "ACTIVO"}</span>
                  </div>
                  <div class="list-card-sub">${esc(h.predicado)} &rarr; ${esc(h.objeto)}</div>
                </div>
              `;
            })
            .join("")
        : `<div class="muted-text">No hay hechos guardados aún.</div>`;
    }

    $("inspector-memory-list").innerHTML = activos.length
      ? activos.slice(0, 12).map((h) => `<div class="mem-pill">${esc(h.sujeto)} · ${esc(h.predicado)} &rarr; ${esc(h.objeto)}</div>`).join("")
      : `<div class="muted-text">Sin hechos activos.</div>`;
  }

  async function startEngine(modeloId, motorEmbId = null) {
    if (!modeloId) return;
    showToast(`Activando modelo '${modeloId}'...`, "info");
    try {
      await api("/api/server/start", {
        method: "POST",
        body: JSON.stringify({ modelo_id: modeloId, motor_emb_id: motorEmbId }),
      });
      showToast(`Modelo '${modeloId}' listo`, "ok");
      await Promise.all([refreshStatus(), loadCatalog()]);
    } catch (err) {
      showToast(err.message, "err");
    }
  }

  function renderChatQueue() {
    const bar = $("chat-queue-bar");
    if (!bar) return;
    const cola = state.chatQueue || [];
    if (!cola.length) {
      bar.classList.add("hidden");
      bar.innerHTML = "";
      return;
    }
    bar.classList.remove("hidden");
    bar.innerHTML = `<span class="meta-label">En cola (${cola.length}):</span>`;
    cola.forEach((item, idx) => {
      const chip = document.createElement("span");
      chip.className = "queue-chip";
      const preview = item.mensaje.length > 36 ? item.mensaje.slice(0, 36) + "…" : item.mensaje;
      chip.innerHTML = `<span title="${esc(item.mensaje)}">${esc(preview)}</span>`;
      const btnDel = document.createElement("button");
      btnDel.type = "button";
      btnDel.title = "Quitar de la cola";
      btnDel.textContent = "×";
      btnDel.addEventListener("click", () => {
        state.chatQueue.splice(idx, 1);
        renderChatQueue();
      });
      chip.appendChild(btnDel);
      bar.appendChild(chip);
    });
    if (!state.sending && cola.length > 0) {
      const btnSendNow = document.createElement("button");
      btnSendNow.type = "button";
      btnSendNow.className = "btn btn-primary btn-xs";
      btnSendNow.textContent = "▶ Enviar ahora";
      btnSendNow.title = "Enviar el siguiente mensaje de la cola";
      btnSendNow.addEventListener("click", () => {
        if (state.sending || !state.chatQueue || !state.chatQueue.length) return;
        const siguiente = state.chatQueue.shift();
        renderChatQueue();
        if (siguiente) sendChatMessage(siguiente.mensaje, siguiente);
      });
      bar.appendChild(btnSendNow);
    }
    const btnClear = document.createElement("button");
    btnClear.type = "button";
    btnClear.className = "btn btn-ghost btn-xs";
    btnClear.textContent = "Vaciar cola";
    btnClear.addEventListener("click", () => {
      state.chatQueue = [];
      renderChatQueue();
    });
    bar.appendChild(btnClear);
  }

  function stopCurrentChat() {
    if (state.chatAbortController) {
      state.chatAbortController.abort();
      state.chatAbortController = null;
      showToast("Generación detenida por el usuario.", "info");
    }
  }

  async function sendChatMessage(text, optsOverride = null) {
    const msg = (text || "").trim();
    if (!msg) return;

    const sel = $("pair-select");
    const opt = sel?.selectedOptions?.[0];
    const embId = opt ? opt.getAttribute("data-emb") : null;
    const itemPayload = optsOverride || {
      mensaje: msg,
      sesion_id: state.activeSessionId,
      proyecto_id: state.activeProjectId,
      modelo_id: sel?.value || null,
      motor_emb_id: embId,
      archivos_seleccionados: state.activeProjectId
        ? getSelectedFilesForProject(state.activeProjectId)
        : null,
      modo_rag: $("rag-mode-select")?.value || state.ragMode || "exclusivo",
      autorizar_internet: Boolean($("chk-web-search")?.checked),
    };

    if (state.sending) {
      state.chatQueue = state.chatQueue || [];
      state.chatQueue.push(itemPayload);
      renderChatQueue();
      showToast(`Consulta añadida a la cola (${state.chatQueue.length}).`, "info");
      return;
    }

    if (!optsOverride && state.chatQueue && state.chatQueue.length > 0) {
      state.chatQueue.push(itemPayload);
      const primero = state.chatQueue.shift();
      renderChatQueue();
      if (primero) {
        return sendChatMessage(primero.mensaje, primero);
      }
    }

    state.sending = true;
    const abortCtrl = new AbortController();
    state.chatAbortController = abortCtrl;
    $("btn-stop-chat")?.classList.remove("hidden");
    $("btn-send-chat").title = "Encolar otra consulta mientras genera";
    appendChatMessage("user", msg, [], null);

    const payloadChat = {
      ...itemPayload,
      sesion_id: state.activeSessionId || itemPayload.sesion_id,
    };

    let cardLive = null;
    let acum = "";
    let detenidoPorUsuario = false;

    try {
      let res = null;
      const respStream = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payloadChat),
        signal: abortCtrl.signal,
      });

      const ct = respStream.headers.get("content-type") || "";
      if (respStream.ok && ct.includes("text/event-stream") && respStream.body) {
        cardLive = appendChatMessage("assistant", "...", [], null);
        const bodyLive = cardLive.querySelector(".msg-body");
        const reader = respStream.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";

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
            try {
              ev = JSON.parse(linea.slice(5).trim());
            } catch (_) {
              continue;
            }
            if (ev.tipo === "delta") {
              acum += ev.texto || "";
              bodyLive.innerHTML = renderMarkdown(acum);
              scrollChatBottom();
            } else if (ev.tipo === "fin") {
              res = ev.payload;
            } else if (ev.tipo === "error") {
              throw new Error(ev.error || "Error en streaming");
            }
          }
        }
        cardLive.remove();
        cardLive = null;
        if (!res) res = { respuesta: acum, fuentes: [], metricas: null };
      } else {
        res = await api("/api/chat", {
          method: "POST",
          body: JSON.stringify(payloadChat),
        });
      }

      if (res.sesion_id && res.sesion_id !== state.activeSessionId) {
        state.activeSessionId = res.sesion_id;
        $("active-session-pill").textContent = `Sesión: ${res.sesion_id}`;
      }

      const cardMsg = appendChatMessage("assistant", res.respuesta || "", res.fuentes || [], res.metricas || null);
      if (Array.isArray(res.solicitudes_so_pendientes) && res.solicitudes_so_pendientes.length) {
        renderOsPermissionsBar(res.solicitudes_so_pendientes);
      } else {
        refreshOsPermissions();
      }
      if (res.requiere_confirmacion_web_insegura && cardMsg) {
        const actionsBox = document.createElement("div");
        actionsBox.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;";
        const btnAllow = document.createElement("button");
        btnAllow.type = "button";
        btnAllow.className = "btn btn-outline btn-xs";
        btnAllow.textContent = "Autorizar fuentes no verificadas (bajo mi responsabilidad)";
        btnAllow.addEventListener("click", () => {
          actionsBox.remove();
          sendChatMessage(res.consulta_web_original || msg, {
            ...payloadChat,
            mensaje: res.consulta_web_original || msg,
            autorizar_internet: true,
            permitir_fuentes_no_verificadas: true,
          });
        });
        const btnCancel = document.createElement("button");
        btnCancel.type = "button";
        btnCancel.className = "btn btn-ghost btn-xs";
        btnCancel.textContent = "Cancelar";
        btnCancel.addEventListener("click", () => {
          actionsBox.remove();
          showToast("Búsqueda insegura cancelada. Solo fuentes verificadas.", "info");
        });
        actionsBox.appendChild(btnAllow);
        actionsBox.appendChild(btnCancel);
        cardMsg.appendChild(actionsBox);
      }
      if (res.metricas && res.metricas.rag) updateRagInspector(res.metricas.rag);
      if (res.hechos_detectados && res.hechos_detectados.length) {
        showToast(`${res.hechos_detectados.length} hecho(s) guardado(s) en memoria`, "ok");
      }
      if (res.redacciones_privacidad > 0) {
        showToast(`Privacidad: ${res.redacciones_privacidad} dato(s) sanitizado(s)`, "info");
      }

      await Promise.all([loadSessions(), loadMemory(), refreshStatus()]);
    } catch (err) {
      if (cardLive) {
        cardLive.remove();
        cardLive = null;
      }
      if (err && err.name === "AbortError") {
        detenidoPorUsuario = true;
        const parcial = (acum || "").trim();
        const txtStop = parcial
          ? `${parcial}\n\n*[Generación detenida por el usuario]*`
          : "*[Generación detenida por el usuario]*";
        appendChatMessage("assistant", txtStop, [], null);
      } else {
        const msgErr =
          err && /failed to fetch/i.test(String(err.message || ""))
            ? "Sin conexión con el servidor web de GuarIdA. Recarga la página."
            : err.message;
        appendChatMessage("assistant", `**[Error de inferencia]:** ${msgErr}`, [], null);
        showToast(msgErr, "err");
      }
    } finally {
      state.sending = false;
      state.chatAbortController = null;
      $("btn-stop-chat")?.classList.add("hidden");
      $("btn-send-chat").title = "Enviar mensaje (o encolar si está generando)";
      if (!detenidoPorUsuario && state.chatQueue && state.chatQueue.length > 0) {
        const siguiente = state.chatQueue.shift();
        renderChatQueue();
        if (siguiente) {
          setTimeout(() => sendChatMessage(siguiente.mensaje, siguiente), 30);
        }
      } else {
        renderChatQueue();
      }
    }
  }

    return {
      appendChatMessage,
      updateRagInspector,
      scrollChatBottom,
      loadMemory,
      startEngine,
      renderChatQueue,
      stopCurrentChat,
      sendChatMessage,
    };
  }

  global.GuarIdAChatUI = { crear };
})(window);
