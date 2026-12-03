# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Medición empírica del estudio de inferencia en GPU dedicada (Perfiles C y D)
- **Identificador:** IDEA-003
- **Fecha de propuesta:** 2026-11-28
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Estudio de Inferencia (`docs/estudio_inferencia/`) y `tuning/`

## 2. Origen y motivación

En `ADR-014` toda la medición de laboratorio se realizó sobre Perfil B (`Intel Core i5-1135G7` + `Intel Iris Xe` Vulkan), quedando pendiente validar el comportamiento de `-fa`, KV `q8_0/q4_0`, MoE (`-cmoe`) y motores CUDA/ROCm en GPUs dedicadas NVIDIA/AMD.

## 3. Descripción de la propuesta

Ejecutar el protocolo `02_protocolo_benchmark.md` en hardware con GPU dedicada (Perfil C >=8 GB VRAM y Perfil D >=24 GB VRAM / MoE grandes) comparando `llama-server b12823` frente a `ik_llama.cpp` o alternativas CUDA/ROCm.

## 4. Beneficios esperados

Ajustar umbrales y recomendaciones de `Base Universal` y `tuning/` para usuarios con GPUs dedicadas de gama media y alta.

## 5. Riesgos, coste y dependencias

Requiere acceso físico a hardware con GPU NVIDIA/AMD para ejecutar mediciones reproducibles reales.

## 6. Alternativas o enfoques posibles

Recopilar sesiones exportadas (`InformesTuning`) anonimizadas aportadas voluntariamente por usuarios con Perfil C/D.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación:** Disponibilidad de entorno de pruebas con GPU dedicada NVIDIA CUDA o AMD ROCm/Vulkan.
- **Referencias vinculadas:** [`ADR-014`](../../DECISIONES/ADR-014-optimizacion-motor-inferencia-n0-n1.md)
