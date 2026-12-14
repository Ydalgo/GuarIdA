# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Post-Quantum Readiness: Agilidad criptografica y migracion a estandares NIST (FIPS 203/204/205)
- **Identificador:** IDEA-064
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Seguridad / Criptografia (downloader/crypto.py, web/tunnel.py, ADR-003)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Fase 5 del pilar de seguridad (riesgo Shor/Grover y ataques Harvest Now, Decrypt Later).

**¿Qué necesidad o mejora aborda?**

Preparar GuarIdA frente al debilitamiento futuro de RSA/ECDSA/ECDH mediante agilidad criptografica y adopcion progresiva de estandares NIST PQC.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Inventario de algoritmos criptograficos en uso y deteccion de primitivas vulnerables a Shor (RSA, ECDSA, ECDH).
- Agilidad criptografica para intercambiar bibliotecas sin reconstruir la plataforma.
- Soporte progresivo para ML-KEM (FIPS 203), ML-DSA (FIPS 204), SLH-DSA (FIPS 205), TLS hibrido y mantenimiento de AES-256.

**Tecnologías y referentes asociados:** `NIST PQC (FIPS 203/204/205), `liboqs` / bibliotecas mantenidas, AES-256, `ADR-003``.

## 4. Beneficios esperados

- Protege secretos, firmas de componentes y datos de larga confidencialidad frente a computacion cuantica.

## 5. Riesgos, coste y dependencias

- Prohibido implementar criptografia propia; depender unicamente de bibliotecas auditadas cuando esten maduras en Python/SO.

## 6. Alternativas o enfoques posibles

- 1) Ignorar PQC hasta que sea obligatorio. 2) Disenar agilidad criptografica e inventario desde ahora (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Auditar primitivas actuales sobre `ADR-003` y definir capa abstracta de firma/cifrado.
- **Referencias vinculadas:** `ADR-003`, `src/guarida_manager/downloader/crypto.py`, `src/guarida_manager/web/tunnel.py`
