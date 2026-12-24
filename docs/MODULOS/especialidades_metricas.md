# FICHA TECNICA — Modulo de Especialidades y Almacen de Metricas

## 1. Identificacion

- **Nombre:** `especialidades_metricas`
- **Archivo principal:** [`src/guarida_manager/evaluacion/especialidades.py`](../../src/guarida_manager/evaluacion/especialidades.py)
- **Endpoints HTTP:** [`src/guarida_manager/web/routes/integrations.py`](../../src/guarida_manager/web/routes/integrations.py)
- **Pruebas:** [`tests/test_especialidades_metricas.py`](../../tests/test_especialidades_metricas.py)
- **Idea origen:** [`IDEA-101`](../IDEAS/IMPLEMENTADAS/IDEA-101-perfil-16-especialidades-y-almacen-metricas.md)

## 2. Que es

Subsistema determinista de evaluacion y almacenamiento historico SQLite para **16 especialidades de modelos locales**, que permite perfilar capacidades tipo radar, rankear modelos y recomendar automaticamente que modelo asignar a cada rol.

## 3. Por que existe

`reasoning_eval.py` solo ejecutaba 1 problema aritmetico fijo para comparar estrategias de inferencia. GuarIdA necesitaba medir y persistir metricas reales para especialidades como obediencia al prompt/`AGENTS.md`, orquestacion, validacion de decisiones, abstencion, internet, RAG, mucho contexto, resumenes, triage rapido, tool calling, extraccion, memoria multi-turno, codigo, seguridad, multilingue y redaccion tecnica.

## 4. Que alternativas hubo

- Usar un LLM externo o local como juez (descartado por sesgo y coste).
- Sobrescribir un unico registro por modelo (descartado porque impide analizar regresiones e historico).
- Crear 16 baterias deterministas con historico SQLite *append-only* (elegida).

## 5. Que se eligio

Catalogo `ESPECIALIDADES_MODELO` (16 IDs en 4 bloques), capas `rapida` y `profunda`, triple metrica (`score`, `fiabilidad`, `eficiencia`) junto con telemetria (`latencia_s`, `tokens_por_seg`, `ttft_ms`, `falsos_positivos`, `errores_formato`) y persistencia en `metricas_especialidades.db` (WAL).

## 6. Como funciona realmente

1. `EvaluadorEspecialidades.evaluar_especialidad()` obtiene los casos con `obtener_bateria_casos(especialidad, capa)`.
2. Invoca `invocar_fn(prompt_sistema, prompt_usuario, max_tokens)` midiendo `time.perf_counter()`.
3. Ejecuta el verificador determinista de cada caso y agrega `score`, `fiabilidad` (penalizando falsos positivos y errores de formato) y `eficiencia` (`score / max(latencia_s, 0.05)`).
4. `AlmacenMetricasEspecialidades.registrar_resultado()` inserta una fila nueva (sin sobrescribir las previas) en SQLite.
5. La API HTTP expone catalogo, perfil radar, ranking, recomendaciones e historico.

## 7. Algoritmos y formulas

- `score = promedio(score_caso_i)` en `[0, 100]`.
- `fiabilidad = max(0, 100 - (falsos_positivos * 25 + errores_formato * 15) / n_casos)`.
- `eficiencia = score / max(latencia_total_s, 0.05)`.
- `ranking_por_especialidad()` selecciona el ultimo `id` por `modelo_id` y ordena por `score`, `fiabilidad` o `eficiencia`.

## 8. Tecnologia empleada

- Python 3.12 (biblioteca estandar: `sqlite3`, `ast`, `json`, `re`, `time`, `dataclasses`).
- SQLite en modo `WAL` (`metricas_especialidades.db`, ignorada en Git).

## 9. Riesgos y limitaciones

- Las baterias actuales son compactas (1-2 casos por especialidad en capa rapida/profunda) y estan pensadas para ampliarse progresivamente con mas escenarios.
- `tokens_por_seg` estima tokens con aproximacion `len(texto) / 4` cuando `invocar_fn` solo devuelve texto.
- El `exec()` de `codigo_parches` usa un `builtins` minimo restringido; para ejecucion hostil en produccion debe complementarse con el sandbox externo.

## 10. Pruebas verificadas y evolucion

- `.\runtime\python\python.exe -m unittest discover -s tests -p test_especialidades_metricas.py -v`: **`2/2 OK`** (`2.197s`).
- Cubre: presencia de las 16 especialidades y 4 bloques, capas `rapida`/`profunda`, contraste entre modelo perfecto (`score_global=100.0`) y modelo deficiente (`score_global < 20.0`), persistencia SQLite *append-only*, perfil radar, ranking y `recomendar_roles_optimos()`.
