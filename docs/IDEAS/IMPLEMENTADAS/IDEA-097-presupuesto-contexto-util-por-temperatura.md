# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificacion de la idea

- **Titulo:** Presupuesto adaptativo de contexto util y pruebas de degradacion por temperatura
- **Identificador:** IDEA-097
- **Fecha de propuesta:** 2026-12-15
- **Estado:** Implementada
- **Prioridad estimada:** Media
- **Area del sistema afectada:** Calibracion CAM / RAG / Chat (`calibracion/`, `contexto_adaptativo.py`, `chat.py`)

## 2. Origen y motivacion

**¿De donde surge la idea?**

De analizar la interaccion entre el tamano de contexto (`ctx_size` afinado al maximo estable por hardware en `BuscadorAfinamientoEtapas`) y las temperaturas elevadas (`0.6–1.0`) en la calibracion CAM (`CalibradorAdaptativoCAM`).

**¿Que necesidad o mejora aborda?**

Actualmente el barrido hardware determina el `ctx_size` maximo estable del servidor, mientras que CAM evalua *Lost in the Middle* (`evaluar_contexto_y_lost_in_middle`) unicamente con la temperatura del perfil `equilibrado` (`0.3–0.6`). Sin embargo, cuando el usuario o un perfil de uso emplea temperaturas altas (`creatividad`, `redaccion`, `exploracion`), inyectar demasiado texto de RAG o historial largo aumenta la entropia y la probabilidad de distraccion o perdida de datos intermedios. Aun no esta validado empiricamente en modelos GGUF locales en que medida reducir el contexto efectivo (sin bajar de un minimo util) mejora la coherencia sin privar al modelo de informacion esencial.

## 3. Descripcion de la propuesta

Anadir a CAM una matriz experimental opcional que mida la calidad (*Lost in the Middle*, coherencia y utilidad) cruzando **temperatura** (`baja`, `media`, `alta`) con **densidad/tamano de contexto efectivo** (ej. 100%, 60%, 30% del presupuesto RAG/historial, respetando siempre un suelo minimo configurable para no perder datos clave).

Si las pruebas empiricas demuestran ganancia neta en modelos GGUF locales, `GestorPerfilesCAM` y `contexto_adaptativo.py` podrian recomendar o aplicar automaticamente un `factor_contexto_util` (numero maximo de fragmentos RAG e historial enviado en el prompt, sin recortar `ctx_size` del servidor `llama-server`) para cada categoria/temperatura.

## 4. Beneficios esperados

- **Mayor coherencia a temperatura alta:** reduciria distracciones con ruido documental en tareas creativas o de redaccion.
- **Mejor aprovechamiento a temperatura baja:** mantendria el maximo de contexto disponible para tareas de precision, codigo y analisis documental.
- **Menor latencia inicial (TTFT):** enviar menos contexto innecesario en tareas creativas aceleraria la respuesta inicial.

## 5. Riesgos, coste y dependencias

- **Riesgo de infra-contexto:** si el recorte baja demasiado, el modelo carece de informacion suficiente y aumenta la tasa de alucinacion o respuestas incompletas; requiere definir y validar un suelo minimo por tarea.
- **Coste de calibracion:** anadir pruebas cruzadas (temperatura x longitud de contexto) incrementaria el tiempo total de calibracion CAM en modo completo.
- **Dependencias:** disponer de bateria empirica comparativa sobre al menos 3–5 modelos GGUF locales de distintos tamanos (3B–14B) midiendo `contexto_score_pct`, `creatividad_util_pct` y `precision_pct`.

## 6. Alternativas o enfoques posibles

1. **Matriz empirica completa en CAM (enfoque propuesto para validacion):** evaluar 2-3 tamanos de bloque documental en Fase 6 de CAM (`modo="completo"`) para descubrir si existe ganancia real por modelo.
2. **Heuristica fija por categoria en RAG (`contexto_adaptativo.py`):** aplicar un multiplicador fijo de fragmentos RAG segun el perfil (ej. `1.0x` en `precision`/`analisis`, `0.6x` en `creatividad`/`redaccion`) sin fase extra de calibracion, aunque sin adaptacion especifica por modelo.
3. **Mantener el comportamiento actual:** usar el mismo presupuesto de contexto y delegar la destilacion al `MotorContextoHibrido`.

## 7. Criterio de activacion o cierre

- **Condiciones para pasar a planificacion / implementacion:** ejecutar un experimento controlado sobre modelos GGUF locales comparando `contexto_score_pct` y `creatividad_util_pct` con contexto completo vs contexto acotado a temperatura `0.7–0.9`, verificando mejora estadisticamente consistente sin degradar la fidelidad por debajo del umbral minimo.
- **Referencias vinculadas:** [`calibrator.py`](../../../src/guarida_manager/calibracion/core/calibrator.py), [`context_eval.py`](../../../src/guarida_manager/calibracion/evaluation/context_eval.py), [`buscador.py`](../../../src/guarida_manager/tuning/buscador.py), [`IDEA-091`](../IMPLEMENTADAS/IDEA-091-calibracion-adaptativa-modelos-cam.md).
