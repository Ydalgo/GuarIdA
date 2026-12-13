# ADR-040: Modelos Abliterated Auditados en MSDA y Descarte de Heretic en Nucleo (`IDEA-081`)

## 1. Identificacion del componente
- **Nombre:** Politica de Modelos `Abliterated` en `MSDA` y Exclusion de `Heretic` del Nucleo
- **Identificador:** `ADR-040`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Aprobado (enfoque acotado) / Pendiente de alta de modelos
- **Ubicacion en el proyecto:** `src/guarida_manager/msda/catalogos.py`, `src/guarida_manager/downloader/compliance.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
La categoria `uncensored` (I+D privado, red teaming defensivo) requiere variantes medias (4B–9B) en espanol, pero ejecutar herramientas de *abliteration* (`Heretic`/`OBLITERATUS`) sobre pesos completos Safetensors en CPU/32GB RAM tiene un coste computacional excesivo para el usuario final.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Integrar `Heretic` / `OBLITERATUS` dentro del nucleo portable de GuarIdA.
- **Alternativa B (elegida):** Incorporar unicamente variantes GGUF `abliterated` ya procesadas, con licencia verificada (p. ej. Apache 2.0) y evaluadas en espanol en Fase 4 dentro de `msda_catalogos` (`categoria="uncensored"`).

## 4. Funcionamiento interno
Evaluacion previa en Fase 4 (precision JSON/AST/espanol) + cumplimiento de licencia + alta en `CatalogoDinamicoMSDA` con SHA-256 verificado.

## 5. Algoritmos y logica de decision
Mismos umbrales de precision que `ADR-033`; rechazo de variantes sin licencia compatible o con degradacion severa en espanol.

## 6. Eleccion tecnologica
`CatalogoDinamicoMSDA` (`msda.db`) y `compliance.py`.

## 7. Seguridad, rendimiento y mantenimiento
Evita dependencias pesadas de PyTorch/Safetensors en el runtime portable para *abliteration* local.

## 8. Integracion y pruebas
- **Pendiente de verificacion:** benchmark en espanol de candidatos `Qwen3.5-9B-abliterated` / `Qwen3.5-4B-abliterated`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-040` acotando `IDEA-081` (descartado `Heretic` en nucleo) | Evitar sobrecoste RAM/PyTorch en equipo modesto | Catalogo `uncensored` ligero |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-081`](../IDEAS/PLANIFICADAS/IDEA-081-modelos-abliterated-y-herramienta-heretic-local.md), [`IDEA-087`](../IDEAS/DESCARTADAS/IDEA-087-servicios-cloud-abliteration-y-stack-completo-auto-ontology.md)
