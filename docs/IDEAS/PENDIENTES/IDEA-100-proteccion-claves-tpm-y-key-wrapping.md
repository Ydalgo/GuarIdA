# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificacion de la idea

- **Titulo:** Proteccion de claves maestras mediante TPM 2.0 / DPAPI (`key-wrapping`) con respaldo portable
- **Identificador:** IDEA-100
- **Fecha de propuesta:** 2026-12-24
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Area del sistema afectada:** Seguridad / Boveda de secretos (`security/`, `downloader/crypto.py`)

## 2. Origen y motivacion

**¿De donde surge la idea?**

Revision de la arquitectura de seguridad de GuarIdA (`ADR-047`, `ADR-053`) al analizar como se protegen las claves maestras y los sobres cifrados de `BovedaCriptograficaPostcuantica` (`guarida_manager.downloader.crypto`) en un entorno con modos Búnker activo y Semi-Búnker controlado.

**¿Que necesidad o mejora aborda?**

Actualmente GuarIdA no integra TPM 2.0, Windows DPAPI ni `keyring` del sistema operativo: `BovedaCriptograficaPostcuantica` depende de *passphrase* para cifrar sobres y snapshots (`recovery_integrity.py`), y las claves HMAC/tokens efimeros viven en memoria. Anadir *key-wrapping* respaldado por hardware (TPM) o por el almacen seguro del SO eleva la proteccion frente a robo de archivos locales sin obligar a teclear la *passphrase* en cada arranque.

## 3. Descripcion de la propuesta

Incorporar un proveedor opcional de *key-wrapping* en `src/guarida_manager/security/` con seleccion automatica y *fallback* limpio:

1. **Capa de abstraccion `ProveedorClaveMaestra`:**
   - Envolver/desenvolver la clave maestra de `BovedaCriptograficaPostcuantica` sin cambiar el formato de los sobres cifrados existentes.
2. **Backends soportados (opcionales, en orden de preferencia):**
   - **Windows:** TPM 2.0 / Windows Hello / CNG o **DPAPI** (`CryptProtectData` vinculado al usuario/equipo).
   - **Linux:** `/dev/tpmrm0` (TPM 2.0) o *Secret Service* (`libsecret`).
   - **Fallback universal:** *passphrase* manual (comportamiento actual de `BovedaCriptograficaPostcuantica`).
3. **Portabilidad y recuperacion obligatoria:**
   - Generar una **clave de recuperacion exportable** (no ligada al hardware) para evitar perdida de datos al cambiar de equipo, reinstalar el SO o ejecutar GuarIdA en modo portable (USB).

## 4. Beneficios esperados

- **Mayor seguridad local:** la clave maestra no reside en texto plano en disco ni en variables de entorno, dificultando la extraccion tras robo de ficheros o copias de `datos/`.
- **Mejor experiencia de usuario:** desbloqueo transparente de la boveda local en equipos con TPM/DPAPI activo.
- **Compatibilidad retroactiva:** cero regresiones en equipos sin TPM (VMs, hardware antiguo o Linux sin permisos de dispositivo).

## 5. Riesgos, coste y dependencias

- **Riesgo de bloqueo de datos (lock-out):** si la clave quedase atada solo al TPM, un cambio de placa base o migracion portable impediria descifrar la boveda. Mitigacion obligatoria: clave de recuperacion exportable y opcion de *passphrase*.
- **Dependencias especificas de SO:** evitar dependencias pesadas obligatorias; preferir `ctypes` sobre APIs nativas en Windows (DPAPI) y wrappers opcionales solo cuando el usuario active el modulo.
- **Complejidad tecnica:** Media.

## 6. Alternativas o enfoques posibles

1. **Mantener solo *passphrase*:** coste nulo, maxima portabilidad, peor UX y mayor riesgo si el usuario usa contrasenas debiles o las deja en `.env`.
2. **DPAPI / llavero del SO sin TPM directo:** mas simple y compatible que `tpm2-pytss`, protege frente a lectura por otros usuarios u otros equipos.
3. **Hibrido TPM 2.0 / DPAPI + clave de recuperacion exportable (recomendado):** equilibrio optimo entre proteccion por hardware, portabilidad y facilidad de uso.

## 7. Criterio de activacion o cierre

- **Condiciones para pasar a planificacion / implementacion:** priorizar tras consolidar el perfil `bunker` vs `semi_bunker`, el prefiltro determinista de inyeccion de prompts y la estabilizacion de refresco/conteos en la interfaz web.
- **Referencias vinculadas:** [`ADR-047`](../../DECISIONES/ADR-047-security-core-zero-trust-y-boveda.md), [`ADR-053`](../../DECISIONES/ADR-053-agilidad-criptografica-y-postcuantica-nist.md), [`recovery_integrity.py`](../../../src/guarida_manager/security/recovery_integrity.py).
