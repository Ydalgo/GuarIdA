# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Destilador de Memoria L1 y Poda/Compresión BPE de Árboles AST
- **Identificador:** ALG-MEMORIA-BPE
- **Versión:** 1.1
- **Fecha de creación:** 2026-11-08
- **Última modificación:** 2026-12-02
- **Estado:** Implementado y Validado
- **Ubicación en el proyecto:** `app/guarida_manager/destilador_memoria.py`, `app/guarida_manager/arbol_nodos.py` (`minificar_codigo_bpe`, `construir_contexto_optimo`)
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

1. Los hechos declarativos acumulados en `hechos_proyecto` contienen múltiples entradas por sujeto, historial `superseded` y redacción verbosa que infla Zona 2 en cada turno.
2. El código Python sin podar incluye métodos hermanos no relevantes, comentarios `#`, docstrings largos y 4 espacios de indentación que consumen decenas de tokens BPE innecesarios.

**Objetivo principal:**

Compactar `hechos_proyecto` activos en una `ficha_l1` versionada de mínimo tamaño por sujeto, y podar/minificar árboles AST conservando sintaxis Python válida y firmas exactas.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** Enviar toda la tabla `hechos_proyecto` en JSON crudo o enviar archivos `.py` completos sin poda.
- **Solución elegida:** `DestiladorMemoriaL1.destilar_hechos_a_ficha()` (`ADR-015`) + poda de esqueleto AST y `minificar_codigo_bpe()` (`ADR-009`).

## 4. Funcionamiento interno

1. **Destilación L1 (`destilador_memoria.py`):** Filtra únicamente hechos con estado `activo`, agrupa y deduplica por `sujeto`, emite una sola línea compacta por sujeto respetando techo `max_tokens` y versiona `l1_version` cuando cambia el digest.
2. **Poda AST + Minificación BPE (`arbol_nodos.py`):**
   - `construir_contexto_optimo()` conserva únicamente la cabecera de clase y el método objetivo.
   - `minificar_codigo_bpe()` elimina comentarios `#`, docstrings redundantes y líneas en blanco, y comprime la indentación de 4 espacios a 1 espacio por nivel.

## 5. Algoritmos y lógica de decisión

- **Resultados empíricos verificados:**
  - `minificar_codigo_bpe` + esqueleto AST (`ADR-009`): reduce tokens de prompt de `629` a `164` (`-73,93 %`), bajando latencia de `8363 ms` a `3193 ms` (`2,62x`) y subiendo calidad de `75,0 %` a `87,5 %`.
  - `DestiladorMemoriaL1` (`ADR-015`): reduce Zona 2 de `2208` a `1465` caracteres en 20 hechos / 5 sujetos (`-33,7 %`), estabilizando el prefijo KV.
- **Casos especiales:** Si un comentario contiene directivas críticas o docstrings requeridos en pruebas de especificación, puede desactivarse la minificación agresiva por flag de contexto.

## 6. Elección tecnológica

Python estándar (`ast`, `re`, `hashlib`, `sqlite3`).

## 7. Seguridad, rendimiento y mantenimiento

Preserva la semántica ejecutable de Python (indentación uniforme 1 espacio por nivel) y mantiene inmutable el historial `superseded` en SQLite para auditoría.

## 8. Integración y pruebas

Cubierto por `tests/test_proyectos.py`, `tests/test_cache.py` y `herramientas/bench_adr0015.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-08 | Esqueleto AST y `minificar_codigo_bpe` | ADR-009 | -73,93% tokens en código |
| 1.1 | 2026-11-28 | `DestiladorMemoriaL1` (M2) | ADR-015 | -33,7% caracteres de memoria |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-009`, `ADR-012`, `ADR-015`
- **Módulos relacionados:** `docs/MODULOS/contexto_adaptativo_y_memoria.md`, `docs/MODULOS/proyectos_rag_y_grafo_ast.md`
