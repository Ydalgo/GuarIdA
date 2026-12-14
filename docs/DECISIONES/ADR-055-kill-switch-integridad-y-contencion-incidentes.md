# ADR-055: Kill-Switch Local, Integridad del Nucleo y Contencion de Incidentes (`IDEA-062`, `IDEA-067`)

## 1. Identificacion del componente
- **Nombre:** Kill-Switch de Emergencia, Verificacion de Integridad del Nucleo y Contencion de Agentes
- **Identificador:** `ADR-055`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Acota `IDEA-062` e `IDEA-067` al entorno portable)
- **Ubicacion en el proyecto:** `src/guarida_manager/execution/process_manager.py`, `src/guarida_manager/worker/queue_store.py`, `src/guarida_manager/web/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
GuarIdA debe poder detener de forma determinista y en milisegundos procesos de inferencia, worktrees o colas del Worker ante comportamiento anomalo, sin exigir instalar agentes de monitorizacion pesados en el sistema operativo anfitrion.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Exigir instalacion de `Wazuh`, `Falco`, `Velociraptor` o `CrowdSec` para la proteccion basica (fuera de alcance del nucleo portable).
- **Alternativa B (elegida):** Implementar en Python puro: (1) **Kill-switch externo** (endpoint + CLI) que detiene `llama-server`, cancela tareas `running`/`queued` del Worker, cierra el modo búnker (red) y congela worktrees; (2) verificacion opcional SHA-256 de archivos criticos de `src/guarida_manager/security/` al arranque; y (3) preservacion automatica de logs/trazas forenses ante incidente.

## 4. Funcionamiento interno
Al dispararse el *kill-switch* o un playbook de contencion: detiene subprocesos via `process_manager.py`, revoca tokens efimeros (`ADR-047`), fuerza `modo_bunker_cerrado=True` y guarda paquete forense en `datos/logs/`.

## 5. Algoritmos y logica de decision
Contencion determinista independiente del LLM (`O(1)` en parada de procesos y cierre de red).

## 6. Eleccion tecnologica
Python 3.12, `ProcessManager`, `WorkerQueueStore` y `TRAZADOR_AGENTES`.

## 7. Seguridad, rendimiento y mantenimiento
Ejecucion sin privilegios de administrador/root; complementa (sin sustituir) al antivirus/firewall del SO.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de *kill-switch* deteniendo cola Worker, cerrando búnker y conservando trazas.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-055` consolidando `IDEA-062` e `IDEA-067` sin agentes pesados de SO | Mantener portabilidad sin admin/root | Contencion instantanea |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-062`](../IDEAS/IMPLEMENTADAS/IDEA-062-host-protection-y-autoproteccion-equipo.md), [`IDEA-067`](../IDEAS/IMPLEMENTADAS/IDEA-067-autonomous-incident-response-contencion.md), [`IDEA-066`](../IDEAS/DESCARTADAS/IDEA-066-threat-intelligence-y-vigilancia-amenazas.md)
