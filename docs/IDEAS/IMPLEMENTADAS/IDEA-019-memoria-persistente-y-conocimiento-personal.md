# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Memoria persistente multicapa y conocimiento personal independiente del modelo
- **Identificador:** IDEA-019
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Nucleo / Memoria (proyectos.py, destilador_memoria.py)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta arquitectonica de plataforma agnostica al modelo (Prioridad 4 del Top-10).

**¿Qué necesidad o mejora aborda?**

Hoy GuarIdA posee hechos declarativos con superseded y destilacion de sesion, pero falta separar memoria episodica, semantica, procedimental y de preferencias para que cambiar de modelo no pierda la experiencia acumulada.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Memoria episodica (que hizo, cuando y por que), semantica (conocimiento) y procedimental (como resolver tareas).
- Memoria de preferencias/configuracion y recuperacion contextual automatica.
- Deteccion de contradicciones, olvido selectivo/caducidad y memoria compartida entre agentes con permisos.

**Tecnologías y referentes Open Source asociados:** `SQLite, PostgreSQL, Qdrant, LanceDB, Graphiti, Mem0`.

## 4. Beneficios esperados

- Continuidad entre sesiones, proyectos y modelos sin re-explicar contexto ni repetir errores.

## 5. Riesgos, coste y dependencias

- Crecimiento descontrolado de la memoria o contaminacion por hechos obsoletos; requiere politicas de caducidad y control de acceso.

## 6. Alternativas o enfoques posibles

- 1) Seguir solo con sesiones aisladas + hechos simples. 2) Memoria multicapa persistente en SQLite/LanceDB/Graphiti (elegida).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Definir esquema multicapa en ADR y migrar/ampliar `proyectos.py` y `destilador_memoria.py` manteniendo compatibilidad.
- **Referencias vinculadas:** `src/guarida_manager/proyectos.py`, `src/guarida_manager/destilador_memoria.py`
