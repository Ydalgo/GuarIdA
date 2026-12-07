# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Supply Chain Security: Verificacion de origen, SBOM y firmas para Skills, MCP y dependencias
- **Identificador:** IDEA-069
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Seguridad / Aprovisionamiento (downloader/, Capability Factory)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Fase 2 del pilar de seguridad (prerequisito para `IDEA-054`).

**¿Qué necesidad o mejora aborda?**

Las dependencias Python/Node y servidores MCP de terceros son uno de los vectores de ataque mas frecuentes en sistemas autoampliables.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Generacion y verificacion de SBOM (CycloneDX/SPDX), escaneo de vulnerabilidades y comprobacion de firmas/hashes.
- Politica de origen confiable para Skills, paquetes y binarios externos.

**Tecnologías y referentes asociados:** `Syft, Grype, Sigstore/Cosign, `pip-audit`, `Trivy`, `downloader/crypto.py``.

## 4. Beneficios esperados

- Protege la cadena de suministro tanto del nucleo de GuarIdA como de la Capability Factory.

## 5. Riesgos, coste y dependencias

- Bloqueo de herramientas utiles sin firma oficial; permitir excepcion explicita en sandbox aislado.

## 6. Alternativas o enfoques posibles

- 1) Instalar sin auditar dependencias. 2) SBOM + escaneo + firma/hash obligatorio (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Integrar en `downloader/` y en el flujo de `IDEA-054` / `IDEA-056`.
- **Referencias vinculadas:** `src/guarida_manager/downloader/crypto.py`, `IDEA-029`, `IDEA-054`
