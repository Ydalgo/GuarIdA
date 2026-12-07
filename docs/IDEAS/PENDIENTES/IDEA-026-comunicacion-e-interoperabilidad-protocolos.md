# FICHA DE IDEA / FUNCIONALIDAD FUTURA

## 1. Identificación de la idea

- **Título:** Comunicacion e interoperabilidad multi-protocolo (REST, GraphQL, MQTT, Kafka, OPC UA, Serie/BLE)
- **Identificador:** IDEA-026
- **Fecha de propuesta:** 2026-12-05
- **Estado:** Pendiente
- **Prioridad estimada:** Baja
- **Área del sistema afectada:** Conectividad / MCP (Nivel 3B)

## 2. Origen y motivación

**¿De dónde surge la idea?**

Necesidad de conectar agentes locales con APIs empresariales, colas de mensajes y hardware industrial.

**¿Qué necesidad o mejora aborda?**

Permite que el agente interactue con servicios REST/GraphQL/SOAP, colas MQTT/AMQP/Kafka, entornos industriales OPC UA y dispositivos Bluetooth/serie.

## 3. Descripción de la propuesta

Capacidades principales contempladas en esta ficha:

- Clientes y pasarelas para REST, GraphQL, SOAP, Webhooks, MQTT, AMQP, Kafka y OPC UA.
- Comunicacion con dispositivos Bluetooth/serie e integracion con apps de escritorio.
- Gestion de certificados, autenticacion e intercambio en formatos estandar.

**Tecnologías y referentes Open Source asociados:** `FastAPI, Paho MQTT, RabbitMQ, Apache Kafka, Node-RED`.

## 4. Beneficios esperados

- Interoperabilidad universal entre software heredado, servicios web e industria/IoT.

## 5. Riesgos, coste y dependencias

- Superficie de red amplia; requiere listas blancas de endpoints y certificados gestionados por `IDEA-029`.

## 6. Alternativas o enfoques posibles

- 1) Solo HTTP basico. 2) Pasarela modular via Node-RED/FastAPI + MCP (elegido).

## 7. Criterio de activación o cierre

- **Condiciones para pasar a planificación / implementación:** Activar segun necesidad de proyecto una vez operativo el Hub MCP (`IDEA-014`).
- **Referencias vinculadas:** `IDEA-014`, `IDEA-016`, `IDEA-029`
