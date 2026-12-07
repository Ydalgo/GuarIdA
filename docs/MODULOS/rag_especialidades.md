# Modulo: RAG Curados por Especialidad (`rag_especialidades.py`)

## 1. Identificacion del componente
- **Nombre:** Gestor de RAG Curados por Especialidad
- **Identificador:** `MOD-RAG-ESP`
- **Version:** `1.0.0`
- **Fecha de creacion:** 2026-12-06
- **Ultima modificacion:** 2026-12-06
- **Estado:** Implementado
- **Ubicacion en el proyecto:** `src/guarida_manager/rag_especialidades.py`
- **Responsable:** Equipo GuarIdA

## 2. Problema y necesidad
Proveer datasets/RAG curados por defecto segun criterios estrictos por dominio (evidencia cientifica en psicologia/psiquiatria, normativa vigente por pais en abogacia, tecnologia actual en informatica), dando al usuario control total para conservar, desestimar, borrar o anadir documentos propios.

## 3. Analisis de alternativas y decisiones
Ver [`ADR-026`](../DECISIONES/ADR-026-rag-curados-por-especialidad.md).

## 4. Funcionamiento interno
Sincroniza `datos/rag_especialidades.db` con `datos/rag_packs/<especialidad>/` y `GestorProyectos`, asegurando que solo los documentos `conservado` y los propios validados participen en las busquedas RAG.

## 5. Algoritmos y logica aplicada
Validacion de curacion (`validar_documento_contra_criterio`) + indexacion hibrida en `GestorProyectos`.

## 6. Tecnologia y dependencias
Python 3.12, SQLite3, `GestorProyectos`.

## 7. Riesgos y limitaciones
En `abogacia` e `informatica` se proveen las reglas de curacion base; los packs especificos por pais/stack se iran ampliando progresivamente.

## 8. Pruebas y verificacion
Verificado con `tests/test_rag_especialidades.py` (**3/3 OK**).

## 9. Historial de cambios
- `2026-12-06`: Version inicial 1.0.0.

## 10. Referencias cruzadas
- [`ADR-026`](../DECISIONES/ADR-026-rag-curados-por-especialidad.md)
- [`src/guarida_manager/mcp/server.py`](../../src/guarida_manager/mcp/server.py)
- [`src/guarida_manager/web/server.py`](../../src/guarida_manager/web/server.py)
