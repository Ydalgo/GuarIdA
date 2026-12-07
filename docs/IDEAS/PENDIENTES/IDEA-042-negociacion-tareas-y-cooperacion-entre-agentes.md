# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Negociacion de subtareas, delegacion por capacidades y consenso entre agentes
- **Identificador:** IDEA-042
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Multi-Agente / Transversal (Nivel 1-2)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Evolucion del orquestador multi-agente (`IDEA-005`, `orquestador_agentes.py`).

**¿Qué necesidad o mejora aborda?**

Supera la delegacion rigida actual permitiendo que agentes especialistas negocien quien asume cada subtarea, compartan contexto filtrado y resuelvan discrepancias.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Publicacion de capacidades por agente, asignacion dinamica de subtareas y arbitraje.
- Protocolo de consenso/revision cruzada respetando permisos de memoria (`IDEA-019`).

**Tecnologías y referentes Open Source asociados:** `LangGraph, protocolo interno GuarIdA (`MensajeInterModelo`)`.

## 4. Beneficios esperados

- Mejor aprovechamiento de modelos especializados colaborando en paralelo.

## 5. Riesgos, coste y dependencias

- Sobrecarga de mensajes entre agentes si no se acota con presupuestos (`IDEA-050`).

## 6. Alternativas o enfoques posibles

- 1) Flujo fijo Coder->Tester->Reviewer. 2) Negociacion acotada por DAG (`IDEA-020`) (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Abordar tras `IDEA-020` (planificacion DAG) e `IDEA-045` (enrutamiento).
- **Referencias vinculadas:** `src/guarida_manager/orquestador_agentes.py`, `IDEA-005`, `IDEA-020`
