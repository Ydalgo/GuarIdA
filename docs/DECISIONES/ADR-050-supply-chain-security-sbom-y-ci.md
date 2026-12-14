# ADR-050: Supply Chain Security, SBOM y Auditoria de Dependencias (`IDEA-069`)

## 1. Identificacion del componente
- **Nombre:** Generacion de SBOM, Auditoria `pip-audit` en CI y Politica de Origen Confiable
- **Identificador:** `ADR-050`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `downloader/packages.py`, `manifest.py` y `MSDA-2`)
- **Ubicacion en el proyecto:** `.github/workflows/ci.yml`, `.github/workflows/release.yml`, `herramientas/`, `src/guarida_manager/msda/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
`GuarIdA` ya fija versiones en `PAQUETES_PINNED` y verifica SHA-256 en `MANIFIESTO_HERRAMIENTAS` y `CHECKSUMS_CONOCIDOS`, pero aun no genera un **SBOM** (CycloneDX/SPDX) en releases ni ejecuta auditoria automatizada de CVEs en CI.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Gestion manual de vulnerabilidades sin artefacto SBOM.
- **Alternativa B (elegida):** Generar SBOM en `release.yml` (CycloneDX JSON), ejecutar `pip-audit` en `ci.yml` y exigir politica de origen confiable + SHA-256 para cualquier Skill/MCP externo en `MSDA`.

## 4. Funcionamiento interno
En cada build de release se exporta `guarida-sbom.cdx.json` con dependencias Python pineadas y manifiestos de binarios externos con sus SHA-256.

## 5. Algoritmos y logica de decision
Politica `fail-closed` ante CVEs criticos conocidos en dependencias de runtime o binarios sin hash verificado.

## 6. Eleccion tecnologica
`pip-audit` / CycloneDX en GitHub Actions + manifiestos `MSDA`.

## 7. Seguridad, rendimiento y mantenimiento
Trazabilidad completa de la cadena de suministro sin anadir peso al runtime portable del usuario.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** paso `pip-audit` y generacion SBOM en `.github/workflows/`.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-050` formalizando `IDEA-069` | Trazabilidad SBOM y CVEs en CI | Cadena de suministro verificable |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-069`](../IDEAS/IMPLEMENTADAS/IDEA-069-supply-chain-security-skills-y-dependencias.md)
