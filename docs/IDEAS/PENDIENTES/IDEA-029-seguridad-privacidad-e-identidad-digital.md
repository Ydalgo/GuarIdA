# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Seguridad avanzada, boveda de secretos, identidad OIDC, SBOM y control de acceso entre agentes
- **Identificador:** IDEA-029
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Seguridad / Bunker (security/, Nivel 4)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Complemento estrategico de `IDEA-015` y del Bunker actual (`security/sanitizer.py`).

**¿Qué necesidad o mejora aborda?**

Eleva la seguridad de GuarIdA de sanitizacion de texto a gestion completa de secretos, certificados, identidades entre agentes y cadena de suministro SBOM.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Gestor de secretos, cifrado de archivos/comunicaciones y gestion de certificados.
- Autenticacion OAuth2/OIDC, control de acceso entre agentes y credenciales aisladas.
- Analisis de privacidad, deteccion de filtraciones, SBOM y verificacion de firmas digitales.

**Tecnologías y referentes Open Source asociados:** `Vault, SOPS, age, Keycloak, OpenBao, Sigstore, Syft, Grype`.

## 4. Beneficios esperados

- Cero exposicion de credenciales reales a prompts de LLMs y trazabilidad criptografica completa.

## 5. Riesgos, coste y dependencias

- Complejidad operativa en despliegue de Vault/Keycloak; iniciar con `age`/`SOPS` y `Syft`/`Grype` locales.

## 6. Alternativas o enfoques posibles

- 1) Solo variables de entorno/sanitizador actual. 2) Boveda local `age`/`SOPS` + RBAC entre agentes (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Integrar con `IDEA-043` (permisos) y `security/sanitizer.py`.
- **Referencias vinculadas:** `src/guarida_manager/security/sanitizer.py`, `IDEA-015`, `IDEA-043`
