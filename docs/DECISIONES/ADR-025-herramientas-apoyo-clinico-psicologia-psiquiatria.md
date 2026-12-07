# ADR-025: Herramientas de Apoyo Clinico Offline para Psicologia y Psiquiatria

## 1. Identificacion del componente
- **Nombre:** Modulo de Apoyo Clinico Offline (`apoyo_clinico`)
- **Identificador:** `ADR-025`
- **Version:** `1.0.0`
- **Fecha de creacion:** 2026-12-06
- **Ultima modificacion:** 2026-12-06
- **Estado:** Implementado y Verificado
- **Ubicacion en el proyecto:** `src/guarida_manager/apoyo_clinico.py`, `src/guarida_manager/roles.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/web/server.py`, `tests/test_apoyo_clinico.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
**¿Que problema queremos resolver?**
Permitir que el modelo local elegido en GuarIdA actue como herramienta de apoyo clinico offline para psicologos y psiquiatras, analizando patrones de lenguaje y estado emocional del paciente, admitiendo peticiones especificas del profesional, realizando seguimiento longitudinal entre sesiones y generando informes detallados con camino de diagnostico diferencial y prioridad de terapias conductuales basadas en evidencia.

**¿Por que es necesario?**
Los modelos de lenguaje generales por si solos carecen de metricas psicolinguisticas reproducibles, trazabilidad longitudinal, proteccion RGPD automatica y reglas deterministas de seguridad clinica y no medicalizacion.

**¿Que ocurriria si no existiese?**
Las evaluaciones dependerian exclusivamente de prompts ad-hoc sin persistencia longitudinal, sin deteccion determinista de riesgo agudo fuera del modelo ni estandarizacion del camino diferencial y de terapias no farmacologicas.

**Objetivo principal:**
Dotar a GuarIdA de un modulo clinico autonomo, reproducible y 100 % offline, integrado en MCP, API REST y chat web.

**Objetivos secundarios:**
- Priorizar enfoques conductuales y psicoterapeuticos basados en evidencia (TCC, Activacion Conductual, ACT, Exposicion, DBT, TCC-I).
- Reservar la recomendacion de valoracion farmacologica unicamente para criterios clinicos estrictos.
- Garantizar anonimizacion RGPD antes de persistir o consultar al modelo.

## 3. Analisis de alternativas y decisiones
**Soluciones consideradas:**
1. *Solo prompt de sistema en el chat:* bajo coste, pero sin metricas objetivas, sin evolucion longitudinal en SQLite ni reglas deterministas de riesgo.
2. *Modulo hibrido determinista + enriquecimiento opcional LLM + MCP + Web API:* combina analisis psicolinguistico reproducible, reglas de seguridad fuera del modelo, persistencia pseudonimizada y sintesis opcional con el modelo local elegido.

**Solucion elegida:**
Alternativa 2 (`GestorApoyoClinico` en `src/guarida_manager/apoyo_clinico.py`), expuesto como herramientas MCP y endpoints `/api/clinica/*` + comando `/clinica`.

**Justificacion de la eleccion:**
Mantiene la seguridad y trazabilidad fuera del modelo (principio rector de GuarIdA), funciona incluso sin modelo cargado y enriquece los informes cuando el usuario activa un modelo local.

**Soluciones descartadas:**
Dependencia de APIs externas en la nube o diagnostico automatico definitivo sin supervision profesional.

**Consecuencias de la decision:**
Se introduce `datos/clinica.db` (ignorada en Git bajo `datos/`) para el historial pseudonimizado de sesiones clinicas.

## 4. Funcionamiento interno
**Descripcion general:**
`analizar_lenguaje_y_emocion` extrae metricas lexicas, valencia afectiva, activacion, perfil emocional en 6 dimensiones, marcadores cognitivos y alertas de riesgo. `GestorApoyoClinico.registrar_y_analizar_sesion` sanitiza el texto con `SanitizadorPrivacidad(modo="rgpd_estricto")`, calcula evolucion longitudinal frente a sesiones previas, construye hipotesis orientativas, camino de diagnostico diferencial y plan conductual, y opcionalmente consulta al modelo local mediante `callback_modelo`.

**Entradas:**
- `paciente_id` (pseudonimizado), `texto_sesion`, `PeticionProfesional` (`foco_diagnostico`, `preguntas_especificas`, `escalas_solicitadas`, `notas_clinicas_profesional`, `priorizar_enfoque_no_farmacologico`).

**Salidas:**
- Informe estructurado JSON y Markdown (`informe_markdown`) persistido en `datos/clinica.db`.

## 5. Algoritmos y logica aplicada
- **Normalizacion afectiva:** escalado por `max(4.0, sqrt(total_palabras))` sobre lexicones clinicos en espanol (`tristeza_anhedonia`, `ansiedad_hipervigilancia`, `ira_irritabilidad`, `desesperanza_culpa`, `activacion_euforia`, `calma_regulacion`).
- **Valencia afectiva:** combinacion ponderada en `[-1.0, +1.0]`.
- **Seguridad determinista:** expresiones regulares de riesgo critico/alto evaluadas antes de generar recomendaciones.

## 6. Tecnologia y dependencias
- Python 3.12 (biblioteca estandar: `re`, `math`, `sqlite3`, `json`, `uuid`, `dataclasses`).
- `SanitizadorPrivacidad` (`src/guarida_manager/security/sanitizer.py`).

## 7. Riesgos y limitaciones
- El analisis lexico determinista no sustituye la entrevista clinica ni capta ironia compleja; por ello se combina con sintesis opcional del modelo LLM y se etiqueta siempre como herramienta de apoyo a la decision del profesional.
- **Cobertura de estres, TDAH y TEA / Asperger:** para estres y salud mental interpretable se incorpora `mentallama-chat-7b-q4` en `CatalogoModelos`. Para TDAH y TEA/Asperger no existen modelos GGUF compactos dedicados con validacion clinica, por lo que se recomienda combinar los modelos clinicos del catalogo (`mmed-llama3-8b-q4`, `mentallama-chat-7b-q4`) con **RAG local (Fase 6)** sobre guias oficiales (DSM-5-TR, CIE-11, NICE, ASRS/DIVA/AQ/ADOS).

## 8. Pruebas y verificacion
- Suite `tests/test_apoyo_clinico.py` (8/8 tests unitarios OK cubriendo analisis emocional, riesgo critico, peticiones del profesional, evolucion longitudinal, MCP, catalogo clinico y bucle `<tool_call>` en chat).

## 9. Historial de cambios
- `2026-12-06`: Creacion e integracion inicial en `apoyo_clinico.py`, `roles.py`, `mcp/server.py` y `web/server.py`.

## 10. Referencias cruzadas
- Modulo: [`docs/MODULOS/apoyo_clinico.md`](../MODULOS/apoyo_clinico.md)
- Codigo: [`src/guarida_manager/apoyo_clinico.py`](../../src/guarida_manager/apoyo_clinico.py)
