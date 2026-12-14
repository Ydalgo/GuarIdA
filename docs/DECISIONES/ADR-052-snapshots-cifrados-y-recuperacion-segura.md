# ADR-052: Snapshots Cifrados y Recuperacion Segura de Bases SQLite (`IDEA-072`)

## 1. Identificacion del componente
- **Nombre:** Gestor de Copias Inmutables y Restauracion Verificada (`Secure Recovery`)
- **Identificador:** `ADR-052`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `cache.py`, `msda/` y `downloader/crypto.py`)
- **Ubicacion en el proyecto:** `src/guarida_manager/cache.py`, `src/guarida_manager/downloader/crypto.py`, `src/guarida_manager/cli.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Ante corrupcion de SQLite (`config.db`, `msda.db`, `proyecto_grafo.db`, `clinica.db`) o envenenamiento de memoria, GuarIdA debe poder restaurar un punto limpio verificado.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Copias manuales sin cifrar ni verificar integridad.
- **Alternativa B (elegida):** Snapshots consistentes (`sqlite3.Connection.backup()`) empaquetados con SHA-256 y cifrados con `BovedaCriptograficaPostcuantica` (`crypto.py`), manteniendo retencion rotativa y rollback atomico.

## 4. Funcionamiento interno
1. `backup()` consistente de las BDs activas en caliente.
2. Calculo de manifiesto SHA-256 y cifrado local opcional con clave maestra.
3. Antes de restaurar, verificacion de integridad SHA-256 del snapshot; en caso contrario, aborta `fail-closed`.

## 5. Algoritmos y logica de decision
Politica de retencion rotativa (ultimos N snapshots) + validacion criptografica previa a sobrescritura.

## 6. Eleccion tecnologica
Python 3.12 (`sqlite3.backup`), `BovedaCriptograficaPostcuantica` (`downloader/crypto.py`).

## 7. Seguridad, rendimiento y mantenimiento
100 % offline sin dependencias externas obligatorias como `restic`.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de backup/restauracion consistente y rechazo de snapshot corrupto.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-052` formalizando `IDEA-072` sobre `sqlite3.backup` + `crypto.py` | Resiliencia ante corrupcion o incidentes | Recuperacion atomica verificada |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-072`](../IDEAS/IMPLEMENTADAS/IDEA-072-secure-recovery-y-copias-protegidas.md)
- **ADRs relacionados:** [`ADR-003`](ADR-003-aprovisionamiento-offline-gobernanza-postcuantica.md)
