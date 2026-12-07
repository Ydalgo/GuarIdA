# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Pack de habilidades transversales para agentes locales: Domótica/IoT, Finanzas personales, Diseño 3D/CAD, Ciencia/GIS/Notebooks, Automatización de flujos y Traducción offline
- **Identificador:** IDEA-016
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Orquestador de Agentes (`orquestador_agentes.py`), Cliente/Hub MCP (`mcp/`), Seguridad y Búnker (`security/sanitizer.py`)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Ampliación natural de `IDEA-014` (habilidades generales) e `IDEA-015` (habilidades técnicas especializadas) hacia dominios de productividad doméstica, finanzas privadas, creación 3D, ciencia de datos, automatización *low-code* y traducción offline.

**¿Qué necesidad o mejora aborda?**

Permite que los modelos locales ejecutados en GuarIdA sirvan también como asistentes personales y multidisciplinares 100 % privados (gestionar domótica sin nube, analizar finanzas personales sin exponer extractos bancarios, automatizar flujos `n8n` o trabajar sobre notebooks Jupyter y proyectos GIS/3D).

## 3. Descripción de la propuesta

Conectar mediante el Hub/Cliente MCP de GuarIdA (`IDEA-014`) los siguientes conectores *open source* opcionales organizados por dominio:

| Dominio | Proyecto Open Source | Capacidades expuestas al agente | Controles de Seguridad / Búnker |
| :--- | :--- | :--- | :--- |
| **Domótica, IoT y sensores** | `Home Assistant` (`ha-mcp`) + `MQTT` | Leer estados de sensores, controlar dispositivos, crear automatizaciones y depurar trazas (~87 herramientas) | Confirmación humana para actuadores críticos (cerraduras, alarmas, climatización) |
| **Finanzas personales y contabilidad** | `Actual Budget` (`actual-mcp-server`) | Consultar cuentas, categorizar transacciones, analizar gastos y controlar patrimonio neto local | Modo solo lectura por defecto; confirmación para crear/editar movimientos |
| **Modelado 3D, CAD e Impresión 3D** | `Blender` (`mcp-for-blender`) + `OpenSCAD` / `OctoPrint` | Generar geometría, gestionar escenas mediante scripts `bpy`, piezas paramétricas y control de impresión | Rutas restringidas al proyecto 3D; sin arranque térmico remoto sin confirmación |
| **Ciencia de datos y Notebooks** | `Jupyter` (`jupyter-mcp-server`) | Listar notebooks, editar celdas, ejecutar código en kernels vivos y devolver gráficas `matplotlib`/tablas | Ejecución acotada al entorno virtual/kernel del proyecto |
| **GIS avanzado y análisis espacial** | `QGIS` (`qgis_mcp`) | Cargar capas vector/raster, ejecutar algoritmos de geoproceso y scripts `PyQGIS` (complemento a `IDEA-015`) | Acceso limitado a carpetas de datos geoespaciales autorizadas |
| **Automatización de flujos (*Low-Code*)** | `n8n` (MCP nativo / `n8n-mcp`) | Leer logs de ejecución, editar flujos JSON/nodos y crear nuevas automatizaciones entre servicios | Revisión previa de credenciales y webhooks externos |
| **Traducción privada offline** | `LibreTranslate` (`LibreTranslate-MCP`) | Traducir documentos, correos o respuestas en decenas de idiomas 100 % en local | Sin envío de textos privados a traductores en la nube |

## 4. Beneficios esperados

- **Privacidad total en datos sensibles:** finanzas personales, hogar conectado (IoT) y traducciones confidenciales se procesan íntegramente en infraestructura local.
- **Sinergia entre dominios:** por ejemplo, combinar `qgis_mcp` con el stack de mapas/flotas de `IDEA-015`, o `jupyter-mcp-server` con `DuckDB` de `IDEA-014`.
- **Cero sobrecarga en el núcleo de GuarIdA:** al ser servidores MCP externos opcionales, no añaden peso ni dependencias al arranque estándar de GuarIdA.

## 5. Riesgos, coste y dependencias

- **Dependencias externas por servicio:** requiere tener levantada la aplicación correspondiente (Home Assistant, Actual Budget, Blender, QGIS, n8n o LibreTranslate) para conectar su servidor MCP.
- **Seguridad física/financiera:** acciones sobre domótica o finanzas exigen perfiles de permisos estrictos y confirmación explícita (*Human-in-the-Loop*).

## 6. Alternativas o enfoques posibles

1. **Reimplementar integraciones nativas en GuarIdA para cada app:** descartado por coste de mantenimiento desproporcionado.
2. **Registro en catálogo de conectores MCP opcionales (Enfoque elegido):** GuarIdA mantiene un catálogo declarativo de servidores MCP compatibles para activarlos bajo demanda cuando el usuario ya utilice esas herramientas.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** disponer del Hub/Cliente MCP de `IDEA-014` y habilitar el registro/descubrimiento de servidores MCP externos por perfil en Fase 7/9.
- **Referencias vinculadas:**
  - Ideas relacionadas: [`IDEA-014`](IDEA-014-pack-habilidades-agente-mcp-open-source.md), [`IDEA-015`](IDEA-015-habilidades-especializadas-ciberseguridad-redes-reversing-flotas.md).
  - Módulos relacionados: `src/guarida_manager/orquestador_agentes.py`, `src/guarida_manager/mcp/server.py`.
