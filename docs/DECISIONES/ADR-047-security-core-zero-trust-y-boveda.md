# ADR-047: Unificacion de Security Core, Zero Trust y Boveda de Secretos (`IDEA-061`, `IDEA-070`, `IDEA-029`)

## 1. Identificacion del componente
- **Nombre:** Security Core Unificado, Broker Zero Trust y Boveda Local de Secretos
- **Identificador:** `ADR-047`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Consolida `security/`, `servicios/autoridad.py` y `crypto.py`)
- **Ubicacion en el proyecto:** `src/guarida_manager/security/`, `src/guarida_manager/servicios/autoridad.py`, `src/guarida_manager/downloader/crypto.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`GuarIdA` ya cuenta con RBAC (`authorization.py`), CSRF/loopback (`origin_policy.py`), `GestorCentralizadoAutoridad` (`ADR-032`) y `BovedaCriptograficaPostcuantica` (`crypto.py`), pero carece de identidades criptograficas efimeras por agente/MCP y de un broker unico *per-request* entre plano de inferencia y ejecucion.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Desplegar servicios externos pesados (`Keycloak`, `HashiCorp Vault`/`OpenBao`) dentro del nucleo portable.
- **Alternativa B (elegida):** Unificar en Python puro sobre `security/` + `autoridad.py`: (1) `Capability Security Broker` obligatorio con validacion de esquema y tokens efimeros por agente/MCP, (2) boveda local cifrada (`BovedaCriptograficaPostcuantica`) para credenciales BYOT/OAuth sin exposicion al LLM, y (3) soporte OIDC opcional solo en despliegues multiusuario externos.

## 4. Funcionamiento interno
Cada llamada agente -> herramienta/MCP pasa por el Broker: valida token efimero del emisor, verifica politica RBAC/ABAC y registra traza de auditoria antes de despachar al sandbox o `SIL`.

## 5. Algoritmos y logica de decision
Principio *Zero Trust* y minimo privilegio: ninguna entidad (modelo local, subagente o servidor MCP) tiene confianza implicita por estar en `localhost`.

## 6. Eleccion tecnologica
Python 3.12, `security/`, `GestorCentralizadoAutoridad` y `BovedaCriptograficaPostcuantica`.

## 7. Seguridad, rendimiento y mantenimiento
Tokens efimeros con TTL corto y revocacion inmediata; secretos nunca serializados en prompts ni logs.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de revocacion inmediata de token de agente y aislamiento en `tests/security/`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-047` consolidando `IDEA-061`, `IDEA-070` e `IDEA-029` | Evitar servicios externos pesados en modo portable | Broker Zero Trust unificado |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-061`](../IDEAS/IMPLEMENTADAS/IDEA-061-guarida-security-core-independiente.md), [`IDEA-070`](../IDEAS/IMPLEMENTADAS/IDEA-070-zero-trust-architecture-entre-agentes.md), [`IDEA-029`](../IDEAS/IMPLEMENTADAS/IDEA-029-seguridad-privacidad-e-identidad-digital.md)
- **ADRs relacionados:** [`ADR-032`](ADR-032-service-integration-layer-autoridad-y-bca-s.md)
