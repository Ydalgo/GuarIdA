# ADR-022: Alineacion de `binarios/`, `compilaciones/` y Migracion Automatica (`IDEA-010`)

## 1. Identificacion y metadatos

- **Identificador:** ADR-022
- **Fecha:** 2026-12-03
- **Estado:** Aceptada e implementada
- **Modulo o area afectada:** `src/guarida_manager/__init__.py`, `.gitignore`, `herramientas/windows/`, `.github/workflows/release.yml`
- **Responsable:** Equipo GuarIdA

## 2. Que es

Estandarizacion de la estructura de carpetas de **GuarIdA** para separar los ejecutables externos (`binarios/`) y los paquetes finales de distribucion (`compilaciones/`) del almacenamiento local de bases de datos y modelos (`datos/`), con migracion automatica al arranque desde el directorio heredado `datos/bin/`.

## 3. Por que existe

Tras la migracion de `app/` a `src/` ([`ADR-019`](ADR-019-migracion-app-a-src-y-estandar-de-estructura.md)), los binarios (`llama-server`, `git`, `ripgrep`) seguian residiendo en `datos/bin/` y los scripts de empaquetado escribian en `dist/` en lugar de `compilaciones/`, manteniendo una excepcion heredada respecto al estandar global de proyectos.

## 4. Alternativas consideradas

1. **Mantener `datos/bin/` y `dist/` como excepcion permanente:** coste cero de codigo, pero impide limpiar `datos/` sin arriesgar ejecutables descargados.
2. **Mover `binarios/` y `compilaciones/` con migracion automatica segura (Elegida):** separa limpiamente `runtime/`, `binarios/`, `datos/` y `compilaciones/`, migrando automaticamente `datos/bin/` en instalaciones previas sin romper configuraciones existentes.

## 5. Como funciona realmente

1. `resolver_directorio_binarios_guarida()` en [src/guarida_manager/\_\_init\_\_.py](../../src/guarida_manager/__init__.py) resuelve `RAIZ_PROYECTO / "binarios"` en modo portable (o `GUARIDA_HOME / "binarios"` si `GUARIDA_HOME` esta definido) y expone `DIRECTORIO_BINARIOS`, `DIRECTORIO_BINARIOS_CPU`, `DIRECTORIO_BINARIOS_GPU` y `DIRECTORIO_HERRAMIENTAS`.
2. `migrar_binarios_legados()` detecta `datos/bin/` al iniciar; si `binarios/` no existe lo mueve directamente y si ya existe fusiona archivos no presentes sin sobrescribir ni fallar ante ficheros bloqueados (`OSError`).
3. [crear_portable_win64.ps1](../../herramientas/windows/crear_portable_win64.ps1), [crear_msi_offline.ps1](../../herramientas/windows/crear_msi_offline.ps1) y [release.yml](../../.github/workflows/release.yml) empaquetan los artefactos `.zip`, `.msi` y `SHA256SUMS.txt` dentro de `compilaciones/`.
4. Se mantienen `configuracion/` y `servidor/` en raiz como excepciones documentadas para empaquetado Docker y `pyproject.toml`.

## 6. Tecnologias y dependencias

- Biblioteca estandar Python (`os`, `shutil`, `pathlib.Path`).
- PowerShell (`crear_portable_win64.ps1`, `crear_msi_offline.ps1`), WiX Toolset v5 y GitHub Actions.

## 7. Riesgos y limitaciones

- Si un proceso externo mantiene bloqueado un `.exe` dentro de `datos/bin/` durante la migracion, `migrar_binarios_legados()` omite ese fichero de forma segura sin abortar el arranque y podra completar la limpieza en el siguiente reinicio.

## 8. Pruebas y verificacion

- Verificado en [test_estructura_rutas.py](../../tests/test_estructura_rutas.py) mediante `test_resolucion_binarios_y_migracion_legada_idea010` y `test_gitignore_y_empaquetado_alineados_con_estandar`.

## 9. Historial de cambios y evolucion

| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-03 | Migracion `datos/bin/` -> `binarios/` y `dist/` -> `compilaciones/` | Cumplir `estandar-proyectos` y cerrar `IDEA-010` | Separacion limpia de ejecutables y releases |

## 10. Referencias y trazabilidad

- [`ADR-019`](ADR-019-migracion-app-a-src-y-estandar-de-estructura.md)
- [`IDEA-010`](../IDEAS/IMPLEMENTADAS/IDEA-010-alinear-binarios-y-estructura-con-estandar.md)
