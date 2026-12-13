# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Catálogo dinámico en SQLite con filtrado programático, auditoría ENS/IA, detección de capacidades y descatalogación de modelos
- **Identificador:** IDEA-076
- **Fecha de propuesta:** 2026-12-06
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Catálogo y Cumplimiento (`downloader/models.py`, `downloader/compliance.py`), Persistencia (`cache.py` / `config.db`), Hardware (`hardware.py`), Web UI Fase 2 (`web/static/`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta del usuario al escalar GuarIdA hacia múltiples fuentes (`Hugging Face`, `Ollama`, `ModelScope`, `Kaggle`, `Civitai`) y dominios (`IDEA-075`): el volumen de modelos disponibles crecerá hasta cientos o miles, haciendo inviable una lista estática en código o una selección manual sin filtros.

**¿Qué necesidad o mejora aborda?**

Se necesita persistir y clasificar los modelos en base de datos mediante funciones programáticas deterministas (sin gastar inferencia LLM) para saber al instante qué modelos caben en el equipo, qué herramientas soportan, si cumplen normativa (ENS / EU AI Act) y poder descatalogar o archivar los obsoletos.

## 3. Descripción de la propuesta

Sustituir/ampliar el catálogo estático actual con una tabla indexada en `config.db` (`modelos_catalogo`) alimentada y filtrada por programación:

1. **Clasificación y enriquecimiento programático (al sincronizar APIs o inspeccionar GGUF):**
   - **Viabilidad en este equipo:** cruce automático contra `hardware.py` (RAM, VRAM real, backend Vulkan/CUDA/ROCm/CPU) -> `viable_gpu`, `viable_hibrido`, `viable_cpu`, `no_viable`.
   - **Cumplimiento normativo (`downloader/compliance.py`):** evaluación determinista de licencia, transparencia de entrenamiento (`training_summary_url`), **EU AI Act** y criterios de **ENS** (Esquema Nacional de Seguridad: procedencia, SHA-256, ejecución 100 % local).
   - **Capacidades técnicas detectadas:** `soporta_tools` (plantilla Jinja/chat de *tool calling* en GGUF o metadatos del repo), `soporta_vision` (`mmproj`), `soporta_reasoning`, `ctx_max` e idiomas.
2. **Motor de filtrado y selector avanzado en Fase 2:**
   - Filtros combinables en tiempo real: dominio (`coder`, `medical`, `legal`, `math`, `finance`, `secops`, `chat`), *"Solo viables en mi PC"*, *"Soporta tools"*, *"Cumple ENS / EU AI Act"*, cuantización mínima y ordenación por rendimiento estimado.
3. **Ciclo de vida y descatalogación:**
   - Estados del catálogo: `activo`, `recomendado`, `oculto`, `descatalogado`, `no_viable`.
   - Reglas automáticas y manuales para marcar como `descatalogado` modelos sustituidos por versiones superiores o incompatibles, ocultándolos por defecto en Fase 2 y permitiendo limpiar archivos huérfanos en `datos/modelos/`.

## 4. Beneficios esperados

- **Escalabilidad sin fricción:** el usuario encuentra en segundos el mejor modelo compatible entre miles de opciones.
- **Trazabilidad normativa real:** facilita auditorías en entornos profesionales y administración pública (ENS / EU AI Act) desde el propio selector.
- **Cero coste de inferencia:** toda la clasificación, filtrado y descatalogación se ejecuta mediante lógica determinista en Python/SQLite.

## 5. Riesgos, coste y dependencias

- **Metadatos incompletos en repositorios externos:** algunos repositorios HF/ModelScope no declaran bien *tool calling* o `ctx_max`; se debe inferir inspeccionando la plantilla de chat (`tokenizer_config.json` / cabecera GGUF) y marcar como `desconocido` si no consta.
- **Desincronización tras ampliar RAM/GPU:** recalcular el estado `viable_*` automáticamente al arranque cuando cambie `hardware_snapshot` en `config.db`.

## 6. Alternativas o enfoques posibles

1. **Mantener diccionario estático en `models.py`:** inviable cuando crecen dominios y fuentes externas.
2. **Base de datos SQLite indexada + clasificadores deterministas en Python (Enfoque elegido):** rápido, offline-first tras sincronizar y reutilizable por el enrutador (`IDEA-045`) y el asistente rápido (`IDEA-077`).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:**
  1. Diseñar la tabla `modelos_catalogo` en `cache.py` con migración segura desde `CatalogoModelos.MODELOS`.
  2. Exponer `GET /api/modelos/filtrar` y `POST /api/modelos/descatalogar` en `web/server.py` y los filtros en Fase 2 (`index.html` / `app.js`).
  3. Cubrir con tests unitarios de filtrado, viabilidad hardware, ENS/AI Act y descatalogación.
- **Referencias vinculadas:**
  - Módulos relacionados: `src/guarida_manager/downloader/models.py`, `src/guarida_manager/downloader/compliance.py`, `src/guarida_manager/hardware.py`, `src/guarida_manager/cache.py`.
  - Ideas relacionadas: [`IDEA-045`](..\IMPLEMENTADAS\IDEA-045-seleccion-dinamica-modelos-dificultad-y-coste.md), [`IDEA-075`](IDEA-075-catalogo-modelos-gguf-especializados-por-dominio.md), [`IDEA-077`](../IMPLEMENTADAS/IDEA-077-asistente-rapido-lenguaje-natural-configuracion-fases.md).
