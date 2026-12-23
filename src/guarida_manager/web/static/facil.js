/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

(() => {
  const $ = (id) => document.getElementById(id);

  let pollTimer = null;
  let selectedGoal = "codigo";

  async function apiGet(url) {
    const res = await fetch(url, { credentials: "same-origin" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Error al consultar el servidor");
    return data;
  }

  async function apiPost(url, body = {}) {
    const res = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "No se pudo completar la acción");
    return data;
  }

  function escapeHtml(txt) {
    return String(txt || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showError(msg) {
    if (!msg) {
      $("error-box").classList.add("hidden");
      return;
    }
    $("error-text").textContent = msg;
    $("error-box").classList.remove("hidden");
  }

  function renderTips(consejos) {
    const container = $("tips-list");
    if (!Array.isArray(consejos) || !consejos.length) {
      container.innerHTML = '<p class="muted">Sin avisos por ahora.</p>';
      return;
    }
    container.innerHTML = consejos
      .map((c) => {
        const lvl = ["ok", "consejo", "aviso"].includes(c.nivel) ? c.nivel : "consejo";
        return `
          <div class="tip-item tip-${lvl}">
            <strong>${escapeHtml(c.titulo)}</strong>
            <p>${escapeHtml(c.detalle)}</p>
          </div>
        `;
      })
      .join("");
  }

  function renderProgress(prog) {
    if (!prog || prog.estado === "inactivo") {
      $("progress-box").classList.add("hidden");
      return;
    }
    if (prog.estado === "en_curso") {
      $("progress-box").classList.remove("hidden");
      $("progress-title").textContent = prog.mensaje_simple || "Trabajando...";
      $("progress-pct").textContent = `${prog.porcentaje || 0}%`;
      $("progress-bar").style.width = `${Math.max(5, Math.min(100, prog.porcentaje || 0))}%`;
      $("progress-tip").textContent = prog.consejo_actual || "";
      return;
    }
    if (prog.estado === "error") {
      $("progress-box").classList.add("hidden");
      showError(prog.error || prog.mensaje_simple || "Error desconocido.");
      return;
    }
    $("progress-box").classList.add("hidden");
  }

  function renderStatus(data) {
    $("pc-summary").textContent = (data.resumen_pc && data.resumen_pc.descripcion_simple) || "Ordenador detectado";
    renderTips(data.consejos || []);
    renderProgress(data.progreso);

    const badge = $("easy-status-badge");
    badge.className = "status-badge";
    if (data.worker_activo) {
      badge.classList.add("status-active");
      badge.textContent = "Servicio encendido";
    } else if (data.estado_general === "listo") {
      badge.classList.add("status-ready");
      badge.textContent = "Listo para usar";
    } else if (data.estado_general === "en_curso") {
      badge.classList.add("status-pending");
      badge.textContent = "Configurando...";
    } else {
      badge.classList.add("status-pending");
      badge.textContent = "Falta configurar";
    }

    const cfgBox = $("configured-summary");
    if (data.modelo_configurado) {
      cfgBox.classList.remove("hidden");
      $("summary-model").textContent = data.modelo_configurado.nombre || data.modelo_configurado.id;
      if (data.opencode && data.opencode.conectado) {
        $("summary-opencode").textContent = "Conectado automáticamente";
      } else if (data.opencode && data.opencode.instalado) {
        $("summary-opencode").textContent = "Instalado (pendiente de conectar)";
      } else {
        $("summary-opencode").textContent = "Listo para copiar dirección";
      }
    } else {
      cfgBox.classList.add("hidden");
    }

    $("worker-url").textContent = data.base_url || "http://127.0.0.1:8083/v1";

    const enCurso = data.progreso && data.progreso.estado === "en_curso";
    const listo = data.estado_general === "listo" || data.worker_activo;

    $("setup-controls").classList.toggle("hidden", listo && !enCurso);
    $("ready-controls").classList.toggle("hidden", !listo || enCurso);
    $("btn-auto-setup").disabled = Boolean(enCurso);

    if (listo) {
      $("btn-launch-worker").classList.toggle("hidden", Boolean(data.worker_activo));
      $("btn-stop-worker").classList.toggle("hidden", !data.worker_activo);
    }

    if (enCurso) {
      startPolling();
    } else {
      stopPolling();
    }

    const osCard = $("easy-os-tuning-card");
    const ost = data.os_tuning;
    if (osCard && ost && ost.soportado) {
      osCard.classList.remove("hidden");
      const badgeOs = $("easy-os-tuning-badge");
      const btnApply = $("btn-easy-os-tuning-apply");
      const btnRev = $("btn-easy-os-tuning-revert");
      const bodyOs = $("easy-os-tuning-body");
      const necesitaOpt = Boolean(
        ost.requiere_optimizacion !== undefined ? ost.requiere_optimizacion : ost.tdr_bajo_para_ia
      );
      const planesOk = Boolean(ost.planes_energia_configurados);
      if (necesitaOpt) {
        badgeOs.className = "status-badge status-pending";
        badgeOs.textContent = ost.tdr_bajo_para_ia
          ? `TdrDelay=${ost.tdr_delay_s}s`
          : "Faltan planes térmicos";
        btnApply.classList.remove("hidden");
        btnRev.classList.add("hidden");
        bodyOs.classList.remove("hidden");
      } else {
        badgeOs.className = "status-badge status-ready";
        badgeOs.textContent = planesOk
          ? `Optimizado (${ost.tdr_delay_s}s · Turbo/Frío)`
          : `Optimizado (${ost.tdr_delay_s}s)`;
        btnApply.classList.add("hidden");
        btnRev.classList.remove("hidden");
        bodyOs.classList.add("hidden");
      }
    } else if (osCard) {
      osCard.classList.add("hidden");
    }
  }

  function startPolling() {
    if (pollTimer) return;
    pollTimer = setInterval(async () => {
      try {
        const prog = await apiGet("/api/easy/progress");
        renderProgress(prog);
        if (prog.estado !== "en_curso") {
          stopPolling();
          await refreshStatus();
        }
      } catch (_) {
        // Ignorar errores transitorios durante sondeo
      }
    }, 700);
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  async function refreshStatus() {
    try {
      const data = await apiGet("/api/easy/status");
      renderStatus(data);
    } catch (err) {
      showError(err.message);
    }
  }

  function setGoal(goal) {
    selectedGoal = goal === "redaccion" ? "redaccion" : "codigo";
    document.querySelectorAll(".goal-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.goal === selectedGoal);
    });
    const isRedaccion = selectedGoal === "redaccion";
    $("opencode-check-row").classList.toggle("hidden", isRedaccion);
    $("goal-helper-note").textContent = isRedaccion
      ? "GuarIdA elige un modelo escritor, ajusta automáticamente la temperatura para sonar humano y activa la memoria por capítulos para libros de 300+ páginas."
      : "No tienes que elegir modelos ni ajustar nada: GuarIdA lo descarga, lo prueba y guarda la mejor configuración para tu PC.";
  }

  async function runAutoSetup() {
    showError("");
    $("btn-auto-setup").disabled = true;
    try {
      await apiPost("/api/easy/auto-setup", {
        objetivo: selectedGoal,
        sincronizar_opencode: selectedGoal === "codigo" && Boolean($("chk-auto-opencode").checked),
        async: true,
      });
      await refreshStatus();
      startPolling();
    } catch (err) {
      $("btn-auto-setup").disabled = false;
      showError(err.message);
    }
  }

  document.querySelectorAll(".goal-btn").forEach((btn) => {
    btn.addEventListener("click", () => setGoal(btn.dataset.goal));
  });

  $("btn-refresh").addEventListener("click", refreshStatus);
  $("btn-auto-setup").addEventListener("click", runAutoSetup);

  $("btn-reconfigure").addEventListener("click", async () => {
    $("ready-controls").classList.add("hidden");
    $("setup-controls").classList.remove("hidden");
    await runAutoSetup();
  });

  $("btn-launch-worker").addEventListener("click", async () => {
    showError("");
    $("btn-launch-worker").disabled = true;
    try {
      await apiPost("/api/easy/launch-worker", {});
      await refreshStatus();
    } catch (err) {
      showError(err.message);
    } finally {
      $("btn-launch-worker").disabled = false;
    }
  });

  $("btn-stop-worker").addEventListener("click", async () => {
    showError("");
    $("btn-stop-worker").disabled = true;
    try {
      await apiPost("/api/easy/stop-worker", {});
      await refreshStatus();
    } catch (err) {
      showError(err.message);
    } finally {
      $("btn-stop-worker").disabled = false;
    }
  });

  $("btn-connect-opencode").addEventListener("click", async () => {
    showError("");
    try {
      await apiPost("/api/easy/connect-opencode", {});
      await refreshStatus();
    } catch (err) {
      showError(err.message);
    }
  });

  $("btn-copy-url").addEventListener("click", async () => {
    const url = $("worker-url").textContent.trim();
    try {
      await navigator.clipboard.writeText(url);
      $("btn-copy-url").textContent = "¡Copiada!";
      setTimeout(() => {
        $("btn-copy-url").textContent = "Copiar dirección";
      }, 1800);
    } catch (_) {
      showError(`Copia manualmente esta dirección: ${url}`);
    }
  });

  $("btn-easy-os-tuning-apply")?.addEventListener("click", async () => {
    showError("");
    const btn = $("btn-easy-os-tuning-apply");
    const msg = $("easy-os-tuning-msg");
    btn.disabled = true;
    try {
      const res = await apiPost("/api/easy/os-tuning/apply", {});
      if (msg) {
        msg.textContent = res.requiere_reinicio
          ? "Optimización aplicada para todos los usuarios. Reinicia Windows una vez para activar TdrDelay=30s."
          : "Optimización aplicada.";
        msg.classList.remove("hidden");
      }
      await refreshStatus();
    } catch (err) {
      showError(err.message);
    } finally {
      btn.disabled = false;
    }
  });

  $("btn-easy-os-tuning-revert")?.addEventListener("click", async () => {
    showError("");
    const btn = $("btn-easy-os-tuning-revert");
    const msg = $("easy-os-tuning-msg");
    btn.disabled = true;
    try {
      await apiPost("/api/easy/os-tuning/revert", {});
      if (msg) {
        msg.textContent = "Configuración revertida. Reinicia Windows para aplicar los valores originales.";
        msg.classList.remove("hidden");
      }
      await refreshStatus();
    } catch (err) {
      showError(err.message);
    } finally {
      btn.disabled = false;
    }
  });

  refreshStatus();
})();
