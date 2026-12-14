# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Pack de habilidades por disciplinas profesionales y humanísticas: Medicina, Biología, Psicología/Psiquiatría, Abogacía, Arquitectura/Ingeniería, Videojuegos, Escritura/Poesía/Periodismo y Esoterismo
- **Identificador:** IDEA-018
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Orquestador de Agentes (`orquestador_agentes.py`), Cliente/Hub MCP (`mcp/`), RAG Híbrido y Búnker RGPD (`proyectos.py`, `security/sanitizer.py`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Solicitud del usuario para ampliar el catálogo de habilidades de GuarIdA hacia disciplinas científicas, clínicas, jurídicas, técnicas, creativas y humanísticas mediante herramientas *open source* conectables en local.

**¿Qué necesidad o mejora aborda?**

Un modelo de lenguaje generalista sin herramientas deterministas alucina citas legales, métricas poéticas, efemérides astronómicas, cálculos estructurales o referencias clínicas. Conectar el agente a motores simbólicos, bases documentales verificables y entornos de diseño/simulación permite respuestas fundamentadas y privacidad total en datos sensibles (historiales, expedientes, manuscritos o fuentes periodísticas).

## 3. Descripción de la propuesta

Organizar conectores MCP / librerías Python opcionales en cinco grandes bloques disciplinares, con salvaguardas éticas y de privacidad:

### A. Medicina, Psicología, Psiquiatría y Biología
> **Salvaguarda clínica obligatoria:** Estas habilidades actúan exclusivamente como **apoyo bibliográfico, documental y de decisión profesional** (*decision support*); el agente nunca sustituye a un profesional sanitario ni emite diagnósticos o prescripciones autónomas.

- **Literatura biomédica y clínica:** `PubMed / NCBI Entrez` MCP (búsqueda de artículos y redes de citas reales) + `HAPI FHIR` / `FHIR MCP` (consulta estructurada de recursos clínicos HL7 FHIR en entornos autorizados).
- **Psicología y Psiquiatría:** RAG local en solo lectura sobre manuales, escalas psicométricas y guías clínicas sanitizadas con el modo **RGPD estricto** de GuarIdA (`security/sanitizer.py`), más `PsychoPy` para diseño de experimentos cognitivos.
- **Biología y Quimioinformática:** `Biopython` (secuencias, formatos PDB/mmCIF, alineamientos), `RDKit` (descriptores moleculares, SMILES/InChI, subestructuras) y `Nextflow`/`Snakemake` (flujos bioinformáticos).

### B. Abogacía y Ciencias Jurídicas
> **Salvaguarda jurídica:** Herramienta de asistencia para investigación, contraste de fuentes y redacción; no constituye asesoramiento legal vinculante.

- **Búsqueda normativa y jurisprudencia:** conectores MCP hacia APIs abiertas de legislación (p. ej. `EUR-Lex`, `BOE`, `HUDOC` o bases SQLite/PostgreSQL locales de códigos y sentencias).
- **Análisis documental y privacidad:** `Docling` (`IDEA-014`) + RAG híbrido de GuarIdA con citas exactas `[Fuente: archivo:líneas]` y anonimización automática RGPD (`guarida_sanitizar_texto`).

### C. Arquitectura, Arquitectura Técnica e Ingeniería
- **BIM y estándar abierto IFC:** `IfcOpenShell` + `BlenderBIM` (lectura/edición paramétrica de modelos IFC, detección de colisiones y mediciones/presupuestos).
- **CAD paramétrico y planos técnicos:** `FreeCAD` (`freecad-mcp`, geometría paramétrica, láminas `TechDraw`, exportación STEP/STL).
- **Cálculo y simulación física:** `CalculiX` / `FEniCS` (elementos finitos FEM), `OpenFOAM` (dinámica de fluidos CFD), `OpenSees` (análisis estructural) y `QGIS` (`qgis_mcp`, topografía y urbanismo).

### D. Generación de Videojuegos
- **Motor principal open source:** `Godot Engine` (`godot-mcp`, creación de escenas `.tscn`, jerarquías de nodos, scripts `GDScript` y depuración vía plugin/WebSocket).
- **Assets 3D, 2D y audio:** `Blender` (`mcp-for-blender`), `Tiled` (mapas 2D), `LibreSprite` (pixel art) y `ACE-Step` / `MusicGen` (`IDEA-017`) para banda sonora y efectos.

### E. Escritura, Poesía, Periodismo y Esoterismo
- **Escritura y Poesía:** `LanguageTool` (servidor local de corrección gramatical y estilo vía MCP), `Pandoc` + `Typst` / `calibre` (maquetación editorial PDF/EPUB) y analizador simbólico de métrica, rima y ritmo en Python.
- **Periodismo e investigación (*fact-checking*):** `SearXNG` (metabuscador *open source* privado vía MCP) + `feedparser` (RSS) + `Playwright`/`Crawl4AI` (`IDEA-013`/`014`) para contraste de fuentes manteniendo protección de fuentes en local.
- **Esoterismo, Simbología y Mitología:** `Swiss Ephemeris` (`pyswisseph` envuelto en MCP para cálculos astronómicos/astrológicos exactos de posiciones y casas) + RAG sobre corpus simbólicos, tarológicos, numerológicos y mitología comparada *(enmarcado siempre como análisis cultural/simbólico, sin afirmaciones médicas o predictivas científicas)*.

## 4. Beneficios esperados

- **Rigor determinista frente a alucinaciones:** `pyswisseph`, `IfcOpenShell`, `RDKit`, `PubMed` y `LanguageTool` aportan cálculo y datos exactos que un LLM por sí solo inventaría.
- **Confidencialidad absoluta:** expedientes médicos, psicológicos, legales o borradores literarios/periodísticos permanecen dentro del Búnker local de GuarIdA.
- **Reutilización transversal:** aprovecha el mismo Hub MCP (`IDEA-014`) y el motor RAG/RGPD que ya existen en GuarIdA.

## 5. Riesgos, coste y dependencias

- **Riesgos éticos y de responsabilidad:** uso indebido en salud mental, medicina o derecho si el usuario toma la salida del modelo como criterio profesional definitivo; exige avisos explícitos y modo solo apoyo.
- **Fragmentación de herramientas:** abarca motores muy heterogéneos (`Godot`, `FreeCAD`, `OpenFOAM`, `LanguageTool`, `SearXNG`), por lo que deben mantenerse como conectores opcionales externos por perfil.

## 6. Alternativas o enfoques posibles

1. **Entrenar o ajustar modelos especializados por cada disciplina:** inviable en hardware doméstico y propenso a desactualización.
2. **Perfiles MCP por disciplina sobre modelos locales existentes (Enfoque elegido):** usar modelos locales generalistas/de código junto con herramientas deterministas MCP y bases RAG especializadas por perfil de usuario.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** contar con el Hub/Cliente MCP de `IDEA-014` y habilitar plantillas de perfil por disciplina (p. ej. *Clínico-Bibliográfico*, *Legal-RGPD*, *BIM/CAD*, *GameDev Godot*, *Editorial/Periodismo*).
- **Referencias vinculadas:**
  - Ideas relacionadas: [`IDEA-014`](IDEA-014-pack-habilidades-agente-mcp-open-source.md), [`IDEA-016`](IDEA-016-habilidades-iot-finanzas-3d-ciencia-automatizacion-traduccion.md), [`IDEA-017`](../DESCARTADAS/IDEA-017-habilidades-voz-clonacion-musica-video-imagen-electronica-averias.md).
  - Módulos relacionados: `src/guarida_manager/proyectos.py`, `src/guarida_manager/security/sanitizer.py`, `src/guarida_manager/mcp/server.py`.
