# Norma Universal: Pruebas y Verificacion — GuarIdA

> Referencia normativa de pruebas y control de calidad, alineada con [`docs/PRUEBAS/estrategia_pruebas.md`](../docs/PRUEBAS/estrategia_pruebas.md) y [`AGENTS.md`](../AGENTS.md).

## 1. Interprete y comandos oficiales

- **Windows (runtime embebido):**
  ```powershell
  .\runtime\python\python.exe -m unittest discover -s tests -p "test_*.py" -v
  ```
- **Bateria integral de verificacion:**
  ```powershell
  .\runtime\python\python.exe herramientas\verificar_todo.py --skip-tests
  ```
  (O sin `--skip-tests` para ejecutar la regresion completa.)
- **Entorno Linux / CI:** `PYTHONPATH=src python -m unittest discover tests` (ver [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)).

## 2. Requisitos de verificacion antes de entregar

- Ejecutar las pruebas relevantes a los modulos modificados y verificar que no haya regresiones.
- Comprobar integridad de enlaces internos de documentacion cuando se anadan o muevan archivos `.md`.
- Ejecutar `norma verificar`, `norma auditar documentacion` y `norma auditar seguridad` antes del cierre.
- Registrar unicamente resultados realmente ejecutados y verificados; nunca declarar pruebas omitidas como aprobadas.
