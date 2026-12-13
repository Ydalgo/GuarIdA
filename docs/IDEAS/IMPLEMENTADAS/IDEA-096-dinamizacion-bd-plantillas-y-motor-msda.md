# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificacion de la idea

- **Titulo:** Dinamizacion de bloques estaticos mediante SQLite + Plantillas y Motor MSDA (Sincronizacion, Dependencias y Automatizacion)
- **Identificador:** IDEA-096
- **Fecha de propuesta:** 2026-12-13
- **Estado:** Planificada
- **Prioridad estimada:** Alta
- **Area del sistema afectada:** Nucleo / Persistencia (`cache.py`), Aprovisionamiento (`downloader/`), Calibracion (`calibracion/`), Tuning/Evaluacion (`tuning/`, `evaluacion/`), RAG/Clinica (`rag_especialidades.py`, `apoyo_clinico.py`), Orquestacion (`orquestador_agentes.py`, `worker/`), Web UI (`web/`).

## 2. Origen y motivacion

**¿De donde surge la idea?**

De la revision arquitectonica realizada el `2026-12-13` sobre `src/guarida_manager/`, donde se identificaron **8 bloques estaticos** con catalogos, plantillas, reglas, manifiestos y lexicones codificados directamente en Python o HTML, junto con la necesidad de un motor centralizado (**MSDA**) que coordine su sincronizacion, grafo de dependencias y automatizacion.

**¿Que necesidad o mejora aborda?**

Evita tener que modificar codigo fuente cada vez que se incorpora un nuevo modelo GGUF, una nueva especialidad RAG, un nuevo perfil de calibracion/prompt, un protocolo clinico o una herramienta externa. Ademas, resuelve la falta de un grafo unico de dependencias y sincronizacion automatica entre SQLite, binarios, modelos, OpenCode, `Local Worker` e interfaz web.

## 3. Descripcion de la propuesta

1. **Migracion progresiva de los 8 bloques estaticos a SQLite + Plantillas:**
   - Catalogo de modelos y asignacion de roles (`CatalogoModelos`, `RolAgente`).
   - Manifiestos de herramientas, binarios `llama.cpp` y paquetes `pip` pineados (`MANIFIESTO_HERRAMIENTAS`, `CHECKSUMS_CONOCIDOS`, `PAQUETES_PINNED`).
   - Plantillas de prompts madre y perfiles CAM (`PLANTILLAS_PROMPT_MADRE`, `PERFILES_COMPORTAMIENTO_BASE`, regex de clasificacion).
   - Perfiles de tuning, escenarios de bateria y banco `BANCO_GROUND_TRUTH`.
   - Criterios y especialidades RAG (`CRITERIOS_ESPECIALIDADES`).
   - Lexicones y plantillas de informe clinico (`apoyo_clinico.py`).
   - Politicas de seguridad y plantillas de flujos del orquestador multi-agente (`orquestador_agentes.py`).
   - Vistas y fases de la interfaz web (`web/static/index.html`) generadas desde metadatos/plantillas.
2. **Motor MSDA (Motor de Sincronizacion, Dependencias y Automatizacion):**
   - **Sincronizacion:** mantiene coherentes las tablas SQLite (`config.db` / `msda.db`), manifiestos locales, `opencode.json` y el estado de la Web UI.
   - **Dependencias:** evalua un DAG de prerequisitos (hardware, binarios con SHA-256, paquetes Python, modelos, packs RAG) antes de activar cualquier perfil, especialidad o flujo.
   - **Automatizacion:** ejecuta disparadores deterministas (al abrir búnker, cambiar hardware/modelo o detectar cambios en archivos) integrados con `GuarIdA Local Worker` sin bloquear el hilo principal.

## 4. Beneficios esperados

- **Escalabilidad sin tocar codigo:** altas y actualizaciones de modelos, especialidades, prompts y benchmarks mediante registros en BD y plantillas versionadas.
- **Trazabilidad y reproducibilidad:** cada plantilla, catalogo o regla queda versionado con hash SHA-256 y fecha en SQLite.
- **Cero desalineacion:** el motor MSDA garantiza que Web UI, CLI, OpenCode, MCP y `Local Worker` consuman siempre la misma configuracion vigente.
- **Seguridad reforzada:** validacion previa de dependencias e integridad antes de habilitar capacidades o descargas.

## 5. Riesgos, coste y dependencias

- **Complejidad tecnica estimada:** Media-Alta (requiere migracion incremental por fases para no romper compatibilidad con tests existentes).
- **Riesgos de seguridad:** externalizar manifiestos, paquetes `pip` o patrones de seguridad a BD exige **firma/hash SHA-256** y tablas protegidas para evitar manipulacion o inyeccion.
- **Dependencias previas:** `GestorCache` (`src/guarida_manager/cache.py`), `GuarIdA Local Worker` Etapa 1 (`src/guarida_manager/worker/`) y `ADR-033` (perfiles de servicio).

## 6. Alternativas o enfoques posibles

- **Alternativa A:** Mantener todo en diccionarios Python y editar codigo en cada release (descartada por baja escalabilidad).
- **Alternativa B:** Usar archivos YAML/JSON sueltos sin SQLite ni motor de dependencias (descartada por riesgo de desincronizacion y falta de consultas/transacciones atomicas).
- **Alternativa C (Elegida):** Esquema **SQLite + Plantillas versionadas + Motor MSDA** con semillas iniciales (`seed`) idempotentes desde los valores actuales en Python para migracion sin friccion.

## 7. Criterio de activacion o cierre

- **Condiciones para pasar a implementacion:** Diseno tecnico aprobado en [`ADR-034`](../../DECISIONES/ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md) e incorporacion al [`ROADMAP.md`](../../ROADMAP.md) como **Bloque D (MSDA-1..MSDA-4)**.
- **Referencias vinculadas:** [`ADR-034`](../../DECISIONES/ADR-034-motor-msda-y-dinamizacion-bd-plantillas.md), [`ADR-033`](../../DECISIONES/ADR-033-modo-servidor-inferencia-y-perfiles.md), [`cache.py`](../../../src/guarida_manager/cache.py), [`worker/service.py`](../../../src/guarida_manager/worker/service.py).
