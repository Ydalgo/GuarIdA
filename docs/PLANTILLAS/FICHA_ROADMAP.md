# Ficha de Roadmap — Plantilla Oficial (`FICHA_ROADMAP`)

> Plantilla para registrar fases, hitos y tareas planificadas alineadas con [`docs/ROADMAP.md`](../ROADMAP.md) y **NORMA**.

## Metadatos

| Campo | Valor |
| :--- | :--- |
| **ID** | `RM-XXX` |
| **Fase / Bloque** | `<Bloque o Fase>` |
| **Estado** | `PENDIENTE` / `EN_PROGRESO` / `COMPLETADO` / `BLOQUEADO` |
| **Version objetivo** | `<SemVer, ej. 0.2.0>` |
| **Responsable** | `<Equipo / rol>` |
| **ADR / IDEA relacionada** | `[ADR-XXX](../DECISIONES/...)` / `[IDEA-XXX](../IDEAS/...)` |

## 1. Objetivo

Descripcion concisa del valor tecnico o funcional que aporta el hito.

## 2. Alcance incluido y excluido

- **Incluido:** elementos concretos a entregar.
- **Excluido:** aspectos fuera de alcance en esta iteracion.

## 3. Criterios de cierre verificables

- [ ] Cambios implementados en `src/` sin introducir regresiones.
- [ ] Pruebas automatizadas ejecutadas y verificadas.
- [ ] Documentacion y [`docs/HISTORIAL/CHANGELOG.md`](../HISTORIAL/CHANGELOG.md) actualizados.
- [ ] Verificacion normativa (`norma verificar`, `norma auditar documentacion`, `norma auditar seguridad`) ejecutada.

## 4. Riesgos y dependencias

- **Dependencias previas:** `<IDs o modulos>`
- **Riesgos conocidos y mitigacion:** `<Descripcion>`

## 5. Trazabilidad

- **Archivos afectados:** `<rutas relativas>`
- **Evidencia de verificacion:** `<comando y resultado>`
