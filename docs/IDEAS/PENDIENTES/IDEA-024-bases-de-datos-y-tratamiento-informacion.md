# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Conectores multi-motor de bases de datos, ETL/ELT y normalizacion de datos
- **Identificador:** IDEA-024
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Datos / MCP (Nivel 3A)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Ampliacion de SQLite/DuckDB contemplados en `IDEA-014`.

**¿Qué necesidad o mejora aborda?**

Permite consultar y transformar datos en PostgreSQL, MySQL/MariaDB, MongoDB y Redis, ejecutar ETL/ELT y generar APIs o informes.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Soporte PostgreSQL, MySQL, MariaDB, MongoDB y Redis ademas de SQLite/DuckDB.
- Generacion y verificacion de SQL, migraciones, limpieza/normalizacion, ETL/ELT y deteccion de anomalias.
- Generacion automatica de informes y creacion de APIs de consulta.

**Tecnologías y referentes Open Source asociados:** `SQLAlchemy, Polars, Pandas, dbt, Airbyte, Meltano`.

## 4. Beneficios esperados

- Analisis y tratamiento estructurado de grandes volumenes de datos sin saturar el prompt.

## 5. Riesgos, coste y dependencias

- Riesgo de consultas pesadas o mutaciones accidentales; montaje en solo lectura por defecto.

## 6. Alternativas o enfoques posibles

- 1) Solo SQLite. 2) Conectores SQLAlchemy/DuckDB/Polars en solo lectura + confirmacion para escritura (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Implementar conector SQL generico seguro en el Hub MCP (`IDEA-014`).
- **Referencias vinculadas:** `IDEA-014`, `IDEA-043`
