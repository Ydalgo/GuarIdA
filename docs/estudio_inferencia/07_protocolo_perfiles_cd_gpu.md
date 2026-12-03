# Protocolo de Validacion en GPU Dedicada — Perfiles C y D (`IDEA-003`)

> **Estado:** Planificado y automatizado mediante [`bench_perfiles_cd_gpu.py`](../../herramientas/bench_perfiles_cd_gpu.py). Listo para ejecutar en un unico comando en cuanto se disponga de hardware con GPU dedicada NVIDIA CUDA (>= 8 GB VRAM) o AMD ROCm/Vulkan.

---

## 1. Perfiles objetivo

| Perfil | VRAM dedicada minima | Modelos objetivo | Experimentos activos |
| :--- | :---: | :--- | :--- |
| **Perfil C** | `>= 8.0 GB` | `7B–14B Q4_K_M` (ej. `Qwen2.5-Coder-7B` / `Qwen3-8B`) | `C1`..`C5` (+ `D1` si hay borrador `0.5B`) |
| **Perfil D** | `>= 24.0 GB` | `30B–32B` densos y MoE (`Qwen3-30B-A3B` / `Mixtral`) | `C1`..`C5`, `D1_draft_md`, `D2_moe_cmoe` |

---

## 2. Matriz de experimentos automatizada

El runner [`herramientas/bench_perfiles_cd_gpu.py`](../../herramientas/bench_perfiles_cd_gpu.py) evalua de forma reproducible (`temperature=0`, `seed=42`, mediana de 3 repeticiones, telemetria `nvidia-smi` / `rocm-smi`):

1. **`C1_baseline_f16`**: `-ngl 99`, `--flash-attn off`, KV `f16/f16` (linea base).
2. **`C2_fa_on_f16`**: `-ngl 99`, `--flash-attn on`, KV `f16/f16`.
3. **`C3_fa_kv_q8`**: `-ngl 99`, `--flash-attn on`, KV `q8_0/q8_0`.
4. **`C4_fa_kv_q8_q4`**: `-ngl 99`, `--flash-attn on`, KV asimetrica `q8_0/q4_0`.
5. **`C5_fa_kv_q4`**: `-ngl 99`, `--flash-attn on`, KV `q4_0/q4_0`.
6. **`D1_draft_md`** *(con `--borrador`)*: `-md <borrador_0.5B>` + `--draft-max 8`.
7. **`D2_moe_cmoe`** *(con `--es-moe` o `Perfil_D`)*: `-cmoe` + KV `q8_0/q8_0`.

---

## 3. Como ejecutarlo cuando tengas la GPU dedicada

### Paso 1: Comprobar deteccion y matriz (sin modelo)
```powershell
.\runtime\python\python.exe herramientas\bench_perfiles_cd_gpu.py --plan
```

### Paso 2: Ejecutar la bateria completa y generar JSON + Markdown
```powershell
.\runtime\python\python.exe herramientas\bench_perfiles_cd_gpu.py `
  --ejecutar `
  --modelo datos\models\tu-modelo.gguf `
  --borrador datos\models\qwen2.5-0.5b-q8_0.gguf `
  --salida-json docs\estudio_inferencia\resultados\perfil_cd.json `
  --salida-md docs\estudio_inferencia\resultados\perfil_cd.md
```

### Paso 3: Ingestar resultados de otra maquina
```powershell
.\runtime\python\python.exe herramientas\bench_perfiles_cd_gpu.py `
  --ingestar ruta\resultados_externos.json `
  --salida-md docs\estudio_inferencia\resultados\perfil_cd.md
```

---

## 4. Criterios para cerrar `IDEA-003`

1. Adjuntar al menos 1 corrida completa de `Perfil C` (`>= 8 GB VRAM`) y, si aplica, `Perfil D` (`>= 24 GB VRAM`).
2. Verificar si `C3_fa_kv_q8` o `C4_fa_kv_q8_q4` mantienen calidad >= 95 % ahorrando VRAM para contextos largos (`>= 16K`).
3. Actualizar los umbrales de `hardware_detectors.py` / `buscador.py` con la evidencia obtenida y mover [`IDEA-003`](../IDEAS/PLANIFICADAS/IDEA-003-medicion-perfiles-cd-gpu-dedicada.md) a `IMPLEMENTADAS/`.
