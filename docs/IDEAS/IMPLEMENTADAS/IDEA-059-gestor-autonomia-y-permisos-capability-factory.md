# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Gestor de autonomia en 4 niveles para autoampliacion de agentes (Investigacion a Administracion)
- **Identificador:** IDEA-059
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Seguridad / Gobernanza (Nivel 4)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Control de gobernanza especifico de `IDEA-051` sobre `IDEA-043`.

**¿Qué necesidad o mejora aborda?**

Equilibra la libertad de autoampliacion del agente con el control absoluto del propietario del equipo.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Nivel 1 (Investigacion): buscar y comparar herramientas (automatico).
- Nivel 2 (Preparacion): descargar, instalar y probar en sandbox aislado (automatico dentro de cuota).
- Nivel 3 (Integracion): incorporar Skill validada al catalogo (automatico o confirmacion segun politica).
- Nivel 4 (Administracion): servicios de red, firewall, credenciales o sistema real (aprobacion humana explicita).

**Tecnologías y referentes asociados:** `Motor de politicas `IDEA-043` + perfiles de autonomia por agente`.

## 4. Beneficios esperados

- Permite autoampliacion agil en sandbox sin riesgo para el sistema operativo ni datos sensibles.

## 5. Riesgos, coste y dependencias

- Configuracion confusa si hay demasiadas reglas; ofrecer 3 presets claros (Conservador, Estandar, Laboratorio).

## 6. Alternativas o enfoques posibles

- 1) Bloquear toda instalacion o permitir todo sin filtro. 2) Escala progresiva de 4 niveles (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Implementar junto con `IDEA-043` como prerequisito indispensable de `IDEA-054`.
- **Referencias vinculadas:** `IDEA-043`, `IDEA-051`, `IDEA-054`
