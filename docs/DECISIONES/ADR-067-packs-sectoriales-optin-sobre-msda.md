# ADR-067: Packs Sectoriales Opt-In sobre MSDA y RAG Especialidades (`IDEA-015`, `016`, `018`, `028`, `036`)

## 1. Identificacion del componente
- **Nombre:** Arquitectura de Packs Sectoriales Instalables (`SecOps`, `Ciencia`, `Legal/Admin`, `Productividad`)
- **Identificador:** `ADR-067`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `ADR-026` y `ADR-034`)
- **Ubicacion en el proyecto:** `src/guarida_manager/rag_especialidades.py`, `src/guarida_manager/msda/catalogos.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`GuarIdA` ya cuenta con `rag_especialidades.py` (`ADR-026`) para Psicologia/Psiquiatria, Abogacia e Informatica, y `MSDA-3` permite dar de alta nuevas especialidades en BD sin editar codigo. Las ideas sectoriales (`SecOps/DFIR`, `Ciencia/Estadistica`, `Administracion Publica/eIDAS`, `Domotica/Finanzas`) no deben cargarse por defecto en el nucleo sino instalarse como **packs sectoriales opt-in**.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Incluir herramientas de todos los sectores en el paquete base.
- **Alternativa B (elegida):** Definir un formato estandar de **Pack Sectorial MSDA** (criterios de curacion RAG + plantillas de prompts + conectores MCP opcionales declarados en `msda_catalogos` y verificados por `EvaluadorCapacidades`), dejando fuera las aplicaciones verticales completas descartadas (`ERP`, `VoIP`, `WMS`, `BMS`, `LiDAR`, `VFX`).

## 4. Funcionamiento interno
El usuario activa un pack sectorial desde Fase 8 / Web UI; MSDA registra sus criterios RAG, plantillas y dependencias en el grafo DAG (`DependenciasMSDA`).

## 5. Algoritmos y logica de decision
Validacion DAG de prerequisitos hardware/binarios antes de activar cualquier pack sectorial.

## 6. Eleccion tecnologica
Python 3.12, `MotorMSDA` (`ADR-034`) y `GestorRagsEspecialidad` (`ADR-026`).

## 7. Seguridad, rendimiento y mantenimiento
Cero impacto en RAM/disco si el usuario no activa un pack sectorial.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** esquema de importacion de packs sectoriales JSON firmados en `MSDA`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-067` consolidando `IDEA-015`, `016`, `018`, `028`, `036` sobre `MSDA` + `ADR-026` | Modularidad sectorial sin inflar core | Escalabilidad por dominio |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-015`](../IDEAS/PLANIFICADAS/IDEA-015-habilidades-especializadas-ciberseguridad-redes-reversing-flotas.md), [`IDEA-016`](../IDEAS/PLANIFICADAS/IDEA-016-habilidades-iot-finanzas-3d-ciencia-automatizacion-traduccion.md), [`IDEA-018`](../IDEAS/PLANIFICADAS/IDEA-018-habilidades-ciencias-salud-derecho-arquitectura-videojuegos-literatura.md), [`IDEA-028`](../IDEAS/PLANIFICADAS/IDEA-028-investigacion-cientifica-y-analisis-experimental.md), [`IDEA-036`](../IDEAS/PLANIFICADAS/IDEA-036-gestion-juridica-y-administracion-publica.md)
