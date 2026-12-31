# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio de dialogo nativo del sistema operativo y estado del libro de fases."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
from typing import Any
import uuid

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA, menu_actions
from guarida_manager.downloader.models import CatalogoModelos
from guarida_manager.downloader.tools import GestorHerramientasBunker


def _construir_script_selector_windows(modo_norm: str) -> str:
    cabecera = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$f = New-Object System.Windows.Forms.Form; $f.TopMost = $true; $f.StartPosition = 'Manual'; "
        "$f.Location = New-Object System.Drawing.Point(-32000,-32000); $f.ShowInTaskbar = $false; "
    )
    if modo_norm == "folder":
        return (
            cabecera
            + "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
            + "$d.Description = 'Selecciona la carpeta de tu proyecto o documentos'; "
            + "$d.ShowNewFolderButton = $true; "
            + "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.SelectedPath }; "
            + "$f.Dispose()"
        )
    if modo_norm == "gguf":
        return (
            cabecera
            + "$d = New-Object System.Windows.Forms.OpenFileDialog; "
            + "$d.Title = 'Selecciona un modelo GGUF descargado (.gguf)'; "
            + "$d.Multiselect = $false; "
            + "$d.Filter = 'Modelos GGUF (*.gguf)|*.gguf|Todos los archivos|*.*'; "
            + "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.FileName }; "
            + "$f.Dispose()"
        )
    return (
        cabecera
        + "$d = New-Object System.Windows.Forms.OpenFileDialog; "
        + "$d.Title = 'Selecciona uno o varios archivos para tu proyecto'; "
        + "$d.Multiselect = $true; "
        + "$d.Filter = 'Documentos y Código|*.py;*.js;*.ts;*.md;*.txt;*.pdf;*.docx;*.json;*.yaml;*.yml;*.sql;*.html;*.css|Todos los archivos|*.*'; "
        + "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { $d.FileNames | ForEach-Object { Write-Output $_ } }; "
        + "$f.Dispose()"
    )


def seleccionar_ruta_nativa_ctrl(ctrl: Any, modo: str = "folder") -> dict[str, Any]:
    """Abre el explorador nativo de Windows (carpeta, archivos o modelo .gguf) sin ventana de consola."""
    modo_norm = (modo or "folder").strip().lower()
    if modo_norm not in ("folder", "files", "gguf"):
        raise ValueError("Modo inválido; usa 'folder', 'files' o 'gguf'.")
    if os.name != "nt":
        raise RuntimeError("El selector gráfico nativo solo está disponible en Windows.")

    etiqueta_modo = "modelo .gguf" if modo_norm == "gguf" else ("archivos" if modo_norm == "files" else "carpeta")
    ctrl._consola(f"Abriendo selector nativo de {etiqueta_modo}...", "SISTEMA")
    ps_script = _construir_script_selector_windows(modo_norm)
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-STA", "-Command", ps_script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        creationflags=creationflags,
    )
    lineas = [l.strip() for l in (proc.stdout or "").splitlines() if l.strip()]
    if not lineas:
        ctrl._consola("Selección de ruta cancelada por el usuario.", "SISTEMA")
        return {"ok": False, "cancelado": True}

    if modo_norm in ("folder", "gguf"):
        ruta = lineas[0]
        ctrl._consola(f"{'Archivo GGUF' if modo_norm == 'gguf' else 'Carpeta'} seleccionado: {ruta}", "SISTEMA")
        return {
            "ok": True,
            "modo": modo_norm,
            "ruta": ruta,
            "nombre_sugerido": (Path(ruta).stem if modo_norm == "gguf" else Path(ruta).name) or "Modelo",
        }

    archivos_validos = [Path(p) for p in lineas if Path(p).is_file()]
    if not archivos_validos:
        return {"ok": False, "cancelado": True}

    base_name = archivos_validos[0].stem if len(archivos_validos) == 1 else f"Archivos_{len(archivos_validos)}"
    slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in base_name)[:32] or "coleccion"
    dest_dir = DIRECTORIO_RAIZ_GUARIDA / "colecciones" / f"{slug}_{uuid.uuid4().hex[:6]}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    copiados: list[str] = []
    for src in archivos_validos:
        dst = dest_dir / src.name
        shutil.copy2(src, dst)
        copiados.append(src.name)

    return {
        "ok": True,
        "modo": "files",
        "ruta": str(dest_dir),
        "archivos": copiados,
        "archivos_rutas": [str(dest_dir / n) for n in copiados],
        "nombre_sugerido": archivos_validos[0].stem if len(archivos_validos) == 1 else f"Colección ({len(copiados)} archivos)",
    }


def obtener_libro_fases_ctrl(ctrl: Any) -> dict[str, Any]:
    """Devuelve el estado del libro secuencial de 5 fases con bloqueos y resúmenes reales."""
    hw = ctrl._obtener_hw()
    persistido = ctrl.cache.obtener_estado_fases()
    ctrl.obtener_ajuste_fino()
    todos_locales = menu_actions.obtener_modelos_locales(ctrl.cache)
    locales = [
        m for m in todos_locales
        if CatalogoModelos.obtener_modelo(m["id"]) is None
        or CatalogoModelos.obtener_modelo(m["id"]).categoria != "embedding"
    ]
    embeddings_locales = [
        m for m in todos_locales
        if CatalogoModelos.obtener_modelo(m["id"]) is not None
        and CatalogoModelos.obtener_modelo(m["id"]).categoria == "embedding"
    ]
    llama_ok = bool(GestorHerramientasBunker.resolver_ruta_ejecutable("llama-server"))
    # Fase 2 valida contra evaluacion_v2.db (v2_estricta), nunca contra datos obsoletos v1
    try:
        from guarida_manager.web.servicios.calibracion_v2 import obtener_resultados_v2_ctrl

        por_modelo_v2 = obtener_resultados_v2_ctrl(ctrl).get("por_modelo") or {}
    except (ImportError, OSError, RuntimeError, ValueError):
        por_modelo_v2 = {}

    calibrados = []
    for m in todos_locales:
        ev2 = por_modelo_v2.get(m["id"])
        if ev2 and (
            int(ev2.get("total_especialidades_v2") or 0) > 0
            or ev2.get("cam") is not None
            or ev2.get("embedding") is not None
        ):
            calibrados.append(m["id"])

    fase1_ok = llama_ok and len(locales) >= 1 and len(embeddings_locales) >= 1
    motivo_fase1 = (
        "Instala llama-server y descarga al menos 1 modelo generativo y 1 modelo de embeddings."
        if not fase1_ok
        else ""
    )
    resumen_modelos = f"{len(locales)} gen." + (
        f" + {len(embeddings_locales)} emb." if embeddings_locales else ""
    )
    bunker_modo = getattr(ctrl, "modo_bunker", "cerrado" if ctrl.modo_bunker_cerrado else "abierto")
    etiqueta_bunker = (
        "Búnker cerrado"
        if bunker_modo == "cerrado"
        else ("Búnker autorizable" if bunker_modo == "autorizable" else "Búnker abierto")
    )
    definiciones = [
        (1, "Hardware y Descargas", "Analiza tu hardware, instala llama-server y descarga los modelos recomendados.", fase1_ok, motivo_fase1, f"{hw.nombre_gpu_principal} · {resumen_modelos} en disco"),
        (2, "Afinamiento y Tests (v2)", "Mide velocidad, contexto y precisión real L1–L10 en evaluacion_v2.db (v2_estricta).", len(calibrados) >= 1, "Ejecuta al menos una evaluación v2_estricta en 1 modelo descargado.", f"{len(calibrados)} modelo(s) medido(s) en v2"),
        (3, "Bunkerizado", "Verifica modo 100% offline, búnker autorizable, privacidad RGPD y acceso remoto.", True, "", f"{etiqueta_bunker} · Privacidad: {ctrl.proyectos.sanitizador.modo}"),
        (4, "Agentes, Memoria y Descartes", "Memoria inmutable, roles, Worker, OAuth2 y limpieza/descartes de disco.", True, "", f"{resumen_modelos} en disco · Roles y memoria"),
        (5, "Chat y Entorno IDE", "Chatea en local con tus archivos y explora el grafo AST de dependencias.", True, "", f"{len(ctrl.proyectos.listar_proyectos())} proyecto(s) · Grafo AST listo"),
    ]

    max_contigua = 0
    for num, _, _, _, _, _ in definiciones:
        if persistido.get(num, {}).get("completada"):
            max_contigua = num
        else:
            break
    fase_actual = min(5, max_contigua + 1)

    fases_out: list[dict[str, Any]] = []
    for num, titulo, desc, req_ok, motivo_bloq, resumen_vivo in definiciones:
        reg = persistido.get(num, {})
        comp = bool(reg.get("completada"))
        desbloqueada = num <= fase_actual
        fases_out.append(
            {
                "num": num,
                "titulo": titulo,
                "descripcion": desc,
                "completada": comp,
                "desbloqueada": desbloqueada,
                "es_actual": num == fase_actual,
                "requisitos_ok": bool(req_ok),
                "motivo_bloqueo": "" if req_ok else motivo_bloq,
                "resumen": reg.get("resumen") or (resumen_vivo if comp or num <= fase_actual else ""),
                "resumen_vivo": resumen_vivo,
                "datos": reg.get("datos") or {},
            }
        )

    return {
        "fases": fases_out,
        "fase_actual": fase_actual,
        "completadas_count": sum(1 for f in fases_out if f["completada"]),
        "total_fases": 5,
    }
