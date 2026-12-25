# Norma Universal: Seguridad — GuarIdA

> Politica normativa de seguridad de **GuarIdA**, coherente con [`docs/DECISIONES/ADR-047-security-core-zero-trust-y-boveda.md`](../docs/DECISIONES/ADR-047-security-core-zero-trust-y-boveda.md) a `ADR-055` y `ADR-070`.

## 1. Principios de seguridad

- **Zero-trust local y minimo privilegio:** las operaciones sensibles del sistema operativo requieren autorizacion explicita (`ADR-027`, `ADR-066`).
- **Cero secretos reales en el repositorio:** nunca commitear tokens PAT, claves API, bases de datos (`datos/*.db`), logs ni binarios.
- **Seguridad en cadena de suministro:** workflows de GitHub Actions pineados por SHA con permisos explicitos `contents: read` por defecto (solo `publish-release` eleva a `contents: write` para publicar releases).
- **SBOM:** se genera CycloneDX en CI (`pip-audit`) y se mantiene [`sbom.spdx.json`](../sbom.spdx.json) en la raiz para trazabilidad SPDX.

## 2. Datos sinteticos de prueba y red-team

Algunos archivos de evaluacion y pruebas (`security_eval.py`, `demo_rag.py`, `herramientas/dataset_examen_500.py`, `herramientas/bench_decisor_multilingue.py` y `tests/`) contienen cadenas **deliberadamente ficticias** (canarios de fuga de secretos y casos de *prompt injection*) para verificar las defensas de GuarIdA. No corresponden a credenciales reales ni a endpoints de produccion.

## 3. Controles y respuesta a incidentes

- Validacion de URLs HTTPS permitidas (`validar_url_https_permitida`) y allowlist de hosts en descargas y actualizaciones.
- Verificacion de integridad de modelos y artefactos (`ADR-048`).
- Contencion y *kill-switch* de integridad (`ADR-055`).
