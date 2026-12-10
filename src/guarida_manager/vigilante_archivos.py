# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Vigilante de archivos en segundo plano con debounce para indexacion delta en GuarIdA."""

import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager.logger import obtener_logger
from guarida_manager.proyectos import DIRECTORIOS_IGNORADOS

logger = obtener_logger("vigilante_archivos")


class VigilanteArchivosProyecto:
    """Observa cambios de archivos en un proyecto respetando exclusiones y debounce."""

    def __init__(
        self,
        directorio_raiz: str | Path,
        callback_cambio: Callable[[list[str]], Any],
        debounce_ms: int = 300,
        intervalo_sondeo_s: float = 0.5,
    ) -> None:
        self.directorio_raiz = Path(directorio_raiz).resolve()
        self.callback_cambio = callback_cambio
        self.debounce_s = max(0.05, float(debounce_ms) / 1000.0)
        self.intervalo_sondeo_s = max(0.1, float(intervalo_sondeo_s))
        self._huellas: dict[str, tuple[int, int]] = {}
        self._pendientes: dict[str, float] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._hilo: Optional[threading.Thread] = None

    def _es_ignorado(self, ruta: Path) -> bool:
        try:
            rel = ruta.relative_to(self.directorio_raiz)
        except ValueError:
            return True
        return any(parte in DIRECTORIOS_IGNORADOS for parte in rel.parts[:-1])

    def escanear_huellas(self) -> dict[str, tuple[int, int]]:
        """Captura `(mtime_ns, size)` de archivos no ignorados en el proyecto."""
        huellas: dict[str, tuple[int, int]] = {}
        if not self.directorio_raiz.is_dir():
            return huellas
        for p in self.directorio_raiz.rglob("*"):
            if not p.is_file() or self._es_ignorado(p):
                continue
            try:
                st = p.stat()
                rel = str(p.relative_to(self.directorio_raiz)).replace("\\", "/")
                huellas[rel] = (st.st_mtime_ns, st.st_size)
            except OSError:
                continue
        return huellas

    def detectar_y_encolar_cambios(self, ahora: Optional[float] = None) -> list[str]:
        """Compara huellas actuales contra la instantanea previa y encola rutas cambiadas."""
        ts = ahora if ahora is not None else time.monotonic()
        actuales = self.escanear_huellas()
        cambiados: list[str] = []
        with self._lock:
            for rel, huella in actuales.items():
                if self._huellas.get(rel) != huella:
                    cambiados.append(rel)
                    self._pendientes[rel] = ts
            for rel_prev in list(self._huellas.keys()):
                if rel_prev not in actuales:
                    cambiados.append(rel_prev)
                    self._pendientes[rel_prev] = ts
            self._huellas = actuales
        return cambiados

    def procesar_cambios_pendientes(
        self,
        forzar: bool = False,
        ahora: Optional[float] = None,
    ) -> list[str]:
        """Dispara `callback_cambio` para rutas cuyo debounce haya expirado."""
        ts = ahora if ahora is not None else time.monotonic()
        listos: list[str] = []
        with self._lock:
            for rel, ts_ev in list(self._pendientes.items()):
                if forzar or (ts - ts_ev) >= self.debounce_s:
                    listos.append(rel)
                    del self._pendientes[rel]
        if listos:
            try:
                self.callback_cambio(sorted(listos))
            except Exception as exc:
                logger.debug(f"Fallo en callback de vigilante de archivos: {exc}")
        return sorted(listos)

    def iniciar(self) -> None:
        """Inicializa linea base y arranca el hilo demonio de vigilancia."""
        if self._hilo and self._hilo.is_alive():
            return
        with self._lock:
            self._huellas = self.escanear_huellas()
        self._stop.clear()

        def _bucle() -> None:
            while not self._stop.wait(self.intervalo_sondeo_s):
                self.detectar_y_encolar_cambios()
                self.procesar_cambios_pendientes()

        self._hilo = threading.Thread(
            target=_bucle,
            name=f"guarida-watcher-{self.directorio_raiz.name}",
            daemon=True,
        )
        self._hilo.start()

    def detener(self, timeout_s: float = 1.0) -> None:
        """Detiene el hilo de vigilancia de forma limpia."""
        self._stop.set()
        if self._hilo and self._hilo.is_alive():
            self._hilo.join(timeout=timeout_s)
        self._hilo = None
