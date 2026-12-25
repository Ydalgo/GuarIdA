# Norma Universal: Inteligencia Artificial Responsable y Segura — GuarIdA

> Referencia normativa para componentes de IA local, RAG, calibracion y agentes en **GuarIdA**, alineada con `ADR-030`, `ADR-049`, `ADR-054`, `ADR-059` y `ADR-070`.

## 1. Principios de IA en GuarIdA

- **Ejecucion local y soberania de datos:** los modelos de lenguaje y embeddings corren localmente sobre `llama.cpp`; el codigo y documentos del usuario no se envian a terceros por defecto.
- **Transparencia y calibracion empirica:** las recomendaciones de modelos y parametros se basan en mediciones reproducibles (`calibracion/`, `tuning/`) y benchmarks documentados en [`docs/BENCHMARKS/README.md`](../docs/BENCHMARKS/README.md).
- **Supervision humana para acciones criticas:** las acciones sobre el sistema operativo, herramientas externas o navegacion web requieren permisos explicitos y doble puerta (`ADR-027`, `ADR-056`, `ADR-066`).

## 2. Defensa frente a amenazas de IA

- **Prefiltro de *prompt injection* (`ADR-070`):** deteccion y contencion de instrucciones maliciosas incrustadas en datos externos o documentos RAG.
- **Segregacion de indices y defensas multiagente (`ADR-044`, `ADR-049`):** aislamiento de contextos y verificacion de entradas en wrappers CLI/MCP (`ADR-041`).
- **Bateria adversarial continua (`ADR-054`):** pruebas automatizadas de inyeccion, fuga de secretos simulados y respeto de limites (`src/guarida_manager/calibracion/evaluation/security_eval.py`).
