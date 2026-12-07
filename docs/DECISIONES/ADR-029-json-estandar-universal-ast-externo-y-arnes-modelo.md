# FICHA DE DOCUMENTACION TECNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre que es, por que existe, que alternativas hubo, que se eligio, como funciona realmente, que algoritmos usa, con que tecnologia esta hecho, que riesgos tiene, que pruebas pasa y como evoluciono.

## 1. Identificacion del componente

- **Nombre:** Estandarizacion JSON Universal v2, Integracion Externa `ast-grep` y Arnes Programatico de Modelos
- **Identificador:** ADR-029
- **Version:** 1.0
- **Fecha de creacion:** 2026-12-07
- **Ultima modificacion:** 2026-12-07
- **Estado:** Implementado y Verificado
- **Ubicacion en el proyecto:** `src/guarida_manager/json_estandar.py`, `src/guarida_manager/arnes_modelo.py`, `src/guarida_manager/downloader/tools.py`, `src/guarida_manager/proyectos.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/web/server.py`, `src/guarida_manager/apoyo_clinico.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**Que problema queremos resolver?**

1. `json_estandar.py` v1 presentaba puntos ciegos ante modelos razonadores (`<think>...</think>` con llaves internas), multiples bloques JSON en prosa, saltos de linea crudos dentro de strings, claves sin comillas y reemplazos globales de `true/false/null` que podian alterar cadenas como `"nullable"`, ademas de no aplicarse todavia en el rol `CODER` (`web/server.py`), respuestas MCP (`mcp/server.py` usaba `indent=2`) ni datos multimodales clinicos (`apoyo_clinico.py`).
2. Los modelos locales pequenos necesitaban herramientas programaticas externas y deterministicas para buscar patrones AST multi-lenguaje (`ast-grep`), podar fragmentos largos por frases sin perder citas, inspeccionar lineas quirurgicamente, calcular sin alucinar y verificar sus propias referencias.

## 3. Analisis de alternativas y decisiones

- **Alternativa A:** Usar librerias externas pesadas (`json_repair`, `tree-sitter` compilado obligatorio, `LLMLingua-2` con PyTorch). Descartado como requisito base porque rompe la ligereza del Python embebido portable en equipos con pocos recursos.
- **Alternativa B (Elegida):** Evolucionar `json_estandar.py` con un escaner lexico consciente de cadenas en Python puro, aprovisionar `ast-grep` (`sg`) como binario portable opcional en `binarios/herramientas/` con fallback determinista a `ArbolNodosCodigo` + regex de metavariables, e introducir `arnes_modelo.py` conectado tanto al RAG como a MCP.

## 4. Funcionamiento interno

1. **`json_estandar.py` v2:**
   - Limpia bloques `<think>...</think>`, escanea bloques `{...}`/`[...]` balanceados respetando comillas/escapes, elimina comentarios `//` y `/* */` solo fuera de cadenas, escapa `\n/\r/\t` literales dentro de cadenas, entrecomilla claves `{k: v}`, normaliza literales Python fuera de cadenas, cierra truncamientos, aplica `valores_defecto` y `tipos_esperados`, y provee `instruccion_salida_json_compacta` + `extraer_llamadas_herramienta_universal`.
   - Aplicado en el rol `CODER` (`web/server.py`), en todas las respuestas `tools/call` y `servir_stdio` de `ServidorMCPGuarida` (`compacto=True`), y en los prompts de `apoyo_clinico.py`.
2. **`ast-grep` en `GestorHerramientasBunker` (`downloader/tools.py`):**
   - Registrada la herramienta `ast-grep` (`ast-grep.exe` / `sg`) para Windows y Linux x64.
3. **Arnes Programatico (`arnes_modelo.py`):**
   - `buscar_patron_ast_externo`: ejecuta `ast-grep run --pattern ... --json=compact` si el binario esta disponible, o fallback en Python puro con soporte de metavariables `$VAR` y `$$$ARGS` + `ArbolNodosCodigo`.
   - `analizar_consulta_para_recuperacion` y `podar_fragmento_por_frases` (integrado en `GestorProyectos.buscar_contexto_hibrido` cuando existe presupuesto de tokens): conserva frases relevantes + ventana vecina + cabecera `[Fuente: ...]`.
   - `leer_ventana_lineas_segura`, `evaluar_calculo_seguro` (AST sin `eval`) y `verificar_anclas_respuesta`, expuestos en MCP mediante `guarida_buscar_patron_ast`, `guarida_inspeccionar_lineas`, `guarida_calcular_expresion` y `guarida_verificar_respuesta`.

## 5. Algoritmos y logica de decision

- **Escaner consciente de comillas:** automata de 1 pasada `O(N)` que distingue interior vs. exterior de literales `'...'` y `"..."` con soporte de `\"`, evitando falsos reemplazos sobre URLs o palabras con subcadenas `null`/`true`.
- **Poda extractiva con ventana vecina:** puntuacion por solape lexico + bonificacion `+3.5` por anclas exactas (articulos, identificadores, rutas) + `+0.4` por presencia de cifras/referencias, seleccionando hasta `max_frases` nucleos con `±1` frase adyacente y marcador `[...]`.

## 6. Eleccion tecnologica

Python 3.12 estandar (`ast`, `json`, `re`, `subprocess`, `operator`) + binario opcional `ast-grep` (Rust / Tree-sitter, licencia MIT).

## 7. Seguridad, rendimiento y mantenimiento

- `evaluar_calculo_seguro` usa `ast.parse(..., mode="eval")` con lista blanca estricta de operadores y tope de exponente (`<=100`), impidiendo ejecucion arbitraria o DoS.
- `leer_ventana_lineas_segura` y `buscar_patron_ast_externo` bloquean *path traversal* fuera del proyecto y archivos sensibles (`.env*`, `*.pem`, `*.key`, `id_rsa`).
- La serializacion MCP compacta ahorra un 25-35 % de tokens en cada respuesta de herramienta.

## 8. Integracion y pruebas

- Validado mediante `tests/test_json_estandar.py`, `tests/test_arnes_modelo.py`, `tests/test_tools.py`, `tests/test_proyectos.py` y `tests/test_estructura_rutas.py`.

## 9. Historial de cambios y evolucion

| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-07 | `json_estandar` v2 universal + `ast-grep` + `arnes_modelo.py` | Mejorar cualquier modelo mediante herramientas programaticas | Mayor fiabilidad JSON, menor gasto de tokens y AST externo |

## 10. Referencias y trazabilidad

- **Ideas relacionadas:** [`IDEA-078`](../IDEAS/IMPLEMENTADAS/IDEA-078-hibridacion-avanzada-indexacion-y-compresion-contexto.md), [`IDEA-079`](../IDEAS/IMPLEMENTADAS/IDEA-079-arnes-cognitivo-herramientas-programaticas-mejora-modelos.md), [`IDEA-012`](../IDEAS/IMPLEMENTADAS/IDEA-012-evolucion-grafo-ast-y-mcp-estilo-codegraph.md)
- **Modulos relacionados:** [`docs/MODULOS/arnes_modelo_y_json_estandar.md`](../MODULOS/arnes_modelo_y_json_estandar.md), [`docs/MODULOS/proyectos_rag_y_grafo_ast.md`](../MODULOS/proyectos_rag_y_grafo_ast.md)
