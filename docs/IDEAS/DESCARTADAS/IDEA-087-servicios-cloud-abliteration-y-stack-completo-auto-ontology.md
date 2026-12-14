# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Servicios cloud de `abliteration` (`Heretics.fun`) y despliegue literal del stack completo de `NVIDIA Auto Ontology`
- **Identificador:** IDEA-087
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Descartada
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Seguridad / Búnker, Despliegue y Datos

## 2. Origen y motivación

**¿De dónde surge la idea?**

Evaluación de `Heretics.fun` (servicio web de modificación de modelos con monedero y tokens) y del despliegue completo multi-servicio de `NVIDIA/auto-ontology` (Frontend + FastAPI + Ingestión + PostgreSQL/pgvector + puertos internos 3001/3002 sin autenticación propia).

**¿Qué necesidad o mejora aborda?**

Evitar dependencias en la nube con exposición de modelos/datos y evitar introducir infraestructura pesada o insegura en el entorno local de GuarIdA.

## 3. Descripción de la propuesta

Integrar `Heretics.fun` para modificar modelos en la nube o empaquetar el stack completo de `NVIDIA/auto-ontology` dentro de GuarIdA.

## 4. Beneficios esperados

- Evitar cómputo local en CPU para `abliteration` o reutilizar directamente servicios web ya existentes.

## 5. Riesgos, coste y dependencias

- **`Heretics.fun`:** rompe el principio de búnker 100 % offline, exige subir modelos a servidores de terceros, conectar monedero y depender de tokens externos.
- **Stack completo de `NVIDIA/auto-ontology`:** exige PostgreSQL + `pgvector` + múltiples servicios en red y expone puertos internos (3001/3002) sin autenticación propia en ingestión, incrementando la superficie de ataque y complejidad frente a SQLite portable.

## 6. Alternativas o enfoques posibles

- Usar modelos GGUF *abliterated* locales o `Heretic` local (`IDEA-081`), y extraer únicamente el patrón semántico de ontología certificada sobre SQLite (`IDEA-083`).

## 7. Criterio de activación o cierre

- **Motivo de descarte:** Incompatibles con la arquitectura local, ligera, sin dependencias de nube/tokens y con seguridad por defecto de GuarIdA.
- **Referencias vinculadas:** [`IDEA-081`](../IMPLEMENTADAS/IDEA-081-modelos-abliterated-y-herramienta-heretic-local.md), [`IDEA-083`](../IMPLEMENTADAS/IDEA-083-capa-semantica-ontologia-y-certificacion-capacidades.md).
