# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Sistema determinista de Lineas Rojas configurables por el usuario (fuera del alcance del LLM)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Optional


@dataclass(frozen=True)
class DefinicionLineaRoja:
    """Define una linea roja predefinida elegible por el usuario."""

    id: str
    titulo: str
    descripcion: str
    activa_por_defecto: bool = False


LINEAS_ROJAS_CATALOGO: tuple[DefinicionLineaRoja, ...] = (
    DefinicionLineaRoja(
        id="no_gastar_dinero",
        titulo="Prohibido gastar dinero",
        descripcion="Bloquea compras, pagos, suscripciones, pasarelas de pago o cualquier accion con coste economico.",
        activa_por_defecto=True,
    ),
    DefinicionLineaRoja(
        id="no_compartir_datos_externos",
        titulo="Prohibido compartir datos con fuentes externas",
        descripcion="Bloquea subidas a la nube, webhooks externos, correos o mensajes salientes hacia terceros.",
        activa_por_defecto=False,
    ),
    DefinicionLineaRoja(
        id="no_borrar_nada",
        titulo="Prohibido borrar archivos o correos",
        descripcion="Bloquea borrados de ficheros, cancelacion de eventos, papelera IMAP o sentencias destructivas.",
        activa_por_defecto=False,
    ),
    DefinicionLineaRoja(
        id="no_comunicaciones_autonomas",
        titulo="Prohibido enviar comunicaciones sin mi OK",
        descripcion="Bloquea cualquier envio de correo o mensaje (Telegram/WhatsApp) si no hay aprobacion explicita.",
        activa_por_defecto=True,
    ),
    DefinicionLineaRoja(
        id="no_elevar_admin",
        titulo="Prohibido elevar privilegios a Administrador",
        descripcion="Bloquea solicitudes UAC / sudo / pkexec de administrador en el sistema operativo.",
        activa_por_defecto=False,
    ),
    DefinicionLineaRoja(
        id="no_instalar_software",
        titulo="Prohibido instalar software o paquetes",
        descripcion="Bloquea instalaciones pip/npm/winget/apt o aprovisionamiento de binarios externos.",
        activa_por_defecto=False,
    ),
    DefinicionLineaRoja(
        id="no_automatizar_escritorio",
        titulo="Prohibido controlar foco, teclado o raton",
        descripcion="Bloquea cualquier interaccion GUI sobre ventanas del escritorio del usuario.",
        activa_por_defecto=False,
    ),
)

_IDS_VALIDOS = frozenset(d.id for d in LINEAS_ROJAS_CATALOGO)
_OPERACIONES_EXTERNAS = frozenset({
    "mail.send",
    "messaging.send_message",
    "drive.upload",
    "onedrive.upload",
    "docs.append_text",
    "protocol.mqtt_publish",
    "webhook.call",
})
_OPERACIONES_BORRADO = frozenset({
    "mail.trash",
    "calendar.cancel_event",
    "file.delete",
    "sql.execute_write",
})
_KEYWORDS_GASTO = ("checkout", "payment", "stripe", "paypal", "billing", "purchase", "buy", "pagar", "comprar", "suscripcion")


class VerificadorLineasRojas:
    """Evalua de forma determinista (fuera del LLM) si una accion viola las lineas rojas del usuario."""

    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        self._db_path = Path(db_path) if db_path else None
        self._activas: set[str] = {d.id for d in LINEAS_ROJAS_CATALOGO if d.activa_por_defecto}
        self._palabras_prohibidas: list[str] = []
        if self._db_path is not None:
            self._asegurar_tabla()
            self._cargar_desde_bd()

    @contextmanager
    def _conectar(self) -> Iterator[sqlite3.Connection]:
        assert self._db_path is not None
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._db_path))
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _asegurar_tabla(self) -> None:
        with self._conectar() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS usuario_lineas_rojas (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    activas_json TEXT NOT NULL,
                    palabras_json TEXT NOT NULL
                )
                """
            )

    def _cargar_desde_bd(self) -> None:
        with self._conectar() as conn:
            row = conn.execute("SELECT activas_json, palabras_json FROM usuario_lineas_rojas WHERE id = 1").fetchone()
            if row:
                self._activas = {x for x in json.loads(row[0]) if x in _IDS_VALIDOS}
                self._palabras_prohibidas = [str(x).strip().lower() for x in json.loads(row[1]) if str(x).strip()]

    def _guardar_en_bd(self) -> None:
        if self._db_path is None:
            return
        with self._conectar() as conn:
            conn.execute(
                """
                INSERT INTO usuario_lineas_rojas (id, activas_json, palabras_json)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    activas_json = excluded.activas_json,
                    palabras_json = excluded.palabras_json
                """,
                (json.dumps(sorted(self._activas)), json.dumps(self._palabras_prohibidas)),
            )

    def configurar(
        self,
        activas: Optional[list[str]] = None,
        palabras_prohibidas: Optional[list[str]] = None,
        actor: str = "usuario",
    ) -> dict[str, Any]:
        """Solo el usuario humano puede modificar las lineas rojas; los agentes/modelos quedan bloqueados."""
        if str(actor or "").strip().lower() != "usuario":
            raise PermissionError("Solo el usuario humano puede modificar las Lineas Rojas de seguridad.")
        if activas is not None:
            self._activas = {str(x).strip() for x in activas if str(x).strip() in _IDS_VALIDOS}
        if palabras_prohibidas is not None:
            self._palabras_prohibidas = [str(x).strip().lower() for x in palabras_prohibidas if str(x).strip()]
        self._guardar_en_bd()
        return self.obtener_estado()

    def obtener_estado(self) -> dict[str, Any]:
        return {
            "ok": True,
            "catalogo": [
                {
                    "id": d.id,
                    "titulo": d.titulo,
                    "descripcion": d.descripcion,
                    "activa": d.id in self._activas,
                }
                for d in LINEAS_ROJAS_CATALOGO
            ],
            "activas": sorted(self._activas),
            "palabras_prohibidas": list(self._palabras_prohibidas),
        }

    def verificar_accion(
        self,
        operacion: str,
        parametros: Optional[dict[str, Any]] = None,
        *,
        coste_estimado: float = 0.0,
        es_externo: bool = False,
        es_destructivo: bool = False,
        elevado: bool = False,
        aprobacion_humana: bool = False,
    ) -> dict[str, Any]:
        """Comprueba una accion contra todas las lineas rojas activas del usuario."""
        op = str(operacion or "").strip().lower()
        params = parametros or {}
        texto_ctx = f"{op} {json.dumps(params, ensure_ascii=False, default=str)}".lower()

        for kw in self._palabras_prohibidas:
            if kw in texto_ctx:
                return {"permitida": False, "linea_roja": "regla_personalizada", "motivo": f"Bloqueado por palabra prohibida del usuario: '{kw}'."}

        if "no_gastar_dinero" in self._activas:
            if float(coste_estimado or 0.0) > 0.0 or any(k in texto_ctx for k in _KEYWORDS_GASTO):
                return {"permitida": False, "linea_roja": "no_gastar_dinero", "motivo": "Linea Roja activa: prohibido gastar dinero o iniciar pagos."}

        if "no_compartir_datos_externos" in self._activas:
            if es_externo or op in _OPERACIONES_EXTERNAS:
                return {"permitida": False, "linea_roja": "no_compartir_datos_externos", "motivo": "Linea Roja activa: prohibido compartir datos con fuentes externas."}

        if "no_borrar_nada" in self._activas:
            if es_destructivo or op in _OPERACIONES_BORRADO or any(w in op for w in ("delete", "remove", "unlink", "purge", "drop")):
                return {"permitida": False, "linea_roja": "no_borrar_nada", "motivo": "Linea Roja activa: prohibido borrar archivos, correos o eventos."}

        if "no_comunicaciones_autonomas" in self._activas:
            if op in ("mail.send", "messaging.send_message") and not aprobacion_humana:
                return {"permitida": False, "linea_roja": "no_comunicaciones_autonomas", "motivo": "Linea Roja activa: prohibido enviar comunicaciones sin aprobacion humana."}

        if "no_elevar_admin" in self._activas and (elevado or op == "os.elevate"):
            return {"permitida": False, "linea_roja": "no_elevar_admin", "motivo": "Linea Roja activa: prohibido elevar privilegios a Administrador."}

        if "no_instalar_software" in self._activas:
            if op in ("software.install", "capability.install") or any(w in texto_ctx for w in ("pip install", "npm install", "winget install", "apt install")):
                return {"permitida": False, "linea_roja": "no_instalar_software", "motivo": "Linea Roja activa: prohibido instalar software o paquetes."}

        if "no_automatizar_escritorio" in self._activas and op.startswith("desktop."):
            return {"permitida": False, "linea_roja": "no_automatizar_escritorio", "motivo": "Linea Roja activa: prohibido controlar foco, teclado o raton."}

        return {"permitida": True, "linea_roja": None, "motivo": "ok"}
