# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Diagnostico automatico de fallos de herramientas, reintentos adaptativos y memoria de soluciones
- **Identificador:** IDEA-046
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Orquestador / Resiliencia (Nivel 1-4, Prioridad 6)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta arquitectonica transversal (Prioridad 6 del Top-10).

**¿Qué necesidad o mejora aborda?**

Evita que un fallo transitorio o un parametro erroneo aborte toda la tarea: clasifica el error, prueba una alternativa segura, verifica y guarda la solucion.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Taxonomia de errores (transitorio, permisos, sintaxis, entorno, irresoluble).
- Estrategia de backoff, seleccion de herramienta alternativa y verificacion de recuperacion.
- Registro de soluciones exitosas en memoria procedimental (`IDEA-019`).

**Tecnologías y referentes Open Source asociados:** `Tenacity / logica de recuperacion en `orquestador_agentes.py``.

## 4. Beneficios esperados

- Aumenta drasticamente la tasa de exito autonomo en tareas reales de multiples pasos.

## 5. Riesgos, coste y dependencias

- Reintentos ciegos que queman tokens o repiten acciones daninas; acotar con `IDEA-050`.

## 6. Alternativas o enfoques posibles

- 1) Abortar al primer error. 2) Bucle de recuperacion clasificado con limite de intentos (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Integrar directamente en el motor DAG de `IDEA-020`.
- **Referencias vinculadas:** `IDEA-019`, `IDEA-020`, `IDEA-050`
