# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Modulo transversal de percepcion visual (deteccion de objetos, OCR pantallas, defectos y 3D)
- **Identificador:** IDEA-038
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Vision / Percepcion (Nivel 3A)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Capa unificadora sobre imagen/video (`IDEA-017`) y GUI (`IDEA-014`).

**¿Qué necesidad o mejora aborda?**

Dota a cualquier agente de percepcion visual determinista y rapida (YOLO, SAM, Florence, Depth Anything) mas alla del VLM generalista.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Reconocimiento y seguimiento de objetos, personas, vehiculos, matriculas y documentos.
- Lectura de indicadores/pantallas, inspeccion visual de maquinaria, defectos y profundidad 3D.

**Tecnologías y referentes Open Source asociados:** `OpenCV, Ultralytics, YOLO, Florence, SAM, Depth Anything`.

## 4. Beneficios esperados

- Precision geometrica y velocidad en tiempo real para industria, taller, GUI y seguridad.

## 5. Riesgos, coste y dependencias

- Competicion por VRAM con `llama-server`; requiere gestion de recursos (`IDEA-050`).

## 6. Alternativas o enfoques posibles

- 1) Solo VLM `mmproj`. 2) Servicio de percepcion modular OpenCV/YOLO/SAM invocable por MCP (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Integrar como herramienta compartida para `IDEA-014`, `IDEA-017` y `IDEA-040`.
- **Referencias vinculadas:** `IDEA-014`, `IDEA-017`, `IDEA-050`
