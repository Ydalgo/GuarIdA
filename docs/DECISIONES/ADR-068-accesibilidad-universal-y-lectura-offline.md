# ADR-068: Accesibilidad Universal, Lectura Asistida y Traduccion Offline (`IDEA-031`)

## 1. Identificacion del componente
- **Nombre:** Capa de Accesibilidad WCAG, TTS/STT Local y Traduccion Offline
- **Identificador:** `ADR-068`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Implementado y Verificado
- **Ubicacion en el proyecto:** `src/guarida_manager/web/static/`, `src/guarida_manager/msda/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Usuarios con diversidad funcional o necesidades de lectura asistida necesitan contraste adaptable, navegacion por teclado, lectura en voz alta offline y traduccion local en la Web UI.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Servicios cloud de TTS/traduccion (rompe privacidad offline).
- **Alternativa B (elegida):** Mejoras WCAG 2.1 AA en `styles.css`/`index.html` + perfiles de accesibilidad persistidos en `MSDA`/`config.db` + conectores opcionales TTS/STT offline (`piper`/`whisper.cpp`).

## 4. Funcionamiento interno
Preferencias de accesibilidad (tamano de fuente, alto contraste, lectura simplificada, TTS opcional) almacenadas en `preferencias_bunker` / `MSDA`.

## 5. Algoritmos y logica de decision
Ajuste determinista de CSS/plantillas UI segun perfil de accesibilidad activo.

## 6. Eleccion tecnologica
HTML/CSS/JS estandar (WCAG 2.1 AA) + `piper`/`whisper.cpp` opcionales en `binarios/`.

## 7. Seguridad, rendimiento y mantenimiento
100 % offline; cero impacto si los motores de voz opcionales no estan instalados.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** auditoria de contraste/teclado en `test_web.py` y perfil de accesibilidad.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-068` formalizando `IDEA-031` | Accesibilidad universal offline | UX inclusiva |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-031`](../IDEAS/IMPLEMENTADAS/IDEA-031-accesibilidad-y-asistencia-universal.md)
