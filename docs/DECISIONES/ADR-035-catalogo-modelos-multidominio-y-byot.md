# ADR-035: Expansion de Catalogo Dinamico por Dominio y Flujo BYOT (`IDEA-075`)

## 1. Identificacion del componente
- **Nombre:** Catalogo Multidominio (`medical`, `legal`, `math`, `finance`, `secops`) y Flujo BYOT
- **Identificador:** `ADR-035`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Planificado sobre MSDA)
- **Ubicacion en el proyecto:** `src/guarida_manager/msda/catalogos.py`, `src/guarida_manager/downloader/search.py`, `src/guarida_manager/roles.py`, `src/guarida_manager/inference_server/gates.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`CatalogoModelos` nacio con 6 categorias genericas (`chat`, `coder`, `embedding`, `reasoning`, `uncensored`, `vision`). Con el crecimiento hacia apoyo clinico (`ADR-025`), RAG por especialidad (`ADR-026`) y enrutamiento por perfiles (`ADR-033`), se requiere soportar categorias verticales (`medical`, `legal`, `math`, `finance`, `secops`) sin editar Python y con descarga segura para repositorios *gated* (BYOT).

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Seguir anadiendo entradas estaticas en `CatalogoModelos.MODELOS`.
- **Alternativa B (elegida, adaptada a `ADR-034`):** Registrar modelos especialistas y sus requisitos directamente en `msda_catalogos` (`categoria="modelos"`) con cuantizacion minima recomendada (`Q5_K_M`/`Q8_0` en `medical`/`math`), conectores API oficiales y flujo BYOT cifrado en boveda local.

## 4. Funcionamiento interno
1. Alta/sincronizacion en `CatalogoDinamicoMSDA` con campo `dominio` y `cuantizacion_minima_recomendada`.
2. Descarga anonima por defecto (`Hugging Face` publico / `Ollama Registry`); para modelos *gated* o proveedores (`ModelScope`, `Kaggle`, `Civitai`), asistente BYOT de 3 pasos guardando el token cifrado sin exponerlo al LLM ni reenviar `Authorization` en redirecciones CDN.
3. Enrutado compatible con `ADR-033` (gates de admision por dominio).

## 5. Algoritmos y logica de decision
Reglas anti-baneo deterministas: max 1-2 descargas concurrentes por proveedor, respeto de `Retry-After` en HTTP `429`, aborto inmediato en `401/403` y validacion obligatoria de SHA-256 (`fail-closed`).

## 6. Eleccion tecnologica
Python 3.12, `MotorMSDA` (`msda.db`), `DescargadorSeguro` (`downloader/core.py`) y cifrado local existente.

## 7. Seguridad, rendimiento y mantenimiento
Tokens aislados del contexto LLM; cero *scraping* HTML; validacion estricta de cabeceras GGUF antes de activar en catalogo.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de descarga BYOT simulada, bloqueo de redireccion de credenciales a CDN y alta multidominio en `CatalogoDinamicoMSDA`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-035` adaptando `IDEA-075` a `MSDA` (`ADR-034`) | Evitar edicion estatica de `models.py` | Escalabilidad multidominio |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-075`](../IDEAS/IMPLEMENTADAS/IDEA-075-catalogo-modelos-gguf-especializados-por-dominio.md)
- **ADRs relacionados:** [`ADR-033`](ADR-033-modo-servidor-inferencia-y-perfiles.md), [`ADR-034`](ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md)
