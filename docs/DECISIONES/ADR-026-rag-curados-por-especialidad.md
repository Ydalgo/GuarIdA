# ADR-026: Paquetes RAG Curados por Especialidad con Control de Usuario

## 1. Identificacion del componente
- **Nombre:** Gestor de RAG Curados por Especialidad (`rag_especialidades`)
- **Identificador:** `ADR-026`
- **Version:** `1.0.0`
- **Fecha de creacion:** 2026-12-06
- **Ultima modificacion:** 2026-12-06
- **Estado:** Implementado y Verificado
- **Ubicacion en el proyecto:** `src/guarida_manager/rag_especialidades.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/web/server.py`, `tests/test_rag_especialidades.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
**¿Que problema queremos resolver?**
Los modelos locales ganan mucha precision cuando disponen de un RAG especializado desde el primer uso, pero las fuentes externas son subjetivas o contienen material obsoleto o pseudocientifico. Ademas, el profesional debe poder decidir tras la descarga que documentos conservar, cuales desestimar o borrar, e incorporar los suyos propios.

**Objetivo principal:**
Generalizar un sistema de packs RAG curados por especialidad con reglas estrictas de admision/exclusion cientifica, vigencia normativa por pais y actualidad tecnologica, implementado inicialmente en profundidad para Psicologia y Psiquiatria y preparado para Abogacia e Informatica.

## 3. Analisis de alternativas y decisiones
**Solucion elegida:**
`GestorRagsEspecialidad` respaldado por `datos/rag_especialidades.db` y sincronizado automaticamente con `GestorProyectos` para busqueda hibrida.

## 4. Funcionamiento interno
1. `aprovisionar_especialidad`: instala los packs vigentes por defecto (filtrados por pais si la especialidad lo requiere), valida contra `CriterioCuracionEspecialidad` y los indexa en `GestorProyectos`.
2. `cambiar_estado_documento`: alterna entre `conservado` y `desestimado`, limpiando y reindexando el directorio activo.
3. `borrar_documento`: elimina definitivamente un documento del RAG y reindexa.
4. `incorporar_documento_propio`: valida el texto del profesional contra los criterios de curacion y lo indexa junto a los packs conservados.

## 5. Algoritmos y logica aplicada
- Validacion por patrones de exclusion cientifica/vigencia (`validar_documento_contra_criterio`) y filtro de jurisdiccion por pais.
- Sincronizacion determinista de carpeta activa + reindexacion hibrida BM25/vectorial en `GestorProyectos`.

## 6. Tecnologia y dependencias
Python 3.12, SQLite3, `GestorProyectos`.

## 7. Riesgos y limitaciones
Las listas de patrones desestimados requieren mantenimiento periodico conforme evoluciona la evidencia cientifica o la normativa vigente.

## 8. Pruebas y verificacion
- `tests/test_rag_especialidades.py`: **3/3 OK**.

## 9. Historial de cambios
- `2026-12-06`: Implementacion inicial para `psicologia_psiquiatria` y plantillas de `abogacia` e `informatica`.

## 10. Referencias cruzadas
- Modulo: [`docs/MODULOS/rag_especialidades.md`](../MODULOS/rag_especialidades.md)
- Codigo: [`src/guarida_manager/rag_especialidades.py`](../../src/guarida_manager/rag_especialidades.py)
