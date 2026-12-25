# Norma Universal: Criptografia y Transicion Postcuantica (PQC) — GuarIdA

> Declaracion normativa de uso criptografico, **inventario** y **plan de migracion** postcuantica (PQC) de **GuarIdA**, alineada con [`docs/DECISIONES/ADR-003-aprovisionamiento-offline-gobernanza-postcuantica.md`](../docs/DECISIONES/ADR-003-aprovisionamiento-offline-gobernanza-postcuantica.md) y [`docs/DECISIONES/ADR-053-agilidad-criptografica-y-postcuantica-nist.md`](../docs/DECISIONES/ADR-053-agilidad-criptografica-y-postcuantica-nist.md).

## 1. Principios de agilidad criptografica

- Prohibido introducir algoritmos clasicos debiles (MD5, SHA-1, DES, RC4) para fines de seguridad, autenticacion o integridad criptografica nueva.
- Todo hash de integridad de descargas, modelos GGUF, snapshots y registros usa **SHA-256** o superior.
- Diseno modular que permite sustituir primitivas y firmas por algoritmos postcuanticos estandarizados por NIST (**ML-KEM**, **ML-DSA**, **SLH-DSA**) cuando las bibliotecas base lo soporten de forma estable.

## 2. Inventario criptografico actual

| Componente / Ruta | Algoritmo | Uso | Clasificacion | Plan |
| :--- | :--- | :--- | :--- | :--- |
| Descargas y verificacion GGUF (`downloader/`) | SHA-256 | Integridad de artefactos locales | Aceptable (transicion PQC) | Evaluar firmas hibridas / ML-DSA |
| Seguridad y boveda (`security/`) | Primitivas de `cryptography` | Proteccion de secretos y snapshots locales | En seguimiento | Mantener agilidad criptografica (`ADR-053`) |
| `src/guarida_manager/downloader/self_updater.py` (`_calcular_git_blob_sha1`) | SHA-1 | **Interoperabilidad de protocolo Git blob** para comparar archivos con la API de GitHub (`sha_blob_remoto`) | Excepcion tecnica no criptografica | No se usa para firmas ni contrasenas; migrar a SHA-256 cuando GitHub API lo use por defecto en repositorios objetivo |
| `tests/test_self_updater.py` | SHA-1 | Prueba unitaria del calculo de blob Git en `self_updater.py` | Excepcion de prueba | Retirar junto con la migracion de Git blob SHA-256 |

## 3. Plan de migracion postcuantica (PQC)

1. **Fase 1 (Completada / Documentada):** Inventario de primitivas, prohibicion de algoritmos debiles para seguridad nueva y definicion de arquitectura agil (`ADR-003`, `ADR-053`).
2. **Fase 2 (En curso):** Consolidar wrappers criptograficos internos para desacoplar la logica de negocio de primitivas especificas.
3. **Fase 3 (Planificada):** Adoptar intercambio de claves hibrido (`X25519` + `ML-KEM`) y firmas (`Ed25519` + `ML-DSA`) para paquetes de actualizacion y snapshots cifrados.
4. **Fase 4 (Seguimiento externo):** Adoptar Git object format SHA-256 en `self_updater.py` cuando la plataforma remota lo habilite de forma compatible.
