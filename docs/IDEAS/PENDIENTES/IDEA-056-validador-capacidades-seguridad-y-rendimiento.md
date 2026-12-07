# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Validador en sandbox de capacidades adquiridas (funcionamiento, seguridad y consumo)
- **Identificador:** IDEA-056
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Capability Factory / Validacion (Nivel 4-5)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Subsistema de garantia de calidad de `IDEA-051`.

**¿Qué necesidad o mejora aborda?**

Ninguna capacidad creada o instalada por un agente debe pasar a produccion sin demostrar que funciona, es segura y cabe en los recursos del equipo.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Ejecucion automatica de pruebas con datos de muestra dentro de sandbox aislado.
- Medicion de consumo (RAM, VRAM, CPU, tiempo) y auditoria de seguridad/secretos (`Semgrep`/`Trivy`/`sanitizer.py`).

**Tecnologías y referentes asociados:** `pytest, Microsandbox/Docker, `psutil`, Semgrep/Trivy, `IDEA-020``.

## 4. Beneficios esperados

- Garantiza que las nuevas Skills no rompan GuarIdA ni introduzcan vulnerabilidades.

## 5. Riesgos, coste y dependencias

- Falsos positivos en tests sinteticos; incluir verificacion de post-condiciones reales (`IDEA-020`).

## 6. Alternativas o enfoques posibles

- 1) Confiar en que el codigo generado funciona. 2) Gate obligatorio de validacion en sandbox (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Construir sobre `GestorWorktreeAislado` / sandbox y `IDEA-050` (presupuestos).
- **Referencias vinculadas:** `src/guarida_manager/orquestador_agentes.py`, `IDEA-020`, `IDEA-050`, `IDEA-051`
