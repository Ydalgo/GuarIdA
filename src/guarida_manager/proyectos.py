# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Módulo de Gestión de Proyectos, Indexación de Repositorio y Sesiones de Chat (NotebookLM Local).

Permite crear proyectos locales, adjuntar documentos o escanear repositorios enteros,
construir árboles de nodos AST y fragmentos semánticos, indexar embeddings localmente
y mantener sesiones de chat persistentes con citas de fuentes verificables (RAG local).
"""

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import hashlib
import json
import os
import re
import struct
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager import DIRECTORIO_CACHE_PROYECTOS
from guarida_manager.arbol_nodos import (
    ArbolNodosCodigo,
    NodoAST,
    RelacionAST,
    TipoNodoAST,
    minificar_codigo_bpe,
    similitud_coseno,
)
from guarida_manager.cache import (
    DocumentoProyectoRegistro,
    GestorCache,
    HechoMemoriaRegistro,
    MensajeChatRegistro,
    ProyectoRegistro,
    SesionChatRegistro,
)
from guarida_manager.logger import obtener_logger
from guarida_manager.security import SanitizadorPrivacidad

logger = obtener_logger("proyectos")

DIRECTORIOS_IGNORADOS = {
    ".git", ".svn", ".hg", "__pycache__", ".pytest_cache", ".venv", "venv",
    "env", "node_modules", "dist", "build", ".idea", ".vscode", ".antigravity",
    "brain", "logs", "binarios", ".ssh", ".gnupg", ".aws", ".azure", ".kube",
}

EXTENSIONES_SCRIPTS = {".bat", ".cmd", ".pyw"}
EXTENSIONES_HOJAS_CALCULO = {".xlsx", ".ods", ".xls", ".csv", ".tsv"}
EXTENSIONES_DOCUMENTOS_ANTIGUOS = {".doc"}
EXTENSIONES_DOCUMENTOS = {".pdf", ".docx", ".odt"} | EXTENSIONES_HOJAS_CALCULO | EXTENSIONES_DOCUMENTOS_ANTIGUOS
EXTENSIONES_ARCHIVOS_COMPRIMIDOS = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".7z", ".rar"}
EXTENSIONES_IMAGENES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}

EXTENSIONES_CODIGO_GENERICO = {
    ".c", ".cpp", ".h", ".hpp", ".rs", ".go", ".java", ".js", ".ts", ".tsx", ".jsx",
    ".cs", ".kt", ".swift", ".php", ".rb", ".sh", ".ps1", ".lua",
} | EXTENSIONES_SCRIPTS

EXTENSIONES_SOPORTADAS = (
    {".py", ".md", ".txt", ".rst", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"}
    | EXTENSIONES_CODIGO_GENERICO
    | EXTENSIONES_DOCUMENTOS
    | EXTENSIONES_ARCHIVOS_COMPRIMIDOS
    | EXTENSIONES_IMAGENES
)

# Archivos que pueden contener secretos: nunca se indexan (evita que acaben en un prompt).
NOMBRES_SENSIBLES = {
    ".env", ".netrc", ".npmrc", ".pypirc", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
    "credentials", "credentials.json", "secrets.json", "secrets.yaml", "secrets.yml",
    "guarida.db",
}
SUFIJOS_SENSIBLES = (".pem", ".key", ".p12", ".pfx", ".jks", ".kdbx", ".db", ".sqlite", ".sqlite3", ".gguf", ".safetensors")
PREFIJOS_SENSIBLES = (".env.",)
TAMANO_MAX_ARCHIVO_BYTES = 1_000_000
TAMANO_MAX_DOCUMENTO_BYTES = 25_000_000
RRF_K = 60
# Los modelos de embeddings no causales exigen que el texto quepa en un solo ubatch (~512 tokens).
LIMITE_CHARS_EMBEDDING = 1800

_RE_DEFINICION_GENERICA = re.compile(
    r"^\s*(?:export\s+)?(?:async\s+)?(?:public\s+|private\s+|protected\s+|static\s+|pub(?:\([a-z]+\))?\s+)*"
    r"(?:(?:function|class|interface|struct|enum|impl|trait|fn|func|def|type)\b|const\s+\w+\s*=\s*(?:async\s*)?\()",
)


def _estimar_tokens(texto: str) -> int:
    return max(1, len(texto) // 4)


def es_archivo_sensible(ruta: Path) -> bool:
    """True si el nombre del archivo sugiere credenciales, claves o binarios que no deben indexarse."""
    nombre = ruta.name.lower()
    return (
        nombre in NOMBRES_SENSIBLES
        or nombre.endswith(SUFIJOS_SENSIBLES)
        or nombre.startswith(PREFIJOS_SENSIBLES)
    )


def ruta_dentro_de_base(ruta: Path, base: Path) -> bool:
    """True si `ruta` (resuelta, sin seguir fuera de la base) permanece dentro del directorio `base`."""
    try:
        ruta.resolve().relative_to(base.resolve())
        return True
    except (ValueError, OSError):
        return False


def extraer_texto_docx(ruta: Path) -> str:
    """Extrae texto de documentos Microsoft Word (.docx) sin dependencias externas."""
    try:
        with zipfile.ZipFile(ruta, "r") as z:
            if "word/document.xml" not in z.namelist():
                return ""
            xml_content = z.read("word/document.xml")
            root = ET.fromstring(xml_content)
            parrafos = []
            for elem in root.iter():
                if elem.tag.endswith("}p"):
                    textos = [sub.text for sub in elem.iter() if sub.tag.endswith("}t") and sub.text]
                    if textos:
                        parrafos.append("".join(textos))
            return "\n\n".join(parrafos)
    except Exception as e:
        logger.warning(f"Error al extraer texto DOCX de {ruta}: {e}")
        return ""


def extraer_texto_odt(ruta: Path) -> str:
    """Extrae texto de documentos OpenDocument (.odt) sin dependencias externas."""
    try:
        with zipfile.ZipFile(ruta, "r") as z:
            if "content.xml" not in z.namelist():
                return ""
            xml_content = z.read("content.xml")
            root = ET.fromstring(xml_content)
            parrafos = []
            for elem in root.iter():
                if elem.tag.endswith(("}p", "}h")):
                    txt = "".join(elem.itertext()).strip()
                    if txt:
                        parrafos.append(txt)
            return "\n\n".join(parrafos)
    except Exception as e:
        logger.warning(f"Error al extraer texto ODT de {ruta}: {e}")
        return ""


def extraer_texto_pdf(ruta: Path) -> str:
    """Extrae texto estructurado por páginas de un archivo PDF usando pypdf."""
    try:
        import pypdf
        reader = pypdf.PdfReader(str(ruta))
        paginas_texto = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = page.extract_text() or ""
            txt = txt.strip()
            if txt:
                paginas_texto.append(f"# Página {idx}\n{txt}")
        return "\n\n".join(paginas_texto)
    except Exception as e:
        logger.warning(f"Error al extraer texto PDF de {ruta}: {e}")
        return ""


def extraer_texto_xlsx(ruta: Path) -> str:
    """Extrae texto y datos tabulares de hojas de cálculo Excel (.xlsx) sin dependencias."""
    try:
        with zipfile.ZipFile(ruta, "r") as z:
            nombres = z.namelist()
            shared_strings = []
            if "xl/sharedStrings.xml" in nombres:
                root_ss = ET.fromstring(z.read("xl/sharedStrings.xml"))
                for elem in root_ss.iter():
                    if elem.tag.endswith("}si"):
                        t_parts = [t.text for t in elem.iter() if t.tag.endswith("}t") and t.text]
                        shared_strings.append("".join(t_parts))

            hojas_texto = []
            sheets = [f for f in nombres if f.startswith("xl/worksheets/sheet") and f.endswith(".xml")]
            for idx_h, sheet_file in enumerate(sorted(sheets), start=1):
                root_s = ET.fromstring(z.read(sheet_file))
                filas_texto = []
                for row in root_s.iter():
                    if row.tag.endswith("}row"):
                        celdas = []
                        for c in row.iter():
                            if c.tag.endswith("}c"):
                                tipo = c.attrib.get("t")
                                v_elem = None
                                for sub in c:
                                    if sub.tag.endswith("}v"):
                                        v_elem = sub
                                        break
                                if v_elem is not None and v_elem.text:
                                    val = v_elem.text
                                    if tipo == "s" and val.isdigit():
                                        idx_s = int(val)
                                        if 0 <= idx_s < len(shared_strings):
                                            val = shared_strings[idx_s]
                                    celdas.append(val)
                                else:
                                    inlines = [t.text for t in c.iter() if t.tag.endswith("}t") and t.text]
                                    if inlines:
                                        celdas.append("".join(inlines))
                        if celdas:
                            filas_texto.append(" | ".join(celdas))
                if filas_texto:
                    hojas_texto.append(f"# Hoja {idx_h}\n" + "\n".join(filas_texto))

            if hojas_texto:
                return "\n\n".join(hojas_texto)
            if shared_strings:
                return "\n".join(shared_strings)
            return ""
    except Exception as e:
        logger.warning(f"Error al extraer texto XLSX de {ruta}: {e}")
        return ""


def extraer_texto_ods(ruta: Path) -> str:
    """Extrae texto y datos tabulares de hojas OpenDocument (.ods) sin dependencias."""
    try:
        with zipfile.ZipFile(ruta, "r") as z:
            if "content.xml" not in z.namelist():
                return ""
            root = ET.fromstring(z.read("content.xml"))
            hojas_texto = []
            for tabla in root.iter():
                if tabla.tag.endswith("}table"):
                    nombre_hoja = tabla.attrib.get("{urn:oasis:names:tc:opendocument:xmlns:table:1.0}name", "Hoja")
                    filas = []
                    for fila in tabla.iter():
                        if fila.tag.endswith("}table-row"):
                            celdas = []
                            for c in fila.iter():
                                if c.tag.endswith("}table-cell"):
                                    txt_celda = "".join(c.itertext()).strip()
                                    if txt_celda:
                                        celdas.append(txt_celda)
                            if celdas:
                                filas.append(" | ".join(celdas))
                    if filas:
                        hojas_texto.append(f"# {nombre_hoja}\n" + "\n".join(filas))
            return "\n\n".join(hojas_texto)
    except Exception as e:
        logger.warning(f"Error al extraer texto ODS de {ruta}: {e}")
        return ""


def extraer_texto_ole(ruta: Path) -> str:
    """Extrae cadenas legibles de documentos binarios OLE2 (.doc, .xls) sin dependencias."""
    try:
        raw = ruta.read_bytes()
        cadenas_u16_raw = re.findall(rb"(?:[\x20-\x7e\xa1-\xff]\x00){4,}", raw)
        cadenas_u16 = [c.decode("utf-16le", errors="ignore").strip() for c in cadenas_u16_raw]
        cadenas_u16 = [c for c in cadenas_u16 if len(c) > 4 and any(ch.isalpha() for ch in c)]

        cadenas_asc_raw = re.findall(rb"[\x20-\x7e\xa1-\xff]{6,}", raw)
        cadenas_asc = [c.decode("latin-1", errors="ignore").strip() for c in cadenas_asc_raw]
        cadenas_asc = [c for c in cadenas_asc if len(c) > 8 and any(ch.isalpha() for ch in c)]

        cadenas_finales = []
        candidatos = cadenas_u16 if len(cadenas_u16) > 20 else (cadenas_asc or cadenas_u16)
        for cad in candidatos:
            if not cad.startswith(("CompObj", "WordDocument", "SummaryInformation")):
                cadenas_finales.append(cad)
        return "\n".join(cadenas_finales)
    except Exception as e:
        logger.warning(f"Error al extraer texto binario OLE de {ruta}: {e}")
        return ""


def extraer_archivos_comprimidos(ruta: Path) -> list[tuple[str, str]]:
    """Inspecciona y extrae contenido de archivos comprimidos (.zip, .tar, .7z, etc.)."""
    sufijo = ruta.suffix.lower()
    resultados: list[tuple[str, str]] = []

    if sufijo == ".zip":
        try:
            with zipfile.ZipFile(ruta, "r") as z:
                for info in z.infolist():
                    if info.is_dir() or info.file_size > TAMANO_MAX_ARCHIVO_BYTES:
                        continue
                    p_sub = Path(info.filename)
                    ext = p_sub.suffix.lower()
                    if ext in EXTENSIONES_SOPORTADAS and ext not in EXTENSIONES_ARCHIVOS_COMPRIMIDOS:
                        try:
                            datos = z.read(info)
                            if ext in EXTENSIONES_DOCUMENTOS:
                                import tempfile
                                with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                                    tmp.write(datos)
                                    tmp_path = Path(tmp.name)
                                try:
                                    txt = extraer_contenido_archivo(tmp_path)
                                finally:
                                    tmp_path.unlink(missing_ok=True)
                            else:
                                txt = datos.decode("utf-8", errors="replace")
                            if txt.strip():
                                resultados.append((info.filename, txt))
                        except Exception:
                            continue
            return resultados
        except Exception as e:
            logger.warning(f"Error al leer ZIP {ruta}: {e}")
            return []

    if sufijo in {".tar", ".gz", ".tgz", ".bz2"}:
        import tarfile
        try:
            with tarfile.open(ruta, "r:*") as t:
                for member in t.getmembers():
                    if not member.isfile() or member.size > TAMANO_MAX_ARCHIVO_BYTES:
                        continue
                    p_sub = Path(member.name)
                    ext = p_sub.suffix.lower()
                    if ext in EXTENSIONES_SOPORTADAS and ext not in EXTENSIONES_ARCHIVOS_COMPRIMIDOS:
                        f = t.extractfile(member)
                        if f:
                            datos = f.read()
                            txt = datos.decode("utf-8", errors="replace")
                            if txt.strip():
                                resultados.append((member.name, txt))
            return resultados
        except Exception as e:
            logger.warning(f"Error al leer TAR {ruta}: {e}")
            return []

    if sufijo in {".7z", ".rar"}:
        import shutil
        import subprocess
        tar_bin = shutil.which("tar")
        if tar_bin:
            try:
                cmd_list = [tar_bin, "-tf", str(ruta)]
                proc = subprocess.run(cmd_list, capture_output=True, text=True, errors="replace", timeout=15)
                if proc.returncode == 0:
                    for linea in proc.stdout.splitlines():
                        sub_nom = linea.strip()
                        if not sub_nom:
                            continue
                        ext = Path(sub_nom).suffix.lower()
                        if ext in EXTENSIONES_SOPORTADAS and ext not in EXTENSIONES_ARCHIVOS_COMPRIMIDOS:
                            cmd_extract = [tar_bin, "-xf", str(ruta), "-O", sub_nom]
                            proc_ext = subprocess.run(cmd_extract, capture_output=True, text=True, errors="replace", timeout=15)
                            if proc_ext.returncode == 0 and proc_ext.stdout.strip():
                                resultados.append((sub_nom, proc_ext.stdout))
            except Exception as e:
                logger.warning(f"Error al leer {sufijo} mediante tar.exe en {ruta}: {e}")

    return resultados


def extraer_contenido_archivo(ruta: Path) -> str:
    """Extrae el contenido textual según la extensión (código, texto plano u ofimática)."""
    sufijo = ruta.suffix.lower()
    if sufijo == ".pdf":
        return extraer_texto_pdf(ruta)
    if sufijo == ".docx":
        return extraer_texto_docx(ruta)
    if sufijo == ".odt":
        return extraer_texto_odt(ruta)
    if sufijo == ".xlsx":
        return extraer_texto_xlsx(ruta)
    if sufijo == ".ods":
        return extraer_texto_ods(ruta)
    if sufijo in {".doc", ".xls"}:
        return extraer_texto_ole(ruta)
    return ruta.read_text(encoding="utf-8", errors="replace")


PROMPT_EXTRACCION_VLM = (
    "Transcribe con precisión el contenido técnico de esta imagen en formato Markdown "
    "estructurado: extrae todo el código fuente preservando indentación, tablas en Markdown "
    "y describe las relaciones de arquitectura como nodos y dependencias."
)


class RouterIngestaVisualVLM:
    """Enruta imágenes y diagramas hacia un modelo Vision-Language local en GGUF (llama.cpp + mmproj)."""

    @staticmethod
    def _inspeccionar_cabecera_imagen(ruta_imagen: Path) -> tuple[str, Optional[int], Optional[int]]:
        """Identifica formato y dimensiones leyendo cabeceras binarias sin dependencias externas."""
        try:
            datos = ruta_imagen.read_bytes()
        except OSError:
            return ruta_imagen.suffix.lstrip(".").upper() or "DESCONOCIDO", None, None

        if len(datos) >= 24 and datos[:8] == b"\x89PNG\r\n\x1a\n":
            ancho, alto = struct.unpack(">II", datos[16:24])
            return "PNG", ancho, alto
        if len(datos) >= 10 and datos[:6] in (b"GIF87a", b"GIF89a"):
            ancho, alto = struct.unpack("<HH", datos[6:10])
            return "GIF", ancho, alto
        if len(datos) >= 26 and datos[:2] == b"BM":
            ancho, alto = struct.unpack("<II", datos[18:26])
            return "BMP", ancho, alto
        if len(datos) >= 12 and datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
            return "WEBP", None, None
        if len(datos) >= 4 and datos[:2] == b"\xff\xd8":
            idx = 2
            while idx + 9 < len(datos):
                if datos[idx] != 0xFF:
                    break
                marcador = datos[idx + 1]
                if marcador in (0xC0, 0xC1, 0xC2, 0xC3):
                    alto, ancho = struct.unpack(">HH", datos[idx + 5 : idx + 9])
                    return "JPEG", ancho, alto
                if marcador in (0xD8, 0xD9):
                    idx += 2
                    continue
                if idx + 4 > len(datos):
                    break
                long_seg = struct.unpack(">H", datos[idx + 2 : idx + 4])[0]
                if long_seg < 2:
                    break
                idx += 2 + long_seg
            return "JPEG", None, None

        return ruta_imagen.suffix.lstrip(".").upper() or "IMAGEN", None, None

    @classmethod
    def transcribir_imagen(
        cls,
        ruta_imagen: Path,
        funcion_vlm: Optional[Callable[[Path, str], str]] = None,
        binario_vlm: Optional[Path] = None,
        modelo_gguf: Optional[Path] = None,
        mmproj_gguf: Optional[Path] = None,
        prompt: str = PROMPT_EXTRACCION_VLM,
    ) -> str:
        """Transcribe una imagen vía función VLM, binario llama.cpp + mmproj o fallback de metadatos."""
        if funcion_vlm is not None:
            try:
                salida = funcion_vlm(ruta_imagen, prompt)
                if salida and salida.strip():
                    return f"# Transcripción Visual VLM: {ruta_imagen.name}\n\n{salida.strip()}"
            except Exception as e_vlm:
                logger.warning(f"Fallo en función VLM para '{ruta_imagen.name}': {e_vlm}")

        if (
            binario_vlm is not None
            and modelo_gguf is not None
            and mmproj_gguf is not None
            and binario_vlm.exists()
            and modelo_gguf.exists()
            and mmproj_gguf.exists()
        ):
            try:
                cmd = [
                    str(binario_vlm),
                    "-m",
                    str(modelo_gguf),
                    "--mmproj",
                    str(mmproj_gguf),
                    "--image",
                    str(ruta_imagen),
                    "-p",
                    prompt,
                    "-n",
                    "512",
                    "--temp",
                    "0.1",
                ]
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=120,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    return (
                        f"# Transcripción Visual VLM ({modelo_gguf.name}): "
                        f"{ruta_imagen.name}\n\n{proc.stdout.strip()}"
                    )
            except Exception as e_proc:
                logger.warning(f"Fallo ejecutando VLM llama.cpp en '{ruta_imagen.name}': {e_proc}")

        formato, ancho, alto = cls._inspeccionar_cabecera_imagen(ruta_imagen)
        try:
            raw = ruta_imagen.read_bytes()
            tam_bytes = len(raw)
            sha = hashlib.sha256(raw).hexdigest()
        except OSError:
            tam_bytes = 0
            sha = ""
        dims = f"{ancho}x{alto} px" if ancho and alto else "desconocidas"
        return (
            f"# Recurso Visual (Pendiente de VLM): {ruta_imagen.name}\n\n"
            f"- Archivo: {ruta_imagen.name}\n"
            f"- Formato: {formato}\n"
            f"- Dimensiones: {dims}\n"
            f"- Tamaño: {tam_bytes} bytes\n"
            f"- SHA-256: {sha}\n"
            "- Estado: Indexado por metadatos; requiere modelo VLM GGUF + mmproj para transcripción semántica."
        )


@dataclass
class ChunkDocumento:
    """Fragmento de texto semántico para documentos planos o markdown."""
    id_chunk: str
    ruta_archivo: str
    seccion: str
    linea_inicio: int
    linea_fin: int
    texto: str
    embedding: Optional[list[float]] = None
    simbolos: set[str] = field(default_factory=set)

    def texto_para_vectorizacion(self) -> str:
        partes = [
            f"Archivo: {self.ruta_archivo}",
            f"Sección: {self.seccion}",
            f"Líneas: {self.linea_inicio}-{self.linea_fin}",
            f"Contenido:\n{self.texto}",
        ]
        return "\n".join(partes)


def fragmentar_documento_texto(
    ruta_archivo: str,
    contenido: str,
    max_tokens_chunk: int = 256,
    solapamiento: int = 5,
) -> list[ChunkDocumento]:
    """Divide un archivo de texto o markdown en bloques de ~`max_tokens_chunk` tokens respetando encabezados."""
    lineas = contenido.splitlines()
    if not lineas:
        return []

    chunks: list[ChunkDocumento] = []
    bloque_actual: list[str] = []
    linea_inicio_bloque = 1
    seccion_actual = "General"

    for idx, linea in enumerate(lineas, start=1):
        strip_l = linea.strip()
        # Detección de encabezados markdown (# Titulo)
        if strip_l.startswith("#"):
            if bloque_actual:
                txt = "\n".join(bloque_actual).strip()
                if txt:
                    simbolos = set(re.findall(r"[a-zA-Z0-9_]{3,}", txt.lower()))
                    chunks.append(
                        ChunkDocumento(
                            id_chunk=f"{ruta_archivo}:{linea_inicio_bloque}",
                            ruta_archivo=ruta_archivo,
                            seccion=seccion_actual,
                            linea_inicio=linea_inicio_bloque,
                            linea_fin=idx - 1,
                            texto=txt,
                            simbolos=simbolos,
                        )
                    )
                bloque_actual = []
            seccion_actual = strip_l.lstrip("#").strip()
            linea_inicio_bloque = idx

        bloque_actual.append(linea)

        if len(bloque_actual) > solapamiento and _estimar_tokens("\n".join(bloque_actual)) >= max_tokens_chunk:
            txt = "\n".join(bloque_actual).strip()
            if txt:
                simbolos = set(re.findall(r"[a-zA-Z0-9_]{3,}", txt.lower()))
                chunks.append(
                    ChunkDocumento(
                        id_chunk=f"{ruta_archivo}:{linea_inicio_bloque}",
                        ruta_archivo=ruta_archivo,
                        seccion=seccion_actual,
                        linea_inicio=linea_inicio_bloque,
                        linea_fin=idx,
                        texto=txt,
                        simbolos=simbolos,
                    )
                )
            # Mantener solapamiento
            bloque_actual = bloque_actual[-solapamiento:]
            linea_inicio_bloque = max(1, idx - solapamiento + 1)

    if bloque_actual:
        txt = "\n".join(bloque_actual).strip()
        if txt:
            simbolos = set(re.findall(r"[a-zA-Z0-9_]{3,}", txt.lower()))
            chunks.append(
                ChunkDocumento(
                    id_chunk=f"{ruta_archivo}:{linea_inicio_bloque}",
                    ruta_archivo=ruta_archivo,
                    seccion=seccion_actual,
                    linea_inicio=linea_inicio_bloque,
                    linea_fin=len(lineas),
                    texto=txt,
                    simbolos=simbolos,
                )
            )

    return chunks


def fragmentar_codigo_generico(
    ruta_archivo: str,
    contenido: str,
    max_tokens_chunk: int = 320,
) -> list[ChunkDocumento]:
    """Fragmenta código no Python en bloques que empiezan en cada definición (function/class/fn/func/...)."""
    lineas = contenido.splitlines()
    if not lineas:
        return []

    chunks: list[ChunkDocumento] = []
    inicio = 1
    nombre = "cabecera"
    bloque: list[str] = []

    def _volcar(fin: int) -> None:
        txt = "\n".join(bloque).strip()
        if txt:
            chunks.append(
                ChunkDocumento(
                    id_chunk=f"{ruta_archivo}:{inicio}",
                    ruta_archivo=ruta_archivo,
                    seccion=nombre,
                    linea_inicio=inicio,
                    linea_fin=fin,
                    texto=txt,
                    simbolos=set(re.findall(r"[a-zA-Z0-9_]{3,}", txt.lower())),
                )
            )

    for idx, linea in enumerate(lineas, start=1):
        es_def = bool(_RE_DEFINICION_GENERICA.match(linea)) and not linea.startswith((" ", "\t", "}"))
        desborda = bloque and _estimar_tokens("\n".join(bloque)) >= max_tokens_chunk
        if bloque and (es_def or desborda):
            _volcar(idx - 1)
            bloque = []
            inicio = idx
            if es_def:
                nombre = linea.strip()[:80]
        elif es_def and not bloque:
            nombre = linea.strip()[:80]
        bloque.append(linea)

    _volcar(len(lineas))
    return chunks


def _obtener_hash_git_limpio(ruta: Path) -> Optional[str]:
    """Obtiene el hash de commit HEAD si es un repo Git con working tree limpio (O(1))."""
    dot_git = ruta / ".git"
    if not dot_git.exists():
        return None
    try:
        res_head = subprocess.run(
            ["git", "-C", str(ruta), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if res_head.returncode != 0:
            return None
        commit_head = res_head.stdout.strip()
        if not commit_head or len(commit_head) < 8:
            return None

        res_status = subprocess.run(
            ["git", "-C", str(ruta), "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if res_status.returncode != 0 or res_status.stdout.strip():
            return None

        return commit_head
    except Exception:
        return None


class GestorProyectos:
    """Controlador principal de proyectos, indexación local de código/documentos y RAG offline."""

    def __init__(
        self,
        gestor_cache: Optional[GestorCache] = None,
        modo_privacidad: str = "estandar",
        funcion_vlm: Optional[Callable[[Path, str], str]] = None,
    ) -> None:
        self.cache = gestor_cache or GestorCache()
        ruta_db = getattr(self.cache, "ruta_db", None)
        if isinstance(ruta_db, (str, Path)):
            self.dir_cache_snapshots = Path(ruta_db).parent / "cache_proyectos"
        else:
            from guarida_manager import DIRECTORIO_CACHE_PROYECTOS

            self.dir_cache_snapshots = DIRECTORIO_CACHE_PROYECTOS
        self.dir_cuadernos = self.dir_cache_snapshots.parent / "cuadernos"
        self.dir_rags = self.dir_cache_snapshots.parent / "rags"
        self.sanitizador = SanitizadorPrivacidad(modo=modo_privacidad)
        self.funcion_vlm = funcion_vlm
        # Árboles AST cargados en memoria por proyecto {proyecto_id: ArbolNodosCodigo}
        self._arboles_codigo: dict[str, ArbolNodosCodigo] = {}
        # Chunks de documentos texto por proyecto {proyecto_id: list[ChunkDocumento]}
        self._chunks_texto: dict[str, list[ChunkDocumento]] = {}
        # Motores híbridos HNSW/Matricial + BM25 en memoria RAM {proyecto_id: MotorBusquedaHibrida}
        self._motores_hibridos: dict[str, Any] = {}
        from guarida_manager.destilador_memoria import DestiladorMemoriaL1

        self.destilador_l1 = DestiladorMemoriaL1(umbral_hechos=5)
        self._contador_hechos_ambito: dict[str, int] = {}
        from guarida_manager.cola_contexto import (
            CachePrefetchJustInTime,
            ColaTrabajosPrioritarios,
        )

        self.cola_prioridades = ColaTrabajosPrioritarios()
        self.cache_prefetch = CachePrefetchJustInTime()
        from guarida_manager.reranker_routing import (
            EnrutadorModelosRecursos,
            RerankerDeterminista,
        )

        self.reranker = RerankerDeterminista()
        self.enrutador = EnrutadorModelosRecursos()
        self._mtimes_archivos: dict[str, int] = {}

    def configurar_modo_privacidad(self, modo: str) -> None:
        """Conmuta el modo de privacidad ('estandar' o 'rgpd_estricto')."""
        self.sanitizador.configurar_modo(modo)

    def crear_proyecto(
        self,
        nombre: str,
        ruta_directorio: Path | str,
        descripcion: str = "",
        proyecto_id: Optional[str] = None,
    ) -> ProyectoRegistro:
        ruta = Path(ruta_directorio).resolve()
        p_id = proyecto_id or str(uuid.uuid4())[:8]
        fecha = datetime.now(timezone.utc).isoformat()
        reg = ProyectoRegistro(
            id=p_id,
            nombre=nombre.strip(),
            descripcion=descripcion.strip(),
            ruta_directorio=str(ruta),
            fecha_creacion=fecha,
        )
        self.cache.guardar_proyecto(reg)
        logger.info(f"Proyecto '{nombre}' [{p_id}] registrado en {ruta}")
        return reg

    def listar_proyectos(self) -> list[dict[str, Any]]:
        return self.cache.listar_proyectos()

    def obtener_proyecto(self, proyecto_id: str) -> Optional[dict[str, Any]]:
        return self.cache.obtener_proyecto(proyecto_id)

    def _reconstruir_motor_hibrido(self, proyecto_id: str) -> None:
        """Construye o actualiza el motor de busqueda hibrida BM25 + vectorial en memoria."""
        try:
            from guarida_manager.indice_hibrido import MotorBusquedaHibrida

            arbol = self._arboles_codigo.get(proyecto_id)
            chunks_docs = self._chunks_texto.get(proyecto_id, [])
            motor_hibrido = MotorBusquedaHibrida(k_rrf=RRF_K)
            elementos_todos: list[Any] = []
            if arbol:
                for n in arbol.nodos.values():
                    if n.tipo != TipoNodoAST.MODULO:
                        elementos_todos.append(n)
            elementos_todos.extend(chunks_docs)

            motor_hibrido.indexar_elementos(
                elementos=elementos_todos,
                obtener_texto=lambda e: getattr(e, "texto", None) or getattr(e, "codigo", "") or str(e),
                obtener_vector=lambda e: getattr(e, "embedding", None),
                obtener_id=lambda e: getattr(e, "id_chunk", None) or getattr(e, "id_nodo", str(id(e))),
            )
            self._motores_hibridos[proyecto_id] = motor_hibrido
        except Exception as e_mh:
            logger.debug(f"No se pudo inicializar motor híbrido acelerado: {e_mh}")

    def _invalidar_snapshots_proyecto(self, proyecto_id: str) -> None:
        try:
            if self.dir_cache_snapshots.exists():
                for patron in (f"{proyecto_id}_*.json.zlib", f"{proyecto_id}_*.pkl"):
                    for f_snap in self.dir_cache_snapshots.glob(patron):
                        try:
                            f_snap.unlink(missing_ok=True)
                        except OSError:
                            pass
        except OSError:
            pass

    @staticmethod
    def _serializar_snapshot_seguro(
        firma_hash: str,
        git_commit_hash: Optional[str],
        modo_privacidad: str,
        arbol: ArbolNodosCodigo,
        chunks_docs: list[ChunkDocumento],
        estadisticas: dict[str, Any],
    ) -> bytes:
        """Serializa el snapshot del proyecto en JSON comprimido con zlib (sin pickle)."""
        nodos_ser = []
        for nodo in arbol.nodos.values():
            d_n = asdict(nodo)
            d_n["tipo"] = nodo.tipo.value
            d_n["simbolos"] = sorted(nodo.simbolos)
            nodos_ser.append(d_n)
        rel_ser = [asdict(r) for r in arbol.relaciones]
        chunks_ser = []
        for c in chunks_docs:
            d_c = asdict(c)
            d_c["simbolos"] = sorted(c.simbolos)
            chunks_ser.append(d_c)
        payload = {
            "formato": "guarida_snapshot_v2",
            "firma_hash": firma_hash,
            "git_commit_hash": git_commit_hash,
            "modo_privacidad": modo_privacidad,
            "arbol": {
                "ruta_raiz": arbol.ruta_raiz,
                "nodos": nodos_ser,
                "relaciones": rel_ser,
            },
            "chunks_docs": chunks_ser,
            "estadisticas": estadisticas,
        }
        return zlib.compress(json.dumps(payload, ensure_ascii=False).encode("utf-8"), level=6)

    @staticmethod
    def _cargar_snapshot_seguro(ruta_snapshot: Path) -> Optional[dict[str, Any]]:
        """Carga y valida un snapshot JSON+zlib sin deserializacion arbitraria."""
        if not ruta_snapshot.exists() or ruta_snapshot.suffix == ".pkl":
            return None
        try:
            crudo = zlib.decompress(ruta_snapshot.read_bytes())
            datos = json.loads(crudo.decode("utf-8"))
        except Exception:
            return None
        if not isinstance(datos, dict) or datos.get("formato") != "guarida_snapshot_v2":
            return None
        arbol_raw = datos.get("arbol") or {}
        arbol = ArbolNodosCodigo(ruta_raiz=str(arbol_raw.get("ruta_raiz") or "proyecto"))
        for n_raw in arbol_raw.get("nodos") or []:
            tipo_val = TipoNodoAST(str(n_raw.get("tipo", TipoNodoAST.BLOQUE.value)))
            nodo = NodoAST(
                id_nodo=str(n_raw["id_nodo"]),
                tipo=tipo_val,
                nombre=str(n_raw["nombre"]),
                ruta_archivo=str(n_raw["ruta_archivo"]),
                linea_inicio=int(n_raw["linea_inicio"]),
                linea_fin=int(n_raw["linea_fin"]),
                codigo=str(n_raw["codigo"]),
                docstring=str(n_raw.get("docstring") or ""),
                resumen_sintactico=str(n_raw.get("resumen_sintactico") or ""),
                padre_id=n_raw.get("padre_id"),
                hijos_ids=list(n_raw.get("hijos_ids") or []),
                embedding=n_raw.get("embedding"),
                simbolos=set(n_raw.get("simbolos") or []),
            )
            arbol.nodos[nodo.id_nodo] = nodo
        for r_raw in arbol_raw.get("relaciones") or []:
            rel = RelacionAST(
                origen_id=str(r_raw["origen_id"]),
                destino_id=str(r_raw["destino_id"]),
                tipo_relacion=str(r_raw["tipo_relacion"]),
            )
            clave = (rel.origen_id, rel.destino_id, rel.tipo_relacion)
            if clave not in arbol._relaciones_set:
                arbol._relaciones_set.add(clave)
                arbol.relaciones.append(rel)
        chunks_docs: list[ChunkDocumento] = []
        for c_raw in datos.get("chunks_docs") or []:
            chunks_docs.append(
                ChunkDocumento(
                    id_chunk=str(c_raw["id_chunk"]),
                    ruta_archivo=str(c_raw["ruta_archivo"]),
                    seccion=str(c_raw["seccion"]),
                    linea_inicio=int(c_raw["linea_inicio"]),
                    linea_fin=int(c_raw["linea_fin"]),
                    texto=str(c_raw["texto"]),
                    embedding=c_raw.get("embedding"),
                    simbolos=set(c_raw.get("simbolos") or []),
                )
            )
        return {
            "firma_hash": datos.get("firma_hash"),
            "git_commit_hash": datos.get("git_commit_hash"),
            "modo_privacidad": datos.get("modo_privacidad", "estandar"),
            "arbol": arbol,
            "chunks_docs": chunks_docs,
            "estadisticas": dict(datos.get("estadisticas") or {}),
        }

    def eliminar_proyecto(self, proyecto_id: str) -> bool:
        self._arboles_codigo.pop(proyecto_id, None)
        self._chunks_texto.pop(proyecto_id, None)
        self._motores_hibridos.pop(proyecto_id, None)
        self._invalidar_snapshots_proyecto(proyecto_id)
        return self.cache.eliminar_proyecto(proyecto_id)

    def crear_proyecto_desde_archivos(
        self,
        nombre: str,
        rutas_archivos: list[str | Path],
        descripcion: str = "",
        modelo_emb_id: str = "",
    ) -> dict[str, Any]:
        """Crea un cuaderno gestionado copiando unicamente los archivos seleccionados y los indexa."""
        import shutil

        p_id = str(uuid.uuid4())[:8]
        carpeta = self.dir_cuadernos / p_id
        carpeta.mkdir(parents=True, exist_ok=True)
        copiados = 0
        for r in rutas_archivos:
            src = Path(r)
            if src.is_file():
                shutil.copy2(src, carpeta / src.name)
                copiados += 1
        if copiados == 0:
            raise ValueError("No se proporciono ningun archivo valido.")
        reg = self.crear_proyecto(nombre, carpeta, descripcion=descripcion, proyecto_id=p_id)
        resumen = self.escanear_e_indexar_proyecto(reg.id, modelo_emb_id=modelo_emb_id)
        return {"proyecto": reg, "indexacion": resumen}

    def agregar_archivos_a_proyecto(
        self,
        proyecto_id: str,
        rutas_archivos: list[str | Path],
        modelo_emb_id: str = "",
    ) -> dict[str, Any]:
        """Incorpora archivos adicionales a un proyecto/cuaderno existente y reindexa."""
        import shutil

        proy = self.obtener_proyecto(proyecto_id)
        if not proy:
            raise ValueError(f"Proyecto '{proyecto_id}' no encontrado.")
        ruta_base = Path(proy["ruta_directorio"]).resolve()
        ruta_base.mkdir(parents=True, exist_ok=True)

        anadidos = 0
        for r in rutas_archivos:
            src = Path(r).resolve()
            if not src.is_file():
                continue
            if src == ruta_base or ruta_base in src.parents:
                anadidos += 1
                continue
            shutil.copy2(src, ruta_base / src.name)
            anadidos += 1
        if anadidos == 0:
            raise ValueError("No se selecciono ningun archivo valido para anadir.")

        self._invalidar_snapshots_proyecto(proyecto_id)
        resumen = self.escanear_e_indexar_proyecto(proyecto_id, modelo_emb_id=modelo_emb_id)
        return {"ok": True, "archivos_anadidos": anadidos, "indexacion": resumen}

    def eliminar_archivo_de_proyecto(self, proyecto_id: str, ruta_relativa: str) -> dict[str, Any]:
        """Elimina un archivo del indice RAG/AST del proyecto (y su copia si es cuaderno gestionado)."""
        proy = self.obtener_proyecto(proyecto_id)
        if not proy:
            raise ValueError(f"Proyecto '{proyecto_id}' no encontrado.")
        rel_norm = str(ruta_relativa or "").strip().replace("\\", "/")
        if not rel_norm:
            raise ValueError("Se requiere 'ruta_relativa'.")

        eliminado_db = self.cache.eliminar_documento_proyecto(proyecto_id, rel_norm)

        chunks_prev = self._chunks_texto.get(proyecto_id, [])
        self._chunks_texto[proyecto_id] = [
            ch for ch in chunks_prev
            if str(ch.ruta_archivo).replace("\\", "/") != rel_norm
        ]

        arbol = self._arboles_codigo.get(proyecto_id)
        if arbol:
            ids_borrar = [
                nid for nid, n in arbol.nodos.items()
                if str(n.ruta_archivo).replace("\\", "/") == rel_norm
            ]
            for nid in ids_borrar:
                arbol.nodos.pop(nid, None)
            if ids_borrar:
                ids_set = set(ids_borrar)
                arbol.relaciones = [
                    r for r in arbol.relaciones
                    if r.origen_id not in ids_set and r.destino_id not in ids_set
                ]

        self._reconstruir_motor_hibrido(proyecto_id)
        self._invalidar_snapshots_proyecto(proyecto_id)

        # Si es un cuaderno gestionado en datos/cuadernos/, borrar tambien la copia local
        try:
            ruta_base = Path(proy["ruta_directorio"]).resolve()
            dir_cuad = self.dir_cuadernos.resolve()
            if dir_cuad in ruta_base.parents:
                objetivo = (ruta_base / rel_norm).resolve()
                if ruta_base in objetivo.parents and objetivo.is_file():
                    objetivo.unlink(missing_ok=True)
        except OSError:
            pass

        return {"ok": True, "eliminado": eliminado_db, "ruta_relativa": rel_norm}

    def guardar_rag_indexado(
        self,
        proyecto_id: str,
        nombre_archivo: Optional[str] = None,
        ruta_destino: Optional[str | Path] = None,
    ) -> dict[str, Any]:
        """Guarda un RAG completo con su indexacion (docs, chunks, AST y embeddings) en .guarida-rag.json.gz."""
        import gzip
        import json

        proy = self.obtener_proyecto(proyecto_id)
        if not proy:
            raise ValueError(f"Proyecto '{proyecto_id}' no encontrado.")
        if proyecto_id not in self._chunks_texto and proyecto_id not in self._arboles_codigo:
            self.escanear_e_indexar_proyecto(proyecto_id)

        docs = self.cache.listar_documentos_proyecto(proyecto_id)
        chunks = self._chunks_texto.get(proyecto_id, [])
        arbol = self._arboles_codigo.get(proyecto_id)

        nodos_ser = []
        rels_ser = []
        if arbol:
            for n in arbol.nodos.values():
                nodos_ser.append({
                    "id_nodo": n.id_nodo,
                    "tipo": n.tipo.value,
                    "nombre": n.nombre,
                    "ruta_archivo": n.ruta_archivo,
                    "linea_inicio": n.linea_inicio,
                    "linea_fin": n.linea_fin,
                    "codigo": n.codigo,
                    "docstring": n.docstring,
                    "resumen_sintactico": n.resumen_sintactico,
                    "padre_id": n.padre_id,
                    "simbolos": sorted(n.simbolos),
                    "embedding": n.embedding,
                })
            for r in arbol.relaciones:
                rels_ser.append({
                    "origen_id": r.origen_id,
                    "destino_id": r.destino_id,
                    "tipo_relacion": r.tipo_relacion,
                })

        chunks_ser = [
            {
                "id_chunk": ch.id_chunk,
                "ruta_archivo": ch.ruta_archivo,
                "linea_inicio": ch.linea_inicio,
                "linea_fin": ch.linea_fin,
                "seccion": ch.seccion,
                "texto": ch.texto,
                "simbolos": sorted(ch.simbolos),
                "embedding": ch.embedding,
            }
            for ch in chunks
        ]

        paquete = {
            "formato": "guarida-rag-v1",
            "fecha_guardado": datetime.now(timezone.utc).isoformat(),
            "proyecto": proy,
            "documentos": docs,
            "chunks": chunks_ser,
            "nodos_ast": nodos_ser,
            "relaciones_ast": rels_ser,
        }

        self.dir_rags.mkdir(parents=True, exist_ok=True)
        if ruta_destino:
            destino = Path(ruta_destino)
            destino.parent.mkdir(parents=True, exist_ok=True)
        else:
            slug = re.sub(r"[^\w\-]+", "_", (nombre_archivo or proy["nombre"]).strip()).strip("_") or "rag"
            destino = self.dir_rags / f"{slug}_{proyecto_id}.guarida-rag.json.gz"

        raw = json.dumps(paquete, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        with gzip.open(destino, "wb") as gz:
            gz.write(raw)

        return {
            "ok": True,
            "archivo": destino.name,
            "ruta": str(destino),
            "proyecto_id": proyecto_id,
            "nombre": proy["nombre"],
            "documentos_count": len(docs),
            "chunks_count": len(chunks_ser),
            "nodos_count": len(nodos_ser),
            "tamano_bytes": destino.stat().st_size,
        }

    def listar_rags_guardados(self) -> list[dict[str, Any]]:
        """Lista los paquetes RAG indexados guardados en disco."""
        import gzip
        import json

        if not self.dir_rags.is_dir():
            return []
        salida: list[dict[str, Any]] = []
        for f in sorted(self.dir_rags.glob("*.guarida-rag.json.gz"), key=lambda p: p.stat().st_mtime, reverse=True):
            meta: dict[str, Any] = {
                "archivo": f.name,
                "ruta": str(f),
                "tamano_bytes": f.stat().st_size,
                "nombre": f.stem.replace(".guarida-rag.json", ""),
                "documentos_count": 0,
                "chunks_count": 0,
                "nodos_count": 0,
                "fecha_guardado": "",
            }
            try:
                with gzip.open(f, "rb") as gz:
                    paquete = json.loads(gz.read().decode("utf-8"))
                meta["nombre"] = (paquete.get("proyecto") or {}).get("nombre") or meta["nombre"]
                meta["documentos_count"] = len(paquete.get("documentos") or [])
                meta["chunks_count"] = len(paquete.get("chunks") or [])
                meta["nodos_count"] = len(paquete.get("nodos_ast") or [])
                meta["fecha_guardado"] = paquete.get("fecha_guardado") or ""
            except Exception as _exc_ign:
                _log_exc.debug("Excepcion controlada en proyectos.py: %s", _exc_ign)
            salida.append(meta)
        return salida

    def cargar_rag_indexado(
        self,
        ruta_o_archivo: str | Path,
        nuevo_nombre: Optional[str] = None,
    ) -> dict[str, Any]:
        """Carga un RAG previamente guardado con su indexacion sin recalcular embeddings."""
        import gzip
        import json

        cand = Path(ruta_o_archivo)
        if not cand.is_file():
            cand = self.dir_rags / Path(ruta_o_archivo).name
        if not cand.is_file():
            raise FileNotFoundError(f"Archivo RAG no encontrado: {ruta_o_archivo}")

        with gzip.open(cand, "rb") as gz:
            paquete = json.loads(gz.read().decode("utf-8"))
        if paquete.get("formato") != "guarida-rag-v1":
            raise ValueError("Formato de archivo RAG no compatible.")

        proy_raw = paquete.get("proyecto") or {}
        p_id = str(proy_raw.get("id") or str(uuid.uuid4())[:8])
        nombre = (nuevo_nombre or proy_raw.get("nombre") or "RAG Cargado").strip()
        ruta_dir = str(proy_raw.get("ruta_directorio") or (self.dir_cuadernos / p_id))
        reg = ProyectoRegistro(
            id=p_id,
            nombre=nombre,
            descripcion=str(proy_raw.get("descripcion") or ""),
            ruta_directorio=ruta_dir,
            fecha_creacion=str(proy_raw.get("fecha_creacion") or datetime.now(timezone.utc).isoformat()),
        )
        self.cache.guardar_proyecto(reg)
        self.cache.eliminar_documentos_proyecto(p_id)

        docs_raw = paquete.get("documentos") or []
        for d in docs_raw:
            self.cache.guardar_documento_proyecto(
                DocumentoProyectoRegistro(
                    id=None,
                    proyecto_id=p_id,
                    ruta_relativa=str(d["ruta_relativa"]),
                    ruta_absoluta=str(d.get("ruta_absoluta") or d["ruta_relativa"]),
                    tipo_documento=str(d.get("tipo_documento") or "documento_texto"),
                    sha256=str(d.get("sha256") or ""),
                    nodos_ast_count=int(d.get("nodos_ast_count") or 0),
                    n_tokens_est=int(d.get("n_tokens_est") or 0),
                    fecha_indexacion=str(d.get("fecha_indexacion") or datetime.now(timezone.utc).isoformat()),
                )
            )

        arbol = ArbolNodosCodigo(ruta_raiz=ruta_dir)
        nodos_db: list[dict[str, Any]] = []
        for n in (paquete.get("nodos_ast") or []):
            nodo_obj = NodoAST(
                id_nodo=str(n["id_nodo"]),
                tipo=TipoNodoAST(str(n.get("tipo") or "funcion")),
                nombre=str(n.get("nombre") or ""),
                ruta_archivo=str(n.get("ruta_archivo") or ""),
                linea_inicio=int(n.get("linea_inicio") or 1),
                linea_fin=int(n.get("linea_fin") or 1),
                codigo=str(n.get("codigo") or ""),
                docstring=str(n.get("docstring") or ""),
                resumen_sintactico=str(n.get("resumen_sintactico") or ""),
                padre_id=n.get("padre_id"),
                simbolos=set(n.get("simbolos") or []),
                embedding=n.get("embedding"),
            )
            arbol.agregar_nodo(nodo_obj)
            nodos_db.append({
                "id_nodo": nodo_obj.id_nodo,
                "tipo": nodo_obj.tipo.value,
                "nombre": nodo_obj.nombre,
                "ruta_archivo": nodo_obj.ruta_archivo,
                "linea_inicio": nodo_obj.linea_inicio,
                "linea_fin": nodo_obj.linea_fin,
                "resumen_sintactico": nodo_obj.resumen_sintactico,
            })

        rels_db: list[tuple[str, str, str]] = []
        for r in (paquete.get("relaciones_ast") or []):
            arbol.agregar_relacion(str(r["origen_id"]), str(r["destino_id"]), str(r["tipo_relacion"]))
            rels_db.append((str(r["origen_id"]), str(r["destino_id"]), str(r["tipo_relacion"])))
        self.cache.guardar_grafo_ast_proyecto(p_id, nodos_db, rels_db)

        chunks_objs: list[ChunkDocumento] = [
            ChunkDocumento(
                id_chunk=str(ch["id_chunk"]),
                ruta_archivo=str(ch["ruta_archivo"]),
                linea_inicio=int(ch.get("linea_inicio") or 1),
                linea_fin=int(ch.get("linea_fin") or 1),
                seccion=str(ch.get("seccion") or ""),
                texto=str(ch.get("texto") or ""),
                simbolos=set(ch.get("simbolos") or []),
                embedding=ch.get("embedding"),
            )
            for ch in (paquete.get("chunks") or [])
        ]

        self._arboles_codigo[p_id] = arbol
        self._chunks_texto[p_id] = chunks_objs
        self._reconstruir_motor_hibrido(p_id)

        return {
            "ok": True,
            "proyecto": asdict(reg),
            "documentos_count": len(docs_raw),
            "chunks_count": len(chunks_objs),
            "nodos_count": len(nodos_db),
        }

    def escanear_e_indexar_proyecto(
        self,
        proyecto_id: str,
        funcion_embedding: Optional[Callable[[str], list[float]]] = None,
        extensiones: Optional[set[str]] = None,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
        modelo_emb_id: str = "",
        funcion_vlm: Optional[Callable[[Path, str], str]] = None,
    ) -> dict[str, Any]:
        """Escanea el proyecto, extrae nodos AST/fragmentos y los indexa de forma incremental.

        Los embeddings se persisten en SQLite (clave = modelo + SHA-256 del texto), de modo que una
        reindexación solo vectoriza los nodos/fragmentos nuevos o modificados.
        """
        proy = self.obtener_proyecto(proyecto_id)
        if not proy:
            raise ValueError(f"Proyecto '{proyecto_id}' no encontrado.")

        ruta_base = Path(proy["ruta_directorio"])
        if not ruta_base.exists():
            raise FileNotFoundError(f"El directorio del proyecto no existe: {ruta_base}")

        slug_emb = re.sub(r"[^\w\-.]", "_", modelo_emb_id or "default")
        ruta_snapshot = self.dir_cache_snapshots / f"{proyecto_id}_{slug_emb}.json.zlib"

        vlm_activo = funcion_vlm or self.funcion_vlm

        # Optimización O(1): Verificación instantánea por Git Tree / Commit Hash (sin escanear archivos)
        requiere_embeddings = funcion_embedding is not None
        git_commit_hash = _obtener_hash_git_limpio(ruta_base)
        if git_commit_hash and vlm_activo is None:
            try:
                datos_snap = self._cargar_snapshot_seguro(ruta_snapshot)
                snap_con_emb = bool(
                    (datos_snap.get("estadisticas") or {}).get("con_embeddings", False)
                ) if isinstance(datos_snap, dict) else False
                if (
                    datos_snap is not None
                    and datos_snap.get("git_commit_hash") == git_commit_hash
                    and datos_snap.get("modo_privacidad", "estandar") == self.sanitizador.modo
                    and (not requiere_embeddings or snap_con_emb)
                ):
                    arbol_snap = datos_snap.get("arbol", ArbolNodosCodigo())
                    chunks_snap = datos_snap.get("chunks_docs", [])
                    self._arboles_codigo[proyecto_id] = arbol_snap
                    self._chunks_texto[proyecto_id] = chunks_snap
                    self._reconstruir_motor_hibrido(proyecto_id)
                    if callback_progreso:
                        callback_progreso(
                            f"Repositorio Git validado en O(1) por commit [{git_commit_hash[:8]}] (sin escaneo de archivos)",
                            100.0,
                        )
                    stats_snap = dict(datos_snap.get("estadisticas", {}))
                    stats_snap["snapshot_reutilizado"] = True
                    stats_snap["modo_verificacion"] = "git_o1"
                    return stats_snap
            except (OSError, Exception) as e_snap:
                logger.debug(f"Error cargando snapshot git de proyecto '{proyecto_id}': {e_snap}")

        exts = extensiones or EXTENSIONES_SOPORTADAS
        archivos_candidatos: list[Path] = []
        omitidos_seguridad = 0

        for root, dirs, files in os.walk(ruta_base, followlinks=False):
            dirs[:] = [
                d for d in dirs
                if d not in DIRECTORIOS_IGNORADOS
                and not d.startswith(".")
                and not (Path(root) / d).is_symlink()
            ]
            for f in files:
                p = Path(root) / f
                try:
                    if (
                        es_archivo_sensible(p)
                        or p.is_symlink()
                        or not ruta_dentro_de_base(p, ruta_base)
                    ):
                        omitidos_seguridad += 1
                        continue
                    if p.suffix.lower() not in exts:
                        continue
                    limite_bytes = (
                        TAMANO_MAX_DOCUMENTO_BYTES
                        if p.suffix.lower() in (EXTENSIONES_DOCUMENTOS | EXTENSIONES_IMAGENES)
                        else TAMANO_MAX_ARCHIVO_BYTES
                    )
                    if p.stat().st_size > limite_bytes:
                        omitidos_seguridad += 1
                        continue
                except OSError:
                    omitidos_seguridad += 1
                    continue
                archivos_candidatos.append(p)

        total_archivos = len(archivos_candidatos)
        if total_archivos == 0:
            return {
                "total_archivos": 0, "nodos_ast": 0, "chunks_texto": 0, "archivos_procesados": 0,
                "archivos_sin_cambios": 0, "omitidos_seguridad": omitidos_seguridad,
                "redacciones_privacidad": 0, "relaciones_ast": 0,
                "modo_privacidad": self.sanitizador.modo,
                "snapshot_reutilizado": False,
            }

        # Verificación ultrarrápida de Snapshot en Caché (<0.05s) por mtime y tamaño de archivos
        firma_items: list[tuple[str, int, int]] = []
        for p in archivos_candidatos:
            try:
                st = p.stat()
                firma_items.append((str(p.relative_to(ruta_base)), st.st_mtime_ns, st.st_size))
            except OSError:
                continue
        firma_items.sort()
        tag_vlm = "vlm_custom" if vlm_activo is not None else "vlm_auto"
        tag_emb = "emb_on" if requiere_embeddings else "emb_off"
        firma_hash = hashlib.sha256(
            json.dumps(firma_items).encode("utf-8")
            + f":{modelo_emb_id}:{self.sanitizador.modo}:{tag_vlm}:{tag_emb}".encode("utf-8")
        ).hexdigest()

        slug_emb = re.sub(r"[^\w\-.]", "_", modelo_emb_id or "default")
        ruta_snapshot = self.dir_cache_snapshots / f"{proyecto_id}_{slug_emb}.json.zlib"

        try:
            datos_snap = self._cargar_snapshot_seguro(ruta_snapshot)
            if datos_snap is not None and datos_snap.get("firma_hash") == firma_hash:
                arbol_snap = datos_snap.get("arbol", ArbolNodosCodigo())
                chunks_snap = datos_snap.get("chunks_docs", [])
                self._arboles_codigo[proyecto_id] = arbol_snap
                self._chunks_texto[proyecto_id] = chunks_snap
                self._reconstruir_motor_hibrido(proyecto_id)
                if callback_progreso:
                    callback_progreso(
                        f"Índice cargado instantáneamente desde snapshot ({len(chunks_snap)} fragmentos, sin cambios)",
                        100.0,
                    )
                stats_snap = dict(datos_snap.get("estadisticas", {}))
                stats_snap["snapshot_reutilizado"] = True
                stats_snap["archivos_procesados"] = total_archivos
                stats_snap["archivos_sin_cambios"] = total_archivos
                stats_snap["embeddings_calculados"] = 0
                stats_snap["embeddings_reutilizados"] = len(chunks_snap) + len([n for n in arbol_snap.nodos.values() if n.embedding])
                return stats_snap
        except (OSError, Exception) as e_snap:
            logger.debug(f"Error cargando snapshot de proyecto '{proyecto_id}': {e_snap}")

        arbol = ArbolNodosCodigo()
        chunks_docs: list[ChunkDocumento] = []
        nodos_ast_totales = 0
        chunks_totales = 0
        archivos_procesados = 0
        archivos_sin_cambios = 0
        redacciones_privacidad = 0

        hashes_previos = self.cache.obtener_documentos_hash(proyecto_id)
        self.cache.eliminar_documentos_proyecto(proyecto_id)

        for i, archivo in enumerate(archivos_candidatos, start=1):
            pct = (i / total_archivos) * (30.0 if funcion_embedding else 100.0)
            ruta_rel = str(archivo.relative_to(ruta_base))
            faltan = total_archivos - i
            if callback_progreso:
                callback_progreso(
                    f"Fichero {i}/{total_archivos}: {ruta_rel} (faltan {faltan} archivos)",
                    pct,
                )

            sufijo = archivo.suffix.lower()
            if sufijo in EXTENSIONES_ARCHIVOS_COMPRIMIDOS:
                entradas_comp = extraer_archivos_comprimidos(archivo)
                for sub_nom, sub_contenido in entradas_comp:
                    sub_ruta_rel = f"{ruta_rel}::{sub_nom}"
                    if self.sanitizador.necesita_sanitizacion(sub_contenido):
                        res_san = self.sanitizador.sanitizar_texto(sub_contenido, origen=sub_ruta_rel)
                        sub_contenido = res_san.texto_sanitizado
                        redacciones_privacidad += res_san.total_redacciones
                    sub_sha = hashlib.sha256(sub_contenido.encode("utf-8")).hexdigest()
                    if hashes_previos.get(sub_ruta_rel) == sub_sha:
                        archivos_sin_cambios += 1
                    sub_chunks = fragmentar_documento_texto(sub_ruta_rel, sub_contenido)
                    chunks_docs.extend(sub_chunks)
                    chunks_totales += len(sub_chunks)
                    doc_reg = DocumentoProyectoRegistro(
                        id=None,
                        proyecto_id=proyecto_id,
                        ruta_relativa=sub_ruta_rel,
                        ruta_absoluta=f"{archivo}::{sub_nom}",
                        tipo_documento="documento_comprimido",
                        sha256=sub_sha,
                        nodos_ast_count=len(sub_chunks),
                        n_tokens_est=len(sub_contenido) // 4,
                        fecha_indexacion=datetime.now(timezone.utc).isoformat(),
                    )
                    self.cache.guardar_documento_proyecto(doc_reg)
                    archivos_procesados += 1
                continue

            try:
                if sufijo in EXTENSIONES_IMAGENES:
                    contenido = RouterIngestaVisualVLM.transcribir_imagen(
                        archivo, funcion_vlm=vlm_activo
                    )
                    sha256_archivo = hashlib.sha256(archivo.read_bytes()).hexdigest()
                else:
                    contenido = extraer_contenido_archivo(archivo)
                    sha256_archivo = hashlib.sha256(contenido.encode("utf-8")).hexdigest()
            except Exception:
                continue

            if self.sanitizador.necesita_sanitizacion(contenido):
                res_san = self.sanitizador.sanitizar_texto(contenido, origen=ruta_rel)
                contenido = res_san.texto_sanitizado
                redacciones_privacidad += res_san.total_redacciones

            if hashes_previos.get(ruta_rel) == sha256_archivo:
                archivos_sin_cambios += 1
            if sufijo == ".py":
                tipo_doc = "codigo_python"
            elif sufijo in EXTENSIONES_IMAGENES:
                tipo_doc = "imagen_vlm"
            elif sufijo in EXTENSIONES_CODIGO_GENERICO:
                tipo_doc = "codigo_generico"
            elif sufijo in EXTENSIONES_HOJAS_CALCULO:
                tipo_doc = "hoja_calculo"
            elif sufijo in EXTENSIONES_DOCUMENTOS:
                tipo_doc = "documento_ofimatico"
            else:
                tipo_doc = "documento_texto"
            nodos_en_archivo = 0
            tokens_est = len(contenido) // 4

            if sufijo == ".py":
                try:
                    arbol.construir_desde_codigo_python(contenido, ruta_archivo=ruta_rel)
                    nodos_en_archivo = len([n for n in arbol.nodos.values() if n.ruta_archivo == ruta_rel])
                    nodos_ast_totales += nodos_en_archivo
                except Exception as e_ast:
                    logger.debug(f"Fallo al parsear AST para {ruta_rel}: {e_ast}")
            else:
                if tipo_doc == "codigo_generico":
                    n_poli = 0
                    try:
                        n_poli = arbol.construir_desde_codigo_poliglota(contenido, ruta_archivo=ruta_rel)
                        nodos_ast_totales += n_poli
                    except Exception as e_poli:
                        logger.debug(f"Fallo al parsear AST poliglota para {ruta_rel}: {e_poli}")
                    chunks_arch = fragmentar_codigo_generico(ruta_rel, contenido)
                    chunks_docs.extend(chunks_arch)
                    chunks_totales += len(chunks_arch)
                    nodos_en_archivo = n_poli if n_poli > 0 else len(chunks_arch)
                else:
                    chunks_arch = fragmentar_documento_texto(ruta_rel, contenido)
                    chunks_docs.extend(chunks_arch)
                    chunks_totales += len(chunks_arch)
                    nodos_en_archivo = len(chunks_arch)

            doc_reg = DocumentoProyectoRegistro(
                id=None,
                proyecto_id=proyecto_id,
                ruta_relativa=ruta_rel,
                ruta_absoluta=str(archivo),
                tipo_documento=tipo_doc,
                sha256=sha256_archivo,
                nodos_ast_count=nodos_en_archivo,
                n_tokens_est=tokens_est,
                fecha_indexacion=datetime.now(timezone.utc).isoformat(),
            )
            self.cache.guardar_documento_proyecto(doc_reg)
            archivos_procesados += 1

        # Vectorización incremental: caché persistente en SQLite por (modelo + SHA-256 del texto)
        embeddings_calculados = 0
        embeddings_reutilizados = 0
        errores_embedding = 0
        if funcion_embedding:
            total_chunks = len(chunks_docs)
            t_inicio_vec = time.perf_counter()

            if callback_progreso:
                callback_progreso(
                    f"Iniciando vectorización de {total_chunks} fragmentos...",
                    30.0,
                )

            def _vectorizar(txt: str) -> list[float]:
                nonlocal embeddings_calculados, embeddings_reutilizados
                clave = hashlib.sha256(f"{modelo_emb_id}\x00{txt}".encode("utf-8")).hexdigest()
                previo = self.cache.obtener_embedding(clave)
                if previo:
                    embeddings_reutilizados += 1
                    return previo
                vec = funcion_embedding(txt[:LIMITE_CHARS_EMBEDDING])
                if vec:
                    self.cache.guardar_embedding(clave, modelo_emb_id or "desconocido", vec)
                    embeddings_calculados += 1
                return vec

            arbol.indexar_embeddings(_vectorizar, usar_cache=False)
            errores_embedding += sum(1 for n in arbol.nodos.values() if not n.embedding)

            for idx_ch, ch in enumerate(chunks_docs, start=1):
                try:
                    vec = _vectorizar(ch.texto_para_vectorizacion())
                    if vec:
                        ch.embedding = vec
                except Exception as e_emb:
                    errores_embedding += 1
                    logger.warning(f"Fallo de embedding en {ch.id_chunk}: {e_emb}")

                if callback_progreso and (idx_ch % 10 == 0 or idx_ch == 1 or idx_ch == total_chunks):
                    pct_vec = 30.0 + (idx_ch / max(1, total_chunks)) * 70.0
                    t_trans = time.perf_counter() - t_inicio_vec
                    ch_por_seg = idx_ch / max(0.001, t_trans)
                    restantes = total_chunks - idx_ch
                    seg_est = restantes / max(0.01, ch_por_seg)
                    eta_str = f"{int(seg_est)}s" if seg_est < 60 else f"{int(seg_est // 60)}m {int(seg_est % 60)}s"
                    callback_progreso(
                        f"Fragmento {idx_ch}/{total_chunks} ({ch.ruta_archivo}) | "
                        f"Nuevos: {embeddings_calculados}, Caché: {embeddings_reutilizados} | "
                        f"Faltan {restantes} (~{eta_str} restantes)...",
                        pct_vec,
                    )

        self._arboles_codigo[proyecto_id] = arbol
        self._chunks_texto[proyecto_id] = chunks_docs

        relaciones_ast = arbol.resolver_enlaces_simbolos()
        try:
            nodos_para_db = [
                {
                    "id_nodo": n.id_nodo,
                    "tipo": n.tipo.value,
                    "nombre": n.nombre,
                    "ruta_archivo": n.ruta_archivo,
                    "linea_inicio": n.linea_inicio,
                    "linea_fin": n.linea_fin,
                    "resumen_sintactico": n.resumen_sintactico,
                }
                for n in arbol.nodos.values()
            ]
            relaciones_para_db = [
                (r.origen_id, r.destino_id, r.tipo_relacion) for r in relaciones_ast
            ]
            self.cache.guardar_grafo_ast_proyecto(
                proyecto_id, nodos_para_db, relaciones_para_db
            )
        except Exception as e_grafo:
            logger.debug(f"No se pudo persistir grafo AST en SQLite: {e_grafo}")

        self._reconstruir_motor_hibrido(proyecto_id)

        resumen = {
            "total_archivos": total_archivos,
            "archivos_procesados": archivos_procesados,
            "archivos_sin_cambios": archivos_sin_cambios,
            "omitidos_seguridad": omitidos_seguridad,
            "redacciones_privacidad": redacciones_privacidad,
            "modo_privacidad": self.sanitizador.modo,
            "nodos_ast": nodos_ast_totales,
            "relaciones_ast": len(relaciones_ast),
            "chunks_texto": chunks_totales,
            "embeddings_calculados": embeddings_calculados,
            "embeddings_reutilizados": embeddings_reutilizados,
            "errores_embedding": errores_embedding,
            "con_embeddings": bool(
                funcion_embedding is not None and (embeddings_calculados + embeddings_reutilizados) > 0
            ),
            "snapshot_reutilizado": False,
        }

        try:
            self.dir_cache_snapshots.mkdir(parents=True, exist_ok=True)
            blob_snap = self._serializar_snapshot_seguro(
                firma_hash=firma_hash,
                git_commit_hash=git_commit_hash,
                modo_privacidad=self.sanitizador.modo,
                arbol=arbol,
                chunks_docs=chunks_docs,
                estadisticas=resumen,
            )
            ruta_snapshot.write_bytes(blob_snap)
        except (OSError, Exception) as e_save_snap:
            logger.debug(f"No se pudo guardar snapshot de proyecto '{proyecto_id}': {e_save_snap}")

        logger.info(f"Indexación completada para proyecto '{proyecto_id}': {resumen}")
        self.cache_prefetch.invalidar_proyecto(proyecto_id)
        return resumen

    def buscar_contexto_hibrido(
        self,
        proyecto_id: str,
        consulta: str,
        vector_consulta: Optional[list[float]] = None,
        top_k: int = 5,
        funcion_embedding: Optional[Callable[[str], list[float]]] = None,
        presupuesto_tokens: Optional[int] = None,
        max_dependencias_grafo: Optional[int] = None,
        decision_presupuesto: Optional[Any] = None,
        archivos_seleccionados: Optional[list[str]] = None,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Búsqueda híbrida con Reciprocal Rank Fusion real (ranking denso + ranking léxico) sobre AST y documentos.

        Funciona también sin embeddings (solo ranking léxico) cuando el servidor vectorial no está disponible.
        Si `archivos_seleccionados` es una lista, restringe la búsqueda a esas rutas relativas (si está vacía, devuelve vacío).
        """
        seleccion_norm: Optional[set[str]] = None
        if archivos_seleccionados is not None:
            seleccion_norm = {
                str(a).replace("\\", "/").strip()
                for a in archivos_seleccionados
                if str(a).strip()
            }
            if not seleccion_norm:
                return "", []

        arbol = self._arboles_codigo.get(proyecto_id)
        chunks = self._chunks_texto.get(proyecto_id, [])
        if seleccion_norm is not None:
            chunks = [
                ch for ch in chunks
                if str(ch.ruta_archivo).replace("\\", "/") in seleccion_norm
            ]

        if vector_consulta is None and funcion_embedding is not None:
            try:
                vector_consulta = funcion_embedding(consulta[:LIMITE_CHARS_EMBEDDING])
            except Exception as e_q:
                logger.warning(f"No se pudo vectorizar la consulta; se usa solo ranking léxico: {e_q}")
                vector_consulta = None

        fuentes: list[dict[str, Any]] = []
        tokens_q = set(re.findall(r"[a-zA-Z0-9_]{3,}", consulta.lower()))
        consulta_min = consulta.lower()

        # Detección de filtro por documento si la consulta menciona un archivo concreto
        filtro_archivo: Optional[str] = None
        consulta_busqueda = consulta
        for ch in chunks:
            nom_arch = Path(ch.ruta_archivo).name.lower()
            stem_arch = Path(ch.ruta_archivo).stem.lower()
            if len(stem_arch) > 8 and (nom_arch in consulta_min or stem_arch in consulta_min):
                filtro_archivo = stem_arch
                # Despojar el nombre del archivo de la búsqueda para que la portada no eclipse el contenido
                for palabra in stem_arch.split():
                    if len(palabra) > 2:
                        consulta_busqueda = re.sub(re.escape(palabra), "", consulta_busqueda, flags=re.IGNORECASE)
                break

        usar_rerank = presupuesto_tokens is not None or decision_presupuesto is not None
        k_rerank = max(top_k, top_k * 2) if usar_rerank else top_k

        motor = self._motores_hibridos.get(proyecto_id)
        if motor is not None and motor.indice_bm25 is not None and motor.elementos:
            if seleccion_norm is not None:
                k_busqueda = len(motor.elementos)
            elif filtro_archivo:
                k_busqueda = top_k * 10
            else:
                k_busqueda = k_rerank
            mejores_objs = motor.buscar_hibrido(
                consulta=consulta_busqueda.strip() or consulta,
                vector_consulta=vector_consulta,
                top_k=k_busqueda,
            )
            if seleccion_norm is not None:
                mejores_objs = [
                    (obj, punt) for obj, punt in mejores_objs
                    if str(getattr(obj, "ruta_archivo", "")).replace("\\", "/") in seleccion_norm
                ]
            if filtro_archivo:
                filtrados = [
                    (obj, punt) for obj, punt in mejores_objs
                    if filtro_archivo in getattr(obj, "ruta_archivo", "").lower()
                ]
                mejores_objs = filtrados[:k_rerank] if filtrados else mejores_objs[:k_rerank]
            elif seleccion_norm is not None:
                mejores_objs = mejores_objs[:k_rerank]

            maximo_teorico = 2.0 / (RRF_K + 1)
            candidatos_ast: list[tuple[NodoAST, float]] = []
            candidatos_chunks: list[tuple[ChunkDocumento, float]] = []
            for obj, punt in mejores_objs:
                relevancia = round(min(1.0, punt / maximo_teorico), 4)
                if isinstance(obj, NodoAST):
                    candidatos_ast.append((obj, relevancia))
                else:
                    candidatos_chunks.append((obj, relevancia))
        else:
            # Elementos unificados: (objeto, simbolos léxicos, embedding)
            elementos: list[tuple[Any, set[str], Optional[list[float]]]] = []
            if arbol:
                for nodo in arbol.nodos.values():
                    if nodo.tipo == TipoNodoAST.MODULO:
                        continue
                    if (
                        seleccion_norm is not None
                        and str(nodo.ruta_archivo).replace("\\", "/") not in seleccion_norm
                    ):
                        continue
                    lex = set(nodo.simbolos) | set(nodo.nombre.lower().split("_"))
                    if nodo.nombre.lower() in consulta_min:
                        lex.add("__nombre_exacto__")
                    elementos.append((nodo, lex, nodo.embedding))
            for ch in chunks:
                elementos.append((ch, ch.simbolos, ch.embedding))

            ranking_denso: list[int] = []
            if vector_consulta:
                sims = [
                    (i, similitud_coseno(vector_consulta, emb))
                    for i, (_, _, emb) in enumerate(elementos)
                    if emb
                ]
                ranking_denso = [i for i, s in sorted(sims, key=lambda x: x[1], reverse=True) if s > 0.0]

            lexicos: list[tuple[int, float]] = []
            for i, (_, lex, _) in enumerate(elementos):
                puntos = float(len(tokens_q & lex))
                if "__nombre_exacto__" in lex:
                    puntos += 3.0
                if puntos > 0:
                    lexicos.append((i, puntos))
            ranking_lexico = [i for i, _ in sorted(lexicos, key=lambda x: x[1], reverse=True)]

            puntuacion_rrf: dict[int, float] = {}
            for ranking in (ranking_denso, ranking_lexico):
                for pos, idx in enumerate(ranking, start=1):
                    puntuacion_rrf[idx] = puntuacion_rrf.get(idx, 0.0) + 1.0 / (RRF_K + pos)

            maximo_teorico = 2.0 / (RRF_K + 1)
            mejores = sorted(puntuacion_rrf.items(), key=lambda x: x[1], reverse=True)[:k_rerank]

            candidatos_ast = []
            candidatos_chunks = []
            for idx, punt in mejores:
                relevancia = round(min(1.0, punt / maximo_teorico), 4)
                obj = elementos[idx][0]
                if isinstance(obj, NodoAST):
                    candidatos_ast.append((obj, relevancia))
                else:
                    candidatos_chunks.append((obj, relevancia))

        if usar_rerank and hasattr(self, "reranker"):
            candidatos_ast, candidatos_chunks = self.reranker.reordenar_pares(
                consulta=consulta,
                candidatos_ast=candidatos_ast,
                candidatos_chunks=candidatos_chunks,
                presupuesto_tokens=presupuesto_tokens,
                top_k=top_k,
            )

        bloques_ast_items: list[dict[str, Any]] = []
        bloques_dep_items: list[dict[str, Any]] = []
        bloques_doc_items: list[dict[str, Any]] = []

        # Formatear contexto de código AST
        if candidatos_ast:
            for nodo, score in candidatos_ast:
                fuente_ast = {
                    "tipo": "ast_nodo",
                    "archivo": nodo.ruta_archivo,
                    "lineas": f"{nodo.linea_inicio}-{nodo.linea_fin}",
                    "nombre": nodo.nombre,
                    "relevancia": score,
                }
                codigo_comp = minificar_codigo_bpe(nodo.codigo)
                texto_ast = (
                    f"[Fuente: {nodo.ruta_archivo}:{nodo.linea_inicio}-{nodo.linea_fin} ({nodo.tipo.value} {nodo.nombre}, Relevancia: {score:.2f})]\n"
                    f"{codigo_comp}"
                )
                bloques_ast_items.append({
                    "clave": f"ast:{nodo.id_nodo}",
                    "texto": texto_ast,
                    "relevancia": score,
                    "fuente": fuente_ast,
                    "es_dep": False,
                })

            limite_deps = (
                max_dependencias_grafo
                if max_dependencias_grafo is not None
                else (
                    getattr(decision_presupuesto, "max_dependencias_grafo", 8)
                    if decision_presupuesto is not None
                    else 8
                )
            )
            if limite_deps > 0:
                try:
                    semillas_ast = [n.id_nodo for n, _ in candidatos_ast]
                    deps_grafo = self.cache.expandir_dependencias_ast_recursivo(
                        proyecto_id, semillas_ast, max_profundidad=2, limite=limite_deps
                    )
                    if seleccion_norm is not None and isinstance(deps_grafo, list):
                        deps_grafo = [
                            dep for dep in deps_grafo
                            if str(dep.get("ruta_archivo", "")).replace("\\", "/") in seleccion_norm
                        ]
                    if isinstance(deps_grafo, list) and deps_grafo:
                        resumen_deps = [
                            {
                                "tipo": "ast_dependencia_grafo",
                                "archivo": dep["ruta_archivo"],
                                "lineas": f"{dep['linea_inicio']}-{dep['linea_fin']}",
                                "nombre": dep["nombre"],
                                "relacion": dep.get("relaciones") or "",
                                "profundidad": dep.get("profundidad", 1),
                            }
                            for dep in deps_grafo
                        ]
                        if bloques_ast_items:
                            bloques_ast_items[0]["fuente"]["dependencias_grafo"] = resumen_deps
                        lineas_dep = ["=== DEPENDENCIAS DEL GRAFO AST (MULTIHOP) ==="]
                        for dep in deps_grafo:
                            resumen_dep = dep.get("resumen_sintactico") or dep["nombre"]
                            lineas_dep.append(
                                f"- [{dep['tipo']}] {dep['nombre']} "
                                f"({dep['ruta_archivo']}:{dep['linea_inicio']}-{dep['linea_fin']}) "
                                f"| Relación: {dep.get('relaciones')} (salto {dep.get('profundidad')}) "
                                f"-> {resumen_dep}"
                            )
                        bloques_dep_items.append({
                            "clave": "deps_grafo_ast",
                            "texto": "\n".join(lineas_dep),
                            "relevancia": max((n[1] for n in candidatos_ast), default=0.5) * 0.9,
                            "fuente": None,
                            "es_dep": True,
                        })
                except Exception as e_dep:
                    logger.debug(f"Fallo al expandir dependencias de grafo AST: {e_dep}")

        presupuesto_efectivo = (
            presupuesto_tokens
            if presupuesto_tokens is not None
            else (
                getattr(decision_presupuesto, "presupuesto_tokens_rag", None)
                if decision_presupuesto is not None
                else None
            )
        )
        # Formatear contexto de documentación (con poda extractiva por frases cuando hay presupuesto acotado)
        if candidatos_chunks:
            from guarida_manager.arnes_modelo import podar_fragmento_por_frases

            for ch, score in candidatos_chunks:
                fuente_doc = {
                    "tipo": "documento_chunk",
                    "archivo": ch.ruta_archivo,
                    "lineas": f"{ch.linea_inicio}-{ch.linea_fin}",
                    "seccion": ch.seccion,
                    "relevancia": score,
                }
                texto_doc = (
                    f"[Fuente: {ch.ruta_archivo}:{ch.linea_inicio}-{ch.linea_fin} (Sección: {ch.seccion}, Relevancia: {score:.2f})]\n"
                    f"{ch.texto}"
                )
                if presupuesto_efectivo is not None:
                    texto_doc = podar_fragmento_por_frases(texto_doc, consulta)
                bloques_doc_items.append({
                    "clave": f"doc:{ch.id_chunk}",
                    "texto": texto_doc,
                    "relevancia": score,
                    "fuente": fuente_doc,
                    "es_dep": False,
                })

        todos_bloques = bloques_ast_items + bloques_dep_items + bloques_doc_items
        if presupuesto_efectivo is not None and todos_bloques:
            from guarida_manager.contexto_adaptativo import ControladorPresupuestoContexto
            from guarida_manager.motor_contexto_hibrido import ordenar_lost_in_the_middle

            ctrl_ctx = ControladorPresupuestoContexto()
            seleccionados, _ = ctrl_ctx.recortar_bloques_rag(todos_bloques, presupuesto_efectivo)
            bloques_ast_items = ordenar_lost_in_the_middle(
                [b for b in seleccionados if b.get("fuente") and b["fuente"]["tipo"] == "ast_nodo"]
            )
            bloques_dep_items = [b for b in seleccionados if b.get("es_dep")]
            bloques_doc_items = ordenar_lost_in_the_middle(
                [b for b in seleccionados if b.get("fuente") and b["fuente"]["tipo"] == "documento_chunk"]
            )

        bloques_contexto: list[str] = []
        if bloques_ast_items:
            bloques_contexto.append("=== FRAGMENTOS DE CÓDIGO (ÁRBOL AST) ===")
            for b in bloques_ast_items:
                fuentes.append(b["fuente"])
                bloques_contexto.append(b["texto"])
        if bloques_dep_items:
            for b in bloques_dep_items:
                bloques_contexto.append(b["texto"])
        if bloques_doc_items:
            bloques_contexto.append("\n=== DOCUMENTOS Y ESPECIFICACIONES ===")
            for b in bloques_doc_items:
                fuentes.append(b["fuente"])
                bloques_contexto.append(b["texto"])

        contexto_final = "\n\n".join(bloques_contexto)
        return contexto_final, fuentes

    def prefetch_contexto_archivo(
        self,
        proyecto_id: str,
        ruta_archivo: str,
        asincrono: bool = True,
    ) -> Any:
        """M3 (P3): Pre-recupera pasivamente nodos AST y chunks de un archivo fuera del prompt activo."""
        from guarida_manager.cola_contexto import PrioridadTrabajo

        clave_norm = ruta_archivo.strip().replace("\\", "/").lower()

        def _ejecutar() -> dict[str, Any]:
            arbol = self._arboles_codigo.get(proyecto_id)
            chunks = self._chunks_texto.get(proyecto_id, [])
            bloques: list[str] = []
            fuentes_p: list[dict[str, Any]] = []
            semillas: list[str] = []

            if arbol:
                for nodo in arbol.nodos.values():
                    if nodo.tipo == TipoNodoAST.MODULO:
                        continue
                    if clave_norm in nodo.ruta_archivo.replace("\\", "/").lower():
                        semillas.append(nodo.id_nodo)
                        fuentes_p.append({
                            "tipo": "ast_nodo",
                            "archivo": nodo.ruta_archivo,
                            "lineas": f"{nodo.linea_inicio}-{nodo.linea_fin}",
                            "nombre": nodo.nombre,
                            "relevancia": 1.0,
                        })
                        bloques.append(
                            f"[Fuente: {nodo.ruta_archivo}:{nodo.linea_inicio}-{nodo.linea_fin} "
                            f"({nodo.tipo.value} {nodo.nombre})]\n{minificar_codigo_bpe(nodo.codigo)}"
                        )

            for ch in chunks:
                if clave_norm in ch.ruta_archivo.replace("\\", "/").lower():
                    fuentes_p.append({
                        "tipo": "documento_chunk",
                        "archivo": ch.ruta_archivo,
                        "lineas": f"{ch.linea_inicio}-{ch.linea_fin}",
                        "seccion": ch.seccion,
                        "relevancia": 1.0,
                    })
                    bloques.append(
                        f"[Fuente: {ch.ruta_archivo}:{ch.linea_inicio}-{ch.linea_fin} "
                        f"(Sección: {ch.seccion})]\n{ch.texto}"
                    )

            deps: list[dict[str, Any]] = []
            if semillas:
                try:
                    deps = self.cache.expandir_dependencias_ast_recursivo(
                        proyecto_id, semillas[:5], max_profundidad=2, limite=6
                    )
                except Exception:
                    deps = []

            ctx_txt = "\n\n".join(bloques)
            self.cache_prefetch.guardar(
                proyecto_id=proyecto_id,
                clave_objetivo=ruta_archivo,
                contexto=ctx_txt,
                fuentes=fuentes_p,
                dependencias_grafo=deps,
            )
            return {"contexto": ctx_txt, "fuentes": fuentes_p, "dependencias_grafo": deps}

        if asincrono:
            return self.cola_prioridades.encolar(
                PrioridadTrabajo.P3_PREFETCH_PREDICTIVO,
                f"prefetch:{proyecto_id}:{clave_norm}",
                _ejecutar,
                clave_dedup=f"prefetch:{proyecto_id}:{clave_norm}",
            )
        return _ejecutar()

    def recuperar_just_in_time(
        self,
        proyecto_id: str,
        consulta: str,
        clave_archivo: Optional[str] = None,
        presupuesto_tokens: Optional[int] = None,
    ) -> dict[str, Any]:
        """M3 (P1): Recupera contexto bajo demanda desde CachePrefetchJustInTime o búsqueda híbrida."""
        if clave_archivo:
            hit = self.cache_prefetch.obtener(proyecto_id, clave_archivo)
            if hit is not None:
                ctx_hit = str(hit["contexto"] or "")
                if presupuesto_tokens is not None and presupuesto_tokens > 0 and ctx_hit:
                    from guarida_manager.contexto_adaptativo import ControladorPresupuestoContexto

                    ctrl = ControladorPresupuestoContexto()
                    sel, _ = ctrl.recortar_bloques_rag(
                        [{"clave": clave_archivo, "texto": ctx_hit, "relevancia": 1.0}],
                        presupuesto_tokens,
                    )
                    ctx_hit = str(sel[0]["texto"]) if sel else ""
                return {
                    "origen": "prefetch_cache",
                    "contexto": ctx_hit,
                    "fuentes": hit["fuentes"],
                    "dependencias_grafo": hit["dependencias_grafo"],
                }

        ctx, fuentes = self.buscar_contexto_hibrido(
            proyecto_id=proyecto_id,
            consulta=consulta,
            presupuesto_tokens=presupuesto_tokens,
        )
        if clave_archivo and ctx:
            self.cache_prefetch.guardar(
                proyecto_id=proyecto_id,
                clave_objetivo=clave_archivo,
                contexto=ctx,
                fuentes=fuentes,
            )
        return {
            "origen": "busqueda_jit",
            "contexto": ctx,
            "fuentes": fuentes,
            "dependencias_grafo": [],
        }

    @staticmethod
    def detectar_archivos_mencionados(texto: str) -> list[str]:
        """Extrae nombres o rutas relativas de archivos mencionados en una consulta."""
        if not texto:
            return []
        patron = re.compile(
            r"\b([A-Za-z0-9_./\\-]+\.(?:py|md|txt|json|ya?ml|toml|js|ts|html|css|sql))\b",
            re.IGNORECASE,
        )
        vistos: list[str] = []
        for match in patron.finditer(texto):
            limpio = match.group(1).replace("\\", "/")
            if limpio not in vistos:
                vistos.append(limpio)
        return vistos

    def verificar_cambios_y_prefetch_proyecto(
        self,
        proyecto_id: str,
        consulta: str,
        presupuesto_tokens: Optional[int] = None,
    ) -> dict[str, Any]:
        """M3: vigila mtime en disco de archivos mencionados, invalida si cambiaron y dispara prefetch."""
        proy = self.obtener_proyecto(proyecto_id)
        mencionados = self.detectar_archivos_mencionados(consulta)
        if not proy or not mencionados:
            return {"hit_jit": None, "invalidados": [], "prefetch_encolados": []}

        raiz = Path(proy["ruta_directorio"])
        docs = self.cache.listar_documentos_proyecto(proyecto_id)
        rutas_idx = [str(d.get("ruta_relativa") or "").replace("\\", "/") for d in docs]

        invalidados: list[str] = []
        prefetch_encolados: list[str] = []
        hit_jit: Optional[dict[str, Any]] = None

        for menc in mencionados:
            menc_low = menc.lower()
            candidata = next(
                (r for r in rutas_idx if r.lower() == menc_low or r.lower().endswith("/" + menc_low) or Path(r).name.lower() == Path(menc_low).name),
                None,
            )
            if not candidata:
                continue
            clave_mt = f"{proyecto_id}:{candidata.lower()}"
            ruta_abs = raiz / candidata
            try:
                mtime_actual = ruta_abs.stat().st_mtime_ns
            except OSError:
                continue

            mtime_prev = self._mtimes_archivos.get(clave_mt)
            if mtime_prev is not None and mtime_actual != mtime_prev:
                self.cache_prefetch.invalidar(proyecto_id, candidata)
                invalidados.append(candidata)
            self._mtimes_archivos[clave_mt] = mtime_actual

            if hit_jit is None:
                cached = self.cache_prefetch.obtener(proyecto_id, candidata)
                if cached is not None:
                    jit = self.recuperar_just_in_time(
                        proyecto_id=proyecto_id,
                        consulta=consulta,
                        clave_archivo=candidata,
                        presupuesto_tokens=presupuesto_tokens,
                    )
                    hit_jit = jit
                    for dep in jit.get("dependencias_grafo", [])[:2]:
                        dep_ruta = str(dep.get("archivo") or "")
                        if dep_ruta and dep_ruta not in prefetch_encolados:
                            self.prefetch_contexto_archivo(proyecto_id, dep_ruta, asincrono=True)
                            prefetch_encolados.append(dep_ruta)
                    continue

            self.prefetch_contexto_archivo(proyecto_id, candidata, asincrono=True)
            prefetch_encolados.append(candidata)

        return {
            "hit_jit": hit_jit,
            "invalidados": invalidados,
            "prefetch_encolados": prefetch_encolados,
        }

    # --- Sesiones de Chat ---

    def crear_sesion(
        self,
        modelo_id: str,
        titulo: str = "",
        proyecto_id: Optional[str] = None,
    ) -> SesionChatRegistro:
        s_id = str(uuid.uuid4())[:8]
        fecha = datetime.now(timezone.utc).isoformat()
        tit = titulo.strip() or f"Sesión {s_id} ({modelo_id})"
        reg = SesionChatRegistro(
            id=s_id,
            proyecto_id=proyecto_id,
            modelo_id=modelo_id,
            titulo=tit,
            fecha_creacion=fecha,
            fecha_actualizacion=fecha,
        )
        self.cache.guardar_sesion_chat(reg)
        return reg

    def listar_sesiones(self, proyecto_id: Optional[str] = None) -> list[dict[str, Any]]:
        return self.cache.listar_sesiones_chat(proyecto_id=proyecto_id)

    def obtener_sesion(self, sesion_id: str) -> Optional[dict[str, Any]]:
        return self.cache.obtener_sesion_chat(sesion_id)

    def registrar_mensaje(
        self,
        sesion_id: str,
        rol: str,
        contenido: str,
        fuentes: Optional[list[dict[str, Any]]] = None,
        tokens_prompt: int = 0,
        tokens_generados: int = 0,
    ) -> int:
        fecha = datetime.now(timezone.utc).isoformat()
        fuentes_json = json.dumps(fuentes, ensure_ascii=False) if fuentes else None
        msg = MensajeChatRegistro(
            id=None,
            sesion_id=sesion_id,
            rol=rol,
            contenido=contenido,
            tokens_prompt=tokens_prompt,
            tokens_generados=tokens_generados,
            fuentes_ast_json=fuentes_json,
            fecha=fecha,
        )
        return self.cache.guardar_mensaje_chat(msg)

    def obtener_historial_sesion(self, sesion_id: str) -> list[dict[str, Any]]:
        return self.cache.obtener_mensajes_sesion(sesion_id)

    # --- Memoria Declarativa Inmutable (Hechos Activos / Superseded) ---

    def registrar_hecho(
        self,
        sujeto: str,
        predicado: str,
        objeto: str,
        proyecto_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
        mensaje_id: Optional[int] = None,
        origen_tipo: str = "chat",
        sha_origen: Optional[str] = None,
    ) -> int:
        hecho = HechoMemoriaRegistro(
            sujeto=sujeto,
            predicado=predicado,
            objeto=objeto,
            proyecto_id=proyecto_id,
            sesion_id=sesion_id,
            mensaje_id=mensaje_id,
            origen_tipo=origen_tipo,
            sha_origen=sha_origen,
        )
        nuevo_id = self.cache.registrar_hecho_memoria(hecho)
        ambito = self.destilador_l1.calcular_ambito(proyecto_id=proyecto_id, sesion_id=sesion_id)
        self._contador_hechos_ambito[ambito] = self._contador_hechos_ambito.get(ambito, 0) + 1
        if self._contador_hechos_ambito[ambito] >= self.destilador_l1.umbral_hechos:
            self._contador_hechos_ambito[ambito] = 0
            self.consolidar_ficha_l1(
                proyecto_id=proyecto_id,
                sesion_id=sesion_id,
                motivo="umbral_hechos",
                asincrono=True,
            )
        return nuevo_id

    def consolidar_ficha_l1(
        self,
        proyecto_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
        motivo: str = "manual",
        asincrono: bool = False,
    ) -> Any:
        nombre_proy = ""
        if proyecto_id:
            proy = self.obtener_proyecto(proyecto_id)
            if proy:
                nombre_proy = str(proy.get("nombre") or "")
        if asincrono:
            return self.destilador_l1.consolidar_en_segundo_plano(
                gestor_cache=self.cache,
                proyecto_id=proyecto_id,
                sesion_id=sesion_id,
                nombre_proyecto=nombre_proy,
                motivo=motivo,
                cola_prioridades=self.cola_prioridades,
            )
        return self.destilador_l1.consolidar_sincrono(
            gestor_cache=self.cache,
            proyecto_id=proyecto_id,
            sesion_id=sesion_id,
            nombre_proyecto=nombre_proy,
            motivo=motivo,
        )

    def obtener_ficha_l1(
        self, proyecto_id: Optional[str] = None, sesion_id: Optional[str] = None
    ) -> Optional[dict[str, Any]]:
        ambito = self.destilador_l1.calcular_ambito(proyecto_id=proyecto_id, sesion_id=sesion_id)
        return self.cache.obtener_ficha_l1_activa(ambito)

    def listar_historial_fichas_l1(
        self,
        proyecto_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
        limite: int = 20,
    ) -> list[dict[str, Any]]:
        ambito = self.destilador_l1.calcular_ambito(proyecto_id=proyecto_id, sesion_id=sesion_id)
        return self.cache.listar_historial_fichas_l1(ambito, limite=limite)

    def obtener_hechos_activos(
        self, proyecto_id: Optional[str] = None, sesion_id: Optional[str] = None
    ) -> list[dict[str, Any]]:
        res = self.cache.listar_hechos_memoria(
            proyecto_id=proyecto_id, sesion_id=sesion_id, incluir_superseded=False
        )
        return res if isinstance(res, list) else []

    def obtener_auditoria_hechos(
        self, proyecto_id: Optional[str] = None, sesion_id: Optional[str] = None
    ) -> list[dict[str, Any]]:
        res = self.cache.listar_hechos_memoria(
            proyecto_id=proyecto_id, sesion_id=sesion_id, incluir_superseded=True
        )
        return res if isinstance(res, list) else []

    def formatear_contexto_memoria_canonica(
        self,
        proyecto_id: Optional[str] = None,
        sesion_id: Optional[str] = None,
        preferir_ficha_l1: bool = True,
    ) -> str:
        hechos = self.obtener_hechos_activos(proyecto_id=proyecto_id, sesion_id=sesion_id)
        if not hechos:
            return ""
        if preferir_ficha_l1:
            ficha = self.obtener_ficha_l1(proyecto_id=proyecto_id, sesion_id=sesion_id)
            hash_actual = self.destilador_l1.calcular_hash_hechos(hechos)
            if ficha and ficha.get("hash_hechos") == hash_actual and ficha.get("contenido_l1"):
                return str(ficha["contenido_l1"])
        lineas = ["[Memoria Declarativa Activa (Hechos Verificados)]:"]
        for h in hechos:
            sha_corta = str(h.get("sha_origen", ""))[:8]
            lineas.append(
                f"- {h['sujeto']} | {h['predicado']} | {h['objeto']} [id=#{h['id']}, sha={sha_corta}]"
            )
        return "\n".join(lineas)


def comparar_versiones_documento(texto_anterior: str, texto_nuevo: str) -> dict[str, Any]:
    """Calcula hash SHA-256 y diff estructural por secciones Markdown entre versiones (ADR-058)."""
    def _extraer_secciones(texto: str) -> dict[str, str]:
        secciones: dict[str, list[str]] = {"_raiz": []}
        actual = "_raiz"
        for linea in (texto or "").splitlines():
            if linea.lstrip().startswith("#"):
                actual = linea.strip()
                secciones.setdefault(actual, [])
            else:
                secciones[actual].append(linea)
        return {k: "\n".join(v).strip() for k, v in secciones.items()}

    ant = texto_anterior or ""
    nue = texto_nuevo or ""
    hash_ant = hashlib.sha256(ant.encode("utf-8")).hexdigest()
    hash_nue = hashlib.sha256(nue.encode("utf-8")).hexdigest()

    sec_ant = _extraer_secciones(ant)
    sec_nue = _extraer_secciones(nue)
    claves_ant = set(sec_ant.keys())
    claves_nue = set(sec_nue.keys())

    anadidas = sorted(claves_nue - claves_ant)
    eliminadas = sorted(claves_ant - claves_nue)
    modificadas = sorted(
        k for k in (claves_ant & claves_nue)
        if sec_ant[k] != sec_nue[k]
    )
    return {
        "cambio_detectado": hash_ant != hash_nue,
        "hash_anterior": hash_ant,
        "hash_nuevo": hash_nue,
        "secciones_anadidas": anadidas,
        "secciones_eliminadas": eliminadas,
        "secciones_modificadas": modificadas,
        "delta_reindexacion": sorted(set(anadidas + modificadas)),
    }
