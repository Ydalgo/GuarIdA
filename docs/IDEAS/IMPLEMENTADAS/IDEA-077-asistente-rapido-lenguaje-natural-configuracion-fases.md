# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Asistente conversacional hiperrápido en CPU (`0.5B-1.5B`) para configurar las 10 fases de GuarIdA en lenguaje natural
- **Identificador:** IDEA-077
- **Fecha de propuesta:** 2026-12-06
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Coordinador CPU (`coordinador_cpu.py`), Web UI 10 Fases (`web/server.py`, `web/static/`), Catálogo (`IDEA-076`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Propuesta recurrente del usuario para hacer accesible la configuración completa de GuarIdA (Fases 1 a 10) a cualquier persona sin conocimientos técnicos de cuantizaciones, `n_gpu_layers`, `n_ctx`, RAG o privacidad.

**¿Qué necesidad o mejora aborda?**

Incluso con una interfaz guiada de 10 fases, elegir parámetros o entender por qué un modelo no cabe en VRAM genera dudas. Integrar un modelo pequeño hiperrápido residente en CPU permite preguntar en lenguaje natural, resolver dudas sobre la marcha y aplicar configuraciones guiadas sin esperar a cargar un modelo pesado de 7B–32B.

## 3. Descripción de la propuesta

Reutilizar y extender `CoordinadorCPU` (`coordinador_cpu.py`, `0.5B–1.5B` en `Q8_0`/`Q4_K_M` sobre CPU) como **Asistente Copiloto de las 10 Fases** disponible en un panel lateral persistente de la Web UI y CLI:

1. **Resolución de dudas en tiempo real:** responde preguntas sobre hardware detectado (`hardware.py`), qué hace cada fase, qué significa cada parámetro de calibración (`n_ctx`, `n_batch`, `tok/s`) o qué licencia/requisitos tiene un modelo, apoyado en fichas reales del proyecto y estado de `config.db`.
2. **Traducción de intención natural a filtros y acciones de GuarIdA:**
   - Ejemplo: *"Busco un modelo médico en español que quepa en mis 8 GB de VRAM y soporte herramientas"* -> traduce a consulta determinista sobre `IDEA-076` (`GET /api/modelos/filtrar`) y muestra los candidatos exactos.
   - Ejemplo: *"Configura el modo más seguro y sincroniza OpenCode"* -> prepara el plan de acciones (Fase 7 `rgpd_estricto` + `opencode_integrator.py`).
3. **Confirmación explícita ante cambios:** el modelo pequeño **propone** filtros, selecciones o ajustes de fase, pero cualquier modificación persistente en `config.db` o descarga requiere un clic de confirmación del usuario (en línea con `IDEA-061`).

## 4. Beneficios esperados

- **Curva de aprendizaje mínima para principiantes:** cualquier usuario puede configurar GuarIdA conversando en español en segundos.
- **Respuesta casi instantánea sin gastar VRAM:** al correr en CPU con un modelo `0.5B–1.5B`, no interfiere ni compite con la GPU destinada al modelo principal de trabajo (Fase 9).
- **Sinergia directa con `IDEA-076`:** convierte las consultas humanas en filtros SQLite exactos sin alucinar modelos ni especificaciones hardware.

## 5. Riesgos, coste y dependencias

- **Alucinaciones de modelos pequeños (`0.5B–1.5B`):** estos modelos no deben inventar datos de hardware ni inventar nombres de modelos; todas las cifras deben venir inyectadas desde `hardware.py`, `config.db` y `IDEA-076` (solo redactan y traducen intención a parámetros estructurados).
- **Consumo base en RAM (~0.5–1.5 GB):** mantener opción de activación/desactivación rápida o descarga automática tras finalizar la configuración inicial.

## 6. Alternativas o enfoques posibles

1. **FAQ estática o tooltips solamente:** insuficiente cuando el usuario quiere combinar criterios propios (*"mi PC + médico + tools + ENS"*).
2. **Modelo hiperrápido `0.5B–1.5B` en CPU conectado a funciones deterministas de GuarIdA (Enfoque elegido):** combina lenguaje natural con exactitud determinista de `hardware.py` y `config.db`.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:**
  1. Exponer endpoint `POST /api/asistente_fases` sobre `CoordinadorCPU` con *structured output* / esquema fijo de intenciones (explicar fase, filtrar modelos, recomendar ajuste).
  2. Añadir widget lateral colapsable en la Web UI (`index.html` / `app.js`) con botones de confirmación para aplicar acciones sugeridas.
  3. Validar con tests que el asistente no inventa modelos fuera de `config.db` ni ejecuta cambios sin confirmación.
- **Referencias vinculadas:**
  - Módulos relacionados: `src/guarida_manager/coordinador_cpu.py`, `src/guarida_manager/web/server.py`, `src/guarida_manager/hardware.py`.
  - Ideas relacionadas: [`IDEA-001`](IDEA-001-coordinador-cpu-y-backend-llm-asm.md), [`IDEA-061`](..\PLANIFICADAS\IDEA-061-guarida-security-core-independiente.md), [`IDEA-076`](..\PLANIFICADAS\IDEA-076-catalogo-dinamico-filtros-ens-y-descatalogacion-modelos.md).
