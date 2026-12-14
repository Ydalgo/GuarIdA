# ADR-053: Agilidad Criptografica y Preparacion Postcuantica NIST (`IDEA-064`)

## 1. Identificacion del componente
- **Nombre:** Inventario Criptografico y Capa de Agilidad PQC (`ML-KEM` / `ML-DSA`)
- **Identificador:** `ADR-053`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Propuesto (Extiende `ADR-003` y `downloader/crypto.py`)
- **Ubicacion en el proyecto:** `src/guarida_manager/downloader/crypto.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Aunque `BovedaCriptograficaPostcuantica` (`ADR-003`) ya prepara sobres cifrados, se requiere agilidad criptografica explicita para auditar primitivas en uso y migrar progresivamente a estandares NIST (FIPS 203 `ML-KEM`, FIPS 204 `ML-DSA`, FIPS 205 `SLH-DSA`).

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Acoplar el codigo directamente a una unica primitiva clasica sin versionado de esquema.
- **Alternativa B (elegida):** Versionar cada `SobreCriptografico` con `algoritmo_id` y `kdf_id` negociables, manteniendo AES-256-GCM / SHA-256 y anadiendo adaptadores opcionales para ML-KEM / ML-DSA conforme esten disponibles en el runtime Python/OpenSSL.

## 4. Funcionamiento interno
El modulo `crypto.py` expone un inventario de algoritmos activos y valida que las firmas/sobres antiguos puedan descifrarse y re-cifrarse al nuevo perfil sin perdida de datos.

## 5. Algoritmos y logica de decision
Mantenimiento de `AES-256` (resistente a Grover) y sustitucion progresiva de primitivas vulnerables a Shor (`RSA`/`ECDH`).

## 6. Eleccion tecnologica
Python 3.12 (`downloader/crypto.py`, `cryptography` / proveedores PQC compatibles).

## 7. Seguridad, rendimiento y mantenimiento
Retrocompatibilidad con sobres v1 mediante campo `version_sobre`.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** tests de rotacion/re-cifrado de sobres entre perfiles criptograficos.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-053` formalizando `IDEA-064` sobre `crypto.py` | Agilidad criptografica NIST PQC | Evolucion segura sin roturas |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-064`](../IDEAS/IMPLEMENTADAS/IDEA-064-preparacion-criptografica-postcuantica.md)
- **ADRs relacionados:** [`ADR-003`](ADR-003-aprovisionamiento-offline-gobernanza-postcuantica.md)
