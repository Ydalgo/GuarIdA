/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Renderizador Markdown seguro (sin estado ni DOM) para respuestas del chat */

(function (global) {
  "use strict";

  const esc = (s) => (global.GuarIdAFormato && global.GuarIdAFormato.esc ? global.GuarIdAFormato.esc(s) : String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"));

  function renderMarkdown(text) {
    const raw = String(text || "");
    const parts = raw.split(/```([a-zA-Z0-9_-]*)\n?([\s\S]*?)```/g);
    let html = "";
    for (let i = 0; i < parts.length; i += 3) {
      const prose = parts[i] || "";
      html += formatProse(prose);
      if (i + 2 < parts.length) {
        const lang = esc(parts[i + 1] || "code");
        const code = esc(parts[i + 2].replace(/\n$/, ""));
        html += `
          <div class="code-block-wrap">
            <div class="code-block-head">
              <span>${lang}</span>
              <button class="btn-link btn-copy-code" type="button">Copiar</button>
            </div>
            <pre><code>${code}</code></pre>
          </div>
        `;
      }
    }
    return html;
  }

  function formatInlineMarkdown(escapedLine) {
    return escapedLine
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
      .replace(/`([^`\n]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
  }

  function isMarkdownTableRow(line) {
    const t = (line || "").trim();
    return t.startsWith("|") && t.endsWith("|") && t.split("|").length >= 3;
  }

  function isMarkdownTableSep(line) {
    const t = (line || "").trim();
    return isMarkdownTableRow(t) && /^[\s|:\-]+$/.test(t);
  }

  function parseTableCells(line) {
    const raw = (line || "").trim();
    const inner = raw.slice(1, -1);
    return inner.split("|").map((c) => c.trim());
  }

  function formatProse(text) {
    const escaped = esc(text);
    const lines = escaped.split(/\r?\n/);
    const out = [];
    let i = 0;

    while (i < lines.length) {
      const trimmed = lines[i].trim();

      if (!trimmed) {
        i += 1;
        continue;
      }

      // Tablas Markdown (tolera lineas en blanco entre filas que suelen emitir modelos pequenos)
      if (isMarkdownTableRow(trimmed)) {
        const tableRows = [];
        let j = i;
        while (j < lines.length) {
          const cur = lines[j].trim();
          if (isMarkdownTableRow(cur)) {
            tableRows.push(cur);
            j += 1;
          } else if (!cur && j + 1 < lines.length && isMarkdownTableRow(lines[j + 1].trim())) {
            j += 1;
          } else {
            break;
          }
        }
        if (tableRows.length >= 2) {
          let headerCells = null;
          let bodyStart = 0;
          if (isMarkdownTableSep(tableRows[1])) {
            headerCells = parseTableCells(tableRows[0]);
            bodyStart = 2;
          } else if (!isMarkdownTableSep(tableRows[0])) {
            headerCells = parseTableCells(tableRows[0]);
            bodyStart = 1;
          }
          let tbl = '<div class="md-table-wrap"><table class="md-table">';
          if (headerCells) {
            tbl += "<thead><tr>" + headerCells.map((c) => `<th>${formatInlineMarkdown(c)}</th>`).join("") + "</tr></thead>";
          }
          tbl += "<tbody>";
          for (let r = bodyStart; r < tableRows.length; r++) {
            if (isMarkdownTableSep(tableRows[r])) continue;
            const cells = parseTableCells(tableRows[r]);
            tbl += "<tr>" + cells.map((c) => `<td>${formatInlineMarkdown(c)}</td>`).join("") + "</tr>";
          }
          tbl += "</tbody></table></div>";
          out.push(tbl);
          i = j;
          continue;
        }
      }

      // Listas no ordenadas (- o *)
      if (/^[-*•]\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
          items.push(`<li>${formatInlineMarkdown(lines[i].trim().replace(/^[-*•]\s+/, ""))}</li>`);
          i += 1;
        }
        out.push(`<ul class="md-list">${items.join("")}</ul>`);
        continue;
      }

      // Listas ordenadas (1. 2. ...)
      if (/^\d+\.\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
          items.push(`<li>${formatInlineMarkdown(lines[i].trim().replace(/^\d+\.\s+/, ""))}</li>`);
          i += 1;
        }
        out.push(`<ol class="md-list">${items.join("")}</ol>`);
        continue;
      }

      if (trimmed === "---" || trimmed === "***") {
        out.push('<hr class="md-hr"/>');
      } else if (trimmed.startsWith("&gt; ")) {
        out.push(`<blockquote class="md-quote">${formatInlineMarkdown(trimmed.slice(5))}</blockquote>`);
      } else if (trimmed.startsWith("#### ")) {
        out.push(`<h4 class="md-h4">${formatInlineMarkdown(trimmed.slice(5))}</h4>`);
      } else if (trimmed.startsWith("### ")) {
        out.push(`<h3 class="md-h3">${formatInlineMarkdown(trimmed.slice(4))}</h3>`);
      } else if (trimmed.startsWith("## ")) {
        out.push(`<h2 class="md-h2">${formatInlineMarkdown(trimmed.slice(3))}</h2>`);
      } else if (trimmed.startsWith("# ")) {
        out.push(`<h1 class="md-h1">${formatInlineMarkdown(trimmed.slice(2))}</h1>`);
      } else {
        out.push(`<p>${formatInlineMarkdown(trimmed)}</p>`);
      }
      i += 1;
    }

    return out.join("");
  }

  // --- Tema (Modo Blanco por defecto + Skin Oscura) y Modo Cuaderno Limpio ---

  global.GuarIdAMarkdown = {
    renderMarkdown,
    formatInlineMarkdown,
    isMarkdownTableRow,
    isMarkdownTableSep,
    parseTableCells,
    formatProse,
  };
})(window);
