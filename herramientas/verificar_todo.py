# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Bateria unificada de verificacion automatica de GuarIdA (Fase U0 / IDEA-102).

Uso:
  .\\runtime\\python\\python.exe herramientas\\verificar_todo.py
  .\\runtime\\python\\python.exe herramientas\\verificar_todo.py --full
  .\\runtime\\python\\python.exe herramientas\\verificar_todo.py --skip-tests --json
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
DIR_SRC = RAIZ / "src" / "guarida_manager"
DIR_STATIC = DIR_SRC / "web" / "static"
DIR_HERRAMIENTAS = RAIZ / "herramientas"
DIR_TESTS = RAIZ / "tests"
DIR_DOCS = RAIZ / "docs"

TESTS_HUMO = [
    "test_comun_librerias.py",
    "test_especialidades_metricas.py",
    "test_downloader.py",
    "test_self_updater.py",
    "test_engine.py",
    "test_chat.py",
    "test_apoyo_clinico.py",
    "test_rag_especialidades.py",
    "test_cache.py",
    "test_hardware.py",
]

ENDPOINTS_HUMO = [
    "/",
    "/api/status",
    "/api/config/constantes",
    "/api/models",
    "/api/tools",
    "/api/calibration/progress",
    "/api/downloads/progress",
    "/api/metrics/specialties/catalog",
]

IDS_CRITICOS_HTML = [
    "btn-bunker-toggle-top",
    "btn-toggle-theme",
    "chat-messages",
    "phase4-calibration-banner",
    "phase4-embeddings-grid",
    "phase6-models-thead",
    "toast-container",
    "updates-live-banner",
]

_PATRON_EXCEPT_PASS = re.compile(r"except Exception[^:]*:\s*\r?\n\s*pass\b")
_PATRON_REF_HTML = re.compile(r"""(?:href|src)\s*=\s*["'](/(?:css|js)/[^"'?]+)["']""")
_PATRON_ID_HTML = re.compile(r"""\bid\s*=\s*["']([^"']+)["']""")
_EXT_PROHIBIDAS_GIT = (".db", ".sqlite", ".sqlite3", ".log", ".jsonl", ".pem", ".key")


def _asegurar_sys_path() -> None:
    src_str = str(RAIZ / "src")
    if src_str not in sys.path:
        sys.path.insert(0, src_str)


def check_python_syntax() -> dict[str, Any]:
    t0 = time.perf_counter()
    errores: list[str] = []
    archivos = list(DIR_SRC.rglob("*.py")) + list(DIR_HERRAMIENTAS.rglob("*.py"))
    for p in archivos:
        try:
            py_compile.compile(str(p), doraise=True)
        except py_compile.PyCompileError as exc:
            errores.append(f"{p.relative_to(RAIZ)}: {exc.msg}")
    return {
        "nombre": "python_syntax",
        "ok": not errores,
        "archivos": len(archivos),
        "errores": errores,
        "duracion_s": round(time.perf_counter() - t0, 2),
    }


def check_js_syntax() -> dict[str, Any]:
    t0 = time.perf_counter()
    node = shutil.which("node")
    if not node:
        return {
            "nombre": "js_syntax",
            "ok": True,
            "omitido": True,
            "motivo": "node no encontrado en PATH",
            "duracion_s": 0.0,
        }
    errores: list[str] = []
    archivos = sorted(DIR_STATIC.rglob("*.js"))
    for p in archivos:
        res = subprocess.run([node, "--check", str(p)], capture_output=True, text=True)
        if res.returncode != 0:
            errores.append(f"{p.relative_to(RAIZ)}: {(res.stderr or res.stdout).strip()[:300]}")
    return {
        "nombre": "js_syntax",
        "ok": not errores,
        "archivos": len(archivos),
        "errores": errores,
        "duracion_s": round(time.perf_counter() - t0, 2),
    }


def check_css_integrity() -> dict[str, Any]:
    t0 = time.perf_counter()
    errores: list[str] = []
    archivos = sorted(DIR_STATIC.rglob("*.css"))
    for p in archivos:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        abren = txt.count("{")
        cierran = txt.count("}")
        if abren != cierran:
            errores.append(f"{p.relative_to(RAIZ)}: llaves desbalanceadas ({abren} '{{' vs {cierran} '}}')")
    return {
        "nombre": "css_integrity",
        "ok": not errores,
        "archivos": len(archivos),
        "errores": errores,
        "duracion_s": round(time.perf_counter() - t0, 2),
    }


def check_html_integrity() -> dict[str, Any]:
    t0 = time.perf_counter()
    errores: list[str] = []
    avisos: list[str] = []
    htmls = [DIR_STATIC / "index.html", DIR_STATIC / "facil.html"]
    refs_total = 0
    for h in htmls:
        if not h.is_file():
            errores.append(f"No existe {h.relative_to(RAIZ)}")
            continue
        txt = h.read_text(encoding="utf-8", errors="ignore")
        for ref in _PATRON_REF_HTML.findall(txt):
            refs_total += 1
            destino = DIR_STATIC / ref.lstrip("/")
            if not destino.is_file():
                errores.append(f"{h.name}: referencia rota '{ref}'")
        ids = collections.Counter(_PATRON_ID_HTML.findall(txt))
        dups = {k: v for k, v in ids.items() if v > 1}
        if dups:
            avisos.append(f"{h.name}: IDs duplicados {dups}")
        if h.name == "index.html":
            for cid in IDS_CRITICOS_HTML:
                if cid not in ids:
                    errores.append(f"index.html: falta ID critico requerido por UI '{cid}'")
    return {
        "nombre": "html_integrity",
        "ok": not errores,
        "referencias_verificadas": refs_total,
        "errores": errores,
        "avisos": avisos,
        "duracion_s": round(time.perf_counter() - t0, 2),
    }


def check_js_runtime() -> dict[str, Any]:
    """Ejecuta pruebas funcionales reales de arranque y renderizado sobre los modulos JS en Node."""
    t0 = time.perf_counter()
    node = shutil.which("node")
    if not node:
        return {
            "nombre": "js_runtime",
            "ok": True,
            "omitido": True,
            "motivo": "node no encontrado en PATH",
            "duracion_s": 0.0,
        }
    script = r"""
const path = require("path");
const base = process.argv[1];
global.window = {};
global.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} };
global.document = {
  getElementById: () => null,
  querySelector: () => null,
  querySelectorAll: () => [],
  createElement: () => ({ className: "", textContent: "", innerHTML: "", dataset: {}, style: {}, appendChild() {}, addEventListener() {}, classList: { add() {}, remove() {}, toggle() {} } }),
};

const req = (rel) => require(path.join(base, rel));
for (const core of ["events.js", "actions.js"]) {
  req(path.join("js", "core", core));
}
req(path.join("js", "services", "modelos_api.js"));
req(path.join("js", "services", "proyectos_api.js"));
req(path.join("js", "services", "sistema_api.js"));
req(path.join("js", "domain", "afinamiento_reglas.js"));
for (const lib of ["config_ui.js", "formato.js", "markdown.js", "dom.js", "api_ui.js", "metricas_ui.js", "roles_guia.js", "render_seguro.js"]) {
  req(path.join("js", "lib", lib));
}
for (const mod of [
  "estado_ui.js", "herramientas_ui.js", "descargas_ui.js", "actualizaciones_ui.js",
  "calibracion_vista.js", "calibracion_ui.js", "afinamiento_inspector.js", "afinamiento_embeddings.js", "afinamiento.js", "archivo.js", "metricas_chat_ui.js",
  "chat_ui.js", "proyectos_ui.js", "cuadernos_ui.js", "permisos_so_ui.js", "feedback_ui.js", "integraciones_ui.js", "navegacion_ui.js", "fases_ui.js", "busqueda_modelos_ui.js", "layout_ui.js", "analytics_charts.js"
]) {
  req(path.join("js", mod));
}

const noop = () => {};
const ctx = new Proxy({
  $: () => null,
  api: async () => ({}),
  esc: (s) => String(s ?? ""),
  fmtInt: (n) => String(n ?? 0),
  state: {},
  classifyGenerativeSpeed: () => ({ label: "Bueno", desc: "OK", cls: "ok" }),
  getExcludedFilesSet: () => new Set(),
  renderMarkdown: window.GuarIdAMarkdown.renderMarkdown,
  renderMetricsBar: () => "<div></div>",
  formatEta: () => "1m",
  getPendingSelectedModels: () => [],
  getRecommendationInfo: () => null,
  renderCompliancePill: () => "",
  formatSizeMb: () => "100 MB",
  DISCARD_COLS_DEFAULT: ["modelo"],
}, { get: (t, p) => (p in t ? t[p] : noop) });

const factories = [
  "GuarIdAEstadoUI", "GuarIdAHerramientasUI", "GuarIdADescargasUI",
  "GuarIdAActualizacionesUI", "GuarIdACalibracionVista", "GuarIdACalibracionUI", "GuarIdAAfinamientoInspector", "GuarIdAAfinamientoEmbeddings", "GuarIdAAfinamiento",
  "GuarIdAArchivo", "GuarIdAMetricasChatUI", "GuarIdAChatUI",
  "GuarIdAProyectosUI", "GuarIdACuadernosUI", "GuarIdAPermisosSoUI", "GuarIdAFeedbackUI", "GuarIdAIntegracionesUI", "GuarIdANavegacionUI", "GuarIdAFasesUI", "GuarIdABusquedaModelosUI", "GuarIdALayoutUI", "GuarIdAAnalyticsCharts",
];
for (const name of factories) {
  if (!window[name] || typeof window[name].crear !== "function") {
    throw new Error("Falta fabrica " + name);
  }
  const inst = window[name].crear(ctx);
  if (!inst || Object.keys(inst).length === 0) {
    throw new Error("Fabrica vacia " + name);
  }
}

// Pruebas funcionales puras
// Core EventBus (desacoplamiento sin ciclos)
const bus = window.GuarIdAEvents.createEventBus();
let evCount = 0;
const offEv = bus.on("test:evt", (v) => { evCount += v; });
bus.once("test:evt", (v) => { evCount += v * 10; });
bus.emit("test:evt", 2);
bus.emit("test:evt", 3);
offEv();
bus.emit("test:evt", 5);
if (evCount !== 25) throw new Error("EventBus inesperado: " + evCount);

// Core Actions (delegacion declarativa unica por contenedor)
const fakeListeners = {};
const fakeRoot = {
  contains: () => true,
  addEventListener: (ev, fn) => { fakeListeners[ev] = fn; },
};
let delegatedHit = 0;
const bound1 = window.GuarIdAActions.delegateActions(fakeRoot, { ping: () => { delegatedHit += 1; } }, { key: "k1" });
const bound2 = window.GuarIdAActions.delegateActions(fakeRoot, { ping: () => { delegatedHit += 99; } }, { key: "k1" });
if (!bound1 || bound2) throw new Error("delegateActions no evito doble enlace");
const fakeTarget = { disabled: false, getAttribute: (a) => (a === "data-action" ? "ping" : null), closest: () => fakeTarget };
fakeListeners.click({ target: fakeTarget });
if (delegatedHit !== 1) throw new Error("delegateActions no despacho ping: " + delegatedHit);

// Services layer pura: modelos_api.js (sin DOM)
const capturedCalls = [];
const mApi = window.GuarIdAModelosApi.createModelosApi(async (p, o) => {
  capturedCalls.push({ p, o });
  return { ok: true };
});
mApi.archiveModel("demo-m", "lento");
mApi.getSpecialtiesProfile("a/b");
if (capturedCalls[0].p !== "/api/models/archive" || !capturedCalls[1].p.includes("a%2Fb")) {
  throw new Error("modelos_api inesperado: " + JSON.stringify(capturedCalls));
}

// Services layer pura: proyectos_api.js (sin DOM)
const pCalls = [];
const pApi = window.GuarIdAProyectosApi.createProyectosApi(async (p, o) => {
  pCalls.push({ p, o });
  return { ok: true };
});
pApi.listSessions("p/1");
pApi.deleteProject("pr-9");
if (!pCalls[0].p.includes("p%2F1") || pCalls[1].o.method !== "DELETE") {
  throw new Error("proyectos_api inesperado: " + JSON.stringify(pCalls));
}

// Services layer pura: sistema_api.js (sin DOM)
const sCalls = [];
const sApi = window.GuarIdASistemaApi.createSistemaApi(async (p, o) => {
  sCalls.push({ p, o });
  return { ok: true };
});
sApi.getOpenCodeStatus("x/1");
sApi.scanTempFiles(true);
sApi.saveRedLines({ activas: ["r1"] });
if (!sCalls[0].p.includes("x%2F1") || !sCalls[1].p.includes("incluir_logs=1") || sCalls[2].o.method !== "POST") {
  throw new Error("sistema_api inesperado: " + JSON.stringify(sCalls));
}

// Domain layer pura: afinamiento_reglas.js (sin DOM ni HTTP)
const vFastLow = window.GuarIdAAfinamientoReglas.calcularVeredictoModelo({ afinamiento: { score_general: 40, tok_s_medido: 45 } });
const vEmbOk = window.GuarIdAAfinamientoReglas.calcularVeredictoModelo({ categoria: "embedding", afinamiento: { score_general: 85, precision_desglose: { tipo: "embedding" } } });
if (!vFastLow.includes("Muy rápido") || !vEmbOk.includes("sobresaliente")) {
  throw new Error("afinamiento_reglas inesperado");
}

const htmlMd = window.GuarIdAMarkdown.renderMarkdown("**Hola** `<script>`");
if (!htmlMd.includes("<strong>Hola</strong>") || htmlMd.includes("<script>")) {
  throw new Error("renderMarkdown inseguro o roto: " + htmlMd);
}
const eta = window.GuarIdADescargasUI.crear(ctx).formatEta(125);
if (eta !== "2m 5s") throw new Error("formatEta inesperado: " + eta);
const arch = window.GuarIdAArchivo.crear(ctx);
if (!Array.isArray(arch.DISCARD_COLS_DEFAULT) || arch.DISCARD_COLS_DEFAULT.length < 4) {
  throw new Error("DISCARD_COLS_DEFAULT invalido");
}
const metHtml = window.GuarIdAMetricasChatUI.crear(ctx).renderMetricsBar({
  velocidad_generacion_tok_s: 12.5,
  tiempo_total_s: 1.2,
  precision: { modelo_pct: 90.0 },
  contexto: { enviado_tokens: 100, salida_tokens: 20, ventana_real_modelo_tokens: 4096 },
});
if (!metHtml.includes("90.0%") || !metHtml.includes("12.5 tok/s")) {
  throw new Error("renderMetricsBar no renderiza metricas esperadas");
}
const fakeEl = { listeners: {}, addEventListener(e, fn) { this.listeners[e] = fn; } };
const bound = window.GuarIdAApiUI.bindClickMap({ "x": () => {} }, () => fakeEl);
if (bound !== 1 || typeof fakeEl.listeners.click !== "function") {
  throw new Error("bindClickMap fallo");
}
if (!window.GuarIdAApiUI.bindAsyncAction(fakeEl, async () => {})) {
  throw new Error("bindAsyncAction fallo");
}
console.log("JS_RUNTIME_OK", factories.length);
"""
    res = subprocess.run([node, "-e", script, str(DIR_STATIC)], capture_output=True, text=True)
    ok = res.returncode == 0
    return {
        "nombre": "js_runtime",
        "ok": ok,
        "salida": res.stdout.strip() if ok else "",
        "errores": [] if ok else [(res.stderr or res.stdout).strip()[:800]],
        "duracion_s": round(time.perf_counter() - t0, 2),
    }


def check_static_quality() -> dict[str, Any]:
    t0 = time.perf_counter()
    errores: list[str] = []
    for p in sorted(DIR_SRC.rglob("*.py")):
        if p.name == "logger.py":
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        encontrados = len(_PATRON_EXCEPT_PASS.findall(txt))
        if encontrados:
            errores.append(f"{p.relative_to(RAIZ)}: {encontrados} except Exception: pass silencioso(s)")

    no_ascii = [str(p.relative_to(RAIZ)) for p in DIR_DOCS.rglob("*") if not str(p.relative_to(RAIZ)).isascii()]
    if no_ascii:
        errores.append(f"Rutas no ASCII bajo docs/: {no_ascii[:10]}")

    git = shutil.which("git")
    if git:
        res = subprocess.run([git, "ls-files"], cwd=str(RAIZ), capture_output=True, text=True)
        if res.returncode == 0:
            for linea in res.stdout.splitlines():
                low = linea.lower()
                if low == ".env" or (low.startswith(".env.") and low != ".env.example"):
                    errores.append(f"Archivo de entorno rastreado en Git: {linea}")
                elif low.endswith(_EXT_PROHIBIDAS_GIT) and "fixtures" not in low:
                    if low.startswith("docs/estudio_inferencia/resultados/") and low.endswith(".jsonl"):
                        continue
                    errores.append(f"Archivo sensible/local rastreado en Git: {linea}")

    return {
        "nombre": "static_quality",
        "ok": not errores,
        "errores": errores,
        "duracion_s": round(time.perf_counter() - t0, 2),
    }


def check_http_smoke() -> dict[str, Any]:
    t0 = time.perf_counter()
    _asegurar_sys_path()
    errores: list[str] = []
    probados: dict[str, int] = {}
    srv = None
    try:
        from guarida_manager.cache import GestorCache
        from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web

        with tempfile.TemporaryDirectory(prefix="guarida_smoke_") as tmpdir:
            cache_tmp = GestorCache(Path(tmpdir) / "smoke.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache_tmp)
            srv = crear_servidor_web(host="127.0.0.1", port=0, controlador=ctrl)
            puerto = int(srv.server_address[1])
            hilo = threading.Thread(target=srv.serve_forever, daemon=True)
            hilo.start()
            token = getattr(ctrl, "token_sesion", None) or getattr(ctrl, "_token_sesion", "")

            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for ruta in ENDPOINTS_HUMO:
                url = f"http://127.0.0.1:{puerto}{ruta}"
                req = urllib.request.Request(url)
                if token:
                    req.add_header("X-GuarIdA-Token", str(token))
                try:
                    with opener.open(req, timeout=8) as resp:
                        probados[ruta] = int(resp.status)
                        raw = resp.read().decode("utf-8", errors="ignore")
                        if resp.status >= 400:
                            errores.append(f"{ruta}: HTTP {resp.status}")
                            continue
                        if ruta == "/":
                            if "GuarIdA" not in raw or "chat-messages" not in raw:
                                errores.append("/: HTML no contiene estructura principal de GuarIdA")
                        else:
                            data = json.loads(raw)
                            if ruta == "/api/status":
                                for k in ("bunker", "hardware", "servidor"):
                                    if k not in data:
                                        errores.append(f"/api/status: falta clave '{k}'")
                            elif ruta == "/api/config/constantes":
                                for k in ("puerto_web_defecto", "puerto_llama_defecto", "poll_calibracion_ms", "umbrales_velocidad_gen_tok_s"):
                                    if k not in data:
                                        errores.append(f"/api/config/constantes: falta clave '{k}'")
                            elif ruta == "/api/models":
                                mods = data.get("modelos") if isinstance(data, dict) else data
                                if not isinstance(mods, list) or not mods:
                                    errores.append("/api/models: lista de modelos vacia o invalida")
                            elif ruta == "/api/metrics/specialties/catalog":
                                esps = data.get("especialidades") if isinstance(data, dict) else data
                                if not isinstance(esps, (list, dict)) or len(esps) != 26:
                                    errores.append(f"/api/metrics/specialties/catalog: esperadas 26 especialidades, obtenidas {len(esps) if hasattr(esps, '__len__') else 'N/A'}")
                            elif ruta in ("/api/calibration/progress", "/api/downloads/progress"):
                                if not isinstance(data, dict) or "trabajos" not in data:
                                    errores.append(f"{ruta}: falta clave 'trabajos'")
                            elif ruta == "/api/tools":
                                if not isinstance(data, dict) or "herramientas" not in data:
                                    errores.append("/api/tools: falta clave 'herramientas'")
                except Exception as exc:
                    errores.append(f"{ruta}: {exc}")
            srv.shutdown()
            srv.server_close()
            srv = None
    except Exception as exc:
        errores.append(f"Error arrancando servidor smoke HTTP: {exc}")
    finally:
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception as _exc_close:
                errores.append(f"Error cerrando servidor smoke: {_exc_close}")

    return {
        "nombre": "http_smoke",
        "ok": not errores,
        "endpoints": probados,
        "errores": errores,
        "duracion_s": round(time.perf_counter() - t0, 2),
    }


def _instalar_playwright(auto: bool = False) -> tuple[bool, str]:
    """Delega la verificacion/instalacion de Playwright en el registro canonico `comun.dependencias`."""
    _asegurar_sys_path()
    from guarida_manager.comun.dependencias import asegurar_dependencia

    return asegurar_dependencia("playwright", auto=auto)


def check_dependencies() -> dict[str, Any]:
    """Verifica las dependencias obligatorias declaradas en `comun/dependencias.py`."""
    t0 = time.perf_counter()
    _asegurar_sys_path()
    from guarida_manager.comun.dependencias import verificar_dependencias

    res = verificar_dependencias()
    faltantes_core = [f["paquete_pip"] for f in res["faltantes"] if f["obligatoria"]]
    avisos = [
        f"Opcional faltante [{f['grupo']}]: {f['paquete_pip']} ({f['proposito']})"
        for f in res["faltantes"]
        if not f["obligatoria"]
    ]
    return {
        "nombre": "dependencies",
        "ok": not faltantes_core,
        "instaladas": len(res["instaladas"]),
        "faltantes_opcionales": len(avisos),
        "errores": [f"Falta dependencia obligatoria: {p}" for p in faltantes_core],
        "avisos": avisos[:6],
        "duracion_s": round(time.perf_counter() - t0, 2),
    }


def check_browser_visual(install_deps: bool = False) -> dict[str, Any]:
    """Verificacion visual real en navegador headless (Playwright): console.error, pageerror, bounding-box y capturas."""
    t0 = time.perf_counter()
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError:
        instalado, msg = _instalar_playwright(auto=install_deps)
        if not instalado:
            return {
                "nombre": "browser_visual",
                "ok": not install_deps,
                "omitido": not install_deps,
                "motivo": msg,
                "errores": [msg] if install_deps else [],
                "duracion_s": round(time.perf_counter() - t0, 2),
            }
        from playwright.sync_api import sync_playwright  # type: ignore

    _asegurar_sys_path()
    errores: list[str] = []
    avisos: list[str] = []
    capturas: list[str] = []
    dir_capturas = RAIZ / "datos" / "logs"
    dir_capturas.mkdir(parents=True, exist_ok=True)
    srv = None

    try:
        from guarida_manager.cache import GestorCache
        from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web

        with tempfile.TemporaryDirectory(prefix="guarida_visual_") as tmpdir:
            cache_tmp = GestorCache(Path(tmpdir) / "visual.db")
            ctrl = ControladorWebGuarida(gestor_cache=cache_tmp)
            srv = crear_servidor_web(host="127.0.0.1", port=0, controlador=ctrl)
            puerto = int(srv.server_address[1])
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            url_base = f"http://127.0.0.1:{puerto}/"

            with sync_playwright() as pw:
                browser = None
                for intento in ({}, {"channel": "msedge"}, {"channel": "chrome"}):
                    try:
                        browser = pw.chromium.launch(headless=True, **intento)
                        break
                    except Exception:
                        continue
                if browser is None:
                    raise RuntimeError(
                        "No se encontro Chromium/Edge para Playwright. Ejecuta: "
                        ".\\runtime\\python\\python.exe -m playwright install chromium"
                    )
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                page_errors: list[str] = []
                console_errors: list[str] = []
                page.on("pageerror", lambda exc: page_errors.append(str(exc)))
                page.on(
                    "console",
                    lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
                )

                page.goto(url_base, wait_until="networkidle", timeout=20000)
                page.wait_for_timeout(800)

                # Comprobar que elementos clave se ven realmente (bounding box > 0)
                for sel in ("#btn-toggle-theme", "#btn-bunker-toggle-top"):
                    el = page.locator(sel).first
                    box = el.bounding_box()
                    if not box or box["width"] <= 0 or box["height"] <= 0:
                        errores.append(f"Elemento no visible o sin tamano: {sel}")

                p_claro = dir_capturas / "verificacion_chat_claro.png"
                page.screenshot(path=str(p_claro), full_page=False)
                capturas.append(str(p_claro.relative_to(RAIZ)))

                # Probar cambio real de tema (claro -> oscuro)
                page.locator("#btn-toggle-theme").click()
                page.wait_for_timeout(350)
                p_oscuro = dir_capturas / "verificacion_chat_oscuro.png"
                page.screenshot(path=str(p_oscuro), full_page=False)
                capturas.append(str(p_oscuro.relative_to(RAIZ)))

                # Probar apertura de la vista de Fases / Configuracion
                btn_fases = page.locator("#btn-toggle-phases")
                if btn_fases.count() > 0 and btn_fases.first.is_visible():
                    btn_fases.first.click()
                    page.wait_for_timeout(500)
                    p_fases = dir_capturas / "verificacion_fases.png"
                    page.screenshot(path=str(p_fases), full_page=False)
                    capturas.append(str(p_fases.relative_to(RAIZ)))

                browser.close()

                for pe in page_errors:
                    errores.append(f"JS pageerror: {pe}")
                for ce in console_errors:
                    if "favicon" in ce.lower():
                        avisos.append(f"console.error ignorado: {ce}")
                    else:
                        errores.append(f"JS console.error: {ce}")

            srv.shutdown()
            srv.server_close()
            srv = None
    except Exception as exc:
        errores.append(f"Error en verificacion visual Playwright: {exc}")
    finally:
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception as _exc_close:
                errores.append(f"Error cerrando servidor visual: {_exc_close}")

    return {
        "nombre": "browser_visual",
        "ok": not errores,
        "capturas": capturas,
        "errores": errores,
        "avisos": avisos,
        "duracion_s": round(time.perf_counter() - t0, 2),
    }


def check_unittests(full: bool = False) -> dict[str, Any]:
    t0 = time.perf_counter()
    env = os.environ.copy()
    env["GUARIDA_MODO_OFFLINE"] = "1"
    errores: list[str] = []
    ejecutados: list[str] = []

    if full:
        cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"]
        res = subprocess.run(cmd, cwd=str(RAIZ), env=env, capture_output=True, text=True)
        ejecutados.append("tests/test_*.py (suite completa)")
        if res.returncode != 0:
            tail = (res.stderr or res.stdout)[-1200:]
            errores.append(f"Suite completa fallo:\n{tail}")
    else:
        for pat in TESTS_HUMO:
            if not (DIR_TESTS / pat).is_file():
                continue
            cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", pat]
            res = subprocess.run(cmd, cwd=str(RAIZ), env=env, capture_output=True, text=True)
            ejecutados.append(pat)
            if res.returncode != 0:
                tail = (res.stderr or res.stdout)[-800:]
                errores.append(f"{pat} fallo:\n{tail}")

    return {
        "nombre": "unittests_full" if full else "unittests_smoke",
        "ok": not errores,
        "suites": ejecutados,
        "errores": errores,
        "duracion_s": round(time.perf_counter() - t0, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verificador unificado de GuarIdA (Fase U0 / IDEA-102)")
    parser.add_argument("--full", action="store_true", help="Ejecutar los 66 archivos tests/test_*.py")
    parser.add_argument("--skip-tests", action="store_true", help="Omitir unittest (solo checks rapidos + HTTP smoke)")
    parser.add_argument("--skip-http", action="store_true", help="Omitir smoke test HTTP loopback")
    parser.add_argument("--browser", action="store_true", help="Ejecutar verificacion visual headless con Playwright y capturas")
    parser.add_argument("--install-deps", action="store_true", help="Instalar automaticamente dependencias opcionales faltantes (ej. playwright)")
    parser.add_argument("--json", action="store_true", help="Emitir salida estructurada JSON")
    args = parser.parse_args()

    t_global = time.perf_counter()
    resultados = [
        check_dependencies(),
        check_python_syntax(),
        check_js_syntax(),
        check_js_runtime(),
        check_css_integrity(),
        check_html_integrity(),
        check_static_quality(),
    ]
    if not args.skip_http:
        resultados.append(check_http_smoke())
    if args.browser:
        resultados.append(check_browser_visual(install_deps=args.install_deps))
    if not args.skip_tests:
        resultados.append(check_unittests(full=args.full))

    ok_global = all(r.get("ok") for r in resultados)
    informe = {
        "ok": ok_global,
        "duracion_total_s": round(time.perf_counter() - t_global, 2),
        "checks": resultados,
    }

    if args.json:
        print(json.dumps(informe, ensure_ascii=False, indent=2))
    else:
        for r in resultados:
            estado = "OMITIDO" if r.get("omitido") else ("OK" if r["ok"] else "FALLO")
            print(f"[{estado:7s}] {r['nombre']:16s} ({r['duracion_s']:.2f}s)")
            if r.get("motivo"):
                print(f"   INFO: {r['motivo']}")
            for cap in r.get("capturas") or []:
                print(f"   CAPTURA: {cap}")
            for av in r.get("avisos") or []:
                print(f"   AVISO: {av}")
            for err in r.get("errores") or []:
                print(f"   ERROR: {err}")
        print(f"\nResultado global: {'OK' if ok_global else 'FALLO'} ({informe['duracion_total_s']:.2f}s)")

    return 0 if ok_global else 1


if __name__ == "__main__":
    raise SystemExit(main())
