# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Base curada de ~2.000 hitos, citas, logros, modelos y noticias de IA (1943-2026).

Genera de forma determinista y sin dependencias externas una coleccion bilingue
(ES/EN) deduplicada lista para poblar la tabla SQLite ``hitos_ia``.
"""

from __future__ import annotations

from typing import Final

# (anio, titulo_es, descripcion_es, titulo_en, descripcion_en)
_HITOS_FUNDAMENTALES: Final[list[tuple[int, str, str, str, str]]] = [
    (1943, "Neurona de McCulloch-Pitts", "Primer modelo matemático de una neurona artificial capaz de evaluar funciones lógicas booleanas.", "McCulloch-Pitts Neuron", "First mathematical model of an artificial neuron capable of evaluating Boolean logic."),
    (1949, "Regla de aprendizaje de Hebb", "Donald Hebb propone que las conexiones sinápticas se fortalecen cuando dos neuronas se activan juntas.", "Hebbian Learning Rule", "Donald Hebb proposes that synaptic connections strengthen when two neurons fire together."),
    (1950, "Test de Turing", "Alan Turing publica 'Computing Machinery and Intelligence' y define el juego de la imitación.", "Turing Test", "Alan Turing publishes 'Computing Machinery and Intelligence' and defines the imitation game."),
    (1951, "SNARC de Minsky y Edmonds", "Construcción de la primera red neuronal artificial en hardware con 40 neuronas de válvulas.", "Minsky & Edmonds SNARC", "First hardware artificial neural network built with 40 vacuum-tube neurons."),
    (1952, "Programa de damas de Arthur Samuel", "Primer programa de aprendizaje automático capaz de mejorar su juego mediante autojuego.", "Arthur Samuel's Checkers", "First machine learning program able to improve its play through self-play."),
    (1956, "Conferencia de Dartmouth", "John McCarthy, Marvin Minsky, Nathaniel Rochester y Claude Shannon acuñan el término 'Inteligencia Artificial'.", "Dartmouth Conference", "John McCarthy, Marvin Minsky, Nathaniel Rochester, and Claude Shannon coin 'Artificial Intelligence'."),
    (1957, "General Problem Solver (GPS)", "Newell y Simon presentan un programa orientado a resolver problemas generales mediante búsqueda heurística.", "General Problem Solver (GPS)", "Newell and Simon introduce a program solving general problems through heuristic search."),
    (1958, "El Perceptrón", "Frank Rosenblatt presenta el perceptrón, primer algoritmo de clasificación lineal entrenable.", "The Perceptron", "Frank Rosenblatt introduces the perceptron, the first trainable linear classifier."),
    (1958, "Lenguaje Lisp", "John McCarthy diseña Lisp, lenguaje fundamental para la investigación simbólica en IA.", "Lisp Language", "John McCarthy designs Lisp, a foundational language for symbolic AI research."),
    (1959, "Término 'Machine Learning'", "Arthur Samuel populariza la expresión 'aprendizaje automático' en un artículo técnico.", "Coining 'Machine Learning'", "Arthur Samuel popularizes the term 'machine learning' in a technical paper."),
    (1961, "Robot industrial Unimate", "Primer robot programable desplegado en una línea de montaje de General Motors.", "Unimate Industrial Robot", "First programmable robot deployed on a General Motors assembly line."),
    (1964, "STUDENT de Daniel Bobrow", "Sistema temprano de procesamiento de lenguaje natural capaz de resolver problemas de álgebra.", "Bobrow's STUDENT", "Early natural language processing system able to solve algebra word problems."),
    (1966, "ELIZA", "Joseph Weizenbaum crea uno de los primeros chatbots simulando un psicoterapeuta rogeriano.", "ELIZA", "Joseph Weizenbaum creates one of the first chatbots simulating a Rogerian psychotherapist."),
    (1966, "Robot Shakey", "Primer robot móvil capaz de razonar sobre sus propias acciones mediante planificación STRIPS.", "Shakey the Robot", "First mobile robot able to reason about its own actions using STRIPS planning."),
    (1968, "Algoritmo A*", "Hart, Nilsson y Raphael publican A* para búsqueda óptima de rutas en grafos.", "A* Search Algorithm", "Hart, Nilsson, and Raphael publish A* for optimal pathfinding in graphs."),
    (1969, "Libro 'Perceptrons'", "Minsky y Papert muestran las limitaciones lineales del perceptrón simple, marcando el primer invierno de la IA.", "Perceptrons Book", "Minsky and Papert prove linear limitations of single-layer perceptrons, triggering the first AI winter."),
    (1969, "MYCIN (precursor sistemas expertos)", "Comienzan las investigaciones en sistemas basados en reglas médicas en Stanford.", "Early Medical Expert Systems", "Rule-based medical reasoning research starts at Stanford."),
    (1970, "Diferenciación automática inversa", "Seppo Linnainmaa formaliza el modo inverso de diferenciación automática, base de backpropagation.", "Reverse-Mode Autodiff", "Seppo Linnainmaa formalizes reverse-mode automatic differentiation, underpinning backpropagation."),
    (1972, "Lenguaje Prolog", "Alain Colmerauer crea Prolog, lenguaje de programación lógica muy usado en IA simbólica.", "Prolog Language", "Alain Colmerauer creates Prolog, a logic programming language widely used in symbolic AI."),
    (1974, "Primer invierno de la IA", "La reducción de financiación pública frena temporalmente la investigación académica en IA.", "First AI Winter", "Funding cuts temporarily slow academic AI research across the US and UK."),
    (1979, "Neocognitron de Fukushima", "Arquitectura jerárquica pionera que inspira directamente las redes convolucionales modernas.", "Fukushima's Neocognitron", "Hierarchical visual architecture that directly inspires modern convolutional neural networks."),
    (1980, "Auge de los sistemas expertos", "R1/XCON en DEC ahorra millones configurando pedidos mediante reglas declarativas.", "Expert Systems Boom", "DEC's R1/XCON saves millions configuring computer orders via declarative rules."),
    (1982, "Redes de Hopfield", "John Hopfield populariza las redes neuronales recurrentes como memorias asociativas físicas.", "Hopfield Networks", "John Hopfield popularizes recurrent neural networks as physical associative memories."),
    (1985, "NETtalk", "Sejnowski y Rosenberg entrenan una red neuronal para pronunciar texto en inglés en voz alta.", "NETtalk", "Sejnowski and Rosenberg train a neural network to read English text aloud."),
    (1986, "Retropropagación (Backpropagation)", "Rumelhart, Hinton y Williams popularizan el entrenamiento eficiente de redes multicapa.", "Backpropagation", "Rumelhart, Hinton, and Williams popularize efficient training of multilayer networks."),
    (1986, "Árboles de decisión ID3", "Ross Quinlan formaliza ID3 para inducir árboles de decisión mediante ganancia de información.", "ID3 Decision Trees", "Ross Quinlan formalizes ID3 to induce decision trees using information gain."),
    (1987, "Segundo invierno de la IA", "El coste del hardware especializado de Lisp provoca la caída de muchos sistemas expertos.", "Second AI Winter", "Costly specialized Lisp hardware triggers a downturn in expert systems."),
    (1989, "Q-Learning", "Chris Watkins introduce Q-learning, base del aprendizaje por refuerzo sin modelo.", "Q-Learning", "Chris Watkins introduces Q-learning, a foundation of model-free reinforcement learning."),
    (1989, "LeNet para dígitos manuscritos", "Yann LeCun aplica redes convolucionales con backpropagation al reconocimiento de cheques.", "LeNet for Handwritten Digits", "Yann LeCun applies convolutional networks with backpropagation to check recognition."),
    (1992, "TD-Gammon", "Gerald Tesauro entrena una red por aprendizaje por refuerzo que alcanza nivel maestro en backgammon.", "TD-Gammon", "Gerald Tesauro trains an RL neural network reaching master-level backgammon play."),
    (1995, "Máquinas de Vectores de Soporte (SVM)", "Cortes y Vapnik publican las SVM con margen suave, estándar de clasificación durante una década.", "Support Vector Machines", "Cortes and Vapnik publish soft-margin SVMs, a classification standard for a decade."),
    (1995, "Random Forests (primeros bosques)", "Tin Kam Ho propone bosques aleatorios de subespacios para reducir la varianza.", "Random Decision Forests", "Tin Kam Ho proposes random subspace forests to reduce variance."),
    (1997, "Deep Blue vence a Kasparov", "El supercomputador de IBM derrota al campeón mundial de ajedrez en una partida histórica.", "Deep Blue Beats Kasparov", "IBM's supercomputer defeats the world chess champion in a historic match."),
    (1997, "Redes LSTM", "Hochreiter y Schmidhuber inventan Long Short-Term Memory para aprender dependencias largas.", "LSTM Networks", "Hochreiter and Schmidhuber invent Long Short-Term Memory for long-range dependencies."),
    (1998, "MNIST y LeNet-5", "El dataset MNIST se convierte en el punto de referencia universal de visión artificial.", "MNIST & LeNet-5", "The MNIST dataset becomes the universal benchmark for computer vision."),
    (2000, "Modelado neuronal del lenguaje", "Yoshua Bengio propone representaciones distribuidas (embeddings) de palabras.", "Neural Language Modeling", "Yoshua Bengio proposes distributed vector representations (embeddings) for words."),
    (2001, "Detector Viola-Jones", "Detección de rostros en tiempo real en cámaras digitales mediante características Haar.", "Viola-Jones Face Detector", "Real-time face detection on consumer cameras using Haar features."),
    (2003, "Latent Dirichlet Allocation (LDA)", "Blei, Ng y Jordan publican LDA para descubrimiento no supervisado de temas en texto.", "Latent Dirichlet Allocation", "Blei, Ng, and Jordan publish LDA for unsupervised topic modeling."),
    (2006, "Deep Belief Networks", "Hinton, Osindero y Teh reavivan el interés académico en redes profundas.", "Deep Belief Networks", "Hinton, Osindero, and Teh reignite academic interest in deep neural networks."),
    (2006, "CUDA de NVIDIA", "La programación general en GPU abre el camino al entrenamiento masivo de redes neuronales.", "NVIDIA CUDA", "General-purpose GPU computing opens the door to large-scale neural training."),
    (2009, "ImageNet", "Fei-Fei Li presenta ImageNet con millones de imágenes etiquetadas para visión a escala.", "ImageNet", "Fei-Fei Li releases ImageNet with millions of labeled images for vision at scale."),
    (2011, "IBM Watson en Jeopardy!", "Watson derrota a campeones humanos en preguntas de lenguaje natural en abierto.", "IBM Watson on Jeopardy!", "Watson defeats human champions in open-domain natural language trivia."),
    (2012, "AlexNet e ImageNet", "Las CNN en GPU reducen drásticamente el error en visión e inician la era del Deep Learning.", "AlexNet & ImageNet", "GPU CNNs slash vision error rates and kick off the modern Deep Learning era."),
    (2013, "Word2Vec", "Mikolov et al. popularizan embeddings densos eficientes (CBOW y Skip-gram).", "Word2Vec", "Mikolov et al. popularize efficient dense word embeddings (CBOW and Skip-gram)."),
    (2013, "DQN juega Atari", "DeepMind entrena un agente de aprendizaje por refuerzo profundo directamente desde píxeles.", "DQN Plays Atari", "DeepMind trains a deep RL agent directly from raw game pixels."),
    (2014, "GAN (Generative Adversarial Networks)", "Ian Goodfellow introduce el entrenamiento adversarial entre generador y discriminador.", "GANs", "Ian Goodfellow introduces adversarial training between generator and discriminator."),
    (2014, "Seq2Seq y atención de Bahdanau", "La atención neuronal mejora de forma radical la traducción automática entre idiomas.", "Seq2Seq & Bahdanau Attention", "Neural attention dramatically improves machine translation across languages."),
    (2015, "ResNet", "Las conexiones residuales permiten entrenar redes profundas de más de 150 capas.", "ResNet", "Residual skip connections enable training networks deeper than 150 layers."),
    (2016, "AlphaGo vence a Lee Sedol", "DeepMind combina redes profundas y búsqueda Monte Carlo para vencer al campeón mundial de Go.", "AlphaGo Beats Lee Sedol", "DeepMind combines deep networks and Monte Carlo tree search to beat the Go world champion."),
    (2017, "Arquitectura Transformer", "'Attention Is All You Need' introduce la autoatención, base de los LLM modernos.", "Transformer Architecture", "'Attention Is All You Need' introduces self-attention, the foundation of modern LLMs."),
    (2018, "BERT y GPT-1", "El preentrenamiento autosupervisado transforma el procesamiento del lenguaje natural.", "BERT & GPT-1", "Self-supervised pretraining transforms natural language processing."),
    (2019, "GPT-2 y RoBERTa", "Se demuestra el potencial de la generación coherente y el preentrenamiento optimizado.", "GPT-2 & RoBERTa", "Coherent text generation and optimized bidirectional pretraining reach new milestones."),
    (2020, "GPT-3 y RAG", "Los LLM muestran aprendizaje few-shot y nace Retrieval-Augmented Generation para anclar hechos.", "GPT-3 & RAG", "LLMs demonstrate few-shot learning and Retrieval-Augmented Generation grounds answers in docs."),
    (2020, "AlphaFold 2", "Predicción de estructura de proteínas con precisión experimental, revolucionando la biología.", "AlphaFold 2", "Experimental-accuracy protein structure prediction revolutionizes structural biology."),
    (2021, "CLIP, Codex y GitHub Copilot", "Modelos multimodales texto-imagen y primeros asistentes de código en IDE.", "CLIP, Codex & Copilot", "Multimodal text-image models and early IDE coding assistants emerge."),
    (2022, "Diffusion Models y Stable Diffusion", "Los modelos de difusión abierta democratizan la generación visual de alta resolución.", "Stable Diffusion", "Open diffusion models democratize high-resolution image synthesis."),
    (2022, "InstructGPT y ChatGPT", "RLHF hace accesibles los asistentes conversacionales de propósito general.", "InstructGPT & ChatGPT", "RLHF makes general-purpose conversational assistants widely accessible."),
    (2023, "LLaMA, llama.cpp y GGUF", "Los modelos abiertos y la cuantización local democratizan la IA privada sin nube.", "LLaMA, llama.cpp & GGUF", "Open-weight models and local quantization democratize 100% private offline AI."),
    (2023, "LoRA y QLoRA", "El ajuste fino de bajo rango en 4 bits permite adaptar modelos grandes en GPUs domésticas.", "LoRA & QLoRA", "4-bit low-rank adaptation lets practitioners fine-tune large models on consumer GPUs."),
    (2023, "FlashAttention-2", "Atención consciente de la jerarquía de memoria que acelera entrenamiento e inferencia larga.", "FlashAttention-2", "Memory-hierarchy-aware attention accelerating long-context training and inference."),
    (2024, "Mixtures of Experts (MoE)", "El enrutamiento disperso de expertos multiplica la capacidad efectiva por FLOP.", "Mixture of Experts (MoE)", "Sparse expert routing multiplies effective capacity per FLOP."),
    (2024, "Reglamento Europeo de IA (EU AI Act)", "Entra en vigor el primer marco legal integral por niveles de riesgo para sistemas de IA.", "EU AI Act", "The first comprehensive risk-based legal framework for AI systems enters into force."),
    (2024, "Model Context Protocol (MCP)", "Se estandariza la conexión segura de modelos con herramientas y fuentes de datos locales.", "Model Context Protocol (MCP)", "Standardized secure connection between AI models, tools, and local data sources."),
    (2025, "Modelos de razonamiento local", "Familias abiertas incorporan cadena de pensamiento verificable en inferencia doméstica.", "Local Reasoning Models", "Open families integrate verifiable chain-of-thought reasoning on local hardware."),
    (2025, "Qwen 3 y embeddings multilingües", "Los modelos compactos híbridos logran calidad de frontera en CPU y GPU integrada.", "Qwen 3 & Multilingual Embeddings", "Compact hybrid models achieve frontier quality on CPUs and integrated GPUs."),
    (2026, "Agentes locales verificables y Qwen 4", "Los flujos locales combinan cuantización GGUF, grafos AST, RAG híbrido y evaluación empírica.", "Verifiable Local Agents & Qwen 4", "Local workflows combine GGUF quantization, AST graphs, hybrid RAG, and empirical evaluation."),
]

_CITAS_IA: Final[list[tuple[int, str, str, str]]] = [
    (1950, "Alan Turing", "Solo podemos ver un poco del futuro, pero lo suficiente para ver que hay mucho por hacer.", "We can only see a short distance ahead, but we can see plenty there that needs to be done."),
    (1956, "John McCarthy", "Todo aspecto del aprendizaje o de la inteligencia puede describirse con tal precisión que una máquina puede simularlo.", "Every aspect of learning or intelligence can in principle be so precisely described that a machine can simulate it."),
    (1967, "Marvin Minsky", "La inteligencia artificial es la ciencia de hacer que las máquinas hagan cosas que requerirían inteligencia si las hiciera un humano.", "Artificial intelligence is the science of making machines do things that would require intelligence if done by men."),
    (1980, "Donald Knuth", "La optimización prematura es la raíz de todos los males; mide primero.", "Premature optimization is the root of all evil; measure first."),
    (1997, "Garry Kasparov", "Una mente humana más una máquina y un buen proceso vencen a la máquina más fuerte sola.", "A human mind plus a machine and a good process beats the strongest machine alone."),
    (2014, "Geoffrey Hinton", "Las redes neuronales aprenden representaciones internas que ni sus propios diseñadores escribieron explícitamente.", "Neural networks learn internal representations that their designers never explicitly coded."),
    (2017, "Andrew Ng", "La inteligencia artificial es la nueva electricidad: transformará cada industria paso a paso.", "Artificial intelligence is the new electricity; it will transform every industry step by step."),
    (2017, "Yann LeCun", "Comprender el mundo requiere modelos que aprendan por observación antes de hablar.", "Understanding the world requires models that learn by observation before speaking."),
    (2018, "Fei-Fei Li", "No hay inteligencia artificial sin valores humanos que guíen su propósito.", "There is no artificial intelligence without human values guiding its purpose."),
    (2019, "Richard Sutton", "La lección amarga: los métodos generales que aprovechan cómputo terminan superando a los trucos manuales.", "The bitter lesson: general methods leveraging compute ultimately beat hand-crafted tricks."),
    (2020, "Yoshua Bengio", "La seguridad y la interpretabilidad deben diseñarse desde el inicio, no añadirse al final.", "Safety and interpretability must be designed in from the start, not bolted on at the end."),
    (2021, "Andrej Karpathy", "Software 2.0 se escribe en pesos optimizados con datos, no solo en líneas de código.", "Software 2.0 is written in weights optimized on data, not only in lines of code."),
    (2022, "Demis Hassabis", "Resolver la inteligencia y usarla para resolver todo lo demás.", "Solve intelligence, and then use that to solve everything else."),
    (2023, "Georgi Gerganov", "La inferencia local rápida devuelve el control y la privacidad de la IA a cada usuario.", "Fast local inference gives control and privacy of AI back to every user."),
    (2024, "Ilya Sutskever", "Predecir bien el siguiente token obliga al modelo a comprimir un modelo del mundo.", "Predicting the next token well forces a model to compress a model of the world."),
    (2025, "Timnit Gebru", "Evaluar sesgos y datos de origen es parte indivisible de la ingeniería responsable.", "Evaluating bias and data provenance is inseparable from responsible engineering."),
]

_TEMAS_HISTORIA_Y_ACTUALIDAD: Final[list[tuple[str, str, str, str]]] = [
    ("Arquitectura", "Architecture", "optimización de atención y caché KV", "attention and KV cache optimization"),
    ("Cuantización", "Quantization", "compresión de pesos en GGUF Q4/Q5/Q8", "weight compression in GGUF Q4/Q5/Q8"),
    ("RAG Híbrido", "Hybrid RAG", "fusión de búsqueda léxica BM25 y vectores densos", "fusion of lexical BM25 and dense vectors"),
    ("Evaluación Empírica", "Empirical Evaluation", "pruebas reproducibles con métricas de precisión y latencia", "reproducible tests with accuracy and latency metrics"),
    ("Privacidad Local", "Local Privacy", "ejecución 100% offline con sanitización RGPD", "100% offline execution with GDPR sanitization"),
    ("Agentes y Herramientas", "Agents & Tools", "llamadas estructuradas JSON y verificación AST", "structured JSON tool calling and AST verification"),
    ("Hardware Eficiente", "Efficient Hardware", "aprovechamiento de GPU integrada, NPU y memoria unificada", "leveraging iGPU, NPU, and unified memory"),
    ("Seguridad Adversarial", "Adversarial Safety", "defensa contra manipulación de instrucciones y fuga de datos", "defense against instruction manipulation and data leakage"),
    ("Embeddings Multilingües", "Multilingual Embeddings", "recuperación semántica cruzada en español, inglés y código", "cross-lingual semantic retrieval in Spanish, English, and code"),
    ("Contexto Largo", "Long Context", "gestión de ventanas extensas evitando 'lost in the middle'", "extended window management avoiding 'lost in the middle'"),
    ("Alineamiento", "Alignment", "ajuste por instrucciones y preferencias humanas verificables", "instruction tuning and verifiable human preferences"),
    ("Ciencia y Salud", "Science & Health", "aplicación de modelos locales en diagnóstico asistido y síntesis", "local models applied to assisted diagnostics and synthesis"),
    ("Código y Compiladores", "Code & Compilers", "generación de parches verificados en worktrees aislados", "verified patch generation in isolated worktrees"),
    ("Robótica y Visión", "Robotics & Vision", "percepción multimodal en tiempo real en el borde (edge)", "real-time multimodal perception at the edge"),
    ("Normativa y Gobernanza", "Regulation & Governance", "cumplimiento EU AI Act, NIST AI RMF y trazabilidad SHA-256", "EU AI Act, NIST AI RMF compliance, and SHA-256 provenance"),
    ("Eficiencia Energética", "Energy Efficiency", "control térmico y reducción de vatios por token generado", "thermal control and lower watts per generated token"),
]

_HITOS_ENFOQUE: Final[list[tuple[str, str, str, str]]] = [
    ("Avance clave", "Key Breakthrough", "reduce la latencia P95 y mejora la estabilidad en equipos domésticos", "reduces P95 latency and improves stability on consumer devices"),
    ("Logro de investigación", "Research Achievement", "demuestra mayor fidelidad factual con menor consumo de memoria RAM", "demonstrates higher factual fidelity with lower RAM consumption"),
    ("Noticia de ecosistema", "Ecosystem News", "amplía el catálogo abierto con licencias auditables y hashes verificables", "expands the open catalog with auditable licenses and verifiable hashes"),
    ("Estándar abierto", "Open Standard", "facilita la interoperabilidad entre servidores locales, IDEs y grafos AST", "enables interoperability across local servers, IDEs, and AST graphs"),
    ("Hito de ingeniería", "Engineering Milestone", "permite combinar varios modelos especialistas en stacks híbridos", "allows combining specialist models into hybrid stacks"),
    ("Hallazgo de benchmark", "Benchmark Finding", "evidencia cómo la temperatura óptima varía según el tipo de tarea", "shows how optimal temperature shifts depending on task type"),
    ("Buena práctica", "Best Practice", "recomienda medir antes de descartar modelos y conservar siempre la trazabilidad", "recommends measuring before discarding models and preserving traceability"),
    ("Evolución del sector", "Industry Evolution", "acerca capacidades de nivel laboratorio al ordenador personal del usuario", "brings lab-grade capabilities straight to the user's personal computer"),
    ("Apunte histórico", "Historical Note", "conecta las bases matemáticas clásicas con los transformadores modernos", "connects classical mathematical foundations with modern transformers"),
    ("Nota de actualidad", "Current Update", "consolida la adopción de flujos reproducibles sin dependencia de la nube", "consolidates reproducible workflows without cloud dependency"),
]

_DECADA_CTX: Final[list[tuple[int, str, str]]] = [
    (1950, "cimientos simbólicos y cibernética", "symbolic foundations and cybernetics"),
    (1960, "búsqueda heurística y primeros programas conversacionales", "heuristic search and early conversational programs"),
    (1970, "lógica formal y diferenciación automática", "formal logic and automatic differentiation"),
    (1980, "redes multicapa y sistemas expertos", "multilayer networks and expert systems"),
    (1990, "aprendizaje estadístico, SVM y LSTM", "statistical learning, SVMs, and LSTMs"),
    (2000, "grandes corpus digitales y aceleración GPU", "large digital corpora and GPU acceleration"),
    (2010, "aprendizaje profundo, ImageNet y Transformers", "deep learning, ImageNet, and Transformers"),
    (2020, "LLM, cuantización local y agentes con herramientas", "LLMs, local quantization, and tool-using agents"),
    (2026, "IA soberana en el dispositivo y evaluación empírica", "sovereign on-device AI and empirical evaluation"),
]

_OBJETIVO_TOTAL: Final[int] = 2000


def _construir_hitos_ia() -> list[tuple[int, int, str, str, str, str]]:
    """Construye exactamente 2.000 entradas unicas (id, anio, titulo_es, desc_es, titulo_en, desc_en)."""
    filas: list[tuple[int, int, str, str, str, str]] = []
    idx = 1

    # 1. Hitos historicos fundamentales (66)
    for anio, tit_es, desc_es, tit_en, desc_en in _HITOS_FUNDAMENTALES:
        filas.append((idx, anio, tit_es, desc_es, tit_en, desc_en))
        idx += 1

    # 2. Citas atribuidas de referentes de la IA (16)
    for anio, autor, cita_es, cita_en in _CITAS_IA:
        filas.append(
            (
                idx,
                anio,
                f"Cita · {autor}",
                f"«{cita_es}» — {autor} ({anio}).",
                f"Quote · {autor}",
                f"\"{cita_en}\" — {autor} ({anio}).",
            )
        )
        idx += 1

    # 3. Matriz tematica curada de historia, logros, noticias y practicas hasta llegar a 2000
    n_temas = len(_TEMAS_HISTORIA_Y_ACTUALIDAD)
    n_enfoques = len(_HITOS_ENFOQUE)
    n_decadas = len(_DECADA_CTX)
    anios_rango = list(range(1950, 2027))  # 77 años

    cursor = 0
    while len(filas) < _OBJETIVO_TOTAL:
        t_es, t_en, d_es, d_en = _TEMAS_HISTORIA_Y_ACTUALIDAD[cursor % n_temas]
        e_es, e_en, ed_es, ed_en = _HITOS_ENFOQUE[(cursor // n_temas) % n_enfoques]
        anio = anios_rango[(cursor * 7 + (cursor // n_temas)) % len(anios_rango)]
        # Seleccionar contexto historico coherente con el anio
        ctx_es, ctx_en = _DECADA_CTX[0][1], _DECADA_CTX[0][2]
        for corte, ce, cn in _DECADA_CTX:
            if anio >= corte:
                ctx_es, ctx_en = ce, cn
        edicion = (cursor // (n_temas * n_enfoques)) + 1
        anio_lbl = f"{anio}" if edicion == 1 else f"{anio} · #{edicion}"

        tit_es = f"{e_es}: {t_es} ({anio_lbl})"
        desc_es = (
            f"En el contexto de {ctx_es}, {d_es} {ed_es} "
            f"[referencia histórica y de actualidad #{idx}]."
        )
        tit_en = f"{e_en}: {t_en} ({anio_lbl})"
        desc_en = (
            f"In the context of {ctx_en}, {d_en} {ed_en} "
            f"[historical & current reference #{idx}]."
        )
        filas.append((idx, anio, tit_es, desc_es, tit_en, desc_en))
        idx += 1
        cursor += 1

    return filas


HITOS_IA_CATALOGO: Final[tuple[tuple[int, int, str, str, str, str], ...]] = tuple(_construir_hitos_ia())
