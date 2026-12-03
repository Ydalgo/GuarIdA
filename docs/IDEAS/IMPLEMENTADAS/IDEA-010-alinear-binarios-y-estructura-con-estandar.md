# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Alinear `binarios/`, `compilaciones/` y carpetas auxiliares con el estándar de estructura
- **Identificador:** IDEA-010
- **Fecha de propuesta:** 2026-12-02
- **Estado:** Implementada
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Resolución de rutas (`DIRECTORIO_RAIZ_GUARIDA`), `downloader/binaries.py`, `herramientas/`, `configuracion/`, `servidor/`

## 2. Origen y motivación

Tras la migración `app/` -> `src/` (`ADR-019`), la estructura de GuarIdA sigue difiriendo del estándar `estandar-proyectos`: los ejecutables externos (`llama-server`, `git`, `ripgrep`) viven en `datos/bin/` en lugar de `binarios/`, no existe `compilaciones/` para los paquetes de Release y hay carpetas propias (`configuracion/`, `servidor/`, `repositorio_demo/`).

## 3. Descripción de la propuesta

Mover los binarios externos a `binarios/` (separándolos de los datos del usuario), generar los paquetes `.zip`/`.msi` en `compilaciones/`, y decidir si `configuracion/` y `servidor/` se mantienen como excepciones documentadas o se integran en `herramientas/`.

## 4. Beneficios esperados

- Limpiar `datos/` sin riesgo de borrar ejecutables (y viceversa).
- Uniformidad con Open OCReader y futuros proyectos.

## 5. Riesgos, coste y dependencias

- Cambio de rutas persistidas en `config.db` y en instalaciones existentes (requiere migración automática).
- Afecta a `binaries.py`, instaladores, tests y fichas de módulos.

## 6. Alternativas o enfoques posibles

Mantener `datos/bin/` como excepción documentada en `AGENTS.md` (coste cero) frente a migrar con detección y movimiento automático al primer arranque (recomendado).

## 7. Criterio de activación o cierre

- **Motivo de cierre:** Implementado en `src/guarida_manager/__init__.py` (`resolver_directorio_binarios_guarida()` y `migrar_binarios_legados()`), `.gitignore`, `crear_portable_win64.ps1`, `crear_msi_offline.ps1` y `.github/workflows/release.yml`, manteniendo `configuracion/` y `servidor/` como excepciones documentadas en `ADR-022`.
- **Referencias vinculadas:** [`ADR-019`](../../DECISIONES/ADR-019-migracion-app-a-src-y-estandar-de-estructura.md), [`ADR-022`](../../DECISIONES/ADR-022-alineacion-binarios-y-compilaciones-estandar.md)
