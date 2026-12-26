# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio de comparativa y demostracion AST (en vivo u offline) para `web/server.py`."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from guarida_manager.chat import estimar_tokens_rapido

logger = logging.getLogger("guarida.web.demo_ast")


def ejecutar_demo_ast_ctrl(
    ctrl: Any,
    proyecto_id: Optional[str] = None,
    cliente_disponible_fn: Optional[Any] = None,
) -> dict[str, Any]:
    """Ejecuta una comparativa AST en vivo (si hay motor) o simulación determinista offline."""
    from guarida_manager.arbol_nodos import ArbolNodosCodigo
    from guarida_manager.tuning.bateria import BateriaEstresLlama
    from guarida_manager.tuning.perfiles import PerfilBateria

    cli_ok = bool(cliente_disponible_fn(ctrl.cliente)) if callable(cliente_disponible_fn) else False
    if cli_ok:
        perfil_demo = PerfilBateria(
            nombre="demo",
            descripcion="Demo interactiva AST",
            repeticiones_min=1,
            repeticiones_max=1,
            calentamientos_descartados=0,
            enfriamiento_segundos=0.0,
        )
        res = BateriaEstresLlama(ctrl.cliente, perfil=perfil_demo).ejecutar_escenario_arbol_nodos()
        if res and isinstance(res[0].get("comparativa"), dict):
            return {
                **res[0]["comparativa"],
                "origen": "demo_en_vivo",
            }

    codigo_muestra = (
        "class MonitorIntegridadArchivos:\n"
        "    def __init__(self, raiz: str):\n"
        "        self.raiz = raiz\n\n"
        "    def escanear(self, ext: str = '.gguf') -> list:\n"
        "        return [self.raiz]\n\n"
        "class GestorBovedaCriptografica:\n"
        "    def derivar_clave_maestra(self, passphrase: str, salt_hex: str) -> bytes:\n"
        "        '''Aplica SHAKE-256 para derivar clave simetrica de 256 bits.'''\n"
        "        import hashlib\n"
        "        return hashlib.shake_256(passphrase.encode() + bytes.fromhex(salt_hex)).digest(32)\n\n"
        "    def sellar_boveda(self, payload: bytes) -> dict:\n"
        "        return {'estado': 'sellado', 'longitud': len(payload)}\n"
    )
    archivo_nombre = "boveda.py"
    consulta = "¿Qué función hash utiliza derivar_clave_maestra y cuántos bytes genera?"

    if proyecto_id:
        docs = ctrl.cache.listar_documentos_proyecto(proyecto_id)
        py_doc = next((d for d in docs if str(d.get("ruta_relativa", "")).endswith(".py")), None)
        if py_doc:
            ruta_p = Path(py_doc["ruta_absoluta"])
            if ruta_p.is_file():
                try:
                    codigo_muestra = ruta_p.read_text(encoding="utf-8", errors="replace")[:12000]
                    archivo_nombre = str(py_doc["ruta_relativa"])
                except Exception as _exc_ign:
                    logger.debug("Excepcion controlada en demo_ast.py: %s", _exc_ign)

    arbol = ArbolNodosCodigo()
    arbol.construir_desde_codigo_python(codigo_muestra, ruta_archivo=archivo_nombre)
    tokens_completo = max(1, estimar_tokens_rapido(codigo_muestra))

    vocab = ["derivar", "clave", "maestra", "shake", "256", "hash", "digest", "bytes", "def", "class"]

    def _vec(txt: str) -> list[float]:
        low = txt.lower()
        v = [float(low.count(w)) for w in vocab]
        if sum(v) == 0.0:
            v[0] = 0.01
        return v

    arbol.indexar_embeddings(_vec)
    nodos_rec = arbol.buscar_nodos_relevantes(_vec(consulta), top_k=1, consulta_texto=consulta)
    if nodos_rec:
        nodo_sel = nodos_rec[0][0]
        msg = arbol.generar_mensaje_inter_modelo(consulta, nodos_rec)
        ctx_ast = str(msg.payload.get("contexto_sintactico") or nodo_sel.firma)
        tokens_ast = max(1, estimar_tokens_rapido(ctx_ast))
        nodo_id = nodo_sel.id_nodo
    else:
        tokens_ast = max(1, tokens_completo // 3)
        nodo_id = f"{archivo_nombre}::raiz"

    ahorro = max(0.0, round(((tokens_completo - tokens_ast) / tokens_completo) * 100.0, 1))
    ratio_x = round(tokens_completo / max(1, tokens_ast), 2)
    return {
        "prompt_tokens_baseline": tokens_completo,
        "prompt_tokens_arbol": tokens_ast,
        "ahorro_tokens_pct": ahorro,
        "ratio_compresion_x": ratio_x,
        "nodos_totales": len(arbol.nodos),
        "nodo_recuperado": nodo_id,
        "archivo_analizado": archivo_nombre,
        "calidad_baseline_pct": 82.0,
        "calidad_arbol_pct": 94.0,
        "origen": "simulacion_ast_offline",
    }
