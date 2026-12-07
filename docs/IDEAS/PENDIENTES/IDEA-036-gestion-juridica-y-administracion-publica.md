# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Asistencia administrativa real: boletines oficiales, plazos, expedientes, alegaciones y eIDAS
- **Identificador:** IDEA-036
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Legal / Administracion Publica (Nivel 3B)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Especializacion administrativa complementaria a `IDEA-018` (Abogacia).

**¿Qué necesidad o mejora aborda?**

Enfocada a tramites administrativos reales: lectura de boletines, control de plazos, contratos publicos y preparacion de escritos bajo aprobacion humana obligatoria.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Lectura de boletines oficiales, seguimiento de expedientes, plazos y analisis normativo.
- Extraccion de contratos publicos, preparacion de alegaciones/recursos/solicitudes y verificacion eIDAS.
- Presentaciones y actuaciones oficiales estrictamente bloqueadas sin autorizacion humana.

**Tecnologías y referentes Open Source asociados:** `EUR-Lex, BOE, datos.gob.es, eIDAS, OpenAPI, Docling`.

## 4. Beneficios esperados

- Reduce errores de plazos y acelera la preparacion documental en tramites publicos.

## 5. Riesgos, coste y dependencias

- Riesgo legal/administrativo si se envia algo erroneo; siempre en modo borrador + firma humana.

## 6. Alternativas o enfoques posibles

- 1) Busqueda juridica generica (`IDEA-018`). 2) Flujo especifico de expedientes y plazos administrativos (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Construir sobre `IDEA-018` y `IDEA-022` (comparacion documental).
- **Referencias vinculadas:** `IDEA-018`, `IDEA-022`, `IDEA-043`
