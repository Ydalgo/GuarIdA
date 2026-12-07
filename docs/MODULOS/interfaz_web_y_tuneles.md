# FICHA DE DOCUMENTACIÓN TÉCNICA Y TRAZABILIDAD DE DECISIONES

> **Regla Fundamental:** Todo documento debe explicar siempre qué es, por qué existe, qué alternativas hubo, qué se eligió, cómo funciona realmente, qué algoritmos usa, con qué tecnología está hecho, qué riesgos tiene, qué pruebas pasa y cómo evolucionó.

## 1. Identificación del componente

- **Nombre:** Interfaz Web SPA de 10 Fases, CLI y Acceso Remoto por Túnel
- **Identificador:** MOD-WEB-TUNEL
- **Versión:** 1.3
- **Fecha de creación:** 2026-11-18
- **Última modificación:** 2026-12-07
- **Estado:** Implementado y Verificado
- **Ubicación en el proyecto:** `src/guarida_manager/web/server.py`, `tunnel.py`, `static/index.html`, `static/app.js`, `static/styles.css`, `menu.py`, `chat.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad

**¿Qué problema queremos resolver?**

Ofrecer una experiencia visual guiada, multilingüe (`es`, `en`, `sv`) y 100 % local (sin frameworks Node/npm pesados) que integre hardware, catálogo, descargas asíncronas, calibración generativa y de embeddings, comparativa, RAG, privacidad, memoria, chat streaming y túnel remoto opcional, además de mantener paridad con el menú CLI (`menu.py`).

**Objetivo principal:**

Proveer un servidor HTTP embebido (`http.server` + `ThreadingHTTPServer`) y una SPA en Vanilla JS/HTML/CSS estructurada como libro interactivo de 10 fases sincronizado con `ControladorWebGuarida`.

## 3. Análisis de alternativas y decisiones

- **Alternativas:** FastAPI/Uvicorn + React/Vite (añade dependencias pesadas y build Node en entorno offline) o PyQt6 únicamente.
- **Solución elegida:** `ThreadingHTTPServer` de biblioteca estándar Python + SPA Vanilla JS/CSS/HTML (`index.html`, `app.js`, `styles.css`) + túnel opcional (`tunnel.py`).

## 4. Funcionamiento interno

1. `iniciar_servidor_web()` ejecuta mantenimiento automático GGUF al inicio (`limpiar_archivos_modelos_danados`) y levanta `ManejadorHTTPGuarida`.
2. `ControladorWebGuarida` coordina:
   - Fase 1: auditoría hardware y limpieza manual/automática.
   - Fase 2/3: selección sincronizada, cola de descargas asíncrona, bloqueo de duplicados, velocidad `MB/s` y ETA individual/total en banner global.
   - Fase 4: calibración generativa con progreso/ETA y tests automáticos de embeddings (`POST /api/tests_embeddings`).
   - Fases 5–10: comparativa (`analytics.js`), descartes con resumen de disco y avisos de ganadores/último modelo (Fase 6), privacidad RGPD + visibilidad/copiado directo de URL y token del túnel en Fase 7, chat streaming SSE (Fase 8), memoria declarativa y roles (Fase 9), y explorador AST con selector de proyecto y limpieza de semilla (Fase 10).

## 5. Algoritmos y lógica de decisión

- Cálculo de velocidad suavizada (`MB/s`), ETA de descarga actual y ETA acumulada de cola; cálculo de progreso/ETA en calibración Fase 4; renderizado i18n dinámico (`es`/`en`/`sv`).

## 6. Elección tecnológica

Python estándar (`http.server`, `threading`, `json`, `urllib.parse`) + HTML5 / CSS3 / JavaScript ES6 puro.

## 7. Seguridad, rendimiento y mantenimiento

- **Seguridad:** Servidor enlazado por defecto a `127.0.0.1`; túnel remoto opt-in protegido; sanitización XSS/HTML en consola y chat.
- **Rendimiento:** Hilos daemon para descargas y calibraciones sin bloquear la UI ni el streaming SSE.

## 8. Integración y pruebas

Cubierto por `tests/test_web.py` (20/20 OK en `24.320 s`).

## 9. Historial de cambios y evolución

| Versión | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-11-18 | Servidor web local y libro 10 fases | Experiencia web unificada | Acceso sin CLI |
| 1.1 | 2026-12-01 | Sync Fase 2->3, banner global y consola | ADR-018 | Visibilidad y colas robustas |
| 1.2 | 2026-12-02 | Mantenimiento inicio y tests embeddings UI | ADR-018 | Calidad y estabilidad total |
| 1.3 | 2026-12-07 | Lienzo limpio estilo cuaderno, modo blanco por defecto + skin oscura y boton Configuracion -> 10 fases | Simplificar UX principal sin perder configuracion avanzada | Arranque limpio e inmediato |

## 10. Referencias y trazabilidad

- **Decisiones relacionadas:** `ADR-014`, `ADR-015`, `ADR-018`
- **Tests relacionados:** `tests/test_web.py`
