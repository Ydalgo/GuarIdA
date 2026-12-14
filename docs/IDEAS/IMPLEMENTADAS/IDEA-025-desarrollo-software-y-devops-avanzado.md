# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Desarrollo de software y DevOps avanzado (CI/CD, SAST/DAST, cobertura, releases e instaladores)
- **Identificador:** IDEA-025
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** DevOps / Calidad (Nivel 3B)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Complemento de `IDEA-012` (CodeGraph) e `IDEA-014`.

**¿Qué necesidad o mejora aborda?**

Cubre el ciclo completo de ingenieria de software mas alla de editar codigo: documentacion de APIs, cobertura, depuracion, seguridad de dependencias, CI/CD e instaladores.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Analisis estatico/dinamico, cobertura, depuracion automatizada y escaneo de vulnerabilidades.
- CI/CD, compilacion multiplataforma, instaladores, versiones/releases y migraciones.
- Pruebas de interfaz, accesibilidad y analisis de rendimiento.

**Tecnologías y referentes Open Source asociados:** `Ruff, Semgrep, SonarQube, Trivy, GitHub Actions, Jenkins, Playwright, pytest`.

## 4. Beneficios esperados

- Automatizacion integral de calidad, seguridad y entrega de software.

## 5. Riesgos, coste y dependencias

- Dependencias externas de CI/CD y riesgo en publicaciones automaticas; exigir aprobacion para releases.

## 6. Alternativas o enfoques posibles

- 1) Solo tests unitarios en worktree. 2) Pipeline DevOps modular conectable por perfil (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Integrar primero Ruff/pytest/Trivy en `orquestador_agentes.py` tras `IDEA-012`.
- **Referencias vinculadas:** `IDEA-012`, `IDEA-014`, `src/guarida_manager/orquestador_agentes.py`
