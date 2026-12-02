# Reglas de Gobernanza, Documentación y Trazabilidad — GuarIdA

> **Ámbito:** Aplica de forma obligatoria a cualquier persona o agente IA que trabaje sobre el repositorio `GuarIdA`.
> **Regla Fundamental:** Todo documento o cambio técnico en `GuarIdA` debe explicar siempre: **qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.**

---

## 1. Documentación obligatoria ante cualquier cambio

Ninguna funcionalidad, refactorización, optimización, algoritmo, corrección de arquitectura o decisión técnica se considera terminada hasta que su documentación esté creada o actualizada en `docs/` siguiendo las plantillas oficiales:

1. **Decisiones de arquitectura y diseño (`docs/DECISIONES/ADR-NNN-<slug>.md`):**
   - Obligatorio crear o actualizar un ADR usando `docs/PLANTILLAS/FICHA_TECNICA.md` (10 secciones completas) ante cambios de arquitectura, selección de motores, esquemas de persistencia, protocolos o flujos de producto, y enlazarlo en `docs/DECISIONES/README.md`.
2. **Módulos del sistema (`docs/MODULOS/<modulo>.md`):**
   - Si el cambio crea o altera la responsabilidad, APIs públicas, entradas/salidas o esquema SQLite de un módulo en `src/guarida_manager/`, debe actualizarse su ficha técnica (10 secciones) y `docs/MODULOS/README.md`.
3. **Algoritmos y heurísticas (`docs/ALGORITMOS/<algoritmo>.md`):**
   - Cualquier cambio en fórmulas de scoring, pesos, umbrales, colas de prioridad, cálculo de VRAM/KV, chunking, búsqueda híbrida, reranking o destilación de memoria exige actualizar la ficha del algoritmo con su ejemplo práctico, casos especiales y limitaciones, y su índice en `docs/ALGORITMOS/README.md`.
4. **Pruebas y verificación (`docs/PRUEBAS/estrategia_pruebas.md`):**
   - Todo cambio en código debe ejecutarse y validarse con `.\runtime\python\python.exe -m unittest discover -s tests ...` y mantener actualizada `docs/PRUEBAS/estrategia_pruebas.md`.
5. **Ideas y funcionalidades futuras (`docs/IDEAS/<ESTADO>/IDEA-NNN-<slug>.md`):**
   - Toda propuesta o línea de investigación futura (incluida su aceptación, aplazamiento o descarte) debe registrarse con `docs/PLANTILLAS/FICHA_IDEA.md` (7 secciones) y moverse entre `PENDIENTES/`, `PLANIFICADAS/`, `EN_DESARROLLO/`, `IMPLEMENTADAS/` y `DESCARTADAS/` según su ciclo de vida, actualizando `docs/IDEAS/README.md`.
6. **Registro histórico y mapa global (`docs/HISTORIAL/CHANGELOG.md`, `docs/ARQUITECTURA.md`, `docs/README.md`):**
   - Todo cambio relevante debe añadir una entrada fechada en `docs/HISTORIAL/CHANGELOG.md` y actualizar `docs/README.md` si se añaden documentos principales.

---

## 2. Normas de compatibilidad GitHub y estilo documental

| Elemento | Norma obligatoria |
| :--- | :--- |
| Documento principal de carpeta | `README.md` |
| Registro de cambios | `CHANGELOG.md` (en `docs/HISTORIAL/CHANGELOG.md`) |
| Formato y codificación | Markdown (`.md`) estándar compatible con GitHub, UTF-8 |
| Nombres de archivos | ASCII puro, minúsculas/slug o prefijo estándar (`ADR-NNN-`, `IDEA-NNN-`), sin tildes ni `ñ` |
| Carpetas documentales | Español, MAYÚSCULAS, ASCII puro (`DECISIONES/`, `MODULOS/`, `ALGORITMOS/`, `IDEAS/`, `PRUEBAS/`, `HISTORIAL/`, `PLANTILLAS/`) |
| Contenido | Español técnico claro |
| Enlaces e imágenes | Rutas relativas dentro del repositorio; recursos almacenados en el propio proyecto |
| Diagramas y extensiones | Mermaid soportado por GitHub; prohibido depender de extensiones propietarias de editores |

---

## 3. Reglas técnicas y de entorno del proyecto

- **Estructura de carpetas (estándar `estandar-proyectos`):** el código fuente vive en `src/` (`src/main.py`, `src/guarida_manager/`); pruebas en `tests/`; scripts en `herramientas/`; `runtime/` (Python embebido) y `datos/` están ignorados en Git. `PYTHONPATH` debe apuntar a `src` (el Python embebido lo hace vía `runtime/python/python312._pth` con `..\..\src`).

- **Intérprete Python oficial del proyecto:** En Windows usar siempre `.\runtime\python\python.exe` con `-m unittest discover -s tests -p <patron> -v` (no invocar rutas con `/` directamente sobre `unittest` por compatibilidad del Python embebido).
- **Aislamiento de workspaces:** Trabajar únicamente dentro de `GuarIdA`; no modificar carpetas limpias de referencia ni archivos temporales fuera del proyecto.
- **Seguridad y credenciales:** Nunca imprimir, registrar ni subir tokens PAT, claves API o credenciales en archivos de documentación, logs o commits.
- **Rigor técnico:** Citar exclusivamente rutas, símbolos, esquemas SQLite, fórmulas y resultados de tests verificados en el código real. No dejar secciones vacías ni genéricas.

---

## 4. Flujo obligatorio antes de subir a GitHub

1. Verificar que los cambios de código pasan las suites de `tests/` correspondientes.
2. Confirmar que las fichas en `docs/` reflejan exactamente el estado final del código y que todos los enlaces relativos son válidos.
3. Revisar `git status` para asegurar que no se incluyen bases de datos locales (`datos/*.db`), logs, cachés ni binarios no rastreados.
