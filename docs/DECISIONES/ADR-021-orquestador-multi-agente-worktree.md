# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Orquestador Multi-Agente (Coder / Tester / Reviewer) sobre Git Worktree Aislado
- **Identificador:** ADR-021
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-03
- **Última modificación:** 2026-12-03
- **Estado:** Implementado y Verificado
- **Ubicación en el proyecto:** `src/guarida_manager/orquestador_agentes.py`, `src/guarida_manager/web/server.py`, `src/guarida_manager/web/static/index.html`, `src/guarida_manager/web/static/app.js`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Permitir que GuarIdA ejecute bucles autónomos de edición y verificación de código (`Coder` -> `Tester` -> `Reviewer`) en Fase 9 sin exponer nunca la rama de trabajo principal del usuario a parches rotos, errores de sintaxis, filtraciones de secretos ni comandos arbitrarios de shell.

**¿Por qué es necesario?**

Un modelo cuantizado puede producir código con errores sintácticos o regresiones; probarlo directamente en el repositorio activo corrompería el código del usuario.

**¿Qué ocurriría si no existiese?**

Los agentes quedarían limitados a sugerir texto en el chat sin poder validar compilación, sintaxis AST ni tests automatizados en un entorno aislado.

**Objetivo principal:**

Orquestar el bucle iterativo multi-rol usando `MensajeInterModelo` sobre un `git worktree` temporal aislado (o sandbox copiado si no hay `.git`) con validación sintáctica y lista blanca de comandos de prueba.

## 3. Análisis de alternativas y decisiones

1. **Aplicar parches directamente en la carpeta del usuario:** descartado por riesgo de pérdida o corrupción de trabajo no guardado.
2. **Contenedores Docker efímeros por parche:** descartado por peso en RAM/disco y requisitos de privilegios incompatibles con el búnker ligero (`ADR-001`).
3. **`GestorWorktreeAislado` (`git worktree add` + fallback sandbox) + `OrquestadorMultiAgente` (Elegida):** aislamiento nativo ligero con limpieza garantizada (`__exit__`), validación AST previa y lista blanca de comandos `unittest`/`pytest`.

## 4. Funcionamiento interno

1. **Planificación (`CoordinadorCPU`):** enruta la tarea y emite `MensajeInterModelo` (`PLAN_TRABAJO` / `SOLICITUD_CODIGO`).
2. **Entorno aislado (`GestorWorktreeAislado`):** crea `git worktree add -b guarida-wt-<id> <tmp> HEAD` (o copia temporal filtrada si no hay `.git`).
3. **Edición (`Coder` + `aplicar_cambios_en_worktree`):** valida `validar_ruta_relativa_segura()` (bloquea `..`, `.git`, `.env*`, `*.key`, `*.pem`, `*.db`) y `ast.parse()` para archivos `.py` antes de escribir.
4. **Verificación (`Tester`):** ejecuta únicamente `python -m unittest ...` o `pytest ...` sin operadores de shell (`&&`, `|`, `;`, etc.).
5. **Auditoría (`Reviewer`):** revisa `git diff` buscando fugas de secretos (`AKIA...`, `ghp_...`, claves privadas) y evalúa el resultado del `Tester`; si falla, reinyecta el feedback estructurado al `Coder` hasta `max_iteraciones`.
6. **Cierre limpio:** elimina el worktree y la rama temporal sin alterar el repositorio principal, devolviendo el `diff` y dictamen al usuario.

## 5. Algoritmos y lógica de decisión

Bucle iterativo acotado (`1..max_iteraciones`) con corte temprano al obtener `Reviewer.aprobado == True` (0 hallazgos y `Tester.exito == True`).

## 6. Elección tecnológica

Python estándar (`ast`, `subprocess`, `tempfile`, `shutil`, `re`) + `git` portable (`GestorHerramientasBunker`). Cero dependencias externas.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** aislamiento total del repo principal, bloqueo de path traversal/secretos, lista blanca de comandos de test y detección de claves en `diff`.
- **Mantenimiento:** `generar_parche_fn` desacoplado permite conectar cualquier modelo local o doble determinista de test.

## 8. Integración y pruebas

- `tests/test_orquestador_agentes.py`: **`3/3 OK`** (`2.807 s`) cubriendo autocorrección iterativa (error AST -> reintento -> tests OK manteniendo repo principal intacto), bloqueo de rutas/comandos inseguros y detección de secretos en `diff`.
- `tests/test_web.py::test_multi_agent_orchestrator_endpoints`: verifica `GET /api/agents/status` y `POST /api/agents/run`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-03 | Implementación de `OrquestadorMultiAgente` y Fase 9 UI | Completar Punto 3 del Roadmap (`IDEA-005`) | Bucle agéntico aislado y verificable |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-004`, `ADR-005`, `ADR-017`
- **Módulos relacionados:** `docs/MODULOS/roles_y_seguridad_bunker.md`, `docs/MODULOS/interfaz_web_y_tuneles.md`
- **Ideas relacionadas:** [`IDEA-005`](../IDEAS/IMPLEMENTADAS/IDEA-005-orquestador-multi-agente-fase9.md)
