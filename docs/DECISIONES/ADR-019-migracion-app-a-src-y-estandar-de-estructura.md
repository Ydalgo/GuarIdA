# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Migración del código fuente de `app/` a `src/` y adopción del estándar de estructura de proyectos
- **Identificador:** ADR-019
- **Versión:** 1.0
- **Fecha de creación:** 2026-12-02
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `src/` (antes `app/`), lanzadores `*.bat`, `herramientas/`, `.github/workflows/release.yml`, `servidor/Dockerfile`, `runtime/python/python312._pth`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

`GuarIdA` usaba `app/` como raíz del código, mientras el estándar global (plugin `estandar-proyectos`) fija `src/` para todos los proyectos. Mantener dos convenciones dificultaba la uniformidad entre repositorios (GuarIdA, Open OCReader, futuros).

**¿Por qué es necesario?**

`src/` es la raíz que reconocen por defecto empaquetadores, CI y la comunidad; unifica la estructura y evita configuración especial por proyecto.

**¿Qué ocurriría si no existiese?**

Cada proyecto tendría una raíz de código distinta y las reglas globales exigirían excepciones permanentes.

**Objetivo principal:** Que todo el código fuente resida en `src/` sin romper imports, lanzadores, CI ni empaquetado.

**Objetivos secundarios:** Alinear documentación y reglas (`AGENTS.md`) con la estructura real.

## 3. Análisis de alternativas y decisiones

1. **Mantener `app/` como excepción heredada:** coste cero, pero deja a GuarIdA fuera del estándar. Descartada por decisión del usuario.
2. **Migrar a `src/` (elegida):** coste moderado (rutas en lanzadores, CI, herramientas, Docker y `python312._pth`), riesgo controlable con la suite de tests.

**Solución elegida:** `git mv app src` (conserva el historial) más actualización de todas las referencias.

**Consecuencias de la decisión:** Los paquetes portables y el Docker copian ahora `src/`; el intérprete embebido necesita `..\..\src` en `python312._pth` (lo genera `instalar_windows.ps1`).

## 4. Funcionamiento interno

**Flujo de arranque tras la migración:** lanzador (`Iniciar_*.bat`/`.sh`) -> `PYTHONPATH=<raíz>/src` -> `src/main.py` -> `guarida_manager`.

**Archivos actualizados:** `Iniciar_GuarIdA.bat`, `Iniciar_Servicio.bat`, `Iniciar_Web.bat`, `herramientas/linux/*.sh`, `herramientas/windows/crear_portable_win64.ps1`, `herramientas/windows/instalar_windows.ps1`, `herramientas/bench_*.py`, `.github/workflows/release.yml` (`PYTHONPATH: src`), `servidor/Dockerfile` (`COPY src/ /app/`), `AGENTS.md`, `README.md` y fichas de `docs/`.

## 5. Algoritmos y lógica de decisión

No aplica: es una reorganización estructural sin lógica de decisión ni fórmulas.

## 6. Elección tecnológica

Git (`git mv`), Python embebido (`python312._pth`), scripts `.bat`/`.sh`/`.ps1` y GitHub Actions. Sin tecnologías nuevas.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Sin cambios de superficie; `runtime/` y `datos/` siguen ignorados en Git.
- **Mantenimiento:** Cualquier script nuevo debe usar `src/`. Los clones existentes deben actualizar `runtime/python/python312._pth` (`..\..\src`) o reinstalar con `Instalar.bat`.
- **Deuda técnica conocida:** El estándar prevé `binarios/` para ejecutables externos, pero GuarIdA los guarda hoy en `datos/bin/`; ver `IDEA-010`.

## 8. Integración y pruebas

Verificado tras la migración con:
- `tests/test_estructura_rutas.py`: **8/8 OK** (`1.897s`).
- `tests/test_downloader.py`: **9/9 OK** (`1.225s`).
- `tests/test_tuning.py`: **22/22 OK** (`3.340s`).
- `tests/test_web.py`: **20/20 OK** (`25.087s`).
- `docs/PRUEBAS/estrategia_pruebas.md` actualizado.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-02 | `app/` -> `src/` | Estándar global de estructura | Uniformidad entre proyectos |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-001`, `ADR-018`
- **Módulos relacionados:** `docs/MODULOS/README.md`
- **Ideas relacionadas:** `docs/IDEAS/PENDIENTES/IDEA-010-alinear-binarios-y-estructura-con-estandar.md`
