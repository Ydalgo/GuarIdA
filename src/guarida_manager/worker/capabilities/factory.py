# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Capa superior de Capability Factory: selector multicriterio y wrappers CLI-JSON (ADR-041/061)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from guarida_manager.worker.capabilities.builder import ConstructorCapacidades
from guarida_manager.worker.capabilities.registry import CapacidadRegistrada

_LICENCIAS_OSI_PERMITIDAS = frozenset(
    {"mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "eupl-1.2", "agpl-3.0-only", "isc"}
)


@dataclass(frozen=True)
class CandidatoCapacidad:
    nombre: str
    licencia: str
    sha256: Optional[str]
    ram_requerida_gb: float
    madurez: float  # 0.0..1.0


def evaluar_candidato_multicriterio(
    cand: CandidatoCapacidad,
    *,
    ram_disponible_gb: float,
) -> dict[str, Any]:
    """Evalua licencia OSI, SHA-256 y viabilidad hardware (ADR-061)."""
    lic_norm = cand.licencia.strip().lower()
    if lic_norm not in _LICENCIAS_OSI_PERMITIDAS:
        return {"admitido": False, "score": 0.0, "motivo": f"Licencia no autorizada: '{cand.licencia}'."}
    if not cand.sha256 or len(cand.sha256.strip()) < 16:
        return {"admitido": False, "score": 0.0, "motivo": "Falta SHA-256 verificado (fail-closed)."}
    if cand.ram_requerida_gb > ram_disponible_gb:
        return {
            "admitido": False,
            "score": 0.0,
            "motivo": f"RAM insuficiente ({cand.ram_requerida_gb:.1f} > {ram_disponible_gb:.1f} GB).",
        }

    viabilidad_hw = max(0.0, min(1.0, 1.0 - (cand.ram_requerida_gb / max(0.1, ram_disponible_gb))))
    seguridad_lic = 1.0
    madurez = max(0.0, min(1.0, float(cand.madurez)))
    score = round(viabilidad_hw * 0.4 + seguridad_lic * 0.4 + madurez * 0.2, 4)
    return {"admitido": True, "score": score, "motivo": "OK"}


class GeneradorWrapperCLI:
    """Genera wrappers CLI->JSON auditados (estilo CLI-Anything) en sandbox (ADR-041)."""

    def __init__(self, builder: ConstructorCapacidades) -> None:
        self.builder = builder

    def generar_wrapper(
        self,
        capability_id: str,
        version: str,
        nombre_funcion: str,
        *,
        descripcion: str = "Wrapper CLI-JSON generado en sandbox",
    ) -> CapacidadRegistrada:
        import re as _re

        fn_limpia = str(nombre_funcion or "").strip()
        if not fn_limpia or not _re.fullmatch(r"[A-Za-z0-9_.\-]{1,80}", fn_limpia):
            raise ValueError(f"Nombre de funcion invalido o inseguro para wrapper: {nombre_funcion!r}")
        codigo = (
            "import json\n"
            "def ejecutar_wrapper(entrada: dict) -> str:\n"
            "    if not isinstance(entrada, dict):\n"
            "        raise ValueError('Se esperaba un diccionario JSON')\n"
            f"    return json.dumps({{'ok': True, 'accion': {fn_limpia!r}, 'entrada': entrada}})\n"
        )
        pruebas = (
            "import json, unittest\n"
            "from capability import ejecutar_wrapper\n"
            "class TestWrapper(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        data = json.loads(ejecutar_wrapper({'x': 1}))\n"
            "        self.assertTrue(data['ok'])\n"
            "    def test_invalido(self):\n"
            "        with self.assertRaises(ValueError):\n"
            "            ejecutar_wrapper('mal')\n"
        )
        return self.builder.construir_en_sandbox(
            capability_id,
            version,
            codigo,
            codigo_pruebas=pruebas,
            metadatos={"descripcion": descripcion, "tipo": "cli_wrapper_json"},
        )
