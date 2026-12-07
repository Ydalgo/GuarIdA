# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Analisis geoespacial avanzado, teledeteccion, LiDAR, modelos de terreno e hidrologia
- **Identificador:** IDEA-030
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Geo / GIS (Nivel 3B)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Ampliacion del stack de mapas/flotas (`IDEA-015`) y QGIS (`IDEA-016`).

**¿Qué necesidad o mejora aborda?**

Cubre analisis territorial profundo: imagenes aereas, MDT, inundaciones, catastro, urbanismo, LiDAR y redes de transporte.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Geocodificacion, analisis de imagenes aereas, MDT, inundaciones y deteccion de cambios.
- Catastro, urbanismo, procesamiento LiDAR, redes de transporte y planificacion territorial.

**Tecnologías y referentes Open Source asociados:** `GDAL, GeoPandas, PostGIS, Rasterio, PDAL, OSMnx`.

## 4. Beneficios esperados

- Capacidades GIS profesionales 100 % offline sobre cartografia abierta.

## 5. Riesgos, coste y dependencias

- Archivos raster/LiDAR muy pesados y dependencias nativas GDAL/PDAL.

## 6. Alternativas o enfoques posibles

- 1) Solo rutas/flotas. 2) Extension geoespacial opcional sobre QGIS/PostGIS (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Abordar tras validar `IDEA-015` (Geo/Flotas) o `IDEA-016` (`qgis_mcp`).
- **Referencias vinculadas:** `IDEA-015`, `IDEA-016`
