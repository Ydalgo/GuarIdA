# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Atencion al cliente multicanal, telefonia VoIP local, chatbots RAG y escalado humano
- **Identificador:** IDEA-037
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Conversacional / Soporte (Nivel 3B)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Aplicacion practica de voz local (`IDEA-014`/`017`) y RAG (`proyectos.py`).

**¿Qué necesidad o mejora aborda?**

Habilita asistentes telefonicos o de chat especializados en soporte, clasificacion de incidencias, presupuestos y escalado fluido a personas.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Atencion telefonica/chat multilingue conectada a RAG, clasificacion de solicitudes y presupuestos.
- Gestion de incidencias/reclamaciones, seguimiento de clientes y escalado obligatorio a humanos.

**Tecnologías y referentes Open Source asociados:** `Asterisk, FreePBX, Rasa, LiveKit, Whisper, Piper`.

## 4. Beneficios esperados

- Soporte 24/7 privado para negocios sin enviar datos de clientes a terceros.

## 5. Riesgos, coste y dependencias

- Latencia en tiempo real para VoIP exige hardware adecuado o modelos rapidos (`IDEA-045`).

## 6. Alternativas o enfoques posibles

- 1) Solo chat web manual en Fase 9. 2) Pasarela SIP/LiveKit/Rasa conectada a GuarIdA (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Abordar tras consolidar voz local (`IDEA-014`) y enrutamiento de modelos (`IDEA-045`).
- **Referencias vinculadas:** `IDEA-014`, `IDEA-017`, `IDEA-045`
