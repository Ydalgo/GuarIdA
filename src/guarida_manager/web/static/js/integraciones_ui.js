/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de integraciones: Agentes, Coordinador CPU, OpenCode, Tunel, Temporales, Worker, OAuth y Lineas Rojas. */

(function (global) {
  "use strict";

  function crear(ctx) {
    const { $, api, esc, escapeHtml, showToast, state } = ctx;
    const escHtml = typeof escapeHtml === "function" ? escapeHtml : esc;

    function renderTunnelInfo(st) {
      const box = $("tunnel-info-box");
      const urlEl = $("tunnel-url-text");
      const tokEl = $("tunnel-token-text");
      if (!box) return;
      if (st && st.activo && st.url_publica) {
        if (urlEl) urlEl.textContent = st.url_publica;
        if (tokEl) tokEl.textContent = st.token_acceso || "--";
        box.classList.remove("hidden");
      } else {
        box.classList.add("hidden");
      }
    }

    async function refreshMultiAgentStatus() {
      const badge = $("agent-orchestrator-badge");
      if (!badge) return;
      try {
        const st = await api("/api/agents/status");
        badge.textContent = st.git_disponible ? "Git Worktree Listo" : "Modo Sandbox Aislado";
      } catch (_) {}
    }

    async function runMultiAgentCycle() {
      const btn = $("btn-run-multiagent");
      const out = $("agent-orchestrator-result");
      const tarea = ($("agent-task-input")?.value || "").trim();
      if (!tarea) {
        showToast("Describe primero una tarea para el Orquestador Multi-Agente.", "info");
        return;
      }
      if (btn) btn.disabled = true;
      try {
        const res = await api("/api/agents/run", {
          method: "POST",
          body: JSON.stringify({
            tarea,
            proyecto_id: state.activeProjectId || null,
          }),
        });
        if (out) {
          out.innerHTML = `<strong>${esc(res.estado)}</strong> (${res.iteraciones} iter.) · Archivos: <code>${esc((res.archivos_modificados || []).join(", ") || "ninguno")}</code><br/><span>${esc(res.motivo_final || "")}</span>`;
        }
        showToast(`Orquestador: ${res.estado}`, res.exito ? "ok" : "err");
      } catch (err) {
        showToast(err.message, "err");
      } finally {
        if (btn) btn.disabled = false;
      }
    }

    async function refreshCoordinadorStatus() {
      const badge = $("coord-cpu-badge");
      const info = $("coord-cpu-info");
      if (!badge) return;
      try {
        const st = await api("/api/coordinador/status");
        badge.textContent = st.disponible
          ? `${st.modelo_coordinador_id || "llm.asm"} · CPU`
          : "Sin modelo sub-1B en disco";
        if (info) {
          info.innerHTML = `Backend: <code>${esc(st.backend)}</code> · Puerto CPU: <code>${st.puerto_cpu}</code> · VRAM libre especialista: <strong>${st.vram_especialista_libre_pct}%</strong>`;
        }
      } catch (_) {}
    }

    async function probarEnrutamientoCoordinador() {
      const inp = $("coord-test-input");
      const out = $("coord-test-result");
      const consulta = (inp?.value || "").trim();
      if (!consulta) {
        showToast("Escribe una consulta de prueba para enrutar.", "info");
        return;
      }
      try {
        const res = await api("/api/coordinador/route", {
          method: "POST",
          body: JSON.stringify({
            consulta,
            proyecto_id: state.activeProjectId || null,
          }),
        });
        const d = res.decision || {};
        if (out) {
          out.innerHTML = `Destino: <strong>${esc(d.destino)}</strong> (${esc(d.rol_objetivo)}) · GPU: <strong>${d.requiere_gpu ? "Sí" : "No (CPU puro)"}</strong> — ${esc(d.motivo)}`;
        }
      } catch (err) {
        showToast(err.message, "err");
      }
    }

    async function refreshOpenCodeStatus() {
      const badge = $("opencode-status-badge");
      const box = $("opencode-result-box");
      if (!badge) return;
      try {
        const qs = state.activeProjectId
          ? `?proyecto_id=${encodeURIComponent(state.activeProjectId)}`
          : "";
        const st = await api(`/api/opencode/status${qs}`);
        badge.textContent = st.instalado
          ? `Detectado (${st.version || st.esquema_detectado})`
          : `Listo para generar (${st.esquema_detectado})`;
        if (box) {
          const modeloTxt = st.modelo_guarida_activo ? `guarida/${st.modelo_guarida_activo}` : "ningún modelo generativo descargado";
          const actualTxt = st.modelo_actual_config ? ` · Configurado ahora: ${st.modelo_actual_config}` : "";
          box.innerHTML = `Endpoint: <code>${esc(st.base_url || "")}</code> · Modelo objetivo: <code>${esc(modeloTxt)}</code>${esc(actualTxt)}`;
        }
      } catch (_) {}
    }

    async function syncOpenCode() {
      const btn = $("btn-sync-opencode");
      const box = $("opencode-result-box");
      const destino = $("opencode-target")?.value || "global";
      const schemaSel = $("opencode-schema")?.value || "auto";
      if (btn) btn.disabled = true;
      try {
        const res = await api("/api/opencode/sync", {
          method: "POST",
          body: JSON.stringify({
            destino,
            proyecto_id: state.activeProjectId || null,
            modelo_id: $("pair-select")?.value || null,
            version_esquema: schemaSel === "auto" ? null : schemaSel,
          }),
        });
        showToast(`OpenCode sincronizado -> ${res.modelo_opencode}`, "ok");
        if (box) {
          box.innerHTML = `<strong>Sincronizado (${esc(res.esquema)}):</strong> <code>${esc(res.modelo_opencode)}</code> en <code>${esc(res.ruta_config)}</code>`;
        }
        await refreshOpenCodeStatus();
      } catch (err) {
        showToast(err.message, "err");
      } finally {
        if (btn) btn.disabled = false;
      }
    }

    async function refreshTunnelStatus() {
      const btn = $("btn-tunnel-toggle");
      const lbl = $("tunnel-status-label");
      if (!btn || !lbl) return;
      try {
        const st = await api("/api/tunnel/status");
        lbl.textContent = st.activo ? "ON" : "OFF";
        btn.title = st.activo ? `Túnel activo: ${st.url_publica}` : "Abrir o cerrar túnel HTTPS (cloudflared)";
        renderTunnelInfo(st);
      } catch (_) {}
    }

    async function toggleTunnel() {
      const btn = $("btn-tunnel-toggle");
      const lbl = $("tunnel-status-label");
      btn.disabled = true;
      try {
        const st = await api("/api/tunnel/status");
        if (st.activo) {
          await api("/api/tunnel/stop", { method: "POST", body: "{}" });
          lbl.textContent = "OFF";
          renderTunnelInfo({ activo: false });
          showToast("Acceso remoto cerrado.", "info");
        } else {
          showToast("Abriendo túnel HTTPS cifrado...", "info");
          const info = await api("/api/tunnel/start", { method: "POST", body: "{}" });
          lbl.textContent = "ON";
          renderTunnelInfo({ activo: true, url_publica: info.url_publica, token_acceso: info.token_acceso });
          showToast("Túnel HTTPS abierto.", "ok");
        }
      } catch (err) {
        showToast(err.message, "err");
      } finally {
        btn.disabled = false;
      }
    }

    async function escanearTemporalesUI() {
      const el = $("phase6-temp-summary");
      if (!el) return;
      const incluirLogs = Boolean($("chk-temp-incluir-logs")?.checked);
      el.textContent = "Escaneando temporales seguros...";
      try {
        const res = await api(`/api/system/temp-cleanup?incluir_logs=${incluirLogs ? "1" : "0"}`);
        const items = (res.elementos || []).slice(0, 6).map((x) => `${x.relativa} (${x.edad_horas}h)`).join(", ");
        el.textContent = res.total_archivos > 0
          ? `Encontrados ${res.total_archivos} archivo(s) recuperables (${res.mb_recuperables} MB): ${items}${res.total_archivos > 6 ? "..." : ""}`
          : "No hay archivos temporales pendientes de limpieza.";
      } catch (err) {
        el.textContent = `Error al escanear temporales: ${err.message}`;
      }
    }

    async function limpiarTemporalesUI() {
      const el = $("phase6-temp-summary");
      const incluirLogs = Boolean($("chk-temp-incluir-logs")?.checked);
      try {
        const res = await api("/api/system/temp-cleanup", {
          method: "POST",
          body: JSON.stringify({ incluir_logs: incluirLogs, dry_run: false }),
        });
        if (el) {
          el.textContent = `Limpieza completada: ${res.eliminados} archivo(s) eliminados (${res.mb_liberados} MB liberados).`;
        }
        showToast(`Temporales limpiados (${res.mb_liberados} MB liberados).`, "ok");
      } catch (err) {
        if (el) el.textContent = `Error en limpieza: ${err.message}`;
        showToast(err.message, "error");
      }
    }

    async function cargarEstadoWorkerUI() {
      const badge = $("worker-health-badge");
      const summary = $("worker-status-summary");
      const listEl = $("worker-tasks-list");
      if (!badge || !summary) return;
      try {
        const [health, metrics, tasks] = await Promise.all([
          api("/api/worker/health"),
          api("/api/worker/metrics"),
          api("/api/worker/tasks?limit=5"),
        ]);
        badge.textContent = health.ok ? "Worker Activo" : "Worker Degradado";
        badge.className = `badge ${health.ok ? "badge-emerald" : "badge-rose"}`;
        const m = metrics.metricas || metrics;
        summary.textContent = `Tareas completadas: ${m.completadas ?? 0} · Ahorro estimado: ${m.ahorro_tokens_estimado ?? 0} tok · Caché hits: ${m.cache_hits ?? 0}`;
        if (listEl) {
          const items = tasks.tareas || [];
          listEl.innerHTML = items.length
            ? items.map((t) => `<div>• <code>${escHtml(t.capability || t.tipo || "")}</code> — ${escHtml(t.estado || "")}</div>`).join("")
            : "Sin tareas recientes en la cola del Worker.";
        }
      } catch (err) {
        badge.textContent = "Worker No Disponible";
        badge.className = "badge badge-rose";
        summary.textContent = err.message;
      }
    }

    async function encolarTareaWorkerUI() {
      const cap = $("worker-capability-select")?.value || "check_git_changes";
      const raw = ($("worker-task-input")?.value || "").trim();
      let payload = {};
      if (raw.startsWith("{")) {
        try {
          payload = JSON.parse(raw);
        } catch (_e) {
          payload = { texto: raw };
        }
      } else if (raw) {
        payload = { texto: raw, ruta: raw };
      }
      try {
        const res = await api("/api/worker/tasks", {
          method: "POST",
          body: JSON.stringify({ capability: cap, payload, priority: 2 }),
        });
        showToast(`Tarea ${res.task_id || cap} encolada en Local Worker.`, "ok");
        await cargarEstadoWorkerUI();
      } catch (err) {
        showToast(err.message, "error");
      }
    }

    async function cargarEstadoOAuthUI() {
      const badge = $("oauth-status-badge");
      const summary = $("oauth-status-summary");
      if (!badge || !summary) return;
      try {
        const res = await api("/api/oauth/status");
        const provs = res.proveedores || {};
        const conectados = Object.entries(provs).filter(([, v]) => v.conectado).map(([k]) => k);
        badge.textContent = conectados.length ? `Conectado (${conectados.join(", ")})` : "Sin cuentas conectadas";
        badge.className = `badge ${conectados.length ? "badge-emerald" : "badge-indigo"}`;
        summary.textContent = Object.entries(provs)
          .map(([k, v]) => `${k}: ${v.conectado ? (v.expirado ? "expirado" : "activo") : "desconectado"}`)
          .join(" · ");
      } catch (err) {
        badge.textContent = "Error OAuth";
        summary.textContent = err.message;
      }
    }

    async function iniciarOAuthUI() {
      const prov = $("oauth-provider-select")?.value || "google";
      const clientId = ($("oauth-client-id-input")?.value || "").trim();
      if (!clientId) {
        showToast("Introduce el Client ID OAuth2 antes de conectar.", "error");
        return;
      }
      try {
        const redirectUri = `${window.location.origin}/api/oauth/callback`;
        const res = await api("/api/oauth/start", {
          method: "POST",
          body: JSON.stringify({ proveedor: prov, client_id: clientId, redirect_uri: redirectUri }),
        });
        if (res.auth_url) {
          window.open(res.auth_url, "_blank", "noopener");
          showToast("Ventana OAuth2 abierta. Completa el inicio de sesión.", "ok");
        }
      } catch (err) {
        showToast(err.message, "error");
      }
    }

    async function refrescarOAuthUI() {
      const prov = $("oauth-provider-select")?.value || "google";
      try {
        await api("/api/oauth/refresh", { method: "POST", body: JSON.stringify({ proveedor: prov }) });
        showToast(`Token de ${prov} refrescado.`, "ok");
        await cargarEstadoOAuthUI();
      } catch (err) {
        showToast(err.message, "error");
      }
    }

    async function cargarLineasRojasUI() {
      const listEl = $("phase7-red-lines-list");
      const kwEl = $("red-lines-keywords-input");
      if (!listEl) return;
      try {
        const res = await api("/api/security/red-lines");
        const cat = res.catalogo || [];
        listEl.innerHTML = cat.map((item) => `
          <label class="mini-card" style="display:flex;align-items:flex-start;gap:8px;cursor:pointer;padding:8px;">
            <input type="checkbox" class="chk-red-line" value="${escHtml(item.id)}" ${item.activa ? "checked" : ""} />
            <div>
              <strong>${escHtml(item.titulo)}</strong>
              <div class="muted-text" style="font-size:11.5px;">${escHtml(item.descripcion)}</div>
            </div>
          </label>
        `).join("");
        if (kwEl) kwEl.value = (res.palabras_prohibidas || []).join(", ");
      } catch (_err) {
        listEl.textContent = "No se pudieron cargar las Líneas Rojas.";
      }
    }

    async function guardarLineasRojasUI() {
      const activas = Array.from(document.querySelectorAll(".chk-red-line:checked")).map((el) => el.value);
      const kwRaw = $("red-lines-keywords-input")?.value || "";
      const palabras_prohibidas = kwRaw.split(",").map((s) => s.trim()).filter(Boolean);
      try {
        await api("/api/security/red-lines", {
          method: "POST",
          body: JSON.stringify({ activas, palabras_prohibidas, actor: "usuario" }),
        });
        showToast("Líneas Rojas guardadas y activas.", "ok");
      } catch (err) {
        showToast(err.message, "error");
      }
    }

    return {
      renderTunnelInfo,
      refreshMultiAgentStatus,
      runMultiAgentCycle,
      refreshCoordinadorStatus,
      probarEnrutamientoCoordinador,
      refreshOpenCodeStatus,
      syncOpenCode,
      refreshTunnelStatus,
      toggleTunnel,
      escanearTemporalesUI,
      limpiarTemporalesUI,
      cargarEstadoWorkerUI,
      encolarTareaWorkerUI,
      cargarEstadoOAuthUI,
      iniciarOAuthUI,
      refrescarOAuthUI,
      cargarLineasRojasUI,
      guardarLineasRojasUI,
    };
  }

  global.GuarIdAIntegracionesUI = { crear };
})(window);
