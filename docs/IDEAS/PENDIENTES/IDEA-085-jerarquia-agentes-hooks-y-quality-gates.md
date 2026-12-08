# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Jerarquía de agentes especialistas, hooks automáticos y Quality Gates (`Claude-Code-Game-Studios`)
- **Identificador:** IDEA-085
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Orquestador Multi-Agente (`orquestador_agentes.py`), Roles (`roles.py`) y Gobernanza

## 2. Origen y motivación

**¿De dónde surge la idea?**

Estudio de `Donchitos/Claude-Code-Game-Studios` (estructura con 49 roles especializados, 75 skills, 15 hooks, 14 reglas y *Quality Gates* entre fases).

**¿Qué necesidad o mejora aborda?**

Aunque la temática de videojuegos no aplica al núcleo de GuarIdA, su patrón de organización jerárquica, escalación de responsabilidades y puertas de calidad bloqueantes es directamente aplicable al orquestador de agentes de GuarIdA.

## 3. Descripción de la propuesta

Extraer e implementar tres patrones arquitectónicos en el orquestador de GuarIdA:
1. **Especialización por rol acotado:** cada rol (`Coder`, `Reviewer`, `Tester`, `Security`, `Clínico`) recibe solo las herramientas y permisos mínimos necesarios.
2. **Hooks deterministas:** validaciones automáticas pre/post-acción (sintaxis AST, tests, sanitización) independientes del LLM.
3. **Quality Gates entre fases:** impedir que una tarea avance de etapa si no supera los umbrales verificados.

## 4. Beneficios esperados

- Mayor fiabilidad en flujos multi-agente sin necesidad de entrenar ni cargar múltiples modelos simultáneos.
- Cumplimiento auditable de requisitos antes de aplicar cambios en el repositorio.

## 5. Riesgos, coste y dependencias

- Exceso de burocracia si se multiplican los roles innecesariamente; mantener un conjunto compacto y bien definido.

## 6. Alternativas o enfoques posibles

- Mantener flujo lineal simple (`Coder -> Reviewer`) vs. incorporar *Quality Gates* configurables por tipo de proyecto (recomendado).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Definir los *Quality Gates* mínimos por rol en `orquestador_agentes.py` y `roles.py`.
- **Referencias vinculadas:** [`src/guarida_manager/orquestador_agentes.py`](../../../src/guarida_manager/orquestador_agentes.py), [`src/guarida_manager/roles.py`](../../../src/guarida_manager/roles.py), [`IDEA-005`](../IMPLEMENTADAS/IDEA-005-orquestador-multi-agente-fase9.md).
