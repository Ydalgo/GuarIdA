# ADR-070: Modos Bunker Activo vs Semi-Bunker Seguro y Prefiltro Determinista Anti-Inyeccion

## 1. Identificacion del componente
- **Nombre:** `PrefiltroInyeccion`, `PoliticaModoSeguridad` e integracion en `BrowserGuard`
- **Identificador:** `ADR-070`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-24`
- **Estado:** Implementado y Verificado
- **Ubicacion en el proyecto:** `src/guarida_manager/security/prefiltro_inyeccion.py`, `src/guarida_manager/security/browser_guard.py`, `src/guarida_manager/security/__init__.py`, `tests/test_prefiltro_inyeccion.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Para permitir un modo **Semi-Bunker Seguro** con acceso controlado a MCP, busquedas web y navegacion efimera (`BrowserGuard`) sin exponer el sistema a ataques de *prompt injection* (directa o indirecta en comentarios HTML, CSS oculto, caracteres invisibles o Base64), faltaba una capa determinista programatica previa al modelo de lenguaje que limpiara, puntuara y aislara con *nonce* cualquier dato externo no confiable.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Confiar solo en instrucciones en el *system prompt* para ignorar inyecciones.
- **Alternativa B (descartada):** Exigir un LLM generativo pesado como filtro previo obligatorio (alto coste de VRAM y vulnerable a su propia inyeccion).
- **Alternativa C (elegida):** Prefiltro programatico determinista (`< 1 ms`, `0 VRAM`) con normalizacion Unicode NFKC, limpieza de texto oculto, neutralizacion de delimitadores, reglas bilingues `ES`/`EN`/`SV`, deteccion de Base64 ofuscado, cuarentena con *nonce* por turno y un *hook* opcional (`clasificador_semantico`) para acoplar en el futuro el stack de `IDEA-099` (`laya-multilingual-onnx-int4`), junto a los perfiles explicitos `bunker` y `semi_bunker`.

## 4. Funcionamiento interno
1. `obtener_politica_seguridad("bunker" | "semi_bunker")` devuelve una `PoliticaModoSeguridad` inmutable que define permisos de red, `BrowserGuard`, MCP externo, `max_hop_depth_mcp`, DLP de salida, prefiltro obligatorio y aprobacion humana.
2. `PrefiltroInyeccion.analizar(texto, origen=...)`:
   - Inspecciona el texto normalizado (sin caracteres invisibles) frente a reglas ponderadas y bloques Base64.
   - Elimina comentarios HTML, `<script>/<style>/<noscript>`, bloques ocultos (`display:none`, `visibility:hidden`, `opacity:0`, `aria-hidden="true"`) y neutraliza delimitadores falsos (`<system>`, `<|im_start|>`, `</datos>`, etc.).
   - Si hay `clasificador_semantico`, aplica `max(riesgo, riesgo_semantico)` en modo *fail-safe*.
   - Envuelve el contenido limpio en `<dato_externo_<nonce> origen="..." confianza="baja">...</dato_externo_<nonce>>` o lo bloquea si supera `umbral_bloqueo`.
3. `BrowserGuard.sanitizar_dom_extraido()` ejecuta el prefiltro tanto sobre el HTML crudo como sobre el Markdown resultante, devolviendo `riesgo_inyeccion`, `es_inyeccion`, `accion` y `senales`.

## 5. Algoritmos y logica de decision
- Riesgo aditivo acotado en `[0.0, 1.0]` con pesos por familia de ataque (`ignorar_instrucciones`, `revelar_prompt_sistema`, `exfiltracion_externa`, `escalada_o_bypass`, `invocacion_herramienta_forzada`, `comando_destructivo`, `base64:*`, `delimitador_falso`, `contenido_oculto_con_senal`).
- Umbrales por defecto: `umbral_cuarentena = 0.35`, `umbral_bloqueo = 0.80`.

## 6. Eleccion tecnologica
Python 3.12 (biblioteca estandar: `re`, `unicodedata`, `base64`, `html`, `secrets`), cero dependencias externas nuevas.

## 7. Seguridad, rendimiento y mantenimiento
- Ejecucion en `< 1 ms` por entrada (`8/8` tests en `0.002s`).
- Ninguna dependencia pesada; *fail-safe* si el hook semantico opcional falla.
- No sustituye a `BrokerZeroTrust`, `ControladorEncadenamientoMCP`, `InspectorDLPSalida` ni `VerificadorLineasRojas`: actua como primera barrera en defensa en profundidad.

## 8. Integracion y pruebas
- **`tests/test_prefiltro_inyeccion.py`:** `8/8 OK` (`0.002s`).
- **`tests/test_security_critical.py`:** `17/17 OK` (`9.133s`).

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-24 | Creacion de `prefiltro_inyeccion.py`, integracion en `BrowserGuard` y `ADR-070` | Habilitar modo Semi-Bunker con defensa anti-inyeccion determinista | Primera capa `< 1 ms` y `0 VRAM` |

## 10. Referencias y trazabilidad
- **ADRs relacionados:** [`ADR-047`](ADR-047-security-core-zero-trust-y-boveda.md), [`ADR-049`](ADR-049-defensa-amenazas-multiagente-y-mcp.md), [`ADR-051`](ADR-051-data-loss-prevention-y-egress-allowlist.md), [`ADR-056`](ADR-056-navegacion-web-browserguard-playwright-mcp.md).
- **Ideas vinculadas:** [`IDEA-099`](../IDEAS/EN_DESARROLLO/IDEA-099-hibridacion-cascada-decisores-multilingues.md), [`IDEA-100`](../IDEAS/PENDIENTES/IDEA-100-proteccion-claves-tpm-y-key-wrapping.md).
