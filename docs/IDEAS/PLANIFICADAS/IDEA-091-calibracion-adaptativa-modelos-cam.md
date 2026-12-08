# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Calibración Adaptativa de Modelos (CAM) y Sistema de Descubrimiento de Capacidades
- **Identificador:** IDEA-091
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Planificada
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Nuevo paquete `calibracion/` (desacoplado de `tuning/bateria.py`), `tuning/scoring.py`, `cache.py` y `web/server.py`

## 2. Origen y motivación

**¿De dónde surge la idea?**

Evolución natural tras `IDEA-090`: medir qué modelo rinde más con parámetros fijos (ej. `temperatura=0.2` y un único prompt madre) no descubre la configuración óptima de cada modelo ni sus límites de degradación.

**¿Qué necesidad o mejora aborda?**

Separar el **Benchmark** (mide rendimiento/calidad) del **Calibrador/Optimizador** (descubre cómo configurar cada modelo —temperatura, muestreo, prompt madre, contexto, técnicas de razonamiento y herramientas— para maximizar su comportamiento útil según la tarea).

## 3. Descripción de la propuesta

Diseñar un subsistema modular de experimentación (`calibracion/`) organizado en **8 áreas** y **3 niveles** (Intrínseca, Aumentada con herramientas/RAG/verificadores y Sistema completo):

1. **Parámetros de generación y muestreo:** `temperature`, `top_p`, `top_k`, `min_p`, `typical_p`, `repeat_penalty`, `presence_penalty`, `frequency_penalty`, `max_tokens`, `seed`, `stop`, y flags avanzados compatibles (`DRY`, `XTC`, `Mirostat`) según capacidades del backend.
2. **Optimización de prompt e instrucciones:** variantes de plantilla (`P0 Base`, `P1 Analítico`, `P2 Creativo`, `P3 Equilibrado`, `P4 Conciso`) y estilos (*Minimalista*, *Estructurado*, *Analítico*, *Exploratorio*) evaluadas objetivamente sin depender de la auto-opinión del modelo.
3. **Contexto y memoria:** tamaño de contexto, posición de instrucciones, historial corto/largo, resistencia al ruido y *Lost in the Middle*.
4. **Técnicas de inferencia y razonamiento:** `Self-Consistency`, `Best-of-N`, `Reranking`, `Reflection`, `Verification`, `Decomposition`, `Constrained Decoding`, `Speculative Decoding` medidas por coste vs. mejora real.
5. **Contexto técnico y cuantizaciones:** `ctx`, `kv_cache`, `flash_attn`, `batch`, `threads`, `offload` y comparativa `Q8/Q6/Q5/Q4/Q3` en dimensiones separadas de la calidad intrínseca.
6. **Herramientas externas (perfil intrínseco vs. aumentado):** medir cuánto gana el modelo con calculadora, intérprete Python, RAG, AST, buscador o navegador.
7. **Seguridad y fiabilidad:** pruebas de *prompt injection*, conflicto de instrucciones, datos no confiables, secretos, alucinaciones y respeto de permisos.
8. **Especialización por tarea y 4 perfiles de comportamiento:**
   - **Precisión máxima** (`0.1–0.3` orientativo), **Equilibrado** (`0.3–0.6`), **Creatividad controlada** (`0.6–0.9`) y **Exploración máxima** (`0.9–1.2+`), registrando **curvas de comportamiento** y **límites** (*temperatura mínima efectiva*, *punto dulce*, *límite de fiabilidad*, *límite de coherencia*, *máximo técnico*).

## 4. Beneficios esperados

- Selección dinámica por tarea de **(modelo + perfil de parámetros + prompt + estrategia)** en lugar de una única configuración estática.
- Detección temprana de inestabilidad entre repeticiones y puntos de degradación.
- Evita saturar `tuning/bateria.py` manteniendo la separación de responsabilidades.

## 5. Riesgos, coste y dependencias

- **Explosión combinatoria ($5^{10} = 9.765.625$):** prohibitivo probar fuerza bruta. Mitigación: búsqueda por fases secuenciales + *Successive Halving* / *Hyperband* + optimización bayesiana.
- **Sobreajuste a la batería:** Mitigación: conjunto de **validación independiente (*hold-out*)** que no participa en la optimización.
- **Dependencias:** `IDEA-090` (ya implementada: registro extensible `REGISTRO_ESCENARIOS`, métricas multidimensionales y perfil de capacidades).

## 6. Alternativas o enfoques posibles

- Seguir añadiendo pruebas y bucles dentro de `tuning/bateria.py` (descartado por deuda técnica y acoplamiento).
- **Enfoque elegido (formalizado en `ADR-030`):** diseñar primero el subsistema `calibracion/` desacoplado e implementarlo por prioridades: (1) Temperatura y sampling, (2) Prompt madre, (3) Contexto/memoria, (4) Razonamiento y verificación, (5) Inferencia/herramientas/especialización.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a implementación:** Aprobación de `ADR-030` e inicio por Fase 1 (Prioridades 1 y 2: barrido escalonado de temperatura/sampling + variantes de prompt `P0–P4` con validación *hold-out*).
- **Referencias vinculadas:** [`ADR-030`](../../DECISIONES/ADR-030-arquitectura-calibracion-adaptativa-modelos-cam.md), [`IDEA-090`](../IMPLEMENTADAS/IDEA-090-benchmark-multidimensional-reproducible-adaptativo.md).
