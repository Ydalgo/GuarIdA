# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Expansión de `CatalogoModelos` con modelos GGUF especializados por dominio (Medicina, Derecho, Matemáticas, Finanzas y SecOps)
- **Identificador:** IDEA-075
- **Fecha de propuesta:** 2026-12-06
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Catálogo de Modelos (`downloader/models.py`), Roles (`roles.py`), Fase 2 (Selección de Modelos), Fase 4/5 (Calibración y Comparativa)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Observación directa del usuario al revisar el catálogo actual de GuarIdA (`src/guarida_manager/downloader/models.py`): `CatalogoModelos` solo contempla 6 categorías (`chat`, `coder`, `embedding`, `reasoning`, `uncensored`, `vision`) y no ofrece ningún modelo especializado en **medicina**, **derecho**, **matemáticas**, **finanzas** u otros dominios verticales.

**¿Qué necesidad o mejora aborda?**

A medida que GuarIdA incorpora perfiles especializados (`IDEA-014`..`018` e `IDEA-074`), usar únicamente modelos generalistas o de código reduce la precisión terminológica y clínica/jurídica/matemática. Además, el enrutamiento inteligente (`IDEA-045`) necesita tener modelos especialistas catalogados y auditados para poder seleccionarlos.

## 3. Descripción de la propuesta

Ampliar `DefinicionModeloCatalogo` (`downloader/models.py`), `RolAgente` (`roles.py`) y la interfaz de Fase 2 para soportar nuevas categorías de dominio con modelos Open Source GGUF auditados:

| Nueva Categoría | Referentes Open Source GGUF | Cuantización Recomendada | Uso Principal en GuarIdA |
| :--- | :--- | :--- | :--- |
| **`medical`** (Salud / Clínica) | `MedGemma 2` (4B multimodal / 26B-A4B MoE), `BioMistral`, `OpenBioLLM` | `Q5_K_M` / `Q8_0` | Apoyo clínico, lectura multimodal médica y terminología sanitaria (`IDEA-074`) |
| **`legal`** (Derecho / Normativa) | `SaulLM` (p. ej. `SaulLM-7B` y derivados GGUF) | `Q5_K_M` / `Q4_K_M` | Análisis de contratos, cláusulas y razonamiento normativo (`IDEA-018`, `IDEA-036`) |
| **`math`** (Matemáticas / Ciencia) | `Qwen2.5-Math` (1.5B / 7B / 72B) y variantes de razonamiento matemático | `Q8_0` / `Q5_K_M` | Demostraciones, cálculo simbólico y problemas cuantitativos (`IDEA-028`) |
| **`finance`** (Finanzas / Contabilidad) | `FinGPT` / fine-tunes financieros sobre Qwen/Llama | `Q5_K_M` / `Q4_K_M` | Análisis de informes, sentimiento financiero y datos tabulares (`IDEA-016`, `IDEA-032`) |
| **`secops`** (Ciberseguridad / Reversing) | Variantes recomendadas de `Qwen2.5-Coder` + `DeepSeek-R1` destilados | `Q5_K_M` / `Q4_K_M` | Análisis de logs, scripts maliciosos, decompilados y reglas YARA/Sigma (`IDEA-015`) |

Adicionalmente:
- **Conectores API multi-fuente y sincronización de catálogo (`downloader/core.py`):**
  - **Sin registro por defecto:** `Hugging Face` público y `Ollama Registry` (resolución directa OCI -> GGUF sin requerir Ollama instalado).
  - **Con token personal del usuario (BYOT):** `Hugging Face` (*gated* como `MedGemma`/`Llama`), `ModelScope` (*Access Token*), `Kaggle Models` (`kaggle.json` / `kagglehub`) y `Civitai` (API Key para activos `ComfyUI`).
  - **Reglas anti-baneo y Búnker:** usar únicamente APIs oficiales (prohibido *scraping*), máximo 1–2 descargas concurrentes por proveedor, respetar cabecera `Retry-After` en `429`, detener reintentos en `401/403`, no reenviar cabeceras `Authorization` al redirigir a CDNs externos y guardar los tokens cifrados localmente sin exponerlos nunca al LLM ni al código distribuido.
- Añadir filtros por **dominio/especialidad** en Fase 2 de la Web UI y advertencias de **cuantización mínima recomendada** (p. ej. priorizar `Q5_K_M`/`Q8_0` en tareas médicas o matemáticas para evitar degradación numérica/clínica).
- **Asistente guiado BYOT (*Bring Your Own Token*) para principiantes:** descarga anónima sin registro por defecto para modelos abiertos (HF público / Ollama Registry); cuando un modelo *gated* (`MedGemma`, `Llama`) o fuente (`ModelScope`, `Kaggle`, `Civitai`) requiera cuenta, mostrar un flujo guiado de 3 pasos (*1. Enlace directo a licencia/token oficial → 2. Pegar token o arrastrar `kaggle.json` → 3. Botón "Verificar y guardar en bóveda local"*), guardando la credencial cifrada sin exponerla al LLM.
- Mantener el cumplimiento de licencia, URL de origen y verificación SHA-256 (`downloader/compliance.py` y `IDEA-063`).

## 4. Beneficios esperados

- **Mayor precisión por dominio:** modelos entrenados o ajustados en corpus médicos, jurídicos o matemáticos superan a generalistas del mismo tamaño en terminología y razonamiento específico.
- **Habilita el enrutamiento real por especialidad (`IDEA-045`):** `CoordinadorCPU` puede derivar consultas médicas a `medical` o jurídicas a `legal` cuando estén descargados.
- **Misma experiencia 1-clic de GuarIdA:** descarga segura, validación GGUF estricta y calibración empírica en Fase 4/5 sin configuración manual.

## 5. Riesgos, coste y dependencias

- **Consumo de disco y RAM/VRAM:** tener múltiples modelos especialistas descargados ocupa espacio; la descarga seguirá siendo siempre bajo demanda por el usuario.
- **Calidad variable de cuantizaciones comunitarias:** priorizar cuantizaciones oficiales o de publicadores verificados (`unsloth`, repositorios oficiales) con verificación de integridad (`IDEA-063`).
- **Compatibilidad con `llama-server`:** validar que cada arquitectura nueva (p. ej. MoE o Gemma 4 / MedGemma 2) sea soportada por la versión activa de `llama-server` en `binarios/`.

## 6. Alternativas o enfoques posibles

1. **Permitir solo carga manual de GGUF externos sin catalogarlos:** dificulta el descubrimiento para usuarios no técnicos y rompe el enrutamiento automático por categoría.
2. **Ampliar `CatalogoModelos` con categorías de dominio y soporte de importación/extensión dinámica (Enfoque elegido):** mantiene el catálogo auditado por defecto y permite añadir nuevos dominios fácilmente.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:**
  1. Verificar compatibilidad de `MedGemma 2`, `SaulLM` y `Qwen2.5-Math` con el `llama-server` actual en `binarios/`.
  2. Añadir las nuevas categorías en `downloader/models.py`, `roles.py` y los filtros de Fase 2 en `web/static/index.html` + `app.js`, cubiertos por `tests/test_downloader.py`.
- **Referencias vinculadas:**
  - Módulos relacionados: `src/guarida_manager/downloader/models.py`, `src/guarida_manager/downloader/compliance.py`, `src/guarida_manager/roles.py`.
  - Ideas relacionadas: [`IDEA-018`](IDEA-018-habilidades-ciencias-salud-derecho-arquitectura-videojuegos-literatura.md), [`IDEA-045`](..\IMPLEMENTADAS\IDEA-045-seleccion-dinamica-modelos-dificultad-y-coste.md), [`IDEA-063`](IDEA-063-model-security-e-integridad-ia.md), [`IDEA-074`](IDEA-074-herramientas-apoyo-clinico-medico-psicologo-psiquiatra.md).
