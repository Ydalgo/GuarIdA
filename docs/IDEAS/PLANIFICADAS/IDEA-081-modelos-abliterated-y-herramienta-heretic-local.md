# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Modelos `Abliterated` / `Heretic` (`Qwen3.5-9B / 4B / Qwen3-8B`) y herramienta local de `abliteration`
- **Identificador:** IDEA-081
- **Fecha de propuesta:** 2026-12-08
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Catálogo `Sin censura` (`downloader/models.py`), `herramientas/` y `Capability Factory`

## 2. Origen y motivación

**¿De dónde surge la idea?**

Revisión de variantes sin rechazo (`abliterated` / `heretic`) sobre Qwen 3 y Qwen 3.5 (`lukey03/Qwen3.5-9B-abliterated` Apache 2.0, `Qwen3.5-9B Heretic`, `Qwen3.5-4B Abliterated`, `Qwen3-8B Abliterated`) y de las herramientas open-source `Heretic` (`p-e-w/heretic`, `Vinay-Umrethe/heretic`) y `OBLITERATUS` (`elder-plinius/OBLITERATUS`).

**¿Qué necesidad o mejora aborda?**

Ampliar la categoría `Sin censura · I+D Privado` (actualmente con un único modelo) con modelos ligeros/medios (4B–9B) aptos para equipos de 16–32 GB RAM, y ofrecer opcionalmente la capacidad de aplicar *abliteration* localmente sin depender de servicios externos.

## 3. Descripción de la propuesta

1. Evaluar calidad en español y cumplimiento en Fase 4 de `lukey03/Qwen3.5-9B-abliterated` (GGUF Q4 / IQ4_XS), `Qwen3.5-4B-abliterated` y `Qwen3-8B-abliterated` antes de integrarlos en `CatalogoModelos`.
2. Documentar `Heretic` como herramienta opcional offline (vía `Capability Factory` / entorno aislado) para ajustar pesos Safetensors localmente y convertir a GGUF.

## 4. Beneficios esperados

- Reducción de falsos negativos por rechazos excesivos en análisis de ciberseguridad defensiva, red teaming local e investigación privada.
- Ejecución 100 % local sin subir pesos ni datos privados a terceros.

## 5. Riesgos, coste y dependencias

- Degradación de calidad o sesgo en español si el modelo base fue evaluado solo en inglés.
- Coste de cómputo RAM/VRAM al ejecutar `Heretic` sobre pesos completos Safetensors en CPU.

## 6. Alternativas o enfoques posibles

- Usar solo modelos GGUF ya procesados por la comunidad (más ligero para 32 GB RAM sin GPU dedicada) y reservar `Heretic` local como herramienta opcional avanzada.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Validación de licencia del modelo base/derivado, pruebas de precisión en español en Fase 4 y verificación de requisitos de memoria de `Heretic`.
- **Referencias vinculadas:** [`docs/IDEAS/DESCARTADAS/IDEA-087-servicios-cloud-abliteration-y-stack-completo-auto-ontology.md`](../DESCARTADAS/IDEA-087-servicios-cloud-abliteration-y-stack-completo-auto-ontology.md).
