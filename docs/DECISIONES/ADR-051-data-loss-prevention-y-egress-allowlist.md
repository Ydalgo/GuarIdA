# ADR-051: Data Loss Prevention (DLP) y Egress Allowlist en Salidas de Red (`IDEA-071`)

## 1. Identificacion del componente
- **Nombre:** Inspector DLP de Salida y Lista Blanca de Egress
- **Identificador:** `ADR-051`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `security/sanitizer.py`)
- **Ubicacion en el proyecto:** `src/guarida_manager/security/sanitizer.py`, `src/guarida_manager/busqueda_web.py`, `src/guarida_manager/servicios/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Si un agente opera con Modo Búnker abierto y acceso a herramientas web/HTTP/MCP remotas, una inyeccion indirecta podria intentar exfiltrar secretos o PII codificados en URLs o cuerpos `POST`.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Confiar unicamente en el estado binario Búnker abierto/cerrado.
- **Alternativa B (elegida):** Reutilizar `SanitizadorPrivacidad` (`security/sanitizer.py`) como filtro **DLP** obligatorio en toda peticion saliente cuando el Búnker este abierto, junto con *egress allowlist* de dominios permitidos y deteccion de tokens/alta entropia.

## 4. Funcionamiento interno
Antes de cualquier peticion HTTP saliente desde herramientas de agente, el inspector DLP analiza URL, query params y cuerpo; si detecta PATs, claves privadas, PII o dominio no autorizado, bloquea la peticion y registra alerta.

## 5. Algoritmos y logica de decision
Combinacion de regex deterministas (`_RE_SECRETOS_DIFF`, patrones PII de `sanitizer.py`) + verificacion de dominio en lista blanca.

## 6. Eleccion tecnologica
Python 3.12 (`SanitizadorPrivacidad`, `re`, `urllib.parse`).

## 7. Seguridad, rendimiento y mantenimiento
Ejecucion en < 1 ms por peticion; en Modo Búnker cerrado el bloqueo de red sigue siendo absoluto.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de bloqueo de exfiltracion de token/PII en query string y dominio no autorizado.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-051` formalizando `IDEA-071` sobre `sanitizer.py` | Prevenir exfiltracion en modo Búnker abierto | DLP activo en salidas |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-071`](../IDEAS/IMPLEMENTADAS/IDEA-071-data-loss-prevention-y-control-exfiltracion.md)
- **Modulos:** [`roles_y_seguridad_bunker.md`](../MODULOS/roles_y_seguridad_bunker.md)
