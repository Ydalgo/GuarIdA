/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de integraciones: Agentes, Coordinador CPU, OpenCode, Tunel, Temporales, Worker, OAuth y Lineas Rojas. */

(function (global) {
  "use strict";

  function renderTunnelInfo($, st) {
    const box = $("tunnel-info-box"), urlEl = $("tunnel-url-text"), tokEl = $("tunnel-token-text");
    if (!box) return;
    if (st && st.activo && st.url_publica) {
      if (urlEl) urlEl.textContent = st.url_publica;
      if (tokEl) tokEl.textContent = st.token_acceso || "--";
      box.classList.remove("hidden");
    } else {
      box.classList.add("hidden");
    }
  }

  async function refreshMultiAgentStatus($, sistemaApi) {
    const badge = $("agent-orchestrator-badge");
    if (!badge) return;
    try {
      const st = await sistemaApi.getAgentsStatus();
      badge.textContent = st.git_disponible ? "Git Worktree Listo" : "Modo Sandbox Aislado";
    } catch (_) {}
  }

  async function runMultiAgentCycle(ctx, sistemaApi) {
    const { $, esc, showToast, state } = ctx;
    const btn = $("btn-run-multiagent"), out = $("agent-orchestrator-result"), tarea = ($("agent-task-input")?.value || "").trim();
    if (!tarea) { showToast("Describe primero una tarea para el Orquestador Multi-Agente.", "info"); return; }
    if (btn) btn.disabled = true;
    try {
      const res = await sistemaApi.runAgents({ tarea, proyecto_id: state.activeProjectId || null });
      if (out) out.innerHTML = `<strong>${esc(res.estado)}</strong> (${res.iteraciones} iter.) · Archivos: <code>${esc((res.archivos_modificados || []).join(", ") || "ninguno")}</code><br/><span>${esc(res.motivo_final || "")}</span>`;
      showToast(`Orquestador: ${res.estado}`, res.exito ? "ok" : "err");
    } catch (err) { showToast(err.message, "err"); }
    finally { if (btn) btn.disabled = false; }
  }

  async function refreshCoordinadorStatus($, esc, sistemaApi) {
    const badge = $("coord-cpu-badge"), info = $("coord-cpu-info");
    if (!badge) return;
    try {
      const st = await sistemaApi.getCoordinatorStatus();
      badge.textContent = st.disponible ? `${st.modelo_coordinador_id || "llm.asm"} · CPU` : "Sin modelo sub-1B en disco";
      if (info) info.innerHTML = `Backend: <code>${esc(st.backend)}</code> · Puerto CPU: <code>${st.puerto_cpu}</code> · VRAM libre especialista: <strong>${st.vram_especialista_libre_pct}%</strong>`;
    } catch (_) {}
  }

  async function probarEnrutamientoCoordinador(ctx, sistemaApi) {
    const { $, esc, showToast, state } = ctx;
    const consulta = ($("coord-test-input")?.value || "").trim(), out = $("coord-test-result");
    if (!consulta) { showToast("Escribe una consulta de prueba para enrutar.", "info"); return; }
    try {
      const res = await sistemaApi.routeCoordinator({ consulta, proyecto_id: state.activeProjectId || null });
      const d = res.decision || {};
      if (out) out.innerHTML = `Destino: <strong>${esc(d.destino)}</strong> (${esc(d.rol_objetivo)}) · GPU: <strong>${d.requiere_gpu ? "Sí" : "No (CPU puro)"}</strong> — ${esc(d.motivo)}`;
    } catch (err) { showToast(err.message, "err"); }
  }

  async function refreshOpenCodeStatus(ctx, sistemaApi) {
    const { $, esc, state } = ctx;
    const badge = $("opencode-status-badge"), box = $("opencode-result-box");
    if (!badge) return;
    try {
      const st = await sistemaApi.getOpenCodeStatus(state.activeProjectId || null);
      badge.textContent = st.instalado ? `Detectado (${st.version || st.esquema_detectado})` : `Listo para generar (${st.esquema_detectado})`;
      if (box) {
        const modeloTxt = st.modelo_guarida_activo ? `guarida/${st.modelo_guarida_activo}` : "ningún modelo generativo descargado";
        box.innerHTML = `Endpoint: <code>${esc(st.base_url || "")}</code> · Modelo objetivo: <code>${esc(modeloTxt)}</code>${st.modelo_actual_config ? ` · Configurado ahora: ${esc(st.modelo_actual_config)}` : ""}`;
      }
    } catch (_) {}
  }

  async function syncOpenCode(ctx, sistemaApi) {
    const { $, esc, showToast, state } = ctx;
    const btn = $("btn-sync-opencode"), box = $("opencode-result-box");
    const destino = $("opencode-target")?.value || "global", schemaSel = $("opencode-schema")?.value || "auto";
    if (btn) btn.disabled = true;
    try {
      const res = await sistemaApi.syncOpenCode({ destino, proyecto_id: state.activeProjectId || null, modelo_id: $("pair-select")?.value || null, version_esquema: schemaSel === "auto" ? null : schemaSel });
      showToast(`OpenCode sincronizado -> ${res.modelo_opencode}`, "ok");
      if (box) box.innerHTML = `<strong>Sincronizado (${esc(res.esquema)}):</strong> <code>${esc(res.modelo_opencode)}</code> en <code>${esc(res.ruta_config)}</code>`;
      await refreshOpenCodeStatus(ctx, sistemaApi);
    } catch (err) { showToast(err.message, "err"); }
    finally { if (btn) btn.disabled = false; }
  }

  async function refreshTunnelStatus($, sistemaApi) {
    const btn = $("btn-tunnel-toggle"), lbl = $("tunnel-status-label");
    if (!btn || !lbl) return;
    try {
      const st = await sistemaApi.getTunnelStatus();
      lbl.textContent = st.activo ? "ON" : "OFF";
      btn.title = st.activo ? `Túnel activo: ${st.url_publica}` : "Abrir o cerrar túnel HTTPS (cloudflared)";
      renderTunnelInfo($, st);
    } catch (_) {}
  }

  async function toggleTunnel($, showToast, sistemaApi) {
    const btn = $("btn-tunnel-toggle"), lbl = $("tunnel-status-label");
    btn.disabled = true;
    try {
      const st = await sistemaApi.getTunnelStatus();
      if (st.activo) {
        await sistemaApi.stopTunnel();
        lbl.textContent = "OFF"; renderTunnelInfo($, { activo: false });
        showToast("Acceso remoto cerrado.", "info");
      } else {
        showToast("Abriendo túnel HTTPS cifrado...", "info");
        const info = await sistemaApi.startTunnel();
        lbl.textContent = "ON"; renderTunnelInfo($, { activo: true, url_publica: info.url_publica, token_acceso: info.token_acceso });
        showToast("Túnel HTTPS abierto.", "ok");
      }
    } catch (err) { showToast(err.message, "err"); }
    finally { btn.disabled = false; }
  }

  async function escanearTemporalesUI($, sistemaApi) {
    const el = $("phase6-temp-summary");
    if (!el) return;
    el.textContent = "Escaneando temporales seguros...";
    try {
      const res = await sistemaApi.scanTempFiles(Boolean($("chk-temp-incluir-logs")?.checked));
      const items = (res.elementos || []).slice(0, 6).map((x) => `${x.relativa} (${x.edad_horas}h)`).join(", ");
      el.textContent = res.total_archivos > 0 ? `Encontrados ${res.total_archivos} archivo(s) recuperables (${res.mb_recuperables} MB): ${items}${res.total_archivos > 6 ? "..." : ""}` : "No hay archivos temporales pendientes de limpieza.";
    } catch (err) { el.textContent = `Error al escanear temporales: ${err.message}`; }
  }

  async function limpiarTemporalesUI($, showToast, sistemaApi) {
    const el = $("phase6-temp-summary");
    try {
      const res = await sistemaApi.cleanTempFiles(Boolean($("chk-temp-incluir-logs")?.checked));
      if (el) el.textContent = `Limpieza completada: ${res.eliminados} archivo(s) eliminados (${res.mb_liberados} MB liberados).`;
      showToast(`Temporales limpiados (${res.mb_liberados} MB liberados).`, "ok");
    } catch (err) {
      if (el) el.textContent = `Error en limpieza: ${err.message}`;
      showToast(err.message, "error");
    }
  }

  async function cargarEstadoWorkerUI($, escHtml, sistemaApi) {
    const badge = $("worker-health-badge"), summary = $("worker-status-summary"), listEl = $("worker-tasks-list");
    if (!badge || !summary) return;
    try {
      const [health, metrics, tasks] = await Promise.all([sistemaApi.getWorkerHealth(), sistemaApi.getWorkerMetrics(), sistemaApi.getWorkerTasks(5)]);
      badge.textContent = health.ok ? "Worker Activo" : "Worker Degradado";
      badge.className = `badge ${health.ok ? "badge-emerald" : "badge-rose"}`;
      const m = metrics.metricas || metrics;
      summary.textContent = `Tareas completadas: ${m.completadas ?? 0} · Ahorro estimado: ${m.ahorro_tokens_estimado ?? 0} tok · Caché hits: ${m.cache_hits ?? 0}`;
      if (listEl) {
        const items = tasks.tareas || [];
        listEl.innerHTML = items.length ? items.map((t) => `<div>• <code>${escHtml(t.capability || t.tipo || "")}</code> — ${escHtml(t.estado || "")}</div>`).join("") : "Sin tareas recientes en la cola del Worker.";
      }
    } catch (err) {
      badge.textContent = "Worker No Disponible"; badge.className = "badge badge-rose"; summary.textContent = err.message;
    }
  }

  async function encolarTareaWorkerUI($, escHtml, showToast, sistemaApi) {
    const cap = $("worker-capability-select")?.value || "check_git_changes", raw = ($("worker-task-input")?.value || "").trim();
    let payload = raw ? { texto: raw, ruta: raw } : {};
    if (raw.startsWith("{")) { try { payload = JSON.parse(raw); } catch (_) { payload = { texto: raw }; } }
    try {
      const res = await sistemaApi.enqueueWorkerTask({ capability: cap, payload, priority: 2 });
      showToast(`Tarea ${res.task_id || cap} encolada en Local Worker.`, "ok");
      await cargarEstadoWorkerUI($, escHtml, sistemaApi);
    } catch (err) { showToast(err.message, "error"); }
  }

  async function cargarEstadoOAuthUI($, sistemaApi) {
    const badge = $("oauth-status-badge"), summary = $("oauth-status-summary");
    if (!badge || !summary) return;
    try {
      const provs = (await sistemaApi.getOAuthStatus()).proveedores || {};
      const conectados = Object.entries(provs).filter(([, v]) => v.conectado).map(([k]) => k);
      badge.textContent = conectados.length ? `Conectado (${conectados.join(", ")})` : "Sin cuentas conectadas";
      badge.className = `badge ${conectados.length ? "badge-emerald" : "badge-indigo"}`;
      summary.textContent = Object.entries(provs).map(([k, v]) => `${k}: ${v.conectado ? (v.expirado ? "expirado" : "activo") : "desconectado"}`).join(" · ");
    } catch (err) { badge.textContent = "Error OAuth"; summary.textContent = err.message; }
  }

  async function iniciarOAuthUI($, showToast, sistemaApi) {
    const prov = $("oauth-provider-select")?.value || "google", clientId = ($("oauth-client-id-input")?.value || "").trim();
    if (!clientId) { showToast("Introduce el Client ID OAuth2 antes de conectar.", "error"); return; }
    try {
      const res = await sistemaApi.startOAuth({ proveedor: prov, client_id: clientId, redirect_uri: `${window.location.origin}/api/oauth/callback` });
      if (res.auth_url) { window.open(res.auth_url, "_blank", "noopener"); showToast("Ventana OAuth2 abierta. Completa el inicio de sesión.", "ok"); }
    } catch (err) { showToast(err.message, "error"); }
  }

  async function refrescarOAuthUI($, showToast, sistemaApi) {
    const prov = $("oauth-provider-select")?.value || "google";
    try {
      await sistemaApi.refreshOAuth(prov);
      showToast(`Token de ${prov} refrescado.`, "ok");
      await cargarEstadoOAuthUI($, sistemaApi);
    } catch (err) { showToast(err.message, "error"); }
  }

  async function cargarLineasRojasUI($, escHtml, sistemaApi) {
    const listEl = $("phase7-red-lines-list"), kwEl = $("red-lines-keywords-input");
    if (!listEl) return;
    try {
      const res = await sistemaApi.getRedLines();
      listEl.innerHTML = (res.catalogo || []).map((item) => `<label class="mini-card" style="display:flex;align-items:flex-start;gap:8px;cursor:pointer;padding:8px;"><input type="checkbox" class="chk-red-line" value="${escHtml(item.id)}" ${item.activa ? "checked" : ""} /><div><strong>${escHtml(item.titulo)}</strong><div class="muted-text" style="font-size:11.5px;">${escHtml(item.descripcion)}</div></div></label>`).join("");
      if (kwEl) kwEl.value = (res.palabras_prohibidas || []).join(", ");
    } catch (_) { listEl.textContent = "No se pudieron cargar las Líneas Rojas."; }
  }

  async function guardarLineasRojasUI($, showToast, sistemaApi) {
    const activas = Array.from(document.querySelectorAll(".chk-red-line:checked")).map((el) => el.value);
    const palabras_prohibidas = ($("red-lines-keywords-input")?.value || "").split(",").map((s) => s.trim()).filter(Boolean);
    try {
      await sistemaApi.saveRedLines({ activas, palabras_prohibidas, actor: "usuario" });
      showToast("Líneas Rojas guardadas y activas.", "ok");
    } catch (err) { showToast(err.message, "error"); }
  }

  function crear(ctx) {
    const { $, api, esc, escapeHtml, showToast } = ctx;
    const escHtml = typeof escapeHtml === "function" ? escapeHtml : esc;
    const sistemaApi = ctx.sistemaApi || global.GuarIdASistemaApi.createSistemaApi(api);
    return {
      renderTunnelInfo: (st) => renderTunnelInfo($, st),
      refreshMultiAgentStatus: () => refreshMultiAgentStatus($, sistemaApi),
      runMultiAgentCycle: () => runMultiAgentCycle(ctx, sistemaApi),
      refreshCoordinadorStatus: () => refreshCoordinadorStatus($, esc, sistemaApi),
      probarEnrutamientoCoordinador: () => probarEnrutamientoCoordinador(ctx, sistemaApi),
      refreshOpenCodeStatus: () => refreshOpenCodeStatus(ctx, sistemaApi),
      syncOpenCode: () => syncOpenCode(ctx, sistemaApi),
      refreshTunnelStatus: () => refreshTunnelStatus($, sistemaApi),
      toggleTunnel: () => toggleTunnel($, showToast, sistemaApi),
      escanearTemporalesUI: () => escanearTemporalesUI($, sistemaApi),
      limpiarTemporalesUI: () => limpiarTemporalesUI($, showToast, sistemaApi),
      cargarEstadoWorkerUI: () => cargarEstadoWorkerUI($, escHtml, sistemaApi),
      encolarTareaWorkerUI: () => encolarTareaWorkerUI($, escHtml, showToast, sistemaApi),
      cargarEstadoOAuthUI: () => cargarEstadoOAuthUI($, sistemaApi),
      iniciarOAuthUI: () => iniciarOAuthUI($, showToast, sistemaApi),
      refrescarOAuthUI: () => refrescarOAuthUI($, showToast, sistemaApi),
      cargarLineasRojasUI: () => cargarLineasRojasUI($, escHtml, sistemaApi),
      guardarLineasRojasUI: () => guardarLineasRojasUI($, showToast, sistemaApi),
    };
  }

  global.GuarIdAIntegracionesUI = { crear };
})(window);
