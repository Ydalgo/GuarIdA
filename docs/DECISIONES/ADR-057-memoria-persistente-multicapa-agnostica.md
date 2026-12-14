# ADR-057: Memoria Persistente Multicapa Independiente del Modelo (`IDEA-019`)

## 1. Identificacion del componente
- **Nombre:** Memoria Episodica, Semantica y Procedimental Agnóstica al Modelo
- **Identificador:** `ADR-057`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `destilador_memoria.py`, `cache.py` y `ADR-048`)
- **Ubicacion en el proyecto:** `src/guarida_manager/destilador_memoria.py`, `src/guarida_manager/cache.py`, `src/guarida_manager/msda/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`GuarIdA` ya persiste `hechos_memoria` y `fichas_l1` (`ADR-015`), pero cambiar de modelo no conserva estructuradamente la experiencia procedimental (como se resolvio una tarea) ni episodica (traza de decisiones).

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Guardar memoria ligada a embeddings o formatos propietarios de un unico modelo.
- **Alternativa B (elegida):** Segregar en SQLite (`sesiones_chat.db` / `config.db`) tres capas declarativas en texto/JSON canonico: **episodica**, **semantica** y **procedimental** (vinculada a `msda_plantillas`), protegidas con integridad SHA-256 (`ADR-048`).

## 4. Funcionamiento interno
Al cerrar una sesion o tarea del Worker, `DestiladorMemoriaL1` clasifica y persiste hechos, episodios y procedimientos reutilizables con marca de modelo origen y confianza.

## 5. Algoritmos y logica de decision
Consolidacion con deduplicacion por similitud y *superseded* temporal; inyeccion acotada en Zona 2 del prompt (`chat.py`).

## 6. Eleccion tecnologica
Python 3.12, `sqlite3` WAL, `DestiladorMemoriaL1` y `MotorMSDA`.

## 7. Seguridad, rendimiento y mantenimiento
Sanitizacion RGPD antes de persistir; verificacion SHA-256 al recuperar (`ADR-048`).

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de transferencia de memoria procedimental al cambiar de modelo activo.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-057` formalizando `IDEA-019` sobre `destilador_memoria.py` | Conocimiento persistente agnostico | Cero perdida al cambiar modelo |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-019`](../IDEAS/IMPLEMENTADAS/IDEA-019-memoria-persistente-y-conocimiento-personal.md)
- **ADRs relacionados:** [`ADR-015`](ADR-015-optimizacion-adaptativa-contexto-y-memoria.md), [`ADR-048`](ADR-048-integridad-continua-modelos-memoria-rag.md)
