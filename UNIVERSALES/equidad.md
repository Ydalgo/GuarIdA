# Norma Universal: Equidad y Accesibilidad — GuarIdA

> Referencia normativa de accesibilidad, equidad y uso inclusivo, alineada con [`docs/DECISIONES/ADR-068-accesibilidad-universal-y-lectura-offline.md`](../docs/DECISIONES/ADR-068-accesibilidad-universal-y-lectura-offline.md).

## 1. Principios

- **Accesibilidad universal offline:** la interfaz web de GuarIdA debe mantener navegacion clara, contraste legible y compatibilidad con flujos de lectura local sin depender de servicios externos.
- **Equidad de hardware y conectividad:** GuarIdA esta disenado para funcionar en equipos modestos y entornos desconectados (*bunker* / offline-first), evitando exigir GPU de gama alta o conexion permanente.
- **Evaluacion sin sesgos no medidos:** cuando se comparen modelos o especialidades, se emplean benchmarks reproducibles con criterios objetivos documentados en `docs/BENCHMARKS/`.
- **Respeto a la privacidad:** los datos del usuario y documentos indexados permanecen en almacenamiento local bajo su control.
