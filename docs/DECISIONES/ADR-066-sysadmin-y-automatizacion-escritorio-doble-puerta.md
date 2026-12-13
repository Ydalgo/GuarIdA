# ADR-066: Habilidades SysAdmin y Automatizacion de Escritorio bajo Doble Puerta (`IDEA-023`, `027`)

## 1. Identificacion del componente
- **Nombre:** Conectores SysAdmin y UI Automation/Ofimatica sobre `GestorAccionesSO`
- **Identificador:** `ADR-066`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `ADR-027` `acciones_so.py`)
- **Ubicacion en el proyecto:** `src/guarida_manager/acciones_so.py`, `src/guarida_manager/mcp/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Tareas de administracion de sistemas (virtualizacion, backups, diagnostico) y ofimatica/escritorio requieren interactuar con el SO anfitrion de forma segura y auditable.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Permitir scripts GUI/PowerShell sin control ni doble puerta.
- **Alternativa B (elegida):** Reutilizar obligatoriamente `GestorAccionesSO` (`ADR-027`: parser sin `shell=True`, aprobacion previa del usuario + elevacion nativa UAC/pkexec cuando aplique) para todo comando SysAdmin y usar generacion directa de archivos (DOCX/XLSX/PDF) antes que automatizacion GUI fragil.

## 4. Funcionamiento interno
Toda accion de sistema o escritorio se registra como solicitud de permiso en `acciones_so.py` y se ejecuta solo tras aprobacion explicita.

## 5. Algoritmos y logica de decision
Jerarquia de preferencia: `API/archivo directo > CLI auditada > UI Automation` (ultima opcion, siempre con confirmacion).

## 6. Eleccion tecnologica
Python 3.12, `GestorAccionesSO` (`ADR-027`) y `PAQUETES_PINNED` (`reportlab`, etc.).

## 7. Seguridad, rendimiento y mantenimiento
Protegido por lista blanca de comandos y bloqueo de operadores shell (`&&`, `|`, `;`, `>`).

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de integracion de nuevos subcomandos SysAdmin en `test_acciones_so.py`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-066` consolidando `IDEA-023` y `027` sobre `acciones_so.py` | Reutilizar doble puerta `ADR-027` | Automatizacion segura |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-023`](../IDEAS/PLANIFICADAS/IDEA-023-gestion-sistemas-y-administracion-informatica.md), [`IDEA-027`](../IDEAS/PLANIFICADAS/IDEA-027-automatizacion-escritorio-y-productividad.md)
- **ADRs relacionados:** [`ADR-027`](ADR-027-acciones-so-con-permiso-previo.md)
