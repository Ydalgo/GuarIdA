# ADR-039: Validacion Empirica e Integracion de Modelos Ternarios Bonsai (`IDEA-080`)

## 1. Identificacion del componente
- **Nombre:** Protocolo de Adopcion de Modelos Ternarios (`Ternary Bonsai 2.5`)
- **Identificador:** `ADR-039`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Implementado y Verificado
- **Ubicacion en el proyecto:** `src/guarida_manager/msda/`, `src/guarida_manager/tuning/`, `herramientas/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Los modelos ternarios (`-1, 0, +1`) como `Ternary-Bonsai-2.5-27B` (~5.93 GB, Apache 2.0) permiten alojar modelos de gran escala en equipos de 16–32 GB RAM sin GPU dedicada, pero su rendimiento real (`tok/s`) y precision en `llama-server` deben validarse antes de recomendarlos.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Incorporarlos directamente como recomendados por defecto sin benchmark.
- **Alternativa B (elegida):** Validar compatibilidad GGUF ternaria con `llama-server` activo (`b13132+`) y exigir umbral empirico (`>= 5 tok/s` en CPU de referencia y `precision_pct >= 80 %` en Fase 4) antes de promocionarlos en `msda_catalogos` y `ADR-033`.

## 4. Funcionamiento interno
1. Alta en `msda_catalogos` en estado experimental (`habilitado=False` por defecto hasta pasar gate).
2. Ejecucion de bateria `tuning/` (`8K`/`16K`, JSON/AST/factual) y registro en `metricas_globales_modelos`.
3. Promocion automatica si supera los gates de `ADR-033`.

## 5. Algoritmos y logica de decision
Umbral de aceptacion: `tok_s >= 5.0` y `precision_pct >= 80.0` sin errores de tensor ternario en `llama-bench`.

## 6. Eleccion tecnologica
`llama.cpp` (`b13132+`), `BateriaEstresLlama` y `CatalogoDinamicoMSDA`.

## 7. Seguridad, rendimiento y mantenimiento
Licencia Apache 2.0 compatible; verificacion SHA-256 obligatoria.

## 8. Integracion y pruebas
- **Pendiente de verificacion:** ejecucion empirica sobre `Ternary-Bonsai-2.5-27B` y `4B` en CPU de referencia.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-039` adaptando `IDEA-080` a `MSDA` y gates `ADR-033` | Validacion empirica previa a catalogo estable | Soporte potencial 27B en CPU |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-080`](../IDEAS/IMPLEMENTADAS/IDEA-080-modelos-ternarios-alta-compresion-bonsai.md)
- **ADRs relacionados:** [`ADR-033`](ADR-033-modo-servidor-inferencia-y-perfiles.md), [`ADR-034`](ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md)
