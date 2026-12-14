# ADR-036: Filtrado Programatico, Auditoria ENS/AI Act y Ciclo de Vida de Catalogo (`IDEA-076`)

## 1. Identificacion del componente
- **Nombre:** Motor de Filtrado, Auditoria ENS/AI Act y Descatalogacion sobre `MSDA`
- **Identificador:** `ADR-036`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Complementa `ADR-034` y `P5-1..P5-4`)
- **Ubicacion en el proyecto:** `src/guarida_manager/msda/catalogos.py`, `src/guarida_manager/downloader/compliance.py`, `src/guarida_manager/web/routes/models.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`ADR-034` (`MSDA-2`) ya migro los modelos a `msda_catalogos` y `P5-3` oculta modelos inviables por hardware. Falta incorporar metadatos programaticos de capacidades (`soporta_tools`, `soporta_vision`, `soporta_reasoning`, `ctx_max`), cumplimiento **ENS / EU AI Act** y estados de ciclo de vida (`activo`, `recomendado`, `oculto`, `descatalogado`, `no_viable`).

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Crear una tabla aislada `modelos_catalogo` duplicando `msda_catalogos` y `catalogo_verificado`.
- **Alternativa B (elegida):** Enriquecer el esquema JSON de `msda_catalogos` (`categoria="modelos"`) y exponer filtros deterministicos en `CatalogoDinamicoMSDA` + `/api/models/filter` y `/api/models/deprecate`.

## 4. Funcionamiento interno
1. Al sincronizar o inspeccionar GGUF (`tokenizer_config.json` / cabecera), Python detecta de forma determinista `soporta_tools`, `soporta_vision` (`mmproj`) y `ctx_max` (o `"desconocido"` si no consta).
2. `compliance.py` evalua licencia, transparencia (`training_summary_url`) y criterios ENS (procedencia, SHA-256, ejecucion 100% local).
3. El ciclo de vida marca modelos obsoletos como `descatalogado` ocultandolos por defecto en Fase 2 y permitiendo limpiar huerfanos en `datos/modelos/`.

## 5. Algoritmos y logica de decision
Clasificacion 100% determinista sin coste de inferencia LLM; recalculo automatico de `viable_gpu`/`viable_hibrido`/`viable_cpu`/`no_viable` cuando cambia el `hash_hardware`.

## 6. Eleccion tecnologica
Python 3.12, `MotorMSDA` (`msda.db`), `downloader/compliance.py` y `hardware.py`.

## 7. Seguridad, rendimiento y mantenimiento
Consultas indexadas en SQLite; fallo cerrado si un archivo local no coincide con su SHA-256 registrado.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de filtrado combinado (`dominio + tools + ENS + viable`), deteccion de capacidades GGUF y descatalogacion.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-036` adaptando `IDEA-076` a `msda_catalogos` (`ADR-034`) | Evitar duplicar tablas tras implementar `MSDA-2` | Filtrado ENS y ciclo de vida |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-076`](../IDEAS/IMPLEMENTADAS/IDEA-076-catalogo-dinamico-filtros-ens-y-descatalogacion-modelos.md)
- **ADRs relacionados:** [`ADR-034`](ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md)
