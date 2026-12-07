# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Zero Trust Architecture: Confianza cero entre agentes, servidores MCP, modelos y herramientas
- **Identificador:** IDEA-070
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Seguridad / Arquitectura (Nivel 4)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Principio rector transversal del pilar de seguridad.

**¿Qué necesidad o mejora aborda?**

Ningun componente (ni el modelo local, ni un subagente, ni un servidor MCP local) goza de confianza implicita por estar en el mismo host.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Autenticacion mutua, autorizacion por cada llamada (per-request) y principio de minimo privilegio.
- Segmentacion entre plano de inferencia, plano de ejecucion y plano de administracion de seguridad.

**Tecnologías y referentes asociados:** `Identidades `IDEA-061`, mTLS/tokens efimeros, aislamiento por procesos/contenedores`.

## 4. Beneficios esperados

- Elimina movimientos laterales internos aunque caiga un componente.

## 5. Riesgos, coste y dependencias

- Mayor complejidad de configuracion inicial; automatizar gestion de tokens internos desde Security Core.

## 6. Alternativas o enfoques posibles

- 1) Confiar en procesos dentro de `127.0.0.1`. 2) Zero Trust por llamada e identidad (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Aplicar como regla arquitectonica en `IDEA-061` y `IDEA-065`.
- **Referencias vinculadas:** `IDEA-061`, `IDEA-065`, `IDEA-049`
