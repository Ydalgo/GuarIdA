# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Aprovisionamiento Único Offline, Gobernanza Regional (EU AI Act) y Seguridad Postcuántica
- **Identificador:** ADR-003
- **Versión:** 1.0
- **Fecha de creación:** 2026-11-03
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `app/guarida_manager/downloader/`, `app/guarida_manager/security/`, `app/guarida_manager/core.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Garantizar que GuarIdA opere como un Búnker Digital 100 % offline tras una única ventana de aprovisionamiento inicial, cumpliendo simultáneamente con la normativa europea (EU AI Act, Directiva de Copyright) y protegiendo la integridad y confidencialidad local frente a amenazas criptográficas futuras (*harvest now, decrypt later*).

**¿Por qué es necesario?**

Evita telemetría, fugas de código fuente y riesgos legales en España/UE, a la vez que incluye modelos de embeddings para navegación AST desde el primer momento.

**¿Qué ocurriría si no existiese?**

Dependencia continua de red, pérdida de historial empírico al borrar archivos pesados y exposición de datos locales sensibles.

**Objetivo principal:**

Restringir la red a la fase de aprovisionamiento, auditar cumplimiento normativo, preservar métricas históricas en SQLite y cifrar datos con primitivas PQC-ready.

## 3. Análisis de alternativas y decisiones

**Soluciones consideradas:**

1. **Descargas bajo demanda en tiempo de ejecución:** Inviable en entorno búnker offline y propensa a telemetría no controlada.
2. **Cifrado clásico únicamente (AES-128 / PBKDF2-SHA256):** Menor margen de seguridad frente a Grover/computación cuántica.
3. **Aprovisionamiento one-shot + Gobernanza EU AI Act + PQC-Ready + Histórico inmutable (Elegida):**
   - Conexión limitada al aprovisionamiento inicial.
   - Auditoría normativa (`training_summary_url` Art. 53(1)(d) EU AI Act, Directiva 2019/790, licencias).
   - Preservación en SQLite (`archivado_sin_archivo`) al eliminar un `.gguf` para conservar benchmarks y `n_gpu_layers`.
   - KDF con SHAKE-256 (FIPS 202) y SHA3-512 + salt de 256 bits, cifrado autenticado (*Encrypt-then-MAC*) de 256 bits de seguridad cuántica y hashes SHA3-512/SHA-256.
   - Inclusión de embeddings (`nomic-embed-text-v1.5`) en catálogo inicial.

**Consecuencias de la decisión:**

El usuario conserva trazabilidad legal y técnica completa sin perder configuraciones calibradas aunque libere espacio en disco.

## 4. Funcionamiento interno

Durante la ventana de aprovisionamiento se descargan binarios `llama.cpp`, modelos GGUF generativos y modelos de embeddings; se verifican hashes SHA-256/SHA3-512, se evalúa el dictamen normativo y se almacenan los metadatos en SQLite. Si se borra un `.gguf`, su fila pasa a `archivado_sin_archivo` conservando sus métricas.

## 5. Algoritmos y lógica de decisión

- **Derivación de claves PQC-ready:** SHAKE-256 / SHA3-512 con salt de 256 bits + Encrypt-then-MAC de 256 bits.
- **Evaluación normativa:** Inspección declarativa de URL de resumen de entrenamiento, reservas TDM y licencia compatible.

## 6. Elección tecnológica

Biblioteca estándar `hashlib` (SHA3-512, SHAKE-256, SHA-256), `hmac`, `secrets` y `sqlite3`.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Resistencia postcuántica frente a Grover en cifrado simétrico y verificación criptográfica estricta de binarios/pesos.
- **Mantenimiento:** El catálogo normativo se actualiza declarativamente sin afectar al motor de inferencia.

## 8. Integración y pruebas

Cubierto por `tests/test_security.py`, `tests/test_downloader.py` y `tests/test_core.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-03 | ADR 0003 original | Aprovisionamiento offline y PQC | Seguridad búnker y cumplimiento UE |
| 1.1 | 2026-12-02 | Migración a Ficha Técnica de 10 secciones | Gobernanza documental obligatoria | Trazabilidad uniforme |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-004`, `ADR-005`, `ADR-008`
- **Módulos relacionados:** `docs/MODULOS/roles_y_seguridad_bunker.md`, `docs/MODULOS/aprovisionamiento_y_modelos.md`
