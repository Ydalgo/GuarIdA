# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Roles Especializados, Cifrado PQC-Ready y Sanitización RGPD/Búnker
- **Identificador:** MOD-ROLES-SEGURIDAD
- **Versión:** 1.1
- **Fecha de creación:** 2026-11-03
- **Última modificación:** 2026-12-02
- **Estado:** Implementado
- **Ubicación en el proyecto:** `app/guarida_manager/roles.py`, `app/guarida_manager/security/sanitizer.py`, `app/guarida_manager/downloader/crypto.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Separar responsabilidades entre agentes especializados (`chat`, `codigo`, `embedding`, `vision`, `razonamiento`), proteger datos locales frente a amenazas postcuánticas y evitar que secretos o datos personales (PII) entren al índice RAG o salgan en prompts.

**Objetivo principal:**

Proveer protocolo inter-modelo determinista (`MensajeInterModelo`), primitivas criptográficas PQC-ready (`SHAKE-256`, `SHA3-512`, `Encrypt-then-MAC` 256 bits) y sanitizador `<private>` + modo RGPD estricto con auditoría HMAC.

## 3. Análisis de alternativas y decisiones

- **Solución elegida:** Desacoplamiento multi-rol (`ADR-004`), KDF/cifrado PQC-ready (`ADR-003`) y `sanitizer.py` configurable entre modo `estandar` y modo `rgpd_estricto` (`ADR-012`).

## 4. Funcionamiento interno

1. `roles.py` estructura roles y mensajes JSON normalizados `MensajeInterModelo`.
2. `sanitizer.py` elimina bloques `<private>...</private>` y, en modo `rgpd_estricto`, aplica redacción irreversible determinista de PII (`[EMAIL_REDACTADO]`, `[ID_USUARIO_A]`) registrando evidencia HMAC-SHA256.
3. `crypto.py` deriva claves con SHAKE-256 / SHA3-512 y cifra secretos con MAC autenticado.

## 5. Algoritmos y lógica de decisión

- KDF SHAKE-256 / SHA3-512 con salt de 256 bits + Encrypt-then-MAC.
- Reglas de redacción de PII y etiquetas `<private>` con trazabilidad HMAC-SHA256.

## 6. Elección tecnológica

Biblioteca estándar `hashlib`, `hmac`, `secrets`, `re`, `dataclasses`.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Resistencia frente a Grover en cifrado simétrico (256 bits), cero persistencia de secretos en índices RAG y cumplimiento EU AI Act/RGPD.

## 8. Integración y pruebas

Integrado en Fase 7 web, `chat.py` (`/rgpd`) y `proyectos.py`. Cubierto por `tests/test_security.py` y `tests/test_proyectos.py`.

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-03 | Criptografía PQC-ready y multi-rol | ADR-003/004 | Base búnker soberano |
| 1.1 | 2026-11-16 | Sanitizer `<private>` y modo RGPD | ADR-012 | Protección PII/secretos |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-003`, `ADR-004`, `ADR-012`
