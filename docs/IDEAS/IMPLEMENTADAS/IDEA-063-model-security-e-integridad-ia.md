# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Model Security & Integrity: Proteccion de GGUF, memoria, RAG y servidores de inferencia
- **Identificador:** IDEA-063
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Muy Alta
- **Área del sistema afectada:** Seguridad / Modelos e Inferencia (downloader/, engine/, proyectos.py)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Fase 2 del pilar de seguridad (proteccion especifica de modelos locales).

**¿Qué necesidad o mejora aborda?**

Un GGUF descargado o un documento indexado pueden estar manipulados; ademas, un servidor `llama-server`/Ollama expuesto en red es un vector critico.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Verificacion estricta de modelos GGUF (SHA-256, procedencia, publicador, firma, licencia y compatibilidad).
- Proteccion contra memory poisoning y RAG poisoning: trazabilidad de procedencia por dato (verificado vs. externo no confiable).
- Hardening por defecto de servidores de inferencia (escucha exclusiva en localhost, autenticacion, rate-limiting y aislamiento).

**Tecnologías y referentes asociados:** ``downloader/crypto.py`, `validar_integridad_gguf_estricta`, `engine/server.py`, `proyectos.py``.

## 4. Beneficios esperados

- Previene ejecucion de pesos manipulados, persistencia de inyecciones en memoria y exposicion accidental en red.

## 5. Riesgos, coste y dependencias

- Friccion si el usuario carga modelos locales sin hash conocido; permitir modo laboratorio advertido.

## 6. Alternativas o enfoques posibles

- 1) Validar solo cabecera GGUF. 2) Procedencia + hash/firma + memoria etiquetada por origen + localhost estricto (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Integrar en Fase 2 sobre `validar_integridad_gguf_estricta` y `proyectos.py`.
- **Referencias vinculadas:** `src/guarida_manager/downloader/crypto.py`, `src/guarida_manager/engine/server.py`, `IDEA-019`
