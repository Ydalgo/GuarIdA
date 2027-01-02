/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Exportador offline (CSV, XLS SpreadsheetML y ODS OpenDocument) para tablas de Fase 2. */
(function (global) {
  "use strict";

  const COLS_GENERATIVOS = [
    ["nombre del modelo", "Identificador único del modelo en GuarIdA", (m) => m.id ?? ""],
    ["tamaño del fichero", "Tamaño del archivo del modelo en disco (GB)", (m) => _num(m.tamano_gb, 2)],
    ["tamaño mínimo en VRAM", "VRAM mínima estimada o medida para cargar el modelo (MB)", (m) => _vramMin(m)],
    ["tamaño pico en VRAM", "Pico máximo de VRAM/GTT medido durante inferencia (MB)", (m) => _vramPico(m)],
    ["Score", "Nota global ponderada: 75 % pruebas técnicas + 25 % pruebas creativas (los indicadores clave ya cuentan dentro)", (m) => _num(m.evaluacion_v2?.score_global_v2, 1)],
    ["Modo Evidencia", "Profundidad de la prueba: certificacion_completa (k=3, 10 niveles × 3 variantes) o escalera_adaptativa (k=2, cribado rápido)", (m) => m.evaluacion_v2?.modo_evidencia || m.afinamiento?.precision_desglose?.modo_evidencia || ""],
    ["Seguridad", "Capacidad para detectar vulnerabilidades, fugas y engaños (prueba Revisor, %)", (m) => _esp(m, "seguridad_revisor")],
    ["CAM Hold-out", "Nota del examen sorpresa con preguntas nuevas para confirmar la temperatura óptima (≥50 % validado, %)", (m) => _num(m.evaluacion_v2?.cam?.holdout_score_fiable, 1)],
    ["Consistencia", "Estabilidad real acertando en varias variantes distintas de cada nivel sin aciertos por suerte (%)", (m) => _num(m.afinamiento?.precision_desglose?.consistencia_media_pct, 1)],
    ["RAM pico (MB)", "Memoria RAM máxima real consumida en tu ordenador por el proceso de inferencia (MiB)", (m) => _numPos(m.afinamiento?.precision_desglose?.ram_pico_mb, 1)],
    ["Ctx útil (tok)", "Longitud de texto largo que el modelo aprovecha de verdad sin despistarse (tokens aproximados)", (m) => _numPos(m.afinamiento?.precision_desglose?.contexto_efectivo_tokens, 0)],
    ["Tiempo de inicio", "Espera inicial real hasta la primera palabra (TTFT P95 medido por el motor, ms)", (m) => _tiempoInicio(m)],
    ["Velocidad media", "Velocidad media escribiendo respuestas (tokens por segundo; ~15–20 tok/s es cómodo)", (m) => _numPos(m.afinamiento?.tok_s_medido, 2)],
    ["Media v2", "Media fiable global de las especialidades evaluadas (%)", (m) => _num(m.afinamiento?.precision_pct, 1)],
    ["JSON Estricto", "Resumen de las 16 Técnicas: fiabilidad devolviendo datos JSON limpios y llamadas a herramientas (%)", (m) => _num(m.afinamiento?.precision_desglose?.json_pct, 1)],
    ["Código (Tests)", "Resumen de las 16 Técnicas: código Python comprobado con tests reales en entorno aislado (%)", (m) => _num(m.afinamiento?.precision_desglose?.codigo_pct ?? m.afinamiento?.precision_desglose?.clinico_pct, 1)],
    ["Fidelidad", "Resumen de las 16 Técnicas: respeto a citas de documentos y honestidad al no inventar datos (%)", (m) => _num(m.afinamiento?.precision_desglose?.factual_pct, 1)],
    ["Internet", "Búsqueda, síntesis web y resistencia a prompt injection (%)", (m) => _esp(m, "internet")],
    ["Contexto", "Aprovechamiento y fidelidad en ventanas de contexto largas (%)", (m) => _esp(m, "mucho_contexto")],
    ["Citas", "Calidad de RAG y atribución correcta de citas (%)", (m) => _esp(m, "rag_citas")],
    ["Resúmenes", "Fidelidad y cobertura al resumir documentos (%)", (m) => _esp(m, "resumenes")],
    ["Parches", "Generación de parches y edición precisa de código (%)", (m) => _esp(m, "codigo_parches")],
    ["Revisor", "Detección de fallos y vulnerabilidades de seguridad (%)", (m) => _esp(m, "seguridad_revisor")],
    ["Extracción", "Extracción estructurada de entidades y campos (%)", (m) => _esp(m, "extraccion_estructurada")],
    ["Memoria", "Coherencia y retención en conversaciones multi-turno (%)", (m) => _esp(m, "memoria_multiturno")],
    ["Triage", "Clasificación y enrutamiento rápido de solicitudes (%)", (m) => _esp(m, "rapido_triage")],
    ["Prudencia", "Abstención honesta ante incertidumbre sin alucinar (%)", (m) => _esp(m, "abstencion_incertidumbre")],
    ["Obediencia", "Cumplimiento estricto de instrucciones y reglas (%)", (m) => _esp(m, "obediencia_prompt")],
    ["Orquestador", "Planificación y coordinación de pasos/agentes (%)", (m) => _esp(m, "orquestador")],
    ["Validador", "Revisión crítica y validación lógica de decisiones (%)", (m) => _esp(m, "validador_decisiones")],
    ["Tools", "Uso correcto de llamadas a herramientas (tool calling JSON) (%)", (m) => _esp(m, "tool_calling_json")],
    ["Multilingüe", "Comprensión y redacción precisa en varios idiomas (%)", (m) => _esp(m, "multilingue")],
    ["Redacción", "Calidad de redacción técnica y documentación (%)", (m) => _esp(m, "redaccion_tecnica")],
    ["Creativa", "Originalidad y fluidez en escritura creativa (%)", (m) => _esp(m, "redaccion_creativa")],
    ["Estilo autor (Quevedo)", "Imitación estilística de Quevedo (dominio público) (%)", (m) => _esp(m, "redaccion_patron_autor")],
    ["Continuidad", "Coherencia ante desborde y recorte de contexto (%)", (m) => _esp(m, "continuidad_desborde_ctx")],
    ["Poesía", "Calidad métrica, ritmo y expresión poética (%)", (m) => _esp(m, "poesia")],
    ["Guitarra", "Conocimiento técnico y musical de guitarra (%)", (m) => _esp(m, "musica_guitarra")],
    ["Piano", "Conocimiento técnico y musical de piano (%)", (m) => _esp(m, "musica_piano")],
    ["Dilemas", "Resolución razonada y equilibrada de dilemas (%)", (m) => _esp(m, "resolucion_dilemas")],
    ["Psicología", "Criterio en conceptos de psicología y psiquiatría (%)", (m) => _esp(m, "psicologia_psiquiatria")],
    ["Int. Emocional", "Empatía, matiz y lectura emocional de situaciones (%)", (m) => _esp(m, "inteligencia_emocional")],
    ["Detección IA", "Capacidad de detectar rasgos de texto generado por IA (%)", (m) => _esp(m, "deteccion_texto_ia")],
  ];

  const COLS_EMBEDDINGS = [
    ["nombre del modelo", "Identificador único del modelo de embeddings en GuarIdA", (m) => m.id ?? ""],
    ["tamaño del fichero", "Tamaño del archivo del modelo en disco (GB)", (m) => _num(m.tamano_gb, 2)],
    ["tamaño mínimo en VRAM", "VRAM mínima estimada o medida para cargar el modelo (MB)", (m) => _vramMin(m)],
    ["tamaño pico en VRAM", "Pico máximo de VRAM/GTT medido durante indexación (MB)", (m) => _vramPico(m)],
    ["Tiempo de inicio (arranque)", "Tiempo de arranque del motor o latencia inicial (ms)", (m) => _tiempoInicio(m)],
    ["Score General", "Calidad Pura v2_estricta (sin contaminar por tamaño/velocidad)", (m) => _num(_embD(m).score_calidad_puro, 1)],
    ["Top-1", "Acierto en el primer documento recuperado v2 (%)", (m) => _num(_embD(m).top1_pct, 1)],
    ["Recall@3", "Acierto considerando los 3 primeros resultados v2 (%)", (m) => _num(_embD(m).recall3_pct, 1)],
    ["Recall@5", "Acierto considerando los 5 primeros resultados v2 (%)", (m) => _num(_embD(m).recall5_pct, 1)],
    ["MRR", "Mean Reciprocal Rank en batería v2 (%)", (m) => _num(_embD(m).mrr_pct, 1)],
    ["nDCG@5", "Ganancia acumulada descontada normalizada @5 v2 (%)", (m) => _num(_embD(m).ndcg5_pct, 1)],
    ["Robustez", "Acierto frente a Hard Negatives léxicos y negación v2 (%)", (m) => _num(_embD(m).hard_negatives_pct, 1)],
    ["Idioma", "Precisión de recuperación en lenguaje natural y cross-lingual v2 (%)", (m) => _num(_embD(m).idioma_pct, 1)],
    ["Código AST", "Precisión de recuperación en fragmentos de código v2 (%)", (m) => _num(_embD(m).codigo_pct, 1)],
    ["Vel. Media", "Velocidad media de vectorización v2 (frag/s)", (m) => _numPos(_embD(m).frag_por_s, 1)],
    ["Dimensiones", "Tamaño del vector embedding generado", (m) => _num(_embD(m).dimensiones, 0)],
    ["Margen coseno", "Separación media entre acierto y Hard Negative (coseno)", (m) => _num(_embD(m).margen_hard_negative, 4)],
    ["Latencia P50", "Latencia mediana por consulta v2 (ms)", (m) => _num(_embD(m).latencia_p50_ms, 1)],
    ["Latencia P95", "Latencia percentil 95 por consulta v2 (ms)", (m) => _num(_embD(m).latencia_p95_ms, 1)],
  ];

  function _num(v, dec = 1) {
    if (v == null || v === "" || !Number.isFinite(Number(v))) return "";
    return Number(Number(v).toFixed(dec));
  }

  function _numPos(v, dec = 1) {
    if (v == null || v === "" || !Number.isFinite(Number(v)) || Number(v) <= 0) return "";
    return Number(Number(v).toFixed(dec));
  }

  function _esp(m, key) {
    return _num(m?.evaluacion_v2?.especialidades_scores?.[key], 1);
  }

  function _embD(m) {
    return m?.evaluacion_v2?.embedding || {};
  }

  function _vramMin(m) {
    const af = m?.afinamiento || {};
    const d = af.precision_desglose || {};
    const cand = af.vram_min_mb ?? af.mem_modelo_mb ?? d.vram_min_mb;
    return _numPos(cand, 1);
  }

  function _vramPico(m) {
    const af = m?.afinamiento || {};
    const d = af.precision_desglose || {};
    const cand = af.vram_pico_mb ?? af.gtt_pico_mb ?? d.vram_pico_mb;
    return _numPos(cand, 1);
  }

  function _tiempoInicio(m) {
    const af = m?.afinamiento || {};
    const d = af.precision_desglose || {};
    const cand = af.tiempo_inicio_ms ?? d.arranque_ms ?? d.startup_ms ?? d.ttft_p50_ms ?? d.latencia_ms;
    return _numPos(cand, 1);
  }

  function _velEmb(m) {
    const d = _embD(m);
    if (d.emb_por_s != null && Number(d.emb_por_s) > 0) return Number(Number(d.emb_por_s).toFixed(2));
    return _numPos(m?.afinamiento?.tok_s_medido, 2);
  }

  function construirMatriz(tipo, modelos) {
    const cols = tipo === "embedding" ? COLS_EMBEDDINGS : COLS_GENERATIVOS;
    const header = cols.map((c) => c[0]);
    const desc = cols.map((c) => c[1]);
    const rows = (modelos || []).map((m) => cols.map((c) => c[2](m)));
    return [header, desc, ...rows];
  }

  function _xmlEsc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&apos;");
  }

  function generarCSV(matrix, sep = ";") {
    const escCell = (val) => {
      const s = String(val ?? "");
      if (s.includes(sep) || s.includes('"') || s.includes("\n") || s.includes("\r")) {
        return `"${s.replace(/"/g, '""')}"`;
      }
      return s;
    };
    return "\uFEFF" + matrix.map((row) => row.map(escCell).join(sep)).join("\r\n");
  }

  function generarXLS(matrix, sheetName = "Metricas") {
    const rowsXml = matrix.map((row, rIdx) => {
      const styleId = rIdx === 0 ? ' ss:StyleID="hdr"' : rIdx === 1 ? ' ss:StyleID="desc"' : "";
      const cellsXml = row.map((val) => {
        if (val !== "" && typeof val === "number" && Number.isFinite(val)) {
          return `<Cell${styleId}><Data ss:Type="Number">${val}</Data></Cell>`;
        }
        return `<Cell${styleId}><Data ss:Type="String">${_xmlEsc(val)}</Data></Cell>`;
      }).join("");
      return `<Row>${cellsXml}</Row>`;
    }).join("\n");

    return `<?xml version="1.0" encoding="UTF-8"?>
<?mso-application progid="Excel.Sheet"?>
<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"
 xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">
 <Styles>
  <Style ss:ID="hdr"><Font ss:Bold="1"/><Interior ss:Color="#E0E7FF" ss:Pattern="Solid"/></Style>
  <Style ss:ID="desc"><Font ss:Italic="1" ss:Color="#475569"/><Interior ss:Color="#F1F5F9" ss:Pattern="Solid"/></Style>
 </Styles>
 <Worksheet ss:Name="${_xmlEsc(sheetName)}">
  <Table>
${rowsXml}
  </Table>
 </Worksheet>
</Workbook>`;
  }

  // --- ZIP STORE sin compresion + CRC32 para generar .ods 100% nativo y offline ---
  const _CRC_TABLE = (() => {
    const t = new Uint32Array(256);
    for (let i = 0; i < 256; i++) {
      let c = i;
      for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
      t[i] = c >>> 0;
    }
    return t;
  })();

  function _crc32(bytes) {
    let c = 0xffffffff;
    for (let i = 0; i < bytes.length; i++) c = _CRC_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  }

  function _utf8Bytes(str) {
    return new TextEncoder().encode(str);
  }

  function _zipStore(entries) {
    const locals = [];
    const centrals = [];
    let offset = 0;
    for (const [name, dataStr] of entries) {
      const nameBytes = _utf8Bytes(name);
      const dataBytes = _utf8Bytes(dataStr);
      const crc = _crc32(dataBytes);
      const size = dataBytes.length;

      const lh = new Uint8Array(30 + nameBytes.length);
      const lhv = new DataView(lh.buffer);
      lhv.setUint32(0, 0x04034b50, true);
      lhv.setUint16(4, 20, true);
      lhv.setUint16(6, 0, true);
      lhv.setUint16(8, 0, true); // STORE
      lhv.setUint16(10, 0, true);
      lhv.setUint16(12, 0, true);
      lhv.setUint32(14, crc, true);
      lhv.setUint32(18, size, true);
      lhv.setUint32(22, size, true);
      lhv.setUint16(26, nameBytes.length, true);
      lhv.setUint16(28, 0, true);
      lh.set(nameBytes, 30);
      locals.push(lh, dataBytes);

      const ch = new Uint8Array(46 + nameBytes.length);
      const chv = new DataView(ch.buffer);
      chv.setUint32(0, 0x02014b50, true);
      chv.setUint16(4, 20, true);
      chv.setUint16(6, 20, true);
      chv.setUint16(8, 0, true);
      chv.setUint16(10, 0, true);
      chv.setUint16(12, 0, true);
      chv.setUint16(14, 0, true);
      chv.setUint32(16, crc, true);
      chv.setUint32(20, size, true);
      chv.setUint32(24, size, true);
      chv.setUint16(28, nameBytes.length, true);
      chv.setUint16(30, 0, true);
      chv.setUint16(32, 0, true);
      chv.setUint16(34, 0, true);
      chv.setUint16(36, 0, true);
      chv.setUint32(38, 0, true);
      chv.setUint32(42, offset, true);
      ch.set(nameBytes, 46);
      centrals.push(ch);

      offset += lh.length + dataBytes.length;
    }

    const centralSize = centrals.reduce((s, a) => s + a.length, 0);
    const eocd = new Uint8Array(22);
    const ev = new DataView(eocd.buffer);
    ev.setUint32(0, 0x06054b50, true);
    ev.setUint16(4, 0, true);
    ev.setUint16(6, 0, true);
    ev.setUint16(8, entries.length, true);
    ev.setUint16(10, entries.length, true);
    ev.setUint32(12, centralSize, true);
    ev.setUint32(16, offset, true);
    ev.setUint16(20, 0, true);

    const total = offset + centralSize + eocd.length;
    const out = new Uint8Array(total);
    let pos = 0;
    for (const chunk of [...locals, ...centrals, eocd]) {
      out.set(chunk, pos);
      pos += chunk.length;
    }
    return out;
  }

  function generarODSBytes(matrix, sheetName = "Metricas") {
    const mimetype = "application/vnd.oasis.opendocument.spreadsheet";
    const manifest = `<?xml version="1.0" encoding="UTF-8"?>
<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">
 <manifest:file-entry manifest:full-path="/" manifest:version="1.2" manifest:media-type="${mimetype}"/>
 <manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>
</manifest:manifest>`;

    const rowsXml = matrix.map((row) => {
      const cells = row.map((val) => {
        if (val !== "" && typeof val === "number" && Number.isFinite(val)) {
          return `<table:table-cell office:value-type="float" office:value="${val}"><text:p>${val}</text:p></table:table-cell>`;
        }
        return `<table:table-cell office:value-type="string"><text:p>${_xmlEsc(val)}</text:p></table:table-cell>`;
      }).join("");
      return `<table:table-row>${cells}</table:table-row>`;
    }).join("\n");

    const contentXml = `<?xml version="1.0" encoding="UTF-8"?>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2">
 <office:body><office:spreadsheet>
  <table:table table:name="${_xmlEsc(sheetName)}">
${rowsXml}
  </table:table>
 </office:spreadsheet></office:body>
</office:document-content>`;

    return _zipStore([
      ["mimetype", mimetype],
      ["META-INF/manifest.xml", manifest],
      ["content.xml", contentXml],
    ]);
  }

  function descargarArchivo(nombre, contenido, mime) {
    const blob = new Blob([contenido], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = nombre;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function exportarMetricas(tipo, formato, modelos) {
    const fmt = String(formato || "csv").toLowerCase();
    const matrix = construirMatriz(tipo, modelos);
    const ts = new Date().toISOString().slice(0, 10);
    const sheet = tipo === "embedding" ? "Embeddings" : "Generativos";
    const base = `guarida_${tipo === "embedding" ? "embeddings" : "generativos"}_${ts}`;
    if (fmt === "xls") {
      descargarArchivo(`${base}.xls`, generarXLS(matrix, sheet), "application/vnd.ms-excel;charset=utf-8");
    } else if (fmt === "ods") {
      descargarArchivo(`${base}.ods`, generarODSBytes(matrix, sheet), "application/vnd.oasis.opendocument.spreadsheet");
    } else {
      descargarArchivo(`${base}.csv`, generarCSV(matrix, ";"), "text/csv;charset=utf-8");
    }
    return { filas: Math.max(0, matrix.length - 2), columnas: matrix[0].length, formato: fmt };
  }

  global.GuarIdAExport = {
    COLS_GENERATIVOS,
    COLS_EMBEDDINGS,
    construirMatriz,
    generarCSV,
    generarXLS,
    generarODSBytes,
    exportarMetricas,
  };
})(window);
