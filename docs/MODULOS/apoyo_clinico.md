# Modulo: Apoyo Clinico Offline (`apoyo_clinico.py`)

## 1. Identificacion del componente
- **Nombre:** Apoyo Clinico Offline para Psicologia y Psiquiatria
- **Identificador:** `MOD-CLINICA`
- **Version:** `1.0.0`
- **Fecha de creacion:** 2026-12-06
- **Ultima modificacion:** 2026-12-06
- **Estado:** Implementado
- **Ubicacion en el proyecto:** `src/guarida_manager/apoyo_clinico.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Proveer herramientas locales seguras y auditables para analisis de lenguaje, estado emocional, seguimiento de sesiones, camino de diagnostico diferencial y planes terapeuticos conductuales basados en evidencia.

## 3. Analisis de alternativas y decisiones
Ver [`ADR-025`](../DECISIONES/ADR-025-herramientas-apoyo-clinico-psicologia-psiquiatria.md).

## 4. Funcionamiento interno
1. Sanitizacion RGPD estricta (`SanitizadorPrivacidad`).
2. Analisis determinista (`analizar_lenguaje_y_emocion`).
3. Calculo de evolucion longitudinal (`_calcular_evolucion_longitudinal`).
4. Generacion de hipotesis orientativas, descartes diferenciales y plan conductual (`_construir_hipotesis_y_diferencial`).
5. Enriquecimiento opcional con modelo LLM local (`callback_modelo`).
6. Persistencia en `datos/clinica.db` y renderizado Markdown.

## 5. Algoritmos y logica aplicada
Metricas lexicas (TTR, absolutismos, autorreferencia, rumiacion), valencia afectiva `[-1, +1]`, activacion `[0, 1]` y deteccion determinista de riesgo clinico.

## 6. Tecnologia y dependencias
Python 3.12, SQLite3 local, `SanitizadorPrivacidad`.

## 7. Riesgos y limitaciones
Uso exclusivo como apoyo a la decision clinica de profesionales cualificados; no emite diagnosticos medicos definitivos de forma autonoma.

### Guia de seleccion de modelos para estres, TDAH y TEA / Asperger
- **Estres y salud mental interpretable:** utilizar `mentallama-chat-7b-q4` (`QuantFactory/MentaLLaMA-chat-7B-GGUF`), entrenado sobre el corpus IMHI para analisis interpretable de estres, depresion e indicadores psicologicos en texto.
- **TDAH y Autismo / Asperger (TEA):** actualmente no existen modelos LLM GGUF pequenos/medianos dedicados exclusivamente a TDAH o TEA con validacion clinica suficiente. La estrategia recomendada en GuarIdA es combinar un modelo clinico del catalogo (`mmed-llama3-8b-q4` en espanol o `mentallama-chat-7b-q4`) junto con **RAG local en Fase 6** indexando guias y criterios oficiales (DSM-5-TR, CIE-11, guias NICE de TDAH/TEA y escalas validadas como ASRS, DIVA, AQ o ADOS), evitando asi invenciones del modelo.

## 8. Pruebas y verificacion
Verificado con `tests/test_apoyo_clinico.py` (8/8 tests OK).

## 9. Historial de cambios
- `2026-12-06`: Version inicial 1.0.0.

## 10. Referencias cruzadas
- [`ADR-025`](../DECISIONES/ADR-025-herramientas-apoyo-clinico-psicologia-psiquiatria.md)
- [`src/guarida_manager/mcp/server.py`](../../src/guarida_manager/mcp/server.py)
- [`src/guarida_manager/web/server.py`](../../src/guarida_manager/web/server.py)
