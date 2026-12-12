# Centro de Documentacion Tecnica de GuarIdA

> **Gobernanza obligatoria:** Todo cambio en este repositorio se rige por [`AGENTS.md`](../AGENTS.md) y debe quedar trazado mediante las plantillas oficiales de [`PLANTILLAS/`](PLANTILLAS/README.md) antes de subirse a GitHub.

---

## 1. Normas de Compatibilidad GitHub

| Elemento | Norma |
| :--- | :--- |
| Documento principal | `README.md` |
| Registro de cambios | `CHANGELOG.md` |
| Documentacion | Markdown (`.md`) estandar compatible con GitHub |
| Codificacion | UTF-8 |
| Nombres de archivos | ASCII puro, sin tildes ni `n` |
| Carpetas | Espanol, MAYUSCULAS |
| Contenido | Espanol |
| Enlaces internos | Rutas relativas dentro del repositorio |
| Diagramas | Mermaid compatible con GitHub |

---

## 2. Indice General de Carpetas

| Area | Descripcion | Acceso |
| :--- | :--- | :--- |
| **Gobernanza del Proyecto** | Reglas obligatorias para agentes y colaboradores | [`AGENTS.md`](../AGENTS.md) |
| **Roadmap Vivo** | Punto de apoyo rapido: estado actual, proximos pasos y enlaces clave | [`ROADMAP.md`](ROADMAP.md) |
| **Arquitectura Global** | Vision de capas, libro web de 10 fases y persistencia SQLite | [`ARQUITECTURA.md`](ARQUITECTURA.md) |
| **Historial de Cambios** | Registro cronologico completo de hitos y releases | [`HISTORIAL/CHANGELOG.md`](HISTORIAL/CHANGELOG.md) |
| **Plantillas Oficiales** | Ficha Tecnica (10 secciones) y Ficha de Idea (7 secciones) | [`PLANTILLAS/README.md`](PLANTILLAS/README.md) |
| **Decisiones (ADRs)** | 24 decisiones de arquitectura y diseno trazadas | [`DECISIONES/README.md`](DECISIONES/README.md) |
| **Modulos del Sistema** | 11 fichas tecnicas de los paquetes en `src/guarida_manager/` | [`MODULOS/README.md`](MODULOS/README.md) |
| **Algoritmos y Heuristicas** | 8 fichas con formulas, pesos, ejemplos y casos especiales | [`ALGORITMOS/README.md`](ALGORITMOS/README.md) |
| **Pruebas y Verificacion** | Estrategia de tests unitarios offline y resultados verificados | [`PRUEBAS/README.md`](PRUEBAS/README.md) |
| **Benchmarks Publicos** | Metricas reales por hardware, SO, barrido `llama.cpp`, precision y CAM | [`BENCHMARKS/README.md`](BENCHMARKS/README.md) |
| **Ideas y Roadmap** | Registro de ideas (`PENDIENTES`, `PLANIFICADAS`, `EN_DESARROLLO`, `IMPLEMENTADAS`, `DESCARTADAS`) | [`IDEAS/README.md`](IDEAS/README.md) |
| **Vision Futura** | Aprendizaje adaptativo local y red de agentes multimodales (rama `vision` integrada) | [`VISION_FUTURA/README.md`](VISION_FUTURA/README.md) |
| **Local Worker** | Diseno contrastado del subsistema Local Worker (arquitectura, componentes, seguridad y roadmap) | [`LOCAL_WORKER/README.md`](LOCAL_WORKER/README.md) |
| **Estudio de Inferencia** | Analisis empirico de rendimiento `N0/N1` y benchmarks base | [`estudio_inferencia/README.md`](estudio_inferencia/README.md) |
