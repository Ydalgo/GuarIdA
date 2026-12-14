# ADR-069: Percepcion Visual Determinista Opcional sobre MCP/SIL (`IDEA-038`)

## 1. Identificacion del componente
- **Nombre:** Conector Opcional de Vision Determinista (OCR de Pantallas y Deteccion Rapida)
- **Identificador:** `ADR-069`
- **Version:** `1.0`
- **Fecha de creacion / Ultima modificacion:** `2026-12-13`
- **Estado:** Implementado y Verificado
- **Ubicacion en el proyecto:** `src/guarida_manager/mcp/`, `src/guarida_manager/worker/capabilities/`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Los modelos VLM (`mmproj`) son lentos en CPU/iGPU para tareas repetitivas como extraer texto de capturas o detectar elementos visuales concretos.

## 3. Analisis de alternativas y decisiones
- **Alternativa A (descartada):** Incluir pesos pesados de vision (YOLO/SAM) en el instalador base.
- **Alternativa B (elegida):** Exponer la percepcion visual determinista (OCR rapido / deteccion ligera) como capacidad opcional instalable bajo demanda (`ADR-061` + `ADR-064`) que devuelve JSON estructurado al modelo principal.

## 4. Funcionamiento interno
Si la capacidad visual esta instalada y autorizada, procesa la imagen localmente en sandbox y devuelve coordenadas/texto en JSON estandar.

## 5. Algoritmos y logica de decision
Enrutado: si la consulta es solo OCR/extraccion de texto -> OCR rapido; si requiere comprension semantica -> VLM.

## 6. Eleccion tecnologica
Python 3.12 + motor OCR/vision ligero opt-in via MCP.

## 7. Seguridad, rendimiento y mantenimiento
Aislado en `SandboxEjecucion` sin acceso a red.

## 8. Integracion y pruebas
- **Pendiente de implementacion:** test de contrato JSON de salida visual sobre imagen fixture.

## 9. Historial de cambios y evolucion
| Version | Fecha | Cambio realizado | Motivo | Impacto |
| :--- | :--- | :--- | :--- | :--- |
| 1.0 | 2026-12-13 | Creacion de `ADR-069` formalizando `IDEA-038` como capacidad opt-in | Descargar al VLM en tareas repetitivas | Menor latencia visual |

## 10. Referencias y trazabilidad
- **Ideas:** [`IDEA-038`](../IDEAS/IMPLEMENTADAS/IDEA-038-inteligencia-visual-y-percepcion-entorno.md)
