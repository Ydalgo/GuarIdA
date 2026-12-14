# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Habilidades creativas y de ingeniería física: Voz (entendimiento, generación y clonación), Música/Solfeo, Edición de Vídeo/Imagen, Planos de Electrónica y Detección de Averías
- **Identificador:** IDEA-017
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Orquestador de Agentes (`orquestador_agentes.py`), Cliente/Hub MCP (`mcp/`), RAG / Visión VLM (`proyectos.py`), Seguridad y Búnker (`security/`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Solicitud del usuario para ampliar las capacidades del ecosistema de agentes de GuarIdA hacia dominios multimedia avanzados (voz expresiva/clonación, composición musical y solfeo, edición de vídeo/imagen) e ingeniería electrónica/hardware (lectura y diseño de esquemas, simulación, inspección óptica y diagnóstico de averías).

**¿Qué necesidad o mejora aborda?**

Complementa las habilidades de código (`IDEA-014`), ciberseguridad/flotas (`IDEA-015`) e IoT/3D/ciencia (`IDEA-016`) cubriendo flujos creativos audiovisuales y de taller/laboratorio electrónico 100 % en local, sin enviar muestras de audio, diseños de PCB o manuales técnicos propietarios a APIs en la nube.

## 3. Descripción de la propuesta

Integrar mediante conectores MCP o pipelines Python locales cuatro nuevos bloques de habilidades:

### A. Voz: entendimiento, generación y clonación local
> **Control ético y de Búnker:** La clonación de voz debe incluir verificación de consentimiento / uso exclusivo sobre voces propias o autorizadas y registro de auditoría local para evitar suplantación.

- **Entendimiento de audio y transcripción:** `faster-whisper` / `whisper.cpp` (STT rápido) y modelos multimodales de audio local (p. ej. tipo `Qwen2-Audio` / `Ultravox`).
- **Generación y clonación *zero-shot*:** `Chatterbox` (Resemble AI, clonación rápida y etiquetas paralingüísticas), `F5-TTS` (*flow matching* de alta fidelidad) y `Fish Speech` (multilingüe expresivo), además de `Kokoro-82M` / `Piper` para TTS ligero en CPU.

### B. Música, instrumentos, solfeo y creación musical
- **Creación musical generativa:** `ACE-Step` (canciones completas rápidas con voz/instrumentos) y `MusicGen` (Meta, texto-a-música y guiado por melodía).
- **Separación de pistas (stems):** `Demucs` (aislar voz, batería, bajo y resto de instrumentos).
- **Solfeo, teoría musical y partituras:** `Basic Pitch` (Spotify, conversión polifónica de audio a MIDI), `music21` (MIT, análisis armónico, solfeo, teoría musical y manipulación simbólica MusicXML/MIDI) y `LilyPond` / `MuseScore` (renderizado de partituras).

### C. Edición de vídeo y edición de imágenes
- **Edición de vídeo:** `FFmpeg` (cortes, transcodificación, filtros, extracción de fotogramas) + `MoviePy` / `OpenCV` + `Whisper` (subtitulado automático y montaje programático).
- **Edición y generación de imágenes:** `ComfyUI` (`comfyui-mcp` para flujos nodales de generación, *inpainting* y *upscaling*), `GIMP` (wrapper MCP / Script-Fu) y `Pillow` / `rembg` (recortes y eliminación de fondos).

### D. Planos de electrónica, CAD y detección de averías
- **Esquemas y PCBs:** `KiCad` (`kicad-mcp` / `MCP-KiCad` sobre `pcbnew` para leer *netlists*, BOM, ejecutar ERC/DRC y editar esquemas/PCBs).
- **Simulación e instrumentación:** `ngspice` (simulación SPICE de circuitos analógicos/digitales) y `Sigrok` / `PulseView` (análisis de capturas de analizadores lógicos y osciloscopios).
- **Detección de averías e inspección visual:** `Intel Anomalib` (detección de defectos en PCBs/soldaduras/piezas por visión), `FreeCAD` (`freecad-mcp` para planos mecánicos/carcasas) y **RAG técnico + VLM (`mmproj`)** de GuarIdA sobre manuales de servicio y esquemas eléctricos.

## 4. Beneficios esperados

- **Privacidad creativa y técnica:** prototipos electrónicos, esquemas industriales, voces propias y proyectos audiovisuales permanecen 100 % en local.
- **Pipeline unificado audio-musical:** permite separar pistas (`Demucs`), transcribir notas a MIDI (`Basic Pitch`), analizar solfeo/armonía (`music21`) y generar acompañamientos (`ACE-Step`/`MusicGen`).
- **Diagnóstico de taller asistido:** combina la visión multimodal (`mmproj`) y el RAG de GuarIdA con `KiCad`, `ngspice`, `Sigrok` y `Anomalib` para localizar fallos en circuitos y equipos.

## 5. Riesgos, coste y dependencias

- **Uso intensivo de GPU/VRAM:** modelos como `ACE-Step`, `MusicGen`, `F5-TTS`, `ComfyUI` y `Anomalib` compiten directamente por la VRAM con `llama-server`; requiere descarga previa y descarga de memoria (*swap*/liberación de modelo) al alternar tareas.
- **Uso indebido de clonación de voz:** requiere advertencias claras, bloqueo de usos no autorizados y trazabilidad local.
- **Dependencias pesadas opcionales:** PyTorch/ONNX, `ComfyUI`, `KiCad` o `FFmpeg` deben mantenerse como extras externos opcionales fuera del paquete mínimo de GuarIdA.

## 6. Alternativas o enfoques posibles

1. **Incluir modelos de audio/imagen/vídeo en el instalador base de GuarIdA:** descartado porque dispararía el tamaño del paquete de cientos de MB a decenas de GB.
2. **Integración modular bajo demanda vía Hub MCP y perfiles externos (Enfoque elegido):** GuarIdA orquesta estas capacidades cuando el usuario tiene instalados los motores correspondientes (`ComfyUI`, `KiCad`, `FFmpeg`, `ACE-Step`, `Chatterbox`), gestionando la liberación de VRAM del LLM cuando se requiera GPU para inferencia audiovisual.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:**
  1. Disponer del Hub/Cliente MCP de `IDEA-014` y de una política de gestión/liberación temporal de VRAM entre `llama-server` y herramientas GPU externas.
  2. Priorizar primero los conectores ligeros en CPU/CLI (`FFmpeg`, `music21`, `KiCad MCP`, `ngspice`) antes que los pipelines pesados de difusión/audio.
- **Referencias vinculadas:**
  - Ideas relacionadas: [`IDEA-014`](../IMPLEMENTADAS/IDEA-014-pack-habilidades-agente-mcp-open-source.md), [`IDEA-015`](../IMPLEMENTADAS/IDEA-015-habilidades-especializadas-ciberseguridad-redes-reversing-flotas.md), [`IDEA-016`](../IMPLEMENTADAS/IDEA-016-habilidades-iot-finanzas-3d-ciencia-automatizacion-traduccion.md).
  - Módulos relacionados: `src/guarida_manager/orquestador_agentes.py`, `src/guarida_manager/proyectos.py` (ingesta VLM `mmproj`), `src/guarida_manager/engine/server.py`.
