# FICHA DE DOCUMENTACION TECNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre que es, por que existe, que alternativas hubo, que se eligio, como funciona realmente, que algoritmos usa, con que tecnologia esta hecho, que riesgos tiene, que pruebas pasa y como evoluciono.

## 1. Identificacion del componente

- **Nombre:** Modulo de Arnes Programatico de Modelos y Estandarizacion JSON (`arnes_modelo` + `json_estandar`)
- **Identificador:** MOD-ARNES-JSON
- **Version:** 1.0
- **Fecha de creacion:** 2026-12-07
- **Ultima modificacion:** 2026-12-07
- **Estado:** Implementado
- **Ubicacion en el proyecto:** `src/guarida_manager/json_estandar.py`, `src/guarida_manager/arnes_modelo.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

Los modelos locales pequenos y cuantizados requieren soporte determinista externo para no desperdiciar tokens en JSON indentado, no fallar por errores menores de sintaxis JSON o bloques `<think>`, consultar patrones AST multi-lenguaje, recortar prosa irrelevante en contextos cortos y evitar errores aritmeticos o citas inexistentes.

## 3. Analisis de alternativas y decisiones

Se eligio una capa determinista 100 % en Python estandar acoplada opcionalmente al binario portable `ast-grep` (`sg`) gestionado en `binarios/herramientas/`, evitando dependencias pesadas como PyTorch en tiempo de ejecucion.

## 4. Funcionamiento interno

- **`json_estandar.py`:** expone `importar_json_tolerante`, `exportar_json_estandar`, `instruccion_salida_json_compacta` y `extraer_llamadas_herramienta_universal`.
- **`arnes_modelo.py`:** expone `analizar_consulta_para_recuperacion`, `podar_fragmento_por_frases`, `comprimir_contexto_rag_por_frases`, `buscar_patron_ast_externo`, `leer_ventana_lineas_segura`, `evaluar_calculo_seguro` y `verificar_anclas_respuesta`.

## 5. Algoritmos y logica de decision

Escaner lexico `O(N)` consciente de cadenas para reparacion JSON, puntuacion extractiva de frases con ventana `±1` para poda RAG sin perdida de cabeceras `[Fuente: ...]`, traduccion de metavariables `$VAR`/`$$$ARGS` cuando `ast-grep` no esta presente y evaluador matematico sobre `ast.Expression`.

## 6. Eleccion tecnologica

Biblioteca estandar de Python 3.12 + `ast-grep` CLI opcional (`--json=compact`).

## 7. Seguridad, rendimiento y mantenimiento

Confinamiento estricto al directorio del proyecto, bloqueo de secretos (`.env`, claves privadas), timeout en subprocesos `ast-grep` y prohibicion de `eval()` dinamico.

## 8. Integracion y pruebas

Integrado en `proyectos.py`, `mcp/server.py`, `web/server.py`, `apoyo_clinico.py` y `downloader/tools.py`. Cubierto por `tests/test_json_estandar.py` y `tests/test_arnes_modelo.py`.

## 9. Historial de cambios y evolucion

| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-07 | Creacion de `arnes_modelo.py` y evolucion `json_estandar.py` v2 | Potenciar modelos locales con herramientas programaticas | Menor consumo de tokens y mayor precision |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** [`ADR-029`](../DECISIONES/ADR-029-json-estandar-universal-ast-externo-y-arnes-modelo.md), [`ADR-028`](../DECISIONES/ADR-028-evolucion-grafo-ast-y-mcp-codegraph.md)
- **Ideas relacionadas:** [`IDEA-078`](../IDEAS/IMPLEMENTADAS/IDEA-078-hibridacion-avanzada-indexacion-y-compresion-contexto.md), [`IDEA-079`](../IDEAS/IMPLEMENTADAS/IDEA-079-arnes-cognitivo-herramientas-programaticas-mejora-modelos.md)
