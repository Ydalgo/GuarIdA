# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificacion de la idea

- **Titulo:** Motor hibrido integral de sintetizacion, indexacion, recuperacion y envio de contexto adaptado a equipos con pocos recursos
- **Identificador:** IDEA-078
- **Fecha de propuesta:** 2026-12-07
- **Estado:** Pendiente (poda por frases y analisis de consulta adelantados en [`ADR-029`](../../DECISIONES/ADR-029-json-estandar-universal-ast-externo-y-arnes-modelo.md))
- **Prioridad estimada:** Alta
- **Area del sistema afectada:** RAG (`proyectos.py`, `indice_hibrido.py`, `reranker_routing.py`, `contexto_adaptativo.py`, `arnes_modelo.py`), Hardware (`hardware.py`), Motor (`engine/client.py`), Web UI (Fase 1 y Fase 8)

## 2. Origen y motivacion

**De donde surge la idea?**

Analisis conjunto del motor RAG actual de GuarIdA, la ingenieria probada en el proyecto hermano `Ydalgo/Open-OCReader` (perfiles automaticos por hardware, OCR inteligente pagina a pagina con `RapidOCR`, `BGE-M3` bajo demanda, SQLite WAL comprimido y resumenes Map-Reduce AST) y las arquitecturas recientes de maxima densidad informativa por token en CPU (`Model2Vec/Potion`, `Contextual Retrieval`, `Parent-Child Chunking`, `RAPTOR` ligero, `LightRAG`, `Provence` y `LLMLingua-2`).

**Que necesidad o mejora aborda?**

En ordenadores con recursos ajustados (CPU pura o iGPU con 8-16 GB de RAM), el cuello de botella real no es cuantos archivos caben en disco, sino **cuantos tokens hay que procesar en la fase de prefill (`prompt_n`)** y **cuanta evidencia util cabe en una ventana `ctx_size` reducida (2048-4096 tokens)** sin ahogar la RAM de la KV Cache. Para maximizar la inteligencia efectiva por token hace falta hibridar las **cuatro etapas completas del ciclo documental**: sintetizacion, indexacion, recuperacion y envio de contexto.

## 3. Descripcion de la propuesta

Arquitectura modular en **4 etapas** con combinaciones hibridables segun el perfil de hardware detectado:

### Etapa A — Sintetizacion e Ingesta Pre-Indice (preparar mejor la materia prima)

1. **A1. Ingesta Mixta Texto Nativo + OCR Selectivo (`RapidOCR` estilo `Open-OCReader`):** inspeccion pagina por pagina en PDFs; extraccion instantanea si existe capa de texto embebida y activacion de OCR offline solo en paginas escaneadas o imagenes incrustadas.
2. **A2. Destilacion Estructural de Layout y Tablas:** conversion determinista de tablas PDF/DOCX/XLSX a filas Markdown/CSV ultracompactas con repeticion de cabeceras por bloque (evita que una tabla partida pierda el nombre de sus columnas) y preservacion de la ruta jerarquica de titulos (`H1 > H2 > Articulo`).
3. **A3. Arbol Jerarquico de Resumenes (RAPTOR Determinista + Diferido):**
   - *Via rapida sin LLM (Python puro):* al indexar, extraer por TextRank/BM25 las 3-5 frases nucleares de cada seccion y documento, generando nodos `resumen_seccion` y `resumen_documento`.
   - *Via enriquecida en segundo plano (opcional):* cola de prioridad minima que usa un modelo local ultraligero (`0.5B-1.5B`) cuando la CPU esta ociosa para sintetizar fichas ejecutivas Map-Reduce por documento.
4. **A4. Extraccion Determinista de Tabla de Anclas y Entidades:** indexar en SQLite un diccionario directo de articulos, clausulas, fechas ISO, importes, acronimos, definiciones (`"X significa..."`) y simbolos AST (`clase/funcion/metodo`).

### Etapa B — Indexacion Multimodal y Multinivel (representar sin inflar RAM)

1. **B1. *Contextual Retrieval* de Coste Cero en Inferencia:** separar `texto_indice` de `texto_prompt`. En `texto_indice` se antepone `[Documento | Ruta H1>H2 | Anclas/Entidades]` para que tanto BM25 como el vector entiendan el contexto global del fragmento, pero al LLM solo se envia `texto_prompt` limpio sin repetir metadatos redundantes.
2. **B2. Segmentacion *Parent-Child* (Hijos de Busqueda + Padres de Contexto):** indexar micro-fragmentos hijos (100-160 tokens) para punteria vectorial/lexica exacta, vinculados por ID a su bloque padre de seccion (350-600 tokens) y al resumen del documento.
3. **B3. Cascada Hibrida de Vectores y Lexico (4 niveles combinables):**
   - *Nivel L0 (Siempre activo):* `BM25Okapi` + indice exacto de anclas (A4).
   - *Nivel L1 (CPU ultrarrapida):* Embeddings estaticos por tabla de consulta (`Model2Vec/Potion`, 8-32 MB RAM, sin red neuronal en inferencia, >5.000 fragmentos/s en CPU).
   - *Nivel L2 (Semantica profunda):* Embeddings GGUF (`BGE-M3` / `Nomic`) cuantizados en matriz `int8` (`GIVQ1` con `mmap` de carga 0 ms), operando en modo **residente** o **bajo demanda** (se descarga tras vectorizar para devolver la RAM al LLM generativo, como en `Open-OCReader`).
   - *Nivel L3 (Relacional):* Grafo SQLite unificado combinando aristas de codigo (`LLAMA_A`, `IMPORTA`, `HEREDA_DE`) con aristas documentales ligeras tipo `LightRAG` (`CITA_SECCION`, `COMPARTE_ENTIDAD`, `DEFINE_TERMINO`).
4. **B4. Almacenamiento SQLite WAL Comprimido (`zlib`/`zstd`) por SHA-256:** deduplicacion global de fragmentos identicos entre versiones de documentos y compresion transparente en disco.

### Etapa C — Recuperacion Adaptativa y Enrutada (traer exactamente lo que responde)

1. **C1. Pre-Analizador Determinista de Consulta (ya iniciado en `arnes_modelo.py`):** detecta intencion (`cita_exacta`, `estructural_codigo`, `global_resumen`, `comparativa`, `puntual`), extrae anclas literales, descompone preguntas compuestas en subconsultas y ajusta dinamicamente los pesos `peso_lexico` vs. `peso_denso`.
2. **C2. Embudo Multi-Etapa (*Funnel / Matryoshka Retrieval*):**
   - *Paso 1 (Candidatos amplios, <5 ms):* L0 (Anclas + BM25) + L1 (Embedding estatico o `int8` `mmap`) recuperan `top-50`.
   - *Paso 2 (Fusion y expansion):* RRF ponderado por intencion + expansion controlada de 1-2 saltos en el grafo L3 (o sustitucion de hijos repetidos de la misma seccion por su nodo padre *Parent-Child*).
   - *Paso 3 (Reranking):* `RerankerDeterminista` por proximidad/cobertura de frases en equipos modestos, o modelo ligero de *sequence-labeling* (`Provence`) en equipos con holgura.
3. **C3. Enrutamiento por Nivel del Arbol:**
   - Consulta `global_resumen` o `comparativa` -> recupera nodos `resumen_documento` / `resumen_seccion` (A3), cubriendo 10-20 documentos en menos de 1.500 tokens.
   - Consulta `cita_exacta` o `puntual` -> recupera hojas hijas/padres exactas con referencia completa.

### Etapa D — Compresion, Tokenizado Exacto y Envio de Contexto (maxima senal por token)

1. **D1. Poda Extractiva por Frases + Ventana Vecina (ya iniciada en `arnes_modelo.py`):** puntua cada frase del fragmento frente a la consulta y las anclas, conservando solo las frases nucleares mas `±1` frase vecina y `[...]`, manteniendo intacta la cabecera `[Fuente: archivo:lineas (Seccion: ...)]`.
2. **D2. Compresion Sintactica y Estructural:** minificacion BPE para nodos de codigo AST + tablas compactas + respuestas de herramientas en JSON compacto (`exportar_json_estandar(compacto=True)`).
3. **D3. Tokenizado Exacto Cacheado + Empaquetado *Knapsack*:** conteo real mediante `/tokenize` del modelo activo (cacheado por SHA-256 en SQLite con calibracion automatica del factor `chars/token` por idioma/tipo de archivo cuando el servidor este apagado), llenando hasta el 95 % del presupuesto sin truncamientos ni desbordamientos.
4. **D4. Ordenacion *Lost-in-the-Middle* + Deduplicacion KV Cache:** colocar los fragmentos de mayor relevancia al inicio y al final del bloque `[Contexto]`, omitir fragmentos ya presentes en la KV Cache de la sesion (`filtrar_rag_ya_en_kv`) y mantener inmutable el prefijo `prompt_sistema + memoria` para reutilizacion instantanea de slots.
5. **D5. Prevision Visual de Capacidad por Hardware y Seleccion:** mostrar en Fase 1 y en el selector de archivos de Fase 8 el perfil activo, cuantos documentos caben en el indice RAM y cuantos fragmentos/documentos efectivos entran por turno (cambiando de modo fragmentos a modo resumen Map-Reduce si el usuario selecciona mas documentos de los que caben en directo).

### Matriz de Combinaciones Hibridas por Perfil de Hardware

| Perfil Hardware | Sintetizacion (A) | Indexacion (B) | Recuperacion (C) | Envio de Contexto (D) |
| :--- | :--- | :--- | :--- | :--- |
| **`ultra_light`** (<8 GB RAM, CPU antigua) | A2 + A3 extractivo (sin LLM) + A4 | B1 + B2 + L0 (BM25/Anclas) + L1 (`Model2Vec` estatico) + B4 (`zlib`) | C1 + Embudo L0+L1 + `RerankerDeterminista` + C3 | D1 agresivo (2-3 frases) + D2 + D3 + D4 (`ctx=2048-4096`) |
| **`light`** (8-16 GB RAM, CPU moderna / iGPU) | A1 (`RapidOCR` bajo demanda) + A2 + A3 extractivo + A4 | B1 + B2 + L0 + L2 (`BGE-M3` `int8` `mmap` **bajo demanda**) + L3 + B4 | C1 + Embudo L0+L2+Grafo 1-salto + `RerankerDeterminista` + C3 | D1 equilibrado (4 frases) + D2 + D3 + D4 (`ctx=4096-8192`) |
| **`standard`** (16-32 GB RAM, iGPU GTT / GPU media) | A1 + A2 + A3 (extractivo + resumen diferido `1.5B`) + A4 | B1 + B2 + L0 + L1 + L2 (`BGE-M3` `int8` **residente**) + L3 + B4 | C1 + Subconsultas + L0+L1+L2+Grafo 2-saltos + C3 | D1 suave + D2 + D3 + D4 (`ctx=8192-16384`) |
| **`pro`** (>=32 GB RAM o dGPU >=8 GB VRAM) | A1 + A2 + A3 completo (Map-Reduce AST) + A4 | B1 + B2 + L0 + L1 + L2 (`float32`/`int8` residente) + L3 completo + B4 | C1 + Subconsultas paralelas + Reranker neuronal opcional (`Provence`) + C3 | D1 selectivo + D2 + D3 + D4 (`ctx=16384-32768`) |

## 4. Beneficios esperados

- **Multiplicacion x2.5-x4 de densidad informativa:** caben entre 2.5 y 4 veces mas evidencias de documentos distintos en el mismo `ctx_size` sin perder citas exactas.
- **Reduccion drastica de TTFT (prefill) en CPU:** enviar 700 tokens podados de alta senal en lugar de 2.400 tokens crudos reduce el tiempo hasta el primer token en un 60-70 % en CPU pura.
- **Cobertura tanto puntual como global:** las preguntas de vision general dejan de fallar por falta de contexto gracias a los nodos `resumen_documento` / `resumen_seccion`.
- **Cero OOM y transparencia total:** el usuario ve antes de enviar cuantos documentos asume su contexto y que modo de sintesis/recuperacion aplicara GuarIdA.

## 5. Riesgos, coste y dependencias

- **Sobre-poda en textos legales o narrativos:** si `D1` recorta demasiado, podria omitir una excepcion ("salvo que..."). Mitigacion: conservar siempre frases con conectores adversativos/condicionales (`salvo`, `excepto`, `no obstante`, `siempre que`) adyacentes a la frase seleccionada.
- **Dependencias opcionales (`RapidOCR`, `model2vec`, `zstandard`):** deben seguir siendo 100 % opcionales con fallback automatico a la biblioteca estandar (`zlib`, `BM25`, `ArbolNodosCodigo`) para no romper la portabilidad de `runtime/python/`.
- **Complejidad de invalidacion incremental:** al editar un archivo (detectado por `VigilanteArchivosProyecto`), deben invalidarse tanto sus hojas `Parent-Child` como su `resumen_documento` y su cache `/tokenize` SHA-256.

## 6. Alternativas o enfoques posibles

1. **Aumentar simplemente `ctx_size` a 32k-64k con `--ctx-shift`:** inviable en equipos modestos (dispara RAM de KV Cache, degrada la atencion por *Lost-in-the-Middle* y multiplica la latencia en CPU).
2. **Usar compresores pesados (`LLMLingua-2` / `GraphRAG` puro):** descartado como camino base por exigir PyTorch y cientos de llamadas LLM al indexar.
3. **Hibridacion escalonada por perfiles de hardware (Enfoque elegido):** combina Python puro determinista en todos los equipos con aceleradores opcionales segun RAM/GPU disponible.

## 7. Criterio de activacion o cierre

- **Condiciones para pasar a implementacion completa por fases:**
  - *Oleada 1 (Base ya iniciada en `ADR-029` + tokenizado exacto y prevision hardware):* `D1` (con proteccion de conectores condicionales) + `D3` (cache `/tokenize` SHA-256) + `D5` (calculadora y badge de capacidad de documentos por hardware en Fase 1 y Fase 8).
  - *Oleada 2 (Indice enriquecido):* `B1` (*Contextual Retrieval* sin coste en prompt) + `B2` (*Parent-Child*) + `A3` (resumenes extractivos por documento/seccion) + `C3` (enrutamiento global vs. puntual).
  - *Oleada 3 (Aceleradores opcionales):* conector `RapidOCR` de `Open-OCReader` (`A1`) + `Model2Vec` estatico (`L1`).
- **Referencias vinculadas:**
  - Proyecto hermano: `Ydalgo/Open-OCReader`.
  - Modulo relacionado: [`docs/MODULOS/proyectos_rag_y_grafo_ast.md`](../../MODULOS/proyectos_rag_y_grafo_ast.md), [`docs/MODULOS/arnes_modelo_y_json_estandar.md`](../../MODULOS/arnes_modelo_y_json_estandar.md).
  - Decisiones relacionadas: [`ADR-015`](../../DECISIONES/ADR-015-optimizacion-adaptativa-contexto-y-memoria.md), [`ADR-024`](../../DECISIONES/ADR-024-cuantizacion-int8-indice-vectorial.md), [`ADR-028`](../../DECISIONES/ADR-028-evolucion-grafo-ast-y-mcp-codegraph.md), [`ADR-029`](../../DECISIONES/ADR-029-json-estandar-universal-ast-externo-y-arnes-modelo.md).
