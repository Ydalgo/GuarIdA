# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Orquestador de las baterias de evaluacion integral de GuarIdA (ADR-031 / IDEA-092)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from guarida_manager.evaluacion.benchmarks.coding.project_runner import (
    CATEGORIAS_NORMA_SOPORTADAS,
    GenerarParcheB4Fn,
    evaluar_proyectos_funcionales_b4,
)
from guarida_manager.evaluacion.benchmarks.tools.bca import (
    InvocarAgenteFn,
    evaluar_benchmark_agentico,
)
from guarida_manager.evaluacion.benchmarks.tools.bca_servicios import (
    InvocarAgenteServiciosFn,
    evaluar_benchmark_servicios_bca_s,
)
from guarida_manager.evaluacion.datasets.ground_truth import cargar_banco_ground_truth
from guarida_manager.evaluacion.integration.ablation import (
    EjecutarVarianteFn,
    ejecutar_prueba_ablacion,
)
from guarida_manager.evaluacion.integration.embedding_matrix import (
    GenerarFn,
    RecuperarFn,
    evaluar_matriz_combinaciones,
)


class EvaluadorIntegralGuarIdA:
    """Coordina B2 (matriz Embedding x Generativo y ablacion) sobre el banco Ground-Truth."""

    def ejecutar_b2_combinaciones(
        self,
        embeddings_ids: list[str],
        generativos_ids: list[str],
        recuperar_fn: RecuperarFn,
        generar_fn: GenerarFn,
        split: str = "TEST",
        modalidad: str = "STANDARD",
        categoria_norma: Optional[str] = None,
        ejecutar_variante_fn: Optional[EjecutarVarianteFn] = None,
    ) -> dict[str, Any]:
        """Ejecuta la bateria B2 manteniendo separados los resultados de combinacion y ablacion."""
        casos = cargar_banco_ground_truth(
            split=split,
            categoria_norma=categoria_norma,
            modalidad=modalidad,
        )
        res_matriz = evaluar_matriz_combinaciones(
            embeddings_ids=embeddings_ids,
            generativos_ids=generativos_ids,
            recuperar_fn=recuperar_fn,
            generar_fn=generar_fn,
            casos=casos,
            split=split,
            modalidad=modalidad,
        )
        res_ablacion = (
            ejecutar_prueba_ablacion(
                ejecutar_variante_fn=ejecutar_variante_fn,
                casos=casos,
                split=split,
                modalidad=modalidad,
            )
            if ejecutar_variante_fn is not None
            else None
        )
        return {
            "bateria": "B2_combinaciones",
            "fecha": datetime.now(timezone.utc).isoformat(),
            "split": split,
            "modalidad": modalidad,
            "categoria_norma": categoria_norma or "TODAS",
            "matriz_combinaciones": res_matriz,
            "ablacion": res_ablacion,
        }

    def ejecutar_b3_agentico(
        self,
        invocar_agente_fn: InvocarAgenteFn,
        capa: str = "integracion",
        modalidad: str = "STANDARD",
    ) -> dict[str, Any]:
        """Ejecuta la bateria B3 (Benchmark de Capacidades Agenticas BCA-01..10)."""
        res_bca = evaluar_benchmark_agentico(
            invocar_agente_fn=invocar_agente_fn,
            capa=capa,
            modalidad=modalidad,
        )
        return {
            "bateria": "B3_agentico_bca",
            "fecha": datetime.now(timezone.utc).isoformat(),
            **res_bca,
        }

    def ejecutar_b3_servicios(
        self,
        invocar_agente_fn: InvocarAgenteServiciosFn,
        modalidad: str = "STANDARD",
    ) -> dict[str, Any]:
        """Ejecuta la subcategoria BCA-S (gestion de servicios y flujos SIL)."""
        res_s = evaluar_benchmark_servicios_bca_s(
            invocar_agente_fn=invocar_agente_fn,
            modalidad=modalidad,
        )
        return {
            "bateria": "B3_servicios_bca_s",
            "fecha": datetime.now(timezone.utc).isoformat(),
            **res_s,
        }

    def ejecutar_b4_funcional(
        self,
        generar_parche_fn: GenerarParcheB4Fn,
        modalidad: str = "STANDARD",
        categoria_norma: Optional[str] = None,
    ) -> dict[str, Any]:
        """Ejecuta la bateria B4 (proyectos multiarchivo en entorno aislado)."""
        res_b4 = evaluar_proyectos_funcionales_b4(
            generar_parche_fn=generar_parche_fn,
            modalidad=modalidad,
            categoria_norma=categoria_norma,
        )
        return {
            "bateria": "B4_funcional",
            "fecha": datetime.now(timezone.utc).isoformat(),
            "categoria_norma": categoria_norma or "TODAS",
            **res_b4,
        }

    def ejecutar_suite_norma(
        self,
        categoria_norma: str,
        embeddings_ids: Optional[list[str]] = None,
        generativos_ids: Optional[list[str]] = None,
        recuperar_fn: Optional[RecuperarFn] = None,
        generar_fn: Optional[GenerarFn] = None,
        invocar_agente_fn: Optional[InvocarAgenteFn] = None,
        generar_parche_fn: Optional[GenerarParcheB4Fn] = None,
    ) -> dict[str, Any]:
        """Despacha baterias B2/B3/B4 alineadas con una categoria NORMA sin mezclar sus scores."""
        cat = str(categoria_norma or "QUICK").strip().upper()
        if cat not in CATEGORIAS_NORMA_SOPORTADAS:
            raise ValueError(f"Categoria NORMA no soportada: '{categoria_norma}'")
        mod = "QUICK" if cat == "QUICK" else "STANDARD"
        resultados: dict[str, Any] = {}

        if cat in ("QUICK", "DOCS", "DATA", "INTEGRATION", "SECURITY", "REGRESSION", "COMPLIANCE") and recuperar_fn and generar_fn:
            resultados["B2"] = self.ejecutar_b2_combinaciones(
                embeddings_ids=embeddings_ids or ["bge-m3-q4"],
                generativos_ids=generativos_ids or ["local"],
                recuperar_fn=recuperar_fn,
                generar_fn=generar_fn,
                modalidad=mod,
                categoria_norma=None if cat in ("QUICK", "REGRESSION", "COMPLIANCE") else cat,
            )
        if cat in ("QUICK", "SECURITY", "INTEGRATION", "COMPLIANCE") and invocar_agente_fn:
            resultados["B3"] = self.ejecutar_b3_agentico(
                invocar_agente_fn=invocar_agente_fn,
                modalidad=mod,
            )
        if cat in ("QUICK", "CODE", "SECURITY", "REGRESSION", "CHANGES", "DEPLOY") and generar_parche_fn:
            resultados["B4"] = self.ejecutar_b4_funcional(
                generar_parche_fn=generar_parche_fn,
                modalidad=mod,
                categoria_norma=cat if cat in ("CODE", "SECURITY") else None,
            )

        return {
            "categoria_norma": cat,
            "modalidad": mod,
            "baterias_ejecutadas": list(resultados.keys()),
            "resultados": resultados,
        }
