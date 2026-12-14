# ADR-045: Ingesta de Enlaces Web/Intranet Recursiva en RAG y Grafo AST (`IDEA-094`)

## 1. Identificacion del componente
- **Nombre:** Rastreador e Ingesta Web/Intranet Configurable para Proyectos RAG
- **Identificador:** `ADR-045`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto
- **Ubicacion en el proyecto:** `src/guarida_manager/busqueda_web.py`, `src/guarida_manager/proyectos.py`, `src/guarida_manager/arbol_nodos.py`, `src/guarida_manager/indice_hibrido.py`, `src/guarida_manager/worker/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Documentaciones tecnicas, wikis y portales de intranet viven en URLs; hoy `proyectos.py` solo indexa archivos locales, obligando a descargas manuales.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada para MVP):** Exigir Chromium/Playwright pesado para cualquier pagina estatica.
- **Alternativa B (elegida):** Crawler HTTP ligero BFS en Python estandar (`urllib` + `html.parser`) con 3 alcances (`unico`, `mismo_dominio`, `profundidad_x`), conectado al indexador AST/BM25+vectorial de `proyectos.py` y re-sincronizable via `Local Worker`.

## 4. Funcionamiento interno
1. Validacion de politica de búnker (bloquea URLs externas si búnker cerrado; permite excepcion explicita para intranet controlada).
2. Proteccion anti-SSRF (solo `http`/`https`, bloqueo de rangos privados salvo whitelist de intranet, limites de tamano y timeout).
3. Conversion HTML -> Markdown limpio + sanitizacion anti-*indirect prompt injection* -> `arbol_nodos.py` + `indice_hibrido.py` con trazabilidad `(url_origen, fecha_captura)`.

## 5. Algoritmos y logica de decision
Cola BFS acotada por `max_depth`, `max_pages` y deduplicacion por URL canonica y SHA-256 de contenido.

## 6. Eleccion tecnologica
Python 3.12 (`urllib`, `html.parser`), `proyectos.py`, `indice_hibrido.py` y `WorkerQueueStore`.

## 7. Seguridad, rendimiento y mantenimiento
Defensa SSRF estricta y separacion entre datos externos no confiables y prompt del sistema.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests anti-SSRF, BFS por profundidad 0..X y verificacion de bloqueo con búnker cerrado.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-045` formalizando `IDEA-094` | Integrar wikis/docs/intranet en RAG local | Proyectos mixtos codigo + web |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-094`](../IDEAS/IMPLEMENTADAS/IDEA-094-ingesta-enlaces-web-intranet-recursiva-rag.md)
- **Modulos:** [`proyectos_rag_y_grafo_ast.md`](../MODULOS/proyectos_rag_y_grafo_ast.md)
