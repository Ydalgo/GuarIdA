# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Automatizacion nativa de escritorio Windows/Linux, UI Automation, portapapeles y ofimatica
- **Identificador:** IDEA-027
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Automatizacion / GUI (Nivel 3A)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Ampliacion del bloque Computer Use de `IDEA-014`.

**¿Qué necesidad o mejora aborda?**

Complementa la vision de pantalla con automatizacion nativa por arbol de accesibilidad (UIA), manipulacion de ventanas, portapapeles, flujos programados y ofimatica.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Control de interfaces Windows/Linux, teclado/raton, ventanas y portapapeles.
- Automatizacion de hojas de calculo, documentos, archivos, correo y flujos programados.

**Tecnologías y referentes Open Source asociados:** `PyAutoGUI, AutoHotkey, pywinauto, UI Automation, LibreOffice UNO`.

## 4. Beneficios esperados

- Automatizacion determinista y mucho mas rapida que depender solo de capturas de pantalla.

## 5. Riesgos, coste y dependencias

- Riesgo de interferencia con la sesion activa del usuario; requiere pausa/abortado rapido y permisos.

## 6. Alternativas o enfoques posibles

- 1) Solo vision VLM + clics. 2) Hibrido UI Automation (`pywinauto`) + respaldo visual `OmniParser` (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Implementar bajo `IDEA-043` (confirmacion en acciones destructivas) y `IDEA-044` (triggers).
- **Referencias vinculadas:** `IDEA-014`, `IDEA-043`, `IDEA-044`
