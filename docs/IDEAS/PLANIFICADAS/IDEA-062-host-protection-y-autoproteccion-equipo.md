# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Host Protection: Supervision del sistema operativo anfitrion y autoproteccion de GuarIdA
- **Identificador:** IDEA-062
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Alta
- **Área del sistema afectada:** Seguridad / Host (Windows & Linux)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Fase 3 del pilar de seguridad (proteccion del equipo y del propio GuarIdA).

**¿Qué necesidad o mejora aborda?**

Complementa (sin sustituir) a Windows Defender o SELinux para vigilar integridad del nucleo de GuarIdA, cambios en politicas, procesos anomalos y conexiones inesperadas.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Integracion opcional con Wazuh, Velociraptor, Falco, ClamAV y CrowdSec.
- Vigilancia de archivos del nucleo de GuarIdA, modificaciones de politicas, servicios desconocidos y conexiones salientes.
- Ejecucion de GuarIdA sin privilegios de administrador/root; operaciones privilegiadas delegadas a servicio independiente.
- Boton de emergencia externo (kill-switch) para detener procesos y revocar accesos sin depender del modelo.

**Tecnologías y referentes asociados:** `Wazuh, Velociraptor, Falco, ClamAV, CrowdSec, Windows Defender, SELinux/Podman rootless`.

## 4. Beneficios esperados

- Proteccion multicapa del ordenador frente a ransomware, rootkits y abuso de procesos.

## 5. Riesgos, coste y dependencias

- Despliegue de agentes EDR/SIEM pesados en equipos domesticos; ofrecer modo ligero nativo + conectores opcionales.

## 6. Alternativas o enfoques posibles

- 1) Depender solo del antivirus del SO. 2) Vigilancia ligera integrada + conectores Wazuh/Velociraptor/ClamAV (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Abordar en Fase 3 tras consolidar `IDEA-061` (Security Core) e `IDEA-063`.
- **Referencias vinculadas:** `IDEA-015`, `IDEA-061`, `IDEA-067`
