# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Enrutamiento inteligente y dinamico de modelos por dificultad, modalidad, latencia y coste
- **Identificador:** IDEA-045
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Motor / Coordinador (coordinador_cpu.py, roles.py, Prioridad 5)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta arquitectonica transversal (Prioridad 5 del Top-10) alineada con `coordinador_cpu.py`.

**¿Qué necesidad o mejora aborda?**

Hoy GuarIdA enruta por rol fijo; este sistema evalua la complejidad real de cada subtarea para asignar modelo ligero, coder, razonador, multimodal o externo autorizado.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Clasificador rapido (sobre `CoordinadorCPU`) que estima dificultad, dominio y necesidad multimodal.
- Seleccion dinamica con fallback automatico si un modelo falla o excede presupuesto (`IDEA-050`).

**Tecnologías y referentes Open Source asociados:** ``coordinador_cpu.py`, `roles.py`, `comparator.py`, OpenRouter/APIs opcionales`.

## 4. Beneficios esperados

- Maxima velocidad en tareas simples y maxima precision solo cuando hace falta, optimizando VRAM.

## 5. Riesgos, coste y dependencias

- Latencia por recarga de modelos en VRAM si cambia constantemente; agrupar tareas por modelo activo.

## 6. Alternativas o enfoques posibles

- 1) Un modelo unico por sesion. 2) Enrutamiento dinamico consciente de VRAM cargada (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Extender `coordinador_cpu.py` y `roles.py` tras `IDEA-020` e `IDEA-021`.
- **Referencias vinculadas:** `src/guarida_manager/coordinador_cpu.py`, `src/guarida_manager/roles.py`, `IDEA-001`
