# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Instalador y configurador autonomo en entornos aislados con verificacion criptografica
- **Identificador:** IDEA-054
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Capability Factory / Aprovisionamiento (downloader/)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Subsistema de adquisicion de `IDEA-051`.

**¿Qué necesidad o mejora aborda?**

Permite descargar, instalar y configurar librerias o servidores MCP en entornos aislados sin contaminar el sistema operativo principal ni el `runtime/python/` base.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Creacion de entornos virtuales aislados (venv/uv) o contenedores desechables por capacidad.
- Verificacion de hashes SHA-256 / firmas y registro exacto de artefactos en `binarios/` o `datos/`.

**Tecnologías y referentes asociados:** ``uv` / `venv`, Docker/Microsandbox, verificacion SHA-256 (`downloader/crypto.py`)`.

## 4. Beneficios esperados

- Cero contaminacion del entorno base de GuarIdA y reproducibilidad total.

## 5. Riesgos, coste y dependencias

- Riesgo de ataques de cadena de suministro (supply chain); mitigar con sandbox sin red tras descarga y escaneo (`Trivy`/`Syft`).

## 6. Alternativas o enfoques posibles

- 1) `pip install` directo al runtime global. 2) Entornos aislados por capacidad con SHA-256 (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Integrar con `downloader/crypto.py` y `IDEA-056` (validador) antes de promocionar al catalogo.
- **Referencias vinculadas:** `src/guarida_manager/downloader/crypto.py`, `IDEA-051`, `IDEA-056`
