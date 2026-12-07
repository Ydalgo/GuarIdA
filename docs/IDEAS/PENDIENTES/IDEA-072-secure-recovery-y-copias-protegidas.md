# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Secure Recovery: Copias inmutables, puntos de restauracion y recuperacion ante incidentes
- **Identificador:** IDEA-072
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Seguridad / Resiliencia (datos/, Recovery Manager)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Fase 4 del pilar de seguridad (respaldo de `Recovery Manager` en `IDEA-061`).

**¿Qué necesidad o mejora aborda?**

Ante ransomware, corrupcion de bases SQLite (`config.db`, `proyecto_grafo.db`) o memoria envenenada, GuarIdA debe poder volver a un estado limpio verificado.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Snapshots cifrados e inmutables (solo append/retencion) de configuracion, memoria verificada y grafos.
- Verificacion de integridad antes de restaurar y rollback atomico de Skills/modelos tras incidentes.

**Tecnologías y referentes asociados:** `Restic, snapshots SQLite verificados con SHA-256, `age`/`SOPS``.

## 4. Beneficios esperados

- Garantiza recuperacion rapida y segura frente a fallos graves o ataques destructivos.

## 5. Riesgos, coste y dependencias

- Consumo de disco por snapshots historicos; aplicar politica de retencion GFS (diario/semanal).

## 6. Alternativas o enfoques posibles

- 1) Copias manuales de `datos/`. 2) Snapshots automaticos cifrados previos a cambios criticos (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Implementar junto con `Recovery Manager` de `IDEA-061` y `IDEA-057`.
- **Referencias vinculadas:** `IDEA-023`, `IDEA-057`, `IDEA-061`
