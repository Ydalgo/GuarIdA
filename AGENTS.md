# Reglas Especificas del Repositorio — GuarIdA

> Este proyecto sigue los estandares globales **Estandar Documentacion** y **Estandar Proyectos** (`docs/` en espanol MAYUSCULAS + nombres ASCII puros, Markdown UTF-8 compatible con GitHub, rutas relativas y codigo fuente en `src/`).

---

## 1. Documentacion y trazabilidad en `GuarIdA`

Ante cualquier cambio tecnico, actualizar en `docs/` antes de dar la tarea por terminada:
- **Decisiones / Modulos / Algoritmos:** usar [`docs/PLANTILLAS/FICHA_TECNICA.md`](docs/PLANTILLAS/FICHA_TECNICA.md) (10 secciones) en `docs/DECISIONES/`, `docs/MODULOS/` o `docs/ALGORITMOS/` y su `README.md` indice.
- **Ideas / Propuestas / Descartes:** usar [`docs/PLANTILLAS/FICHA_IDEA.md`](docs/PLANTILLAS/FICHA_IDEA.md) (7 secciones) en `docs/IDEAS/<ESTADO>/` y actualizar `docs/IDEAS/README.md`.
- **Pruebas e Historial:** registrar resultados verificados en [`docs/PRUEBAS/estrategia_pruebas.md`](docs/PRUEBAS/estrategia_pruebas.md) y anadir entrada fechada en [`docs/HISTORIAL/CHANGELOG.md`](docs/HISTORIAL/CHANGELOG.md).

---

## 2. Entorno, rutas y reglas tecnicas de `GuarIdA`

- **Estructura local:** codigo fuente en `src/` (`src/main.py`, `src/guarida_manager/`), pruebas en `tests/`, utilidades en `herramientas/`. `runtime/` (Python embebido), `binarios/` (ejecutables externos descargables), `datos/` (bases de datos, modelos, logs) y `compilaciones/` (paquetes de release) estan ignorados en Git. (`configuracion/` y `servidor/` se mantienen como excepciones documentadas en `ADR-022`).
- **Interprete Python oficial (Windows):** usar siempre `.\runtime\python\python.exe -m unittest discover -s tests -p <patron> -v` (no pasar rutas con `/` directamente a `unittest`). `PYTHONPATH` apunta a `src` (via `runtime/python/python312._pth` con `..\..\src`).
- **Aislamiento de workspaces:** trabajar unicamente dentro de `GuarIdA`; no modificar carpetas limpias de referencia ni archivos temporales externos.
- **Seguridad y rigor:** nunca incluir tokens PAT, claves API, bases de datos (`datos/*.db`), logs ni binarios en docs o commits; citar solo rutas, simbolos, esquemas SQLite y resultados de tests realmente verificados.
