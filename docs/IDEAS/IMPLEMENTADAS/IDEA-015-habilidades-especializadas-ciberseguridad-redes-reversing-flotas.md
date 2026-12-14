# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Pack de habilidades especializadas para agentes: Ciberseguridad defensiva/DFIR, Redes y Active Directory, Generación de ficheros, Ingeniería Inversa/Malware, Sandboxing y Mapas/Flotas/Rutas
- **Identificador:** IDEA-015
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Media
- **Área del sistema afectada:** Orquestador de Agentes (`orquestador_agentes.py`), Cliente/Hub MCP (`mcp/`), Seguridad y Búnker (`security/`), Contenedores/VMs auxiliares

## 2. Origen y motivación

**¿De dónde surge la idea?**

Extensión de `IDEA-014` solicitada por el usuario para cubrir dominios técnicos avanzados (operaciones de seguridad defensiva, administración de sistemas/redes/AD, ingeniería inversa de malware, generación universal de ficheros y logística geoespacial/control de flotas) manteniendo el principio de **soberanía local y software open source**.

**¿Qué necesidad o mejora aborda?**

Los perfiles generales de desarrollo no cubren flujos especializados como triaje de incidentes SOC/DFIR, auditoría de rutas de ataque en Active Directory, decompilación asistida de binarios sospechosos en laboratorio aislado, generación de documentos ofimáticos/PDFs/diagramas o cálculo de matrices de distancia, telemetría GPS y optimización de rutas (VRP) sin depender de APIs comerciales.

## 3. Descripción de la propuesta

Incorporar módulos conectables vía **MCP / SDK local** bajo perfiles dedicados (*SecOps/DFIR*, *SysAdmin/NetOps*, *Malware Lab*, *Geo/Flotas*), cada uno apoyado en referentes open source probados:

### A. Ciberseguridad defensiva, rastreo forense y reporte
> **Límite legal y técnico:** Se excluye explícitamente cualquier automatización de contraataque ofensivo (*hack-back*) por riesgos legales y de atribución sobre terceros comprometidos; el alcance es **defensa activa, contención, trazabilidad forense de IOCs (OSINT defensivo) y reporte formal**.

- **SIEM / XDR:** `Wazuh` (`mcp-server-wazuh`) para consultar alertas, integridad de archivos (FIM) y cumplimiento CIS.
- **DFIR y caza de amenazas:** `Velociraptor` (consultas VQL en *endpoints* para procesos, red y artefactos).
- **Inteligencia de amenazas y reporte:** `MISP` / `OpenCTI` (correlación de IOCs y MITRE ATT&CK), `YARA` + `Sigma` (reglas) y `TheHive` (gestión de incidentes y reportes).

### B. Gestión de redes, administración de SO (local/remoto) y Active Directory
- **Redes:** `Nmap` (`mcp-for-security`) + `tshark` (análisis de `.pcap`) + `Netmiko`/`NAPALM` (configuración de switches/routers).
- **Administración SO local/remoto:** `Ansible` (playbooks declarativos vía SSH/WinRM con `Paramiko`/`pywinrm`) bajo aprobación humana obligatoria.
- **Active Directory:** `BloodHound` (análisis defensivo de rutas de privilegio en AD) + `ldap3` en modo **solo lectura** por defecto para auditar cuentas, grupos y ACLs.

### C. Creación de cualquier tipo de fichero
- **Ofimática y PDF editorial:** `python-docx` (`.docx`), `openpyxl` (`.xlsx`), `python-pptx` (`.pptx`), `Pandoc` + `Typst`/`WeasyPrint` (`.pdf`), `Jinja2` (plantillas).
- **Diagramas e imágenes:** `Mermaid CLI` / `D2` (SVG/PNG), `Pillow` / `CairoSVG`.

### D. Decompilación e ingeniería inversa (análisis de malware)
- **Decompiladores MCP:** `Ghidra` (`GhidraMCP` / `pyghidra-mcp`) y `radare2` (`r2mcp` + `r2ghidra`).
- **Triaje estático y suite agregada:** `Mandiant CAPA` (capacidades), `FLOSS` (strings ofuscados), `LIEF` y `Reversecore_MCP`.
- **Ecosistemas específicos:** `ILSpy` / `dnSpyEx` (.NET) y `jadx` (Android APK).

### E. Sandboxing (código y detonación de malware)
- **Código del agente:** `Microsandbox` (`msb`) o `Docker` sin red ni volúmenes del host.
- **Detonación de malware:** `CAPEv2` sobre VMs desechables (`KVM/QEMU` o `Hyper-V` + `FLARE-VM` + `INetSim` sin salida real a internet).

### F. Mapas, control de flotas y optimización de rutas
- **Telemetría GPS y geofencing:** `Traccar` (servidor open source con API REST/webhooks y soporte multi-protocolo).
- **Geocodificación local:** `Nominatim` (OpenStreetMap + PostGIS) para convertir direcciones y coordenadas.
- **Motor de enrutamiento y matrices:** `OSRM` (velocidad máxima), `Valhalla` (camiones/restricciones/isócronas) o `GraphHopper` (costes personalizados).
- **Solver VRP / optimización de flotas:** `VROOM` o `Google OR-Tools` (ventanas horarias, capacidades, múltiples depósitos).

## 4. Beneficios esperados

- **Cobertura end-to-end 100 % autoalojada:** sustituye plataformas SaaS costosas (Google Maps Fleet Engine, análisis de malware en la nube, SIEM externos) por servicios locales o privados.
- **Seguridad por aislamiento de perfil:** cada capacidad pesada vive en su propio contenedor/VM o servidor MCP de solo lectura hasta que el usuario autorice acciones de escritura.
- **Reutilización con modelos locales:** combinado con `Qwen3-Coder` o modelos de razonamiento en GuarIdA, los datos sensibles (capturas de red, muestras de malware, rutas de clientes o directorios AD) nunca salen de la infraestructura propia.

## 5. Riesgos, coste y dependencias

- **Alto consumo de recursos en stacks completos:** `Nominatim`/`OSRM`/`Valhalla` (extractos OSM regionales 8–16 GB RAM) y `CAPEv2`/VMs de malware requieren hardware dedicado o despliegue en servidor/Docker externo conectado por MCP.
- **Riesgo operativo elevado:** herramientas de red (`Nmap`), remediación (`Ansible`), AD o detonación de malware exigen segmentación estricta de red, credenciales de mínimo privilegio y *Human-in-the-Loop* obligatorio.
- **Complejidad de mantenimiento:** mantener múltiples servicios Docker/VMs opcionales fuera del núcleo ligero de GuarIdA (`runtime/python/`).

## 6. Alternativas o enfoques posibles

1. **Integrar todo dentro del proceso Python de GuarIdA:** inviable para motores C++/Java/VMs como Ghidra, CAPEv2, OSRM, Traccar o Wazuh.
2. **Conector MCP modular por perfil (Enfoque elegido):** GuarIdA solo añade conectores cliente MCP ligeros y wrappers de creación de ficheros en Python, dejando los servicios pesados (Wazuh, GhidraMCP, CAPEv2, Traccar+OSRM+VROOM) como despliegues externos opcionales en Docker/VM que se conectan bajo demanda.

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:**
  1. Contar con el Hub/Cliente MCP base de `IDEA-014` operativo en `orquestador_agentes.py`.
  2. Seleccionar el primer perfil vertical a pilotar (p. ej. **Generación de ficheros** en Python puro, o **Geo/Flotas** con `OR-Tools` + `OSRM`/`Traccar`, o **Malware Lab** con `GhidraMCP`/`r2mcp`).
  3. Documentar en ADR dedicado la política de aislamiento de red y confirmación humana por perfil.
- **Referencias vinculadas:**
  - Ideas relacionadas: [`IDEA-013`](IDEA-013-navegacion-web-playwright-mcp.md), [`IDEA-014`](IDEA-014-pack-habilidades-agente-mcp-open-source.md).
  - Módulos relacionados: `src/guarida_manager/orquestador_agentes.py`, `src/guarida_manager/mcp/server.py`, `src/guarida_manager/security/sanitizer.py`.
