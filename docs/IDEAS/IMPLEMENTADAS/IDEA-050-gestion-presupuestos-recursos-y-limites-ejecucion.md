# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Control estricto de presupuestos de ejecucion (tokens, tiempo, RAM/VRAM, llamadas y coste)
- **Identificador:** IDEA-050
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Nucleo / Recursos (Nivel 1-4)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Pieza transversal critica que protege a `IDEA-020`, `IDEA-044` y `IDEA-046`.

**¿Qué necesidad o mejora aborda?**

Evita que un agente en bucle o una tarea mal acotada agote la RAM/VRAM, bloquee la GPU o dispare costes de APIs externas.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Cuotas configurables por tarea/sesion: max_tokens, max_segundos, max_llamadas_mcp, techo RAM/VRAM y coste.
- Parada elegante con checkpoint (`IDEA-020`) y aviso claro al usuario al alcanzar el umbral.

**Tecnologías y referentes Open Source asociados:** `Contadores en tiempo real sobre `engine/client.py`, `psutil` y `telemetry.py``.

## 4. Beneficios esperados

- Ejecucion predecible, segura y sostenible en hardware domestico.

## 5. Riesgos, coste y dependencias

- Cortes prematuros si los limites por defecto son demasiado bajos; ofrecer perfiles (rapido/estandar/profundo).

## 6. Alternativas o enfoques posibles

- 1) Solo `max_tokens` por llamada LLM. 2) Presupuesto global por tarea/DAG (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Implementar junto con `IDEA-020` (planificacion) e `IDEA-021` (observabilidad).
- **Referencias vinculadas:** `IDEA-020`, `IDEA-021`, `IDEA-045`, `IDEA-046`
