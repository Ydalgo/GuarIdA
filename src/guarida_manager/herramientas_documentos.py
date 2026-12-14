# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Fabrica multi-formato de documentos (docx, xlsx, pptx, odt, ods, pdf buscable, png y ttf opcional)."""

from __future__ import annotations

import html
import struct
import zipfile
import zlib
from pathlib import Path
from typing import Any, Optional


def crear_pdf_buscable(ruta_salida: str | Path, titulo: str, lineas: list[str]) -> Path:
    """Genera un PDF 1.4 valido y 100% buscable con capa de texto real en Python puro."""
    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)

    def _pdf_escape(txt: str) -> str:
        ascii_txt = txt.encode("latin-1", errors="replace").decode("latin-1")
        return ascii_txt.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    contenido_ops = ["BT", "/F1 14 Tf", "50 770 Td", f"({_pdf_escape(titulo)}) Tj", "/F1 11 Tf", "0 -24 Td"]
    for linea in lineas[:45]:
        contenido_ops.append(f"({_pdf_escape(str(linea))}) Tj")
        contenido_ops.append("0 -16 Td")
    contenido_ops.append("ET")
    stream_bytes = "\n".join(contenido_ops).encode("latin-1", errors="replace")

    objetos = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objetos:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    destino.write_bytes(bytes(pdf))
    return destino


def crear_docx(ruta_salida: str | Path, titulo: str, parrafos: list[str]) -> Path:
    """Genera un archivo .docx (OOXML) valido sin dependencias externas."""
    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    cuerpo = [f"<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>{html.escape(titulo)}</w:t></w:r></w:p>"]
    for p in parrafos:
        cuerpo.append(f"<w:p><w:r><w:t>{html.escape(str(p))}</w:t></w:r></w:p>")
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(cuerpo)}<w:sectPr/></w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)
    return destino


def crear_xlsx(ruta_salida: str | Path, filas: list[list[Any]], hoja: str = "Datos") -> Path:
    """Genera un archivo .xlsx (OOXML) valido sin dependencias externas."""
    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    rows_xml = []
    for r_idx, fila in enumerate(filas, start=1):
        cells = []
        for c_idx, val in enumerate(fila, start=1):
            col_ref = ""
            n = c_idx
            while n > 0:
                n, rem = divmod(n - 1, 26)
                col_ref = chr(65 + rem) + col_ref
            ref = f"{col_ref}{r_idx}"
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cells.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{html.escape(str(val))}</t></is></c>')
        rows_xml.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(rows_xml)}</sheetData></worksheet>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{html.escape(hoja[:31])}" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    ct = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return destino


def crear_odt(ruta_salida: str | Path, titulo: str, parrafos: list[str]) -> Path:
    """Genera un documento OpenDocument Text (.odt) valido."""
    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    cuerpo = [f"<text:h text:outline-level=\"1\">{html.escape(titulo)}</text:h>"]
    for p in parrafos:
        cuerpo.append(f"<text:p>{html.escape(str(p))}</text:p>")
    content_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2">'
        f"<office:body><office:text>{''.join(cuerpo)}</office:text></office:body></office:document-content>"
    )
    manifest = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
        '<manifest:file-entry manifest:media-type="application/vnd.oasis.opendocument.text" manifest:full-path="/"/>'
        '<manifest:file-entry manifest:media-type="text/xml" manifest:full-path="content.xml"/>'
        "</manifest:manifest>"
    )
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/vnd.oasis.opendocument.text", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/manifest.xml", manifest)
        zf.writestr("content.xml", content_xml)
    return destino


def crear_ods(ruta_salida: str | Path, filas: list[list[Any]]) -> Path:
    """Genera una hoja de calculo OpenDocument (.ods) valida."""
    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    rows_xml = []
    for fila in filas:
        cells = []
        for val in fila:
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cells.append(f'<table:table-cell office:value-type="float" office:value="{val}"><text:p>{val}</text:p></table:table-cell>')
            else:
                cells.append(f'<table:table-cell office:value-type="string"><text:p>{html.escape(str(val))}</text:p></table:table-cell>')
        rows_xml.append(f"<table:table-row>{''.join(cells)}</table:table-row>")
    content_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2">'
        f'<office:body><office:spreadsheet><table:table table:name="Datos">{"".join(rows_xml)}</table:table></office:spreadsheet></office:body></office:document-content>'
    )
    manifest = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
        '<manifest:file-entry manifest:media-type="application/vnd.oasis.opendocument.spreadsheet" manifest:full-path="/"/>'
        '<manifest:file-entry manifest:media-type="text/xml" manifest:full-path="content.xml"/>'
        "</manifest:manifest>"
    )
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/manifest.xml", manifest)
        zf.writestr("content.xml", content_xml)
    return destino


def crear_pptx(ruta_salida: str | Path, diapositivas: list[dict[str, str]]) -> Path:
    """Genera una presentacion .pptx (OOXML) valida con diapositivas de titulo y contenido."""
    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    slides = diapositivas or [{"titulo": "GuarIdA", "texto": "Presentacion"}]
    try:
        from pptx import Presentation  # type: ignore

        prs = Presentation()
        for sl in slides:
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = str(sl.get("titulo") or "")
            slide.placeholders[1].text = str(sl.get("texto") or "")
        prs.save(str(destino))
        return destino
    except ImportError:
        pass

    # Fallback OOXML minimo en Python puro
    ct_overrides = [
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
    ]
    pres_rels = []
    sld_ids = []
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for i, sl in enumerate(slides, start=1):
            tit = html.escape(str(sl.get("titulo") or ""))
            txt = html.escape(str(sl.get("texto") or ""))
            sld_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                f"<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{tit}: {txt}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
            )
            zf.writestr(f"ppt/slides/slide{i}.xml", sld_xml)
            ct_overrides.append(
                f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
            )
            pres_rels.append(
                f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>'
            )
            sld_ids.append(f'<p:sldId id="{255 + i}" r:id="rId{i}"/>')

        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f"{''.join(ct_overrides)}</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
            "</Relationships>",
        )
        zf.writestr(
            "ppt/presentation.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f"<p:sldIdLst>{''.join(sld_ids)}</p:sldIdLst></p:presentation>",
        )
        zf.writestr(
            "ppt/_rels/presentation.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(pres_rels)}</Relationships>',
        )
    return destino


def crear_esquema_png(ruta_salida: str | Path, nodos: list[str], ancho: int = 800, alto: int = 400) -> Path:
    """Genera un diagrama/mapa mental en .png valido (usa Pillow si existe o encoder PNG puro)."""
    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    lista = [str(n) for n in (nodos or ["Centro"])]

    try:
        from PIL import Image, ImageDraw  # type: ignore

        img = Image.new("RGB", (ancho, alto), (248, 250, 252))
        draw = ImageDraw.Draw(img)
        cx, cy = ancho // 2, alto // 2
        draw.rectangle([cx - 80, cy - 24, cx + 80, cy + 24], fill=(37, 99, 235), outline=(30, 64, 175))
        draw.text((cx - 65, cy - 8), lista[0][:20], fill=(255, 255, 255))
        for idx, nodo in enumerate(lista[1:], start=1):
            nx = 120 if idx % 2 == 1 else ancho - 240
            ny = 40 + ((idx - 1) // 2) * 70
            draw.line([(cx, cy), (nx + 60, ny + 18)], fill=(100, 116, 139), width=2)
            draw.rectangle([nx, ny, nx + 140, ny + 36], fill=(226, 232, 240), outline=(71, 85, 105))
            draw.text((nx + 8, ny + 10), nodo[:18], fill=(15, 23, 42))
        img.save(str(destino), format="PNG")
        return destino
    except ImportError:
        pass

    # Encoder PNG puro (RGB 8-bit) con bloques y conexiones
    buf = bytearray([248, 250, 252] * (ancho * alto))

    def _rect(x0: int, y0: int, x1: int, y1: int, rgb: tuple[int, int, int]) -> None:
        for y in range(max(0, y0), min(alto, y1)):
            row = y * ancho * 3
            for x in range(max(0, x0), min(ancho, x1)):
                idx = row + x * 3
                buf[idx : idx + 3] = bytes(rgb)

    cx, cy = ancho // 2, alto // 2
    _rect(cx - 70, cy - 20, cx + 70, cy + 20, (37, 99, 235))
    for i, _ in enumerate(lista[1:], start=1):
        nx = 80 if i % 2 == 1 else ancho - 200
        ny = 30 + ((i - 1) // 2) * 65
        _rect(nx, ny, nx + 120, ny + 32, (148, 163, 184))

    raw_rows = b"".join(b"\x00" + bytes(buf[y * ancho * 3 : (y + 1) * ancho * 3]) for y in range(alto))

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)
    png_bytes = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw_rows, 6)) + _chunk(b"IEND", b"")
    destino.write_bytes(png_bytes)
    return destino


def crear_fuente_ttf(ruta_salida: str | Path, nombre_fuente: str = "GuarIdASans") -> Path:
    """Genera una fuente TrueType (.ttf) basica mediante fontTools (dependencia opcional)."""
    try:
        from fontTools.fontBuilder import FontBuilder  # type: ignore
        from fontTools.pens.ttGlyphPen import TTGlyphPen  # type: ignore
    except ImportError as exc:
        raise RuntimeError("Generacion de fuentes .ttf requiere 'fonttools' (pip install fonttools).") from exc

    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "space", "A"])
    fb.setupCharacterMap({32: "space", 65: "A"})
    pen = TTGlyphPen(None)
    pen.moveTo((100, 0))
    pen.lineTo((400, 700))
    pen.lineTo((700, 0))
    pen.closePath()
    fb.setupGlyf({".notdef": TTGlyphPen(None).glyph(), "space": TTGlyphPen(None).glyph(), "A": pen.glyph()})
    fb.setupHorizontalMetrics({".notdef": (500, 0), "space": (300, 0), "A": (800, 100)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": nombre_fuente, "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    fb.save(str(destino))
    return destino
