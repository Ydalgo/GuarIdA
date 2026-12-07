# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Gestion integral de sistemas operativos, hardware, virtualizacion, copias y Active Directory
- **Identificador:** IDEA-023
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** SysAdmin / MCP (Nivel 3B)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Consolidacion del bloque SysAdmin/AD de `IDEA-015`.

**¿Qué necesidad o mejora aborda?**

Unifica administracion Windows/Linux/macOS, servicios, discos, temperaturas, redes/cortafuegos, VMs, contenedores, backups y Active Directory.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Gestion de servicios, procesos, usuarios/permisos, discos, temperaturas y diagnostico de hardware.
- Administracion de redes/firewalls, VMs (Proxmox), contenedores (Docker/Podman) y backups (Restic).
- Administracion de Active Directory y ejecucion remota via SSH/Ansible/PowerShell/WMI.

**Tecnologías y referentes Open Source asociados:** `PowerShell, Ansible, SSH, Psutil, WMI/CIM, Proxmox, Docker, Podman, Restic`.

## 4. Beneficios esperados

- Co-piloto de administracion de sistemas unificado con politicas de confirmacion humana.

## 5. Riesgos, coste y dependencias

- Alto impacto potencial en produccion; exige perfil de permisos estricto (`IDEA-043`) y modo solo lectura por defecto.

## 6. Alternativas o enfoques posibles

- 1) Scripts ad-hoc sin control. 2) Conectores MCP auditados con aprobacion humana (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Habilitar una vez operativo `IDEA-043` (motor de permisos) y `IDEA-014` (Hub MCP).
- **Referencias vinculadas:** `IDEA-014`, `IDEA-015`, `IDEA-043`
