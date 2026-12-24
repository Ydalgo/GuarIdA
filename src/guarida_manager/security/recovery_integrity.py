# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Integridad de memoria/RAG, snapshots SQLite cifrados y agilidad PQC (ADR-048/052/053)."""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import hashlib
import json
import sqlite3
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional

from guarida_manager.downloader.crypto import BovedaCriptograficaPostcuantica

PERFIL_CRIPTO_ACTIVO: dict[str, Any] = {
    "version_esquema": 2,
    "algoritmo_simetrico": "AES-256-GCM",
    "kdf": "PBKDF2-HMAC-SHA256 / Argon2id-ready",
    "hash": "SHA-256",
    "pqc_kem_objetivo": "ML-KEM-768 (FIPS 203)",
    "pqc_firma_objetivo": "ML-DSA-65 (FIPS 204)",
}


class ErrorIntegridadDatos(ValueError):
    """Error ante manipulacion o corrupcion detectada en memoria, RAG o snapshots."""


class VerificadorIntegridadDatos:
    """Calcula y verifica hashes SHA-256 sobre registros de memoria e indices RAG (ADR-048)."""

    @staticmethod
    def firmar_registro(datos: dict[str, Any]) -> str:
        canonico = json.dumps(datos, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(canonico.encode("utf-8")).hexdigest()

    @classmethod
    def verificar_registro(cls, datos: dict[str, Any], sha256_esperado: str) -> bool:
        if not sha256_esperado:
            raise ErrorIntegridadDatos("Registro sin hash SHA-256 de integridad.")
        actual = cls.firmar_registro(datos)
        if actual != sha256_esperado:
            raise ErrorIntegridadDatos(
                f"Integridad comprometida: esperado {sha256_esperado[:12]}..., actual {actual[:12]}..."
            )
        return True


class GestorSnapshotsSeguros:
    """Snapshots consistentes de SQLite con SHA-256 y cifrado opcional (ADR-052/053)."""

    def __init__(self, backup_dir: Path, *, max_snapshots: int = 5) -> None:
        self.backup_dir = Path(backup_dir)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.max_snapshots = max(1, int(max_snapshots))

    def crear_snapshot(
        self,
        ruta_db: Path,
        *,
        passphrase: Optional[str] = None,
    ) -> dict[str, Any]:
        origen = Path(ruta_db)
        if not origen.is_file():
            raise FileNotFoundError(f"Base de datos no encontrada: {origen}")

        marca = int(time.time() * 1000)
        nombre_base = f"{origen.stem}_{marca}"
        destino_db = self.backup_dir / f"{nombre_base}.sqlite"

        conn_orig = sqlite3.connect(str(origen))
        conn_dest = sqlite3.connect(str(destino_db))
        try:
            conn_orig.backup(conn_dest)
        finally:
            conn_dest.close()
            conn_orig.close()

        crudo = destino_db.read_bytes()
        sha_crudo = hashlib.sha256(crudo).hexdigest()

        cifrado = False
        ruta_final = destino_db
        if passphrase:
            sobre = BovedaCriptograficaPostcuantica.cifrar_datos(crudo, passphrase)
            ruta_final = self.backup_dir / f"{nombre_base}.enc.json"
            ruta_final.write_text(
                json.dumps(
                    {
                        "perfil_cripto": PERFIL_CRIPTO_ACTIVO,
                        "sobre": asdict(sobre),
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            destino_db.unlink(missing_ok=True)
            cifrado = True

        manifiesto = {
            "archivo": ruta_final.name,
            "origen": origen.name,
            "sha256_plano": sha_crudo,
            "cifrado": cifrado,
            "perfil_cripto": PERFIL_CRIPTO_ACTIVO,
            "creado_en": marca,
        }
        (self.backup_dir / f"{nombre_base}.manifest.json").write_text(
            json.dumps(manifiesto, indent=2), encoding="utf-8"
        )
        self._rotar_snapshots(origen.stem)
        return {**manifiesto, "ruta_snapshot": str(ruta_final)}

    def _rotar_snapshots(self, prefijo: str) -> None:
        manifiestos = sorted(self.backup_dir.glob(f"{prefijo}_*.manifest.json"))
        while len(manifiestos) > self.max_snapshots:
            viejo = manifiestos.pop(0)
            try:
                info = json.loads(viejo.read_text(encoding="utf-8"))
                arch = self.backup_dir / str(info.get("archivo") or "")
                arch.unlink(missing_ok=True)
            except Exception as _exc_ign:
                _log_exc.debug("Excepcion controlada en security/recovery_integrity.py: %s", _exc_ign)
            viejo.unlink(missing_ok=True)

    def restaurar_snapshot(
        self,
        ruta_manifest: Path,
        ruta_destino: Path,
        *,
        passphrase: Optional[str] = None,
    ) -> Path:
        from guarida_manager.downloader.crypto import SobreCriptografico

        manifest_p = Path(ruta_manifest)
        info = json.loads(manifest_p.read_text(encoding="utf-8"))
        arch = self.backup_dir / str(info["archivo"])
        if not arch.is_file():
            raise FileNotFoundError(f"Snapshot faltante: {arch}")

        if info.get("cifrado"):
            if not passphrase:
                raise ErrorIntegridadDatos("Se requiere passphrase para restaurar snapshot cifrado.")
            env = json.loads(arch.read_text(encoding="utf-8"))
            sobre = SobreCriptografico(**env["sobre"])
            datos = BovedaCriptograficaPostcuantica.descifrar_datos(sobre, passphrase)
        else:
            datos = arch.read_bytes()

        sha_actual = hashlib.sha256(datos).hexdigest()
        if sha_actual != info["sha256_plano"]:
            raise ErrorIntegridadDatos("Snapshot corrupto o manipulado: SHA-256 no coincide.")

        dest = Path(ruta_destino)
        tmp = dest.with_suffix(".restore.tmp")
        tmp.write_bytes(datos)
        tmp.replace(dest)
        return dest
