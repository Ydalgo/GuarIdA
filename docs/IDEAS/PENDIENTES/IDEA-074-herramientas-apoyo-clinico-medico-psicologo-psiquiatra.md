# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Pack de herramientas de apoyo clínico y documental para médicos, psicólogos y psiquiatras
- **Identificador:** IDEA-074
- **Fecha de propuesta:** 2026-12-06
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Orquestador de Agentes (`orquestador_agentes.py`), Hub MCP (`mcp/`), Seguridad RGPD (`security/sanitizer.py`), RAG Híbrido (`proyectos.py`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Detalle operativo derivado de `IDEA-018` tras definir las herramientas concretas necesarias para que un profesional sanitario colegiado (médico, psicólogo o psiquiatra) utilice GuarIdA en consulta o investigación sin que datos clínicos sensibles salgan de su ordenador.

**¿Qué necesidad o mejora aborda?**

Un LLM generalista sin herramientas clínicas deterministas ni ontologías estándar no puede consultar historias clínicas interoperables, verificar interacciones farmacológicas reales ni puntuar escalas psicométricas sin riesgo de error aritmético o alucinación.

## 3. Descripción de la propuesta

Habilitar un perfil **Clínico-Asistencial** (estrictamente en modo *Clinical Decision Support* y documentación asistida, nunca diagnóstico ni prescripción autónoma) compuesto por seis herramientas locales/MCP:

1. **Historia clínica interoperable (`HL7 FHIR` / `OpenEMR`):** conector `FHIR-MCP` sobre `HAPI FHIR` u `OpenEMR` en **solo lectura** por defecto (`Patient`, `Observation`, `Condition`, `MedicationRequest`), exigiendo revisión y firma humana para cualquier escritura.
2. **NLP clínico y codificación (`MedCAT` + `CIE-11` / `SNOMED-CT`):** extracción de síntomas y entidades desde notas narrativas hacia estándares `CIE-11` (clave en salud mental) y `SNOMED-CT`.
3. **Farmacovigilancia determinista (`RxNorm` / `OpenFDA`):** comprobación automática de interacciones fármaco-fármaco y contraindicaciones en polifarmacia (especialmente psicofármacos).
4. **Literatura científica y guías (`PubMed MCP` + RAG local):** búsqueda en `PubMed`/`Europe PMC` y guías clínicas indexadas en `proyectos.py` con citas verificables `[Fuente: documento:líneas]`.
5. **Transcripción y borradores SOAP (`faster-whisper` / `whisper.cpp`):** transcripción 100 % local (con consentimiento) y generación de borrador estructurado SOAP / nota evolutiva.
6. **Escalas psicométricas e imagen médica:** cálculo determinista en Python de escalas validadas (p. ej. PHQ-9, GAD-7), experimentos cognitivos (`PsychoPy`) y soporte opcional de imagen médica (`3D Slicer` / `MONAI` DICOM).

## 4. Beneficios esperados

- **Privacidad clínica real (RGPD / secreto profesional):** todo el flujo (audio, notas, historia FHIR, guías) se procesa en local con anonimización `rgpd_estricto` (`security/sanitizer.py`) y cifrado en reposo (`IDEA-072`).
- **Reducción de carga administrativa:** agiliza la redacción de borradores SOAP, búsquedas bibliográficas y contraste de interacciones.
- **Cálculo y codificación deterministas:** el modelo no inventa puntuaciones de escalas ni interacciones medicamentosas.

## 5. Riesgos, coste y dependencias

- **Responsabilidad clínica y regulatoria:** prohibido presentar salidas como diagnóstico médico definitivo o prescripción; requiere avisos claros y validación obligatoria del profesional sanitario.
- **Privacidad de datos de salud (categoría especial RGPD):** exige cifrado de `datos/`, exclusión de telemetría externa y separación estricta respecto a herramientas con salida a internet (`IDEA-071`).

## 6. Alternativas o enfoques posibles

1. **Usar solo un LLM médico en chat sin herramientas:** insuficiente por riesgo de alucinaciones en fármacos, escalas y citas.
2. **LLM especializado (`IDEA-075`, p. ej. `MedGemma 2`) + herramientas deterministas MCP + `rgpd_estricto` (Enfoque elegido):** combina razonamiento clínico con datos verificados y control humano.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** contar con el Hub MCP (`IDEA-014`), el motor de permisos (`IDEA-043`) y modelos médicos en `CatalogoModelos` (`IDEA-075`).
- **Referencias vinculadas:**
  - Ideas relacionadas: [`IDEA-018`](IDEA-018-habilidades-ciencias-salud-derecho-arquitectura-videojuegos-literatura.md), [`IDEA-071`](IDEA-071-data-loss-prevention-y-control-exfiltracion.md), [`IDEA-072`](IDEA-072-secure-recovery-y-copias-protegidas.md), [`IDEA-075`](IDEA-075-catalogo-modelos-gguf-especializados-por-dominio.md).
  - Módulos relacionados: `src/guarida_manager/security/sanitizer.py`, `src/guarida_manager/proyectos.py`.
