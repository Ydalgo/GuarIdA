# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificacion de la idea

- **Titulo:** Arnes Cognitivo Programatico universal para elevar precision, recuperacion activa y fiabilidad de cualquier modelo local
- **Identificador:** IDEA-079
- **Fecha de propuesta:** 2026-12-07
- **Estado:** Pendiente (nucleo inicial implementado en [`ADR-029`](../../DECISIONES/ADR-029-json-estandar-universal-ast-externo-y-arnes-modelo.md))
- **Prioridad estimada:** Alta
- **Area del sistema afectada:** Arnes de Modelos (`arnes_modelo.py`, `json_estandar.py`), Chat Web/CLI (`web/server.py`, `chat.py`), Motor (`engine/client.py`), Servidor MCP (`mcp/server.py`), Herramientas (`downloader/tools.py`)

## 2. Origen y motivacion

**De donde surge la idea?**

Principio arquitectonico definido por el usuario: **GuarIdA debe mejorar cualquier modelo GGUF que se cargue, no solo acelerando su inferencia con `llama.cpp`, sino rodeandolo de herramientas deterministicas de programacion** que suplan sus limitaciones de memoria, sintaxis, calculo, navegacion de codigo y verificacion factual.

**Que necesidad o mejora aborda?**

Los modelos pequenos o cuantizados (`1.5B-8B Q4`) fallan predeciblemente en cinco tareas: (1) formular buenas busquedas multi-paso cuando el primer RAG no basta, (2) emitir JSON estricto sin errores de sintaxis, (3) navegar y editar codigo sin romper llaves o inventar lineas, (4) hacer operaciones aritmeticas o conteos exactos, y (5) verificar si una cifra o cita estaba realmente en el documento. Resolver estas cinco tareas en codigo determinista convierte a un modelo modesto en un asistente fiable y preciso.

## 3. Descripcion de la propuesta

Extender el nucleo creado en `arnes_modelo.py` y `json_estandar.py` hasta formar un **Arnes Cognitivo de 3 Fases (Pre-Inferencia, Intra-Inferencia y Post-Inferencia)** activo para cualquier modelo en GuarIdA:

1. **Fase 1 — Pre-Inferencia Asistida (Preparacion Determinista):**
   - Analisis de intencion, extraccion de anclas exactas y descomposicion en subconsultas (`analizar_consulta_para_recuperacion`).
   - Pre-ejecucion automatica (*Zero-Turn Tooling*): si el usuario menciona una expresion matematica, un rango `archivo.py:40-80` o un patron de simbolo claro, el arnes ejecuta la calculadora AST, `leer_ventana_lineas_segura` o `ast-grep` **antes** de llamar al LLM e inyecta el dato exacto verificado, ahorrando un turno entero de inferencia.

2. **Fase 2 — Intra-Inferencia con Bucle Universal de Herramientas Ligeras y Gramaticas GBNF:**
   - **Bucle `<tool_call>` universal en Chat y Proyectos (no restringido a modo clinico):** permitir hasta 2 micro-rondas autonomas en `ControladorWebGuarida` y `chat.py` donde cualquier modelo pueda invocar herramientas rapidas (`buscar_exacto`, `inspeccionar_lineas`, `buscar_patron_ast`, `expandir_simbolo_ast`, `calcular_expresion`), parseadas con `extraer_llamadas_herramienta_universal` (acepta JSON, JSON reparado o `clave:valor`).
   - **Restriccion por Gramatica GBNF / `json_schema` en `llama-server`:** generar automaticamente desde `json_estandar.py` la gramatica GBNF opcional para `ClienteLlamaOffline.completar_chat` cuando un rol (`CODER`, `REVIEWER`, extractor) exija estructura estricta, combinando prevencion en muestreo con reparacion post-hoc.
   - **Reescritura Quirurgica AST (`ast-grep --rewrite` + `ast.parse`):** permitir al rol `CODER` proponer transformaciones estructurales o parches `SEARCH/REPLACE` validados sintacticamente antes de tocar el worktree.

3. **Fase 3 — Post-Inferencia con Verificacion y Auto-Correccion Acotada:**
   - Ejecutar `verificar_anclas_respuesta` sobre la salida del modelo cuando `modo_rag` sea `exclusivo` o `complementario`.
   - Si el verificador detecta un archivo inexistente o una cifra no respaldada en modo `exclusivo`, lanzar una unica pasada corta de rectificacion focalizada (*"Corrige o elimina la referencia X porque no figura en los fragmentos proporcionados"*) o mostrar un aviso visual transparente de verificacion en la tarjeta de metricas del mensaje.

## 4. Beneficios esperados

- **Salto cualitativo en modelos 3B-7B:** modelos pequenos logran precision factual, aritmetica y de navegacion de codigo comparable a modelos mucho mayores sin requerir mas VRAM.
- **Ahorro de tokens y turnos:** el *Zero-Turn Tooling* y la serializacion compacta de `json_estandar.py` reducen rondas fallidas y reintentos.
- **Trazabilidad auditable:** el usuario puede ver que herramientas deterministicas asistieron al modelo y si todas las citas fueron verificadas contra las fuentes.

## 5. Riesgos, coste y dependencias

- **Latencia en bucles `<tool_call>` en CPU lenta:** si un modelo encadena herramientas innecesariamente, duplica el tiempo de respuesta. Mitigacion: limitar a maximo 2 rondas, activar *Zero-Turn Tooling* previo cuando la intencion es inequivoca y ofrecer interruptor de profundidad (`Directo` vs. `Asistido con herramientas`).
- **Falsos positivos en verificacion de cifras:** en modo `complementario` el modelo puede aportar cifras de su conocimiento general legitimamente. Mitigacion: aplicar rectificacion estricta solo en modo `exclusivo` y usar etiqueta informativa en `complementario`.

## 6. Alternativas o enfoques posibles

1. **Depender solo de Function Calling nativo de OpenAI (`/v1/chat/completions` `tools`):** muchos modelos GGUF pequenos o especializados (ej. BioMistral, modelos abliterated o cuantizaciones antiguas) tienen `chat_template` sin soporte nativo de `tools` o fallan al generar el JSON.
2. **Protocolo dual GuarIdA (`json_estandar` + `<tool_call>` tolerante + GBNF opcional, Enfoque elegido):** funciona con el 100 % de los modelos GGUF independientemente de su plantilla Jinja.

## 7. Criterio de activacion o cierre

- **Condiciones para completar las fases restantes:**
  1. Integrar el bucle `<tool_call>` universal (max 2 rondas) y *Zero-Turn Tooling* en `web/server.py` y `chat.py` usando las funciones ya listas en `arnes_modelo.py` y `json_estandar.py`.
  2. Anadir generador GBNF ligero en `json_estandar.py` para el rol `CODER` y bateria de calibracion Fase 4.
  3. Mostrar badge de verificacion documental (`verificar_anclas_respuesta`) en la UI de chat.
- **Referencias vinculadas:**
  - Nucleo implementado: [`ADR-029`](../../DECISIONES/ADR-029-json-estandar-universal-ast-externo-y-arnes-modelo.md) y [`docs/MODULOS/arnes_modelo_y_json_estandar.md`](../../MODULOS/arnes_modelo_y_json_estandar.md).
  - Ideas relacionadas: [`IDEA-078`](IDEA-078-hibridacion-avanzada-indexacion-y-compresion-contexto.md), [`IDEA-012`](../IMPLEMENTADAS/IDEA-012-evolucion-grafo-ast-y-mcp-estilo-codegraph.md).
